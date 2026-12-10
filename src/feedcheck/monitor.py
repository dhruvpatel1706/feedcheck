"""Alarms that judge the data, not the job status.

A loader can be green while its data is old (a frozen export). The monitor therefore reads a
heartbeat value that the source writes every few seconds, through the same path the loader
uses. If the heartbeat is old while the export keeps publishing, the export is frozen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from feedcheck.model import LoginRefused


class AlarmKind(StrEnum):
    SOURCE_UNAVAILABLE = "source_unavailable"  # N polls in a row failed with a transient error
    LOGIN_REFUSED = "login_refused"  # credentials rejected: loader stops, a person must act
    FROZEN_EXPORT = "frozen_export"  # the export publishes, but its heartbeat is old
    DATA_STALE = "data_stale"  # heartbeat old and the export is not publishing either
    SCHEMA_DRIFT = "schema_drift"  # source columns differ from what the loader expects


@dataclass(frozen=True, slots=True)
class Alarm:
    tick: int
    kind: AlarmKind
    detail: str


@dataclass
class Monitor:
    stale_after: int
    fail_alarm_after: int
    alarms: list[Alarm] = field(default_factory=list)
    consecutive_failures: int = 0
    _open: set[AlarmKind] = field(default_factory=set)
    _last_publication: int | None = None

    def _raise(self, tick: int, kind: AlarmKind, detail: str) -> None:
        if kind not in self._open:
            self._open.add(kind)
            self.alarms.append(Alarm(tick, kind, detail))

    def _clear(self, *kinds: AlarmKind) -> None:
        for kind in kinds:
            self._open.discard(kind)

    def failure(self, tick: int, error: Exception) -> None:
        if isinstance(error, LoginRefused):
            self._raise(tick, AlarmKind.LOGIN_REFUSED, str(error))
            return
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.fail_alarm_after:
            self._raise(
                tick,
                AlarmKind.SOURCE_UNAVAILABLE,
                f"{self.consecutive_failures} polls in a row failed: {error}",
            )

    def success(self, tick: int, heartbeat: int, publication: int) -> None:
        self.consecutive_failures = 0
        self._clear(AlarmKind.SOURCE_UNAVAILABLE)
        moved = self._last_publication is None or publication > self._last_publication
        self._last_publication = publication
        age = tick - heartbeat
        if age <= self.stale_after:
            self._clear(AlarmKind.FROZEN_EXPORT, AlarmKind.DATA_STALE)
        elif moved:
            self._raise(
                tick, AlarmKind.FROZEN_EXPORT, f"export published, but its heartbeat is {age}s old"
            )
        else:
            self._raise(tick, AlarmKind.DATA_STALE, f"heartbeat is {age}s old")

    def schema_drift(self, tick: int, expected: tuple[str, ...], got: tuple[str, ...]) -> None:
        added = [c for c in got if c not in expected]
        removed = [c for c in expected if c not in got]
        self._raise(tick, AlarmKind.SCHEMA_DRIFT, f"added={added} removed={removed}")
