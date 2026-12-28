"""The whole trial through the LangGraph graph, with a fake API (no network), on both providers."""
import json
import threading
import time
from collections.abc import Mapping
from pathlib import Path

import pytest
from helpers import RATE, Router
from test_advocates import fixture

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.graph import (
    advocate_input, judge_input, make_advocate_node, make_judge_node, run_trial,
)
from tribunal.llm import LLMClient
from tribunal.prompts import build_judge_prompt
from tribunal.storage import RunStorageError, RunStore

BAD_ADVOCATE = fixture("invalid_advocate_2_arguments.json")
BAD_JUDGE = fixture("invalid_judge_1_reason.json")
ALL = list(ADVOCATE_SLUGS) + list(JUDGE_SLUGS)


def trial(kit, router, tmp_path, **kw):
    clients = []

    def factory(slug):
        c = LLMClient({**kit.settings, **RATE, "role_depth": {"advocates": "high", "judges": "high"}},
                      create=router, sleep=lambda s: None)
        clients.append(c)
        return c

    store = run_trial(factory=factory, runs_dir=tmp_path, **{"seed": 20261223, **kw})
    return store, clients


# --- 1. end to end --------------------------------------------------------------------------------

def test_the_full_graph_runs_end_to_end(kit, tmp_path):
    router = Router(kit)
    store, _ = trial(kit, router, tmp_path)
    assert store.status == "ok" and store.data["error"] is None
    assert list(store.data["agents"]) and set(store.data["agents"]) == set(ALL)
    assert router.total_calls() == 7 and all(router.calls[s] == 1 for s in ALL)
    for slug in ALL:
        e = store.agent(slug)
        assert e["status"] == "ok" and e["output"]["agent"]["slug"] == slug
        assert e["records"][0]["agent"] == slug and e["usage"]["thinking_tokens"] == (0 if kit.name == "anthropic" else 7)
    for j in JUDGE_SLUGS:  # FR6: the order each judge saw is recorded, and it is the seeded one
        saved = store.agent(j)["argument_order"]
        from tribunal.agents import run_judge  # noqa: F401
        from tribunal.schemas import AdvocateOutput
        args = {a: AdvocateOutput.model_validate(store.agent(a)["output"]) for a in ADVOCATE_SLUGS}
        assert saved == list(build_judge_prompt(j, args, 20261223).order)
    assert len({tuple(store.agent(j)["argument_order"]) for j in JUDGE_SLUGS}) >= 1


def test_the_judges_got_the_advocates_parsed_arguments(kit, tmp_path):
    router = Router(kit)
    trial(kit, router, tmp_path)
    for slug, request in router.requests:
        if slug in JUDGE_SLUGS:
            user = kit.turns(request)[0][1]
            for a in ADVOCATE_SLUGS:
                assert f"MARK-{a.upper()}" in user


def test_per_node_clients_are_all_different_objects(kit, tmp_path):
    store, clients = trial(kit, Router(kit), tmp_path)
    assert len(clients) == 7 + 7  # one per agent to read its settings, then one per agent for its calls
    assert len({id(c) for c in clients}) == 14 and len({id(c._create_lock) for c in clients}) == 14


# --- 2. parallelism (FR5) ---------------------------------------------------------------------------

def test_advocates_run_in_parallel_and_so_do_judges(kit, tmp_path):
    delay = 0.4
    router = Router(kit, delay=delay)
    t0 = time.perf_counter()
    store, _ = trial(kit, router, tmp_path)
    elapsed = time.perf_counter() - t0
    assert store.status == "ok"
    assert elapsed < 7 * delay * 0.6, f"{elapsed:.2f}s is not clearly less than {7 * delay}s"  # about 2 steps
    assert router.peak >= 4  # all four advocates were in flight together
    starts = [i for i, (s, _) in enumerate(router.requests)]
    assert [s for s, _ in router.requests[:4]] and {s for s, _ in router.requests[:4]} == set(ADVOCATE_SLUGS)
    assert {s for s, _ in router.requests[4:]} == set(JUDGE_SLUGS)  # judges only after all four advocates
    assert starts


def test_the_judges_wait_for_every_advocate(kit, tmp_path):
    slow = Router(kit, delay=0.05)
    orig = slow.__call__

    def with_slow_grey_worm(**req):
        if slow.agent_of(req) == "grey_worm":
            time.sleep(0.5)
        return orig(**req)

    slow.__class__ = type("R", (Router,), {"__call__": lambda self, **r: with_slow_grey_worm(**r)})
    trial(kit, slow, tmp_path)
    first_judge = next(i for i, (s, _) in enumerate(slow.requests) if s in JUDGE_SLUGS)
    assert {s for s, _ in slow.requests[:first_judge]} == set(ADVOCATE_SLUGS)


# --- 3. isolation inside the graph (FR2) ------------------------------------------------------------

def test_no_agent_request_holds_another_agents_output(kit, tmp_path):
    router = Router(kit)
    trial(kit, router, tmp_path)
    for slug, request in router.requests:
        seen = kit.everything(request)
        for other in ALL:
            mark = f"MARK-{other.upper()}"
            if slug in ADVOCATE_SLUGS:
                assert mark not in seen, f"advocate {slug} saw {other}"
            elif other in JUDGE_SLUGS:
                assert mark not in seen, f"judge {slug} saw judge {other}"
            else:
                assert mark in seen  # a judge sees all four arguments


class SpyState(Mapping):
    """A state that records every key anyone reads, and refuses everything else."""

    def __init__(self, data):
        self._d, self.reads = dict(data), []

    def __getitem__(self, key):
        self.reads.append(key)
        return self._d[key]

    def __iter__(self):
        self.reads.append("<iter>")
        return iter(self._d)

    def __len__(self):
        self.reads.append("<len>")
        return len(self._d)

    def get(self, key, default=None):
        self.reads.append(key)
        return self._d.get(key, default)


def _results_state(kit, tmp_path):
    from tribunal.graph import AgentResult
    from tribunal.schemas import AdvocateOutput, JudgeOutput

    r = Router(kit)
    state = {}
    for a in ADVOCATE_SLUGS:
        body = {**r.advocate, "position": f"MARK-{a.upper()} the killing was decided on its facts."}
        state[a] = AgentResult("ok", AdvocateOutput.from_raw(body, a))
    for j in JUDGE_SLUGS:
        state[j] = AgentResult("ok", JudgeOutput.from_raw({**r.judge, "main_principle": f"MARK-{j.upper()} x."}, j))
    return state


def test_a_judge_reads_only_the_four_advocate_keys(kit, tmp_path):
    state = _results_state(kit, tmp_path)
    for j in JUDGE_SLUGS:
        spy = SpyState(state)
        args = judge_input(spy, j)
        assert set(spy.reads) == set(ADVOCATE_SLUGS) and set(args) == set(ADVOCATE_SLUGS)
        assert not set(spy.reads) & set(JUDGE_SLUGS)


def test_a_judge_node_runs_without_ever_touching_a_judge_key(kit, tmp_path):
    state = _results_state(kit, tmp_path)
    router = Router(kit)
    store = RunStore.create(settings={**kit.settings, "role_depth": {}}, seed=1, case_id="X", runs_dir=tmp_path)
    from tribunal.assets import load_all

    for j in JUDGE_SLUGS:
        spy = SpyState({a: state[a] for a in ADVOCATE_SLUGS})  # the judges' keys are not even there
        node = make_judge_node(j, 1, lambda slug: LLMClient(kit.settings, create=router), store, load_all(), None)
        out = node(spy)
        assert list(out) == [j]  # it writes its own key and nothing else
        assert set(spy.reads) <= set(ADVOCATE_SLUGS)


def test_an_advocate_node_reads_nothing_from_the_state(kit, tmp_path):
    class Forbidden(dict):
        def __getitem__(self, k):
            raise AssertionError(f"an advocate read state[{k!r}]")

        def get(self, k, d=None):
            raise AssertionError(f"an advocate read state.get({k!r})")

        def __iter__(self):
            raise AssertionError("an advocate iterated the state")

    assert advocate_input(Forbidden(), "tyrion") == "tyrion"
    router = Router(kit)
    store = RunStore.create(settings={**kit.settings, "role_depth": {}}, seed=1, case_id="X", runs_dir=tmp_path)
    from tribunal.assets import load_all

    node = make_advocate_node("tyrion", lambda slug: LLMClient(kit.settings, create=router), store, load_all(), None)
    assert list(node(Forbidden())) == ["tyrion"]


def test_the_judge_input_function_refuses_a_failed_advocate(kit, tmp_path):
    state = _results_state(kit, tmp_path)
    state["tyrion"].output = None
    with pytest.raises(AssertionError):
        judge_input(state, "judge_a_kant")


# --- 4. advocate failure ------------------------------------------------------------------------------

def test_an_advocate_failure_stops_the_judges_and_saves_status_failed(kit, tmp_path):
    router = Router(kit, script={"tyrion": [BAD_ADVOCATE] * 3})
    store, _ = trial(kit, router, tmp_path)
    assert store.status == "failed" and "tyrion" in store.data["error"] and "judges did not run" in store.data["error"]
    assert not [s for s, _ in router.requests if s in JUDGE_SLUGS]  # no judge was ever called
    on_disk = json.loads(store.path.read_text(encoding="utf-8"))
    assert on_disk["status"] == "failed"
    assert set(on_disk["agents"]) == set(ADVOCATE_SLUGS)
    assert on_disk["agents"]["tyrion"]["status"] == "failed" and len(on_disk["agents"]["tyrion"]["records"]) == 3
    assert [on_disk["agents"][a]["status"] for a in ("jon_snow", "daenerys", "grey_worm")] == ["ok"] * 3


# --- 5. judge failure -------------------------------------------------------------------------------

def test_a_judge_failure_keeps_the_other_rulings_and_saves_status_partial(kit, tmp_path):
    router = Router(kit, script={"judge_b_mill": [BAD_JUDGE] * 3})
    store, _ = trial(kit, router, tmp_path)
    assert store.status == "partial" and "judge_b_mill" in store.data["error"]
    assert router.calls["judge_a_kant"] == 1 and router.calls["judge_c_arendt"] == 1 and router.calls["judge_b_mill"] == 3
    d = json.loads(store.path.read_text(encoding="utf-8"))["agents"]
    assert d["judge_a_kant"]["status"] == "ok" and d["judge_c_arendt"]["status"] == "ok"
    assert d["judge_b_mill"]["status"] == "failed" and len(d["judge_b_mill"]["records"]) == 3
    assert d["judge_b_mill"]["argument_order"] and d["judge_a_kant"]["output"]["verdict"] in ("JUSTIFIED", "NOT JUSTIFIED")


def test_every_judge_failing_is_a_failed_run(kit, tmp_path):
    router = Router(kit, script={j: [BAD_JUDGE] * 3 for j in JUDGE_SLUGS})
    store, _ = trial(kit, router, tmp_path)
    assert store.status == "failed"


def test_a_bug_keeps_completed_work_and_fails_loudly(kit, tmp_path):
    router = Router(kit, script={"judge_c_arendt": [ValueError("a bug")]})
    with pytest.raises(ValueError, match="a bug"):
        trial(kit, router, tmp_path)
    [path] = list(tmp_path.glob("*.json"))
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["status"] == "failed" and "crashed: ValueError: a bug" in d["error"]
    assert all(d["agents"][a]["status"] == "ok" for a in ADVOCATE_SLUGS)  # the advocates' work was kept


def test_each_agent_is_saved_as_it_finishes(kit, tmp_path, monkeypatch):
    seen = []
    orig = RunStore.save_agent

    def spy(self, slug, entry):
        orig(self, slug, entry)
        seen.append((slug, sorted(json.loads(self.path.read_text(encoding="utf-8"))["agents"])))

    monkeypatch.setattr(RunStore, "save_agent", spy)
    trial(kit, Router(kit), tmp_path)
    assert len(seen) == 7 and all(slug in agents for slug, agents in seen)
    assert [len(agents) for _, agents in seen] == sorted(len(agents) for _, agents in seen)  # the file only grows
    assert [a for _, a in seen][3] and set(seen[3][1]) >= set()  # four advocates are saved before any judge
    assert {s for s, _ in seen[:4]} == set(ADVOCATE_SLUGS)


# --- 6. resume (FR8) ---------------------------------------------------------------------------------

def test_resume_after_an_advocate_failure_runs_only_what_is_missing(kit, tmp_path):
    first = Router(kit, script={"tyrion": [BAD_ADVOCATE] * 3})
    store, _ = trial(kit, first, tmp_path)
    assert store.status == "failed"
    saved_jon = json.dumps(store.agent("jon_snow"), sort_keys=True)
    second = Router(kit)
    again, _ = trial(kit, second, tmp_path, seed=None, resume=store.run_id)
    assert second.calls == {"tyrion": 1, **{j: 1 for j in JUDGE_SLUGS}}  # nobody else was called again
    assert again.status == "ok" and again.path == store.path and len(list(tmp_path.glob("*.json"))) == 1
    assert json.dumps(again.agent("jon_snow"), sort_keys=True) == saved_jon  # reused, byte for byte
    assert again.agent("tyrion")["status"] == "ok" and len(again.data["resumes"]) == 1
    assert sorted(again.data["resumes"][0]["reused"]) == ["daenerys", "grey_worm", "jon_snow"]
    assert RunStore.load(store.run_id, tmp_path).status == "ok"


def test_resume_after_a_judge_failure_runs_only_that_judge(kit, tmp_path):
    first = Router(kit, script={"judge_b_mill": [BAD_JUDGE] * 3})
    store, _ = trial(kit, first, tmp_path)
    assert store.status == "partial"
    ruling_a = json.dumps(store.agent("judge_a_kant"), sort_keys=True)
    second = Router(kit)
    again, _ = trial(kit, second, tmp_path, resume=store.run_id)
    assert second.calls == {"judge_b_mill": 1}
    assert again.status == "ok" and json.dumps(again.agent("judge_a_kant"), sort_keys=True) == ruling_a
    assert again.agent("judge_b_mill")["status"] == "ok"
    assert second.requests[0][0] == "judge_b_mill" and kit.everything(second.requests[0][1]).count("MARK-JUDGE_A_KANT") == 0


def test_resume_of_a_finished_run_makes_no_calls(kit, tmp_path):
    store, _ = trial(kit, Router(kit), tmp_path)
    router = Router(kit)
    again, _ = trial(kit, router, tmp_path, resume=store.run_id)
    assert router.total_calls() == 0 and again.status == "ok"


def test_resume_reruns_a_judge_whose_arguments_changed(kit, tmp_path):
    store, _ = trial(kit, Router(kit), tmp_path)
    d = json.loads(store.path.read_text(encoding="utf-8"))
    d["agents"]["jon_snow"]["input_hash"] = "0" * 64  # the saved advocate no longer matches its prompt
    store.path.write_text(json.dumps(d), encoding="utf-8")
    router = Router(kit, variant="-V2")
    again, _ = trial(kit, router, tmp_path, resume=store.run_id)
    assert router.calls == {"jon_snow": 1, **{j: 1 for j in JUDGE_SLUGS}}  # new argument: every ruling is redone
    assert "MARK-JON_SNOW-V2" in json.dumps(again.agent("judge_a_kant")["prompt"])
    assert "MARK-TYRION-V2" not in json.dumps(again.agent("judge_a_kant")["prompt"])  # the others are the saved ones


def test_resume_drops_old_rulings_if_the_advocates_fail_again(kit, tmp_path):
    store, _ = trial(kit, Router(kit), tmp_path)
    d = json.loads(store.path.read_text(encoding="utf-8"))
    d["agents"]["jon_snow"]["input_hash"] = "0" * 64
    store.path.write_text(json.dumps(d), encoding="utf-8")
    router = Router(kit, script={"jon_snow": [BAD_ADVOCATE] * 3})
    again, _ = trial(kit, router, tmp_path, resume=store.run_id)
    assert again.status == "failed" and not [j for j in JUDGE_SLUGS if j in again.data["agents"]]


def test_resume_keeps_the_seed_and_refuses_another_seed_or_model(kit, tmp_path):
    store, _ = trial(kit, Router(kit, script={"tyrion": [BAD_ADVOCATE] * 3}), tmp_path, seed=99)
    with pytest.raises(ValueError, match="keeps its seed"):
        trial(kit, Router(kit), tmp_path, seed=100, resume=store.run_id)
    ok, _ = trial(kit, Router(kit), tmp_path, seed=None, resume=store.run_id)
    assert ok.data["seed"] == 99
    other = {**kit.settings, "model": "another-model", "role_depth": {"advocates": "high", "judges": "high"}}
    with pytest.raises(ValueError, match="model changed"):
        run_trial(factory=lambda slug: LLMClient(other, create=Router(kit)), runs_dir=tmp_path, resume=store.run_id)
    with pytest.raises(RunStorageError):
        trial(kit, Router(kit), tmp_path, resume="nosuchid")
    with pytest.raises(ValueError, match="seed is needed"):
        trial(kit, Router(kit), tmp_path, seed=None)


# --- 7. the run file ---------------------------------------------------------------------------------

REQUIRED_HEADER = ("run_id", "created", "updated", "git_commit", "git_dirty", "provider", "settings", "seed",
                   "status", "error", "case_id", "resumes", "agents")
REQUIRED_AGENT = ("role", "status", "input_hash", "prompt", "raw_reply", "output", "error", "validation_errors",
                  "usage", "records")


def test_the_run_file_has_every_required_field_and_loads_back(kit, tmp_path):
    router = Router(kit, script={"judge_a_kant": [BAD_JUDGE]})  # one validation retry, to see it recorded
    store, _ = trial(kit, router, tmp_path)
    d = json.loads(store.path.read_text(encoding="utf-8"))
    assert all(k in d for k in REQUIRED_HEADER) and d["seed"] == 20261223 and d["case_id"] == "TRB-JS-001"
    assert d["settings"]["role_depth"] == {"advocates": "high", "judges": "high"} and d["settings"]["model"]
    for slug, e in d["agents"].items():
        assert all(k in e for k in REQUIRED_AGENT), slug
        assert e["prompt"]["system"] and e["prompt"]["user"] and e["raw_reply"]
        assert (slug in JUDGE_SLUGS) == ("argument_order" in e)
        for r in e["records"]:
            for k in ("request", "response", "text", "latency_s", "input_tokens", "output_tokens",
                      "thinking_tokens", "rate_limit_retries", "rate_limit_events", "attempt", "model", "timestamp"):
                assert k in r
    a = d["agents"]["judge_a_kant"]
    assert a["usage"]["validation_retries"] == 1 and len(a["validation_errors"]) == 1 and len(a["records"]) == 2
    again = RunStore.load(store.run_id, tmp_path)
    assert again.data == d


def test_the_run_file_records_rate_limit_waits_apart_from_retries(kit, tmp_path):
    router = Router(kit, script={"daenerys": [kit.status_error(429), kit.status_error(503)]})
    store, _ = trial(kit, router, tmp_path)
    u = store.agent("daenerys")["usage"]
    assert u["rate_limit_retries"] == 2 and u["validation_retries"] == 0 and store.status == "ok"
    assert [e["status"] for e in store.agent("daenerys")["records"][0]["rate_limit_events"]] == [429, 503]


def test_the_run_file_contains_no_key_like_string(kit, tmp_path, monkeypatch):
    marker = "FAKE" + "KEYMARKER" + "0123456789"
    monkeypatch.setenv("GEMINI_API_KEY", "AI" + "za" + marker)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk" + "-ant-" + marker)
    store, _ = trial(kit, Router(kit), tmp_path)
    text = store.path.read_text(encoding="utf-8")
    assert marker not in text
    import re

    assert not re.search(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}", text) and "AIza" not in text


def test_the_saved_file_never_combines_or_counts_the_rulings(kit, tmp_path):
    store, _ = trial(kit, Router(kit), tmp_path)
    text = store.path.read_text(encoding="utf-8").lower()
    for word in ("majority", "tally", "unanimous", "consensus", "overall_verdict", "verdict_count"):
        assert word not in text
    assert set(store.data) == set(json.loads(store.path.read_text(encoding="utf-8")))
    assert not [k for k in store.data if "verdict" in k or "ruling" in k]


# --- progress (Session 6) ----------------------------------------------------------------------------

def progress_events(kit, router, tmp_path, **kw):
    events, threads = [], set()

    def progress(slug, state):
        events.append((slug, state))
        threads.add(threading.get_ident())

    store, _ = trial(kit, router, tmp_path, progress=progress, **kw)
    return store, events, threads


def test_progress_reports_each_agent_running_then_done_in_the_callers_thread(kit, tmp_path):
    store, events, threads = progress_events(kit, Router(kit, delay=0.15), tmp_path)
    assert threads == {threading.get_ident()}  # the callback never runs in a worker thread
    assert sorted(events) == sorted([(s, st) for s in ALL for st in ("running", "done")])
    for slug in ALL:
        assert events.index((slug, "running")) < events.index((slug, "done"))
    first_judge = min(events.index((j, "running")) for j in JUDGE_SLUGS)
    assert all(events.index((a, "done")) < first_judge for a in ADVOCATE_SLUGS)  # judges start after the join
    assert all(events.index((a, "running")) < min(events.index((x, "done")) for x in ADVOCATE_SLUGS) for a in ADVOCATE_SLUGS)


def test_progress_reports_a_failed_agent_and_no_judge_events(kit, tmp_path):
    store, events, _ = progress_events(kit, Router(kit, script={"tyrion": [BAD_ADVOCATE] * 3}), tmp_path)
    assert ("tyrion", "failed") in events and not [e for e in events if e[0] in JUDGE_SLUGS]
    store2, events2, _ = progress_events(kit, Router(kit, script={"judge_b_mill": [BAD_JUDGE] * 3}), tmp_path)
    assert ("judge_b_mill", "failed") in events2 and ("judge_a_kant", "done") in events2


def test_progress_reports_resumed_agents_as_reused(kit, tmp_path):
    first, _ = trial(kit, Router(kit, script={"judge_c_arendt": [BAD_JUDGE] * 3}), tmp_path)
    store, events, _ = progress_events(kit, Router(kit), tmp_path, resume=first.run_id, seed=None)
    assert {e for e in events if e[1] == "reused"} == {(s, "reused") for s in ALL if s != "judge_c_arendt"}
    assert ("judge_c_arendt", "done") in events


def test_a_progress_callback_is_optional(kit, tmp_path):
    store, _ = trial(kit, Router(kit), tmp_path)
    assert store.status == "ok"


def test_the_header_records_who_started_the_run_and_the_time_it_took(kit, tmp_path):
    store, _ = trial(kit, Router(kit, delay=0.1), tmp_path)
    assert store.data["source"] == "cli" and 0.1 < store.data["elapsed_s"] < 30
    app_run, _ = trial(kit, Router(kit), tmp_path, source="app")
    assert app_run.data["source"] == "app"
    before = store.data["elapsed_s"]
    again, _ = trial(kit, Router(kit), tmp_path, resume=store.run_id, seed=None)
    assert again.data["elapsed_s"] >= before  # a resume adds its own time
