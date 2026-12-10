"""Properties over generated schedules (hypothesis), with every fault family enabled."""

from __future__ import annotations

import pytest
from hypothesis import given, settings

from feedcheck.counterexamples import SMALL, build, faults, steps
from feedcheck.model import FaultWindow, OpKind
from feedcheck.runner import run_episode
from feedcheck.workload import Step

INS, UPD = OpKind.INSERT, OpKind.UPDATE


@given(steps(), faults())
def test_cdc_sink_equals_source_after_any_schedule(
    s: list[Step], f: tuple[FaultWindow, ...]
) -> None:
    r = run_episode(build(s, f), "cdc", SMALL)
    assert r.final_mismatched_rows == 0
    assert all(v == 0 for v in r.missed.values())


@pytest.mark.parametrize("strategy", ["watermark_full_compare", "watermark_checksum"])
@given(s=steps(), f=faults())
def test_compare_strategies_converge_after_any_schedule(
    strategy: str, s: list[Step], f: tuple[FaultWindow, ...]
) -> None:
    assert run_episode(build(s, f), strategy, SMALL).final_mismatched_rows == 0


@given(steps((INS, UPD), late=False), faults())
def test_watermark_ge_is_correct_without_deletes_silent_updates_or_late_commits(
    s: list[Step], f: tuple[FaultWindow, ...]
) -> None:
    assert run_episode(build(s, f), "watermark_ge", SMALL).final_mismatched_rows == 0


@given(steps((INS, UPD), late=False, after_read=False), faults())
def test_watermark_gt_is_correct_when_no_commit_shares_a_read_second(
    s: list[Step], f: tuple[FaultWindow, ...]
) -> None:
    assert run_episode(build(s, f), "watermark_gt", SMALL).final_mismatched_rows == 0


@given(steps(), faults())
def test_reruns_are_identical(s: list[Step], f: tuple[FaultWindow, ...]) -> None:
    sch = build(s, f)
    assert run_episode(sch, "watermark_checksum", SMALL) == run_episode(
        sch, "watermark_checksum", SMALL
    )


@pytest.mark.delta
@settings(max_examples=8)
@given(steps(max_steps=8), faults())
def test_delta_episode_equals_memory_episode(s: list[Step], f: tuple[FaultWindow, ...]) -> None:
    sch = build(s, f)
    for strategy in ("cdc", "watermark_full_compare"):
        mem = run_episode(sch, strategy, SMALL, sink="memory")
        delta = run_episode(sch, strategy, SMALL, sink="delta")
        delta.extra.clear()
        assert delta == mem
