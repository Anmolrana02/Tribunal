"""Run advocates. Plain functions: no LangGraph yet (Session 5).

Each advocate gets only its own prompt (charge sheet + own profile + rules + format).
The functions below take no argument through which another advocate's output could
arrive (CLAUDE.md rule 1, FR2).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from tribunal.assets import ADVOCATE_SLUGS, Assets, load_all
from tribunal.llm import CallRecord, LLMClient, StructuredOutputFailed
from tribunal.prompts import build_advocate_prompt, resolve_advocate
from tribunal.schemas import AdvocateOutput, export_json_schema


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
