# 0002. A timestamp watermark alone is not a correct load

Status: accepted, 2026-12-10

## Context
The cheapest incremental load reads rows whose `updated_at` is above the highest value seen. It reads only what changed (with an index), and it is what most teams start with.

## Decision
Treat watermark-only loading as a freshness mechanism, never as the correctness mechanism. Pair it with a periodic compare, or replace it with log-based CDC.

## Evidence (all-faults scenario, 5 seeds, `results/quick/summary.md`)
- `>` missed 99.7% of hard deletes, 69.5% of silent updates, 42.1% of late commits and 51.7% of same-second commits; 1,186.2 wrong rows per episode.
- `>=` fixed the same-second case (0.3% missed) and re-read the boundary rows: 568 duplicate deliveries per episode against 149 for `>`.
- A 2-minute lookback cut missed late commits to 32.1% and cost 14,094.4 duplicate deliveries per episode.
- None of the three can see a hard delete. They see a silent update only if a later stamped update rewrites the same row, or (for `>=` and the lookback) if the row's own stamp falls inside the re-read window (`test_ge_catches_a_silent_update_only_on_the_watermark_row_itself`).
- Hypothesis shrank each failure to a one- or two-row schedule (COUNTEREXAMPLES.md).

## Consequences
The watermark stays, because it gives 30 s median lag at little cost, but a compare or a log carries correctness.
