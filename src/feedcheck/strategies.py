"""Incremental-load strategies. Each poll reads through the gateway and returns changes.

* ``Watermark``: rows with ``updated_at`` above (or at) the highest stamp seen so far.
* ``WatermarkPlusCompare``: the same, plus a periodic compare of source against sink, either
  a full compare (ship every row) or a checksum-bucket compare with bisection (ship hashes,
  then only the rows of ranges that differ).
* ``Cdc``: read an ordered change log by sequence number; deletes arrive as log entries.

Strategies see the sink only through ``live()`` (for compares). They never read ground truth;
``gw.lineage`` only labels rows for measurement.
"""

from __future__ import annotations

import bisect as _bisect
from dataclasses import dataclass, field
from typing import Any, Protocol

from feedcheck.checksum import MASK64, Summary, bisect, payload_hash
from feedcheck.model import Change, Payload
from feedcheck.source import Gateway, Read

_SELECT = "SELECT id, customer_id, status, amount_cents, updated_at FROM orders"


class SinkView(Protocol):
    def live(self) -> dict[int, Payload]: ...


def _payload(r: tuple[Any, ...]) -> Payload:
    return (int(r[1]), str(r[2]), int(r[3]), int(r[4]))


def _upserts(gw: Gateway, read: Read) -> list[Change]:
    return [
        Change(int(r[0]), read.version, False, _payload(r), gw.lineage(int(r[0]), read.obs_pos))
        for r in read.rows
    ]


class Strategy:
    name: str = "base"
    guarded: bool = True

    def poll(self, gw: Gateway, sink: SinkView, tick: int) -> list[Change]:
        raise NotImplementedError


@dataclass
class Watermark(Strategy):
    name: str = "watermark_gt"
    inclusive: bool = False  # False: updated_at > wm, True: updated_at >= wm
    lookback: int = 0  # seconds re-read below the watermark on every poll
    wm: int | None = None
    wm_history: list[int] = field(default_factory=list)

    def _read_watermark(self, gw: Gateway) -> list[Change]:
        if self.wm is None:
            read = gw.select_rows(_SELECT + " ORDER BY updated_at, id", (), "orders")
        else:
            op = ">=" if self.inclusive else ">"
            read = gw.select_rows(
                f"{_SELECT} WHERE updated_at {op} ? ORDER BY updated_at, id",
                (self.wm - self.lookback,),
                "orders",
            )
        if read.rows:
            top = max(int(r[4]) for r in read.rows)
            self.wm = top if self.wm is None else max(self.wm, top)
            self.wm_history.append(self.wm)
        return _upserts(gw, read)

    def poll(self, gw: Gateway, sink: SinkView, tick: int) -> list[Change]:
        return self._read_watermark(gw)


class _MemorySide:
    """Sink side of a checksum compare, over the sink's live rows plus this poll's batch."""

    def __init__(self, rows: dict[int, Payload]) -> None:
        self._rows = rows
        self._keys = sorted(rows)
        self._hashes = [payload_hash(k, rows[k]) for k in self._keys]

    def _span(self, lo: int, hi: int) -> range:
        return range(_bisect.bisect_left(self._keys, lo), _bisect.bisect_left(self._keys, hi))

    def summaries(self, lo: int, hi: int, width: int) -> dict[int, Summary]:
        out: dict[int, Summary] = {}
        for i in self._span(lo, hi):
            b = (self._keys[i] - lo) // width
            count, total = out.get(b, (0, 0))
            out[b] = (count + 1, (total + self._hashes[i]) & MASK64)
        return out

    def rows(self, lo: int, hi: int) -> dict[int, Payload]:
        return {self._keys[i]: self._rows[self._keys[i]] for i in self._span(lo, hi)}


class _SourceSide:
    """Source side of a checksum compare: SQLite computes the bucket summaries itself."""

    def __init__(self, gw: Gateway) -> None:
        self.gw = gw

    def summaries(self, lo: int, hi: int, width: int) -> dict[int, Summary]:
        read = self.gw.select_summaries(
            "SELECT (id - ?) / ? AS b, count(*), "
            "fc_hash(id, customer_id, status, amount_cents, updated_at) "
            "FROM orders WHERE id >= ? AND id < ? GROUP BY b",
            (lo, width, lo, hi),
            "orders",
            count_col=1,
        )
        return {int(r[0]): (int(r[1]), int(str(r[2]), 16)) for r in read.rows}

    def rows(self, lo: int, hi: int) -> dict[int, Payload]:
        raise NotImplementedError("leaf rows are fetched by the strategy, with their versions")


KEY_SPACE_END = 1 << 62


@dataclass
class WatermarkPlusCompare(Watermark):
    name: str = "watermark_full_compare"
    inclusive: bool = True
    compare: str = "full"  # "full" or "checksum"
    every: int = 3600
    top_width: int = 64
    fanout: int = 4
    leaf_width: int = 16
    next_compare: int = 0
    compares: int = 0
    leaf_ranges: int = 0

    def __post_init__(self) -> None:
        if self.compare not in ("full", "checksum"):
            raise ValueError(self.compare)
        self.next_compare = self.every

    def poll(self, gw: Gateway, sink: SinkView, tick: int) -> list[Change]:
        changes = self._read_watermark(gw)
        if tick >= self.next_compare:
            # Compare against the sink as it will be once this poll's batch lands.
            target = dict(sink.live())
            for ch in changes:
                if ch.payload is None:
                    target.pop(ch.key, None)
                else:
                    target[ch.key] = ch.payload
            if self.compare == "full":
                changes += self._full_compare(gw, target)
            else:
                changes += self._checksum_compare(gw, target)
            self.compares += 1
            self.next_compare = (tick // self.every + 1) * self.every
        return changes

    @staticmethod
    def _diff(
        gw: Gateway, read: Read, src: dict[int, Payload], dst: dict[int, Payload]
    ) -> list[Change]:
        out = []
        for k in sorted(src):
            if dst.get(k) != src[k]:
                out.append(Change(k, read.version, False, src[k], gw.lineage(k, read.obs_pos)))
        for k in sorted(set(dst) - set(src)):
            out.append(Change(k, read.version, True, None, gw.lineage(k, read.obs_pos)))
        return out

    def _full_compare(self, gw: Gateway, target: dict[int, Payload]) -> list[Change]:
        read = gw.select_rows(_SELECT, (), "orders")
        src = {int(r[0]): _payload(r) for r in read.rows}
        return self._diff(gw, read, src, target)

    def _checksum_compare(self, gw: Gateway, target: dict[int, Payload]) -> list[Change]:
        stats = bisect(
            _SourceSide(gw),
            _MemorySide(target),
            0,
            KEY_SPACE_END,
            self.top_width,
            self.fanout,
            self.leaf_width,
        )
        out: list[Change] = []
        for lo, hi in stats.leaf_ranges:
            read = gw.select_rows(
                f"{_SELECT} WHERE id >= ? AND id < ? ORDER BY id", (lo, hi), "orders"
            )
            src = {int(r[0]): _payload(r) for r in read.rows}
            dst = {k: v for k, v in target.items() if lo <= k < hi}
            out += self._diff(gw, read, src, dst)
        self.leaf_ranges += len(stats.leaf_ranges)
        return out


@dataclass
class Cdc(Strategy):
    name: str = "cdc"
    guarded: bool = True
    last_seq: int = 0

    def poll(self, gw: Gateway, sink: SinkView, tick: int) -> list[Change]:
        read = gw.select_rows(
            "SELECT seq, op, id, customer_id, status, amount_cents, updated_at "
            "FROM change_log WHERE seq > ? ORDER BY seq",
            (self.last_seq,),
            "change_log",
        )
        out = []
        for seq, op, key, c, s, a, u in read.rows:
            payload = None if op == "D" else (int(c), str(s), int(a), int(u))
            # The log sequence is the version. Its ground-truth change id is seq - 1.
            out.append(Change(int(key), int(seq), op == "D", payload, int(seq) - 1))
        if read.rows:
            self.last_seq = int(read.rows[-1][0])
        return out


@dataclass(frozen=True)
class StrategyConfig:
    compare_every: int = 3600
    lookback: int = 120
    top_width: int = 64
    fanout: int = 4
    leaf_width: int = 16


STRATEGY_NAMES: tuple[str, ...] = (
    "watermark_gt",
    "watermark_ge",
    "watermark_lookback",
    "watermark_full_compare",
    "watermark_checksum",
    "cdc",
    "cdc_unguarded",
)


def make_strategy(name: str, cfg: StrategyConfig) -> Strategy:
    if name == "watermark_gt":
        return Watermark(name=name, inclusive=False)
    if name == "watermark_ge":
        return Watermark(name=name, inclusive=True)
    if name == "watermark_lookback":
        return Watermark(name=name, inclusive=True, lookback=cfg.lookback)
    if name in ("watermark_full_compare", "watermark_checksum"):
        return WatermarkPlusCompare(
            name=name,
            inclusive=True,
            compare="full" if name == "watermark_full_compare" else "checksum",
            every=cfg.compare_every,
            top_width=cfg.top_width,
            fanout=cfg.fanout,
            leaf_width=cfg.leaf_width,
        )
    if name == "cdc":
        return Cdc(name=name, guarded=True)
    if name == "cdc_unguarded":
        return Cdc(name=name, guarded=False)
    raise ValueError(f"unknown strategy {name!r}; known: {', '.join(STRATEGY_NAMES)}")
