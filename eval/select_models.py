"""Try candidate models for version 2 with one real advocate prompt each (Session 9).

    uv run python eval/select_models.py run       # one paid call per candidate, under $0.50 in all
    uv run python eval/select_models.py report    # the table, from the saved files (no calls)

It chooses nothing: a person picks the roster. Every result is saved at once under
eval/model_selection/<time>/, so the budget guard counts it.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from tribunal.agents import AdvocateFailed, run_advocate
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.budget import BudgetGuard, estimate_usd
from tribunal.config import REPO_ROOT, load_config, load_env, seat_settings
from tribunal.llm import LLMClient

OUT = REPO_ROOT / "eval" / "model_selection"
MODELS_URL = "https://openrouter.ai/api/v1/models"  # public, no key
LIMIT_USD = 0.50  # for this script, on top of the project budget
MAX_TOKENS = 10_000  # below a trial's 16000, so that ten worst cases fit in LIMIT_USD
ROLE = "tyrion"  # the prompt every candidate gets
CANDIDATES = {
    "google/gemini-3.8-flash": "Google", "openai/gpt-6.1-terra": "OpenAI", "anthropic/claude-haiku-5.5": "Anthropic",
    "meta/muse-ember-1.1": "Meta", "minimax/minimax-m4": "MiniMax", "moonshotai/kimi-k3.2-flash": "Moonshot",
    "x-ai/grok-4.7": "xAI", "stepfun/step-5": "StepFun", "thinkingmachines/inkling-2-small": "Thinking Machines",
    "qwen/qwen3.8-max-0902": "Qwen",
}
# Our two complete trials: the real token counts the cost estimates are based on.
MEASURED = ("20261223T083129Z_13172617.json", "20261223T084144Z_775212c9.json")


def listing() -> dict[str, dict[str, Any]]:
    """{model id: its entry in OpenRouter's public model list} for the candidates."""
    import httpx

    entries = {m["id"]: m for m in httpx.get(MODELS_URL, timeout=30).raise_for_status().json()["data"]}
    return {model: entries[model] for model in CANDIDATES}


def settings_for(model: str, entry: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    price = [round(float(entry["pricing"][k]) * 1e6, 6) for k in ("prompt", "completion")]
    common = {"max_tokens": MAX_TOKENS, "max_validation_retries": 0, "max_rate_limit_retries": 2,
              "backoff_base_s": cfg["retries"]["backoff_base_s"], "backoff_max_s": cfg["retries"]["backoff_max_s"]}
    seat = {"provider": "openrouter", "model": model, "usd_per_1m": price}
    return seat_settings(seat, cfg["versions"]["reasoning"], common, model)


def try_model(model: str, client: LLMClient, folder: Path) -> dict[str, Any]:
    """One call (no validation retry), saved at once, whether it worked or not."""
    try:
        result = run_advocate(ROLE, client)
        records, output, error = result.records, result.output.model_dump(mode="json"), None
    except AdvocateFailed as exc:
        records, output, error = exc.records, None, str(exc)
    saved = {"model": model, "family": CANDIDATES.get(model, "?"), "role": ROLE, "settings": client.settings,
             "valid_first_try": output is not None, "error": error, "output": output,
             "records": [r.model_dump(mode="json") for r in records]}
    path = folder / f"{model.replace('/', '__')}.json"
    path.write_text(json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return saved


def run(entries: dict[str, dict[str, Any]], out: Path = OUT, guard: BudgetGuard | None = None,
        create: Callable[..., Any] | None = None) -> Path:
    cfg = load_config()
    settings = {model: settings_for(model, entry, cfg) for model, entry in entries.items()}
    worst = sum(estimate_usd(24_000, MAX_TOKENS, s["price_in"], s["price_out"]) for s in settings.values())
    print(f"{len(settings)} models, one call each; worst case ${worst:.2f}, limit ${LIMIT_USD:.2f}")
    if worst > LIMIT_USD:
        raise SystemExit("the worst case is over the limit; nothing was sent")
    folder = out / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder.mkdir(parents=True)
    guard = guard or BudgetGuard(LIMIT_USD)  # stricter than the project budget; counts all earlier spend too
    with ThreadPoolExecutor(len(settings)) as pool:
        jobs = {m: pool.submit(try_model, m, LLMClient(s, create=create, guard=guard), folder) for m, s in settings.items()}
    for model, job in jobs.items():
        r = job.result()
        print(f"  {model}: {'valid' if r['valid_first_try'] else 'NOT valid: ' + r['error'][:200]}")
    return folder


# --- the table ---------------------------------------------------------------------------------------

def real_tokens(runs: Path = REPO_ROOT / "runs") -> dict[str, tuple[float, float]]:
    """{"advocate" | "judge": (tokens in, tokens out with thinking)}: the mean per call in MEASURED."""
    agents = [json.loads((runs / name).read_text(encoding="utf-8"))["agents"] for name in MEASURED]

    def mean(slugs: tuple[str, ...]) -> tuple[float, float]:
        used = [a[s]["usage"] for a in agents for s in slugs]
        return (sum(u["input_tokens"] for u in used) / len(used),
                sum(u["output_tokens"] + u["thinking_tokens"] for u in used) / len(used))

    return {"advocate": mean(ADVOCATE_SLUGS), "judge": mean(JUDGE_SLUGS)}


def row(saved: dict[str, Any], tokens: dict[str, tuple[float, float]]) -> dict[str, Any]:
    """One candidate: what the test showed, and what a seat would cost in two ways.

    ``*_usd``: this model's price on the token counts of our real trials (Gemini at high).
    ``*_own_usd``: the same, but with the output length this model really used in its test
    (for a judge, scaled by how much longer our judges' output was than our advocates').
    """
    s, r = saved["settings"], saved["records"][-1]

    def usd(tokens_in: float, tokens_out: float) -> float:
        return (tokens_in * s["price_in"] + tokens_out * s["price_out"]) / 1e6

    adv, judge = tokens["advocate"], tokens["judge"]
    own = r["output_tokens"] + r["thinking_tokens"]
    own_adv, own_judge = usd(adv[0], own), usd(judge[0], own * judge[1] / adv[1])
    return {
        "model": saved["model"], "family": saved["family"], "price_in": s["price_in"], "price_out": s["price_out"],
        "valid": saved["valid_first_try"], "outcome": r["outcome"], "error": saved["error"],
        "latency_s": r["latency_s"], "tokens_out": own, "cost_usd": sum(x["cost_usd"] for x in saved["records"]),
        "host": r["host"], "advocate_usd": usd(*adv), "judge_usd": usd(*judge),
        "trial_usd": len(ADVOCATE_SLUGS) * usd(*adv) + len(JUDGE_SLUGS) * usd(*judge),
        "advocate_own_usd": own_adv, "judge_own_usd": own_judge,
        "trial_own_usd": len(ADVOCATE_SLUGS) * own_adv + len(JUDGE_SLUGS) * own_judge,
    }


def report(folder: Path) -> str:
    tokens = real_tokens()
    rows = [row(json.loads(p.read_text(encoding="utf-8")), tokens) for p in sorted(folder.glob("*__*.json"))]
    rows.sort(key=lambda r: list(CANDIDATES).index(r["model"]) if r["model"] in CANDIDATES else 99)
    lines = [
        "Real token counts per call: " + "; ".join(f"{k} {i:.0f} in, {o:.0f} out" for k, (i, o) in tokens.items()), "",
        "| Model | Family | $/1M in | $/1M out | Valid first try | Latency | Tokens out | Test cost "
        "| Advocate call | Judge call | Full trial | Own-length advocate | Own-length judge | Own-length trial |",
        "|" + "---|" * 14,
    ]
    for r in rows:
        valid = "yes" if r["valid"] else f"NO ({r['outcome']})"
        lines.append(
            f"| {r['model']} | {r['family']} | {r['price_in']:.3f} | {r['price_out']:.3f} | {valid} | {r['latency_s']:.0f} s "
            f"| {r['tokens_out']} | ${r['cost_usd']:.4f} | ${r['advocate_usd']:.4f} | ${r['judge_usd']:.4f} | ${r['trial_usd']:.3f} "
            f"| ${r['advocate_own_usd']:.4f} | ${r['judge_own_usd']:.4f} | ${r['trial_own_usd']:.3f} |")
    lines += ["", f"All tests together: ${sum(r['cost_usd'] for r in rows):.4f}"]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    load_env()
    if argv == ["run"]:
        folder = run(listing())
    elif argv == ["report"]:
        folder = max(p for p in OUT.iterdir() if p.is_dir())
    else:
        print(__doc__)
        return 2
    text = report(folder)
    (folder / "table.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
