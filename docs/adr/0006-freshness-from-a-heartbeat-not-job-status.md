# 0006. Judge freshness from a heartbeat, not from job status

Status: accepted, 2026-12-10

## Context
A frozen export keeps publishing (new partition label, job green) while its content stops changing. Every strategy here reads it happily and stays "green". An identical content hash alone cannot tell a frozen export from a quiet source.

## Decision
The source writes a heartbeat value every 10 s. The monitor reads it through the same path as the loader. Heartbeat older than 180 s while the export keeps publishing raises `frozen_export`; older and not publishing raises `data_stale`.

## Evidence
- Frozen-export scenario: detected in 5 of 5 windows, mean 202.2 s and max 226 s after the freeze began; 0 false alarms in all 315 quick-run episodes (`results/quick/summary.md`).
- A source with no business writes for an hour raises nothing (`test_quiet_source_is_not_mistaken_for_a_frozen_export`).
- When an outage overlaps the freeze, detection waits for the outage to end (all-faults: mean 533.2 s, max 1,424 s).

## Consequences
It needs a heartbeat the source owner agrees to write, or a table known to change every few minutes during the hours that matter. Without one, the fallback (an unchanged content hash across publications) needs a business calendar to avoid false alarms.
