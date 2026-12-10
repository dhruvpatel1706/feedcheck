# 0004. Delta Lake is the sink; an in-memory model checks it every batch

Status: accepted, 2026-12-10

## Context
A custom Parquet merge invites the question "why not Delta MERGE?". But Delta MERGE through the `deltalake` package costs a few milliseconds per commit, and the property tests run thousands of small episodes.

## Decision
- `DeltaSink` runs the merge as one Delta Lake MERGE per batch (`deltalake` 1.7.0, wheel installed on Python 3.12).
- `MemorySink` implements the same rule in Python and is the oracle: it knows which rows each merge accepted, which Delta's metrics do not report.
- `MirroredSink` writes both, compares the written-row counts after every batch and compares the full tables at the end; any difference fails the run.
- Fast experiments and most property tests use the reference sink; the crosscheck runs the same cells on Delta and requires identical metrics.

## Consequences
- 63 of 63 seed-0 cells gave identical metrics on Delta and on the model (`results/crosscheck/same_metrics.txt`).
- A Delta episode took a median 4.63 s here against 0.30 s on the model (`results/crosscheck/timing.json`, `results/quick/timing.json`), so the 20-seed Delta run is a job for a quiet machine (about 95 minutes).
- Probing the API first found that a MERGE whose source holds two rows for a new key inserted both. The collapse step exists because of that; `test_raw_merge_with_two_rows_for_one_new_key_is_unsafe` pins it.
