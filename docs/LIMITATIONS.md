# Limitations

What this lab does not show, so nobody reads more into the numbers than they hold.

## Scope
- **One machine, one process.** No network partitions, no clock skew between machines, no concurrent loaders. "Delivery" is an in-process queue.
- **SQLite source.** One writer at a time and serializable transactions. Real sources have replicas, isolation levels, long-running readers and vacuum; none of that is modelled. SQLite is not a production source.
- **One table.** No foreign keys, no multi-table transactions, no ordering between tables.
- **Simulated time in whole seconds.** Timestamps have one-second resolution; finer or coarser stamps change the size of the same-second effect.
- **Synthetic workload.** Rates, shares and window lengths are chosen, not measured from any real system (DESIGN.md, section 10). The out-of-order result depends on the hot-row choice: 13 wrong rows per episode for the unguarded CDC with hot rows, 1.4 with uniform keys (`results/ablation_uniform_keys/summary.md`).

## Simplifications in the model
- **The change log is written by triggers** in the same transaction as the change. A real log-based tool reads the database's transaction log, which adds no write to the transaction; triggers do. Log retention is unlimited here; a real consumer that falls behind retention needs a new snapshot.
- **A compare happens in one simulated second.** A real compare of a large table takes minutes while the source keeps changing, so a production version re-checks a difference before repairing it.
- **Cost is rows, not time.** "Rows read at the source" counts rows the engine examined, from SQLite's query plan. It does not weigh an index lookup against a sequential scan, and it ignores I/O, locks and CPU.
- **Hashes are 64-bit.** A collision would hide a difference; the chance is ignored.
- **The frozen export is a snapshot copy** taken at the start of the window. Partial freezes (some tables, some partitions) are not modelled.
- **The heartbeat is assumed.** The source writes it every 10 s. A source owner may refuse; then the freshness monitor needs another signal.
- **Tombstones are never vacuumed.** A real sink removes them after the longest possible delivery delay.
- **No crash injection.** Crash safety is argued, not measured: the merge is idempotent and atomic per batch (one Delta commit), and the loader may replay from its last position. A crash sweep is **[NOT YET MEASURED]**.
- **Schema drift is detected, not handled.** The loader stops; evolving the sink schema is a non-goal.
- **The network block in tests patches Python's socket layer.** Native code (deltalake's Rust core) does its own I/O; the suite only hands it local paths.

## Not yet run
- The 20-seed matrix on the Delta sink (`make experiment`): **[NOT YET MEASURED]**. Expected about 95 minutes from the seed-0 crosscheck (`results/crosscheck/timing.json`).
- The GitHub Actions workflow has not run yet (the repository has not been pushed): **[NOT YET RUN]**.
- Throughput in rows per second at 1M and 10M rows was cut on purpose; rows per second on SQLite is not the finding here.
- As-of reads ("what did the copy say at 09:30?") are not implemented.
