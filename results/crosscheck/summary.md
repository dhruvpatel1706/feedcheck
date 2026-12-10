# Results
Sink: `delta`. Seeds: 0-0 (1 per cell). Every number is a mean per episode over the seeds, except the missed percentages (pooled counts) and lag percentiles (pooled over every delivered change). Rows read and transferred exclude the initial load, which is the same for every strategy. `-` means the scenario has no changes of that kind.

## control

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 30 / 56 / 59 | 7,142 | 7,142 | 0 | 7,142 |
| Watermark `>=` | - | - | - | - | 0 | 362 | 30 / 56 / 59 | 7,504 | 7,504 | 0 | 7,504 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 17,268 | 30 / 56 / 59 | 24,410 | 24,410 | 0 | 24,410 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 362 | 30 / 56 / 59 | 113,866 | 113,866 | 0 | 7,504 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 362 | 30 / 56 / 59 | 113,866 | 7,504 | 1,663 | 7,504 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 30 / 56 / 59 | 7,269 | 7,269 | 0 | 7,142 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 30 / 56 / 59 | 7,269 | 7,269 | 0 | 7,142 |

## hard_deletes

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | 100.0% | - | - | - | 665 | 0 | 30 / 57 / 59 | 6,468 | 6,468 | 0 | 6,468 |
| Watermark `>=` | 100.0% | - | - | - | 665 | 336 | 30 / 57 / 59 | 6,804 | 6,804 | 0 | 6,804 |
| Watermark `>=`, 2 min lookback | 100.0% | - | - | - | 665 | 16,036 | 30 / 57 / 59 | 22,504 | 22,504 | 0 | 22,504 |
| Watermark `>=` + hourly full compare | 0.0% | - | - | - | 0 | 336 | 33 / 1,609 / 3,597 | 110,700 | 110,700 | 0 | 7,469 |
| Watermark `>=` + hourly checksum bisection | 0.0% | - | - | - | 0 | 336 | 33 / 1,609 / 3,597 | 151,677 | 16,132 | 3,707 | 7,469 |
| Log-based CDC (seq-guarded merge) | 0.0% | - | - | - | 0 | 0 | 29 / 57 / 59 | 7,260 | 7,260 | 0 | 7,133 |
| Log-based CDC, no seq guard (ablation) | 0.0% | - | - | - | 0 | 0 | 29 / 57 / 59 | 7,260 | 7,260 | 0 | 7,133 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>=` + hourly full compare | 1,760 / 3,392 | - / - | - / - | - / - |
| Watermark `>=` + hourly checksum bisection | 1,760 / 3,392 | - / - | - / - | - / - |
| Log-based CDC (seq-guarded merge) | 27 / 56 | - / - | - / - | - / - |
| Log-based CDC, no seq guard (ablation) | 27 / 56 | - / - | - / - | - / - |

## silent_updates

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | 73.1% | - | - | 358 | 0 | 31 / 57 / 11,848 | 6,596 | 6,596 | 0 | 6,596 |
| Watermark `>=` | - | 73.1% | - | - | 358 | 351 | 31 / 57 / 11,848 | 6,947 | 6,947 | 0 | 6,947 |
| Watermark `>=`, 2 min lookback | - | 68.0% | - | - | 336 | 15,717 | 30 / 57 / 11,848 | 22,360 | 22,360 | 0 | 22,360 |
| Watermark `>=` + hourly full compare | - | 0.0% | - | - | 0 | 351 | 32 / 533 / 3,591 | 113,385 | 113,385 | 0 | 7,329 |
| Watermark `>=` + hourly checksum bisection | - | 0.0% | - | - | 0 | 351 | 32 / 533 / 3,591 | 134,361 | 11,923 | 2,666 | 7,329 |
| Log-based CDC (seq-guarded merge) | - | 0.0% | - | - | 0 | 0 | 30 / 56 / 59 | 7,215 | 7,215 | 0 | 7,093 |
| Log-based CDC, no seq guard (ablation) | - | 0.0% | - | - | 0 | 0 | 30 / 56 / 59 | 7,215 | 7,215 | 0 | 7,093 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | 419 / 6,640 | - / - | - / - |
| Watermark `>=` | - / - | 419 / 6,640 | - / - | - / - |
| Watermark `>=`, 2 min lookback | - / - | 200 / 5,108 | - / - | - / - |
| Watermark `>=` + hourly full compare | - / - | 1,227 / 3,380 | - / - | - / - |
| Watermark `>=` + hourly checksum bisection | - / - | 1,227 / 3,380 | - / - | - / - |
| Log-based CDC (seq-guarded merge) | - / - | 29 / 57 | - / - | - / - |
| Log-based CDC, no seq guard (ablation) | - / - | 29 / 57 | - / - | - / - |

## late_commits

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | 56.0% | - | 207 | 0 | 30 / 58 / 11,462 | 6,756 | 6,756 | 0 | 6,756 |
| Watermark `>=` | - | - | 55.2% | - | 204 | 345 | 30 / 58 / 11,462 | 7,104 | 7,104 | 0 | 7,104 |
| Watermark `>=`, 2 min lookback | - | - | 42.4% | - | 156 | 16,846 | 30 / 57 / 11,462 | 23,691 | 23,691 | 0 | 23,691 |
| Watermark `>=` + hourly full compare | - | - | 0.0% | - | 0 | 345 | 31 / 59 / 3,595 | 113,205 | 113,205 | 0 | 7,328 |
| Watermark `>=` + hourly checksum bisection | - | - | 0.0% | - | 0 | 345 | 31 / 59 / 3,595 | 126,427 | 10,277 | 2,289 | 7,328 |
| Log-based CDC (seq-guarded merge) | - | - | 0.0% | - | 0 | 0 | 29 / 56 / 59 | 7,232 | 7,232 | 0 | 7,088 |
| Log-based CDC, no seq guard (ablation) | - | - | 0.0% | - | 0 | 0 | 29 / 56 / 59 | 7,232 | 7,232 | 0 | 7,088 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | - / - | 282 / 1,801 | - / - |
| Watermark `>=` | - / - | - / - | 278 / 1,801 | - / - |
| Watermark `>=`, 2 min lookback | - / - | - / - | 49 / 1,153 | - / - |
| Watermark `>=` + hourly full compare | - / - | - / - | 711 / 3,252 | - / - |
| Watermark `>=` + hourly checksum bisection | - / - | - / - | 711 / 3,252 | - / - |
| Log-based CDC (seq-guarded merge) | - / - | - / - | 30 / 57 | - / - |
| Log-based CDC, no seq guard (ablation) | - / - | - / - | 30 / 57 | - / - |

## boundary

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | 65.0% | 76 | 0 | 29 / 57 / 9,960 | 7,212 | 7,212 | 0 | 7,212 |
| Watermark `>=` | - | - | - | 0.0% | 0 | 399 | 29 / 58 / 60 | 7,723 | 7,723 | 0 | 7,723 |
| Watermark `>=`, 2 min lookback | - | - | - | 0.0% | 0 | 18,462 | 29 / 58 / 60 | 25,786 | 25,786 | 0 | 25,786 |
| Watermark `>=` + hourly full compare | - | - | - | 0.0% | 0 | 399 | 29 / 58 / 60 | 113,790 | 113,790 | 0 | 7,723 |
| Watermark `>=` + hourly checksum bisection | - | - | - | 0.0% | 0 | 399 | 29 / 58 / 60 | 113,790 | 7,723 | 1,660 | 7,723 |
| Log-based CDC (seq-guarded merge) | - | - | - | 0.0% | 0 | 0 | 29 / 58 / 60 | 7,455 | 7,455 | 0 | 7,324 |
| Log-based CDC, no seq guard (ablation) | - | - | - | 0.0% | 0 | 0 | 29 / 58 / 60 | 7,455 | 7,455 | 0 | 7,324 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | - / - | - / - | 240 / 1,440 |
| Watermark `>=` | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=`, 2 min lookback | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=` + hourly full compare | - / - | - / - | - / - | 60 / 60 |
| Watermark `>=` + hourly checksum bisection | - / - | - / - | - / - | 60 / 60 |
| Log-based CDC (seq-guarded merge) | - / - | - / - | - / - | 60 / 60 |
| Log-based CDC, no seq guard (ablation) | - / - | - / - | - / - | 60 / 60 |

## outage

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 34 / 1,171 / 1,917 | 6,848 | 6,848 | 0 | 6,848 |
| Watermark `>=` | - | - | - | - | 0 | 332 | 34 / 1,171 / 1,917 | 7,180 | 7,180 | 0 | 7,180 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 15,659 | 34 / 1,171 / 1,917 | 22,507 | 22,507 | 0 | 22,507 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 332 | 34 / 1,171 / 1,917 | 113,579 | 113,579 | 0 | 7,180 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 332 | 34 / 1,171 / 1,917 | 113,579 | 7,180 | 1,666 | 7,180 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 34 / 1,171 / 1,917 | 7,221 | 7,221 | 0 | 6,848 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 34 / 1,171 / 1,917 | 7,221 | 7,221 | 0 | 6,848 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | outage: mean 220 s, max 220 s (1) | 0 | 0 |
| Watermark `>=` | outage: mean 220 s, max 220 s (1) | 0 | 0 |
| Watermark `>=`, 2 min lookback | outage: mean 220 s, max 220 s (1) | 0 | 0 |
| Watermark `>=` + hourly full compare | outage: mean 220 s, max 220 s (1) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | outage: mean 220 s, max 220 s (1) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | outage: mean 220 s, max 220 s (1) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | outage: mean 220 s, max 220 s (1) | 0 | 0 |

## frozen_export

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 0 | 40 / 2,945 / 3,620 | 6,596 | 6,596 | 0 | 6,596 |
| Watermark `>=` | - | - | - | - | 0 | 405 | 40 / 2,945 / 3,620 | 7,001 | 7,001 | 0 | 7,001 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 18,917 | 40 / 2,945 / 3,620 | 25,513 | 25,513 | 0 | 25,513 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 405 | 40 / 2,945 / 3,620 | 113,013 | 113,013 | 0 | 7,001 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 405 | 40 / 2,945 / 3,620 | 113,013 | 7,001 | 1,659 | 7,001 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 0 | 40 / 2,945 / 3,620 | 7,305 | 7,305 | 0 | 6,596 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 0 | 0 | 40 / 2,945 / 3,620 | 7,305 | 7,305 | 0 | 6,596 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | frozen_export: mean 202 s, max 202 s (1) | 0 | 0 |
| Watermark `>=` | frozen_export: mean 202 s, max 202 s (1) | 0 | 0 |
| Watermark `>=`, 2 min lookback | frozen_export: mean 202 s, max 202 s (1) | 0 | 0 |
| Watermark `>=` + hourly full compare | frozen_export: mean 202 s, max 202 s (1) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | frozen_export: mean 202 s, max 202 s (1) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | frozen_export: mean 202 s, max 202 s (1) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | frozen_export: mean 202 s, max 202 s (1) | 0 | 0 |

## out_of_order

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | - | - | - | - | 0 | 156 | 37 / 283 / 359 | 7,031 | 7,031 | 0 | 6,995 |
| Watermark `>=` | - | - | - | - | 0 | 515 | 37 / 280 / 359 | 7,385 | 7,385 | 0 | 7,328 |
| Watermark `>=`, 2 min lookback | - | - | - | - | 0 | 17,203 | 37 / 187 / 358 | 23,824 | 23,824 | 0 | 22,791 |
| Watermark `>=` + hourly full compare | - | - | - | - | 0 | 573 | 37 / 280 / 359 | 113,586 | 113,586 | 0 | 7,386 |
| Watermark `>=` + hourly checksum bisection | - | - | - | - | 0 | 573 | 37 / 280 / 359 | 116,228 | 8,002 | 1,790 | 7,386 |
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 156 | 37 / 283 / 359 | 7,152 | 7,152 | 0 | 6,995 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 15 | 156 | 37 / 283 / 359 | 7,152 | 7,152 | 0 | 7,151 |

## all_faults

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Watermark `>` | 99.9% | 71.1% | 43.0% | 55.1% | 1,175 | 126 | 54 / 2,940 / 9,984 | 5,326 | 5,326 | 0 | 5,313 |
| Watermark `>=` | 99.9% | 70.4% | 42.7% | 0.8% | 1,109 | 593 | 54 / 2,921 / 9,984 | 5,872 | 5,872 | 0 | 5,836 |
| Watermark `>=`, 2 min lookback | 100.0% | 66.2% | 35.0% | 0.8% | 1,084 | 14,435 | 54 / 2,921 / 9,984 | 19,549 | 19,549 | 0 | 18,474 |
| Watermark `>=` + hourly full compare | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 593 | 120 / 3,391 / 5,157 | 109,515 | 109,515 | 0 | 6,983 |
| Watermark `>=` + hourly checksum bisection | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 593 | 120 / 3,391 / 5,157 | 169,219 | 20,990 | 4,524 | 6,983 |
| Log-based CDC (seq-guarded merge) | 0.0% | 0.0% | 0.0% | 0.0% | 0 | 162 | 52 / 2,889 / 3,619 | 7,341 | 7,341 | 0 | 6,690 |
| Log-based CDC, no seq guard (ablation) | 0.0% | 0.0% | 0.0% | 0.0% | 3 | 159 | 52 / 2,889 / 3,619 | 7,341 | 7,341 | 0 | 6,852 |

Lag by change kind, p50 / p95 seconds (delivered changes only):

| Strategy | Deletes | Silent updates | Late commits | Same-second commits |
|---|---|---|---|---|
| Watermark `>` | - / - | 645 / 4,860 | 998 / 3,629 | 960 / 5,460 |
| Watermark `>=` | - / - | 635 / 4,860 | 998 / 3,629 | 60 / 3,000 |
| Watermark `>=`, 2 min lookback | - / - | 409 / 4,641 | 596 / 3,366 | 60 / 3,000 |
| Watermark `>=` + hourly full compare | 2,216 / 4,395 | 1,605 / 4,322 | 1,270 / 4,236 | 60 / 3,060 |
| Watermark `>=` + hourly checksum bisection | 2,216 / 4,395 | 1,605 / 4,322 | 1,270 / 4,236 | 60 / 3,060 |
| Log-based CDC (seq-guarded merge) | 48 / 2,812 | 47 / 2,984 | 55 / 2,830 | 60 / 3,060 |
| Log-based CDC, no seq guard (ablation) | 48 / 2,812 | 47 / 2,984 | 55 / 2,830 | 60 / 3,060 |

Alarms (detection delay from the start of the fault window):

| Strategy | Detection delay | Windows not detected | False alarms |
|---|---|---|---|
| Watermark `>` | frozen_export: mean 199 s, max 199 s (1); outage: mean 209 s, max 209 s (1) | 0 | 0 |
| Watermark `>=` | frozen_export: mean 199 s, max 199 s (1); outage: mean 209 s, max 209 s (1) | 0 | 0 |
| Watermark `>=`, 2 min lookback | frozen_export: mean 199 s, max 199 s (1); outage: mean 209 s, max 209 s (1) | 0 | 0 |
| Watermark `>=` + hourly full compare | frozen_export: mean 199 s, max 199 s (1); outage: mean 209 s, max 209 s (1) | 0 | 0 |
| Watermark `>=` + hourly checksum bisection | frozen_export: mean 199 s, max 199 s (1); outage: mean 209 s, max 209 s (1) | 0 | 0 |
| Log-based CDC (seq-guarded merge) | frozen_export: mean 199 s, max 199 s (1); outage: mean 209 s, max 209 s (1) | 0 | 0 |
| Log-based CDC, no seq guard (ablation) | frozen_export: mean 199 s, max 199 s (1); outage: mean 209 s, max 209 s (1) | 0 | 0 |
