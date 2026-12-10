"""Small builders shared by the tests."""

from __future__ import annotations

from feedcheck.counterexamples import SMALL
from feedcheck.metrics import EpisodeResult
from feedcheck.model import FaultWindow, Op, OpKind, Schedule
from feedcheck.runner import RunConfig, run_episode

INS, UPD, SIL, DEL = OpKind.INSERT, OpKind.UPDATE, OpKind.SILENT_UPDATE, OpKind.DELETE


def schedule(
    ops: list[Op], *, initial: int = 2, faults: tuple[FaultWindow, ...] = (), duration: int = 0
) -> Schedule:
    rows = tuple((k, 1, "new", 100, 100 + k) for k in range(1, initial + 1))
    last = max([op.tick for op in ops] + [w.end for w in faults] + [duration, 0])
    return Schedule("hand", 0, rows, tuple(ops), faults, last + 5)


def run(
    ops: list[Op],
    strategy: str,
    *,
    initial: int = 2,
    faults: tuple[FaultWindow, ...] = (),
    cfg: RunConfig = SMALL,
    sink: str = "memory",
) -> EpisodeResult:
    return run_episode(schedule(ops, initial=initial, faults=faults), strategy, cfg, sink=sink)
