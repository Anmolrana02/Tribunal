"""Cost protection for the hosted app (SPEC section 7): a daily cap and a concurrency cap.

One ``TrialLimits`` is shared by every visitor of the running app process. It lives in memory:
it resets when the app restarts or goes to sleep (the hosted server's disk and memory are
temporary too), so it is a guard against runaway use, not a billing system. The day is UTC.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import NamedTuple


class Started(NamedTuple):
    ok: bool
    reason: str | None = None


class TrialLimits:
    def __init__(self, daily_cap: int, max_concurrent: int, today: Callable[[], date] | None = None):
        self.daily_cap, self.max_concurrent = daily_cap, max_concurrent
        self._today = today or (lambda: datetime.now(timezone.utc).date())
        self._lock = threading.Lock()
        self._day = self._today()
        self._started_today = 0
        self._running = 0

    def _roll(self) -> None:
        if self._today() != self._day:
            self._day, self._started_today = self._today(), 0

    def try_start(self) -> Started:
        """Ask to start one trial. If allowed, it is counted now and ``finish`` must follow."""
        with self._lock:
            self._roll()
            if self._started_today >= self.daily_cap:
                return Started(False, f"The daily limit of {self.daily_cap} new trials has been reached "
                                      "for this app. It resets at midnight UTC. Saved trials can still be read.")
            if self._running >= self.max_concurrent:
                return Started(False, f"{self._running} trials are running right now, which is the most this app "
                                      "runs at once. Please try again in a few minutes.")
            self._started_today += 1
            self._running += 1
            return Started(True)

    def finish(self) -> None:
        with self._lock:
            self._running = max(0, self._running - 1)

    @property
    def started_today(self) -> int:
        with self._lock:
            self._roll()
            return self._started_today

    @property
    def running(self) -> int:
        with self._lock:
            return self._running
