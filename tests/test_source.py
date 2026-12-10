from __future__ import annotations

import pytest

from feedcheck.model import FaultKind, FaultWindow, LoginRefused, Op, SourceUnavailable
from feedcheck.source import Gateway, Source
from tests.helpers import DEL, INS, SIL, UPD, schedule


def test_change_log_sequence_is_change_id_plus_one() -> None:
    src = Source(schedule([]))
    for op in [
        Op(1, INS, 3, 7, "paid", 500),
        Op(2, UPD, 3, 0, "shipped", 600),
        Op(3, SIL, 1, 0, "returned", 700),
        Op(4, DEL, 2),
    ]:
        src.apply(op)
    assert len(src.changes) == 6
    for cid, info in enumerate(src.changes):
        row = src.log_row(cid)
        assert row is not None
        assert row[0] == cid + 1
        assert row[2] == info.key


def test_silent_update_keeps_the_stamp_and_late_commit_backdates_it() -> None:
    src = Source(schedule([]))
    stamp_before = src.current[1][3]
    src.apply(Op(10, SIL, 1, 0, "paid", 1))
    assert src.current[1][3] == stamp_before
    assert src.current[1][1:3] == ("paid", 1)
    src.apply(Op(20, UPD, 2, 0, "paid", 1, stamp_lag=7))
    assert src.current[2][3] == 13
    assert src.db_state() == src.current


def test_invalid_ops_are_rejected() -> None:
    src = Source(schedule([]))
    with pytest.raises(ValueError):
        src.apply(Op(1, UPD, 99, 0, "paid", 1))
    src.apply(Op(2, DEL, 1))
    with pytest.raises(ValueError):
        src.apply(Op(3, INS, 1, 1, "new", 1))  # keys are never reused


@pytest.mark.parametrize(("indexed", "full_scan"), [(True, False), (False, True)])
def test_watermark_query_uses_the_index_only_when_it_exists(indexed: bool, full_scan: bool) -> None:
    gw = Gateway(Source(schedule([]), index_updated_at=indexed), ())
    assert gw.full_scan("SELECT id FROM orders WHERE updated_at > ?", (0,)) is full_scan


@pytest.mark.parametrize(("indexed", "examined"), [(True, 9), (False, 50)])
def test_rows_read_counts_rows_examined_not_rows_returned(indexed: bool, examined: int) -> None:
    gw = Gateway(Source(schedule([], initial=50), index_updated_at=indexed), ())
    # initial stamps are -101 .. -150, so keys 1..9 have updated_at > -110
    read = gw.select_rows("SELECT id FROM orders WHERE updated_at > ?", (-110,), "orders")
    assert len(read.rows) == 9
    assert gw.cost.rows_transferred == 9
    assert gw.cost.rows_read == examined


def test_outage_is_transient_and_login_refused_is_not() -> None:
    gw = Gateway(
        Source(schedule([])),
        (FaultWindow(FaultKind.OUTAGE, 10, 20), FaultWindow(FaultKind.LOGIN_REFUSED, 30, 40)),
    )
    gw.open(5)
    with pytest.raises(SourceUnavailable):
        gw.open(10)
    gw.open(20)
    with pytest.raises(LoginRefused):
        gw.open(35)


def test_frozen_export_serves_the_snapshot_and_labels_its_rows_correctly() -> None:
    # Regression: the snapshot once reused the position of the last commit before it, so
    # lineage pointed at the change before that one (found by the runtime invariant).
    src = Source(schedule([]))
    gw = Gateway(src, (FaultWindow(FaultKind.FROZEN_EXPORT, 10, 20),))
    gw.on_tick_start(9)
    src.apply(Op(9, UPD, 1, 0, "paid", 555))
    gw.on_tick_start(10)
    src.apply(Op(10, UPD, 1, 0, "shipped", 777))
    sql = "SELECT id, amount_cents FROM orders WHERE id = 1"
    read = gw.select_rows(sql, (), "orders")
    assert read.rows == [(1, 555)]
    after = src.after[gw.lineage(1, read.obs_pos)]
    assert after is not None and after[2] == 555
    assert gw.heartbeat() == 0  # the frozen copy keeps the old heartbeat too
    gw.on_tick_start(20)
    assert gw.select_rows(sql, (), "orders").rows == [(1, 777)]


def test_schema_drift_window_adds_a_column() -> None:
    gw = Gateway(Source(schedule([])), (FaultWindow(FaultKind.SCHEMA_DRIFT, 7, 8),))
    before = gw.columns()
    gw.on_tick_start(7)
    assert gw.columns() == (*before, "extra_1")
