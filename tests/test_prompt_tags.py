"""Evidence tags belong in the evidence fields only; the text says things in plain words."""
import pytest
from helpers import advocate_outputs

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.prompts import TAGS_IN_FIELDS_ONLY, build_advocate_prompt, build_judge_prompt
from tribunal.validators import SPECIAL_TAGS

ARGS = advocate_outputs()


def system_of(slug):
    if slug in ADVOCATE_SLUGS:
        return build_advocate_prompt(slug).system
    return build_judge_prompt(slug, ARGS, 1).system


@pytest.mark.parametrize("slug", [*ADVOCATE_SLUGS, *JUDGE_SLUGS])
def test_every_agent_is_told_to_keep_tags_out_of_its_text(slug):
    s = system_of(slug)
    assert TAGS_IN_FIELDS_ONLY in s
    assert "never write a tag name" in s and "[evidence: F1, F7]" in s
    assert "only in the evidence fields" in s
    assert "plain words" in s


@pytest.mark.parametrize("slug", [*ADVOCATE_SLUGS, *JUDGE_SLUGS])
def test_the_old_instruction_to_write_the_tag_in_the_text_is_gone(slug):
    s = system_of(slug)
    assert "in your text and with its tag" not in s
    assert "labelled as one in plain words in your text" in s


@pytest.mark.parametrize("slug", [*ADVOCATE_SLUGS, *JUDGE_SLUGS])
def test_the_tags_still_mean_what_they_meant_and_must_still_be_labelled(slug):
    s = system_of(slug)
    for tag in SPECIAL_TAGS:
        assert f"{tag}: " in s
    assert "F1 to F8: an agreed fact" in s and "in the evidence field" in s
    assert "must be labelled as one" in s


def test_each_role_is_told_its_own_citation_rule():
    for slug in ADVOCATE_SLUGS:
        s = system_of(slug)
        assert "Each of your 3 argument points must cite at least one agreed fact" in s and "Each of your reasons" not in s
    for slug in JUDGE_SLUGS:
        s = system_of(slug)
        assert "Each of your reasons must cite at least one agreed fact" in s and "3 argument points" not in s


def test_the_judges_task_rules_say_the_label_goes_in_words():
    s = system_of("judge_a_kant")
    assert "labelled as one in plain words in your text, and with its tag in the evidence field" in s
