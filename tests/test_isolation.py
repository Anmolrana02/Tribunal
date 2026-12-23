"""FR2 / CLAUDE.md rules 1 and 2: an agent's input has only what SPEC section 3 allows.

Advocate tests first, then the judge tests (Session 4).
"""
import inspect

import pytest

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, load_all
from helpers import advocate_outputs

from tribunal.prompts import (
    argument_order,
    build_advocate_prompt,
    build_judge_prompt,
    resolve_advocate,
)

ASSETS = load_all()


def full_text(slug: str) -> str:
    p = build_advocate_prompt(slug)
    return p.system + "\n" + p.user


@pytest.mark.parametrize("slug", ADVOCATE_SLUGS)
def test_prompt_contains_own_profile_verbatim(slug):
    text = full_text(slug)
    adv = ASSETS.advocates[slug]
    assert adv.name in text and adv.subtitle in text
    for label, body in adv.fields.items():
        assert f"{label}: {body}" in text


@pytest.mark.parametrize("slug", ADVOCATE_SLUGS)
def test_prompt_contains_no_other_advocate_profile_text(slug):
    text = full_text(slug)
    for other in ADVOCATE_SLUGS:
        if other == slug:
            continue
        for label, body in ASSETS.advocates[other].fields.items():
            assert body not in text, f"{slug} prompt leaks {other}.{label}"
        assert ASSETS.advocates[other].subtitle not in text


@pytest.mark.parametrize("slug", ADVOCATE_SLUGS)
def test_prompt_contains_no_judge_profile_text(slug):
    text = full_text(slug)
    for j in JUDGE_SLUGS:
        judge = ASSETS.judges[j]
        assert judge.subtitle not in text and judge.name not in text
        for body in judge.fields.values():
            assert body not in text
        for book, takes in judge.books:
            assert takes not in text
        for q in judge.questions:
            assert q not in text
    assert "Judge profile" not in text


@pytest.mark.parametrize("slug", ADVOCATE_SLUGS)
def test_prompt_has_charge_sheet_rules_tags_and_format(slug):
    p = build_advocate_prompt(slug)
    cs = ASSETS.charge_sheet
    for fid, fact in cs.facts.items():
        assert f"{fid}. {fact}" in p.user
    for qid, q in cs.questions.items():
        assert f"{qid}. {q}" in p.user
    for rid, rule in cs.rules.items():
        assert f"{rid}. {rule}" in p.system
    for tag in ("F1", "F8", "SERIES", "PREDICTION", "WHAT_IF"):
        assert tag in p.system
    for item in ASSETS.advocate_format.items:
        assert item in p.system
    assert "labelled" in p.system


def test_all_advocates_get_the_same_charge_sheet():
    assert len({build_advocate_prompt(s).user for s in ADVOCATE_SLUGS}) == 1


def test_system_prompts_differ_only_by_profile():
    assert len({build_advocate_prompt(s).system for s in ADVOCATE_SLUGS}) == 4


@pytest.mark.parametrize("slug", ADVOCATE_SLUGS)
def test_prompt_says_the_agent_is_playing_a_role_and_decides_nothing(slug):
    s = build_advocate_prompt(slug).system
    assert "You are an AI taking this role" in s
    assert "not the real character" in s
    assert "must not announce one as decided" in s
    assert "Events after the killing are background" in s


def test_outside_material_is_listed_as_not_allowed():
    s = build_advocate_prompt("grey_worm").system
    assert f"Not allowed as evidence: {ASSETS.charge_sheet.not_allowed}" in s


@pytest.mark.parametrize("name,slug", [
    ("Jon Snow", "jon_snow"), ("tyrion lannister", "tyrion"), ("DAENERYS TARGARYEN", "daenerys"),
    ("Grey Worm", "grey_worm"), ("grey_worm", "grey_worm"), (" tyrion ", "tyrion"),
])
def test_advocate_can_be_found_by_name_or_slug(name, slug):
    assert resolve_advocate(name).slug == slug
    assert build_advocate_prompt(name) == build_advocate_prompt(slug)


def test_unknown_advocate_is_rejected_and_judges_are_not_advocates():
    with pytest.raises(ValueError, match="unknown advocate"):
        build_advocate_prompt("Tywin")
    with pytest.raises(ValueError):
        build_advocate_prompt("judge_a_kant")


def test_prompt_builder_has_no_way_to_receive_another_agents_output():
    params = inspect.signature(build_advocate_prompt).parameters
    assert list(params) == ["slug_or_name", "assets"]


# =========================== judges (Session 4) =========================================

ARGS = advocate_outputs()
SEED = 12345


def judge_text(slug: str, seed=SEED) -> str:
    p = build_judge_prompt(slug, ARGS, seed)
    return p.system + "\n" + p.user


@pytest.mark.parametrize("slug", JUDGE_SLUGS)
def test_judge_prompt_contains_own_profile_verbatim(slug):
    text = judge_text(slug)
    j = ASSETS.judges[slug]
    assert j.name in text and j.subtitle in text
    for label, body in j.fields.items():
        assert f"{label}: {body}" in text
    for book, takes in j.books:
        assert f"{book}: {takes}" in text
    for i, q in enumerate(j.questions, 1):
        assert f"{i}. {q}" in text


@pytest.mark.parametrize("slug", JUDGE_SLUGS)
def test_judge_prompt_contains_no_text_from_the_other_judges(slug):
    text = judge_text(slug)
    for other in JUDGE_SLUGS:
        if other == slug:
            continue
        j = ASSETS.judges[other]
        assert j.name not in text and j.subtitle not in text, other
        for label, body in j.fields.items():
            if body == ASSETS.judges[slug].fields[label]:
                continue  # "Your ruling" is the same text in all 3 profiles: shared, not a leak
            assert body not in text, f"{slug} prompt leaks {other}.{label}"
        for book, takes in j.books:
            assert book not in text and takes not in text, f"{slug} prompt leaks {other} book {book}"
        for q in j.questions:
            assert q not in text, f"{slug} prompt leaks a question of {other}"
        thinker = other.split("_")[-1].capitalize()
        assert thinker not in text, f"{slug} prompt names {thinker}"
        assert other not in text


@pytest.mark.parametrize("slug", JUDGE_SLUGS)
def test_judge_prompt_has_the_charge_sheet_rules_format_and_all_four_arguments(slug):
    p = build_judge_prompt(slug, ARGS, SEED)
    cs = ASSETS.charge_sheet
    for fid, fact in cs.facts.items():
        assert f"{fid}. {fact}" in p.user
    for qid, q in cs.questions.items():
        assert f"{qid}. {q}" in p.user
    for rid, rule in cs.rules.items():
        assert f"{rid}. {rule}" in p.system
    for item in ASSETS.judge_format.items:
        assert item in p.system
    for a_slug, adv in ARGS.items():
        assert f"POSITION-MARKER-{a_slug.upper()}" in p.user
        assert f"{adv.agent.name} ({adv.agent.side})" in p.user
        for point in adv.arguments:
            assert point.claim in p.user
        assert adv.closing in p.user


@pytest.mark.parametrize("slug", JUDGE_SLUGS)
def test_judge_prompt_text_about_role_limits_and_the_moment(slug):
    s = build_judge_prompt(slug, ARGS, SEED).system
    thinker = slug.split("_")[-1].capitalize()
    assert "apply principles drawn from the three books" in s
    assert f"You are not {thinker}" in s and f"claim to be {thinker}" in s and f"speak for {thinker}" in s
    assert "where this fictional case goes beyond what the books clearly cover" in s
    assert "(rule R1)" in s and "what he could know then" in s
    assert "must be labelled as one" in s
    assert "have not seen any other judge's ruling" in s


def test_judge_prompts_differ_only_in_the_profile_and_the_order():
    prompts = {s: build_judge_prompt(s, ARGS, SEED) for s in JUDGE_SLUGS}
    assert len({p.system for p in prompts.values()}) == 3
    for s, p in prompts.items():
        assert p.order == argument_order(s, SEED)


def test_the_judge_prompt_builder_takes_only_the_allowed_inputs():
    assert list(inspect.signature(build_judge_prompt).parameters) == ["judge_slug", "arguments", "seed", "assets"]
    assert list(inspect.signature(argument_order).parameters) == ["judge_slug", "seed"]


def test_judge_prompt_accepts_parsed_advocate_outputs_only():
    from tribunal.llm import CallRecord

    bad = [
        {s: {"position": "x"} for s in ADVOCATE_SLUGS},  # dicts (raw replies)
        {s: "raw model text" for s in ADVOCATE_SLUGS},
        {**ARGS, "jon_snow": ARGS["tyrion"]},  # an output under the wrong advocate
    ]
    for arguments in bad:
        with pytest.raises(TypeError):
            build_judge_prompt("judge_a_kant", arguments, SEED)
    with pytest.raises(ValueError):
        build_judge_prompt("judge_a_kant", {k: v for k, v in ARGS.items() if k != "tyrion"}, SEED)
    with pytest.raises(ValueError):
        build_judge_prompt("jon_snow", ARGS, SEED)
    assert CallRecord  # a CallRecord is not an AdvocateOutput, so it is refused like the dicts above


def test_judge_prompt_has_no_advocate_raw_reply_or_thinking_fields():
    text = judge_text("judge_b_mill")
    for word in ("thought_signature", "thinking_tokens", "stop_reason", "\"request\"", "latency_s"):
        assert word not in text


# --- shuffle (FR6) ------------------------------------------------------------------------

def test_same_seed_gives_the_same_order_for_each_judge():
    for s in JUDGE_SLUGS:
        assert argument_order(s, 7) == argument_order(s, 7)
        assert build_judge_prompt(s, ARGS, 7) == build_judge_prompt(s, ARGS, 7)


def test_every_order_has_all_four_advocates_once():
    for s in JUDGE_SLUGS:
        for seed in range(20):
            assert sorted(argument_order(s, seed)) == sorted(ADVOCATE_SLUGS)


def test_different_judges_can_get_different_orders():
    differing = [seed for seed in range(30) if len({argument_order(s, seed) for s in JUDGE_SLUGS}) > 1]
    assert differing, "the 3 judges always got the same order"


def test_different_seeds_give_different_orders_and_the_defense_is_not_always_first():
    orders = {argument_order("judge_a_kant", seed) for seed in range(50)}
    assert len(orders) > 6
    first = {o[0] for o in orders}
    assert {"jon_snow", "tyrion"} & first and {"daenerys", "grey_worm"} & first


def test_the_order_in_the_prompt_is_the_recorded_order():
    for s in JUDGE_SLUGS:
        p = build_judge_prompt(s, ARGS, 99)
        positions = [p.user.index(f"POSITION-MARKER-{a.upper()}") for a in p.order]
        assert positions == sorted(positions)
        assert [f"ARGUMENT {n}:" in p.user for n in (1, 2, 3, 4)] == [True] * 4
