"""Run advocates and judges. Plain functions: no LangGraph yet (Session 5).

Each advocate gets only its own prompt (charge sheet + own profile + rules + format).
The functions below take no argument through which another advocate's output could
arrive (CLAUDE.md rule 1, FR2).

A judge gets only the 4 parsed advocate outputs, its own seed-derived order and its own
profile. ``run_judge`` and ``run_judges`` have no parameter that could carry another
judge's ruling, and no result here counts or combines rulings (rule 3, FR10).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, Assets, load_all
from tribunal.llm import CallRecord, LLMClient, StructuredOutputFailed
from tribunal.prompts import build_advocate_prompt, build_judge_prompt, resolve_advocate, resolve_judge
from tribunal.schemas import AdvocateOutput, JudgeOutput, export_json_schema


class AdvocateFailed(StructuredOutputFailed):
    """An advocate gave no valid argument. ``records`` has every call; ``slug`` says whose.

    When raised by ``run_advocates``, ``completed`` holds the advocates that had
    already succeeded, so nothing is lost when the failure is saved.
    """

    def __init__(self, message: str, records: list[CallRecord], slug: str):
        super().__init__(message, records)
        self.slug = slug
        self.completed: dict[str, AdvocateResult] = {}


@dataclass
class AdvocateResult:
    output: AdvocateOutput
    records: list[CallRecord] = field(default_factory=list)

    @property
    def retries(self) -> int:
        return len(self.records) - 1


def run_advocate(slug_or_name: str, client: LLMClient, assets: Assets | None = None) -> AdvocateResult:
    assets = assets or load_all()
    slug = resolve_advocate(slug_or_name, assets).slug
    prompt = build_advocate_prompt(slug, assets)
    try:
        output, records = client.generate(
            agent=slug,
            system=prompt.system,
            user=prompt.user,
            schema=export_json_schema("advocate"),
            validate=lambda raw: AdvocateOutput.from_raw(raw, slug),
            role="advocates",
        )
    except StructuredOutputFailed as exc:
        raise AdvocateFailed(str(exc), exc.records, slug) from exc
    return AdvocateResult(output=output, records=records)  # type: ignore[arg-type]


def run_advocates(client: LLMClient, assets: Assets | None = None) -> dict[str, AdvocateResult]:
    """All four advocates, one after another, each fully separate from the others."""
    assets = assets or load_all()
    results: dict[str, AdvocateResult] = {}
    for slug in ADVOCATE_SLUGS:
        try:
            results[slug] = run_advocate(slug, client, assets)
        except AdvocateFailed as exc:
            exc.completed = results
            raise
    return results


# --- judges -------------------------------------------------------------------------------

class JudgeFailed(StructuredOutputFailed):
    """A judge gave no valid ruling. ``records`` has every call; ``slug`` says whose.

    When raised by ``run_judges``, ``completed`` holds the judges that had already
    succeeded, so nothing is lost when the failure is saved. ``order`` is the argument
    order this judge was shown.
    """

    def __init__(self, message: str, records: list[CallRecord], slug: str, order: tuple[str, ...] = ()):
        super().__init__(message, records)
        self.slug = slug
        self.order = order
        self.completed: dict[str, JudgeResult] = {}


@dataclass
class JudgeResult:
    output: JudgeOutput
    records: list[CallRecord]
    order: tuple[str, ...]  # advocate slugs in the order this judge was shown them (FR6)

    @property
    def retries(self) -> int:
        return len(self.records) - 1


def run_judge(
    judge_slug: str,
    arguments: Mapping[str, AdvocateOutput],
    client: LLMClient,
    seed: int | str,
    assets: Assets | None = None,
) -> JudgeResult:
    """One judge. Its only input about the case is the 4 parsed arguments (and the seed)."""
    assets = assets or load_all()
    slug = resolve_judge(judge_slug, assets).slug
    prompt = build_judge_prompt(slug, arguments, seed, assets)
    try:
        output, records = client.generate(
            agent=slug,
            system=prompt.system,
            user=prompt.user,
            schema=export_json_schema("judge"),
            validate=lambda raw: JudgeOutput.from_raw(raw, slug),
            role="judges",
        )
    except StructuredOutputFailed as exc:
        raise JudgeFailed(str(exc), exc.records, slug, prompt.order) from exc
    return JudgeResult(output=output, records=records, order=prompt.order)  # type: ignore[arg-type]


def run_judges(
    arguments: Mapping[str, AdvocateOutput],
    client: LLMClient,
    seed: int | str,
    assets: Assets | None = None,
) -> dict[str, JudgeResult]:
    """All three judges, one after another, each fully separate from the others.

    Each call gets the same arguments and its own order; no result is passed to the next judge.
    """
    assets = assets or load_all()
    results: dict[str, JudgeResult] = {}
    for slug in JUDGE_SLUGS:
        try:
            results[slug] = run_judge(slug, arguments, client, seed, assets)
        except JudgeFailed as exc:
            exc.completed = results
            raise
    return results
