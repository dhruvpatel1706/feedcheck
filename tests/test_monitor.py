from __future__ import annotations

from dataclasses import replace

import pytest

from feedcheck.experiment import detection
from feedcheck.model import FaultKind, FaultWindow, Op
from feedcheck.runner import RunConfig, run_episode
from feedcheck.workload import SCENARIOS, generate
from tests.helpers import INS, schedule

CFG = RunConfig()


@pytest.mark.parametrize("seed", range(4))
def test_frozen_export_alarm_fires_within_one_poll_of_stale_after(seed: int) -> None:
    sc = replace(SCENARIOS["frozen_export"], initial_rows=300, duration=3600, frozen=900)
    sch = generate(sc, seed)
    r = run_episode(sch, "cdc", CFG)
    found = detection(sch, r, CFG)
    (window,) = found["windows"]
    assert window["delay"] is not None
    assert window["delay"] <= CFG.stale_after + CFG.poll_interval
    assert found["false_alarms"] == []


@pytest.mark.parametrize("seed", range(4))
def test_control_raises_no_alarm(seed: int) -> None:
    sc = replace(SCENARIOS["control"], initial_rows=300, duration=3600)
    assert run_episode(generate(sc, seed), "watermark_ge", CFG).alarms == []


def test_quiet_source_is_not_mistaken_for_a_frozen_export() -> None:
    # No business writes for an hour: the heartbeat still moves, so nothing fires.
    r = run_episode(schedule([], duration=3600), "watermark_gt", CFG)
    assert r.alarms == []


def test_outage_backs_off_alarms_once_and_recovers() -> None:
    outage = (FaultWindow(FaultKind.OUTAGE, 100, 1000),)
    r = run_episode(
        schedule([Op(500, INS, 3, 1, "new", 1), Op(1100, INS, 4, 1, "new", 1)], faults=outage),
        "cdc",
        CFG,
    )
    assert [kind for _, kind in r.alarms] == ["source_unavailable"]
    assert 3 <= r.failed_polls <= 6  # backoff, not one retry per minute (15 would be)
    assert r.final_mismatched_rows == 0


def test_login_refused_stops_the_loader_without_retrying() -> None:
    refused = (FaultWindow(FaultKind.LOGIN_REFUSED, 100, 200),)
    r = run_episode(schedule([Op(500, INS, 3, 1, "new", 1)], faults=refused), "cdc", CFG)
    assert r.alarms == [(120, "login_refused")]
    assert (r.polls, r.failed_polls) == (3, 1)
    assert r.final_mismatched_rows == 1  # a person has to act; the loader does not guess


def test_same_window_as_an_outage_recovers_on_its_own() -> None:
    # The two error classes need different handling: the same window read as a refused login
    # stops the loader for good, read as "unavailable" it heals after the window.
    ops = [Op(500, INS, 3, 1, "new", 1)]
    as_outage = run_episode(
        schedule(ops, faults=(FaultWindow(FaultKind.OUTAGE, 100, 200),)), "cdc", CFG
    )
    assert as_outage.final_mismatched_rows == 0


def test_schema_drift_alarms_and_fails_closed() -> None:
    drift = (FaultWindow(FaultKind.SCHEMA_DRIFT, 130, 131),)
    r = run_episode(schedule([Op(200, INS, 3, 1, "new", 1)], faults=drift), "cdc", CFG)
    assert r.alarms == [(180, "schema_drift")]
    assert r.polls == 4  # 0, 60, 120, 180: then the loader stops instead of guessing
    assert r.final_mismatched_rows == 1
