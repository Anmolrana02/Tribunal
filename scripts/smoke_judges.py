"""Live smoke test for the 3 judges (Session 4). Makes real API calls.

Loads the 4 parsed advocate outputs from the Session 3 run file (the advocates are NOT
re-run), runs the 3 judges, saves runs/smoke/session4_<timestamp>.json with the argument
order each judge was shown, and prints tokens, thinking tokens, retries and time per judge.
It prints each ruling on its own and never counts or combines them.
Exit codes: 0 ok, 1 a judge failed (the failure is saved too), 2 no API key.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from tribunal.agents import JudgeFailed, run_judges
from tribunal.config import REPO_ROOT
from tribunal.llm import CallRecord, LLMClient
from tribunal.schemas import AdvocateOutput

OUT_DIR = REPO_ROOT / "runs" / "smoke"
ADVOCATE_RUN = OUT_DIR / "session3_20261223T060936Z.json"
SEED = 20261223


def git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        return None


def load_arguments(path: Path = ADVOCATE_RUN) -> dict[str, AdvocateOutput]:
    """The parsed advocate outputs only: no records, raw text or thinking are read out."""
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved.get("status") != "ok":
        raise ValueError(f"{path} is not a successful advocate run")
    return {slug: AdvocateOutput.model_validate(a["output"]) for slug, a in saved["advocates"].items()}


def usage(records: list[CallRecord]) -> dict:
    """Tokens: Gemini reports thinking tokens apart (thinking_tokens); on Anthropic they are inside output."""
    return {
        "calls": len(records),
        "retries": sum(1 for r in records if r.attempt > 1),
        "input_tokens": sum(r.input_tokens for r in records),
        "output_tokens": sum(r.output_tokens for r in records),
        "thinking_tokens": sum(r.thinking_tokens for r in records),
        "total_tokens": sum(r.input_tokens + r.output_tokens + r.thinking_tokens for r in records),
        "latency_s": round(sum(r.latency_s for r in records), 2),
    }


def run_smoke(
    client: LLMClient,
    arguments: dict[str, AdvocateOutput],
    out_dir: Path = OUT_DIR,
    seed: int = SEED,
    source: Path | None = ADVOCATE_RUN,
) -> tuple[Path, dict]:
    """Run the 3 judges, save the result (or the failure), return (path, saved dict)."""
    started = datetime.now(timezone.utc)
    saved: dict = {
        "session": 4,
        "provider": client.provider.name,
        "started": started.isoformat(),
        "git_commit": git_commit(),
        "settings": client.settings,
        "seed": seed,
        "advocate_run": str(source.relative_to(REPO_ROOT)) if source and source.is_relative_to(REPO_ROOT) else None,
        "status": "ok",
        "judges": {},
    }
    try:
        results = run_judges(arguments, client, seed)
    except JudgeFailed as exc:
        results = exc.completed
        saved["status"] = "failed"
        saved["failed_judge"] = exc.slug
        saved["failed_order"] = list(exc.order)
        saved["error"] = str(exc)
        saved["failed_records"] = [r.model_dump(mode="json") for r in exc.records]
    for slug, res in results.items():
        saved["judges"][slug] = {
            "argument_order": list(res.order),
            "output": res.output.model_dump(mode="json"),
            "usage": usage(res.records),
            "records": [r.model_dump(mode="json") for r in res.records],
        }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"session4_{started.strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path, saved


def main() -> int:
    load_dotenv(REPO_ROOT / ".env")
    client = LLMClient()  # provider, model and settings from config.yaml / .env
    key_env = client.provider.api_key_env
    if not os.environ.get(key_env):
        print(f"{key_env} is not set (.env or environment). No call was made.", file=sys.stderr)
        return 2
    arguments = load_arguments()
    print(f"provider: {client.provider.name}  model: {client.settings['model']}  "
          f"judges' depth: {client.depth_for('judges')}  seed: {SEED}")
    path, saved = run_smoke(client, arguments)
    print(f"saved: {path.relative_to(REPO_ROOT)}")
    for slug, j in saved["judges"].items():
        u, out = j["usage"], j["output"]
        print(f"\n{out['agent']['name']} ({slug})")
        print(f"  saw the arguments in this order: {', '.join(j['argument_order'])}")
        print(f"  verdict: {out['verdict']}")
        print(f"  tokens in/out/thinking: {u['input_tokens']}/{u['output_tokens']}/{u['thinking_tokens']}  "
              f"retries: {u['retries']}  time: {u['latency_s']}s")
    if saved["status"] != "ok":
        print(f"FAILED ({saved['failed_judge']}): {saved['error']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
