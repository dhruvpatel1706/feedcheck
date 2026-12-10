# Your DBA said no CDC: four options, with cost and freshness

**To:** the team that owns the copy · **From:** Dhruv Patel · **Basis:** measured in feedcheck, a simulator, not on your system

## The short answer

If the copy must be right, a timestamp watermark alone is not enough. Keep the watermark for speed and add a periodic compare, or ask again for log-based CDC with the numbers below. Whichever you pick, monitor the data's age, not the job's status.

## What we measured

A 20,000-row table, about 7,200 changes in four simulated hours, a poll every minute, a compare every hour. The "all faults" run mixes hard deletes, updates that do not move `updated_at`, late commits, same-second commits, a 30-minute outage, a frozen export and out-of-order delivery. Means per four-hour run over five seeds (`results/quick/summary.md`).

| Option | Wrong rows at the end (all faults) | How fresh | Rows read at the source per 4 h (no faults / all faults) | What it needs from your DBA |
|---|---|---|---|---|
| **1. Watermark only** (`updated_at >= last`) | 1,127.6. Missed 99.7% of deletes, 69.2% of silent updates, 41.9% of late commits | 30 s median for stamped changes; deletes never arrive | 7,443.2 / 5,800.6 | an index on `updated_at` |
| **2. Watermark + hourly full compare** | 0 in 5 of 5 runs | 30 s for stamped changes; deletes p50 1,784 s, p95 3,414 s | 113,749.2 / 109,477 | a full read of the table every compare |
| **3. Watermark + hourly checksum compare** | 0 in 5 of 5 runs | same as option 2 | 113,749.2 / 168,331.8 | the database computes hashes over key ranges |
| **4. Log-based CDC** | 0 in 5 of 5 runs | deletes and silent updates p50 29 s, p95 under 60 s | 7,179.8 / 7,378.8 log rows | access to the change log and enough log retention |

Freshness for options 2 and 3 comes from the hard-deletes scenario; option 4's from the hard-deletes and silent-updates scenarios. The control run (no faults) gave every option a median lag of 30 s and a p95 of 56 s for normal, stamped changes.

## What each option really costs

1. **Watermark only** is the cheapest and the only one that is wrong by design: deletes never arrive, and an update that leaves `updated_at` alone arrives only if something later touches the same row. Using `>=` instead of `>` stops the same-second misses at the price of re-reading the rows at the boundary.
2. **Full compare** makes the copy right after every compare. Its cost is one full read of the table per compare, so it grows with table size times compare frequency: in the all-faults run, 20.6 times the rows a `>` watermark read. Pick the frequency from how stale a delete may be.
3. **Checksum compare** finds the same differences while shipping far fewer rows: 19.2% of what the full compare shipped in the all-faults run. It does **not** reduce load on the database. The first pass still reads every row, and narrowing down the differences reads some ranges again: 1.54 times the full compare's reads here, 1.14 to 2.38 times across the bucket shapes we tried (`results/sweep_checksum/sweep.md`). Choose it when the network or the destination is the bottleneck.
4. **Log-based CDC** was the only option that was both right and fresh. It read about as many rows as a `>` watermark (1.39 times in the all-faults run) because it reads changes, not tables. The cost is on the DBA's side: log access, retention, and one more consumer to watch. It must apply changes in log order: when we applied them in arrival order with out-of-order delivery, 13 rows per run ended wrong.

## Whichever you choose

- **Monitor content, not jobs.** An export can keep publishing an identical snapshot with green jobs. A heartbeat row that the source updates every few seconds let us flag a frozen export within 226 s in each of the five frozen-export runs (later, up to 1,424 s, when an outage hid the source at the same time), with no false alarms in 315 runs.
- **Treat "database unavailable" and "login refused" differently.** Back off and retry the first; stop and call a person for the second.
- **Make every write idempotent:** merge by key and version, keep deletes as tombstones. Then retries and replays are harmless.

## What I would ask the DBA for

1. An index on `updated_at` for each table we copy. Without it, every watermark poll is a full scan.
2. A small heartbeat table the source updates every few seconds, or the name of a table that always changes during business hours.
3. A window for a nightly or hourly compare, or read access to a replica for it.
4. Then, with these numbers on the table, the question again: can we read the change log for these tables only?
