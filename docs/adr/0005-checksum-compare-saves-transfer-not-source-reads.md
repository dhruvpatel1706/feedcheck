# 0005. The checksum compare saves transfer, not source reads

Status: accepted, 2026-12-10

## Context
A full compare ships every source row to the loader every cycle. A checksum compare ships bucket hashes and only the rows of buckets that differ. The tempting claim is that it is "cheaper".

## Decision
Offer the checksum-bucket compare with bisection (64-key top buckets, fanout 4, 16-key leaves by default), and state its cost honestly: the source still reads every row on the first pass, and bisection re-reads the ranges that differ.

## Evidence
- All-faults scenario, 5 seeds: 168,331.8 rows read at the source against 109,477 for the full compare (1.54x), and 21,013.4 rows shipped against 109,477 (19.2%), plus 4,464.8 hashes (`results/quick/summary.md`).
- Bucket-shape sweep, seeds 0-2: reads from 1.14x (flat, 16-key top buckets) to 2.38x (1,024-key top buckets) the full compare; shipped rows 19.0% (16-key leaves) or 12.5% (8-key leaves) (`results/sweep_checksum/sweep.md`).
- A property test checks that bisection finds exactly the rows a full compare finds.

## Consequences
Choose it when the network or the sink is the bottleneck. When the database is the bottleneck, it does not help; only a log does. If drift is dense, prefer flat buckets.
