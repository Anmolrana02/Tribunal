"""The OpenRouter budget: checked before every paid call (FR12), and the spend report.

Before a call, this must fit inside ``budget.openrouter_usd`` (config.yaml):

    cost recorded in the files of runs/ and eval/
  + cost of calls that finished but are not in a file yet (an agent is saved when it is done)
  + a reservation for every call in flight right now (advocates run at the same time)
  + a cautious estimate of the next call

If it does not fit, the call is refused and nothing is sent. The guard sees only this machine's
files and this process's calls; the credit limit on the OpenRouter key is the outer limit.
"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from tribunal.config import REPO_ROOT, budget_limit

SPEND_DIRS = (REPO_ROOT / "runs", REPO_ROOT / "eval")
METERED = "openrouter"
SAFETY_FACTOR = 1.25
_RECORD_KEYS = {"provider", "attempt", "request", "outcome", "latency_s"}  # what makes a dict a CallRecord


class BudgetExceeded(Exception):
    """The next call could pass the limit. Nothing was sent."""


def estimate_usd(prompt_bytes: int, max_tokens: int, price_in: float, price_out: float) -> float:
    """A cautious ceiling for one call: 2 bytes per input token (English is nearer 4), the whole
    output allowance used, and 25% on top. Prices are US dollars per million tokens."""
    return (prompt_bytes / 2 * price_in + max_tokens * price_out) / 1e6 * SAFETY_FACTOR


# --- reading the saved files ------------------------------------------------------------------------

def _walk(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if _RECORD_KEYS <= set(node):
            yield node
            return
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            yield from _walk(child)


def _read(path: Path) -> Any:
    for attempt in range(20):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:  # Windows: the file is being replaced at this moment
            if attempt == 19:
                raise
            time.sleep(0.05)


def _calls_in(path: Path) -> dict[str, dict[str, Any]]:
    """{call id: the few fields the spend report needs} for every saved call in one file."""
    out = {}
    for n, r in enumerate(_walk(_read(path))):
        out[r.get("call_id") or r.get("request_id") or f"{path}#{n}"] = {
            "provider": r["provider"], "model": r["request"].get("model") or r.get("model"),
            "cost_usd": r.get("cost_usd"), "estimated": r.get("cost_source") == "estimated",
            "tokens_in": r.get("input_tokens", 0),
            "tokens_out": r.get("output_tokens", 0) + r.get("thinking_tokens", 0),
        }
    return out


class SpendFiles:
    """Every call saved under some folders. A file is parsed again only when it has changed."""

    def __init__(self, dirs: Iterable[Path] = SPEND_DIRS):
        self.dirs = tuple(dirs)
        self._cache: dict[Path, tuple[tuple[int, int], dict[str, dict[str, Any]]]] = {}

    def calls(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for folder in self.dirs:
            for path in sorted(folder.rglob("*.json")):
                stat = path.stat()
                stamp = (stat.st_mtime_ns, stat.st_size)
                if path not in self._cache or self._cache[path][0] != stamp:
                    self._cache[path] = (stamp, _calls_in(path))
                out.update(self._cache[path][1])  # by call id: a call copied into two files counts once
        return out


# --- the guard -------------------------------------------------------------------------------------

class BudgetGuard:
    """One per process, shared by all clients. Thread-safe."""

    def __init__(self, limit_usd: float, dirs: Iterable[Path] = SPEND_DIRS):
        self.limit_usd = limit_usd
        self._files = SpendFiles(dirs)
        self._settled: dict[str, float] = {}  # call id -> cost, for calls made by this process
        self._reserved: dict[int, float] = {}
        self._next = 0
        self._lock = threading.Lock()

    def _spent(self) -> float:
        try:
            saved = {k: c["cost_usd"] or 0.0 for k, c in self._files.calls().items() if c["provider"] == METERED}
        except (OSError, ValueError) as exc:  # not knowing the spend is a reason to stop, not to go on
            raise BudgetExceeded(f"the spend so far could not be read ({type(exc).__name__}: {exc}); "
                                 "no call was made") from exc
        return sum(max(saved.get(k, 0.0), self._settled.get(k, 0.0)) for k in saved.keys() | self._settled.keys())

    def spent(self) -> float:
        with self._lock:
            return self._spent()

    def reserve(self, estimate: float) -> int:
        """Hold ``estimate`` dollars for one call, or raise ``BudgetExceeded``."""
        with self._lock:
            spent, held = self._spent(), sum(self._reserved.values())
            if spent + held + estimate > self.limit_usd:
                raise BudgetExceeded(
                    f"OpenRouter budget: this call could cost up to ${estimate:.4f}, and ${spent:.4f} is spent plus "
                    f"${held:.4f} held for calls in flight, of a limit of ${self.limit_usd:.2f} "
                    "(budget.openrouter_usd in config.yaml). No call was made.")
            self._next += 1
            self._reserved[self._next] = estimate
            return self._next

    def settle(self, reservation: int, call_id: str, cost: float) -> None:
        """The call is over: replace its reservation by what it cost."""
        with self._lock:
            del self._reserved[reservation]
            self._settled[call_id] = self._settled.get(call_id, 0.0) + cost


_default: BudgetGuard | None = None
_default_lock = threading.Lock()


def default_guard() -> BudgetGuard:
    global _default
    with _default_lock:
        if _default is None:
            _default = BudgetGuard(budget_limit())
        return _default


# --- the report ---------------------------------------------------------------------------------------

def spend_by_model(dirs: Iterable[Path] = SPEND_DIRS) -> list[dict[str, Any]]:
    """One row per provider and model. ``cost_usd`` is None if the provider reports no cost."""
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for call in SpendFiles(dirs).calls().values():
        row = rows.setdefault((call["provider"], call["model"]), {
            "provider": call["provider"], "model": call["model"], "calls": 0, "tokens_in": 0, "tokens_out": 0,
            "cost_usd": None, "estimated_calls": 0})
        row["calls"] += 1
        row["tokens_in"] += call["tokens_in"]
        row["tokens_out"] += call["tokens_out"]
        row["estimated_calls"] += call["estimated"]
        if call["cost_usd"] is not None:
            row["cost_usd"] = (row["cost_usd"] or 0.0) + call["cost_usd"]
    return [rows[k] for k in sorted(rows)]
