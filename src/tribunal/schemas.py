"""Pydantic v2 models for agent output (CLAUDE.md, "Required output formats").

``AdvocateBody`` / ``JudgeBody`` are what the model writes (and what we export as
JSON Schema). ``AdvocateOutput`` / ``JudgeOutput`` add ``agent``, which our code
sets, so a saved output says who wrote it. A model can never claim an identity.
There is deliberately nothing here that combines or counts verdicts (rule 3).
"""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    WithJsonSchema,
    model_validator,
)

from tribunal import validators as v
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, load_all


class Verdict(str, Enum):
    """Exactly two verdicts. Matching is by exact value: no case or whitespace fixing."""

    JUSTIFIED = "JUSTIFIED"
    NOT_JUSTIFIED = "NOT JUSTIFIED"


Text = Annotated[StrictStr, AfterValidator(v.clean_text)]
Sentence = Annotated[
    Text,
    AfterValidator(v.check_one_sentence),
    Field(description="Exactly one sentence."),
]
Closing = Annotated[
    Text,
    AfterValidator(v.check_closing),
    Field(description=f"At most {v.MAX_CLOSING_WORDS} words (words are split on whitespace)."),
]
EvidenceTag = Annotated[
    StrictStr,
    AfterValidator(v.check_tag),
    WithJsonSchema({"type": "string", "enum": list(v.allowed_tags())}),
]
Evidence = Annotated[
    list[EvidenceTag],
    AfterValidator(v.check_evidence),
    Field(description="Evidence tags. Must include at least one agreed fact (F1-F8)."),
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _expected_agent(slug: str) -> tuple[str, str, str]:
    """(name, role, side) for a slug, from the loaded assets."""
    assets = load_all()
    if slug in assets.advocates:
        a = assets.advocates[slug]
        return a.name, "advocate", a.side
    if slug in assets.judges:
        return assets.judges[slug].name, "judge", "Neutral"
    raise ValueError(f"unknown agent slug {slug!r}")


class AgentInfo(_Strict):
    """Who wrote an output. Set by our code from the loaded assets."""

    slug: StrictStr
    name: StrictStr
    role: Literal["advocate", "judge"]
    side: Literal["Defense", "Prosecution", "Neutral"]

    @classmethod
    def for_slug(cls, slug: str) -> Self:
        name, role, side = _expected_agent(slug)
        return cls(slug=slug, name=name, role=role, side=side)  # type: ignore[arg-type]

    @model_validator(mode="after")
    def _matches_assets(self) -> Self:
        slugs = ADVOCATE_SLUGS if self.role == "advocate" else JUDGE_SLUGS
        if self.slug not in slugs:
            raise ValueError(f"{self.slug!r} is not a {self.role}")
        if (self.name, self.role, self.side) != _expected_agent(self.slug):
            raise ValueError("name, role or side does not match the loaded assets")
        return self


class ArgumentPoint(_Strict):
    claim: Text
    evidence: Evidence


class Reason(_Strict):
    reason: Text
    evidence: Evidence


class Exchange(_Strict):
    """A point and the answer to it (used for counterpoints and objections)."""

    statement: Text
    response: Text


class AdvocateBody(_Strict):
    position: Sentence
    arguments: Annotated[
        list[ArgumentPoint],
        Field(min_length=3, max_length=3, description="Exactly 3 argument points."),
    ]
    strongest_counterpoint: Exchange
    doubt: Text
    closing: Closing


class JudgeBody(_Strict):
    verdict: Verdict
    main_principle: Text
    reasons: Annotated[list[Reason], Field(min_length=2, description="At least 2 reasons.")]
    strongest_objection: Exchange
    doubt: Text


class AdvocateOutput(AdvocateBody):
    agent: AgentInfo

    @model_validator(mode="after")
    def _is_an_advocate(self) -> Self:
        if self.agent.role != "advocate":
            raise ValueError("agent must be an advocate")
        return self

    @classmethod
    def from_raw(cls, raw: dict[str, Any], slug: str) -> Self:
        """Validate what the model wrote (no ``agent`` allowed), then attach the agent."""
        body = AdvocateBody.model_validate(raw)
        return cls(**body.model_dump(), agent=AgentInfo.for_slug(slug))


class JudgeOutput(JudgeBody):
    agent: AgentInfo

    @model_validator(mode="after")
    def _is_a_judge(self) -> Self:
        if self.agent.role != "judge":
            raise ValueError("agent must be a judge")
        return self

    @classmethod
    def from_raw(cls, raw: dict[str, Any], slug: str) -> Self:
        body = JudgeBody.model_validate(raw)
        return cls(**body.model_dump(), agent=AgentInfo.for_slug(slug))


# --- JSON Schema export, for structured output (Session 3) -----------------------

_SCHEMA_MODELS: dict[str, type[BaseModel]] = {
    "advocate": AdvocateBody,
    "judge": JudgeBody,
}


def export_json_schema(role: Literal["advocate", "judge"]) -> dict[str, Any]:
    """JSON Schema of what the *model* writes for this role.

    It is the body only: ``agent`` is set by our code, so the model is never asked
    for it. Allowed evidence tags and verdicts are listed as enums, and the F-IDs
    come from the loaded charge sheet.
    """
    if role not in _SCHEMA_MODELS:
        raise ValueError(f"role must be 'advocate' or 'judge', not {role!r}")
    return _SCHEMA_MODELS[role].model_json_schema()


def export_all_schemas() -> dict[str, dict[str, Any]]:
    return {role: export_json_schema(role) for role in _SCHEMA_MODELS}  # type: ignore[arg-type]
