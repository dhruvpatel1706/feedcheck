"""Sinks: an idempotent merge by key and version, with tombstones.

``MemorySink`` is the reference model and the oracle for measurement. ``DeltaSink`` runs the
same merge as a Delta Lake MERGE through the ``deltalake`` package. ``MirroredSink`` writes
both and fails the run the moment they disagree, so every Delta episode is checked.

Merge rule (guarded): a row is written only if its version is newer than the stored one.
Deletes are stored as tombstones carrying their version, so a stale upsert that arrives after
a delete cannot bring the row back. Replaying a batch is therefore a no-op.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from feedcheck.model import Batch, Change, Payload


@dataclass(frozen=True, slots=True)
class SinkRow:
    version: int
    deleted: bool
    payload: Payload | None
    cid: int


@dataclass(frozen=True, slots=True)
class ApplyResult:
    offered: int  # rows offered to MERGE after collapsing the batch to one row per key
    written: int  # rows inserted or updated
    accepted: tuple[bool, ...]  # per offered row, in key order


def collapse(changes: tuple[Change, ...] | list[Change], guarded: bool) -> list[Change]:
    """One row per key, as MERGE requires.

    Guarded: the highest version wins. Unguarded: the last arrival wins (log order inside a
    CDC batch). Returned in key order so every sink sees the same sequence.
    """
    best: dict[int, Change] = {}
    for ch in changes:
        cur = best.get(ch.key)
        if cur is None or not guarded or ch.version > cur.version:
            best[ch.key] = ch
    return [best[k] for k in sorted(best)]


class Sink(Protocol):
    guarded: bool

    @property
    def rows_scanned(self) -> int: ...

    def apply(self, batch: Batch) -> ApplyResult: ...

    def live(self) -> dict[int, Payload]: ...


@dataclass
class MemorySink:
    guarded: bool = True
    rows: dict[int, SinkRow] = field(default_factory=dict)
    writes: int = 0
    rows_scanned: int = 0

    def apply(self, batch: Batch) -> ApplyResult:
        offered = collapse(batch.changes, self.guarded)
        accepted = []
        for ch in offered:
            cur = self.rows.get(ch.key)
            ok = cur is None or not self.guarded or ch.version > cur.version
            if ok:
                self.rows[ch.key] = SinkRow(ch.version, ch.deleted, ch.payload, ch.cid)
            accepted.append(ok)
        written = sum(accepted)
        self.writes += written
        return ApplyResult(len(offered), written, tuple(accepted))

    def live(self) -> dict[int, Payload]:
        out = {k: r.payload for k, r in self.rows.items() if not r.deleted and r.payload}
        self.rows_scanned += len(out)
        return out

    def state(self) -> dict[int, Payload | None]:
        return {k: (None if r.deleted else r.payload) for k, r in self.rows.items()}


def _arrow_schema() -> Any:
    import pyarrow as pa

    return pa.schema(
        [
            ("id", pa.int64()),
            ("customer_id", pa.int64()),
            ("status", pa.string()),
            ("amount_cents", pa.int64()),
            ("updated_at", pa.int64()),
            ("_version", pa.int64()),
            ("_deleted", pa.bool_()),
            ("_cid", pa.int64()),
        ]
    )


class DeltaSink:
    """The same merge as ``MemorySink``, as one Delta Lake MERGE per batch."""

    def __init__(self, path: Path, guarded: bool = True) -> None:
        import pyarrow as pa
        from deltalake import DeltaTable, write_deltalake

        self.guarded = guarded
        self.path = path
        self.rows_scanned = 0
        self.writes = 0
        self.commits = 0
        self._schema = _arrow_schema()
        write_deltalake(str(path), pa.Table.from_pylist([], schema=self._schema), mode="error")
        self.dt = DeltaTable(str(path))

    def _table(self, changes: list[Change]) -> Any:
        import pyarrow as pa

        cols: dict[str, list[Any]] = {name: [] for name in self._schema.names}
        for ch in changes:
            p = ch.payload
            cols["id"].append(ch.key)
            cols["customer_id"].append(p[0] if p else None)
            cols["status"].append(p[1] if p else None)
            cols["amount_cents"].append(p[2] if p else None)
            cols["updated_at"].append(p[3] if p else None)
            cols["_version"].append(ch.version)
            cols["_deleted"].append(ch.deleted)
            cols["_cid"].append(ch.cid)
        return pa.Table.from_pydict(cols, schema=self._schema)

    def apply(self, batch: Batch) -> ApplyResult:
        offered = collapse(batch.changes, self.guarded)
        if not offered:
            return ApplyResult(0, 0, ())
        merger = self.dt.merge(
            source=self._table(offered),
            predicate="t.id = s.id",
            source_alias="s",
            target_alias="t",
        )
        if self.guarded:
            merger = merger.when_matched_update_all(predicate="s._version > t._version")
        else:
            merger = merger.when_matched_update_all()
        metrics = merger.when_not_matched_insert_all().execute()
        written = int(metrics["num_target_rows_inserted"]) + int(metrics["num_target_rows_updated"])
        self.writes += written
        if written:
            self.commits += 1
        # Delta reports counts, not which rows; per-row acceptance comes from the model.
        return ApplyResult(len(offered), written, ())

    def _read(self, live_only: bool) -> Any:
        filters = [("_deleted", "=", False)] if live_only else None
        return self.dt.to_pyarrow_table(filters=filters, engine="datafusion")

    def live(self) -> dict[int, Payload]:
        t = self._read(live_only=True).to_pydict()
        out = {
            int(k): (int(c), str(s), int(a), int(u))
            for k, c, s, a, u in zip(
                t["id"],
                t["customer_id"],
                t["status"],
                t["amount_cents"],
                t["updated_at"],
                strict=True,
            )
        }
        self.rows_scanned += len(out)
        return out

    def all_rows(self) -> dict[int, SinkRow]:
        t = self._read(live_only=False).to_pydict()
        out: dict[int, SinkRow] = {}
        for i, k in enumerate(t["id"]):
            if int(k) in out:
                raise AssertionError(f"Delta sink holds two rows for key {k}")
            payload = None
            if not t["_deleted"][i]:
                payload = (
                    int(t["customer_id"][i]),
                    str(t["status"][i]),
                    int(t["amount_cents"][i]),
                    int(t["updated_at"][i]),
                )
            out[int(k)] = SinkRow(
                int(t["_version"][i]), bool(t["_deleted"][i]), payload, int(t["_cid"][i])
            )
        return out

    def files(self) -> int:
        return len(self.dt.file_uris())


class MirroredSink:
    """Delta is the sink the loader reads and writes; the model checks it on every batch."""

    def __init__(self, delta: DeltaSink, model: MemorySink) -> None:
        if delta.guarded != model.guarded:
            raise ValueError("delta and model must use the same merge rule")
        self.delta = delta
        self.model = model
        self.guarded = delta.guarded

    @property
    def rows_scanned(self) -> int:
        return self.delta.rows_scanned

    def apply(self, batch: Batch) -> ApplyResult:
        expected = self.model.apply(batch)
        got = self.delta.apply(batch)
        if got.written != expected.written:
            raise AssertionError(
                f"batch {batch.batch_id}: Delta wrote {got.written} rows, model {expected.written}"
            )
        return expected

    def live(self) -> dict[int, Payload]:
        return self.delta.live()

    def verify(self) -> None:
        got = self.delta.all_rows()
        if got != self.model.rows:
            diff = sorted(
                k for k in set(got) | set(self.model.rows) if got.get(k) != self.model.rows.get(k)
            )
            raise AssertionError(f"Delta and model disagree on {len(diff)} keys, e.g. {diff[:5]}")
