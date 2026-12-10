from __future__ import annotations

import sqlite3

from hypothesis import given
from hypothesis import strategies as st

from feedcheck.checksum import HashSum, MemorySide, bisect, payload_hash
from feedcheck.model import STATUSES, Payload

payloads = st.tuples(
    st.integers(1, 9), st.sampled_from(STATUSES), st.integers(0, 50), st.integers(-5, 50)
)
tables = st.dictionaries(st.integers(1, 400), payloads, max_size=120)


def sqlite_summaries(
    rows: dict[int, Payload], lo: int, hi: int, width: int
) -> dict[int, tuple[int, int]]:
    conn = sqlite3.connect(":memory:")
    conn.create_aggregate("fc_hash", 5, HashSum)  # type: ignore[arg-type]
    conn.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INT, status TEXT, "
        "amount_cents INT, updated_at INT)"
    )
    conn.executemany(
        "INSERT INTO orders VALUES (?, ?, ?, ?, ?)", [(k, *p) for k, p in rows.items()]
    )
    out = conn.execute(
        "SELECT (id - ?) / ? AS b, count(*), fc_hash(id, customer_id, status, amount_cents, "
        "updated_at) FROM orders WHERE id >= ? AND id < ? GROUP BY b",
        (lo, width, lo, hi),
    ).fetchall()
    return {int(b): (int(c), int(h, 16)) for b, c, h in out}


@given(tables, st.integers(1, 64), st.integers(0, 200))
def test_sqlite_aggregate_matches_the_in_memory_side(
    rows: dict[int, Payload], width: int, lo: int
) -> None:
    hi = lo + 300
    assert sqlite_summaries(rows, lo, hi, width) == MemorySide(rows).summaries(lo, hi, width)


def test_row_hash_depends_on_every_column() -> None:
    base = payload_hash(1, (1, "new", 5, 9))
    assert base != payload_hash(2, (1, "new", 5, 9))
    assert base != payload_hash(1, (2, "new", 5, 9))
    assert base != payload_hash(1, (1, "paid", 5, 9))
    assert base != payload_hash(1, (1, "new", 6, 9))
    assert base != payload_hash(1, (1, "new", 5, 10))


@given(tables, tables, st.sampled_from([(4, 2, 2), (16, 2, 4), (64, 4, 16), (8, 8, 1)]))
def test_bisection_finds_exactly_the_rows_a_full_compare_finds(
    src: dict[int, Payload], drift: dict[int, Payload], shape: tuple[int, int, int]
) -> None:
    # The sink is the source with some rows changed, some deleted and some extra.
    dst = dict(src)
    for k, p in drift.items():
        if k % 3 == 0:
            dst.pop(k, None)
        else:
            dst[k] = p
    top, fanout, leaf = shape
    stats = bisect(MemorySide(src), MemorySide(dst), 0, 1 << 20, top, fanout, leaf)
    found = set()
    for lo, hi in stats.leaf_ranges:
        assert hi - lo <= leaf
        found |= {k for k in range(lo, hi) if src.get(k) != dst.get(k)}
    truth = {k for k in set(src) | set(dst) if src.get(k) != dst.get(k)}
    assert found == truth
