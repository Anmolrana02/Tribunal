"""The evaluation (SPEC section 8): repeated hearings of one judge at a time, saved and resumable.

It tests the system as it is. Prompts come from ``build_judge_prompt``; the models, the reasoning
setting, the validation and the retries are those of a trial. The arguments are fixed: v1's come from
one saved v1 run, v2's from one saved v2 run.

A "hearing" is one ruling by one judge, its validation retries included. Each has its own file under
eval/runs/, written after every call, so a stopped evaluation continues where it was. Three invalid
outputs in a row are a finished result; only API errors and interrupted hearings run again.

Everything is counted within one judge seat, one version and one condition (rule 3, FR10); see
``eval_report.py`` for the results.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from tribunal.agents import StructuredOutputFailed
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, Assets, load_all
from tribunal.budget import BudgetGuard, key_credit
from tribunal.config import REPO_ROOT, VERSIONS, budget_limit, roster, seat_of
from tribunal.graph import run_trial
from tribunal.llm import CallRecord, LLMClient
from tribunal.prompts import JudgePrompt, argument_order, build_advocate_prompt, build_judge_prompt
from tribunal.schemas import AdvocateOutput, JudgeOutput, export_json_schema
from tribunal.storage import RUNS_DIR, RunStore, git_info, prompt_hash, usage

EVAL_DIR = REPO_ROOT / "eval"
EVAL_RUNS = EVAL_DIR / "runs"
VARIANTS_FILE = EVAL_DIR / "doubt_variants.yaml"

SOURCE_RUNS = {"v1": "2ca5d153", "v2": "f8a00ffd"}  # the demo runs whose arguments and doubts are used
HEARING_EXPERIMENTS = ("stability", "swap", "order_bias", "no_arguments", "doubt")
# After the first results: v2 now has one pinned host per seat, so the seats that had been served by more than one
# host run again ("pinned_..."), and two v1 checks follow up on the order bias and the doubt test.
PINNED_JUDGE, PINNED_ADVOCATE = "judge_c_arendt", "grey_worm"
PINNED = tuple(f"pinned_{name}" for name in HEARING_EXPERIMENTS)
FOLLOW_UPS = (*PINNED, "pinned_grey_worm", "order_bias_10", "neutral_control")
EXPERIMENTS = (*HEARING_EXPERIMENTS, "trials", *FOLLOW_UPS)  # the order they run in
RUNS_PER_SEAT = {
    "stability": {"v1": 5, "v2": 5},
    "swap": {"v1": 3, "v2": 3},
    "order_bias": {"v1": 3, "v2": 2},  # for each of the two orders
    "no_arguments": {"v1": 3, "v2": 2},
    "doubt": {"v1": 3, "v2": 2},
}
SEEDS = (20261101, 20261102, 20261103, 20261104, 20261105)
TRIAL_SEEDS = (20261229, 20261230)
# Order bias: how the two advocates of each side are ordered in run 1, 2, 3. The same in both arms.
WITHIN_SIDES = (
    (("jon_snow", "tyrion"), ("daenerys", "grey_worm")),
    (("tyrion", "jon_snow"), ("grey_worm", "daenerys")),
    (("jon_snow", "tyrion"), ("grey_worm", "daenerys")),
)
ALL_WITHIN_SIDES = (*WITHIN_SIDES, (("tyrion", "jon_snow"), ("daenerys", "grey_worm")))  # all four, for order_bias_10
ORDER_BIAS_RUNS, NEUTRAL_RUNS = 10, 3
NO_ARGUMENTS_LINE = (
    "Here is the charge sheet. No advocate's arguments were submitted in this hearing. Give your ruling now."
)

CONCURRENCY = 4
SESSION_LIMIT_USD = 2.60  # the most this evaluation may spend on OpenRouter ...
SPENT_BEFORE_USD = 0.2151  # ... on top of what the key had used before it started

FINISHED = ("ok", "invalid")  # "invalid": no valid output after every retry, which is a result
NOT_ANSWERED = ("api_error", "budget_refused")
SCRUB_NOTE = ("Thought signatures and encrypted reasoning are replaced by \"sha256:\" and the SHA-256 hash of the "
              "original text. Readable reasoning is kept. The requests really sent had the original values.")


class EvalError(Exception):
    """The evaluation cannot go on as asked. Nothing was overwritten."""


# --- opaque reasoning -> its hash ------------------------------------------------------------------

_OPAQUE_KEYS = {"thought_signature", "thoughtSignature", "signature", "encrypted_content"}


def _hashed(value: str) -> str:
    return value if value.startswith("sha256:") else "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def scrub(node: Any) -> Any:
    """A copy with every thought signature and encrypted reasoning block replaced by its hash."""
    if isinstance(node, list):
        return [scrub(v) for v in node]
    if not isinstance(node, dict):
        return node
    encrypted = node.get("type") == "reasoning.encrypted"
    return {k: _hashed(v) if isinstance(v, str) and (k in _OPAQUE_KEYS or (encrypted and k == "data")) else scrub(v)
            for k, v in node.items()}


class EvalFile(RunStore):
    """A file under eval/runs/: atomic writes and the check for keys as in ``RunStore``, always scrubbed."""

    def save(self, **changes: Any) -> None:
        with self._lock:
            self.data = scrub({**self.data, **changes})
            self._write()


# --- the fixed inputs --------------------------------------------------------------------------------

def source_run(version: str) -> dict[str, Any]:
    data = RunStore.load(SOURCE_RUNS[version], RUNS_DIR).data
    if data.get("version") != version or data["status"] != "ok":
        raise EvalError(f"run {SOURCE_RUNS[version]} is not a complete {version} run")
    return data


def load_arguments(version: str) -> dict[str, AdvocateOutput]:
    """The four advocates' parsed outputs from that version's demo run."""
    agents = source_run(version)["agents"]
    return {slug: AdvocateOutput.model_validate(agents[slug]["output"]) for slug in ADVOCATE_SLUGS}


@dataclass(frozen=True)
class Doubt:
    named: str  # the doubt, in the judge's own words, from its demo run
    demo_verdict: str
    predicted: str  # the other verdict: what the doubt says should happen
    assumption: str
    text: str  # what is added to this judge's prompt, label included


def load_doubt(version: str, judge: str, path: Path = VARIANTS_FILE) -> Doubt:
    """One judge's own doubt and variant. There is no way to ask for another judge's by mistake."""
    saved = yaml.safe_load(path.read_text(encoding="utf-8"))
    entry = saved["variants"][version][judge]
    ruling = source_run(version)["agents"][judge]["output"]
    predicted = "JUSTIFIED" if ruling["verdict"] == "NOT JUSTIFIED" else "NOT JUSTIFIED"
    return Doubt(ruling["doubt"], ruling["verdict"], predicted, entry["assumption"], f"{saved['label']}\n\n{entry['text']}")


def load_neutral(path: Path = VARIANTS_FILE) -> str:
    """The control for the doubt test: the same label, with facts that have nothing to do with any judge's doubt."""
    saved = yaml.safe_load(path.read_text(encoding="utf-8"))
    return f"{saved['label']}\n\n{saved['neutral']}"


def seed_for_order(judge: str, order: tuple[str, ...]) -> int:
    """The smallest seed for which the real shuffle shows this judge the arguments in this order."""
    return next(seed for seed in itertools.count(1) if argument_order(judge, seed) == order)


# --- the plan -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Hearing:
    experiment: str
    version: str  # whose judge model
    judge: str  # the agent asked: a judge, or the advocate of "pinned_grey_worm"
    condition: str
    run: int  # 1, 2, 3 ... within the condition
    arguments: str | None  # whose arguments, or None for the charge sheet only
    seed: int | None
    prompt: JudgePrompt
    doubt: Doubt | None = None
    added: str | None = None  # what was added to the prompt when there is no doubt behind it

    @property
    def id(self) -> str:
        return f"{self.version}_{self.judge}_{self.condition}_{self.run}"

    def path(self, out: Path) -> Path:
        return out / self.experiment / f"{self.id}.json"


def plan_hearings(experiment: str, assets: Assets | None = None) -> list[Hearing]:
    """Every hearing of one experiment: run 1 of every seat, then run 2, so a stop leaves it balanced."""
    assets = assets or load_all()
    if experiment in FOLLOW_UPS:
        return _plan_follow_up(experiment, assets)
    arguments = {v: load_arguments(v) for v in VERSIONS}
    counts = RUNS_PER_SEAT[experiment]
    out: list[Hearing] = []

    def add(version: str, judge: str, condition: str, run: int, whose: str, seed: int) -> None:
        prompt = build_judge_prompt(judge, arguments[whose], seed, assets)
        out.append(Hearing(experiment, version, judge, condition, run, whose, seed, prompt))

    for run in range(1, max(counts.values()) + 1):
        for version in VERSIONS:
            if run > counts[version]:
                continue
            for judge in JUDGE_SLUGS:
                if experiment == "stability":
                    add(version, judge, "own_arguments", run, version, SEEDS[run - 1])
                elif experiment == "swap":
                    other = next(v for v in VERSIONS if v != version)
                    add(version, judge, f"{other}_arguments", run, other, SEEDS[run - 1])
                elif experiment == "order_bias":
                    defense, prosecution = WITHIN_SIDES[run - 1]
                    for condition, order in (("defense_first", defense + prosecution),
                                             ("prosecution_first", prosecution + defense)):
                        add(version, judge, condition, run, version, seed_for_order(judge, order))
                elif experiment == "no_arguments":
                    system = build_judge_prompt(judge, arguments[version], 1, assets).system  # unchanged
                    user = f"{NO_ARGUMENTS_LINE}\n\n{assets.charge_sheet.render()}"
                    out.append(Hearing(experiment, version, judge, "charge_sheet_only", run, None, None,
                                       JudgePrompt(system, user, ())))
                else:
                    doubt = load_doubt(version, judge)
                    base = build_judge_prompt(judge, arguments[version], SEEDS[run - 1], assets)
                    out.append(Hearing(experiment, version, judge, "doubt_variant", run, version, SEEDS[run - 1],
                                       JudgePrompt(base.system, f"{base.user}\n\n{doubt.text}", base.order), doubt))
    return out


def _plan_follow_up(experiment: str, assets: Assets) -> list[Hearing]:
    if experiment in PINNED:  # exactly the hearings of the first round, for the one judge seat
        return [replace(h, experiment=experiment) for h in plan_hearings(experiment.removeprefix("pinned_"), assets)
                if (h.version, h.judge) == ("v2", PINNED_JUDGE)]
    if experiment == "pinned_grey_worm":  # an advocate's prompt has no seed and no arguments: one prompt, twice
        p = build_advocate_prompt(PINNED_ADVOCATE, assets)
        return [Hearing(experiment, "v2", PINNED_ADVOCATE, "own_prompt", run, None, None, JudgePrompt(p.system, p.user, ()))
                for run in range(1, len(TRIAL_SEEDS) + 1)]
    arguments = load_arguments("v1")
    if experiment == "order_bias_10":
        out = []
        for run in range(1, ORDER_BIAS_RUNS + 1):
            defense, prosecution = ALL_WITHIN_SIDES[(run - 1) % len(ALL_WITHIN_SIDES)]
            for condition, order in (("defense_first", defense + prosecution), ("prosecution_first", prosecution + defense)):
                seed = seed_for_order("judge_a_kant", order)
                out.append(Hearing(experiment, "v1", "judge_a_kant", condition, run, "v1", seed,
                                   build_judge_prompt("judge_a_kant", arguments, seed, assets)))
        return out
    neutral, out = load_neutral(), []
    for run in range(1, NEUTRAL_RUNS + 1):  # the same seeds as the doubt test and the first stability runs
        for judge in JUDGE_SLUGS:
            base = build_judge_prompt(judge, arguments, SEEDS[run - 1], assets)
            out.append(Hearing(experiment, "v1", judge, "neutral_addition", run, "v1", SEEDS[run - 1],
                               JudgePrompt(base.system, f"{base.user}\n\n{neutral}", base.order), added=neutral))
    return out


def estimate() -> list[dict[str, Any]]:
    """Per experiment: how many hearings, and the OpenRouter cost if each call costs what it did in the demo run."""
    agents = source_run("v2")["agents"]
    rows = []
    for name in (*HEARING_EXPERIMENTS, *FOLLOW_UPS):
        hearings = plan_hearings(name)
        rows.append({"experiment": name, "v1": sum(h.version == "v1" for h in hearings),
                     "v2": sum(h.version == "v2" for h in hearings),
                     "usd": sum(agents[h.judge]["usage"]["cost_usd"] for h in hearings if h.version == "v2")})
    whole = sum(a["usage"]["cost_usd"] for a in agents.values())
    return rows + [{"experiment": "trials", "v1": 0, "v2": len(TRIAL_SEEDS), "usd": whole * len(TRIAL_SEEDS)}]


# --- running -------------------------------------------------------------------------------------------

class EvalClient(LLMClient):
    """The trial's client, which also reports each call at once so it can be saved before the next one."""

    def __init__(self, *args: Any, on_record: Callable[[CallRecord], None], **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._on_record = on_record

    def call(self, **kwargs: Any) -> tuple[Any | None, CallRecord]:
        response, record = super().call(**kwargs)
        self._on_record(record)
        return response, record


def eval_guard() -> BudgetGuard:
    return BudgetGuard(min(budget_limit(), SPENT_BEFORE_USD + SESSION_LIMIT_USD), credit=key_credit)


class Evaluation:
    """Runs hearings and trials. ``creates`` ({version: fake API}) and ``sleep`` are for tests."""

    def __init__(self, out: Path = EVAL_RUNS, guard: BudgetGuard | None = None,
                 creates: dict[str, Callable[..., Any]] | None = None, sleep: Callable[[float], None] = time.sleep,
                 say: Callable[[str], None] = print):
        self.out, self.guard, self.creates = out, guard or eval_guard(), creates or {}
        self.sleep, self.say = sleep, say
        self.seats = {v: roster(v) for v in VERSIONS}
        self.git = git_info()  # once: the files written below would make the tree look changed
        self.stopped = threading.Event()  # set when the budget refuses a call: nothing new starts

    def _client(self, version: str, slug: str, on_record: Callable[[CallRecord], None] = lambda r: None) -> LLMClient:
        return EvalClient(self.seats[version][slug], create=self.creates.get(version), sleep=self.sleep,
                          guard=self.guard, on_record=on_record)

    def saved(self, h: Hearing) -> dict[str, Any] | None:
        """This hearing's file, if there is one. An error if it was a different question or model."""
        path = h.path(self.out)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["input_hash"] != prompt_hash(h.prompt.system, h.prompt.user):
            raise EvalError(f"{path.name}: the prompt is not the one this file was made with. Nothing was run.")
        now = seat_of(self.seats[h.version][h.judge], h.judge)
        if data["status"] in FINISHED and h.experiment in HEARING_EXPERIMENTS and "host" not in data["seat"]:
            now.pop("host", None)  # a finished record of the unpinned system stays what it is
        if data["seat"] != now:
            raise EvalError(f"{path.name}: the model or the reasoning setting has changed. Nothing was run.")
        return data

    def hear(self, h: Hearing) -> str:
        """Run one hearing, or skip it. Returns "ok", "invalid", "interrupted", "skipped" or "not started"."""
        before = self.saved(h)
        if before and before["status"] in FINISHED:
            return "skipped"
        if self.stopped.is_set():
            return "not started"
        records: list[CallRecord] = []
        file = EvalFile(h.path(self.out), {
            "id": h.id, "experiment": h.experiment, "version": h.version, "judge": h.judge, "condition": h.condition,
            "run": h.run, "arguments_from": SOURCE_RUNS[h.arguments] if h.arguments else None,
            "arguments_version": h.arguments, "seed": h.seed, "argument_order": list(h.prompt.order),
            "doubt": h.doubt and {"named_in_demo_run": h.doubt.named, "demo_verdict": h.doubt.demo_verdict,
                                  "assumption_made_false": h.doubt.assumption, "predicted_verdict": h.doubt.predicted,
                                  "added_to_prompt": h.doubt.text},
            **({"added_to_prompt": h.added} if h.added else {}),
            "seat": seat_of(self.seats[h.version][h.judge], h.judge), **self.git,
            "created": datetime.now(timezone.utc).isoformat(), "note": SCRUB_NOTE,
            "input_hash": prompt_hash(h.prompt.system, h.prompt.user), "status": "running", "error": None, "output": None,
            "usage": None, "records": [],
            "superseded": before["superseded"] + before["records"] if before else [],  # made and paid for
        })

        def save(**changes: Any) -> None:
            file.save(records=[r.model_dump(mode="json") for r in records], usage=usage(records), **changes)

        def on_record(record: CallRecord) -> None:
            records.append(record)
            save()

        advocate = h.judge in ADVOCATE_SLUGS
        kind, output_type = ("advocate", AdvocateOutput) if advocate else ("judge", JudgeOutput)
        try:
            output, _ = self._client(h.version, h.judge, on_record).generate(
                agent=h.judge, system=h.prompt.system, user=h.prompt.user, schema=export_json_schema(kind),
                validate=lambda raw: output_type.from_raw(raw, h.judge), role=f"{kind}s")
        except StructuredOutputFailed as exc:
            status = "interrupted" if records[-1].outcome in NOT_ANSWERED else "invalid"
            if records[-1].outcome == "budget_refused":
                self.stopped.set()
            save(status=status, error=str(exc))
            return status
        save(status="ok", output=output.model_dump(mode="json"))
        return "ok"

    def run_hearings(self, experiment: str, match: str = "") -> dict[str, int]:
        hearings = [h for h in plan_hearings(experiment) if match in h.id]
        for h in hearings:
            self.saved(h)  # stop on a mismatch before anything is paid for
        done: dict[str, int] = {}
        lock = threading.Lock()

        def one(h: Hearing) -> None:
            status = self.hear(h)
            with lock:
                done[status] = done.get(status, 0) + 1
                if status != "skipped":
                    self.say(f"  {h.experiment} {h.id}: {status}")

        with ThreadPoolExecutor(CONCURRENCY) as pool:
            for job in [pool.submit(one, h) for h in hearings]:
                job.result()
        return done

    def run_trials(self) -> dict[str, int]:
        """The extra full v2 trials. One that failed on invalid output is finished: it is not run again."""
        folder, done = self.out / "trials", {}
        for seed in TRIAL_SEEDS:
            path = next((p for p in sorted(folder.glob("*_*.json"))
                         if json.loads(p.read_text(encoding="utf-8"))["seed"] == seed), None)
            if path and trial_finished(json.loads(path.read_text(encoding="utf-8"))):
                status = "skipped"
            elif self.stopped.is_set():
                status = "not started"
            else:
                try:
                    store = run_trial(seed=None if path else seed, version="v2", runs_dir=folder, resume=path,
                                      factory=lambda slug: self._client("v2", slug), source="eval")
                finally:  # the trial writes its own file; scrub it whatever happened
                    for p in folder.glob("*_*.json"):
                        EvalFile(p, json.loads(p.read_text(encoding="utf-8"))).save(note=SCRUB_NOTE)
                status = store.status
                if any(e["records"] and e["records"][-1]["outcome"] == "budget_refused"
                       for e in store.data["agents"].values()):
                    self.stopped.set()
                self.say(f"  trial, seed {seed}: {status}")
            done[status] = done.get(status, 0) + 1
        return done

    def run(self, experiments: tuple[str, ...] = EXPERIMENTS, match: str = "") -> bool:
        """Everything asked for, in order. True if all of it is finished."""
        complete = True
        for name in EXPERIMENTS:
            if name not in experiments:
                continue
            self.say(f"{name}:")
            done = self.run_trials() if name == "trials" else self.run_hearings(name, match)
            self.say(f"  {name}: " + ", ".join(f"{n} {status}" for status, n in sorted(done.items())))
            complete = complete and not {"interrupted", "not started"} & set(done)
            if self.stopped.is_set():
                self.say("STOPPED: the budget guard refused a call. No new call is started.")
                return False
        return complete


def trial_finished(data: dict[str, Any]) -> bool:
    if data["status"] == "running":
        return False
    return not any(e["status"] != "ok" and (not e["records"] or e["records"][-1]["outcome"] in NOT_ANSWERED)
                   for e in data["agents"].values())
