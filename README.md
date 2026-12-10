# feedcheck

A deterministic lab for incremental data loads. A seeded SQLite source plays back inserts, updates, hard deletes, updates that leave `updated_at` alone, late commits, same-second commits, an outage, a frozen export and out-of-order delivery. Seven loaders copy it into a Delta Lake table with MERGE, and every episode is scored against ground truth for correctness, freshness and cost at the source.

**The hard result** (`results/quick/headline.md`):

> In the all-faults scenario (5 seeds; 20,000 rows at the start; 4 simulated hours per episode), watermark-only loading (`>`) missed 99.7% of hard deletes and 69.5% of silent updates, and ended with 1,186.2 wrong rows per episode. Adding an hourly full compare ended with 0 wrong rows in 5/5 episodes at 20.6x the rows read at the source. The checksum-bucket compare with bisection ended with 0 wrong rows in 5/5 episodes while transferring 19.2% of the rows the full compare transferred, but it read 1.54x as many rows at the source: the source still reads every row. Log-based CDC ended with 0 wrong rows in 5/5 episodes, reading 1.39x the rows of watermark-only.

**All-faults scenario, mean per episode, seeds 0-4** (from `results/quick/summary.md`; lag is pooled over every delivered change):

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | 99.7% | 69.5% | 42.1% | 51.7% | 1,186.2 | 149 | 96 / 2,960 / 13,796 | 5,311.2 | 5,311.2 | 0 | 5,293.6 |
| Watermark `>=` | 99.7% | 69.2% | 41.9% | 0.3% | 1,127.6 | 568 | 88 / 2,947 / 13,796 | 5,800.6 | 5,800.6 | 0 | 5,763.8 |
| Watermark `>=`, 2 min lookback | 99.7% | 66.1% | 32.1% | 0.3% | 1,091 | 14,094.4 | 73 / 2,945 / 13,796 | 19,150.4 | 19,150.4 | 0 | 18,215.4 |
| Watermark `>=` + hourly full compare | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 612.6 | 194 / 3,402 / 6,677 | 109,477 | 109,477 | 0 | 6,964 |
| Watermark `>=` + hourly checksum bisection | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 612.6 | 194 / 3,402 / 6,677 | 168,331.8 | 21,013.4 | 4,464.8 | 6,964 |
| Log-based CDC (seq-guarded merge) | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 190.6 | 60 / 2,915 / 3,648 | 7,378.8 | 7,378.8 | 0 | 6,659 |
| Log-based CDC, no seq guard (ablation) | 0.0% | 0.1% | 0.0% | 0.3% | 9.2 | 187.2 | 60 / 2,915 / 3,648 | 7,378.8 | 7,378.8 | 0 | 6,849.6 |

These numbers come from the reference sink, an in-memory model of the merge. The same 63 seed-0 episodes run against a real Delta Lake table gave identical metrics: `63 identical, 0 different` (`results/crosscheck/same_metrics.txt`). Per-fault tables (control, hard deletes, silent updates, late commits, same-second commits, outage, frozen export, out-of-order) are in `results/quick/summary.md`.

**The full matrix on Delta, 20 seeds** (`make experiment`, `results/full/`): 9 scenarios x 7 strategies x 20 seeds = 1,260 episodes against a real Delta Lake table.

| Strategy | Episodes that ended with wrong rows |
|---|---|
| Watermark `>` | 100 of 180 (all 20 seeds of hard deletes, silent updates, late commits, same-second commits, all faults) |
| Watermark `>=` | 80 of 180 (same-second commits fixed) |
| Watermark `>=`, 2 min lookback | 80 of 180 |
| Watermark `>=` + hourly full compare | 0 of 180 |
| Watermark `>=` + hourly checksum bisection | 0 of 180 |
| Log-based CDC (seq-guarded merge) | 0 of 180 |
| Log-based CDC, no seq guard (ablation) | 38 of 180 (20 of 20 out-of-order, 18 of 20 all faults) |

The all-faults headline barely moved from the 5-seed table above (`results/full/headline.md`): watermark-only `>` ended with 1,198.0 wrong rows per episode (1,186.2 with 5 seeds), the full compare read 20.7x the rows at the source (20.6x), the checksum compare transferred 19.5% of the full compare's rows (19.2%) while reading 1.54x as many (1.54x), and CDC read 1.40x the rows of watermark-only (1.39x). The 315 episodes both runs contain (seeds 0-4) have identical metrics: `315 identical, 0 different` (`results/full/same_metrics.txt`).

**Limits.** One machine, a SQLite source, one table, simulated time, no network partitions. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

---

## Reproduce

```bash
make sync          # uv sync --frozen (Python 3.12, deltalake 1.7.0, pyarrow 25.0.1)
make check         # ruff, mypy --strict, 95 tests with the network blocked
make reproduce     # every table above, about 9 minutes (breakdown below)
make experiment    # the full matrix on Delta, 20 seeds, about 81 minutes measured here
```

`make reproduce` runs six targets. Each writes its exact command to `command.txt` and its raw output under `results/`:

| Target | What it runs | Wall time measured here |
|---|---|---|
| `make quick` | 9 scenarios x 7 strategies x 5 seeds on the reference sink (315 episodes) | 1 min 52 s |
| `make crosscheck` | seed 0 of the same matrix on Delta, then `same-metrics` against `quick` | 4 min 44 s |
| `make sweep` | checksum compare cost against bucket shape | 15 s |
| `make counterexamples` | minimal failing schedules, up to 2,000 examples per family | 9 s |
| `make determinism` | `quick` again in a scratch folder, compared byte for byte | 1 min 54 s |
| `make ablation-uniform-keys` | the out-of-order scenario with uniformly random keys, CDC with and without the guard | 2 s |

Measured on one Apple M5 Pro laptop (24 GB, macOS 27.2); the shell `time` lines are in `results/make_timings.txt`. The two `quick` runs produced byte-identical `episodes.jsonl`, `summary.json`, `summary.md` and `headline.md` (`results/determinism.txt`).

CI (`.github/workflows/ci.yml`, Python 3.12 and 3.13 on Ubuntu) runs lint, `mypy --strict`, the 95 tests and `make verify-quick`, which reruns `quick` and compares it with the committed files. The first run on GitHub rebuilt `episodes.jsonl`, `summary.json`, `summary.md` and `headline.md` with the same SHA-256 hashes as this laptop.

**The full run.** `make experiment` is 9 x 7 x 20 = 1,260 Delta episodes. It took 4,841 s of episode time (median 3.99 s, slowest 13.24 s per episode; `results/full/timing.json`), about 81 minutes wall clock against the 95 minutes estimated from the seed-0 crosscheck. No model and no network are involved.

## What it does

```
seeded schedule ──► SQLite source ──► gateway ──► loader (one strategy) ──► wire ──► sink (Delta MERGE)
(inserts, updates,   orders table,    outage,      watermark > / >= /       at-least-once,   version-guarded,
 silent updates,     change_log via   frozen       lookback; + full or      out of order     tombstones;
 hard deletes, late  triggers,        export,      checksum compare;        in a REORDER     checked against
 and same-second     heartbeat        cost per     log-based CDC            window           the reference
 commits)                             query plan                                             model every batch
                                                         │
                                  monitor: heartbeat age, error classes, schema drift
```

- **Faults.** Hard deletes; updates that do not move the timestamp; a "database unavailable" outage; a frozen export that keeps publishing an identical snapshot; late commits (stamped before the watermark, committed after); commits in the same second as a read, just after it (the `>` versus `>=` boundary); out-of-order and duplicated delivery; schema drift (detected and failed closed; evolving the sink is a non-goal).
- **Strategies.** Watermark `>` and `>=`; `>=` with a 2-minute lookback; watermark plus an hourly full compare; watermark plus an hourly checksum-bucket compare with bisection; log-based CDC with a merge guarded by key and sequence number; the same CDC without the guard, as an ablation.
- **Ground truth.** Every committed change gets an id. Every row the sink accepts carries the id it reflects. So each change's freshness lag is exact, and a change is *missed* only if its row is still wrong at the end. A runtime check fails the run if a row ever disagrees with the change it claims to reflect.
- **Cost.** Rows the source engine examined (read from SQLite's query plan: an index search counts the rows it returns, a scan counts the table), rows shipped to the loader, hash summaries shipped, and rows written at the sink.

## Documents

- [docs/DESIGN.md](docs/DESIGN.md): architecture, metric definitions, the decision matrix, and the mapping to dbt, Databricks and log-based CDC tools
- [docs/CUSTOMER_MEMO.md](docs/CUSTOMER_MEMO.md): "Your DBA said no CDC: four options with cost and freshness"
- [docs/RUNBOOK.md](docs/RUNBOOK.md): alarm, check, action
- [docs/LIMITATIONS.md](docs/LIMITATIONS.md)
- [COUNTEREXAMPLES.md](COUNTEREXAMPLES.md): minimal failing schedules found by hypothesis, and the bugs in my own first design
- [docs/adr/](docs/adr/): decision records
- [CHANGELOG.md](CHANGELOG.md)

## Tests

95 tests: 14 hypothesis property tests and 5 that write real Delta tables (`results/tests.txt`, `results/test_inventory.txt`). A `conftest.py` patches Python's socket layer so any connection or DNS lookup fails; a test may reach 127.0.0.1 only if marked `localhost`. Hypothesis runs derandomized with no example database. Properties include: after any generated schedule with any mix of faults, the CDC sink equals the source; both compare strategies converge; replaying any batch at any later point changes nothing; the guarded merge does not depend on arrival order; bisection finds exactly the rows a full compare finds; a Delta episode gives the same metrics as the reference model.

## License

MIT. Copyright 2026 Dhruv Patel.
