"""One trial running in the background for one browser session.

Why a thread: in Streamlit, touching any widget while a script runs stops that script. A trial
run inside the page script would be cancelled by a stray click, after the API calls were paid for.
The thread only writes to this plain object (never to Streamlit); the page reads it.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.config import DEFAULT_VERSION
from tribunal.graph import ClientFactory, run_trial
from tribunal.storage import redact_keys as scrub
from tribunal.ui.limits import TrialLimits

AGENTS = (*ADVOCATE_SLUGS, *JUDGE_SLUGS)


class TrialJob:
    def __init__(self, seed: int, factory: ClientFactory, runs_dir: Path, limits: TrialLimits,
                 runner: Callable[..., object] = run_trial, version: str = DEFAULT_VERSION):
        self.seed, self.version = seed, version
        self._factory, self._runs_dir, self._limits, self._runner = factory, runs_dir, limits, runner
        self._lock = threading.Lock()
        self._states = {slug: "waiting" for slug in AGENTS}
        self._status = "running"  # running | ok | partial | failed | crashed
        self._error: str | None = None
        self._run_id: str | None = None
        self.thread = threading.Thread(target=self._work, name="trial-job", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _on_progress(self, slug: str, state: str) -> None:
        with self._lock:
            self._states[slug] = state

    def _work(self) -> None:
        try:
            store = self._runner(seed=self.seed, version=self.version, factory=self._factory, runs_dir=self._runs_dir,
                                 progress=self._on_progress, source="app")
            with self._lock:
                self._status, self._error, self._run_id = store.status, store.data.get("error"), store.run_id
        except BaseException as exc:  # noqa: BLE001 - the page must hear about it, whatever it was
            with self._lock:
                self._status, self._error = "crashed", scrub(f"{type(exc).__name__}: {exc}")
        finally:
            self._limits.finish(self.version)

    # -- what the page reads -------------------------------------------------------------
    @property
    def finished(self) -> bool:
        with self._lock:
            return self._status != "running"

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def error(self) -> str | None:
        with self._lock:
            return scrub(self._error) if self._error else None

    @property
    def run_id(self) -> str | None:
        with self._lock:
            return self._run_id

    def states(self) -> dict[str, str]:
        with self._lock:
            return dict(self._states)
