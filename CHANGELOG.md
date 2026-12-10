# Changelog

## 0.1.0 - 2026-12-10

First version.

- Seeded SQLite source simulator with a trigger-written change log and a heartbeat; schedules with inserts, updates, silent updates, hard deletes, late commits and same-second commits.
- Fault windows: database unavailable (transient), login refused (permanent), frozen export, out-of-order and duplicated delivery, schema drift.
- Seven strategies: watermark `>`, `>=`, `>=` with lookback; watermark plus hourly full compare; watermark plus hourly checksum-bucket compare with bisection; log-based CDC with and without the sequence guard.
- Sinks: an in-memory reference merge and a Delta Lake MERGE sink (deltalake 1.7.0) checked against it after every batch.
- Ground-truth lineage per row: exact freshness lag per change, missed changes by kind, duplicate deliveries, and an invariant that fails the run on a mislabelled row.
- Monitor: heartbeat-based frozen-export and stale-data alarms, error classes with backoff, schema drift fails closed.
- `feedcheck` CLI and `make reproduce`: quick matrix, Delta crosscheck, checksum bucket-shape sweep, minimal counterexample search, byte-identical rerun, uniform-key ablation.
- 95 tests (14 hypothesis property tests, 5 on real Delta tables) with the network blocked.
- Fixed before release: the frozen snapshot's position was one change too early (caught by the lineage invariant); positional inserts broke under schema drift; fault windows could outlast short episodes; starting rows shared one timestamp.
