# Counterexamples

Two kinds of entries. First, the minimal schedules hypothesis found where a strategy ends with a wrong row, from `make counterexamples` (`results/counterexamples/counterexamples.json`; up to 2,000 examples per family, derandomized, so a rerun finds the same ones). Second, the bugs in my own first design that the tests and invariants caught while I built this (raw output in `results/first_design_bugs.txt`).

Setting for every search: two rows at the start (ids 1 and 2, stamped 101 and 102 seconds before t = 0, so the watermark after the initial load is -101), a read every 5 s, a compare every 50 s, a 10 s lookback.

## Minimal failing schedules

### Watermark `>` misses a hard delete
```
t=0   initial load reads rows 1, 2
t=1   DELETE row 1
end   sink still has row 1; the source does not
```
No query on `updated_at` can return a row that no longer exists.

### Watermark `>` misses an update that keeps its timestamp
```
t=1   UPDATE row 1 SET status, amount   -- updated_at not touched (still -101)
t=5   read: updated_at > -101 returns nothing
end   sink has the old status and amount
```
`>=` catches this one only because row 1 holds the watermark stamp itself and is re-read every poll; a row stamped earlier is missed by `>=` and by the lookback too (`test_silent_update`).

### Watermark `>` misses a late commit
```
t=1   INSERT rows 3, 4 (stamped 1)
t=5   read returns rows 3, 4; watermark = 1
t=6   INSERT row 5, stamped 1 (its transaction began at t=1)
t=10  read: updated_at > 1 skips row 5, forever
```
The shrinker stopped at two rows at t=1; one is enough (checked by hand: the same schedule with only row 3 also ends wrong). Here the late stamp lands exactly on the watermark, so `>=` would catch it. A stamp strictly below the watermark is missed by `>` and `>=` alike (`test_late_commit_below_the_watermark`).

### Watermark `>` misses a commit in the same second as the read
```
t=35  INSERT row 5 (stamped 35), then the read returns it; watermark = 35
t=35  INSERT row 6 (stamped 35), committed just after the read
t=40  read: updated_at > 35 skips row 6, forever
```
The two inserts at t=1 in the stored example are not needed; the two-row version above also fails (checked by hand).

### Watermark `>=` and same-second commits: none found
No failing schedule in 2,000 examples. A property test also checks that `>=` ends correct on any schedule without deletes, silent updates or late commits.

### Watermark `>=` with a 10 s lookback misses a commit 15 s late
```
t=12  INSERT row 4 (stamped 12)
t=15  read; watermark = 12
t=16  INSERT row 5, stamped 1 (15 s late)
t=20  read: updated_at >= 12 - 10 skips row 5, forever
```
A lookback only moves the problem to commits later than the lookback. (The stored example also has an insert at t=1; without it the schedule still fails, checked by hand.)

### Log-based CDC without the sequence guard, under reordering
```
t=1   UPDATE row 1 (log seq 3)
t=5   poll: batch A = [seq 3], delayed two polls on the wire
t=6   UPDATE row 1 (log seq 4)
t=10  poll: batch B = [seq 4], delivered at once
t=15  batch A lands and overwrites row 1 with the older version
end   sink has the t=1 version of row 1
```
With the guard (`apply only if seq > stored seq`), no failing schedule was found in 2,000 examples with every fault family on, and a property test checks the guarded CDC sink equals the source after any generated schedule.

## Bugs in my own first design

### Bug 1: the frozen snapshot was labelled one change too early
**Found by:** the runtime lineage invariant, on the first full-size run (all-faults scenario, seed 0, `watermark_gt`):
```
AssertionError: lineage broken for key 2335:
Change(key=2335, version=23437, deleted=False, payload=(47, 'returned', 74237, 6315), cid=23304)
vs (47, 'paid', 56461, 5951)
```
**What was wrong.** When a frozen-export window starts, the gateway copies the database and remembers the position of that copy, so rows read from it can be labelled with the change they reflect. My first version used the position of the last commit as the snapshot's position. Lineage looks for the latest change *before* a position, so the last commit before the freeze (stamped 6315 here) was skipped and the row was labelled with the change before it (stamped 5951). Every metric for a row committed in the second before a freeze would have been off.

**Fix.** The snapshot takes its own position, after every commit it contains, exactly like a read. Regression test: `test_frozen_export_serves_the_snapshot_and_labels_its_rows_correctly`.

**Lesson.** The invariant ("every accepted row equals the change it claims to reflect") costs a dictionary lookup per row and caught an off-by-one that no aggregate metric would have shown.

### Bug 2: schema drift broke every later insert in the simulator
**Found by:** `test_schema_drift_alarms_and_fails_closed`, the first time it ran: `sqlite3.OperationalError: table orders has 6 columns but 5 values were supplied`.

**What was wrong.** The source wrote `INSERT INTO orders VALUES (?, ?, ?, ?, ?)` without naming columns. Once the schema-drift fault added a column, every insert failed. That is the same mistake a real loader makes with `SELECT *` or positional inserts.

**Fix.** Name the columns in every insert.

### Bug 3: a bulk load that shares one timestamp
**Found by:** reading the first smoke run's numbers. My first workload stamped all 20,000 starting rows at t = 0. `>=` then re-read the whole table on its first poll, and the lookback re-read it on its first three polls: 20,505 and 74,789 duplicate deliveries in one all-faults episode, against 79 for `>`, which buried the steady-state comparison.

**Fix.** Starting rows carry stamps from 1 second to 30 days before t = 0. The effect itself is real and worth knowing: after a bulk load that stamps every row with one value, a `>=` watermark re-reads the whole load once.

### Wrong expectations the tests corrected
- I expected `>=` to miss every silent update. It catches one on the row that holds the watermark stamp, because it re-reads that row on every poll (`test_ge_catches_a_silent_update_only_on_the_watermark_row_itself`).
- I expected the lookback to miss silent updates on row 2; row 2's stamp was 1 s below the watermark, inside the 10 s window, so the lookback re-read it. The test now uses a row stamped 19 s below.

### Found while probing the Delta Lake API (before writing the sink)
A MERGE whose source held two rows for the same new key inserted both rows, with no error (deltalake 1.7.0). The sink now collapses each batch to one row per key, and `test_raw_merge_with_two_rows_for_one_new_key_is_unsafe` pins the behavior.
