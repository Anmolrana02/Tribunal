"""Run all 4 advocates against the real API and save everything to runs/smoke/.

    uv run python scripts/smoke_advocates.py

Needs ANTHROPIC_API_KEY in .env (or the environment). Makes at least 4 paid calls
(more if an output needs a retry). Saves outputs and every CallRecord to
runs/smoke/session3_<timestamp>.json, then prints total tokens and retries.
Exit codes: 0 ok, 1 an advocate failed (the failure is saved too), 2 no API key.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from tribunal.agents import AdvocateFailed, run_advocates
from tribunal.config import REPO_ROOT
from tribunal.llm import CallRecord, LLMClient

OUT_DIR = REPO_ROOT / "runs" / "smoke"


def git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


def totals(records: list[CallRecord]) -> dict:
    return {
        "calls": len(records),
        "retries": sum(1 for r in records if r.attempt > 1),
        "input_tokens": sum(r.input_tokens for r in records),
        "output_tokens": sum(r.output_tokens for r in records),
        "total_tokens": sum(r.input_tokens + r.output_tokens for r in records),
        "latency_s": round(sum(r.latency_s for r in records), 2),
    }


def run_smoke(client: LLMClient, out_dir: Path = OUT_DIR) -> tuple[Path, dict]:
    """Run the 4 advocates, save the result (or the failure), return (path, saved dict)."""
    started = datetime.now(timezone.utc)
    saved: dict = {
        "session": 3,
        "started": started.isoformat(),
        "git_commit": git_commit(),
        "settings": client.settings,
        "status": "ok",
        "advocates": {},
    }
    records: list[CallRecord] = []
    failure: AdvocateFailed | None = None
    try:
        results = run_advocates(client)
    except AdvocateFailed as exc:
        failure = exc
        results = exc.completed
        saved["status"] = "failed"
        saved["failed_advocate"] = exc.slug
        saved["error"] = str(exc)
        saved["failed_records"] = [r.model_dump(mode="json") for r in exc.records]
        records += exc.records
    for slug, res in results.items():
        saved["advocates"][slug] = {
            "output": res.output.model_dump(mode="json"),
            "records": [r.model_dump(mode="json") for r in res.records],
        }
        records += res.records
    saved["totals"] = totals(records)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"session3_{started.strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    saved["_failure"] = failure is not None
    return path, saved


def main() -> int:
    load_dotenv(REPO_ROOT / ".env")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set (.env or environment). No call was made.", file=sys.stderr)
        return 2
    path, saved = run_smoke(LLMClient())
    t = saved["totals"]
    print(f"saved: {path.relative_to(REPO_ROOT)}")
    for slug, adv in saved["advocates"].items():
        print(f"{slug}: {adv['output']['position']}")
    print(f"calls: {t['calls']}  retries: {t['retries']}  "
          f"tokens in/out/total: {t['input_tokens']}/{t['output_tokens']}/{t['total_tokens']}  "
          f"latency: {t['latency_s']}s")
    if saved["status"] != "ok":
        print(f"FAILED: {saved['error']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
