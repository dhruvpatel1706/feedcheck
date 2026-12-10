# 0007. Two error classes; schema drift fails closed

Status: accepted, 2026-12-10

## Context
A connection error is not one thing. "Database unavailable" heals by itself; "login refused" never does, and retrying it can lock the account. Reading one as the other either hammers a dead source or stops a loader that would have recovered. Separately, an upstream team can add a column at any time.

## Decision
- `SourceUnavailable`: exponential backoff from 60 s, capped at 960 s; alarm after 3 consecutive failures; resume on the first success.
- `LoginRefused`: alarm at once, stop, never retry.
- Schema drift: the loader compares the source's column list on every poll; on a change it alarms and stops instead of guessing a mapping.

## Evidence
- Outage scenario: alarm a mean of 208.2 s after the outage began, every window detected, every episode back to 0 wrong rows after recovery (`results/quick/summary.md`).
- `test_login_refused_stops_the_loader_without_retrying`, `test_outage_backs_off_alarms_once_and_recovers`, `test_schema_drift_alarms_and_fails_closed`.

## Consequences
A refused login or a drifted schema needs a person; the RUNBOOK says what to check. Evolving the sink schema automatically is a non-goal.
