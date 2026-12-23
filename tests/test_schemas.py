"""Schemas and validators (Session 2). No LLM calls."""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from tribunal.schemas import (
    AdvocateBody,
    AdvocateOutput,
    AgentInfo,
    JudgeBody,
    JudgeOutput,
    Verdict,
)
from tribunal.validators import allowed_tags, count_words, fact_ids

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


# --- valid outputs pass ------------------------------------------------------------

def test_valid_advocate_passes():
    out = AdvocateOutput.from_raw(load("valid_advocate.json"), "jon_snow")
    assert len(out.arguments) == 3
    assert out.agent.slug == "jon_snow"
    assert out.agent.role == "advocate"
    assert out.agent.side == "Defense"


def test_valid_judge_passes():
    out = JudgeOutput.from_raw(load("valid_judge.json"), "judge_a_kant")
    assert out.verdict is Verdict.NOT_JUSTIFIED
    assert out.agent.role == "judge"
    assert out.agent.side == "Neutral"


@pytest.mark.parametrize("slug", ["jon_snow", "tyrion", "daenerys", "grey_worm"])
def test_every_advocate_slug_can_author_an_output(slug):
    out = AdvocateOutput.from_raw(load("valid_advocate.json"), slug)
    assert out.agent.slug == slug


@pytest.mark.parametrize("slug", ["judge_a_kant", "judge_b_mill", "judge_c_arendt"])
def test_every_judge_slug_can_author_an_output(slug):
    assert JudgeOutput.from_raw(load("valid_judge.json"), slug).agent.slug == slug


def test_saved_output_says_who_wrote_it_and_round_trips():
    out = AdvocateOutput.from_raw(load("valid_advocate.json"), "tyrion")
    saved = json.loads(out.model_dump_json())
    assert saved["agent"] == {"slug": "tyrion", "name": "Tyrion Lannister", "role": "advocate", "side": "Defense"}
    assert AdvocateOutput.model_validate(saved) == out


# --- identity is set by our code, never by the model ------------------------------

def test_a_model_cannot_supply_its_own_agent():
    raw = load("valid_advocate.json") | {"agent": {"slug": "jon_snow"}}
    with pytest.raises(ValidationError):
        AdvocateOutput.from_raw(raw, "jon_snow")


def test_unknown_slug_is_rejected():
    with pytest.raises(ValueError, match="unknown agent slug"):
        AdvocateOutput.from_raw(load("valid_advocate.json"), "tywin")


def test_a_judge_slug_cannot_author_an_advocate_output():
    with pytest.raises(ValidationError, match="must be an advocate"):
        AdvocateOutput(**AdvocateBody.model_validate(load("valid_advocate.json")).model_dump(),
                       agent=AgentInfo.for_slug("judge_a_kant"))


def test_agent_name_must_match_the_assets():
    with pytest.raises(ValidationError, match="does not match"):
        AgentInfo(slug="jon_snow", name="Aegon", role="advocate", side="Defense")


# --- evidence tags come from the charge sheet -------------------------------------

def test_fact_ids_come_from_the_charge_sheet():
    assert fact_ids() == tuple(f"F{i}" for i in range(1, 9))
    assert allowed_tags() == fact_ids() + ("SERIES", "PREDICTION", "WHAT_IF")


# --- verdict enum ------------------------------------------------------------------

def test_verdict_has_exactly_two_values():
    assert [v.value for v in Verdict] == ["JUSTIFIED", "NOT JUSTIFIED"]


def test_word_count_is_whitespace_separated_tokens():
    assert count_words("don't  stop\nwell-known") == 3
