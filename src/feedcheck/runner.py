"""Run one episode: one schedule, one strategy, one sink, on the simulated clock.

Inside each simulated second the order is fixed: fault transitions, commits that land before
the loader's read, the heartbeat, the loader poll (if due), deliveries that are due, then
commits that land after the read in the same second. That last group is what makes the
``>`` versus ``>=`` watermark boundary observable.
"""

from __future__ import annotations

import shutil
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from feedcheck.channel import Channel
from feedcheck.metrics import EpisodeResult, Tracker, percentile
from feedcheck.model import Batch, LoginRefused, Op, Schedule, SourceUnavailable
from feedcheck.monitor import Monitor
from feedcheck.sink import DeltaSink, MemorySink, MirroredSink, Sink
from feedcheck.source import Cost, Gateway, Source
from feedcheck.strategies import (
    StrategyConfig,
    Watermark,
    WatermarkPlusCompare,
    make_strategy,
)


@dataclass(frozen=True)
class RunConfig:
    poll_interval: int = 60
    heartbeat_every: int = 10
    stale_after: int = 180
    fail_alarm_after: int = 3
    max_backoff: int = 960
    reorder_max_delay_polls: int = 5
    reorder_dup_pct: int = 10
    index_updated_at: bool = True
    strategy: StrategyConfig = field(default_factory=StrategyConfig)

    def end_tick(self, duration: int) -> int:
        """Run long enough for one compare after the last change, plus in-flight deliveries."""
        every = self.strategy.compare_every
        settle = (self.reorder_max_delay_polls + 2) * self.poll_interval
        return (duration // every + 1) * every + settle


def _align(tick: int, interval: int) -> int:
    return -(-tick // interval) * interval


def run_episode(
    schedule: Schedule,
    strategy_name: str,
    cfg: RunConfig | None = None,
    *,
    sink: str = "memory",
    workdir: Path | None = None,
) -> EpisodeResult:
    cfg = cfg or RunConfig()
    source = Source(schedule, index_updated_at=cfg.index_updated_at)
    gw = Gateway(source, schedule.faults)
    strategy = make_strategy(strategy_name, cfg.strategy)
    model = MemorySink(guarded=strategy.guarded)
    tmp: Path | None = None
    target: Sink
    if sink == "memory":
        target = model
    elif sink == "delta":
        tmp = Path(tempfile.mkdtemp(prefix="feedcheck-", dir=workdir))
        target = MirroredSink(DeltaSink(tmp / "orders", guarded=strategy.guarded), model)
    else:
        raise ValueError(f"unknown sink {sink!r}")
    tracker = Tracker(source, model)
    for cid in range(len(source.changes)):
        tracker.on_source_change(cid, 0)
    channel = Channel(
        schedule.seed,
        schedule.faults,
        cfg.poll_interval,
        cfg.reorder_max_delay_polls,
        cfg.reorder_dup_pct,
    )
    monitor = Monitor(cfg.stale_after, cfg.fail_alarm_after)
    expected_columns = gw.columns()

    before: defaultdict[int, list[Op]] = defaultdict(list)
    after: defaultdict[int, list[Op]] = defaultdict(list)
    for op in schedule.ops:
        (after if op.after_read else before)[op.tick].append(op)

    end = cfg.end_tick(schedule.duration)
    next_poll, failures, polls, failed, batch_id = 0, 0, 0, 0, 0
    stopped = False
    last_op_tick = max((op.tick for op in schedule.ops), default=0)
    try:
        for tick in range(end + 1):
            gw.on_tick_start(tick)
            for op in before.get(tick, ()):
                tracker.on_source_change(source.apply(op), tick)
            if tick % cfg.heartbeat_every == 0:
                source.beat(tick)
            if not stopped and tick >= next_poll:
                polls += 1
                try:
                    gw.open(tick)
                except LoginRefused as err:
                    failed += 1
                    monitor.failure(tick, err)
                    stopped = True  # never retry a refused login: a person must act
                except SourceUnavailable as err:
                    failed += 1
                    failures += 1
                    monitor.failure(tick, err)
                    backoff = min(cfg.poll_interval * 2 ** (failures - 1), cfg.max_backoff)
                    next_poll = _align(tick + backoff, cfg.poll_interval)
                else:
                    failures = 0
                    columns = gw.columns()
                    if columns != expected_columns:
                        monitor.schema_drift(tick, expected_columns, columns)
                        stopped = True  # fail closed: do not guess a mapping for new columns
                    else:
                        monitor.success(tick, gw.heartbeat(), gw.publication)
                        changes = strategy.poll(gw, target, tick)
                        if changes:
                            channel.send(Batch(batch_id, tick, tuple(changes)), tick)
                            batch_id += 1
                        next_poll = _align(tick + 1, cfg.poll_interval)
            for batch in channel.due(tick):
                offered = tracker.offer(batch)
                tracker.applied(offered, target.apply(batch), tick)
            if tick == 0:  # the initial load is the same for every strategy: do not count it
                gw.cost = Cost()
                tracker.reset_counters()
            for op in after.get(tick, ()):
                tracker.on_source_change(source.apply(op), tick)
        if channel.pending():
            raise AssertionError(f"{channel.pending()} batches still in flight at the end")
        delta_files = 0
        if isinstance(target, MirroredSink):
            target.verify()
            delta_files = target.delta.files()
        if tracker.full_recheck() != tracker.mismatched:
            raise AssertionError("incremental mismatch set drifted from a full recheck")
        if source.db_state() != source.current:
            raise AssertionError("source mirror drifted from the SQLite table")
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)

    changes_by_kind, missed = tracker.tally()
    hist = dict(sorted(tracker.lags.items()))
    converged = None
    if not tracker.mismatched:
        since = tracker.consistent_since if tracker.consistent_since is not None else 0
        converged = max(0, since - last_op_tick)
    extra: dict[str, int] = {}
    if isinstance(target, MirroredSink):
        extra = {"delta_commits": target.delta.commits, "delta_files": delta_files}
    return EpisodeResult(
        scenario=schedule.name,
        strategy=strategy_name,
        seed=schedule.seed,
        changes=changes_by_kind,
        missed=missed,
        final_mismatched_rows=len(tracker.mismatched),
        duplicates=tracker.duplicates,
        sink_writes=tracker.written,
        rows_offered=tracker.offered,
        rows_read_source=gw.cost.rows_read,
        rows_transferred=gw.cost.rows_transferred,
        hashes_transferred=gw.cost.hashes_transferred,
        sink_rows_scanned=target.rows_scanned,
        lag_hist=hist,
        lag_hist_by_kind={
            tag: dict(sorted(tracker.lags_by_tag[tag].items()))
            for tag in sorted(tracker.lags_by_tag)
        },
        lag_p50=percentile(hist, 50),
        lag_p95=percentile(hist, 95),
        lag_p99=percentile(hist, 99),
        lag_max=max(hist) if hist else None,
        converged_after=converged,
        polls=polls,
        failed_polls=failed,
        compares=strategy.compares if isinstance(strategy, WatermarkPlusCompare) else 0,
        batches_delayed=channel.delayed,
        batches_duplicated=channel.duplicated,
        alarms=[(a.tick, str(a.kind)) for a in monitor.alarms],
        final_watermark=strategy.wm if isinstance(strategy, Watermark) else None,
        extra=extra,
    )
