# Design

feedcheck answers one question with measurements: which incremental-load strategy keeps a copy correct and fresh when the source misbehaves, and what does each one cost the source? Every number in this document comes from a file under `results/`; the file is named next to it.

## 1. Architecture

```
schedule (seeded)          source (SQLite)                 gateway                    loader
-----------------          ---------------                 -------                    ------
ops: insert, update,  ──►  orders(id, customer_id,   ──►   outage: raise             watermark > | >= | lookback
silent update, delete,     status, amount_cents,           frozen export: serve a    watermark + full compare
late commit, same-         updated_at)                     snapshot, keep publishing watermark + checksum bisection
second commit              change_log via triggers         cost: rows examined from  log-based CDC (guarded or not)
faults: outage, frozen,    heartbeat(beat)                 the query plan, rows and         │
reorder, login refused,                                    hashes shipped                   ▼
schema drift                                                                         wire (at-least-once,
                                                                                     out of order in REORDER)
monitor: heartbeat age through the same gateway,                                            │
error classes, backoff, schema check                                                        ▼
                                                                                     sink: MERGE by key, guarded
tracker (ground truth): change ids, per-change lag,                                  by version, tombstones;
missed changes by kind, duplicates, invariant checks                                 Delta Lake, checked against
                                                                                     the in-memory model
```

| File | Role |
|---|---|
| `src/feedcheck/model.py` | Value types: `Op`, `FaultWindow`, `Schedule`, `Change`, `Batch`, the two error classes |
| `src/feedcheck/workload.py` | Seeded schedule generator (`generate`) and the step compiler hypothesis uses (`compile_steps`) |
| `src/feedcheck/source.py` | The SQLite source, its change log and heartbeat, and the `Gateway` loaders read through |
| `src/feedcheck/strategies.py` | The seven strategies |
| `src/feedcheck/checksum.py` | Row hash, the SQLite aggregate `fc_hash`, bucket summaries, bisection |
| `src/feedcheck/channel.py` | The wire: immediate delivery, or delayed and duplicated batches inside a REORDER window |
| `src/feedcheck/sink.py` | `MemorySink` (reference model), `DeltaSink` (deltalake MERGE), `MirroredSink` (both, compared every batch) |
| `src/feedcheck/monitor.py` | Alarms: source unavailable, login refused, frozen export, data stale, schema drift |
| `src/feedcheck/metrics.py` | `Tracker`: ground truth, lag, missed changes, duplicates; `EpisodeResult` |
| `src/feedcheck/runner.py` | One episode on the simulated clock |
| `src/feedcheck/experiment.py` | The matrix, summaries, rendered tables, the checksum sweep |
| `src/feedcheck/counterexamples.py` | Minimal failing schedules with `hypothesis.find` |
| `src/feedcheck/cli.py` | `feedcheck experiment, sweep-checksum, counterexamples, episode, same-files, same-metrics` |

## 2. Time and order

The clock is simulated, in whole seconds. Nothing reads wall time, so a run is a function of its schedule, strategy and config, and reruns are byte-identical (`results/determinism.txt`).

Inside one second the order is fixed:

1. fault transitions (a frozen export takes its snapshot at the start of its first second; schema drift adds its column),
2. commits that land before the loader's read,
3. the heartbeat write (every 10 s),
4. the loader poll, if due (every 60 s; aligned to multiples of 60 even after a backoff),
5. deliveries that are due,
6. commits that land after the read in the same second.

Step 6 is what makes the `>` versus `>=` boundary real: a row committed in the same second as the read, just after it, carries the same `updated_at` as the newest row the read saw.

## 3. Ground truth

Every commit and every read takes the next value of one global position counter, so reads and commits are totally ordered. Each committed change gets an id (`cid`) in commit order. For any key and position, `Source.lineage` returns the id of the latest change to that key before the position.

Every row a loader emits carries the id it reflects: for a snapshot read, the lineage at the position of the data it actually saw (for a frozen export, the snapshot's position, not the read's); for CDC, the log sequence minus one. The sink stores that id with the row. That gives exact measurements:

- **Lag** of a change is the second at which its key first reflects it, or a later change to the same key, minus its commit second.
- A change is **missed** if its key is wrong at the end of the episode and the sink's row reflects an older change. One wrong key can account for several missed changes, each counted under its own kind. A change on a key that ends right (for example, inserted and deleted between two reads) is neither delivered nor missed.
- A **duplicate delivery** is a row offered to MERGE that reflects a change the sink already has. With an append-only sink each one would be a duplicate row; with this merge it is wasted work.
- **Wrong rows at end** is the number of keys whose sink row differs from the source after the source has been quiet for at least one compare cycle plus the longest delivery delay.

Three invariants run on every episode and fail it loudly: every accepted row equals the source row as its claimed change left it; the incremental set of wrong keys equals a full recheck at the end; the source's Python mirror equals the SQLite table. The first one caught a bug in my first design (see `COUNTEREXAMPLES.md`).

## 4. Strategies

| Name | Query per poll | Extra work |
|---|---|---|
| `watermark_gt` | `WHERE updated_at > :wm`; `wm` = highest stamp seen | none |
| `watermark_ge` | `WHERE updated_at >= :wm` | none |
| `watermark_lookback` | `WHERE updated_at >= :wm - 120` | none |
| `watermark_full_compare` | as `watermark_ge` | every hour: read every source row, diff against the sink plus this poll's batch, send upserts and tombstones |
| `watermark_checksum` | as `watermark_ge` | every hour: bucket summaries of 64 keys, bisect mismatches by 4 down to 16-key leaves, ship only leaf rows |
| `cdc` | `change_log WHERE seq > :last` | none |
| `cdc_unguarded` | as `cdc` | none; the sink applies rows in arrival order (ablation) |

The watermark never moves backward (a property test checks it). The compare diffs against the sink *plus the batch this poll is about to send*, so it does not resend rows the watermark half just read.

The change log is written by triggers inside the source transaction, so its sequence is commit order. A real log-based tool reads the database's own transaction log instead; the trigger is how this simulator gets an ordered log out of SQLite (see `LIMITATIONS.md`).

## 5. The merge

One rule for every strategy (`sink.py`):

```sql
MERGE INTO sink t USING batch s ON t.id = s.id
WHEN MATCHED AND s._version > t._version THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *
```

- **Deletes are tombstones** (`_deleted = true`) with their own version, so an older upsert that arrives after a delete cannot bring the row back.
- **The version** is the log sequence for CDC and the loader's read position for snapshot strategies. A later read reflects the same or a newer state of every row, so read position is a valid version even though the table has no reliable version column. It is what a real loader knows; it does not know when an export froze.
- **Replaying a batch is a no-op:** every row has a version at most the stored one. Property-tested at any replay position, and on Delta the replay adds no commit (`test_delta_replay_writes_nothing_and_adds_no_commit`).
- **Arrival order does not matter** when versions are unique per key (property test). That is the whole point of `sequence_by`-style ordering.
- **Each batch is collapsed to one row per key first.** While probing deltalake 1.7.0 before writing the sink, a MERGE whose source held two rows for a key not yet in the target inserted both rows, without an error. The collapse keeps the highest version; a test pins the behavior.
- **An identical row with a newer version is still written.** Skipping "no-op" rewrites would let a delayed older read win later: A read at t1, B read at t2 and delayed, A again at t3 skipped, then B arrives and overwrites the newer A. The cost shows up as sink writes: every row `>=` re-reads at the watermark second is written again. In the control scenario `watermark_ge` wrote 7,443.2 rows per episode against 7,057.2 for `watermark_gt` (`results/quick/summary.md`).

Exactly once is not claimed. Delivery is at-least-once and the merge is idempotent by key and version.

## 6. Cost model

- **Rows read at the source** are rows the engine examined. For each distinct SQL text, the gateway asks SQLite for `EXPLAIN QUERY PLAN`. A `SCAN` costs the table's row count; a `SEARCH` costs the rows it returned (for aggregate queries, the rows it aggregated). With the `updated_at` index, a watermark poll costs only the rows it returns; without it, the same query scans the table (`test_rows_read_counts_rows_examined_not_rows_returned`). Every experiment here has the index, which is the favourable case for watermarks.
- **Rows transferred** are data rows shipped to the loader. **Hashes transferred** are (bucket, count, hash) summaries.
- **Sink writes** are rows inserted or updated by MERGE. **Sink rows scanned** (in the JSON) are rows the compares read from the sink.
- The initial load is the same for every strategy and is excluded.

## 7. Monitors and error classes

- **Freshness judges content, not job status.** The source writes a heartbeat every 10 s. The monitor reads it through the same gateway as the loader. If the heartbeat is more than 180 s old while the export keeps publishing, that is `frozen_export`; if the export is not publishing either, `data_stale`. In the frozen-export scenario the alarm fired a mean of 202.2 s (max 226 s) after the freeze began, in 5 of 5 windows, with 0 false alarms across all 315 quick-run episodes (`results/quick/summary.md`). A quiet source does not fire it, because the heartbeat still moves (`test_quiet_source_is_not_mistaken_for_a_frozen_export`). In the all-faults scenario the mean delay was 533.2 s (max 1,424 s): when an outage overlaps the freeze, no read succeeds until the outage ends, so the freeze cannot be seen.
- **Two error classes, two policies.** "Database unavailable" is transient: back off (60, 120, 240, ... capped at 960 s) and alarm after 3 consecutive failures; the outage alarm fired a mean of 208.2 s after the outage began. "Login refused" is permanent until a person acts: alarm at once, never retry (retrying a bad password can lock the account). Treating one as the other is a classic failure: the same window read as a refused login leaves the loader stopped for good (`test_login_refused_stops_the_loader_without_retrying`).
- **Schema drift fails closed.** If the source's column list changes, the loader alarms and stops instead of guessing a mapping. Evolving the sink schema is a non-goal.

## 8. Decision matrix

Measured on the all-faults scenario unless noted (5 seeds, 20,000 rows at the start, 4 simulated hours, `results/quick/summary.md`). Freshness for normal changes is the same for all strategies in the control scenario: lag p50 30 s, p95 56 s, max 59 s with 60-second polls.

| Strategy | Correctness (wrong rows at end) | Freshness of what watermarks miss | Source rows read | Rows shipped | Needs from the source owner |
|---|---|---|---|---|---|
| Watermark `>` | 1,186.2; misses 99.7% of deletes, 69.5% of silent updates, 42.1% of late commits, 51.7% of same-second commits | never, unless a later stamped update rewrites the row | 5,311.2 | 5,311.2 | an `updated_at` column (and an index on it, or every poll is a scan) |
| Watermark `>=` | 1,127.6; same-second commits fixed (0.3%) | as above | 5,800.6 | 5,800.6 | same |
| Watermark `>=`, 2 min lookback | 1,091; late commits 32.1% missed | as above | 19,150.4 | 19,150.4 | same |
| `>=` + hourly full compare | 0 in 5/5 | deletes p50 1,784 s, p95 3,414 s (hard-deletes scenario) | 109,477 | 109,477 | read access to the whole table every compare |
| `>=` + hourly checksum bisection | 0 in 5/5 | same as full compare | 168,331.8 | 21,013.4 rows + 4,464.8 hashes | the source must run the hash aggregate |
| Log-based CDC, guarded | 0 in 5/5 | deletes p50 29 s, p95 57 s (hard-deletes scenario) | 7,378.8 log rows | 7,378.8 | log access, log retention, a DBA's yes |
| Log-based CDC, unguarded | 9.2 (13 in the out-of-order scenario) | same as CDC | 7,378.8 | 7,378.8 | same; and it is wrong under reordering |

How to read the cost columns: a full compare costs about one table read per compare, so its cost grows with table size times compare frequency, while a watermark or CDC costs grow with the change rate. Here the table had 20,000 rows and the source made about 7,200 changes per episode; other ratios will give other multiples.

**The checksum compare does not save source reads.** Across bucket shapes on the all-faults scenario (seeds 0-2, `results/sweep_checksum/sweep.md`), it read 1.14x to 2.38x the rows of a full compare, because the first pass reads every row and each bisection level re-reads the ranges that differ. It shipped 19.0% of the full compare's rows with 16-key leaves and 12.5% with 8-key leaves. The flattest shape (top buckets as small as the leaves) read the least, and deeper bisection read more: in this workload an hour of deletes, silent updates and late commits is spread across the key space, so many top buckets differ and get read again. Bisection pays off only when differences are sparse compared with the number of top buckets. Use the checksum compare when the network or the sink is the bottleneck, not the database. With no drift at all (control scenario) it read exactly what the full compare read, 113,749.2 rows, and shipped 1,663.4 hashes instead of 106,306 extra rows.

## 9. Mapping to tools people already use

General descriptions. Each linked page was checked by web search on 2026-12-10 (search results and snippets); none of these tools was run here.

| feedcheck strategy | dbt | Databricks / Delta Lake | Log-based CDC tools |
|---|---|---|---|
| Watermark `>` / `>=` / lookback | An incremental model that selects rows by `updated_at`; the incremental strategy (`append`, `merge`, `delete+insert`, `insert_overwrite`, `microbatch`) decides how the rows land [dbt incremental strategy](https://docs.getdbt.com/docs/build/incremental-strategy). Snapshots with the `timestamp` strategy rely on a trustworthy `updated_at` [dbt snapshots](https://docs.getdbt.com/docs/build/snapshots) | `MERGE INTO` from a query filtered on `updated_at` | not used |
| + periodic full compare | Snapshots with the `check` strategy compare column values when there is no reliable timestamp; `hard_deletes` (`ignore` by default, `invalidate`, `new_record`, from v1.9) decides what happens to rows gone from the source [hard_deletes](https://docs.getdbt.com/reference/resource-configs/hard-deletes) | `MERGE ... WHEN NOT MATCHED BY SOURCE THEN DELETE` (Databricks SQL, Runtime 12.2 LTS and above) handles rows missing from a full source read [Delta merge](https://docs.databricks.com/aws/en/delta/merge) | not used |
| + checksum bisection | no built-in | no built-in | Not a CDC technique. The same idea as data-diff: checksum segments, split the ones that differ, download small segments [data-diff technical explanation](https://data-diff.readthedocs.io/en/latest/technical-explanation.html) |
| Log-based CDC, sequence-guarded merge | consumes a CDC table; dbt itself does not capture changes | AUTO CDC (it replaces APPLY CHANGES) applies a change feed with `sequence_by` to order out-of-sequence events and `apply_as_deletes` to mark deletes; pipelines need the Pro or Advanced edition [AUTO CDC](https://docs.databricks.com/aws/en/ldp/cdc). For Delta-to-Delta, the change data feed records row changes after it is enabled [change data feed](https://docs.databricks.com/aws/en/tables/features/change-data-feed) | Debezium-style connectors read the database's transaction log (for example the MySQL binlog, in commit order), capture deletes without needing a "last updated" column, and start with an initial consistent snapshot [Debezium user guide](https://docs.redhat.com/en/documentation/red_hat_build_of_debezium/2.7.3/html-single/debezium_user_guide/index) |
| CDC without the guard | the failure `sequence_by` exists to prevent | | a consumer that applies events in arrival order |

## 10. Workload

| Parameter | Value | Why |
|---|---|---|
| Rows at the start | 20,000, last stamped 1 s to 30 days before t = 0 | spread stamps, so `>=` does not re-read a whole bulk load that shares one timestamp |
| Duration | 14,400 s (4 h), then quiet for one compare cycle plus delivery delays | the score is taken after the source goes quiet |
| Arrivals | Poisson, 0.5 commits/s | about 7,200 changes per episode |
| Mix | 25% of commits are inserts; where enabled, 10% of commits are hard deletes and 10% of updates are silent | |
| Hot rows | half of all updates target one of the 200 most recently inserted rows (if it still exists) | order lifecycles: a new order changes several times in its first hours. This choice matters for the out-of-order result: with uniformly random keys the unguarded CDC ended with 1.4 wrong rows per out-of-order episode instead of 13, because two changes to one key rarely fall within a few polls of each other (`results/ablation_uniform_keys/summary.md`, `make ablation-uniform-keys`) |
| Late commits | 5% of inserts and updates, stamped 1-600 s before commit, never overlapping another commit on the same row | a long transaction stamps at its start |
| Same-second commits | at half of the read seconds, one commit before the read and one after it | |
| Outage | one 30-minute window | |
| Frozen export | one 60-minute window | |
| Out of order | one 60-minute window; each batch delayed 0-5 polls; 10% re-delivered 1-5 polls later | |

Fault windows start after the first fifth of the episode and end at least two polls before the source goes quiet.
