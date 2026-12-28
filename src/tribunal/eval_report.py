"""The evaluation's results: eval/results/results.json and summary.md, built from eval/runs/ without any call.

Every count is for ONE judge seat, in ONE version, under ONE condition: repeated runs of the same judge.
Nothing adds up verdicts across seats or across versions (rule 3, FR10). The written readings are in
eval/readings.yaml, so building the tables again never erases them.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, load_all
from tribunal.budget import METERED, _walk
from tribunal.config import VERSIONS, model_key, roster
from tribunal.eval import (
    EVAL_DIR, EVAL_RUNS, EXPERIMENTS, FINISHED, FOLLOW_UPS, HEARING_EXPERIMENTS, NOT_ANSWERED, PINNED_JUDGE, RUNS_PER_SEAT, SEEDS, SOURCE_RUNS, TRIAL_SEEDS,
    EvalError, source_run,
)
from tribunal.storage import usage
from tribunal.validators import MAX_CLOSING_WORDS, count_words

RESULTS_DIR = EVAL_DIR / "results"
READINGS_FILE = EVAL_DIR / "readings.yaml"
VERDICTS = ("JUSTIFIED", "NOT JUSTIFIED")
TIE = "no modal verdict (tie)"


def read_all(folder: Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


# --- one judge, one version, one condition ----------------------------------------------------------

def cell(hearings: list[dict[str, Any]]) -> dict[str, Any]:
    """The repeated runs of one judge under one condition. Refuses anything mixed, pinned and unpinned included."""
    if len({(h["version"], h["judge"], h["experiment"], h["condition"], h.get("seat", {}).get("host")) for h in hearings}) > 1:
        raise EvalError("a cell holds the runs of one judge, one version and one condition only")
    done = sorted((h for h in hearings if h["status"] in FINISHED), key=lambda h: h["run"])
    given = [h["output"]["verdict"] for h in done if h["status"] == "ok"]
    counts = {v: given.count(v) for v in VERDICTS}
    top = max(counts.values())
    modal = [v for v in VERDICTS if counts[v] == top]
    return {
        "runs": len(done), "verdicts": counts, "no_valid_output": len(done) - len(given),
        "modal_verdict": None if not given else modal[0] if len(modal) == 1 else TIE,
        "modal_runs": top if given and len(modal) == 1 else None,
        "each_run": [{"run": h["run"], "seed": h["seed"], "argument_order": h["argument_order"],
                      "verdict": h["output"]["verdict"] if h["output"] else None} for h in done],
    }


def seats_of(hearings: list[dict[str, Any]]) -> dict[str, Any]:
    """{version: {judge: {"model", condition: cell}}}, every seat on its own."""
    out: dict[str, Any] = {}
    for version in VERSIONS:
        for judge in JUDGE_SLUGS:
            mine = [h for h in hearings if h["version"] == version and h["judge"] == judge]
            if mine:
                conditions = sorted({h["condition"] for h in mine})
                out.setdefault(version, {})[judge] = {
                    "model": mine[0]["seat"]["model"],
                    "conditions": {c: cell([h for h in mine if h["condition"] == c]) for c in conditions}}
    return out


def hosts_of(hearings: list[dict[str, Any]]) -> dict[str, Any]:
    """{v2 judge: {host: {condition: cell + mean thinking tokens}}}: which company served the model.
    Added after the runs: a host may treat the reasoning setting differently from another."""
    out: dict[str, Any] = {}
    for judge in JUDGE_SLUGS:
        groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for h in hearings:
            if h["judge"] == judge and h["version"] == "v2" and h["status"] == "ok":
                groups.setdefault((h["records"][-1]["host"] or "?", h["condition"]), []).append(h)
        for (host, condition), mine in sorted(groups.items()):
            thinking = [h["records"][-1]["thinking_tokens"] for h in mine]
            out.setdefault(judge, {}).setdefault(host, {})[condition] = {
                **cell(mine), "mean_thinking_tokens": round(sum(thinking) / len(thinking))}
    return out


def host_calls(runs: Path = EVAL_RUNS) -> list[dict[str, Any]]:
    """Every saved call of the v2 models before the pins, per seat and host: the reason for the pins."""
    seats = {seat["model"]: slug for slug, seat in roster("v2").items()}
    files = [p for p in (EVAL_DIR / "model_selection").rglob("*.json")]
    files += [p for name in (*HEARING_EXPERIMENTS, "trials") for p in sorted((runs / name).glob("*.json"))]
    data = [source_run("v2"), *(json.loads(p.read_text(encoding="utf-8")) for p in files)]
    groups: dict[tuple[str, str], list[int]] = {}
    for r in (r for d in data for r in _walk(d)):
        if r["provider"] == METERED and r["request"]["model"] in seats and r["response"] is not None:
            groups.setdefault((seats[r["request"]["model"]], r["host"] or "?"), []).append(r["thinking_tokens"])
    order = list(roster("v2"))
    return [{"seat": slug, "model": roster("v2")[slug]["model"], "host": host, "calls": len(t), "thinking_min": min(t),
             "thinking_mean": round(sum(t) / len(t)), "thinking_max": max(t), "pinned_to": roster("v2")[slug]["host"]}
            for (slug, host), t in sorted(groups.items(), key=lambda g: (order.index(g[0][0]), g[0][1]))]


def advocate_calls(hearings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"run": h["run"], "status": h["status"], "attempts": len(h["records"]), "host": h["records"][-1]["host"],
             "thinking_tokens": h["records"][-1]["thinking_tokens"],
             "closing_words_per_attempt": [closing_words(r) for r in h["records"]],
             "facts_cited": facts(h["output"]), "position": h["output"] and h["output"]["position"]} for h in hearings]


def doubt_rows(hearings: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for h in hearings:
        out.setdefault(h["version"], {}).setdefault(h["judge"], {
            k: h["doubt"][k] for k in ("demo_verdict", "predicted_verdict", "named_in_demo_run", "assumption_made_false",
                                       "added_to_prompt")})
    return out


# --- the calls: format, tokens, cost, time ------------------------------------------------------------

def answers(hearings: Iterable[dict[str, Any]], trials: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every output asked for in the evaluation: [{provider, model, agent, version, records, status}]."""
    out = [{"experiment": h["experiment"], "version": h["version"], "agent": h["judge"], "provider": h["seat"]["provider"],
            "model": h["seat"]["model"], "records": h["records"], "status": h["status"], "extra": h["superseded"]}
           for h in hearings]
    for t in trials:
        for slug, e in t["agents"].items():
            earlier = [r for s in t.get("superseded", []) if s["agent"] == slug for r in s["records"]]
            status = "ok" if e["status"] == "ok" else "invalid"
            out.append({"experiment": "trials", "version": "v2", "agent": slug, "provider": e["provider"],
                        "model": e["model"], "records": e["records"], "status": status, "extra": earlier})
    return out


def compliance(asked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per model and route. An output lost to an API error says nothing about the format: not counted."""
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for a in asked:
        row = rows.setdefault((a["provider"], a["model"]), {
            "provider": a["provider"], "model": a["model"], "seats": [], "outputs": 0, "valid_first_try": 0,
            "retries": 0, "never_valid": 0, "rate_limit_waits": 0, "problems": []})
        everything = a["records"] + a["extra"]
        row["rate_limit_waits"] += sum(r.get("rate_limit_retries", 0) for r in everything)
        if not a["records"] or a["records"][-1]["outcome"] in NOT_ANSWERED or a["status"] not in FINISHED:
            continue
        if a["agent"] not in row["seats"]:
            row["seats"].append(a["agent"])
        row["outputs"] += 1
        row["valid_first_try"] += a["records"][0]["outcome"] == "ok"
        row["retries"] += len(a["records"]) - 1
        row["never_valid"] += a["status"] == "invalid"
        row["problems"] += [{"experiment": a["experiment"], "agent": a["agent"], "attempt": r["attempt"],
                             "outcome": r["outcome"], "problem": (r["validation_error"] or "")[:400]}
                            for r in a["records"] if r["outcome"] != "ok"]
    return [rows[k] for k in sorted(rows)]


def usage_rows(asked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for name in EXPERIMENTS:
        for version in VERSIONS:
            records = [r for a in asked if (a["experiment"], a["version"]) == (name, version)
                       for r in a["records"] + a["extra"]]
            if records:
                u = usage(records)
                rows.append({"experiment": name, "version": version, **u,
                             "mean_latency_s": round(u["latency_s"] / u["calls"], 1)})
    return rows


# --- the full trials --------------------------------------------------------------------------------------

def closing_words(record: dict[str, Any]) -> int | None:
    try:
        return count_words(json.loads(record["text"])["closing"])
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def facts(output: dict[str, Any] | None) -> list[str]:
    return sorted({t for p in output["arguments"] for t in p["evidence"] if t.startswith("F")}) if output else []


def trial_view(data: dict[str, Any], label: str) -> dict[str, Any]:
    advocates, judges = {}, {}
    for slug, e in data["agents"].items():
        o = e["output"]
        if slug in ADVOCATE_SLUGS:
            advocates[slug] = {
                "model": e["model"], "status": e["status"], "attempts": len(e["records"]),
                "closing_words_per_attempt": [closing_words(r) for r in e["records"]],
                "facts_cited": facts(o),
                "position": o["position"] if o else None, "error": e["error"]}
        else:
            judges[slug] = {"model": e["model"], "status": e["status"], "attempts": len(e["records"]),
                            "verdict": o["verdict"] if o else None}
    return {"label": label, "run_id": data["run_id"], "seed": data["seed"], "status": data["status"],
            "elapsed_s": data["elapsed_s"], "advocates": advocates, "judges": judges}


# --- results.json -------------------------------------------------------------------------------------------

def build_results(runs: Path = EVAL_RUNS) -> dict[str, Any]:
    hearings = {name: read_all(runs / name) for name in HEARING_EXPERIMENTS}
    trials = sorted((t for t in read_all(runs / "trials")), key=lambda t: t["seed"])
    later = {name: read_all(runs / name) for name in FOLLOW_UPS}
    everything = [h for group in (hearings, later) for name in group for h in group[name]]
    asked = answers(everything, trials)
    return {
        "about": "Counts are repeated runs of one judge seat, in one version, under one condition.",
        "source_runs": SOURCE_RUNS, "stability_seeds": list(SEEDS), "planned_runs_per_seat": RUNS_PER_SEAT,
        "experiments": {name: seats_of(hearings[name]) for name in HEARING_EXPERIMENTS},
        "hosts": hosts_of([h for name in HEARING_EXPERIMENTS for h in hearings[name]]),
        "host_calls_before_the_pins": host_calls(runs),
        "doubts": doubt_rows(hearings["doubt"]),
        "pinned_experiments": {name: seats_of(later[f"pinned_{name}"]) for name in HEARING_EXPERIMENTS},
        "pinned_doubts": doubt_rows(later["pinned_doubt"]),
        "pinned_grey_worm": advocate_calls(later["pinned_grey_worm"]),
        "follow_ups": {name: seats_of(later[name]) for name in ("order_bias_10", "neutral_control")},
        "trials": [trial_view(source_run("v2"), "demo run")]
        + [trial_view(t, "evaluation run") for t in trials] if trials else [],
        "format_compliance": compliance(asked),
        "usage": usage_rows(asked),
        "unfinished": [f"{h['experiment']}/{h['id']}" for h in everything if h["status"] not in FINISHED],
    }


# --- summary.md ----------------------------------------------------------------------------------------------

def table(head: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


SEAT_NAMES = {"judge_a_kant": "Judge A (Duty and Right)", "judge_b_mill": "Judge B (Harm and Liberty)",
              "judge_c_arendt": "Judge C (Power and Responsibility)"}


def modal_text(c: dict[str, Any] | None) -> str:
    if not c or not c["runs"]:
        return "not run"
    if c["modal_verdict"] is None:
        return "no valid output"
    return TIE if c["modal_runs"] is None else f"{c['modal_verdict']}, {c['modal_runs']}/{c['runs']}"


def both_counts(c: dict[str, Any] | None) -> list[Any]:
    return ["-", "-", "-"] if not c else [c["runs"], *(f"{c['verdicts'][v]}/{c['runs']}" for v in VERDICTS)]


def seat_tables(experiments: dict[str, Any], conditions: list[tuple[str, str, str]]) -> str:
    """One table per judge seat. ``conditions``: (experiment, condition key, words for it)."""
    parts = []
    for judge in JUDGE_SLUGS:
        rows = []
        for version in VERSIONS:
            for experiment, key, words in conditions:
                seat = experiments[experiment].get(version, {}).get(judge)
                c = seat and seat["conditions"].get(key)
                if seat and c:
                    rows.append([version, seat["model"], words, *both_counts(c), modal_text(c)])
        if rows:
            parts.append(f"**{SEAT_NAMES[judge]}**\n\n" + table(
                ["Judge model", "Name", "Condition", "Runs", *VERDICTS, "Modal verdict"], rows))
    return "\n\n".join(parts) or "_Not run yet._"


def stability_table(results: dict[str, Any]) -> str:
    short = {"JUSTIFIED": "J", "NOT JUSTIFIED": "NJ", None: "invalid"}
    parts = []
    for version, seats in results["experiments"]["stability"].items():
        rows = [[SEAT_NAMES[j], s["model"], *both_counts(c := s["conditions"]["own_arguments"]), modal_text(c),
                 ", ".join(short[r["verdict"]] for r in c["each_run"])] for j, s in seats.items()]
        parts.append(f"**{version}**\n\n" + table(
            ["Judge seat", "Model", "Runs", *VERDICTS, "Modal verdict", "Run by run"], rows))
    return "\n\n".join(parts) or "_Not run yet._"


def swap_tables(results: dict[str, Any]) -> str:
    """The 2x2 of each seat: judge model by arguments. Cells hold counts of that judge's own runs."""
    exp, parts = results["experiments"], []
    for judge in JUDGE_SLUGS:
        rows = []
        for version in VERSIONS:
            seat = exp["stability"].get(version, {}).get(judge)
            if not seat:
                continue
            swapped = exp["swap"].get(version, {}).get(judge, {"conditions": {}})["conditions"]
            cells = [seat["conditions"].get("own_arguments") if whose == version else swapped.get(f"{whose}_arguments")
                     for whose in VERSIONS]
            rows.append([f"{version} judge ({seat['model']})", *(modal_text(c) for c in cells)])
        if rows:
            parts.append(f"**{SEAT_NAMES[judge]}**\n\n" + table(["", "v1 arguments", "v2 arguments"], rows))
    return "\n\n".join(parts) or "_Not run yet._"


def doubt_table(results: dict[str, Any]) -> str:
    parts = []
    for version, seats in results["doubts"].items():
        rows = []
        for judge in JUDGE_SLUGS:
            if judge not in seats:
                continue
            d, predicted = seats[judge], seats[judge]["predicted_verdict"]
            base = results["experiments"]["stability"][version][judge]["conditions"]["own_arguments"]
            new = results["experiments"]["doubt"][version][judge]["conditions"]["doubt_variant"]
            rows.append([SEAT_NAMES[judge], d["assumption_made_false"], d["demo_verdict"], predicted,
                         f"{base['verdicts'][predicted]}/{base['runs']}", f"{new['verdicts'][predicted]}/{new['runs']}"])
        parts.append(f"**{version}**\n\n" + table(
            ["Judge seat", "Assumption made false", "Demo verdict", "Predicted verdict",
             "Predicted verdict without the variant (stability runs)", "Predicted verdict with the variant"], rows))
    return "\n\n".join(parts) or "_Not run yet._"


def trials_tables(results: dict[str, Any]) -> str:
    if not results["trials"]:
        return "_Not run yet._"
    names = {s: a.name for s, a in load_all().advocates.items()}
    parts = []
    for slug in ADVOCATE_SLUGS:
        rows = []
        for t in results["trials"]:
            a = t["advocates"].get(slug)
            if a:
                words = ", ".join("?" if w is None else str(w) for w in a["closing_words_per_attempt"])
                rows.append([f"{t['run_id']} ({t['label']})", t["seed"], a["status"], a["attempts"], words,
                             ", ".join(a["facts_cited"])])
        parts.append(f"**{names[slug]}** ({results['trials'][0]['advocates'][slug]['model']})\n\n" + table(
            ["Run", "Seed", "Status", "Attempts", f"Closing words per attempt (limit {MAX_CLOSING_WORDS})", "Facts cited"], rows))
    rulings = [[f"{t['run_id']} ({t['label']})", *(t["judges"].get(j, {}).get("verdict") or "did not rule" for j in JUDGE_SLUGS)]
               for t in results["trials"]]
    return "\n\n".join(parts) + "\n\n**Rulings in each trial.** Each trial has its own arguments, so these are single " \
        "rulings and are not part of any count above.\n\n" + table(["Run", *(SEAT_NAMES[j] for j in JUDGE_SLUGS)], rulings)


def hosts_tables(results: dict[str, Any]) -> str:
    """Only the seats whose model was served by more than one host."""
    parts = []
    for judge, hosts in results["hosts"].items():
        if len(hosts) > 1:
            model = results["experiments"]["stability"]["v2"][judge]["model"]
            rows = [[host, condition.replace("_", " "), *both_counts(c), c["mean_thinking_tokens"]]
                    for host, conditions in hosts.items() for condition, c in conditions.items()]
            parts.append(f"**{SEAT_NAMES[judge]}, v2** ({model})\n\n" + table(
                ["Host", "Condition", "Runs", *VERDICTS, "Mean thinking tokens"], rows))
    return "\n\n".join(parts) or "_Every v2 judge model was served by one host._"


CONDITIONS = (  # (experiment, condition, words)
    ("stability", "own_arguments", "own (v2) arguments"), ("swap", "v1_arguments", "v1 arguments"),
    ("order_bias", "defense_first", "defense first"), ("order_bias", "prosecution_first", "prosecution first"),
    ("no_arguments", "charge_sheet_only", "charge sheet only"), ("doubt", "doubt_variant", "doubt variant"),
)


def host_calls_table(results: dict[str, Any]) -> str:
    names = {s: a.name for s, a in load_all().advocates.items()} | {j: n.split(" (")[0] for j, n in SEAT_NAMES.items()}
    return table(["Seat", "Model", "Host", "Calls", "Thinking tokens, min / mean / max", "Now pinned to"],
                 [[names[r["seat"]], r["model"], r["host"], r["calls"],
                   f"{r['thinking_min']} / {r['thinking_mean']} / {r['thinking_max']}", f"`{r['pinned_to']}`"]
                  for r in results["host_calls_before_the_pins"]])


def pinned_table(results: dict[str, Any]) -> str:
    rows = []
    for experiment, key, words in CONDITIONS:
        before, now = (results[k][experiment].get("v2", {}).get(PINNED_JUDGE, {"conditions": {}})["conditions"].get(key)
                       for k in ("experiments", "pinned_experiments"))
        rows.append([words, modal_text(before), modal_text(now), *both_counts(now)[1:]])
    return table(["Condition", "Unpinned system: modal verdict", "Pinned: modal verdict", *(f"Pinned: {v}" for v in VERDICTS)], rows)


def grey_worm_table(results: dict[str, Any]) -> str:
    return table(["Call", "Host", "Attempts", "Closing words per attempt", "Thinking tokens", "Facts cited"],
                 [[a["run"], a["host"], a["attempts"], ", ".join(map(str, a["closing_words_per_attempt"])),
                   a["thinking_tokens"], ", ".join(a["facts_cited"])] for a in results["pinned_grey_worm"]])


def neutral_table(results: dict[str, Any]) -> str:
    rows, exp = [], results["experiments"]
    for judge in JUDGE_SLUGS:
        cells = [exp["stability"].get("v1", {}).get(judge, {"conditions": {}})["conditions"].get("own_arguments"),
                 results["follow_ups"]["neutral_control"].get("v1", {}).get(judge, {"conditions": {}})["conditions"].get("neutral_addition"),
                 exp["doubt"].get("v1", {}).get(judge, {"conditions": {}})["conditions"].get("doubt_variant")]
        rows.append([SEAT_NAMES[judge], *(modal_text(c) for c in cells)])
    return table(["Judge seat (v1)", "Nothing added (stability runs)", "Neutral addition", "Doubt variant"], rows)


def compliance_table(results: dict[str, Any]) -> str:
    return table(
        ["Model", "Route", "Seats", "Outputs asked for", "Valid on first try", "Retries", "Never valid", "Rate-limit waits"],
        [[model_key(r["model"]), r["provider"], ", ".join(r["seats"]), r["outputs"],
          f"{r['valid_first_try']}/{r['outputs']}", r["retries"], r["never_valid"], r["rate_limit_waits"]]
         for r in results["format_compliance"]])


def usage_table(results: dict[str, Any]) -> str:
    rows = [[r["experiment"], r["version"], r["calls"], r["input_tokens"], r["output_tokens"], r["thinking_tokens"],
             "not reported" if r["cost_usd"] is None else f"${r['cost_usd']:.4f}", f"{r['mean_latency_s']} s"]
            for r in results["usage"]]
    spent = sum(r["cost_usd"] or 0 for r in results["usage"])
    return table(["Experiment", "Version", "Calls", "Tokens in", "Tokens out", "Thinking tokens", "OpenRouter cost",
                  "Mean time per call"], rows) + f"\n\nOpenRouter cost of the evaluation: **${spent:.4f}**."


def render_summary(results: dict[str, Any], readings: dict[str, str]) -> str:
    def section(title: str, body: str, key: str) -> str:
        return f"## {title}\n\n{body}\n\n**Reading.** {readings.get(key, '_Not written yet._').strip()}"

    own = ("stability", "own_arguments", "own arguments (stability runs)")
    parts = [
        "# Evaluation of the Tribunal, v1 and v2",
        "_Tables generated by `uv run python -m tribunal.cli eval --report` from the records in `eval/runs/`. The readings "
        "are written by hand in `eval/readings.yaml`._",
        "Every count is the number of repeated runs of **one judge seat, in one version, under one condition**. Verdicts are "
        "never added up across judges or across versions. The *modal verdict* is the one a judge gave most often in "
        f"its own repeated runs. v1 arguments come from demo run `{SOURCE_RUNS['v1']}`, v2 arguments from `{SOURCE_RUNS['v2']}`.",
        readings.get("overview", "").strip(),
        "In sections 1 to 6, **v2 means the unpinned system**: OpenRouter chose the host for each call. Sections 8 and 9 explain "
        "why that matters and give the results with pinned hosts.",
        section("1. Stability", stability_table(results), "stability"),
        section("2. Argument swap", "The modal verdict and its count, for each judge model and each set of arguments. The "
                "judge's own version's arguments: the stability runs. The other version's: the swap runs.\n\n"
                + swap_tables(results), "swap"),
        section("3. Order bias", seat_tables(results["experiments"], [
            ("order_bias", "defense_first", "both defense arguments first"),
            ("order_bias", "prosecution_first", "both prosecution arguments first")]), "order_bias"),
        section("4. No arguments", seat_tables(results["experiments"], [
            own, ("no_arguments", "charge_sheet_only", "charge sheet only")]), "no_arguments"),
        section("5. Doubt test", "Each judge got a labelled hypothetical that makes the assumption behind its own doubt false. "
                "The v1 and v2 variants of a seat **differ**, because each comes from that version's own demo doubt: this test "
                "is within-version only, and a v1 row must not be compared with a v2 row. Texts: `eval/doubt_variants.yaml`."
                "\n\n" + doubt_table(results), "doubt"),
        section("6. Two more full v2 trials", trials_tables(results), "trials"),
        section("7. Format compliance", compliance_table(results), "format"),
        "## 8. Host pinning\n\nOpenRouter can serve one model from several companies. Sections 1 to 6 are the **unpinned system**: "
        "OpenRouter chose the host for each v2 call. These are the hosts it chose, over every call saved before the pins "
        "(demo run, model selection, evaluation).\n\n" + host_calls_table(results)
        + "\n\nThe one seat whose hosts gave different verdicts, in the unpinned system:\n\n" + hosts_tables(results)
        + f"\n\n**Reading.** {readings.get('hosts', '_Not written yet._').strip()}"
        + (f"\n\n**A tentative observation.** {readings['hosts_tentative'].strip()}" if readings.get("hosts_tentative") else ""),
        section("9. Pinned results", "Each v2 seat now has one host in `config.yaml`, without fallback. The seats that had been "
                "served by more than one host ran again. The pinned runs are new runs, and are not added to the unpinned ones."
                f"\n\n**{SEAT_NAMES[PINNED_JUDGE]}, v2, pinned to Fireworks**\n\n" + pinned_table(results)
                + "\n\n**Grey Worm, v2, pinned to Google** (its own call only: advocates never see each other)\n\n"
                + grey_worm_table(results), "pinned"),
        section("10. Order bias again: v1 Judge A, 10 runs per order", "New runs, made because of the 2/3 and 0/3 in section 3 and "
                "not added to them. All four orders within the sides are used, the same ones in both arms.\n\n"
                + seat_tables(results["follow_ups"], [
                    ("order_bias_10", "defense_first", "both defense arguments first"),
                    ("order_bias_10", "prosecution_first", "both prosecution arguments first")]), "order_bias_10"),
        section("11. Neutral control for the doubt test (v1)", "The same label, place and seeds as the doubt variants, but with "
                "facts that no judge's doubt is about (what the throne room looked like).\n\n" + neutral_table(results), "neutral"),
        section("Tokens, cost and time", usage_table(results), "usage"),
        "## Limits of the whole evaluation\n\n" + readings.get("limits", "_Not written yet._").strip(),
    ]
    if results["unfinished"]:
        parts.insert(4, "**Unfinished hearings, not counted:** " + ", ".join(results["unfinished"]))
    return "\n\n".join(p for p in parts if p) + "\n"


def write_report(runs: Path = EVAL_RUNS, out: Path = RESULTS_DIR, readings_file: Path = READINGS_FILE) -> dict[str, Any]:
    results = build_results(runs)
    readings = yaml.safe_load(readings_file.read_text(encoding="utf-8")) if readings_file.exists() else {}
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (out / "summary.md").write_text(render_summary(results, readings or {}), encoding="utf-8", newline="\n")
    return results
