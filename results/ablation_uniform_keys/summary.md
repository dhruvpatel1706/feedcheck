# Results
Sink: `memory`. Seeds: 0-4 (5 per cell). Every number is a mean per episode over the seeds, except the missed percentages (pooled counts) and lag percentiles (pooled over every delivered change). Rows read and transferred exclude the initial load, which is the same for every strategy. `-` means the scenario has no changes of that kind.

## out_of_order

| Strategy | Missed deletes | Missed silent updates | Missed late commits | Missed same-second commits | Wrong rows at end | Duplicate deliveries | Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred | Sink writes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Log-based CDC (seq-guarded merge) | - | - | - | - | 0 | 131.8 | 37 / 273 / 359 | 7,176.6 | 7,176.6 | 0 | 7,171.6 |
| Log-based CDC, no seq guard (ablation) | - | - | - | - | 1.4 | 131.8 | 37 / 273 / 359 | 7,176.6 | 7,176.6 | 0 | 7,303.4 |
