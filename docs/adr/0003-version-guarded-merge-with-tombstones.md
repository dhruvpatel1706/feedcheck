# 0003. Merge by key and version, with tombstones

Status: accepted, 2026-12-10

## Context
Delivery between loader and sink is at-least-once and can be reordered (retries, parallel workers, a queue). "Exactly once" is not something this pipeline can promise end to end.

## Decision
- The sink applies a row only if its version is newer than the stored one: the log sequence for CDC, the read position for snapshot strategies.
- Deletes are stored as tombstones with their version.
- Each batch is collapsed to one row per key before MERGE.
- A row with identical content but a newer version is still written.

## Consequences
- Replaying any batch at any later point changes nothing; arrival order does not matter when versions are unique (property tests in `tests/test_sink.py`).
- In the out-of-order scenario the guarded CDC ended with 0 wrong rows and the unguarded ablation with 13 per episode (`results/quick/summary.md`).
- Tombstones accumulate; a real sink would vacuum them after the longest possible delivery delay (LIMITATIONS.md).
- Writing identical rows again costs sink writes; skipping them would let a delayed older read overwrite newer data (A, B delayed, A again skipped, then B lands).
