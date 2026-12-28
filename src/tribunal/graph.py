"""The trial as a LangGraph StateGraph (FR2, FR5, FR6, FR8).

    START -> 4 advocate nodes (parallel) -> join -> 3 judge nodes (parallel) -> join -> END

Isolation (CLAUDE.md rules 1 and 2) is enforced here by construction:

* Every agent has its own state key and exactly one node writes it. No reducers, no shared
  lists, nothing a node could use to see a neighbour's work.
* A node never reads the state directly. It reads through one explicit input function:
  ``advocate_input`` reads nothing; ``judge_input`` reads only the four advocates' parsed
  outputs, never another judge's key. Prompts come from ``build_advocate_prompt`` and
  ``build_judge_prompt`` only.
* Every node gets its own ``LLMClient`` from the factory, built for the model that plays that role
  in this version (v1: the same model everywhere, v2: a different one each). No client is shared.
* A failing agent writes its failure into its own key instead of raising, so its siblings finish
  and every record is saved. If an advocate failed, the judges do not run; if a judge failed,
  the other rulings stay.

Nothing here counts or combines rulings (rule 3). ``run_trial`` returns the saved run.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from tribunal.agents import AdvocateFailed, JudgeFailed, run_advocate, run_judge
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, Assets, load_all
from tribunal.config import DEFAULT_VERSION, check_roster, seat_of
from tribunal.llm import CallRecord, LLMClient, roster_factory
from tribunal.prompts import build_advocate_prompt, build_judge_prompt
from tribunal.schemas import AdvocateOutput, JudgeOutput
from tribunal.storage import (
    RUNS_DIR, RunStore, agent_entry, prompt_hash, redact_keys, run_roster, run_version,
)

ClientFactory = Callable[[str], LLMClient]  # agent slug -> a new client for the model playing that role
Progress = Callable[[str, str], None]  # (agent slug, "running" | "done" | "failed" | "reused")
MAX_CONCURRENCY = 4  # the four advocates run at once, then the three judges


@dataclass
class AgentResult:
    """What one node writes into its own state key."""

    status: str  # "ok" or "failed"
    output: AdvocateOutput | JudgeOutput | None
    records: list[CallRecord] = field(default_factory=list)
    error: str | None = None
    order: tuple[str, ...] = ()  # judges: the argument order shown
    reused: bool = False  # True when taken from a saved run (resume), no call was made

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class TrialState(TypedDict, total=False):
    """One key per agent, each written by that agent's node only."""

    jon_snow: AgentResult
    tyrion: AgentResult
    daenerys: AgentResult
    grey_worm: AgentResult
    judge_a_kant: AgentResult
    judge_b_mill: AgentResult
    judge_c_arendt: AgentResult


# --- the explicit input functions: the ONLY way a node reads the state -------------------------

def advocate_input(state: TrialState, slug: str) -> str:
    """An advocate's input is the charge sheet and its own profile: nothing from the state."""
    return slug


def judge_input(state: TrialState, slug: str) -> dict[str, AdvocateOutput]:
    """A judge's input from the state: the four advocates' parsed outputs. Never a judge's key."""
    arguments: dict[str, AdvocateOutput] = {}
    for advocate in ADVOCATE_SLUGS:
        result = state[advocate]
        assert isinstance(result.output, AdvocateOutput)
        arguments[advocate] = result.output
    return arguments


def advocates_failed(state: TrialState) -> list[str]:
    """Which advocates failed (the only thing the router reads: statuses of advocate keys)."""
    return [a for a in ADVOCATE_SLUGS if not state[a].ok]


# --- resume -------------------------------------------------------------------------------------

def _reusable(store: RunStore | None, slug: str, system: str, user: str, model: type) -> AgentResult | None:
    """A saved, valid result for this agent whose prompt is exactly the one we would send now."""
    entry = store.agent(slug) if store else None
    if not entry or entry.get("status") != "ok" or entry.get("input_hash") != prompt_hash(system, user):
        return None
    try:
        output = model.model_validate(entry["output"])
        records = [CallRecord.model_validate(r) for r in entry["records"]]
    except Exception:  # noqa: BLE001 - a saved file the current schema cannot read is not reusable
        return None
    return AgentResult("ok", output, records, order=tuple(entry.get("argument_order") or ()), reused=True)


# --- nodes --------------------------------------------------------------------------------------

def make_advocate_node(slug: str, factory: ClientFactory, store: RunStore, assets: Assets, resumed: RunStore | None):
    def node(state: TrialState) -> dict[str, AgentResult]:
        who = advocate_input(state, slug)
        prompt = build_advocate_prompt(who, assets)
        saved = _reusable(resumed, who, prompt.system, prompt.user, AdvocateOutput)
        if saved:
            return {who: saved}
        client = factory(who)
        try:
            r = run_advocate(who, client, assets)
            result = AgentResult("ok", r.output, r.records)
        except AdvocateFailed as exc:
            result = AgentResult("failed", None, exc.records, error=str(exc))
        store.save_agent(who, agent_entry(
            role="advocate", system=prompt.system, user=prompt.user, records=result.records,
            output=result.output.model_dump(mode="json") if result.output else None, error=result.error,
            settings=client.settings))
        return {who: result}

    node.__name__ = slug
    return node


def make_judge_node(slug: str, seed: int | str, factory: ClientFactory, store: RunStore, assets: Assets,
                    resumed: RunStore | None):
    def node(state: TrialState) -> dict[str, AgentResult]:
        arguments = judge_input(state, slug)
        prompt = build_judge_prompt(slug, arguments, seed, assets)
        saved = _reusable(resumed, slug, prompt.system, prompt.user, JudgeOutput)
        if saved:
            saved.order = prompt.order
            return {slug: saved}
        client = factory(slug)
        try:
            r = run_judge(slug, arguments, client, seed, assets)
            result = AgentResult("ok", r.output, r.records, order=r.order)
        except JudgeFailed as exc:
            result = AgentResult("failed", None, exc.records, error=str(exc), order=exc.order)
        store.save_agent(slug, agent_entry(
            role="judge", system=prompt.system, user=prompt.user, records=result.records,
            output=result.output.model_dump(mode="json") if result.output else None, error=result.error,
            argument_order=list(prompt.order), settings=client.settings))
        return {slug: result}

    node.__name__ = slug
    return node


def build_graph(seed: int | str, factory: ClientFactory, store: RunStore, assets: Assets,
                resumed: RunStore | None = None):
    g = StateGraph(TrialState)
    for slug in ADVOCATE_SLUGS:
        g.add_node(slug, make_advocate_node(slug, factory, store, assets, resumed))
        g.add_edge(START, slug)
    for slug in JUDGE_SLUGS:
        g.add_node(slug, make_judge_node(slug, seed, factory, store, assets, resumed))
    g.add_node("advocates_done", lambda state: {})  # the join: waits for all four advocates
    g.add_node("judges_done", lambda state: {})  # the join: waits for all three judges
    g.add_edge(list(ADVOCATE_SLUGS), "advocates_done")

    def route(state: TrialState) -> list[str]:
        return [] if advocates_failed(state) else list(JUDGE_SLUGS)  # an advocate failed: no judges

    g.add_conditional_edges("advocates_done", lambda s: route(s) or [END], [*JUDGE_SLUGS, END])
    g.add_edge(list(JUDGE_SLUGS), "judges_done")
    g.add_edge("judges_done", END)
    return g.compile()


def report(event: dict[str, Any], progress: Progress | None) -> None:
    """Turn one LangGraph "tasks" event into a progress call. Runs in the caller's thread."""
    name = event["name"]
    if progress is None or name not in (*ADVOCATE_SLUGS, *JUDGE_SLUGS):
        return  # the joins are not agents
    if "result" not in event:
        progress(name, "running")
    elif event.get("error"):
        progress(name, "failed")
    else:
        result = event["result"][name]
        progress(name, "reused" if result.reused else "done" if result.ok else "failed")


# --- the trial ----------------------------------------------------------------------------------

def final_status(store: RunStore) -> tuple[str, str | None]:
    """ok / partial / failed from what was saved. Statuses only: no rulings are read."""
    agents = store.data["agents"]
    bad_advocates = [a for a in ADVOCATE_SLUGS if agents.get(a, {}).get("status") != "ok"]
    if bad_advocates:
        why = "; ".join(f"{a}: {agents.get(a, {}).get('error') or 'did not run'}" for a in bad_advocates)
        return "failed", f"advocate(s) failed, the judges did not run: {why}"
    bad_judges = [j for j in JUDGE_SLUGS if agents.get(j, {}).get("status") != "ok"]
    if len(bad_judges) == len(JUDGE_SLUGS):
        return "failed", "; ".join(f"{j}: {agents.get(j, {}).get('error') or 'did not run'}" for j in bad_judges)
    if bad_judges:
        return "partial", "; ".join(f"{j}: {agents.get(j, {}).get('error') or 'did not run'}" for j in bad_judges)
    return "ok", None


def _check_resume(saved: dict[str, Any], version: str, seats: dict[str, dict[str, Any]]) -> None:
    """A resumed run keeps its version and its roster, or it is not the same trial."""
    if run_version(saved) != version:
        raise ValueError(f"cannot resume run {saved['run_id']}: version changed "
                         f"({run_version(saved)} -> {version}). Start a new run.")
    for slug, before in run_roster(saved).items():
        for key in ("provider", "model", "reasoning", "host"):  # host: None if the seat was not pinned
            if before.get(key) != seats[slug].get(key):
                raise ValueError(f"cannot resume run {saved['run_id']}: {key} changed for {slug} "
                                 f"({before.get(key)!r} -> {seats[slug].get(key)!r}). Start a new run.")


def run_trial(
    *,
    seed: int | str | None = None,
    version: str | None = None,
    factory: ClientFactory | None = None,
    runs_dir: Path = RUNS_DIR,
    assets: Assets | None = None,
    resume: str | Path | None = None,
    progress: Progress | None = None,
    source: str = "cli",
) -> RunStore:
    """Run (or resume) one trial and return its saved run. Raises only for bugs, after saving.

    ``version`` is "v1" (the default for a new run) or "v2"; a resume keeps the saved version.

    ``progress(slug, state)`` is called as each agent starts and finishes, from the calling
    thread (so a web page can update itself safely).
    """
    assets = assets or load_all()
    resumed = RunStore.load(resume, runs_dir) if resume is not None else None
    version = version or (run_version(resumed.data) if resumed else DEFAULT_VERSION)
    factory = factory or roster_factory(version)
    settings = {slug: factory(slug).settings for slug in (*ADVOCATE_SLUGS, *JUDGE_SLUGS)}
    seats = {slug: seat_of(s, slug) for slug, s in settings.items()}
    check_roster(version, seats)
    if resumed is not None:
        saved = resumed.data
        if seed is not None and seed != saved["seed"]:
            raise ValueError(f"run {saved['run_id']} used seed {saved['seed']!r}; a resume keeps its seed "
                             f"(got {seed!r}). Start a new run to use another seed.")
        _check_resume(saved, version, seats)
        seed = saved["seed"]
        store = RunStore(resumed.path, saved)
        reusable = [a for a, e in saved["agents"].items() if e.get("status") == "ok"]
        store.note_resume(reusable)
        # `resumed` is the snapshot of what was saved before this resume: it is only read
        resumed = RunStore(resumed.path, {**saved, "agents": dict(saved["agents"])})
        # failed before: they run again, and get saved afresh
        store.drop_agents([a for a, e in store.data["agents"].items() if e.get("status") != "ok"])
    else:
        if seed is None:
            raise ValueError("a seed is needed for a new run")
        first = settings[ADVOCATE_SLUGS[0]]
        shared = {k: v for k, v in first.items() if all(s.get(k) == v for s in settings.values())}
        store = RunStore.create(settings=shared, version=version, roster=seats, seed=seed, case_id=assets.charge_sheet.case_id,
                                runs_dir=runs_dir, source=source)
    started = time.perf_counter()
    try:
        graph = build_graph(seed, factory, store, assets, resumed)
        for event in graph.stream({}, config={"max_concurrency": MAX_CONCURRENCY}, stream_mode="tasks"):
            report(event, progress)
    except Exception as exc:  # noqa: BLE001 - a bug: keep what was saved, say so, and fail loudly
        store.finish("failed", redact_keys(f"crashed: {type(exc).__name__}: {exc}"), time.perf_counter() - started)
        raise
    status, error = final_status(store)
    if any(store.data["agents"].get(a, {}).get("status") != "ok" for a in ADVOCATE_SLUGS):
        # the judges did not run this time: any ruling left from an earlier run saw other arguments
        store.drop_agents(list(JUDGE_SLUGS))
    store.finish(status, error, time.perf_counter() - started)
    return store
