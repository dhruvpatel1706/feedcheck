# Runbook

Every alarm below is implemented in `src/feedcheck/monitor.py` or fails a run in `src/feedcheck/runner.py`. The thresholds are the defaults in `RunConfig`. Each entry: what the alarm means, what to check, what to do.

## Alarms the monitor raises

### `source_unavailable`
- **Means:** three polls in a row failed with a transient error ("database unavailable"). The loader is backing off: 60, 120, 240, 480, then every 960 s.
- **Check:** Is the source up for other clients? Is it a maintenance window? How long since the last good poll? Each failed poll is a gap in freshness, not in correctness: the next good poll catches up from the watermark or the log position.
- **Action:** Usually none; the alarm clears on the first successful poll. If the outage outlasts the change log's retention (CDC) or the compare cycle, plan a full compare after recovery. Do not shorten the backoff to "get data sooner": a struggling source needs fewer connections, not more.

### `login_refused`
- **Means:** the source rejected the credentials. The loader stopped at once and will not retry.
- **Check:** Did a password rotate or a service account expire? Is the account locked? Confirm the error really is an authentication failure and not a database that is down or restoring. Reading "unavailable" as "refused" stops a loader that would have recovered; reading "refused" as "unavailable" retries into an account lockout.
- **Action:** Fix the credential, then restart the loader. It resumes from its watermark or log position; replays are harmless because the merge is idempotent.

### `frozen_export`
- **Means:** the export or replica keeps publishing (its partition label moves) but the heartbeat inside it is more than 180 s old. Jobs are green; the data is old.
- **Check:** Compare the heartbeat in the export with the heartbeat at the source. Compare the content of the last two publications. Check the export job's upstream: a stuck replica, a paused snapshot, a job reading a fixed date.
- **Action:** Tell the export's owner and the people who read the copy, with the data's real age. Do not delete or rewrite good sink rows; when the export recovers, the loader catches up by itself. If consumers append each publication instead of merging, the frozen snapshot is being copied again on every run: stop those appends and clean up the duplicates.

### `data_stale`
- **Means:** the heartbeat is old and the export has not published either. The export job is not running.
- **Check:** The export job's schedule and last run.
- **Action:** Restart or escalate to the export's owner.

### `schema_drift`
- **Means:** the source's column list differs from what the loader was built for. The loader stopped on purpose (fail closed).
- **Check:** Which columns were added, removed or renamed (the alarm detail lists them). Is the change intended and announced?
- **Action:** Update the loader's column mapping and the sink schema deliberately, then restart. If a column was removed, decide what the sink keeps for old rows. Re-run a full compare once after restarting.

## Conditions that fail a run (bugs, not operations)

| Error | Meaning | Action |
|---|---|---|
| `lineage broken for key ...` | a row the sink accepted does not equal the source change it claims to reflect | a loader or the simulator labels rows wrong: write a failing test first (see COUNTEREXAMPLES.md, bug 1) |
| `Delta wrote N rows, model M` / `Delta and model disagree` | the Delta MERGE and the reference merge diverged | inspect the batch: duplicate keys, nulls in tombstones, a predicate change |
| `N batches still in flight at the end` | the episode ended before the wire drained | lengthen the quiet period (`RunConfig.end_tick`) |
| `incremental mismatch set drifted from a full recheck` | the tracker's bookkeeping is wrong | fix the tracker before trusting any number |

## Signals worth adding (not implemented)

- Rows repaired per compare, with a threshold: a jump means silent updates or deletes started upstream.
- Duplicate deliveries per hour: a jump means retries or reordering on the wire.
- Change-log lag in sequence numbers, for CDC.
