# Results
Sink: `delta`. Seeds: 0-19 (20 per cell). Every number is a mean per episode over the seeds, except the missed percentages (pooled counts) and lag percentiles (pooled over every delivered change). Rows read and transferred exclude the initial load, which is the same for every strategy. `-` means the scenario has no changes of that kind.

## control

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 29 / 56 / 59 | 7,056.1 | 7,056.1 | 0 | 7,056.1 |
| Watermark `>=` | - | - | - | - | 0 | 385.4 | 29 / 56 / 59 | 7,441.6 | 7,441.6 | 0 | 7,441.6 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 17,605 | 29 / 56 / 59 | 24,661.2 | 24,661.2 | 0 | 24,661.2 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 385.4 | 29 / 56 / 59 | 113,722.3 | 113,722.3 | 0 | 7,441.6 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 385.4 | 29 / 56 / 59 | 113,722.3 | 7,441.6 | 1,663.2 | 7,441.6 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 29 / 56 / 59 | 7,180.8 | 7,180.8 | 0 | 7,056.1 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 29 / 56 / 59 | 7,180.8 | 7,180.8 | 0 | 7,056.1 |

## hard_deletes

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | 100.0% | - | - | - | 725 | 0 | 29 / 56 / 59 | 6,403 | 6,403 | 0 | 6,403 |
| Watermark `>=` | 100.0% | - | - | - | 725 | 371.2 | 29 / 56 / 59 | 6,774.2 | 6,774.2 | 0 | 6,774.2 |
| Watermark `>=`, 2 min lookback | 100.0% | - | - | - | 725 | 15,895.7 | 29 / 56 / 59 | 22,298.7 | 22,298.7 | 0 | 22,298.7 |
| Watermark `>=` + hourly full compare | 0.0% | - | - | - | 0 | 371.2 | 33 / 1,798 / 3,599 | 110,514.9 | 110,514.9 | 0 | 7,499.3 |
| Watermark `>=` + hourly checksum bisection | 0.0% | - | - | - | 0 | 371.2 | 33 / 1,798 / 3,599 | 154,946.5 | 16,796 | 3,887.4 | 7,499.3 |
| Log-based CDC (seq-guarded merge) | 0.0% | - | - | - | 0 | 0 | 29 / 56 / 59 | 7,230.8 | 7,230.8 | 0 | 7,128.2 |
| Log-based CDC, no seq guard (ablation) | 0.0% | - | - | - | 0 | 0 | 29 / 56 / 59 | 7,230.8 | 7,230.8 | 0 | 7,128.2 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>=` + hourly full compare | 1,791 / 3,417 | - / - | - / - | - / - |
| Watermark `>=` + hourly checksum bisection | 1,791 / 3,417 | - / - | - / - | - / - |
| Log-based CDC (seq-guarded merge) | 29 / 56 | - / - | - / - | - / - |
| Log-based CDC, no seq guard (ablation) | 29 / 56 | - / - | - / - | - / - |

## silent_updates

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | 72.3% | - | - | 378.2 | 0 | 30 / 58 / 13,333 | 6,574.6 | 6,574.6 | 0 | 6,574.6 |
| Watermark `>=` | - | 72.3% | - | - | 378 | 368.6 | 30 / 58 / 13,333 | 6,944 | 6,944 | 0 | 6,944 |
| Watermark `>=`, 2 min lookback | - | 68.6% | - | - | 359.8 | 16,449.5 | 30 / 57 / 13,315 | 23,068 | 23,068 | 0 | 23,068 |
| Watermark `>=` + hourly full compare | - | 0.0% | - | - | 0 | 368.6 | 32 / 646 / 3,599 | 113,275.8 | 113,275.8 | 0 | 7,350.4 |
| Watermark `>=` + hourly checksum bisection | - | 0.0% | - | - | 0 | 368.6 | 32 / 646 / 3,599 | 136,349.1 | 12,497 | 2,759.5 | 7,350.4 |
| Log-based CDC (seq-guarded merge) | - | 0.0% | - | - | 0 | 0 | 30 / 56 / 59 | 7,219.4 | 7,219.4 | 0 | 7,091.6 |
| Log-based CDC, no seq guard (ablation) | - | 0.0% | - | - | 0 | 0 | 30 / 56 / 59 | 7,219.4 | 7,219.4 | 0 | 7,091.6 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | 397 / 6,009 | - / - | - / - |
| Watermark `>=` | - / - | 394 / 5,972 | - / - | - / - |
| Watermark `>=`, 2 min lookback | - / - | 200 / 5,073 | - / - | - / - |
| Watermark `>=` + hourly full compare | - / - | 1,240 / 3,357 | - / - | - / - |
| Watermark `>=` + hourly checksum bisection | - / - | 1,240 / 3,357 | - / - | - / - |
| Log-based CDC (seq-guarded merge) | - / - | 29 / 57 | - / - | - / - |
| Log-based CDC, no seq guard (ablation) | - / - | 29 / 57 | - / - | - / - |

## late_commits

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | 56.3% | - | 197.6 | 0 | 30 / 58 / 12,987 | 6,757.2 | 6,757.2 | 0 | 6,757.2 |
| Watermark `>=` | - | - | 56.1% | - | 196.9 | 366.9 | 30 / 58 / 12,987 | 7,125.1 | 7,125.1 | 0 | 7,125.1 |
| Watermark `>=`, 2 min lookback | - | - | 42.2% | - | 148.7 | 16,886.3 | 30 / 57 / 12,987 | 23,728.9 | 23,728.9 | 0 | 23,728.9 |
| Watermark `>=` + hourly full compare | - | - | 0.0% | - | 0 | 366.9 | 31 / 59 / 3,599 | 113,442.7 | 113,442.7 | 0 | 7,345.9 |
| Watermark `>=` + hourly checksum bisection | - | - | 0.0% | - | 0 | 366.9 | 31 / 59 / 3,599 | 126,248.1 | 10,217.8 | 2,271.9 | 7,345.9 |
| Log-based CDC (seq-guarded merge) | - | - | 0.0% | - | 0 | 0 | 29 / 57 / 59 | 7,205.4 | 7,205.4 | 0 | 7,082.7 |
| Log-based CDC, no seq guard (ablation) | - | - | 0.0% | - | 0 | 0 | 29 / 57 / 59 | 7,205.4 | 7,205.4 | 0 | 7,082.7 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | - / - | 354 / 3,057 | - / - |
| Watermark `>=` | - / - | - / - | 348 / 3,057 | - / - |
| Watermark `>=`, 2 min lookback | - / - | - / - | 52 / 1,433 | - / - |
| Watermark `>=` + hourly full compare | - / - | - / - | 843 / 3,268 | - / - |
| Watermark `>=` + hourly checksum bisection | - / - | - / - | 843 / 3,268 | - / - |
| Log-based CDC (seq-guarded merge) | - / - | - / - | 30 / 57 | - / - |
| Log-based CDC, no seq guard (ablation) | - / - | - / - | 30 / 57 | - / - |

## boundary

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | 71.3% | 84 | 0 | 29 / 57 / 13,320 | 7,228.2 | 7,228.2 | 0 | 7,228.2 |
| Watermark `>=` | - | - | - | 0.0% | 0 | 435.7 | 29 / 57 / 60 | 7,778.6 | 7,778.6 | 0 | 7,778.6 |
| Watermark `>=`, 2 min lookback | - | - | - | 0.0% | 0 | 18,108.1 | 29 / 57 / 60 | 25,451 | 25,451 | 0 | 25,451 |
| Watermark `>=` + hourly full compare | - | - | - | 0.0% | 0 | 435.7 | 29 / 57 / 60 | 114,129.4 | 114,129.4 | 0 | 7,778.6 |
| Watermark `>=` + hourly checksum bisection | - | - | - | 0.0% | 0 | 435.7 | 29 / 57 / 60 | 114,129.4 | 7,778.6 | 1,664.2 | 7,778.6 |
| Log-based CDC (seq-guarded merge) | - | - | - | 0.0% | 0 | 0 | 29 / 57 / 60 | 7,476.6 | 7,476.6 | 0 | 7,342.9 |
| Log-based CDC, no seq guard (ablation) | - | - | - | 0.0% | 0 | 0 | 29 / 57 / 60 | 7,476.6 | 7,476.6 | 0 | 7,342.9 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | - / - | - / - | 420 / 5,280 |
| Watermark `>=` | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=`, 2 min lookback | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=` + hourly full compare | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=` + hourly checksum bisection | - / - | - / - | - / - | 60 / 60 |
| Log-based CDC (seq-guarded merge) | - / - | - / - | - / - | 60 / 60 |
| Log-based CDC, no seq guard (ablation) | - / - | - / - | - / - | 60 / 60 |

## outage

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 34 / 1,206 / 1,919 | 6,804.8 | 6,804.8 | 0 | 6,804.8 |
| Watermark `>=` | - | - | - | - | 0 | 351.4 | 34 / 1,206 / 1,919 | 7,156.2 | 7,156.2 | 0 | 7,156.2 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 15,669.1 | 34 / 1,206 / 1,919 | 22,473.9 | 22,473.9 | 0 | 22,473.9 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 351.4 | 34 / 1,206 / 1,919 | 113,470.9 | 113,470.9 | 0 | 7,156.2 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 351.4 | 34 / 1,206 / 1,919 | 113,470.9 | 7,156.2 | 1,663.8 | 7,156.2 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 34 / 1,206 / 1,919 | 7,183 | 7,183 | 0 | 6,804.8 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 34 / 1,206 / 1,919 | 7,183 | 7,183 | 0 | 6,804.8 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | outage: mean 208.4 s, max 234 s (20) | 0 | 0 |
| Watermark `>=` | outage: mean 208.4 s, max 234 s (20) | 0 | 0 |
| Watermark `>=`, 2 min lookback | outage: mean 208.4 s, max 234 s (20) | 0 | 0 |
| Watermark `>=` + hourly full compare | outage: mean 208.4 s, max 234 s (20) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | outage: mean 208.4 s, max 234 s (20) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | outage: mean 208.4 s, max 234 s (20) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | outage: mean 208.4 s, max 234 s (20) | 0 | 0 |

## frozen_export

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 39 / 2,897 / 3,644 | 6,510.8 | 6,510.8 | 0 | 6,510.8 |
| Watermark `>=` | - | - | - | - | 0 | 389.4 | 39 / 2,897 / 3,644 | 6,900.1 | 6,900.1 | 0 | 6,900.1 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 17,875.8 | 39 / 2,897 / 3,644 | 24,386.5 | 24,386.5 | 0 | 24,386.5 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 389.4 | 39 / 2,897 / 3,644 | 112,928.8 | 112,928.8 | 0 | 6,900.1 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 389.4 | 39 / 2,897 / 3,644 | 112,928.8 | 6,900.1 | 1,659.2 | 6,900.1 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 39 / 2,897 / 3,644 | 7,212.1 | 7,212.1 | 0 | 6,510.8 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 39 / 2,897 / 3,644 | 7,212.1 | 7,212.1 | 0 | 6,510.8 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | frozen_export: mean 205.2 s, max 231 s (20) | 0 | 0 |
| Watermark `>=` | frozen_export: mean 205.2 s, max 231 s (20) | 0 | 0 |
| Watermark `>=`, 2 min lookback | frozen_export: mean 205.2 s, max 231 s (20) | 0 | 0 |
| Watermark `>=` + hourly full compare | frozen_export: mean 205.2 s, max 231 s (20) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | frozen_export: mean 205.2 s, max 231 s (20) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | frozen_export: mean 205.2 s, max 231 s (20) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | frozen_export: mean 205.2 s, max 231 s (20) | 0 | 0 |

## out_of_order

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 229.8 | 37 / 280 / 359 | 7,065.1 | 7,065.1 | 0 | 7,031.4 |
| Watermark `>=` | - | - | - | - | 0 | 630.7 | 37 / 278 / 359 | 7,457.7 | 7,457.7 | 0 | 7,402.6 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 18,192.2 | 37 / 201 / 359 | 24,652.4 | 24,652.4 | 0 | 23,505.9 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 693.1 | 37 / 277 / 359 | 113,755.2 | 113,755.2 | 0 | 7,446.1 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 693.1 | 37 / 277 / 359 | 116,044.8 | 8,011.4 | 1,772.2 | 7,446.1 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 229.8 | 37 / 280 / 359 | 7,189.3 | 7,189.3 | 0 | 7,031.4 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 15.3 | 225.1 | 37 / 280 / 359 | 7,189.3 | 7,189.3 | 0 | 7,261.1 |

## all_faults

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | 99.6% | 68.5% | 41.6% | 49.3% | 1,198 | 203.3 | 57 / 3,181 / 14,062 | 5,290 | 5,290 | 0 | 5,274.6 |
| Watermark `>=` | 99.6% | 68.1% | 41.3% | 0.1% | 1,141.8 | 588 | 57 / 3,168 / 14,062 | 5,742.8 | 5,742.8 | 0 | 5,706.4 |
| Watermark `>=`, 2 min lookback | 99.6% | 65.0% | 30.7% | 0.1% | 1,100.7 | 14,095.9 | 57 / 3,161 / 14,062 | 19,080.1 | 19,080.1 | 0 | 18,147.3 |
| Watermark `>=` + hourly full compare | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 698.5 | 172 / 3,506 / 7,041 | 109,440.4 | 109,440.4 | 0 | 6,906.8 |
| Watermark `>=` + hourly checksum bisection | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 698.5 | 172 / 3,506 / 7,041 | 169,063.6 | 21,359.2 | 4,489.7 | 6,906.8 |
| Log-based CDC (seq-guarded merge) | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 256.3 | 54 / 3,118 / 5,184 | 7,427.4 | 7,427.4 | 0 | 6,647.2 |
| Log-based CDC, no seq guard (ablation) | 0.0% | 0.3% | 0.1% | 0.4% | 10.3 | 253.6 | 54 / 3,118 / 5,184 | 7,427.4 | 7,427.4 | 0 | 6,903.6 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | 927 / 5,577 | 974 / 3,888 | 1,200 / 4,440 |
| Watermark `>=` | - / - | 913 / 5,513 | 963 / 3,888 | 60 / 3,180 |
| Watermark `>=`, 2 min lookback | - / - | 696 / 5,095 | 596 / 3,559 | 60 / 3,180 |
| Watermark `>=` + hourly full compare | 2,286 / 5,120 | 1,774 / 4,665 | 1,237 / 3,605 | 60 / 3,180 |
| Watermark `>=` + hourly checksum bisection | 2,286 / 5,120 | 1,774 / 4,665 | 1,237 / 3,605 | 60 / 3,180 |
| Log-based CDC (seq-guarded merge) | 53 / 3,109 | 55 / 3,143 | 54 / 3,137 | 60 / 3,180 |
| Log-based CDC, no seq guard (ablation) | 53 / 3,109 | 55 / 3,143 | 54 / 3,137 | 60 / 3,180 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | frozen_export: mean 420.8 s, max 1611 s (20); outage: mean 212.2 s, max 236 s (20) | 0 | 0 |
| Watermark `>=` | frozen_export: mean 420.8 s, max 1611 s (20); outage: mean 212.2 s, max 236 s (20) | 0 | 0 |
| Watermark `>=`, 2 min lookback | frozen_export: mean 420.8 s, max 1611 s (20); outage: mean 212.2 s, max 236 s (20) | 0 | 0 |
| Watermark `>=` + hourly full compare | frozen_export: mean 420.8 s, max 1611 s (20); outage: mean 212.2 s, max 236 s (20) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | frozen_export: mean 420.8 s, max 1611 s (20); outage: mean 212.2 s, max 236 s (20) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | frozen_export: mean 420.8 s, max 1611 s (20); outage: mean 212.2 s, max 236 s (20) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | frozen_export: mean 420.8 s, max 1611 s (20); outage: mean 212.2 s, max 236 s (20) | 0 | 0 |
