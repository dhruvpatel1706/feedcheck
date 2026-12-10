# 0001. A simulated clock and per-row change lineage

Status: accepted, 2026-12-10

## Context
A lab that compares load strategies is only useful if its numbers reproduce and if "missed" and "late" mean something exact. Wall-clock timing makes runs differ; comparing sink and source content alone cannot tell which change a row reflects (a row can go A, B, back to A).

## Decision
- Time is a simulated clock in whole seconds; within a second the order of fault transitions, commits, heartbeat, poll, deliveries and after-read commits is fixed.
- Every commit and every read takes the next value of one global position counter. Every committed change gets an id in commit order.
- Every row a loader emits carries the id of the change it reflects (from the position of the data it actually read, or the log sequence). The sink keeps it.
- The tracker derives lag, missed changes and duplicates from those ids, and an invariant fails the run if an accepted row ever differs from the change it claims to reflect.

## Consequences
- Two runs of the quick matrix are byte-identical (`results/determinism.txt`).
- Lag is exact per change instead of sampled.
- The invariant found a real bug on the first full-size run (COUNTEREXAMPLES.md, bug 1).
- Loaders must pass the ids through without using them. Code review has to keep it that way; nothing in `strategies.py` branches on `cid`.
