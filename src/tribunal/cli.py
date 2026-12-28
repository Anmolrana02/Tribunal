"""Command line: run a trial, list saved runs, show one (FR8).

    uv run python -m tribunal.cli run [--version v1|v2] [--seed N] [--resume RUN_ID]
    uv run python -m tribunal.cli list
    uv run python -m tribunal.cli show RUN_ID
    uv run python -m tribunal.cli spend
    uv run python -m tribunal.cli eval [--estimate | --report] [--only NAME,NAME] [--match TEXT]

``show`` prints each advocate's position, then each judge on its own: verdict, main
principle, doubt. It prints nothing that counts or sums up the rulings (CLAUDE.md rule 3, FR10).
Exit codes of ``run``: 0 ok, 1 partial, failed or not configured, 2 no API key.
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.config import DEFAULT_VERSION, REPO_ROOT, VERSIONS, ConfigError
from tribunal.storage import (
    RUNS_DIR, RunStorageError, RunStore, list_runs, model_text, run_roster, run_version, version_label,
)


def _when(iso: str | None) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d %H:%M:%S") if iso else "?"


def render_show(data: dict[str, Any]) -> str:
    """One saved run as text: header, each advocate, then each judge separately."""
    lines = [
        f"Run {data['run_id']}  ({data['status']})  {_when(data['created'])}",
        f"{version_label(data)}  {model_text(data)}  seed {data['seed']}  "
        f"thinking per role: {data['settings'].get('role_depth')}",
    ]
    if run_version(data) == "v2":  # who played whom, kept away from the rulings below
        lines += [f"  {slug}: {seat['provider']} / {seat['model']}" for slug, seat in run_roster(data).items()]
    if data.get("error"):
        lines.append(f"Problem: {data['error']}")
    agents = data["agents"]
    lines += ["", "ADVOCATES"]
    for slug in ADVOCATE_SLUGS:
        e = agents.get(slug)
        if e is None:
            lines.append(f"- {slug}: did not run")
        elif e["status"] != "ok":
            lines.append(f"- {slug}: FAILED. {e['error']}")
        else:
            a = e["output"]["agent"]
            lines.append(f"- {a['name']} ({a['side']}): {e['output']['position']}")
    lines += ["", "JUDGES (each ruled alone)"]
    for slug in JUDGE_SLUGS:
        e = agents.get(slug)
        lines.append("")
        if e is None:
            lines.append(f"{slug}: did not run")
        elif e["status"] != "ok":
            lines.append(f"{slug}: FAILED. {e['error']}")
        else:
            o = e["output"]
            lines += [
                o["agent"]["name"],
                f"  Verdict: {o['verdict']}",
                f"  Main principle: {o['main_principle']}",
                f"  Doubt: {o['doubt']}",
            ]
    return "\n".join(lines)


def render_usage(data: dict[str, Any]) -> str:
    """Tokens, retries and time per agent."""
    rows = ["agent            in    out  think  valid-retries  rate-limit-waits  time"]
    for slug in (*ADVOCATE_SLUGS, *JUDGE_SLUGS):
        e = data["agents"].get(slug)
        if not e:
            continue
        u = e["usage"]
        rows.append(f"{slug:<15}{u['input_tokens']:>6}{u['output_tokens']:>6}{u['thinking_tokens']:>7}"
                    f"{u['validation_retries']:>15}{u['rate_limit_retries']:>18}{u['latency_s']:>8.1f}s")
    return "\n".join(rows)


def cmd_run(args: argparse.Namespace, runs_dir: Path = RUNS_DIR, factory=None) -> int:
    from tribunal.config import roster
    from tribunal.graph import run_trial
    from tribunal.providers import PROVIDERS

    try:
        version = args.version or (
            run_version(RunStore.load(args.resume, runs_dir).data) if args.resume else DEFAULT_VERSION)
        if factory is None:
            needed = sorted({PROVIDERS[s["provider"]].api_key_env for s in roster(version).values()})
            missing = [name for name in needed if not os.environ.get(name)]
            if missing:
                print(f"{', '.join(missing)} is not set (.env or environment). No call was made.", file=sys.stderr)
                return 2
    except (ConfigError, RunStorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    seed = args.seed
    if seed is None and not args.resume:
        seed = random.SystemRandom().randrange(1, 2**31)
    if args.resume:
        print(f"resuming run {args.resume}")
    started = time.perf_counter()
    try:
        store = run_trial(seed=seed, version=version, factory=factory, runs_dir=runs_dir, resume=args.resume)
    except (ValueError, ConfigError, RunStorageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    wall = time.perf_counter() - started
    print(f"run id: {store.run_id}")
    print(f"version: {version_label(store.data)}")
    print(f"status: {store.status}")
    print(f"seed: {store.data['seed']}")
    print(f"wall-clock time: {wall:.1f}s")
    print(f"saved: {store.path.relative_to(REPO_ROOT) if store.path.is_relative_to(REPO_ROOT) else store.path}")
    print()
    print(render_usage(store.data))
    if store.data["error"]:
        print(f"\nproblem: {store.data['error']}", file=sys.stderr)
    print(f"\nSee the arguments and the rulings: python -m tribunal.cli show {store.run_id}")
    return 0 if store.status == "ok" else 1


def cmd_list(args: argparse.Namespace, runs_dir: Path = RUNS_DIR) -> int:
    rows = list_runs(runs_dir)
    if not rows:
        print("no saved runs")
        return 0
    print(f"{'run id':<10}{'date':<21}{'status':<11}{'version':<32}model")
    for r in rows:
        print(f"{r['run_id']:<10}{_when(r['created']):<21}{r['status']:<11}"
              f"{r.get('label') or '?':<32}{r.get('model') or '?'}")
    return 0


def cmd_show(args: argparse.Namespace, runs_dir: Path = RUNS_DIR) -> int:
    try:
        store = RunStore.load(args.run_id, runs_dir)
    except RunStorageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(render_show(store.data))
    return 0


def cmd_spend(args: argparse.Namespace, dirs=None, credit=None) -> int:
    """What every saved call cost, per model, and what is left of the OpenRouter budget."""
    from tribunal.budget import METERED, SPEND_DIRS, key_credit, spend_by_model
    from tribunal.config import budget_limit

    rows = spend_by_model(dirs or SPEND_DIRS)
    print(f"{'provider / model':<46}{'calls':>6}{'tokens in':>11}{'tokens out':>12}{'cost':>14}")
    for r in rows:
        cost = "not reported" if r["cost_usd"] is None else f"${r['cost_usd']:.4f}"
        note = f"  ({r['estimated_calls']} estimated)" if r["estimated_calls"] else ""
        print(f"{r['provider'] + ' / ' + r['model']:<46}{r['calls']:>6}{r['tokens_in']:>11}{r['tokens_out']:>12}{cost:>14}{note}")
    spent, limit = sum(r["cost_usd"] or 0.0 for r in rows if r["provider"] == METERED), budget_limit()
    print(f"\nOpenRouter, from our saved calls: ${spent:.4f} spent of our own limit of ${limit:.2f}, ${limit - spent:.4f} left")
    key = (credit or key_credit)()
    if key is None:
        print("OpenRouter's own report on the key: not available")
    elif key.remaining is None:
        print(f"OpenRouter's own report on the key: ${key.used:.4f} used, no limit on the key")
    else:
        cap = "no key limit" if key.limit is None else f"limit ${key.limit:.2f}"
        print(f"OpenRouter's own report on the key: ${key.used:.4f} used, {cap}, ${key.remaining:.4f} left")
    print("Tokens out include thinking. Gemini does not report a cost per call.")
    return 0


def cmd_eval(args: argparse.Namespace, evaluation=None) -> int:
    """Run what is missing of the evaluation, then rebuild its results. Finished hearings are skipped."""
    from tribunal import eval as ev
    from tribunal.eval_report import RESULTS_DIR, write_report

    only = tuple(args.only.split(",")) if args.only else ev.EXPERIMENTS
    unknown = sorted(set(only) - set(ev.EXPERIMENTS))
    if unknown:
        print(f"error: unknown experiment {', '.join(unknown)} (known: {', '.join(ev.EXPERIMENTS)})", file=sys.stderr)
        return 1
    rows = [r for r in ev.estimate() if r["experiment"] in only]
    if not args.report:
        print(f"{'experiment':<14}{'v1 hearings':>12}{'v2 hearings':>12}{'OpenRouter, estimated':>24}")
        for r in rows:
            print(f"{r['experiment']:<14}{r['v1']:>12}{r['v2']:>12}{'$' + format(r['usd'], '.3f'):>24}")
        print(f"estimated in all: ${sum(r['usd'] for r in rows):.2f}; hard limit for the evaluation: "
              f"${ev.SESSION_LIMIT_USD:.2f}. The row 'trials' counts whole trials.\n")
    if args.estimate:
        return 0
    complete = True
    if not args.report:
        if evaluation is None:
            missing = [k for k in ("GEMINI_API_KEY", "OPENROUTER_API_KEY") if not os.environ.get(k)]
            if missing:
                print(f"{', '.join(missing)} is not set (.env or environment). No call was made.", file=sys.stderr)
                return 2
            evaluation = ev.Evaluation()
        try:
            complete = evaluation.run(only, args.match)
        except ev.EvalError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    write_report(evaluation.out if evaluation else ev.EVAL_RUNS, args.results or RESULTS_DIR)
    print(f"results: {args.results or RESULTS_DIR}")
    if not complete:
        print("not complete: run the same command again to continue where it stopped", file=sys.stderr)
    return 0 if complete else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tribunal", description="The Tribunal: Case TRB-JS-001")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run one full trial (or resume one)")
    r.add_argument("--version", choices=VERSIONS,
                   help="v1: one model plays all 7 roles (default); v2: 7 different models. A resume keeps its version")
    r.add_argument("--seed", type=int, help="seed for the argument order (default: random, and saved)")
    r.add_argument("--resume", metavar="RUN_ID", help="continue a saved run: only missing or failed agents run")
    r.set_defaults(func=cmd_run)
    sub.add_parser("list", help="saved runs with status and date").set_defaults(func=cmd_list)
    s = sub.add_parser("show", help="print a saved run: each advocate, then each judge on its own")
    s.add_argument("run_id")
    s.set_defaults(func=cmd_show)
    sub.add_parser("spend", help="what the saved calls cost, per model").set_defaults(func=cmd_spend)
    e = sub.add_parser("eval", help="run the evaluation (finished hearings are skipped) and rebuild its results")
    e.add_argument("--estimate", action="store_true", help="only show what each experiment should cost")
    e.add_argument("--report", action="store_true", help="only rebuild eval/results/ from the saved records")
    e.add_argument("--only", metavar="NAMES", help="experiments to run, separated by commas")
    e.add_argument("--match", default="", metavar="TEXT", help="only hearings whose id contains this text")
    e.set_defaults(func=cmd_eval, results=None)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # names have a dash; Windows consoles do not
    from tribunal.config import load_env

    load_env()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
