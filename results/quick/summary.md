# Results
Sink: `memory`. Seeds: 0-4 (5 per cell). Every number is a mean per episode over the seeds, except the missed percentages (pooled counts) and lag percentiles (pooled over every delivered change). Rows read and transferred exclude the initial load, which is the same for every strategy. `-` means the scenario has no changes of that kind.

## control

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 30 / 56 / 59 | 7,057.2 | 7,057.2 | 0 | 7,057.2 |
| Watermark `>=` | - | - | - | - | 0 | 386 | 30 / 56 / 59 | 7,443.2 | 7,443.2 | 0 | 7,443.2 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 17,375.8 | 30 / 56 / 59 | 24,433 | 24,433 | 0 | 24,433 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 386 | 30 / 56 / 59 | 113,749.2 | 113,749.2 | 0 | 7,443.2 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 386 | 30 / 56 / 59 | 113,749.2 | 7,443.2 | 1,663.4 | 7,443.2 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 30 / 56 / 59 | 7,179.8 | 7,179.8 | 0 | 7,057.2 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 30 / 56 / 59 | 7,179.8 | 7,179.8 | 0 | 7,057.2 |

## hard_deletes

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | 100.0% | - | - | - | 719.6 | 0 | 30 / 57 / 59 | 6,417.4 | 6,417.4 | 0 | 6,417.4 |
| Watermark `>=` | 100.0% | - | - | - | 719.6 | 351.8 | 30 / 57 / 59 | 6,769.2 | 6,769.2 | 0 | 6,769.2 |
| Watermark `>=`, 2 min lookback | 100.0% | - | - | - | 719.6 | 15,908.6 | 30 / 57 / 59 | 22,326 | 22,326 | 0 | 22,326 |
| Watermark `>=` + hourly full compare | 0.0% | - | - | - | 0 | 351.8 | 33 / 1,774 / 3,599 | 110,525.4 | 110,525.4 | 0 | 7,488.8 |
| Watermark `>=` + hourly checksum bisection | 0.0% | - | - | - | 0 | 351.8 | 33 / 1,774 / 3,599 | 154,625 | 16,761.4 | 3,867 | 7,488.8 |
| Log-based CDC (seq-guarded merge) | 0.0% | - | - | - | 0 | 0 | 30 / 57 / 59 | 7,248 | 7,248 | 0 | 7,137 |
| Log-based CDC, no seq guard (ablation) | 0.0% | - | - | - | 0 | 0 | 30 / 57 / 59 | 7,248 | 7,248 | 0 | 7,137 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>=` + hourly full compare | 1,784 / 3,414 | - / - | - / - | - / - |
| Watermark `>=` + hourly checksum bisection | 1,784 / 3,414 | - / - | - / - | - / - |
| Log-based CDC (seq-guarded merge) | 29 / 57 | - / - | - / - | - / - |
| Log-based CDC, no seq guard (ablation) | 29 / 57 | - / - | - / - | - / - |

## silent_updates

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | 72.9% | - | - | 380.2 | 0 | 30 / 57 / 11,902 | 6,568 | 6,568 | 0 | 6,568 |
| Watermark `>=` | - | 72.8% | - | - | 379.8 | 354.8 | 30 / 57 / 11,902 | 6,923.4 | 6,923.4 | 0 | 6,923.4 |
| Watermark `>=`, 2 min lookback | - | 69.1% | - | - | 362 | 16,515.4 | 30 / 57 / 11,902 | 23,124.4 | 23,124.4 | 0 | 23,124.4 |
| Watermark `>=` + hourly full compare | - | 0.0% | - | - | 0 | 354.8 | 32 / 662 / 3,596 | 113,261.4 | 113,261.4 | 0 | 7,329.8 |
| Watermark `>=` + hourly checksum bisection | - | 0.0% | - | - | 0 | 354.8 | 32 / 662 / 3,596 | 136,301.4 | 12,469 | 2,758 | 7,329.8 |
| Log-based CDC (seq-guarded merge) | - | 0.0% | - | - | 0 | 0 | 30 / 56 / 59 | 7,213.4 | 7,213.4 | 0 | 7,086.2 |
| Log-based CDC, no seq guard (ablation) | - | 0.0% | - | - | 0 | 0 | 30 / 56 / 59 | 7,213.4 | 7,213.4 | 0 | 7,086.2 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | 414 / 5,385 | - / - | - / - |
| Watermark `>=` | - / - | 410 / 5,385 | - / - | - / - |
| Watermark `>=`, 2 min lookback | - / - | 244 / 4,335 | - / - | - / - |
| Watermark `>=` + hourly full compare | - / - | 1,249 / 3,346 | - / - | - / - |
| Watermark `>=` + hourly checksum bisection | - / - | 1,249 / 3,346 | - / - | - / - |
| Log-based CDC (seq-guarded merge) | - / - | 29 / 56 | - / - | - / - |
| Log-based CDC, no seq guard (ablation) | - / - | 29 / 56 | - / - | - / - |

## late_commits

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | 55.0% | - | 189.2 | 0 | 30 / 58 / 12,254 | 6,715.8 | 6,715.8 | 0 | 6,715.8 |
| Watermark `>=` | - | - | 54.6% | - | 187.8 | 355.6 | 30 / 58 / 12,254 | 7,072.8 | 7,072.8 | 0 | 7,072.8 |
| Watermark `>=`, 2 min lookback | - | - | 41.3% | - | 142.4 | 16,682.6 | 30 / 57 / 12,254 | 23,480.4 | 23,480.4 | 0 | 23,480.4 |
| Watermark `>=` + hourly full compare | - | - | 0.0% | - | 0 | 355.6 | 31 / 59 / 3,596 | 113,236.2 | 113,236.2 | 0 | 7,284 |
| Watermark `>=` + hourly checksum bisection | - | - | 0.0% | - | 0 | 355.6 | 31 / 59 / 3,596 | 125,577.4 | 10,035.6 | 2,249 | 7,284 |
| Log-based CDC (seq-guarded merge) | - | - | 0.0% | - | 0 | 0 | 29 / 56 / 59 | 7,156 | 7,156 | 0 | 7,031 |
| Log-based CDC, no seq guard (ablation) | - | - | 0.0% | - | 0 | 0 | 29 / 56 / 59 | 7,156 | 7,156 | 0 | 7,031 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | - / - | 355 / 3,058 | - / - |
| Watermark `>=` | - / - | - / - | 345 / 3,058 | - / - |
| Watermark `>=`, 2 min lookback | - / - | - / - | 53 / 1,439 | - / - |
| Watermark `>=` + hourly full compare | - / - | - / - | 808 / 3,230 | - / - |
| Watermark `>=` + hourly checksum bisection | - / - | - / - | 808 / 3,230 | - / - |
| Log-based CDC (seq-guarded merge) | - / - | - / - | 29 / 56 | - / - |
| Log-based CDC, no seq guard (ablation) | - / - | - / - | 29 / 56 | - / - |

## boundary

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | 67.0% | 79.2 | 0 | 29 / 57 / 13,320 | 7,239 | 7,239 | 0 | 7,239 |
| Watermark `>=` | - | - | - | 0.0% | 0 | 479.4 | 30 / 57 / 60 | 7,832.2 | 7,832.2 | 0 | 7,832.2 |
| Watermark `>=`, 2 min lookback | - | - | - | 0.0% | 0 | 18,215.4 | 30 / 57 / 60 | 25,568.2 | 25,568.2 | 0 | 25,568.2 |
| Watermark `>=` + hourly full compare | - | - | - | 0.0% | 0 | 479.4 | 30 / 57 / 60 | 114,086.6 | 114,086.6 | 0 | 7,832.2 |
| Watermark `>=` + hourly checksum bisection | - | - | - | 0.0% | 0 | 479.4 | 30 / 57 / 60 | 114,086.6 | 7,832.2 | 1,662.6 | 7,832.2 |
| Log-based CDC (seq-guarded merge) | - | - | - | 0.0% | 0 | 0 | 30 / 57 / 60 | 7,486.4 | 7,486.4 | 0 | 7,352.8 |
| Log-based CDC, no seq guard (ablation) | - | - | - | 0.0% | 0 | 0 | 30 / 57 / 60 | 7,486.4 | 7,486.4 | 0 | 7,352.8 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | - / - | - / - | 420 / 4,080 |
| Watermark `>=` | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=`, 2 min lookback | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=` + hourly full compare | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=` + hourly checksum bisection | - / - | - / - | - / - | 60 / 60 |
| Log-based CDC (seq-guarded merge) | - / - | - / - | - / - | 60 / 60 |
| Log-based CDC, no seq guard (ablation) | - / - | - / - | - / - | 60 / 60 |

## outage

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 34 / 1,204 / 1,919 | 6,868.8 | 6,868.8 | 0 | 6,868.8 |
| Watermark `>=` | - | - | - | - | 0 | 339.6 | 34 / 1,204 / 1,919 | 7,208.4 | 7,208.4 | 0 | 7,208.4 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 15,679.4 | 34 / 1,204 / 1,919 | 22,548.2 | 22,548.2 | 0 | 22,548.2 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 339.6 | 34 / 1,204 / 1,919 | 113,562.8 | 113,562.8 | 0 | 7,208.4 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 339.6 | 34 / 1,204 / 1,919 | 113,562.8 | 7,208.4 | 1,664.6 | 7,208.4 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 34 / 1,204 / 1,919 | 7,260.4 | 7,260.4 | 0 | 6,868.8 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 34 / 1,204 / 1,919 | 7,260.4 | 7,260.4 | 0 | 6,868.8 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | outage: mean 208.2 s, max 221 s (5) | 0 | 0 |
| Watermark `>=` | outage: mean 208.2 s, max 221 s (5) | 0 | 0 |
| Watermark `>=`, 2 min lookback | outage: mean 208.2 s, max 221 s (5) | 0 | 0 |
| Watermark `>=` + hourly full compare | outage: mean 208.2 s, max 221 s (5) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | outage: mean 208.2 s, max 221 s (5) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | outage: mean 208.2 s, max 221 s (5) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | outage: mean 208.2 s, max 221 s (5) | 0 | 0 |

## frozen_export

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 40 / 2,930 / 3,643 | 6,573.2 | 6,573.2 | 0 | 6,573.2 |
| Watermark `>=` | - | - | - | - | 0 | 387.4 | 40 / 2,930 / 3,643 | 6,960.6 | 6,960.6 | 0 | 6,960.6 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 17,884.2 | 40 / 2,930 / 3,643 | 24,457.4 | 24,457.4 | 0 | 24,457.4 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 387.4 | 40 / 2,930 / 3,643 | 113,055.4 | 113,055.4 | 0 | 6,960.6 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 387.4 | 40 / 2,930 / 3,643 | 113,055.4 | 6,960.6 | 1,660.6 | 6,960.6 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 40 / 2,930 / 3,643 | 7,285.6 | 7,285.6 | 0 | 6,573.2 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 40 / 2,930 / 3,643 | 7,285.6 | 7,285.6 | 0 | 6,573.2 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | frozen_export: mean 202.2 s, max 226 s (5) | 0 | 0 |
| Watermark `>=` | frozen_export: mean 202.2 s, max 226 s (5) | 0 | 0 |
| Watermark `>=`, 2 min lookback | frozen_export: mean 202.2 s, max 226 s (5) | 0 | 0 |
| Watermark `>=` + hourly full compare | frozen_export: mean 202.2 s, max 226 s (5) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | frozen_export: mean 202.2 s, max 226 s (5) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | frozen_export: mean 202.2 s, max 226 s (5) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | frozen_export: mean 202.2 s, max 226 s (5) | 0 | 0 |

## out_of_order

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 218.8 | 38 / 286 / 359 | 7,029.4 | 7,029.4 | 0 | 6,996.8 |
| Watermark `>=` | - | - | - | - | 0 | 599.6 | 38 / 285 / 359 | 7,402.8 | 7,402.8 | 0 | 7,349.4 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 18,083.6 | 38 / 208 / 359 | 24,553.6 | 24,553.6 | 0 | 23,477.8 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 648.2 | 38 / 282 / 359 | 113,738.8 | 113,738.8 | 0 | 7,383.8 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 648.2 | 38 / 282 / 359 | 115,812.6 | 7,903.4 | 1,762.4 | 7,383.8 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 218.8 | 38 / 286 / 359 | 7,148.4 | 7,148.4 | 0 | 6,996.8 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 13 | 214.8 | 38 / 286 / 359 | 7,148.4 | 7,148.4 | 0 | 7,215.6 |

## all_faults

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | 99.7% | 69.5% | 42.1% | 51.7% | 1,186.2 | 149 | 96 / 2,960 / 13,796 | 5,311.2 | 5,311.2 | 0 | 5,293.6 |
| Watermark `>=` | 99.7% | 69.2% | 41.9% | 0.3% | 1,127.6 | 568 | 88 / 2,947 / 13,796 | 5,800.6 | 5,800.6 | 0 | 5,763.8 |
| Watermark `>=`, 2 min lookback | 99.7% | 66.1% | 32.1% | 0.3% | 1,091 | 14,094.4 | 73 / 2,945 / 13,796 | 19,150.4 | 19,150.4 | 0 | 18,215.4 |
| Watermark `>=` + hourly full compare | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 612.6 | 194 / 3,402 / 6,677 | 109,477 | 109,477 | 0 | 6,964 |
| Watermark `>=` + hourly checksum bisection | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 612.6 | 194 / 3,402 / 6,677 | 168,331.8 | 21,013.4 | 4,464.8 | 6,964 |
| Log-based CDC (seq-guarded merge) | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 190.6 | 60 / 2,915 / 3,648 | 7,378.8 | 7,378.8 | 0 | 6,659 |
| Log-based CDC, no seq guard (ablation) | 0.0% | 0.1% | 0.0% | 0.3% | 9.2 | 187.2 | 60 / 2,915 / 3,648 | 7,378.8 | 7,378.8 | 0 | 6,849.6 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | 837 / 5,725 | 928 / 3,442 | 1,140 / 4,860 |
| Watermark `>=` | - / - | 834 / 5,725 | 925 / 3,442 | 60 / 3,060 |
| Watermark `>=`, 2 min lookback | - / - | 657 / 5,334 | 551 / 3,357 | 60 / 3,060 |
| Watermark `>=` + hourly full compare | 2,407 / 5,008 | 1,783 / 4,467 | 1,260 / 3,917 | 60 / 3,060 |
| Watermark `>=` + hourly checksum bisection | 2,407 / 5,008 | 1,783 / 4,467 | 1,260 / 3,917 | 60 / 3,060 |
| Log-based CDC (seq-guarded merge) | 58 / 2,973 | 58 / 2,921 | 66 / 2,890 | 60 / 3,060 |
| Log-based CDC, no seq guard (ablation) | 58 / 2,973 | 58 / 2,921 | 66 / 2,890 | 60 / 3,060 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | frozen_export: mean 533.2 s, max 1424 s (5); outage: mean 214.8 s, max 227 s (5) | 0 | 0 |
| Watermark `>=` | frozen_export: mean 533.2 s, max 1424 s (5); outage: mean 214.8 s, max 227 s (5) | 0 | 0 |
| Watermark `>=`, 2 min lookback | frozen_export: mean 533.2 s, max 1424 s (5); outage: mean 214.8 s, max 227 s (5) | 0 | 0 |
| Watermark `>=` + hourly full compare | frozen_export: mean 533.2 s, max 1424 s (5); outage: mean 214.8 s, max 227 s (5) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | frozen_export: mean 533.2 s, max 1424 s (5); outage: mean 214.8 s, max 227 s (5) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | frozen_export: mean 533.2 s, max 1424 s (5); outage: mean 214.8 s, max 227 s (5) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | frozen_export: mean 533.2 s, max 1424 s (5); outage: mean 214.8 s, max 227 s (5) | 0 | 0 |
