"""FR2 / CLAUDE.md rule 1: an advocate's input has only what SPEC section 3 allows.

Judge isolation tests are added in Session 4.
"""
import inspect

import pytest

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, load_all
from tribunal.prompts import build_advocate_prompt, resolve_advocate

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
