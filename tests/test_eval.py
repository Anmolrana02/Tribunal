"""The evaluation, end to end with fake APIs: inputs, resume, storage, budget cap, results. No network."""
import copy
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import GEMINI_KIT, OPENROUTER_KIT, Router, make_gemini_response, make_openrouter_body

from tribunal import eval as ev
from tribunal.agents import run_judge
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, load_all
from tribunal.budget import BudgetGuard, spend_by_model
from tribunal.cli import cmd_eval
from tribunal.config import roster
from tribunal.eval_report import TIE, build_results, cell, hosts_of, render_summary, write_report
from tribunal.llm import LLMClient
from tribunal.prompts import build_judge_prompt

ROOT = Path(__file__).resolve().parents[1]
DEFENSE = {"jon_snow", "tyrion"}
VALID = json.loads((ROOT / "tests" / "fixtures" / "valid_judge.json").read_text(encoding="utf-8"))
INVALID = {**VALID, "verdict": "PARTLY"}


def evaluation(tmp_path, v1=None, v2=None, guard=None):
    routers = {"v1": v1 or Router(GEMINI_KIT), "v2": v2 or Router(OPENROUTER_KIT)}
    e = ev.Evaluation(tmp_path / "runs", guard=guard or BudgetGuard(1e6, dirs=()), creates=routers,
                      sleep=lambda s: None, say=lambda s: None)
    return e, routers


def hearing(experiment, version, judge, condition=None, run=1):
    return next(h for h in ev.plan_hearings(experiment) if (h.version, h.judge, h.run) == (version, judge, run)
                and condition in (None, h.condition))


def files(tmp_path):
    return {p.relative_to(tmp_path / "runs").as_posix(): p.read_text(encoding="utf-8")
            for p in (tmp_path / "runs").rglob("*.json")}


# --- the fixed inputs --------------------------------------------------------------------------------

@pytest.mark.parametrize("version, run_file", [("v1", "20261228T091549Z_2ca5d153.json"), ("v2", "20261228T091221Z_f8a00ffd.json")])
def test_arguments_and_doubts_come_from_that_versions_demo_run(version, run_file):
    agents = json.loads((ROOT / "runs" / run_file).read_text(encoding="utf-8"))["agents"]
    for slug, output in ev.load_arguments(version).items():
        assert output.model_dump(mode="json") == agents[slug]["output"]
    for judge in JUDGE_SLUGS:
        assert ev.load_doubt(version, judge).named == agents[judge]["output"]["doubt"]


def test_the_plan_has_the_agreed_number_of_runs():
    rows = {r["experiment"]: (r["v1"], r["v2"]) for r in ev.estimate()}
    assert rows == {"stability": (15, 15), "swap": (9, 9), "order_bias": (18, 12), "no_arguments": (9, 6),
                    "doubt": (9, 6), "trials": (0, 2), "pinned_stability": (0, 5), "pinned_swap": (0, 3),
                    "pinned_order_bias": (0, 4), "pinned_no_arguments": (0, 2), "pinned_doubt": (0, 2),
                    "pinned_grey_worm": (0, 2), "order_bias_10": (20, 0), "neutral_control": (9, 0)}
    assert sum(r["usd"] for r in ev.estimate()) < ev.SESSION_LIMIT_USD


def test_every_hearing_has_its_own_file():
    paths = [h.path(Path("x")) for name in ev.HEARING_EXPERIMENTS for h in ev.plan_hearings(name)]
    assert len(set(paths)) == len(paths) == 108


def test_stability_uses_a_different_seed_each_run_and_the_judges_own_arguments():
    for version in ("v1", "v2"):
        runs = [h for h in ev.plan_hearings("stability") if h.version == version and h.judge == "judge_a_kant"]
        assert len({h.seed for h in runs}) == 5 and {h.arguments for h in runs} == {version}
        assert all(h.prompt == build_judge_prompt(h.judge, ev.load_arguments(version), h.seed) for h in runs)


def test_the_swap_uses_the_other_versions_arguments_and_nothing_else_changes():
    for h in ev.plan_hearings("swap"):
        other = {"v1": "v2", "v2": "v1"}[h.version]
        own = hearing("stability", h.version, h.judge, run=h.run)
        assert h.arguments == other and h.prompt.system == own.prompt.system and h.prompt.order == own.prompt.order
        for whose, inside in ((other, True), (h.version, False)):
            for argument in ev.load_arguments(whose).values():
                assert (argument.position in h.prompt.user) is inside


def test_order_bias_really_reorders_the_arguments():
    hearings = ev.plan_hearings("order_bias")
    names = {a.name: s for s, a in load_all().advocates.items()}
    for h in hearings:
        shown = [names[n] for n in re.findall(r"^ARGUMENT \d: (.+) \(", h.prompt.user, re.M)]
        assert tuple(shown) == h.prompt.order and set(shown) == set(ADVOCATE_SLUGS)
        assert (set(shown[:2]) == DEFENSE) is (h.condition == "defense_first")
        assert (set(shown[2:]) == DEFENSE) is (h.condition == "prosecution_first")
    for h in (h for h in hearings if h.condition == "defense_first"):  # within a side, both arms have the same order
        twin = hearing("order_bias", h.version, h.judge, "prosecution_first", h.run)
        assert twin.prompt.order == h.prompt.order[2:] + h.prompt.order[:2]


def test_no_arguments_shows_the_charge_sheet_only():
    for h in ev.plan_hearings("no_arguments"):
        assert h.prompt.system == hearing("stability", h.version, h.judge).prompt.system
        assert h.prompt.user == f"{ev.NO_ARGUMENTS_LINE}\n\n{load_all().charge_sheet.render()}"
        for version in ("v1", "v2"):
            assert not any(a.position in h.prompt.user or a.closing in h.prompt.user
                           for a in ev.load_arguments(version).values())


def test_a_doubt_variant_reaches_only_its_own_judge(tmp_path):
    e, routers = evaluation(tmp_path)
    for name in ev.HEARING_EXPERIMENTS:
        e.run_hearings(name)
    bodies = {(v, j): ev.load_doubt(v, j).text.split("\n\n")[1] for v in ("v1", "v2") for j in JUDGE_SLUGS}
    assert len(set(bodies.values())) == 6
    seen = set()
    for version, kit in (("v1", GEMINI_KIT), ("v2", OPENROUTER_KIT)):
        for judge, request in routers[version].requests:
            text = kit.everything(request)
            found = {owner for owner, body in bodies.items() if body in text}
            assert found <= {(version, judge)}
            assert ("HYPOTHETICAL ADDITION" in text) is bool(found)
            seen |= found
    assert seen == set(bodies)


def test_a_doubt_variant_is_added_after_an_unchanged_prompt():
    for h in ev.plan_hearings("doubt"):
        own = hearing("stability", h.version, h.judge, run=h.run).prompt
        assert h.prompt.system == own.system and h.prompt.user == f"{own.user}\n\n{h.doubt.text}"
        assert h.doubt.predicted != h.doubt.demo_verdict


def test_the_variants_state_facts_and_not_the_conclusion():
    texts = " ".join(ev.load_doubt(v, j).text for v in ("v1", "v2") for j in JUDGE_SLUGS)
    for phrase in ("nobody else could call it off", "Only her death", "No public authority was left", "would have failed",
                   "JUSTIFIED", "last resort"):
        assert phrase not in texts


# --- the follow-ups: pinned hosts, more order bias, the neutral control -------------------------------

def test_the_pinned_runs_ask_judge_c_the_same_questions_as_before():
    for name in ev.HEARING_EXPERIMENTS:
        before = {h.id: h.prompt for h in ev.plan_hearings(name) if (h.version, h.judge) == ("v2", "judge_c_arendt")}
        again = ev.plan_hearings(f"pinned_{name}")
        assert {h.id: h.prompt for h in again} == before
        assert not {h.path(Path("x")) for h in again} & {h.path(Path("x")) for h in ev.plan_hearings(name)}  # own files


def test_every_pinned_call_allows_one_host_only(tmp_path):
    e, routers = evaluation(tmp_path)
    for name in (*ev.PINNED, "pinned_grey_worm"):
        e.run_hearings(name)
    hosts = {slug: request["provider"]["only"] for slug, request in routers["v2"].requests}
    assert hosts == {"judge_c_arendt": ["fireworks"], "grey_worm": ["google-vertex/global"]}
    assert not any(r["provider"]["allow_fallbacks"] for _, r in routers["v2"].requests) and not routers["v1"].requests


def test_grey_worms_pinned_prompt_is_the_one_of_a_trial():
    from tribunal.prompts import build_advocate_prompt

    trial = build_advocate_prompt("grey_worm")
    assert [(h.prompt.system, h.prompt.user) for h in ev.plan_hearings("pinned_grey_worm")] == [(trial.system, trial.user)] * 2


def test_the_ten_run_order_bias_is_matched_and_uses_every_order_within_the_sides():
    hearings = ev.plan_hearings("order_bias_10")
    arms = {c: [h.prompt.order for h in hearings if h.condition == c] for c in ("defense_first", "prosecution_first")}
    assert [o[2:] + o[:2] for o in arms["defense_first"]] == arms["prosecution_first"]
    assert len(arms["defense_first"]) == 10 and len(set(arms["defense_first"])) == 4
    assert all(set(o[:2]) == DEFENSE for o in arms["defense_first"])


def test_the_neutral_control_has_the_same_label_place_and_seeds_as_the_doubt_test():
    label = ev.load_doubt("v1", "judge_a_kant").text.split("\n\n")[0]
    for h in ev.plan_hearings("neutral_control"):
        own = hearing("stability", "v1", h.judge, run=h.run).prompt
        assert h.version == "v1" and h.prompt.system == own.system and h.prompt.user == f"{own.user}\n\n{h.added}"
        assert h.added.startswith(label) and h.seed == hearing("doubt", "v1", h.judge, run=h.run).seed
        assert not re.search(r"Daenerys|Drogon|soldier|attack|time|\bair\b|ash", h.added.split("\n\n")[1])


def test_the_unpinned_records_are_kept_and_never_mixed_with_pinned_ones(tmp_path):
    for path in (ROOT / "eval" / "runs").rglob("v2_*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert ("host" in data["seat"]) is path.parent.name.startswith("pinned_"), path
    e = ev.Evaluation(ROOT / "eval" / "runs", guard=BudgetGuard(1e6, dirs=()), say=lambda s: None)
    assert e.saved(hearing("stability", "v2", "judge_c_arendt"))["status"] == "ok"  # still accepted as finished
    with pytest.raises(ev.EvalError):
        cell([{**saved_hearing(), "seat": {}}, {**saved_hearing(run=2), "seat": {"host": "fireworks"}}])


# --- running ---------------------------------------------------------------------------------------------

def test_a_hearing_sends_exactly_what_a_trial_would_send(tmp_path):
    for version, kit in (("v1", GEMINI_KIT), ("v2", OPENROUTER_KIT)):
        e, routers = evaluation(tmp_path)
        h = hearing("stability", version, "judge_b_mill")
        assert e.hear(h) == "ok"
        trial = Router(kit)
        client = LLMClient(roster(version)["judge_b_mill"], create=trial, guard=BudgetGuard(1e6, dirs=()))
        run_judge("judge_b_mill", ev.load_arguments(version), client, h.seed)
        assert routers[version].requests == trial.requests


def test_end_to_end_with_fake_apis(tmp_path):
    e, routers = evaluation(tmp_path)
    args = SimpleNamespace(estimate=False, report=False, only=None, match="", results=tmp_path / "results")
    assert cmd_eval(args, e) == 0
    assert routers["v1"].total_calls() == 60 + 29 and routers["v2"].total_calls() == 48 + 2 * 7 + 16 + 2
    assert max(r.peak for r in routers.values()) <= ev.CONCURRENCY
    results = json.loads((tmp_path / "results" / "results.json").read_text(encoding="utf-8"))
    seat = results["experiments"]["stability"]["v2"]["judge_c_arendt"]
    assert seat["model"] == "minimax/minimax-m4"
    assert seat["conditions"]["own_arguments"]["verdicts"] == {"JUSTIFIED": 0, "NOT JUSTIFIED": 5}
    assert [t["seed"] for t in results["trials"]] == [20261228, 20261229, 20261230]
    assert results["unfinished"] == [] and {u["experiment"] for u in results["usage"]} == set(ev.EXPERIMENTS)
    summary = (tmp_path / "results" / "summary.md").read_text(encoding="utf-8")
    assert "NOT JUSTIFIED, 5/5" in summary and "NOT JUSTIFIED, 3/3" in summary and "_Not run yet._" not in summary
    # a second run finds everything finished and calls nothing
    before, calls = files(tmp_path), (routers["v1"].total_calls(), routers["v2"].total_calls())
    assert cmd_eval(args, e) == 0
    assert calls == (routers["v1"].total_calls(), routers["v2"].total_calls()) and files(tmp_path) == before


def test_resume_runs_only_what_is_missing(tmp_path):
    bad = Router(GEMINI_KIT, script={"judge_b_mill": [RuntimeError("the machine went down")]})
    e, _ = evaluation(tmp_path, v1=bad)
    assert e.hear(hearing("stability", "v1", "judge_a_kant")) == "ok"
    with pytest.raises(RuntimeError):
        e.hear(hearing("stability", "v1", "judge_b_mill"))
    again, routers = evaluation(tmp_path)
    assert again.run_hearings("stability", match="v1_") == {"skipped": 1, "ok": 14}
    assert routers["v1"].calls == {"judge_a_kant": 4, "judge_b_mill": 5, "judge_c_arendt": 5}


def test_an_api_error_runs_again_and_the_earlier_call_is_kept(tmp_path):
    h = hearing("stability", "v2", "judge_c_arendt")
    broken = Router(OPENROUTER_KIT, script={"judge_c_arendt": [INVALID, OPENROUTER_KIT.status_error(401)]})
    e, _ = evaluation(tmp_path, v2=broken)
    assert e.hear(h) == "interrupted"
    e, _ = evaluation(tmp_path)
    assert e.hear(h) == "ok"
    data = json.loads(h.path(tmp_path / "runs").read_text(encoding="utf-8"))
    assert [r["outcome"] for r in data["superseded"]] == ["invalid", "api_error"] and len(data["records"]) == 1


def test_three_invalid_outputs_are_a_result_and_not_run_again(tmp_path):
    h = hearing("stability", "v1", "judge_a_kant")
    e, routers = evaluation(tmp_path, v1=Router(GEMINI_KIT, script={"judge_a_kant": [INVALID] * 3}))
    assert e.hear(h) == "invalid" and e.hear(h) == "skipped"
    assert routers["v1"].total_calls() == 3
    [row] = build_results(tmp_path / "runs")["format_compliance"]
    assert (row["outputs"], row["valid_first_try"], row["retries"], row["never_valid"]) == (1, 0, 2, 1)


def test_the_file_is_saved_after_every_call(tmp_path):
    h, seen = hearing("stability", "v1", "judge_a_kant"), []
    replies = [INVALID, INVALID, VALID]

    def create(**request):
        path = h.path(tmp_path / "runs")
        seen.append(len(json.loads(path.read_text(encoding="utf-8"))["records"]) if path.exists() else 0)
        return make_gemini_response(replies.pop(0))

    e, _ = evaluation(tmp_path, v1=create)
    assert e.hear(h) == "ok" and seen == [0, 1, 2]


def test_a_changed_prompt_or_model_is_an_error_and_nothing_is_overwritten(tmp_path):
    e, _ = evaluation(tmp_path)
    h = hearing("stability", "v1", "judge_a_kant")
    e.hear(h)
    before = files(tmp_path)
    for key, value in (("input_hash", "x"), ("seat", {"model": "another"})):
        data = json.loads(before["stability/v1_judge_a_kant_own_arguments_1.json"])
        h.path(tmp_path / "runs").write_text(json.dumps({**data, key: value}), encoding="utf-8")
        changed, routers = evaluation(tmp_path)
        with pytest.raises(ev.EvalError):
            changed.run_hearings("stability")
        assert routers["v1"].total_calls() + routers["v2"].total_calls() == 0


def test_a_failed_trial_is_a_result_but_an_api_error_is_resumed(tmp_path):
    long = {**json.loads((ROOT / "tests/fixtures/valid_advocate.json").read_text(encoding="utf-8")), "closing": "word " * 130}
    script = {"tyrion": [long] * 3, "jon_snow": [VALID_ADVOCATE, OPENROUTER_KIT.status_error(401)]}
    e, routers = evaluation(tmp_path, v2=Router(OPENROUTER_KIT, script=script))
    assert e.run_trials() == {"failed": 2}  # seed 1: Tyrion never valid; seed 2: an API error
    e2, routers = evaluation(tmp_path)
    assert e2.run_trials() == {"skipped": 1, "ok": 1}
    trials = build_results(tmp_path / "runs")["trials"]
    assert trials[1]["advocates"]["tyrion"]["closing_words_per_attempt"] == [130, 130, 130]
    assert trials[1]["judges"] == {}


VALID_ADVOCATE = json.loads((ROOT / "tests" / "fixtures" / "valid_advocate.json").read_text(encoding="utf-8"))


# --- the budget cap -------------------------------------------------------------------------------------------

def test_the_budget_cap_stops_the_run(tmp_path):
    e, routers = evaluation(tmp_path, guard=BudgetGuard(0.01, dirs=()))
    assert e.run() is False and e.stopped.is_set()
    assert routers["v2"].total_calls() == 0
    assert not (tmp_path / "runs" / "swap").exists()  # the next experiment never started
    again, routers = evaluation(tmp_path)  # with money again, the refused hearings run
    assert again.run(("stability",)) is True and routers["v2"].total_calls() == 15


def test_the_real_guard_stops_at_the_session_limit(monkeypatch):
    monkeypatch.setattr(ev, "key_credit", lambda: None)
    assert ev.eval_guard().limit_usd == pytest.approx(0.2151 + 2.60)


def test_the_spend_report_counts_eval_calls_once(tmp_path):
    e, _ = evaluation(tmp_path)
    e.run_hearings("stability", match="v2_judge_b")
    [row] = spend_by_model([tmp_path])
    assert row["calls"] == 5 and row["cost_usd"] == pytest.approx(0.005)


# --- what is saved ----------------------------------------------------------------------------------------------

def test_signatures_and_encrypted_reasoning_are_hashed_also_in_replayed_turns(tmp_path):
    from google.genai import types

    def gemini(**request):
        parts = [types.Part(text=json.dumps(replies.pop(0)), thought_signature=b"RAW-SIGNATURE")]
        return make_gemini_response(None, parts=parts)

    def openrouter(**request):
        sent.append(copy.deepcopy(request))
        details = [{"type": "reasoning.text", "text": "readable thinking", "signature": "RAW-SIG"},
                   {"type": "reasoning.encrypted", "data": "RAW-BLOB", "format": "x"}]
        return make_openrouter_body(replies.pop(0), message={"reasoning": "readable thinking", "reasoning_details": details})

    replies, sent = [INVALID, VALID, INVALID, VALID], []
    e, _ = evaluation(tmp_path, v1=gemini, v2=openrouter)
    assert e.hear(hearing("stability", "v1", "judge_a_kant")) == "ok"
    assert e.hear(hearing("stability", "v2", "judge_a_kant")) == "ok"
    saved = files(tmp_path)
    text = "".join(saved.values())
    for raw in ("RAW-SIG", "RAW-BLOB", "UkFXLVNJR05BVFVSR"):  # the last: the bytes in base64
        assert raw not in text
    assert text.count("sha256:") >= 6 and "readable thinking" in text and all(ev.SCRUB_NOTE in json.loads(t)["note"] for t in saved.values())
    assert "RAW-BLOB" in json.dumps(sent[1])  # the live retry still sends the original


def test_trials_are_scrubbed_too(tmp_path):
    router = Router(OPENROUTER_KIT)

    def create(**request):
        body = router(**request)
        body["choices"][0]["message"]["reasoning_details"] = [{"type": "reasoning.encrypted", "data": "RAW-BLOB"}]
        return body

    e, _ = evaluation(tmp_path, v2=create)
    e.run_trials()
    assert all("RAW-BLOB" not in t and "sha256:" in t for t in files(tmp_path).values())


def test_a_key_is_never_written(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-very-secret-value")
    leaky = Router(OPENROUTER_KIT, script={"judge_a_kant": [{**VALID, "doubt": "a-very-secret-value"}]})
    e, _ = evaluation(tmp_path, v2=leaky)
    with pytest.raises(Exception, match="OPENROUTER_API_KEY"):
        e.hear(hearing("stability", "v2", "judge_a_kant"))
    assert "a-very-secret-value" not in "".join(files(tmp_path).values())


def test_the_committed_records_have_no_signatures_and_no_keys():
    from test_secrets import PATTERNS

    for path in (ROOT / "eval" / "runs").rglob("*.json"):
        text = path.read_text(encoding="utf-8")
        assert not any(p.search(text) for p in PATTERNS), path.name
        assert ev.scrub(json.loads(text)) == json.loads(text), f"{path.name} holds an opaque block"


# --- the results ---------------------------------------------------------------------------------------------------

def saved_hearing(version="v1", judge="judge_a_kant", run=1, verdict="JUSTIFIED", condition="own_arguments"):
    return {"experiment": "stability", "version": version, "judge": judge, "condition": condition, "run": run, "seed": run,
            "argument_order": [], "status": "ok" if verdict else "invalid", "output": {"verdict": verdict} if verdict else None}


def test_a_cell_counts_one_judge_and_knows_a_tie():
    c = cell([saved_hearing(run=1), saved_hearing(run=2, verdict="NOT JUSTIFIED"), saved_hearing(run=3)])
    assert (c["modal_verdict"], c["modal_runs"], c["runs"]) == ("JUSTIFIED", 2, 3)
    assert cell([saved_hearing(run=1), saved_hearing(run=2, verdict="NOT JUSTIFIED")])["modal_verdict"] == TIE
    failed = cell([saved_hearing(run=1), saved_hearing(run=2, verdict=None)])
    assert failed["no_valid_output"] == 1 and failed["runs"] == 2


@pytest.mark.parametrize("other", [{"judge": "judge_b_mill"}, {"version": "v2"}, {"condition": "v2_arguments"}])
def test_a_cell_refuses_to_mix_judges_versions_or_conditions(other):
    with pytest.raises(ev.EvalError):
        cell([saved_hearing(), saved_hearing(run=2, **other)])


def test_hosts_are_shown_per_judge_and_condition():
    def heard(run, host, verdict, thinking):
        return {**saved_hearing("v2", "judge_c_arendt", run, verdict), "records": [{"host": host, "thinking_tokens": thinking}]}

    hosts = hosts_of([heard(1, "A", "JUSTIFIED", 0), heard(2, "B", "NOT JUSTIFIED", 4000), heard(3, "B", "NOT JUSTIFIED", 6000)])
    a, b = (hosts["judge_c_arendt"][h]["own_arguments"] for h in "AB")
    assert (a["runs"], a["mean_thinking_tokens"]) == (1, 0) and (b["runs"], b["mean_thinking_tokens"]) == (2, 5000)


MERGED = re.compile(r"majority|tally|unanimous|consensus|overall|(?:combined|total) (?:verdict|ruling)|all (?:three )?judges", re.I)


def verdict_counts(node, path=()):
    if isinstance(node, dict):
        if "verdicts" in node:
            yield path
        for k, v in node.items():
            yield from verdict_counts(v, (*path, k))


def check_no_aggregate(results: dict, summary: str):
    found = list(verdict_counts(results))
    assert found
    for path in found:
        if path[0] == "hosts":  # hosts / judge / host / condition: v2 only, one seat
            assert path[1] in JUDGE_SLUGS and len(path) == 4, path
            continue
        # experiments / name / version / judge / "conditions" / condition: always one seat
        assert path[0] in ("experiments", "pinned_experiments", "follow_ups") and path[2] in ("v1", "v2") and path[3] in JUDGE_SLUGS and len(path) == 6, path
    assert not MERGED.search(re.sub(r"\n\*\*Reading\.\*\*.*", "", summary)), MERGED.search(summary)


def test_no_result_goes_across_judges_or_versions(tmp_path):
    e, _ = evaluation(tmp_path)
    e.run()
    results = write_report(tmp_path / "runs", tmp_path / "results", tmp_path / "none.yaml")
    check_no_aggregate(results, render_summary(results, {}))


def test_the_committed_results_follow_the_reporting_rules():
    folder = ROOT / "eval" / "results"
    if not (folder / "results.json").exists():
        pytest.skip("no results yet")
    summary = (folder / "summary.md").read_text(encoding="utf-8")
    check_no_aggregate(json.loads((folder / "results.json").read_text(encoding="utf-8")), summary)
    assert not re.search(r"majority", summary, re.I)
