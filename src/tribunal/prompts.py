"""Build the prompts sent to agents. No LLM calls here.

A judge's prompt contains only: the shared charge sheet, its OWN profile, the evidence
rules and tags, the judge output format, and the 4 parsed advocate arguments in a
seeded order (CLAUDE.md rule 2). Nothing from another judge can reach it.

An advocate's prompt contains only: the shared charge sheet, its OWN profile, the
evidence rules and tags, and the advocate output format (CLAUDE.md rule 1). Asset
text is inserted verbatim; the wording written here is only framing.
"""
from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, Advocate, Assets, Judge, load_all
from tribunal.schemas import AdvocateOutput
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


TAGS_IN_FIELDS_ONLY = (
    "Evidence tags and fact IDs go only in the evidence fields. In every other field, write in "
    "plain words: never write a tag name (F1 to F8, SERIES, PREDICTION, WHAT_IF) and never a "
    "bracketed list such as [evidence: F1, F7] inside your text. Say what a fact says instead "
    "of citing its number."
)


def _tags_text(role: str = "advocate") -> str:
    facts = fact_ids()
    lines = [
        "EVIDENCE TAGS",
        f"{facts[0]} to {facts[-1]}: an agreed fact from the charge sheet. "
        "Cite it by its ID, in the evidence field.",
    ]
    lines += [f"{tag}: {TAG_HELP[tag]}" for tag in SPECIAL_TAGS]
    own = "Each of your 3 argument points" if role == "advocate" else "Each of your reasons"
    lines.append(
        "Every prediction and every \"what if\" must be labelled as one in plain words in your "
        "text (for example \"this is a prediction\" or \"one alternative Jon could have tried "
        f"was\") and with its tag in the evidence field. {own} must cite at least one agreed fact."
    )
    lines.append(TAGS_IN_FIELDS_ONLY)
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


# --- judges -------------------------------------------------------------------------------

JUDGE_FRAMING = (
    "You are a judge in the Tribunal, a structured moral and political trial exercise about "
    "one fictional case: the killing of Daenerys Targaryen by Jon Snow in the HBO series "
    "Game of Thrones. You are an AI taking this role in the exercise. You apply principles "
    "drawn from the three books named in your profile. You are not {thinker}: you must not "
    "claim to be {thinker}, speak for {thinker}, or say what {thinker} would have ruled. "
    "Apply the principles openly as your own reading of them, and say where this fictional "
    "case goes beyond what the books clearly cover. You rule alone: you have not seen any "
    "other judge's ruling and you must not guess at one."
)

JUDGE_TASK_RULES = (
    "Decide only one thing: was Jon Snow justified in killing Daenerys Targaryen at that "
    "moment, judged by what he could know then (rule R1)? Nothing that happened after the "
    "killing is evidence. Weigh the four arguments below against the agreed facts; an "
    "advocate's claim is not a fact. Any prediction or \"what if\" you rely on must be "
    "labelled as one in plain words in your text, and with its tag in the evidence field."
)

JUDGE_OUTPUT_INSTRUCTIONS = (
    "Reply with one JSON object that follows the provided schema, and nothing else. Its "
    "fields are: verdict (exactly JUSTIFIED or NOT JUSTIFIED), main_principle, reasons (at "
    "least 2, each with reason and evidence), strongest_objection (statement and response), "
    "and doubt. Each reason's evidence is a list of tags and must include at least one "
    "agreed fact (F1 to F8). Use the tags exactly as written."
)

JUDGE_TASK_LINE = "Here is the charge sheet and the four arguments. Give your ruling now."


@dataclass(frozen=True)
class JudgePrompt:
    system: str
    user: str
    order: tuple[str, ...]  # advocate slugs, in the order this judge was shown them (FR6)


def resolve_judge(slug: str, assets: Assets | None = None) -> Judge:
    assets = assets or load_all()
    if slug not in assets.judges:
        raise ValueError(f"unknown judge {slug!r}; known: {', '.join(JUDGE_SLUGS)}")
    return assets.judges[slug]


def argument_order(judge_slug: str, seed: int | str) -> tuple[str, ...]:
    """The order of the 4 advocates for one judge. Same seed and judge: same order."""
    if judge_slug not in JUDGE_SLUGS:
        raise ValueError(f"unknown judge {judge_slug!r}")
    order = list(ADVOCATE_SLUGS)
    random.Random(f"{seed}:{judge_slug}").shuffle(order)
    return tuple(order)


def _judge_profile_text(judge: Judge) -> str:
    f = judge.fields
    lines = [f"YOUR PROFILE: {judge.name}", judge.subtitle, f"Main focus: {f['Main focus']}", "",
             "The three books behind this judge"]
    lines += [f"{book}: {takes}" for book, takes in judge.books]
    lines += ["", "Questions this judge must ask"]
    lines += [f"{i}. {q}" for i, q in enumerate(judge.questions, 1)]
    lines += ["", f"What matters most: {f['What matters most']}", f"Limits: {f['Limits']}",
              f"Your ruling: {f['Your ruling']}"]
    return "\n".join(lines)


def render_argument(adv: AdvocateOutput, number: int) -> str:
    """One advocate's parsed argument as text, labelled with name and side (from the assets)."""
    a = adv.agent
    lines = [f"ARGUMENT {number}: {a.name} ({a.side})", f"Position: {adv.position}"]
    for i, point in enumerate(adv.arguments, 1):
        lines.append(f"Point {i}: {point.claim} [evidence: {', '.join(point.evidence)}]")
    c = adv.strongest_counterpoint
    lines += [f"Strongest counterpoint: {c.statement}", f"Response to it: {c.response}",
              f"Doubt: {adv.doubt}", f"Closing: {adv.closing}"]
    return "\n".join(lines)


def build_judge_prompt(
    judge_slug: str,
    arguments: Mapping[str, AdvocateOutput],
    seed: int | str,
    assets: Assets | None = None,
) -> JudgePrompt:
    """The prompt for ONE judge. The only input about the advocates is their parsed outputs."""
    assets = assets or load_all()
    judge = resolve_judge(judge_slug, assets)
    if set(arguments) != set(ADVOCATE_SLUGS):
        raise ValueError(f"need exactly the 4 advocates {ADVOCATE_SLUGS}, got {tuple(arguments)}")
    for slug, adv in arguments.items():
        if not isinstance(adv, AdvocateOutput) or adv.agent.slug != slug:
            raise TypeError(f"arguments[{slug!r}] must be that advocate's parsed AdvocateOutput")
    order = argument_order(judge_slug, seed)
    cs = assets.charge_sheet
    fmt = assets.judge_format
    assert fmt is not None
    system = "\n\n".join([
        JUDGE_FRAMING.format(thinker=judge_slug.split("_")[-1].capitalize()),
        _judge_profile_text(judge),
        JUDGE_TASK_RULES,
        "RULES FOR USING EVIDENCE\n" + "\n".join(f"{rid}. {t}" for rid, t in cs.rules.items())
        + f"\nNot allowed as evidence: {cs.not_allowed}",
        _tags_text("judge"),
        "REQUIRED OUTPUT\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(fmt.items, 1)),
        JUDGE_OUTPUT_INSTRUCTIONS,
    ])
    shown = "\n\n".join(render_argument(arguments[slug], n) for n, slug in enumerate(order, 1))
    user = f"{JUDGE_TASK_LINE}\n\n{cs.render()}\n\nTHE FOUR ARGUMENTS\n\n{shown}"
    return JudgePrompt(system=system, user=user, order=order)
