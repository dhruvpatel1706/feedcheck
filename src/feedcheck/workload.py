"""Schedules: a seeded generator for experiments and a step compiler for property tests.

``generate`` turns (scenario, seed) into a schedule with Poisson arrivals. ``compile_steps``
turns a short list of abstract steps (what hypothesis generates and shrinks) into a valid
schedule. Both enforce the same rules: keys are never reused, a late commit's stamp is later
than the row's previous commit (it held the row lock), and within one second every commit
after the loader's read stays after it.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, replace

from feedcheck.model import STATUSES, FaultKind, FaultWindow, Op, OpKind, Schedule


def derive_seed(name: str, seed: int) -> int:
    digest = hashlib.blake2b(f"{name}:{seed}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big")


@dataclass(frozen=True)
class Scenario:
    name: str
    initial_rows: int = 20_000
    duration: int = 14_400  # four simulated hours
    ops_per_second: float = 0.5
    insert_share: float = 0.25
    delete_share: float = 0.0
    silent_share: float = 0.0  # share of updates that leave updated_at alone
    late_share: float = 0.0  # share of inserts and updates that commit late
    late_max: int = 600  # seconds between the stamp and the commit, at most
    boundary_share: float = 0.0  # share of read seconds with a commit on each side of the read
    hot_share: float = 0.5  # share of updates that hit a recently inserted row (order lifecycle)
    hot_window: int = 200  # how many of the most recent inserts count as recent
    outage: int = 0  # length of one "database unavailable" window, seconds
    frozen: int = 0  # length of one frozen-export window, seconds
    reorder: int = 0  # length of one out-of-order delivery window, seconds


SCENARIOS: dict[str, Scenario] = {
    s.name: s
    for s in (
        Scenario("control"),
        Scenario("hard_deletes", delete_share=0.10),
        Scenario("silent_updates", silent_share=0.10),
        Scenario("late_commits", late_share=0.05),
        Scenario("boundary", boundary_share=0.5),
        Scenario("outage", outage=1800),
        Scenario("frozen_export", frozen=3600),
        Scenario("out_of_order", reorder=3600),
        Scenario(
            "all_faults",
            delete_share=0.10,
            silent_share=0.10,
            late_share=0.05,
            boundary_share=0.5,
            outage=1800,
            frozen=3600,
            reorder=3600,
        ),
    )
}


class _Keys:
    """Live keys with O(1) random pick and removal, plus the last commit tick of each."""

    def __init__(self, n: int) -> None:
        self.live: list[int] = list(range(1, n + 1))
        self.index: dict[int, int] = {k: i for i, k in enumerate(self.live)}
        self.last: dict[int, int] = dict.fromkeys(self.live, 0)
        self.recent: list[int] = list(self.live)  # insertion order, deleted keys included
        self.next_key = n + 1

    def new(self, tick: int) -> int:
        key = self.next_key
        self.next_key += 1
        self.index[key] = len(self.live)
        self.live.append(key)
        self.recent.append(key)
        self.last[key] = tick
        return key

    def pick(self, rng: random.Random, hot_share: float, hot_window: int) -> int:
        if self.recent and rng.random() < hot_share:
            key = self.recent[-1 - rng.randrange(min(hot_window, len(self.recent)))]
            if key in self.index:
                return key
        return rng.choice(self.live)

    def remove(self, key: int) -> None:
        i = self.index.pop(key)
        tail = self.live.pop()
        if tail != key:
            self.live[i] = tail
            self.index[tail] = i


def _window(
    rng: random.Random, kind: FaultKind, length: int, duration: int, poll: int
) -> FaultWindow:
    # Windows start after the first fifth of the episode and end at least two polls before it
    # ends, shortened if they would not fit.
    length = max(1, min(length, duration - duration // 5 - 2 * poll))
    start = rng.randint(duration // 5, max(duration // 5, duration - length - 2 * poll))
    return FaultWindow(kind, start, start + length)


def generate(sc: Scenario, seed: int, poll_interval: int = 60) -> Schedule:
    rng = random.Random(derive_seed(sc.name, seed))
    initial = tuple(
        (
            k,
            rng.randint(1, 500),
            rng.choice(STATUSES),
            rng.randint(100, 100_000),
            rng.randint(1, 30 * 86_400),
        )
        for k in range(1, sc.initial_rows + 1)
    )
    keys = _Keys(sc.initial_rows)
    ops: list[Op] = []

    def write(tick: int, *, kind: OpKind | None = None, after_read: bool = False) -> None:
        if kind is None:
            r = rng.random()
            if r < sc.insert_share or not keys.live:
                kind = OpKind.INSERT
            elif r < sc.insert_share + sc.delete_share:
                kind = OpKind.DELETE
            elif rng.random() < sc.silent_share:
                kind = OpKind.SILENT_UPDATE
            else:
                kind = OpKind.UPDATE
        status, amount = rng.choice(STATUSES), rng.randint(100, 100_000)
        if kind is OpKind.INSERT:
            lag = 0
            if not after_read and rng.random() < sc.late_share:
                lag = min(rng.randint(1, sc.late_max), tick - 1)
            key = keys.new(tick)
            ops.append(
                Op(
                    tick,
                    kind,
                    key,
                    rng.randint(1, 500),
                    status,
                    amount,
                    stamp_lag=lag,
                    after_read=after_read,
                )
            )
            return
        if kind is OpKind.DELETE:
            key = rng.choice(keys.live)
        else:
            key = keys.pick(rng, sc.hot_share, sc.hot_window)
        lag = 0
        if kind is OpKind.UPDATE and not after_read and rng.random() < sc.late_share:
            # The late transaction stamped the row at tick - lag and held its lock since.
            lag = min(rng.randint(1, sc.late_max), tick - keys.last[key] - 1)
            lag = max(lag, 0)
        keys.last[key] = tick
        if kind is OpKind.DELETE:
            keys.remove(key)
        ops.append(Op(tick, kind, key, 0, status, amount, stamp_lag=lag, after_read=after_read))

    boundary_ticks = [
        p
        for p in range(poll_interval, sc.duration + 1, poll_interval)
        if rng.random() < sc.boundary_share
    ]
    b = 0
    t = 0.0
    while True:
        t += rng.expovariate(sc.ops_per_second)
        tick = int(t) + 1
        # A boundary pair is written once every commit of its second is generated, so the
        # pair's after-read commit really is the last thing to land in that second.
        while b < len(boundary_ticks) and boundary_ticks[b] < tick:
            p = boundary_ticks[b]
            write(p, kind=OpKind.UPDATE if keys.live else OpKind.INSERT)  # read sees this one
            write(p, kind=OpKind.UPDATE if keys.live else OpKind.INSERT, after_read=True)
            b += 1
        if tick > sc.duration:
            break
        write(tick)

    faults: list[FaultWindow] = []
    if sc.outage:
        faults.append(_window(rng, FaultKind.OUTAGE, sc.outage, sc.duration, poll_interval))
    if sc.frozen:
        faults.append(_window(rng, FaultKind.FROZEN_EXPORT, sc.frozen, sc.duration, poll_interval))
    if sc.reorder:
        faults.append(_window(rng, FaultKind.REORDER, sc.reorder, sc.duration, poll_interval))
    ordered = sorted(enumerate(ops), key=lambda io: (io[1].tick, io[1].after_read, io[0]))
    return Schedule(
        sc.name, seed, initial, tuple(op for _, op in ordered), tuple(faults), sc.duration
    )


@dataclass(frozen=True)
class Step:
    """One abstract write, as hypothesis generates it. ``compile_steps`` makes it valid.

    Steps carry absolute ticks, not gaps, so the shrinker can delete one step without moving
    every later one.
    """

    at: int  # requested commit second
    kind: OpKind
    pick: int = 0  # which live key, modulo the number of live keys
    late: int = 0  # requested stamp lag in seconds (0 = on time)
    after_read: bool = False  # land in the next read second, just after the read
    amount: int = 0


def compile_steps(
    steps: list[Step] | tuple[Step, ...],
    *,
    initial: int = 2,
    poll_interval: int = 5,
    faults: tuple[FaultWindow, ...] = (),
    name: str = "steps",
    seed: int = 0,
) -> Schedule:
    placed = []
    for i, st in enumerate(steps):
        tick = max(1, st.at)
        if st.after_read:
            tick = -(-tick // poll_interval) * poll_interval
        placed.append((tick, st.after_read, i, st))
    placed.sort(key=lambda p: (p[0], p[1], p[2]))  # commit order; keys are chosen in it
    keys = _Keys(initial)
    ops: list[Op] = []
    for tick, after, _, st in placed:
        kind = st.kind if keys.live else OpKind.INSERT
        status = STATUSES[st.amount % len(STATUSES)]
        amount = 100 + st.amount
        if kind is OpKind.INSERT:
            lag = 0 if after else max(0, min(st.late, tick - 1))
            key = keys.new(tick)
            ops.append(Op(tick, kind, key, 1, status, amount, stamp_lag=lag, after_read=after))
            continue
        key = keys.live[st.pick % len(keys.live)]
        lag = 0
        if kind is OpKind.UPDATE and not after:
            lag = max(0, min(st.late, tick - keys.last[key] - 1))
        keys.last[key] = tick
        if kind is OpKind.DELETE:
            keys.remove(key)
        ops.append(Op(tick, kind, key, 0, status, amount, stamp_lag=lag, after_read=after))
    last = max([op.tick for op in ops] + [w.end for w in faults] + [0])
    initial_rows = tuple((k, 1, "new", 100, 100 + k) for k in range(1, initial + 1))
    return Schedule(name, seed, initial_rows, tuple(ops), faults, last + poll_interval)


def with_name(schedule: Schedule, name: str) -> Schedule:
    return replace(schedule, name=name)
