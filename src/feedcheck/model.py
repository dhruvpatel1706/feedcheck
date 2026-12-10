"""Core value types shared by the simulator, the loaders and the sinks.

Time is a simulated clock in whole seconds ("ticks"). Nothing in the package reads the
wall clock, so a run is a pure function of its schedule, its strategy and its config.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

# A row's business columns, in table order: (customer_id, status, amount_cents, updated_at).
Payload = tuple[int, str, int, int]

STATUSES: tuple[str, ...] = ("new", "paid", "packed", "shipped", "returned")


class OpKind(StrEnum):
    INSERT = "insert"
    UPDATE = "update"  # the application moves updated_at
    SILENT_UPDATE = "silent_update"  # a write path that leaves updated_at alone
    DELETE = "delete"  # a hard delete: the row is gone, no tombstone at the source


class FaultKind(StrEnum):
    OUTAGE = "outage"  # the source answers "database unavailable" (transient)
    LOGIN_REFUSED = "login_refused"  # credentials rejected (permanent until a person acts)
    FROZEN_EXPORT = "frozen_export"  # reads are served from a snapshot taken at window start
    REORDER = "reorder"  # batches are delayed and re-delivered between loader and sink
    SCHEMA_DRIFT = "schema_drift"  # a column is added upstream at window start


@dataclass(frozen=True, slots=True)
class Op:
    """One committed source transaction touching one row."""

    tick: int  # simulated second at which the transaction commits
    kind: OpKind
    key: int
    customer_id: int = 0  # used by inserts; updates keep the row's customer
    status: str = "new"
    amount_cents: int = 0
    stamp_lag: int = 0  # > 0: a late commit, updated_at = tick - stamp_lag
    after_read: bool = False  # commits in the same second as a loader read, just after it

    @property
    def late(self) -> bool:
        return self.stamp_lag > 0


@dataclass(frozen=True, slots=True)
class FaultWindow:
    kind: FaultKind
    start: int  # inclusive
    end: int  # exclusive

    def active(self, tick: int) -> bool:
        return self.start <= tick < self.end


@dataclass(frozen=True, slots=True)
class Schedule:
    """Everything that happens at the source and on the wire during one episode."""

    name: str
    seed: int
    # (id, customer_id, status, amount_cents, age): age > 0 is how long before t=0 the row was
    # last stamped, so the initial load does not put every row on one timestamp.
    initial_rows: tuple[tuple[int, int, str, int, int], ...]
    ops: tuple[Op, ...]  # sorted by (tick, after_read)
    faults: tuple[FaultWindow, ...]
    duration: int  # no op commits after this tick; every fault window ends before it

    def windows(self, kind: FaultKind) -> tuple[FaultWindow, ...]:
        return tuple(w for w in self.faults if w.kind is kind)


@dataclass(frozen=True, slots=True)
class Change:
    """One row offered to the sink.

    ``version`` is what the sink's merge guard compares: the loader's read position for
    snapshot strategies, the log sequence number for CDC. ``cid`` is ground truth kept only
    for measurement: the id of the source change this row reflects. Loaders never branch on it.
    """

    key: int
    version: int
    deleted: bool
    payload: Payload | None
    cid: int


@dataclass(frozen=True, slots=True)
class Batch:
    batch_id: int
    read_tick: int
    changes: tuple[Change, ...]


class SourceUnavailable(Exception):
    """Transient: the database is down or refusing work. Retry with backoff."""


class LoginRefused(Exception):
    """Permanent until a person fixes credentials. Retrying can lock the account."""
