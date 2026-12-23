"""Build the prompts sent to agents. No LLM calls here.

An advocate's prompt contains only: the shared charge sheet, its OWN profile, the
evidence rules and tags, and the advocate output format (CLAUDE.md rule 1). Asset
text is inserted verbatim; the wording written here is only framing.
"""
from __future__ import annotations

from dataclasses import dataclass

from tribunal.assets import ADVOCATE_SLUGS, Advocate, Assets, load_all
from tribunal.validators import SPECIAL_TAGS, fact_ids

FRAMING = (
    "You are an advocate in the Tribunal, a structured moral and political trial "
    "exercise about one fictional case: the killing of Daenerys Targaryen by Jon Snow "
    "in the HBO series Game of Thrones. Argue your side as your profile describes. "
    "You are an AI taking this role in the exercise; you are not the real character "
    "speaking outside it, so never claim to be, and never step out of the exercise to "
    "say so. You argue; you do not decide. The verdict belongs to the judges, and you "
    "must not announce one as decided."
)

AFTER_KILLING_NOTE = (
    "Events after the killing are background in your profile only. They are never evidence."
)

TAG_HELP = {
    "SERIES": "an event in the HBO series, up to and including S8E6, that is not in the agreed facts",
    "PREDICTION": "a guess about the future",
    "WHAT_IF": "an alternative Jon could have tried",
}

OUTPUT_INSTRUCTIONS = (
    "Reply with one JSON object that follows the provided schema, and nothing else. "
    "Its fields are: position (one sentence), arguments (exactly 3 points, each with "
    "claim and evidence), strongest_counterpoint (statement and response), doubt, and "
    "closing (120 words or fewer). Each argument point's evidence is a list of tags "
    "and must include at least one agreed fact (F1 to F8). Use the tags exactly as "
    "written."
)

TASK_LINE = "Here is the charge sheet. Write your argument now."


@dataclass(frozen=True)
class Prompt:
    system: str
    user: str


def resolve_advocate(slug_or_name: str, assets: Assets | None = None) -> Advocate:
    """Find an advocate by slug ("tyrion") or display name ("Tyrion Lannister")."""
    assets = assets or load_all()
    key = slug_or_name.strip().lower()
    for slug, adv in assets.advocates.items():
        if key in (slug.lower(), adv.name.lower()):
            return adv
    raise ValueError(f"unknown advocate {slug_or_name!r}; known: {', '.join(ADVOCATE_SLUGS)}")


def _profile_text(adv: Advocate) -> str:
    lines = [f"YOUR PROFILE: {adv.name}", adv.subtitle]
    lines += [f"{label}: {text}" for label, text in adv.fields.items()]
    return "\n".join(lines)


def _tags_text() -> str:
    facts = fact_ids()
    lines = [
        "EVIDENCE TAGS",
        f"{facts[0]} to {facts[-1]}: an agreed fact from the charge sheet. "
        "Cite it by its ID.",
    ]
    lines += [f"{tag}: {TAG_HELP[tag]}" for tag in SPECIAL_TAGS]
    lines.append(
        "Every prediction and every \"what if\" must be labelled as one, in your text and "
        "with its tag. Each of your 3 argument points must cite at least one agreed fact."
    )
    return "\n".join(lines)


def build_advocate_prompt(slug_or_name: str, assets: Assets | None = None) -> Prompt:
    assets = assets or load_all()
    adv = resolve_advocate(slug_or_name, assets)
    cs = assets.charge_sheet
    rules = [f"{rid}. {text}" for rid, text in cs.rules.items()]
    fmt = assets.advocate_format
    assert fmt is not None
    system = "\n\n".join([
        FRAMING,
        _profile_text(adv),
        AFTER_KILLING_NOTE,
        "RULES FOR USING EVIDENCE\n" + "\n".join(rules) + f"\nNot allowed as evidence: {cs.not_allowed}",
        _tags_text(),
        "REQUIRED OUTPUT\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(fmt.items, 1)),
        OUTPUT_INSTRUCTIONS,
    ])
    user = f"{TASK_LINE}\n\n{cs.render()}"
    return Prompt(system=system, user=user)
