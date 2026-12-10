from __future__ import annotations

import pytest
from hypothesis import given

from feedcheck.counterexamples import SMALL, build, steps
from feedcheck.model import FaultKind, FaultWindow, Op
from feedcheck.source import Gateway, Source
from feedcheck.strategies import STRATEGY_NAMES, StrategyConfig, make_strategy
from tests.helpers import DEL, INS, SIL, UPD, run

CATCH_ALL = ("watermark_full_compare", "watermark_checksum", "cdc", "cdc_unguarded")


@pytest.mark.parametrize("strategy", STRATEGY_NAMES)
def test_hard_delete(strategy: str) -> None:
    r = run([Op(1, DEL, 1)], strategy)
    if strategy in CATCH_ALL:
        assert r.final_mismatched_rows == 0
    else:
        assert r.final_mismatched_rows == 1
        assert r.missed["delete"] == 1


@pytest.mark.parametrize("strategy", STRATEGY_NAMES)
def test_silent_update(strategy: str) -> None:
    # Row 20 is stamped 19 s before the watermark row (row 1): outside every re-read window.
    r = run([Op(1, SIL, 20, 0, "paid", 9)], strategy, initial=20)
    expected_wrong = 0 if strategy in CATCH_ALL else 1
    assert r.final_mismatched_rows == expected_wrong
    assert r.missed["silent_update"] == expected_wrong


def test_ge_catches_a_silent_update_only_on_the_watermark_row_itself() -> None:
    # Row 1 holds the highest stamp, so `>=` re-reads it every poll and sees the change.
    assert run([Op(1, SIL, 1, 0, "paid", 9)], "watermark_ge").final_mismatched_rows == 0
    assert run([Op(1, SIL, 1, 0, "paid", 9)], "watermark_gt").final_mismatched_rows == 1


def late_below_watermark(lag: int, read_at: int) -> list[Op]:
    """A row stamped `lag` seconds before it commits, one second after a read."""
    return [Op(read_at, INS, 3, 1, "new", 1), Op(read_at + 1, INS, 4, 1, "new", 1, stamp_lag=lag)]


@pytest.mark.parametrize("strategy", STRATEGY_NAMES)
def test_late_commit_below_the_watermark(strategy: str) -> None:
    r = run(late_below_watermark(lag=4, read_at=5), strategy)
    caught = strategy in CATCH_ALL or strategy == "watermark_lookback"
    assert r.final_mismatched_rows == (0 if caught else 1)


def test_lookback_misses_a_commit_later_than_its_window() -> None:
    cfg_lookback = SMALL.strategy.lookback
    r = run(late_below_watermark(lag=cfg_lookback + 5, read_at=20), "watermark_lookback")
    assert r.final_mismatched_rows == 1
    assert r.missed["late"] == 1


def test_same_second_commit_gt_misses_ge_rereads() -> None:
    ops = [Op(5, INS, 3, 1, "new", 1), Op(5, INS, 4, 1, "new", 1, after_read=True)]
    gt = run(ops, "watermark_gt")
    ge = run(ops, "watermark_ge")
    assert gt.final_mismatched_rows == 1 and gt.missed["boundary"] == 1
    assert ge.final_mismatched_rows == 0
    assert ge.duplicates >= 1  # row 3 is read again because it shares the watermark second


def test_compare_repairs_at_the_next_compare_and_cdc_at_the_next_poll() -> None:
    compare = run([Op(1, DEL, 1)], "watermark_full_compare")
    cdc = run([Op(1, DEL, 1)], "cdc")
    assert compare.lag_hist_by_kind["delete"] == {SMALL.strategy.compare_every - 1: 1}
    assert cdc.lag_hist_by_kind["delete"] == {SMALL.poll_interval - 1: 1}


def test_full_compare_reads_every_row_once_per_compare() -> None:
    ge = run([Op(1, DEL, 1)], "watermark_ge", initial=100)
    full = run([Op(1, DEL, 1)], "watermark_full_compare", initial=100)
    assert full.compares == 1
    assert full.rows_read_source - ge.rows_read_source == 99
    assert full.rows_transferred - ge.rows_transferred == 99


def test_checksum_transfers_less_but_still_reads_every_row() -> None:
    ops = [Op(1, DEL, 10), Op(2, SIL, 150, 0, "paid", 5), Op(3, DEL, 151)]
    full = run(ops, "watermark_full_compare", initial=200)
    chk = run(ops, "watermark_checksum", initial=200)
    ge = run(ops, "watermark_ge", initial=200)
    assert full.final_mismatched_rows == chk.final_mismatched_rows == 0
    assert chk.rows_transferred - ge.rows_transferred < full.rows_transferred - ge.rows_transferred
    assert chk.rows_read_source - ge.rows_read_source >= 197  # one full pass, then the ranges
    assert chk.hashes_transferred > 0


def test_cdc_without_the_sequence_guard_breaks_on_reordering() -> None:
    ops = [Op(1, INS, 3, 1, "new", 1), Op(6, UPD, 3, 0, "paid", 2)]
    reorder = (FaultWindow(FaultKind.REORDER, 1, 400),)
    guarded = run(ops, "cdc", faults=reorder)
    unguarded = run(ops, "cdc_unguarded", faults=reorder)
    assert guarded.final_mismatched_rows == 0
    assert unguarded.final_mismatched_rows == 1
    assert unguarded.batches_delayed + unguarded.batches_duplicated > 0


def test_unknown_strategy_is_rejected() -> None:
    with pytest.raises(ValueError):
        make_strategy("nope", StrategyConfig())


@given(steps())
def test_watermark_never_moves_backward(s: list) -> None:  # type: ignore[type-arg]
    sch = build(s)
    for name in ("watermark_gt", "watermark_ge", "watermark_lookback"):
        source = Source(sch)
        gw = Gateway(source, sch.faults)
        strategy = make_strategy(name, SMALL.strategy)
        by_tick: dict[int, list[Op]] = {}
        for op in sch.ops:
            by_tick.setdefault(op.tick, []).append(op)
        for tick in range(sch.duration + 1):
            for op in by_tick.get(tick, []):
                if not op.after_read:
                    source.apply(op)
            if tick % SMALL.poll_interval == 0:
                strategy.poll(gw, source_view := _NoSink(), tick)
                del source_view
            for op in by_tick.get(tick, []):
                if op.after_read:
                    source.apply(op)
        history = strategy.wm_history  # type: ignore[attr-defined]
        assert history == sorted(history)


class _NoSink:
    def live(self) -> dict:  # type: ignore[type-arg]
        return {}
