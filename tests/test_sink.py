from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from hypothesis import find, given, settings
from hypothesis import strategies as st

from feedcheck.model import STATUSES, Batch, Change
from feedcheck.sink import DeltaSink, MemorySink, collapse


@st.composite
def change_lists(draw: st.DrawFn, unique_versions: bool = False) -> list[list[Change]]:
    """Batches of changes on a few keys. Versions are unique per key when asked."""
    n_batches = draw(st.integers(1, 6))
    used: set[tuple[int, int]] = set()
    batches = []
    for _ in range(n_batches):
        batch = []
        for _ in range(draw(st.integers(0, 5))):
            key = draw(st.integers(1, 4))
            version = draw(st.integers(1, 30))
            if unique_versions and (key, version) in used:
                continue
            used.add((key, version))
            deleted = draw(st.booleans())
            payload = None if deleted else (1, draw(st.sampled_from(STATUSES)), version, version)
            batch.append(Change(key, version, deleted, payload, version))
        batches.append(batch)
    return batches


def apply_all(sink: MemorySink | DeltaSink, batches: list[list[Change]]) -> None:
    for i, b in enumerate(batches):
        sink.apply(Batch(i, 0, tuple(b)))


def test_guard_rejects_stale_rows_and_tombstones_block_resurrection() -> None:
    sink = MemorySink(guarded=True)
    sink.apply(Batch(0, 0, (Change(1, 5, False, (1, "new", 1, 1), 5),)))
    sink.apply(Batch(1, 0, (Change(1, 9, True, None, 9),)))
    res = sink.apply(Batch(2, 0, (Change(1, 7, False, (1, "paid", 2, 2), 7),)))
    assert res.written == 0
    assert sink.live() == {}
    assert sink.rows[1].deleted


def test_collapse_keeps_the_newest_version_or_the_last_arrival() -> None:
    a = Change(1, 5, False, (1, "new", 1, 1), 5)
    b = Change(1, 3, False, (1, "paid", 1, 1), 3)
    assert collapse([a, b], guarded=True) == [a]
    assert collapse([a, b], guarded=False) == [b]


@given(change_lists(), st.data())
def test_replaying_any_batch_later_changes_nothing(
    batches: list[list[Change]], data: st.DataObject
) -> None:
    once = MemorySink()
    apply_all(once, batches)
    i = data.draw(st.integers(0, len(batches) - 1))
    j = data.draw(st.integers(i + 1, len(batches)))
    replayed = MemorySink()
    apply_all(replayed, [*batches[:j], batches[i], *batches[j:]])
    assert replayed.rows == once.rows


@given(change_lists(unique_versions=True), st.randoms(use_true_random=False))
def test_guarded_merge_does_not_depend_on_arrival_order(batches: list[list[Change]], rnd) -> None:  # type: ignore[no-untyped-def]
    ordered = MemorySink()
    apply_all(ordered, batches)
    shuffled = list(batches)
    rnd.shuffle(shuffled)
    other = MemorySink()
    apply_all(other, shuffled)
    assert other.state() == ordered.state()


def test_unguarded_merge_breaks_under_a_late_replay() -> None:
    def breaks(batches: list[list[Change]]) -> bool:
        once = MemorySink(guarded=False)
        apply_all(once, batches)
        again = MemorySink(guarded=False)
        apply_all(again, [*batches, batches[0]])
        return again.state() != once.state()

    example = find(change_lists(), breaks, settings=settings(database=None, derandomize=True))
    assert len(example) >= 2


@pytest.mark.delta
@settings(max_examples=12)
@given(change_lists(), st.booleans())
def test_delta_merge_matches_the_model(batches: list[list[Change]], guarded: bool) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        delta = DeltaSink(Path(tmp) / "t", guarded=guarded)
        model = MemorySink(guarded=guarded)
        for i, b in enumerate(batches):
            batch = Batch(i, 0, tuple(b))
            assert delta.apply(batch).written == model.apply(batch).written
        assert delta.all_rows() == model.rows
        assert delta.live() == model.live()


@pytest.mark.delta
def test_delta_replay_writes_nothing_and_adds_no_commit(tmp_path: Path) -> None:
    sink = DeltaSink(tmp_path / "t")
    batch = Batch(0, 0, (Change(1, 2, False, (1, "new", 1, 1), 2), Change(2, 2, True, None, 2)))
    assert sink.apply(batch).written == 2
    version = sink.dt.version()
    assert sink.apply(batch).written == 0
    assert sink.dt.version() == version


@pytest.mark.delta
def test_raw_merge_with_two_rows_for_one_new_key_is_unsafe(tmp_path: Path) -> None:
    # Found while probing the deltalake API: a MERGE source with two rows for one key that
    # is not in the target yet inserted both rows (deltalake 1.7.0). DeltaSink collapses
    # each batch first. Either outcome below means "never hand MERGE duplicate keys".
    sink = DeltaSink(tmp_path / "raw")
    dupes = [Change(7, 1, False, (1, "new", 1, 1), 1), Change(7, 2, False, (1, "paid", 2, 2), 2)]
    raw = (
        sink.dt.merge(
            source=sink._table(dupes), predicate="t.id = s.id", source_alias="s", target_alias="t"
        )
        .when_matched_update_all(predicate="s._version > t._version")
        .when_not_matched_insert_all()
    )
    try:
        raw.execute()
    except Exception:
        pass
    else:
        ids = sink._read(live_only=False).column("id").to_pylist()
        assert ids.count(7) == 2
    safe = DeltaSink(tmp_path / "safe")
    safe.apply(Batch(0, 0, tuple(dupes)))
    assert safe.all_rows()[7].version == 2
    assert safe._read(live_only=False).num_rows == 1
