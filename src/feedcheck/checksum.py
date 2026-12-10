"""Row hashing and the checksum-bucket compare with bisection.

Both sides summarise a key range as (row count, sum of 64-bit row hashes mod 2**64). The sum
is order independent, so the source can compute it inside one GROUP BY. Equal summaries mean
the range almost surely matches; a mismatch is split into ``fanout`` sub-ranges until a range
is at most ``leaf_width`` keys wide, and only those leaf ranges ship rows.
"""

from __future__ import annotations

import bisect as _bisect
import hashlib
from dataclasses import dataclass, field
from typing import Protocol

from feedcheck.model import Payload

MASK64 = (1 << 64) - 1

Summary = tuple[int, int]  # (row count, hash sum mod 2**64)


def row_hash(key: int, customer_id: int, status: str, amount_cents: int, updated_at: int) -> int:
    digest = hashlib.blake2b(
        f"{key}|{customer_id}|{status}|{amount_cents}|{updated_at}".encode(), digest_size=8
    ).digest()
    return int.from_bytes(digest, "big")


def payload_hash(key: int, payload: Payload) -> int:
    return row_hash(key, *payload)


class HashSum:
    """SQLite aggregate: sum of row hashes mod 2**64, as hex text (SQLite ints are signed)."""

    def __init__(self) -> None:
        self.total = 0

    def step(
        self, key: int, customer_id: int, status: str, amount_cents: int, updated_at: int
    ) -> None:
        self.total = (
            self.total + row_hash(key, customer_id, status, amount_cents, updated_at)
        ) & MASK64

    def finalize(self) -> str:
        return format(self.total, "016x")


class Side(Protocol):
    """One side of a compare: the source (through the gateway) or the sink."""

    def summaries(self, lo: int, hi: int, width: int) -> dict[int, Summary]:
        """Bucket index -> summary for keys in [lo, hi), bucket = (key - lo) // width."""
        ...

    def rows(self, lo: int, hi: int) -> dict[int, Payload]:
        """Live rows with keys in [lo, hi)."""
        ...


@dataclass
class BisectStats:
    levels: int = 0
    ranges_compared: int = 0
    leaf_ranges: list[tuple[int, int]] = field(default_factory=list)


def mismatched_ranges(src: Side, dst: Side, lo: int, hi: int, width: int) -> list[tuple[int, int]]:
    """Ranges [lo + b*width, ...) whose summaries differ between the two sides."""
    s = src.summaries(lo, hi, width)
    d = dst.summaries(lo, hi, width)
    out = []
    for b in sorted(set(s) | set(d)):
        if s.get(b) != d.get(b):
            out.append((lo + b * width, min(hi, lo + (b + 1) * width)))
    return out


def bisect(
    src: Side, dst: Side, lo: int, hi: int, top_width: int, fanout: int, leaf_width: int
) -> BisectStats:
    """Find the leaf ranges that differ. Every level re-summarises only the mismatched ranges."""
    if fanout < 2 or leaf_width < 1 or top_width < 1:
        raise ValueError("fanout >= 2, leaf_width >= 1 and top_width >= 1 are required")
    stats = BisectStats()
    frontier = mismatched_ranges(src, dst, lo, hi, top_width)
    stats.ranges_compared += 1
    stats.levels = 1
    while frontier:
        nxt: list[tuple[int, int]] = []
        for rlo, rhi in frontier:
            span = rhi - rlo
            if span <= leaf_width:
                stats.leaf_ranges.append((rlo, rhi))
                continue
            sub = max(leaf_width, -(-span // fanout))
            nxt.extend(mismatched_ranges(src, dst, rlo, rhi, sub))
            stats.ranges_compared += 1
        if nxt:
            stats.levels += 1
        frontier = nxt
    return stats


class MemorySide:
    """A compare side over an in-memory row map, with keys sorted once and hashes cached."""

    def __init__(self, rows: dict[int, Payload]) -> None:
        self._rows = rows
        self._keys = sorted(rows)
        self._hashes = [payload_hash(k, rows[k]) for k in self._keys]

    def _span(self, lo: int, hi: int) -> range:
        return range(_bisect.bisect_left(self._keys, lo), _bisect.bisect_left(self._keys, hi))

    def summaries(self, lo: int, hi: int, width: int) -> dict[int, Summary]:
        out: dict[int, Summary] = {}
        for i in self._span(lo, hi):
            b = (self._keys[i] - lo) // width
            count, total = out.get(b, (0, 0))
            out[b] = (count + 1, (total + self._hashes[i]) & MASK64)
        return out

    def rows(self, lo: int, hi: int) -> dict[int, Payload]:
        return {self._keys[i]: self._rows[self._keys[i]] for i in self._span(lo, hi)}
