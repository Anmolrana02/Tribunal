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


# --- invalid outputs fail, with a clear error on the right field -------------------

def _errors(cls, fixture: str, slug: str) -> list[tuple[str, str]]:
    """(dotted location, message) for each error."""
    with pytest.raises(ValidationError) as info:
        cls.from_raw(load(fixture), slug)
    return [(".".join(map(str, e["loc"])), e["msg"]) for e in info.value.errors()]


ADVOCATE_CASES = [
    ("invalid_advocate_2_arguments.json", "arguments", "at least 3"),
    ("invalid_advocate_4_arguments.json", "arguments", "at most 3"),
    ("invalid_advocate_closing_121_words.json", "closing", "121 words; the limit is 120"),
    ("invalid_advocate_unknown_fact_F9.json", "arguments.1.evidence.0", "unknown fact 'F9'"),
    ("invalid_advocate_argument_no_fid.json", "arguments.2.evidence", "at least one agreed fact"),
    ("invalid_advocate_empty_field.json", "doubt", "must not be empty"),
    ("invalid_advocate_missing_field.json", "doubt", "Field required"),
    ("invalid_advocate_two_sentence_position.json", "position", "single sentence"),
    ("invalid_advocate_extra_field.json", "verdict", "Extra inputs"),
]

JUDGE_CASES = [
    ("invalid_judge_verdict_partly.json", "verdict", "'JUSTIFIED' or 'NOT JUSTIFIED'"),
    ("invalid_judge_verdict_lowercase.json", "verdict", "'JUSTIFIED' or 'NOT JUSTIFIED'"),
    ("invalid_judge_verdict_trailing_period.json", "verdict", "'JUSTIFIED' or 'NOT JUSTIFIED'"),
    ("invalid_judge_1_reason.json", "reasons", "at least 2"),
    ("invalid_judge_unknown_fact_F9.json", "reasons.0.evidence.0", "unknown fact 'F9'"),
    ("invalid_judge_reason_no_fid.json", "reasons.1.evidence", "at least one agreed fact"),
    ("invalid_judge_empty_field.json", "main_principle", "must not be empty"),
    ("invalid_judge_missing_field.json", "strongest_objection", "Field required"),
]


@pytest.mark.parametrize("fixture,loc,text", ADVOCATE_CASES)
def test_invalid_advocate_output_is_rejected(fixture, loc, text):
    errors = _errors(AdvocateOutput, fixture, "jon_snow")
    assert any(l == loc and text in m for l, m in errors), errors


@pytest.mark.parametrize("fixture,loc,text", JUDGE_CASES)
def test_invalid_judge_output_is_rejected(fixture, loc, text):
    errors = _errors(JudgeOutput, fixture, "judge_b_mill")
    assert any(l == loc and text in m for l, m in errors), errors


# --- edge cases of each rule -------------------------------------------------------

def adv(**changes) -> dict:
    return load("valid_advocate.json") | changes


def jdg(**changes) -> dict:
    return load("valid_judge.json") | changes


def test_closing_of_exactly_120_words_passes_and_121_fails():
    AdvocateBody.model_validate(adv(closing=" ".join(["word"] * 120)))
    with pytest.raises(ValidationError, match="121 words"):
        AdvocateBody.model_validate(adv(closing=" ".join(["word"] * 121)))


def test_closing_words_split_on_any_whitespace():
    with pytest.raises(ValidationError, match="121 words"):
        AdvocateBody.model_validate(adv(closing="\n".join(["word"] * 121)))


@pytest.mark.parametrize("position", [
    "The killing was justified.",
    "The killing was justified",
    "Was it justified?",
    "He paid 3.5 times the price, which was unfair.",
    'Jon said "no more," and left',
])
def test_one_sentence_position_passes(position):
    AdvocateBody.model_validate(adv(position=position))


@pytest.mark.parametrize("position", [
    "It was justified. She kept attacking.",
    "Was it justified? Yes.",
    "Stop! It was justified.",
    "It was justified.\nShe kept attacking",
    'It was "justified." She kept attacking.',
    "line one\nline two",
])
def test_multi_sentence_position_fails(position):
    with pytest.raises(ValidationError, match="single sentence"):
        AdvocateBody.model_validate(adv(position=position))


@pytest.mark.parametrize("verdict", [
    "PARTLY", "justified", "Justified", "Justified.", "JUSTIFIED.", " JUSTIFIED", "JUSTIFIED ",
    "not justified", "NOT_JUSTIFIED", "NOT  JUSTIFIED", "Not Justified", "", 1, None, True,
])
def test_only_exact_verdict_strings_pass(verdict):
    with pytest.raises(ValidationError):
        JudgeBody.model_validate(jdg(verdict=verdict))


@pytest.mark.parametrize("verdict", ["JUSTIFIED", "NOT JUSTIFIED"])
def test_both_exact_verdicts_pass(verdict):
    assert JudgeBody.model_validate(jdg(verdict=verdict)).verdict.value == verdict


@pytest.mark.parametrize("tag", ["F9", "F0", "f1", "F01", "F 1", "series", "FACT", ""])
def test_bad_evidence_tags_are_rejected(tag):
    raw = adv()
    raw["arguments"][0]["evidence"] = ["F1", tag]
    with pytest.raises(ValidationError, match="evidence"):
        AdvocateBody.model_validate(raw)


@pytest.mark.parametrize("tag", ["F1", "F8", "SERIES", "PREDICTION", "WHAT_IF"])
def test_good_evidence_tags_pass(tag):
    raw = adv()
    raw["arguments"][0]["evidence"] = ["F1", tag]
    AdvocateBody.model_validate(raw)


def test_empty_evidence_list_is_rejected():
    raw = jdg()
    raw["reasons"][0]["evidence"] = []
    with pytest.raises(ValidationError, match="at least one agreed fact"):
        JudgeBody.model_validate(raw)


@pytest.mark.parametrize("blank", ["", " ", "\n\t "])
def test_whitespace_only_fields_are_rejected_everywhere(blank):
    for field in ("position", "doubt", "closing"):
        with pytest.raises(ValidationError, match="must not be empty"):
            AdvocateBody.model_validate(adv(**{field: blank}))
    raw = adv()
    raw["arguments"][0]["claim"] = blank
    raw["strongest_counterpoint"]["response"] = blank
    with pytest.raises(ValidationError) as info:
        AdvocateBody.model_validate(raw)
    assert len(info.value.errors()) == 2


def test_text_is_trimmed_not_rewritten():
    body = AdvocateBody.model_validate(adv(doubt="  An open question.  \n"))
    assert body.doubt == "An open question."


def test_non_string_text_is_rejected_not_converted():
    with pytest.raises(ValidationError, match="string"):
        AdvocateBody.model_validate(adv(doubt=5))


def test_a_judge_with_three_reasons_passes():
    raw = jdg()
    raw["reasons"].append(raw["reasons"][0])
    assert len(JudgeBody.model_validate(raw).reasons) == 3


def test_judge_and_advocate_fields_do_not_cross():
    with pytest.raises(ValidationError):
        JudgeBody.model_validate(adv())
    with pytest.raises(ValidationError):
        AdvocateBody.model_validate(jdg())


# --- retry message sent back to the model -----------------------------------------

from tribunal.validators import format_validation_error  # noqa: E402


def retry_message(cls, fixture: str, slug: str) -> str:
    with pytest.raises(ValidationError) as info:
        cls.from_raw(load(fixture), slug)
    return format_validation_error(info.value)


@pytest.mark.parametrize("fixture,expected_line", [
    ("invalid_advocate_2_arguments.json", "- arguments: needs at least 3 items"),
    ("invalid_advocate_4_arguments.json", "- arguments: needs at most 3 items"),
    ("invalid_advocate_closing_121_words.json", "- closing: has 121 words; the limit is 120"),
    ("invalid_advocate_unknown_fact_F9.json",
     "- arguments[1].evidence[0]: cites unknown fact 'F9' (valid facts: F1-F8)"),
    ("invalid_advocate_argument_no_fid.json",
     "- arguments[2].evidence: must cite at least one agreed fact (F1-F8)"),
    ("invalid_advocate_empty_field.json", "- doubt: must not be empty or only whitespace"),
    ("invalid_advocate_missing_field.json", "- doubt: required field is missing"),
    ("invalid_advocate_two_sentence_position.json", "- position: must be a single sentence"),
    ("invalid_advocate_extra_field.json", "- verdict: unexpected field; remove it"),
])
def test_retry_message_names_the_failing_advocate_field(fixture, expected_line):
    message = retry_message(AdvocateOutput, fixture, "daenerys")
    assert expected_line in message.splitlines()


@pytest.mark.parametrize("fixture,expected_line", [
    ("invalid_judge_verdict_partly.json",
     "- verdict: must be exactly 'JUSTIFIED' or 'NOT JUSTIFIED' (got 'PARTLY')"),
    ("invalid_judge_verdict_trailing_period.json",
     "- verdict: must be exactly 'JUSTIFIED' or 'NOT JUSTIFIED' (got 'Justified.')"),
    ("invalid_judge_1_reason.json", "- reasons: needs at least 2 items"),
    ("invalid_judge_unknown_fact_F9.json",
     "- reasons[0].evidence[0]: cites unknown fact 'F9' (valid facts: F1-F8)"),
    ("invalid_judge_missing_field.json", "- strongest_objection: required field is missing"),
    ("invalid_judge_empty_field.json", "- main_principle: must not be empty or only whitespace"),
])
def test_retry_message_names_the_failing_judge_field(fixture, expected_line):
    message = retry_message(JudgeOutput, fixture, "judge_c_arendt")
    assert expected_line in message.splitlines()


def test_retry_message_lists_every_problem_and_is_short():
    raw = adv(closing=" ".join(["word"] * 130), doubt=" ")
    raw["arguments"][0]["evidence"] = ["F9"]
    with pytest.raises(ValidationError) as info:
        AdvocateBody.model_validate(raw)
    message = format_validation_error(info.value)
    assert message.startswith("Your output was invalid.")
    bullets = [l for l in message.splitlines() if l.startswith("- ")]
    assert {b.split(":")[0] for b in bullets} == {"- arguments[0].evidence[0]", "- doubt", "- closing"}
    assert len(message) < 600


def test_retry_message_does_not_echo_long_input():
    with pytest.raises(ValidationError) as info:
        JudgeBody.model_validate(jdg(verdict="x" * 500))
    message = format_validation_error(info.value)
    assert "x" * 60 not in message
    assert "verdict" in message


def test_retry_message_handles_output_that_is_not_an_object():
    with pytest.raises(ValidationError) as info:
        JudgeBody.model_validate(["JUSTIFIED"])
    assert "(output)" in format_validation_error(info.value)


# --- JSON Schema export ------------------------------------------------------------

from tribunal.schemas import export_all_schemas, export_json_schema  # noqa: E402


def _defs(schema: dict) -> dict:
    return schema["$defs"]


def test_advocate_schema_requires_exactly_3_arguments():
    schema = export_json_schema("advocate")
    args = schema["properties"]["arguments"]
    assert args["minItems"] == 3 and args["maxItems"] == 3
    assert set(schema["required"]) == {"position", "arguments", "strongest_counterpoint", "doubt", "closing"}
    assert schema["additionalProperties"] is False


def test_judge_schema_requires_at_least_2_reasons_and_lists_the_verdicts():
    schema = export_json_schema("judge")
    assert schema["properties"]["reasons"]["minItems"] == 2
    assert _defs(schema)["Verdict"]["enum"] == ["JUSTIFIED", "NOT JUSTIFIED"]
    assert set(schema["required"]) == {"verdict", "main_principle", "reasons", "strongest_objection", "doubt"}


@pytest.mark.parametrize("role,point", [("advocate", "ArgumentPoint"), ("judge", "Reason")])
def test_schema_lists_the_evidence_tags_from_the_charge_sheet(role, point):
    schema = export_json_schema(role)
    assert _defs(schema)[point]["properties"]["evidence"]["items"]["enum"] == list(allowed_tags())
    assert "F8" in allowed_tags() and "F9" not in allowed_tags()


def test_schema_tells_the_model_the_word_and_sentence_limits():
    props = export_json_schema("advocate")["properties"]
    assert "120 words" in props["closing"]["description"]
    assert "one sentence" in props["position"]["description"].lower()


def test_schemas_leave_out_agent_so_the_model_cannot_claim_an_identity():
    for schema in export_all_schemas().values():
        assert "agent" not in schema["properties"]
        assert "agent" not in schema["required"]


def test_export_all_schemas_and_bad_role():
    assert set(export_all_schemas()) == {"advocate", "judge"}
    with pytest.raises(ValueError):
        export_json_schema("clerk")


def test_exported_schemas_are_json_serialisable():
    json.dumps(export_all_schemas())


def test_a_valid_fixture_satisfies_its_own_exported_schema_shape():
    schema = export_json_schema("advocate")
    assert set(load("valid_advocate.json")) == set(schema["properties"])
    assert set(load("valid_judge.json")) == set(export_json_schema("judge")["properties"])
