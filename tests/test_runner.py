from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from feedcheck.experiment import Plan, parse_names, parse_seeds, run_plan
from feedcheck.runner import RunConfig, run_episode
from feedcheck.strategies import STRATEGY_NAMES
from feedcheck.workload import SCENARIOS, generate

DETERMINISTIC = ("episodes.jsonl", "summary.json", "summary.md", "headline.md")


def test_episode_is_deterministic() -> None:
    sch = generate(replace(SCENARIOS["all_faults"], initial_rows=500, duration=3600), 1)
    assert run_episode(sch, "watermark_checksum") == run_episode(sch, "watermark_checksum")


def test_initial_load_is_not_counted_as_cost() -> None:
    sch = generate(
        replace(SCENARIOS["control"], initial_rows=500, duration=600, ops_per_second=0.0001), 0
    )
    r = run_episode(sch, "watermark_gt")
    assert (
        r.rows_read_source
        == r.rows_transferred
        == sum(r.changes.values()) - r.changes["late"] - r.changes["boundary"]
    )


def test_experiment_outputs_are_byte_identical(tmp_path: Path) -> None:
    plan = Plan(("hard_deletes", "frozen_export"), ("watermark_gt", "cdc"), (0,))
    run_plan(plan, tmp_path / "a", log=lambda _: None)
    run_plan(plan, tmp_path / "b", log=lambda _: None)
    for name in DETERMINISTIC:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_seed_and_name_parsing() -> None:
    assert parse_seeds("0-3") == (0, 1, 2, 3)
    assert parse_seeds("1,5") == (1, 5)
    assert parse_names("all", STRATEGY_NAMES) == STRATEGY_NAMES
    with pytest.raises(SystemExit):
        parse_names("nope", STRATEGY_NAMES)


@pytest.mark.delta
def test_delta_sink_gives_the_same_metrics_as_the_reference_model() -> None:
    sch = generate(
        replace(
            SCENARIOS["all_faults"],
            initial_rows=300,
            duration=1800,
            outage=300,
            frozen=300,
            reorder=600,
        ),
        2,
    )
    cfg = RunConfig()
    for strategy in STRATEGY_NAMES:
        mem = run_episode(sch, strategy, cfg, sink="memory")
        delta = run_episode(sch, strategy, cfg, sink="delta")
        assert delta.extra["delta_commits"] > 0
        delta.extra.clear()
        assert delta == mem, strategy


def test_scenario_overrides_apply_and_reject_unknown_fields() -> None:
    plan = Plan(("out_of_order",), ("cdc",), (0,), overrides=(("hot_share", "0"),))
    assert plan.scenario("out_of_order").hot_share == 0.0
    assert plan.scenario("out_of_order").reorder == SCENARIOS["out_of_order"].reorder
    with pytest.raises(SystemExit):
        Plan(("control",), ("cdc",), (0,), overrides=(("nope", "1"),)).scenario("control")
