from __future__ import annotations

from dataclasses import replace

import pytest
from hypothesis import given

from feedcheck.counterexamples import steps
from feedcheck.model import OpKind, Schedule
from feedcheck.source import Source
from feedcheck.workload import SCENARIOS, compile_steps, generate


def small(name: str) -> Schedule:
    return generate(replace(SCENARIOS[name], initial_rows=300, duration=3600), 3)


def apply_all(sch: Schedule) -> Source:
    src = Source(sch)
    for op in sch.ops:
        src.apply(op)
    return src


def test_generate_is_deterministic_per_seed() -> None:
    sc = replace(SCENARIOS["all_faults"], initial_rows=200, duration=1800)
    assert generate(sc, 1) == generate(sc, 1)
    assert generate(sc, 1) != generate(sc, 2)


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_every_scenario_generates_a_valid_schedule(name: str) -> None:
    sch = small(name)
    assert [(o.tick, o.after_read) for o in sch.ops] == sorted(
        (o.tick, o.after_read) for o in sch.ops
    )
    assert all(0 < w.start < w.end <= sch.duration for w in sch.faults)
    src = apply_all(sch)
    assert src.db_state() == src.current


def test_boundary_commits_straddle_a_read() -> None:
    sch = small("boundary")
    reads = [o for o in sch.ops if o.after_read]
    assert reads, "the boundary scenario must contain same-second commits"
    for op in reads:
        assert op.tick % 60 == 0
        assert any(o.tick == op.tick and not o.after_read for o in sch.ops)


def test_full_size_shares_are_close_to_the_scenario() -> None:
    sch = generate(SCENARIOS["all_faults"], 0)
    ops = sch.ops
    deletes = sum(o.kind is OpKind.DELETE for o in ops) / len(ops)
    updates = [o for o in ops if o.kind in (OpKind.UPDATE, OpKind.SILENT_UPDATE)]
    silent = sum(o.kind is OpKind.SILENT_UPDATE for o in updates) / len(updates)
    assert 0.08 < deletes < 0.12
    assert 0.08 < silent < 0.12
    assert len(sch.faults) == 3


@given(steps())
def test_compiled_steps_always_form_a_valid_schedule(s: list) -> None:  # type: ignore[type-arg]
    sch = compile_steps(s)
    src = apply_all(sch)
    assert src.db_state() == src.current
    for op in sch.ops:
        if op.stamp_lag:
            assert op.tick - op.stamp_lag >= 1
