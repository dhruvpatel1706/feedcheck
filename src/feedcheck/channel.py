"""The wire between loader and sink: at-least-once, and out of order during a REORDER window.

Delays and duplicates are a pure function of (seed, send tick), not of how many batches a
strategy sent before, so every strategy faces the same disorder at the same moments.
"""

from __future__ import annotations

import hashlib
import heapq
from dataclasses import dataclass, field

from feedcheck.model import Batch, FaultKind, FaultWindow


def draw(seed: int, tick: int, salt: int) -> int:
    digest = hashlib.blake2b(f"{seed}|{tick}|{salt}".encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big")


@dataclass
class Channel:
    seed: int
    faults: tuple[FaultWindow, ...]
    poll_interval: int
    max_delay_polls: int = 5
    dup_pct: int = 10
    sent: int = 0
    delayed: int = 0
    duplicated: int = 0
    _queue: list[tuple[int, int, Batch]] = field(default_factory=list)
    _n: int = 0

    def _push(self, due: int, batch: Batch) -> None:
        heapq.heappush(self._queue, (due, self._n, batch))
        self._n += 1

    def send(self, batch: Batch, tick: int) -> None:
        self.sent += 1
        if not any(w.kind is FaultKind.REORDER and w.active(tick) for w in self.faults):
            self._push(tick, batch)
            return
        delay = draw(self.seed, tick, 0) % (self.max_delay_polls + 1)
        if delay:
            self.delayed += 1
        self._push(tick + delay * self.poll_interval, batch)
        if draw(self.seed, tick, 1) % 100 < self.dup_pct:
            self.duplicated += 1
            again = 1 + draw(self.seed, tick, 2) % max(1, self.max_delay_polls)
            self._push(tick + again * self.poll_interval, batch)

    def due(self, tick: int) -> list[Batch]:
        out = []
        while self._queue and self._queue[0][0] <= tick:
            out.append(heapq.heappop(self._queue)[2])
        return out

    def pending(self) -> int:
        return len(self._queue)
