"""Minimal failing schedules, found and shrunk by hypothesis.

``SMALL`` is a scaled-down config (5-second polls, tiny buckets) so a search can try many
schedules per second. ``FAMILIES`` restrict the generated steps to one fault family each, so
each minimal example shows one cause. ``search`` is deterministic: hypothesis runs
derandomized with no example database.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from hypothesis import HealthCheck, find, settings
from hypothesis import strategies as st
from hypothesis.errors import NoSuchExample

from feedcheck.model import FaultKind, FaultWindow, OpKind, Schedule
from feedcheck.runner import RunConfig, run_episode
from feedcheck.strategies import StrategyConfig
from feedcheck.workload import Step, compile_steps

SMALL = RunConfig(
    poll_interval=5,
    heartbeat_every=1,
    stale_after=15,
    fail_alarm_after=2,
    max_backoff=20,
    reorder_max_delay_polls=3,
    reorder_dup_pct=50,
    strategy=StrategyConfig(compare_every=50, lookback=10, top_width=4, fanout=2, leaf_width=2),
)

ALL_KINDS = (OpKind.INSERT, OpKind.UPDATE, OpKind.SILENT_UPDATE, OpKind.DELETE)


def steps(
    kinds: tuple[OpKind, ...] = ALL_KINDS,
    *,
    late: bool = True,
    after_read: bool = True,
    max_steps: int = 12,
    horizon: int = 60,
    max_late: int = 12,
) -> st.SearchStrategy[list[Step]]:
    step = st.builds(
        Step,
        at=st.integers(0, horizon),
        kind=st.sampled_from(kinds),
        pick=st.integers(0, 5),
        late=st.integers(0, max_late) if late else st.just(0),
        after_read=st.booleans() if after_read else st.just(False),
        amount=st.integers(0, 9),
    )
    return st.lists(step, max_size=max_steps)


def faults(
    kinds: tuple[FaultKind, ...] = (FaultKind.OUTAGE, FaultKind.FROZEN_EXPORT, FaultKind.REORDER),
    horizon: int = 120,
) -> st.SearchStrategy[tuple[FaultWindow, ...]]:
    window = st.builds(
        lambda kind, start, length: FaultWindow(kind, start, start + length),
        st.sampled_from(kinds),
        st.integers(1, horizon),
        st.integers(1, 60),
    )
    return st.lists(window, max_size=3).map(tuple)


def build(steps_: list[Step], faults_: tuple[FaultWindow, ...] = (), initial: int = 2) -> Schedule:
    return compile_steps(steps_, initial=initial, poll_interval=SMALL.poll_interval, faults=faults_)


@dataclass(frozen=True)
class Family:
    name: str
    strategy: str
    question: str
    kinds: tuple[OpKind, ...]
    late: bool = False
    after_read: bool = False
    reorder: bool = False
    max_late: int = 12


FAMILIES: tuple[Family, ...] = (
    Family(
        "hard_delete",
        "watermark_gt",
        "Can watermark (>) miss a hard delete?",
        (OpKind.INSERT, OpKind.UPDATE, OpKind.DELETE),
    ),
    Family(
        "silent_update",
        "watermark_gt",
        "Can watermark (>) miss an update?",
        (OpKind.INSERT, OpKind.UPDATE, OpKind.SILENT_UPDATE),
    ),
    Family(
        "late_commit",
        "watermark_gt",
        "Can watermark (>) miss a late commit?",
        (OpKind.INSERT, OpKind.UPDATE),
        late=True,
    ),
    Family(
        "boundary_gt",
        "watermark_gt",
        "Can watermark (>) miss a same-second commit?",
        (OpKind.INSERT, OpKind.UPDATE),
        after_read=True,
    ),
    Family(
        "boundary_ge",
        "watermark_ge",
        "Can watermark (>=) miss a same-second commit?",
        (OpKind.INSERT, OpKind.UPDATE),
        after_read=True,
    ),
    Family(
        "late_commit_lookback",
        "watermark_lookback",
        "Can watermark with a 10 s lookback miss a commit up to 30 s late?",
        (OpKind.INSERT, OpKind.UPDATE),
        late=True,
        max_late=30,
    ),
    Family(
        "reorder_unguarded",
        "cdc_unguarded",
        "Can CDC without the sequence guard end wrong when batches arrive out of order?",
        (OpKind.INSERT, OpKind.UPDATE, OpKind.DELETE),
        reorder=True,
    ),
    Family(
        "reorder_guarded",
        "cdc",
        "Can CDC with the sequence guard end wrong when batches arrive out of order?",
        ALL_KINDS,
        late=True,
        after_read=True,
        reorder=True,
    ),
)


def _search_space(family: Family) -> st.SearchStrategy[tuple[list[Step], tuple[FaultWindow, ...]]]:
    s = steps(
        family.kinds, late=family.late, after_read=family.after_read, max_late=family.max_late
    )
    if family.reorder:
        return st.tuples(s, st.just((FaultWindow(FaultKind.REORDER, 1, 400),)))
    return st.tuples(s, st.just(()))


def wrong_at_end(strategy: str) -> Callable[[tuple[list[Step], tuple[FaultWindow, ...]]], bool]:
    def fails(example: tuple[list[Step], tuple[FaultWindow, ...]]) -> bool:
        schedule = build(example[0], example[1])
        return run_episode(schedule, strategy, SMALL).final_mismatched_rows > 0

    return fails


def describe(schedule: Schedule, strategy: str) -> dict[str, Any]:
    """A plain record of a schedule and what the strategy left in the sink."""
    result = run_episode(schedule, strategy, SMALL)
    return {
        "initial_rows": [r[0] for r in schedule.initial_rows],
        "ops": [
            {k: (str(v) if k == "kind" else v) for k, v in asdict(op).items()}
            for op in schedule.ops
        ],
        "faults": [[str(w.kind), w.start, w.end] for w in schedule.faults],
        "poll_interval": SMALL.poll_interval,
        "final_mismatched_rows": result.final_mismatched_rows,
        "missed": {k: v for k, v in result.missed.items() if v},
        "duplicates": result.duplicates,
        "final_watermark": result.final_watermark,
    }


def search(family: Family, max_examples: int = 2000) -> dict[str, Any]:
    cfg = settings(
        max_examples=max_examples,
        derandomize=True,
        database=None,
        deadline=None,
        suppress_health_check=list(HealthCheck),
    )
    record: dict[str, Any] = {
        "family": family.name,
        "strategy": family.strategy,
        "question": family.question,
        "max_examples": max_examples,
    }
    try:
        example = find(_search_space(family), wrong_at_end(family.strategy), settings=cfg)
    except NoSuchExample:
        record["found"] = False
        return record
    record["found"] = True
    record["minimal"] = describe(build(example[0], example[1]), family.strategy)
    return record
