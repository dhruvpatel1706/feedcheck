"""Ground-truth bookkeeping: what the sink reflects, how late, and what it never got.

Every committed change has an id (``cid``) in commit order. Every row the sink accepts carries
the cid it reflects, so after each merge we know exactly which source changes became visible
and when. Freshness lag of a change = tick its key first reflected it (or a later change to the
same key) minus its commit tick. A change is *missed* if its key is wrong at the end of the
episode and the sink's row is older than the change.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from feedcheck.model import Batch, Change, OpKind
from feedcheck.sink import ApplyResult, MemorySink, collapse
from feedcheck.source import Source

KINDS = ("insert", "update", "silent_update", "delete", "late", "boundary")


def percentile(hist: dict[int, int], p: float) -> int | None:
    """Nearest-rank percentile of a {value: count} histogram."""
    n = sum(hist.values())
    if n == 0:
        return None
    rank = max(1, -(-int(p * n) // 100)) if p < 100 else n
    seen = 0
    for value in sorted(hist):
        seen += hist[value]
        if seen >= rank:
            return value
    return max(hist)


def _tags(kind: OpKind, late: bool, after_read: bool) -> list[str]:
    tags = [str(kind)]
    if late:
        tags.append("late")
    if after_read:
        tags.append("boundary")
    return tags


@dataclass
class Tracker:
    source: Source
    model: MemorySink
    key_cids: defaultdict[int, list[int]] = field(default_factory=lambda: defaultdict(list))
    ptr: defaultdict[int, int] = field(default_factory=lambda: defaultdict(int))
    lags: Counter[int] = field(default_factory=Counter)
    lags_by_tag: defaultdict[str, Counter[int]] = field(
        default_factory=lambda: defaultdict(Counter)
    )
    mismatched: set[int] = field(default_factory=set)
    consistent_since: int | None = None
    duplicates: int = 0
    offered: int = 0
    written: int = 0

    def reset_counters(self) -> None:
        self.duplicates = self.offered = self.written = 0

    def on_source_change(self, cid: int, tick: int) -> None:
        key = self.source.changes[cid].key
        self.key_cids[key].append(cid)
        self._recheck(key, tick)

    def offer(self, batch: Batch) -> list[Change]:
        """Collapse the batch the way the sink will, and count rows the sink already had."""
        offered = collapse(batch.changes, self.model.guarded)
        for ch in offered:
            row = self.model.rows.get(ch.key)
            if row is not None and ch.cid <= row.cid:
                self.duplicates += 1
        return offered

    def applied(self, offered: list[Change], result: ApplyResult, tick: int) -> None:
        self.offered += result.offered
        self.written += result.written
        for ch, ok in zip(offered, result.accepted, strict=True):
            if not ok:
                continue
            info = self.source.changes[ch.cid] if ch.cid >= 0 else None
            truth = self.source.after[ch.cid] if ch.cid >= 0 else None
            if info is None or info.key != ch.key or truth != (None if ch.deleted else ch.payload):
                raise AssertionError(f"lineage broken for key {ch.key}: {ch} vs {truth}")
            cids = self.key_cids[ch.key]
            i = self.ptr[ch.key]
            while i < len(cids) and cids[i] <= ch.cid:
                done = self.source.changes[cids[i]]
                if not done.initial:
                    self.lags[tick - done.tick] += 1
                    for tag in _tags(done.kind, done.late, done.after_read):
                        self.lags_by_tag[tag][tick - done.tick] += 1
                i += 1
            self.ptr[ch.key] = i
            self._recheck(ch.key, tick)

    def _recheck(self, key: int, tick: int) -> None:
        row = self.model.rows.get(key)
        sink = None if row is None or row.deleted else row.payload
        if self.source.current.get(key) != sink:
            self.mismatched.add(key)
            self.consistent_since = None
        elif key in self.mismatched:
            self.mismatched.discard(key)
            if not self.mismatched:
                self.consistent_since = tick
        elif not self.mismatched and self.consistent_since is None:
            self.consistent_since = tick

    def full_recheck(self) -> set[int]:
        """Recompute the mismatched set from scratch (end-of-run self-check)."""
        live = self.model.state()
        keys = set(self.source.current) | {k for k, v in live.items() if v is not None}
        return {k for k in keys if self.source.current.get(k) != live.get(k)}

    def tally(self) -> tuple[dict[str, int], dict[str, int]]:
        changes = dict.fromkeys(KINDS, 0)
        missed = dict.fromkeys(KINDS, 0)
        for info in self.source.changes:
            if not info.initial:
                for tag in _tags(info.kind, info.late, info.after_read):
                    changes[tag] += 1
        for key in self.mismatched:
            row = self.model.rows.get(key)
            sink_cid = row.cid if row is not None else -1
            for cid in self.key_cids[key]:
                info = self.source.changes[cid]
                if cid > sink_cid and not info.initial:
                    for tag in _tags(info.kind, info.late, info.after_read):
                        missed[tag] += 1
        return changes, missed


@dataclass
class EpisodeResult:
    scenario: str
    strategy: str
    seed: int
    changes: dict[str, int]
    missed: dict[str, int]
    final_mismatched_rows: int
    duplicates: int
    sink_writes: int
    rows_offered: int
    rows_read_source: int
    rows_transferred: int
    hashes_transferred: int
    sink_rows_scanned: int
    lag_hist: dict[int, int]
    lag_hist_by_kind: dict[str, dict[int, int]]
    lag_p50: int | None
    lag_p95: int | None
    lag_p99: int | None
    lag_max: int | None
    converged_after: int | None  # seconds from the last source change to a lasting match
    polls: int
    failed_polls: int
    compares: int
    batches_delayed: int
    batches_duplicated: int
    alarms: list[tuple[int, str]]
    final_watermark: int | None = None
    extra: dict[str, int] = field(default_factory=dict)
