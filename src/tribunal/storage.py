"""Save every trial as runs/<UTC timestamp>_<run_id>.json (the trial audit trail, FR7).

The file is rewritten, atomically, every time an agent finishes (or fails), so a crash
keeps all completed work and ``--resume`` can pick up from it (FR8). It holds, per agent:
the exact prompt sent, the raw reply, the parsed output, the validation errors, retries
(validation and rate-limit), tokens (thinking included), latency and every CallRecord;
and per judge the order the arguments were shown in. API keys are never written: the
text is checked against the keys in the environment before it goes to disk.

Rulings are stored one per judge. Nothing here counts or combines them (rule 3).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tribunal.config import DEFAULT_VERSION, REPO_ROOT, agent_slugs, seat_of
from tribunal.llm import CallRecord

RUNS_DIR = REPO_ROOT / "runs"
KEY_ENV_NAMES = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY")
# Shapes of real keys, anchored to a token start (an opaque base64 string can contain "sk-").
KEY_SHAPES = (
    re.compile(r"(?<![A-Za-z0-9_-])sk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?<![A-Za-z0-9_-])sk-or-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}(?![0-9A-Za-z_-])"),
)
STATUSES = ("running", "ok", "partial", "failed")


class RunStorageError(Exception):
    pass


class KeyInRunFile(RunStorageError):
    """The text about to be saved contains an API key. Nothing was written."""


def prompt_hash(system: str, user: str) -> str:
    return hashlib.sha256(f"{system}\n\x00\n{user}".encode("utf-8")).hexdigest()


# --- which version, and who played whom ----------------------------------------------------------
# Runs saved before the two-versions requirement (Session 9) have no "version" field. They were
# made with one model for every role, so they are read as v1. The files are never edited.

def run_version(data: dict[str, Any]) -> str:
    return data.get("version") or DEFAULT_VERSION


def run_roster(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{agent slug: {provider, model, reasoning}} of a saved run."""
    if data.get("roster"):
        return data["roster"]
    settings = {"provider": data.get("provider"), **data["settings"]}
    return {slug: seat_of(settings, slug) for slug in agent_slugs()}


def version_label(data: dict[str, Any]) -> str:
    """"v1", "v2", or for a run from before the two versions: "earlier v1 run, thinking high"."""
    if data.get("version"):
        return data["version"]
    levels = sorted({str(seat["reasoning"]) for seat in run_roster(data).values()})
    return f"earlier v1 run, thinking {' / '.join(levels)}"


def model_text(data: dict[str, Any]) -> str:
    """The model of a one-model run, or how many models a v2 run used."""
    seats = {f"{s['provider']} / {s['model']}" for s in run_roster(data).values()}
    return seats.pop() if len(seats) == 1 else f"{len(seats)} different models"


def usage(records: list[CallRecord | dict]) -> dict[str, Any]:
    """Tokens, retries, latency and reported cost over one agent's calls."""
    rs = [r if isinstance(r, dict) else r.model_dump(mode="json") for r in records]
    costs = [r["cost_usd"] for r in rs if r.get("cost_usd") is not None]
    return {
        "calls": len(rs),
        "validation_retries": sum(1 for r in rs if r["attempt"] > 1),
        "rate_limit_retries": sum(r.get("rate_limit_retries", 0) for r in rs),
        "input_tokens": sum(r["input_tokens"] for r in rs),
        "output_tokens": sum(r["output_tokens"] for r in rs),
        "thinking_tokens": sum(r["thinking_tokens"] for r in rs),
        "total_tokens": sum(r["input_tokens"] + r["output_tokens"] + r["thinking_tokens"] for r in rs),
        "latency_s": round(sum(r["latency_s"] for r in rs), 2),
        "cost_usd": round(sum(costs), 6) if costs else None,  # None: the provider reports no cost
    }


def agent_entry(
    *,
    role: str,
    system: str,
    user: str,
    records: list[CallRecord],
    output: dict[str, Any] | None,
    error: str | None = None,
    argument_order: list[str] | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One agent's saved result: ``status`` is "ok" (valid output) or "failed" (with ``error``)."""
    recs = [r.model_dump(mode="json") for r in records]
    entry: dict[str, Any] = {
        "role": role,
        "status": "ok" if output is not None else "failed",
        "input_hash": prompt_hash(system, user),
        "prompt": {"system": system, "user": user},
        "raw_reply": recs[-1]["text"] if recs else None,
        "output": output,
        "error": error,
        "validation_errors": [r["validation_error"] for r in recs if r["outcome"] == "invalid"],
        "usage": usage(recs),
        "records": recs,
    }
    if settings is not None:  # who played this role
        entry["provider"], entry["model"] = settings["provider"], settings["model"]
    if argument_order is not None:
        entry["argument_order"] = argument_order  # the order this judge was shown (FR6)
    return entry


def git_info() -> dict[str, Any]:
    def run(*args: str) -> str | None:
        try:
            return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
        except Exception:  # noqa: BLE001
            return None

    status = run("status", "--porcelain")
    return {"git_commit": run("rev-parse", "HEAD"), "git_dirty": bool(status) if status is not None else None}


def redact_keys(text: str) -> str:
    """Replace any API key value from the environment (and key-shaped strings) with ***."""
    for name in KEY_ENV_NAMES:
        value = os.environ.get(name)
        if value and len(value) >= 8:
            text = text.replace(value, "***")
    for shape in KEY_SHAPES:
        text = shape.sub("***", text)
    return text


def _check_no_keys(text: str) -> None:
    for name in KEY_ENV_NAMES:
        value = os.environ.get(name)
        if value and len(value) >= 8 and value in text:
            raise KeyInRunFile(f"the text to save contains the value of {name}; nothing was written")
    for shape in KEY_SHAPES:
        if shape.search(text):
            raise KeyInRunFile("the text to save contains something shaped like an API key; nothing was written")


class RunStore:
    """One run file. Thread-safe: parallel nodes call ``save_agent`` as they finish."""

    def __init__(self, path: Path, data: dict[str, Any]):
        self.path = path
        self.data = data
        self._lock = threading.Lock()

    # -- creating and loading ------------------------------------------------------------
    @classmethod
    def create(cls, *, settings: dict[str, Any], seed: int | str, case_id: str,
               runs_dir: Path = RUNS_DIR, run_id: str | None = None, source: str = "cli",
               version: str = DEFAULT_VERSION, roster: dict[str, dict[str, Any]] | None = None) -> RunStore:
        """``settings``: what every role shares (v1: everything; v2: no model, it is in ``roster``)."""
        now = datetime.now(timezone.utc)
        run_id = run_id or uuid.uuid4().hex[:8]
        data = {
            "run_id": run_id,
            "created": now.isoformat(),
            "updated": now.isoformat(),
            "case_id": case_id,
            **git_info(),
            "version": version,  # v1: one model for all 7 roles; v2: 7 different models
            "roster": roster or {slug: seat_of(settings, slug) for slug in agent_slugs()},
            "provider": settings.get("provider"),
            "settings": settings,
            "seed": seed,
            "source": source,  # "cli" or "app": who started this run (the hosted app's runs are temporary)
            "status": "running",
            "error": None,
            "elapsed_s": 0.0,  # wall-clock seconds spent running, summed over resumes
            "resumes": [],
            "agents": {},
        }
        path = runs_dir / f"{now.strftime('%Y%m%dT%H%M%SZ')}_{run_id}.json"
        store = cls(path, data)
        store._write()
        return store

    @classmethod
    def load(cls, run_id_or_path: str | Path, runs_dir: Path = RUNS_DIR) -> RunStore:
        path = find_run(run_id_or_path, runs_dir)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(path, data)

    # -- saving --------------------------------------------------------------------------
    def save_agent(self, slug: str, entry: dict[str, Any]) -> None:
        with self._lock:
            self.data["agents"][slug] = entry
            self._write()

    def drop_agents(self, slugs: list[str]) -> None:
        """Take agents out of the run (a resume does this for failed agents, and for rulings whose
        arguments are no longer valid). Their calls stay in ``superseded``: they were made and paid for."""
        with self._lock:
            for slug in slugs:
                entry = self.data["agents"].pop(slug, None)
                if entry is not None:
                    self.data.setdefault("superseded", []).append({"agent": slug, **entry})
            self._write()

    def finish(self, status: str, error: str | None = None, elapsed_s: float = 0.0) -> None:
        if status not in STATUSES:
            raise RunStorageError(f"unknown status {status!r}")
        with self._lock:
            self.data["status"], self.data["error"] = status, error
            self.data["elapsed_s"] = round(self.data.get("elapsed_s", 0.0) + elapsed_s, 2)
            self._write()

    def note_resume(self, reused: list[str]) -> None:
        with self._lock:
            self.data["resumes"].append({"at": datetime.now(timezone.utc).isoformat(), "reused": reused})
            self.data["status"], self.data["error"] = "running", None
            self._write()

    def _write(self) -> None:
        self.data["updated"] = datetime.now(timezone.utc).isoformat()
        text = json.dumps(self.data, indent=2, ensure_ascii=False) + "\n"
        _check_no_keys(text)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        for attempt in range(20):
            try:
                os.replace(tmp, self.path)  # atomic: a crash leaves the old file or the new one
                return
            except PermissionError:  # Windows: a reader (show, the app) has the file open for a moment
                if attempt == 19:
                    tmp.unlink(missing_ok=True)
                    raise
                time.sleep(0.05)

    # -- reading -------------------------------------------------------------------------
    @property
    def run_id(self) -> str:
        return self.data["run_id"]

    @property
    def status(self) -> str:
        return self.data["status"]

    def agent(self, slug: str) -> dict[str, Any] | None:
        return self.data["agents"].get(slug)


def find_run(run_id_or_path: str | Path, runs_dir: Path = RUNS_DIR) -> Path:
    p = Path(run_id_or_path)
    if p.suffix == ".json" and p.is_file():
        return p
    matches = sorted(runs_dir.glob(f"*_{run_id_or_path}.json"))
    if not matches:
        raise RunStorageError(f"no saved run with id {run_id_or_path!r} in {runs_dir}")
    return matches[-1]


def list_runs(runs_dir: Path = RUNS_DIR) -> list[dict[str, Any]]:
    """Saved runs, oldest first: id, date, status, version, models. Top-level files only."""
    out = []
    for path in sorted(runs_dir.glob("*_*.json")):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            out.append({"run_id": path.stem.split("_")[-1], "created": None, "status": "unreadable", "path": path})
            continue
        out.append({"run_id": d["run_id"], "created": d["created"], "status": d["status"],
                    "version": run_version(d), "label": version_label(d), "model": model_text(d),
                    "source": d.get("source", "cli"), "path": path})  # older files have no source: made by the CLI
    return out
