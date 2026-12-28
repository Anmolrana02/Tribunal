"""The OpenRouter budget: checked before every paid call (FR12), and the spend report.

Before a call, this must fit inside ``budget.openrouter_usd`` (config.yaml):

    what the key has used, as OpenRouter reports it (``GET /api/v1/key``)
  + calls this process finished in the last minute (the report may not have them yet)
  + a reservation for every call in flight right now (advocates run at the same time)
  + a cautious estimate of the next call

and the last three must also fit in the credit the key has left. OpenRouter's report is the source
of truth: it knows about every machine that uses the key. If it cannot be reached, the spend is
added up from the files of runs/ and eval/ plus this process's calls, which is all we can know.
If the next call does not fit, it is refused and nothing is sent.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

from tribunal.config import REPO_ROOT, budget_limit

SPEND_DIRS = (REPO_ROOT / "runs", REPO_ROOT / "eval")
METERED = "openrouter"
SAFETY_FACTOR = 1.25
KEY_URL = "https://openrouter.ai/api/v1/key"
REPORT_MAX_AGE_S = 5  # one report serves the calls that start together
REPORT_LAG_S = 60  # a call finished more recently than this may be missing from the report
_RECORD_KEYS = {"provider", "attempt", "request", "outcome", "latency_s"}  # what makes a dict a CallRecord


class BudgetExceeded(Exception):
    """The next call could pass the limit. Nothing was sent."""


def estimate_usd(prompt_bytes: int, max_tokens: int, price_in: float, price_out: float) -> float:
    """A cautious ceiling for one call: 2 bytes per input token (English is nearer 4), the whole
    output allowance used, and 25% on top. Prices are US dollars per million tokens."""
    return (prompt_bytes / 2 * price_in + max_tokens * price_out) / 1e6 * SAFETY_FACTOR


TRIAL_REQUEST_BYTES = 40_000  # more than any request of a trial, the judges' included (tested on the v2 demo run)


def trial_estimate(seats: dict[str, dict[str, Any]]) -> float:
    """A cautious ceiling for one whole trial, one call per role. 0 if no role is played through OpenRouter."""
    return sum(estimate_usd(TRIAL_REQUEST_BYTES, s["max_tokens"], s["price_in"], s["price_out"])
               for s in seats.values() if s["provider"] == METERED)


# --- what OpenRouter says about the key --------------------------------------------------------------

class KeyCredit(NamedTuple):
    """US dollars. ``limit`` and ``remaining`` are None for a key without a limit."""

    used: float
    limit: float | None
    remaining: float | None


def key_credit(transport: Any = None) -> KeyCredit | None:
    """The key's usage and credit from OpenRouter, or None if that cannot be had (no key, no
    network, an error, an answer we do not understand). Free, and never raises or shows the key."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return None
    try:
        import httpx

        with httpx.Client(timeout=5, transport=transport) as http:
            data = http.get(KEY_URL, headers={"Authorization": f"Bearer {key}"}).raise_for_status().json()["data"]
        # an account can set other budgets on the key: the tightest one is what is really left
        left = [data["limit_remaining"], *(b["remaining_usd"] for b in data.get("budgets") or [])]
        left = [float(x) for x in left if x is not None]
        return KeyCredit(float(data["usage"]), None if data["limit"] is None else float(data["limit"]),
                         min(left) if left else None)
    except Exception:  # noqa: BLE001 - whatever went wrong, the caller falls back to our own files
        return None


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

    def __init__(self, limit_usd: float, dirs: Iterable[Path] = SPEND_DIRS,
                 credit: Callable[[], KeyCredit | None] | None = None, clock: Callable[[], float] = time.monotonic):
        self.limit_usd = limit_usd
        self._credit, self._clock = credit, clock
        self._report: tuple[float, KeyCredit | None] | None = None  # (when, what), None if it failed
        self._recent: list[tuple[float, float]] = []  # (when, cost) of the calls this process finished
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

    def _key_report(self) -> KeyCredit | None:
        if self._credit is None:
            return None
        now = self._clock()
        if self._report is None or now - self._report[0] > REPORT_MAX_AGE_S:
            self._report = (now, self._credit())
        return self._report[1]

    def _check(self, estimate: float, what: str) -> None:
        held, report = sum(self._reserved.values()), self._key_report()
        if report is None:
            spent, source = self._spent(), "saved in our files"
        else:
            now = self._clock()
            self._recent = [(t, c) for t, c in self._recent if now - t <= REPORT_LAG_S]
            recent = sum(c for _, c in self._recent)
            spent, source = report.used + recent, "reported by OpenRouter"
            if report.remaining is not None and recent + held + estimate > report.remaining:
                raise BudgetExceeded(
                    f"OpenRouter budget: {what} could cost up to ${estimate:.4f}, and the key has "
                    f"${report.remaining:.4f} of credit left, of which ${recent + held:.4f} is held for calls in "
                    "flight or just finished. No call was made.")
        if spent + held + estimate > self.limit_usd:
            raise BudgetExceeded(
                f"OpenRouter budget: {what} could cost up to ${estimate:.4f}, and ${spent:.4f} is spent ({source}) plus "
                f"${held:.4f} held for calls in flight, of a limit of ${self.limit_usd:.2f} "
                "(budget.openrouter_usd in config.yaml). No call was made.")

    def refusal(self, estimate: float, what: str = "this call") -> str | None:
        """Why ``estimate`` dollars would not fit right now, or None if they would. Holds nothing."""
        with self._lock:
            try:
                self._check(estimate, what)
            except BudgetExceeded as exc:
                return str(exc)
            return None

    def reserve(self, estimate: float) -> int:
        """Hold ``estimate`` dollars for one call, or raise ``BudgetExceeded``."""
        with self._lock:
            self._check(estimate, "this call")
            self._next += 1
            self._reserved[self._next] = estimate
            return self._next

    def settle(self, reservation: int, call_id: str, cost: float) -> None:
        """The call is over: replace its reservation by what it cost."""
        with self._lock:
            del self._reserved[reservation]
            self._settled[call_id] = self._settled.get(call_id, 0.0) + cost
            self._recent.append((self._clock(), cost))


_default: BudgetGuard | None = None
_default_lock = threading.Lock()


def default_guard() -> BudgetGuard:
    global _default
    with _default_lock:
        if _default is None:
            _default = BudgetGuard(budget_limit(), credit=key_credit)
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
