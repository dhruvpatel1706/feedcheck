"""The source: a SQLite database driven by a schedule, plus the gateway loaders read through.

``Source`` owns the system of record and the ground truth used for measurement (every
committed change gets a change id, ``cid``, in commit order). ``Gateway`` is the only thing a
loader can touch. It injects outages, serves frozen exports, and counts what each read costs
the source: rows the engine examined (from the query plan) and rows shipped to the loader.
"""

from __future__ import annotations

import bisect as _bisect
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from feedcheck.checksum import HashSum
from feedcheck.model import (
    FaultKind,
    FaultWindow,
    LoginRefused,
    Op,
    OpKind,
    Payload,
    Schedule,
    SourceUnavailable,
)

COLUMNS = ("id", "customer_id", "status", "amount_cents", "updated_at")

_SCHEMA = """
CREATE TABLE orders (
    id           INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL,
    status       TEXT    NOT NULL,
    amount_cents INTEGER NOT NULL,
    updated_at   INTEGER NOT NULL
);
CREATE TABLE change_log (
    seq          INTEGER PRIMARY KEY AUTOINCREMENT,
    op           TEXT    NOT NULL,
    id           INTEGER NOT NULL,
    customer_id  INTEGER,
    status       TEXT,
    amount_cents INTEGER,
    updated_at   INTEGER
);
CREATE TRIGGER orders_log_insert AFTER INSERT ON orders BEGIN
    INSERT INTO change_log (op, id, customer_id, status, amount_cents, updated_at)
    VALUES ('I', NEW.id, NEW.customer_id, NEW.status, NEW.amount_cents, NEW.updated_at);
END;
CREATE TRIGGER orders_log_update AFTER UPDATE ON orders BEGIN
    INSERT INTO change_log (op, id, customer_id, status, amount_cents, updated_at)
    VALUES ('U', NEW.id, NEW.customer_id, NEW.status, NEW.amount_cents, NEW.updated_at);
END;
CREATE TRIGGER orders_log_delete AFTER DELETE ON orders BEGIN
    INSERT INTO change_log (op, id) VALUES ('D', OLD.id);
END;
CREATE TABLE heartbeat (id INTEGER PRIMARY KEY CHECK (id = 1), beat INTEGER NOT NULL);
INSERT INTO heartbeat VALUES (1, 0);
"""


@dataclass(frozen=True, slots=True)
class ChangeInfo:
    """Ground truth for one committed change (measurement only)."""

    cid: int
    key: int
    kind: OpKind
    tick: int
    late: bool
    after_read: bool
    initial: bool


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", isolation_level=None)
    # typeshed only models one-argument aggregates; HashSum takes the five row columns.
    conn.create_aggregate("fc_hash", 5, HashSum)  # type: ignore[arg-type]
    return conn


class Source:
    def __init__(self, schedule: Schedule, *, index_updated_at: bool = True) -> None:
        self.db = _connect()
        self.db.executescript(_SCHEMA)
        if index_updated_at:
            self.db.execute("CREATE INDEX orders_updated_at ON orders (updated_at)")
        self.pos = 0  # every commit and every read takes the next position
        self.current: dict[int, Payload] = {}
        self.changes: list[ChangeInfo] = []
        self.after: list[Payload | None] = []  # the row as each change left it (None = deleted)
        self._hist_pos: dict[int, list[int]] = {}
        self._hist_cid: dict[int, list[int]] = {}
        self.columns_added = 0
        for key, customer_id, status, amount, age in schedule.initial_rows:
            self.apply(
                Op(
                    tick=0,
                    kind=OpKind.INSERT,
                    key=key,
                    customer_id=customer_id,
                    status=status,
                    amount_cents=amount,
                    stamp_lag=age,
                ),
                initial=True,
            )

    # -- writes -------------------------------------------------------------------------------
    def apply(self, op: Op, *, initial: bool = False) -> int:
        stamp = op.tick - op.stamp_lag
        prev = self.current.get(op.key)
        new: Payload | None
        if op.kind is OpKind.INSERT:
            if prev is not None or op.key in self._hist_pos:
                raise ValueError(f"insert of existing or reused key {op.key}")
            new = (op.customer_id, op.status, op.amount_cents, stamp)
            self.db.execute(
                "INSERT INTO orders (id, customer_id, status, amount_cents, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (op.key, *new),
            )
        elif prev is None:
            raise ValueError(f"{op.kind} of missing key {op.key}")
        elif op.kind is OpKind.UPDATE:
            new = (prev[0], op.status, op.amount_cents, stamp)
            self.db.execute(
                "UPDATE orders SET status = ?, amount_cents = ?, updated_at = ? WHERE id = ?",
                (op.status, op.amount_cents, stamp, op.key),
            )
        elif op.kind is OpKind.SILENT_UPDATE:
            new = (prev[0], op.status, op.amount_cents, prev[3])
            self.db.execute(
                "UPDATE orders SET status = ?, amount_cents = ? WHERE id = ?",
                (op.status, op.amount_cents, op.key),
            )
        else:
            new = None
            self.db.execute("DELETE FROM orders WHERE id = ?", (op.key,))
        cid = len(self.changes)
        self.pos += 1
        self._hist_pos.setdefault(op.key, []).append(self.pos)
        self._hist_cid.setdefault(op.key, []).append(cid)
        if new is None:
            del self.current[op.key]
        else:
            self.current[op.key] = new
        self.after.append(new)
        self.changes.append(
            ChangeInfo(cid, op.key, op.kind, op.tick, op.late, op.after_read, initial)
        )
        return cid

    def beat(self, tick: int) -> None:
        self.db.execute("UPDATE heartbeat SET beat = ? WHERE id = 1", (tick,))

    def add_column(self) -> None:
        """Schema drift: an upstream team adds a column."""
        self.columns_added += 1
        self.db.execute(f"ALTER TABLE orders ADD COLUMN extra_{self.columns_added} TEXT")

    def snapshot(self) -> sqlite3.Connection:
        copy = _connect()
        self.db.backup(copy)
        return copy

    # -- ground truth -------------------------------------------------------------------------
    def lineage(self, key: int, obs_pos: int) -> int:
        """Id of the latest change to ``key`` committed before position ``obs_pos`` (-1: none)."""
        positions = self._hist_pos.get(key)
        if not positions:
            return -1
        i = _bisect.bisect_left(positions, obs_pos) - 1
        return self._hist_cid[key][i] if i >= 0 else -1

    def log_row(self, cid: int) -> tuple[Any, ...] | None:
        """The change-log row for change ``cid`` (its sequence number is cid + 1)."""
        row = self.db.execute(
            "SELECT seq, op, id, customer_id, status, amount_cents, updated_at "
            "FROM change_log WHERE seq = ?",
            (cid + 1,),
        ).fetchone()
        return tuple(row) if row is not None else None

    def db_state(self) -> dict[int, Payload]:
        rows = self.db.execute(
            "SELECT id, customer_id, status, amount_cents, updated_at FROM orders"
        ).fetchall()
        return {int(r[0]): (int(r[1]), str(r[2]), int(r[3]), int(r[4])) for r in rows}


@dataclass
class Cost:
    rows_read: int = 0  # rows the source engine examined
    rows_transferred: int = 0  # data rows shipped to the loader
    hashes_transferred: int = 0  # (bucket, count, hash) summaries shipped to the loader
    queries: int = 0


@dataclass(frozen=True, slots=True)
class Read:
    rows: list[tuple[Any, ...]]
    version: int  # the loader's read position: what the sink's merge guard sees
    obs_pos: int  # ground truth: the position of the data actually served (frozen = older)


@dataclass
class Gateway:
    """What the loader can reach: the source through its export or replica."""

    source: Source
    faults: tuple[FaultWindow, ...]
    cost: Cost = field(default_factory=Cost)
    publication: int = 0  # the export's partition label; it moves even when content is frozen
    monitor_reads: int = 0
    _frozen: sqlite3.Connection | None = None
    _frozen_pos: int = 0
    _plans: dict[str, bool] = field(default_factory=dict)

    def on_tick_start(self, tick: int) -> None:
        frozen = any(w.kind is FaultKind.FROZEN_EXPORT and w.active(tick) for w in self.faults)
        if frozen and self._frozen is None:
            # The snapshot is a read: it takes its own position, after every commit it holds.
            self._frozen = self.source.snapshot()
            self._frozen_pos = self._next_pos()
        elif not frozen and self._frozen is not None:
            self._frozen.close()
            self._frozen = None
        for w in self.faults:
            if w.kind is FaultKind.SCHEMA_DRIFT and w.start == tick:
                self.source.add_column()

    def open(self, tick: int) -> None:
        """A loader poll starts: the connection fails the way the real source would."""
        for w in self.faults:
            if w.active(tick) and w.kind is FaultKind.LOGIN_REFUSED:
                raise LoginRefused(f"login refused at t={tick}")
            if w.active(tick) and w.kind is FaultKind.OUTAGE:
                raise SourceUnavailable(f"database unavailable at t={tick}")
        self.publication += 1

    @property
    def frozen(self) -> bool:
        return self._frozen is not None

    def _conn(self) -> sqlite3.Connection:
        return self._frozen if self._frozen is not None else self.source.db

    def _next_pos(self) -> int:
        self.source.pos += 1
        return self.source.pos

    def full_scan(self, sql: str, params: tuple[object, ...]) -> bool:
        """True when SQLite's plan scans the whole table instead of searching an index."""
        if sql not in self._plans:
            plan = self.source.db.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()
            self._plans[sql] = any(str(row[3]).startswith("SCAN") for row in plan)
        return self._plans[sql]

    def _table_rows(self, table: str) -> int:
        return int(self._conn().execute(f"SELECT count(*) FROM {table}").fetchone()[0])

    def select_rows(self, sql: str, params: tuple[object, ...], table: str) -> Read:
        version = self._next_pos()
        obs = self._frozen_pos if self._frozen is not None else version
        rows = self._conn().execute(sql, params).fetchall()
        examined = self._table_rows(table) if self.full_scan(sql, params) else len(rows)
        self.cost.rows_read += examined
        self.cost.rows_transferred += len(rows)
        self.cost.queries += 1
        return Read(rows, version, obs)

    def select_summaries(
        self, sql: str, params: tuple[object, ...], table: str, count_col: int
    ) -> Read:
        version = self._next_pos()
        obs = self._frozen_pos if self._frozen is not None else version
        rows = self._conn().execute(sql, params).fetchall()
        if self.full_scan(sql, params):
            examined = self._table_rows(table)
        else:
            examined = sum(int(r[count_col]) for r in rows)
        self.cost.rows_read += examined
        self.cost.hashes_transferred += len(rows)
        self.cost.queries += 1
        return Read(rows, version, obs)

    def lineage(self, key: int, obs_pos: int) -> int:
        return self.source.lineage(key, obs_pos)

    def heartbeat(self) -> int:
        self.monitor_reads += 1
        return int(self._conn().execute("SELECT beat FROM heartbeat").fetchone()[0])

    def columns(self, table: str = "orders") -> tuple[str, ...]:
        return tuple(str(r[1]) for r in self._conn().execute(f"PRAGMA table_info({table})"))
