"""Cost protection for the hosted app (SPEC section 7): a daily cap for each version and one
concurrency cap for both.

One ``TrialLimits`` is shared by every visitor of the running app process. It lives in memory:
it resets when the app restarts or goes to sleep (the hosted server's disk and memory are
temporary too), so it is a guard against runaway use, not a billing system. The day is UTC.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import NamedTuple

from tribunal.config import DEFAULT_VERSION, VERSIONS


class Started(NamedTuple):
    ok: bool
    reason: str | None = None


class TrialLimits:
    def __init__(self, daily_cap: int | dict[str, int], max_concurrent: int, today: Callable[[], date] | None = None):
        """``daily_cap``: one number for each version ({"v1": 10, "v2": 3}), or the same number for both."""
        self.daily_cap = daily_cap if isinstance(daily_cap, dict) else {v: daily_cap for v in VERSIONS}
        self.max_concurrent = max_concurrent
        self._today = today or (lambda: datetime.now(timezone.utc).date())
        self._lock = threading.Lock()
        self._day = self._today()
        self._started = {v: 0 for v in self.daily_cap}
        self._running = {v: 0 for v in self.daily_cap}

    def _roll(self) -> None:
        if self._today() != self._day:
            self._day, self._started = self._today(), {v: 0 for v in self.daily_cap}

    def try_start(self, version: str = DEFAULT_VERSION) -> Started:
        """Ask to start one trial. If allowed, it is counted now and ``finish`` must follow."""
        with self._lock:
            self._roll()
            if self._started[version] >= self.daily_cap[version]:
                return Started(False, f"The daily limit of {self.daily_cap[version]} new {version} trials has been reached "
                                      "for this app. It resets at midnight UTC. Saved trials can still be read.")
            running = sum(self._running.values())
            if running >= self.max_concurrent:
                return Started(False, f"{running} trials are running right now, which is the most this app "
                                      "runs at once. Please try again in a few minutes.")
            self._started[version] += 1
            self._running[version] += 1
            return Started(True)

    def finish(self, version: str = DEFAULT_VERSION) -> None:
        with self._lock:
            self._running[version] = max(0, self._running[version] - 1)

    def started_today(self, version: str = DEFAULT_VERSION) -> int:
        with self._lock:
            self._roll()
            return self._started[version]

    def running(self, version: str = DEFAULT_VERSION) -> int:
        with self._lock:
            return self._running[version]
