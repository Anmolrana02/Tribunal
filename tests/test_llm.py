"""The LLM wrapper: what is sent, what is recorded, and the retry loop (FR4).

Tests that take ``kit`` run twice, once against each provider's fake API. No network.
"""
import json

import pytest
from helpers import SETTINGS, FakeCreate, make_message
from pydantic import BaseModel, field_validator

from tribunal.llm import CallRecord, LLMClient, StructuredOutputFailed, to_wire_schema
from tribunal.schemas import export_json_schema

SCHEMA = export_json_schema("advocate")
VALID = {"x": 1}


def client(kit, replies, **overrides):
    fake = FakeCreate(replies)
    return LLMClient(kit.settings_with(**overrides), create=fake), fake


def call(c):
    return c.call(system="SYS", messages=[c.provider.user_message("USER")], schema=SCHEMA, agent="jon_snow")


# --- config reaches the API call (both providers) ------------------------------------------

def test_config_values_reach_the_api_call(kit):
    depth = "low"
    c, fake = client(kit, [kit.reply(VALID)], model="model-from-config", max_tokens=4321, **{kit.depth_key: depth})
    call(c)
    sent = fake.requests[0]
    assert kit.model_of(sent) == "model-from-config"
    assert kit.max_tokens_of(sent) == 4321
    assert kit.depth_of(sent) == depth
    assert kit.system_of(sent) == "SYS"
    assert kit.turns(sent) == [("user", "USER")]


def test_no_sampling_parameters_are_ever_sent(kit):
    c, fake = client(kit, [kit.reply(VALID)])
    call(c)
    assert kit.sampling_of(fake.requests[0]) == set()


def test_the_schema_is_sent_with_every_required_key(kit):
    c, fake = client(kit, [kit.reply(VALID)])
    call(c)
    sent = kit.schema_of(fake.requests[0])
    assert sent["required"] == SCHEMA["required"] and sent["additionalProperties"] is False
    text = json.dumps(sent)
    assert "F8" in text and "WHAT_IF" in text
    assert "Exactly 3 argument points" in sent["properties"]["arguments"]["description"]


def test_the_settings_come_from_config_by_default():
    from tribunal.config import llm_settings

    assert LLMClient(create=FakeCreate([])).settings == llm_settings()


# --- the Anthropic schema is stripped of keywords that API rejects --------------------------

def test_anthropic_schema_has_no_unsupported_keywords_but_keeps_the_rest():
    c = LLMClient(SETTINGS, create=FakeCreate([make_message(VALID)]))
    call(c)
    sent = c._create.requests[0]["output_config"]["format"]["schema"]
    text = json.dumps(sent)
    for key in ("minItems", "maxItems", "minLength", "maxLength"):
        assert key not in text
    assert "minItems" in json.dumps(SCHEMA)  # the original export is untouched


def test_to_wire_schema_strips_recursively_and_copies():
    original = {"a": {"minItems": 1, "items": [{"maxLength": 3, "type": "string"}]}, "type": "array"}
    assert to_wire_schema(original) == {"a": {"items": [{"type": "string"}]}, "type": "array"}
    assert "minItems" in original["a"]


def test_anthropic_effort_is_sent_in_output_config():
    c = LLMClient({**SETTINGS, "effort": "medium"}, create=FakeCreate([make_message(VALID)]))
    call(c)
    assert c._create.requests[0]["output_config"]["effort"] == "medium"


# --- the CallRecord (both providers) ----------------------------------------------------------

def test_record_holds_the_audit_fields(kit):
    c, fake = client(kit, [kit.reply(VALID, input_tokens=1234, output_tokens=567, thinking_tokens=89)])
    response, rec = call(c)
    assert isinstance(rec, CallRecord)
    assert rec.agent == "jon_snow" and rec.attempt == 1 and rec.provider == kit.name
    assert rec.model == kit.settings["model"]
    assert rec.text == json.dumps(VALID)
    assert rec.stop_reason in ("end_turn", "STOP", "stop") and rec.outcome == "ok"
    assert (rec.input_tokens, rec.output_tokens) == (1234, 567)
    assert rec.thinking_tokens == (0 if kit.name == "anthropic" else 89)
    assert rec.request_id
    assert rec.latency_s >= 0 and rec.timestamp.endswith("+00:00")
    assert rec.response is not None
    json.dumps(rec.model_dump(mode="json"))  # JSON-safe, so it can go in runs/
    assert kit.turns({**fake.requests[0]}) == [("user", "USER")]


def test_record_keeps_what_was_sent_even_if_messages_change_later(kit):
    c, _ = client(kit, [kit.reply(VALID)])
    messages = [c.provider.user_message("USER")]
    _, rec = c.call(system="S", messages=messages, schema=SCHEMA)
    messages.append(c.provider.user_message("later"))
    sent = rec.request["contents" if kit.name == "gemini" else "messages"]
    assert len([m for m in sent if m["role"] != "system"]) == 1


def test_the_model_that_answered_is_recorded(kit):
    c, _ = client(kit, [kit.reply(VALID, model="model-that-answered")])
    assert call(c)[1].model == "model-that-answered"


@pytest.mark.parametrize("stop,outcome", [("refusal", "refusal"), ("max_tokens", "max_tokens"), ("other", "other_stop")])
def test_a_stop_other_than_a_normal_one_is_not_ok(kit, stop, outcome):
    c, _ = client(kit, [kit.reply(VALID, stop=stop)])
    _, rec = call(c)
    assert rec.outcome == outcome and rec.stop_reason
    assert rec.stop_reason in rec.validation_error


def test_an_empty_reply_has_no_text(kit):
    c, _ = client(kit, [kit.reply(None, stop="refusal")])
    assert call(c)[1].text is None


def test_an_api_error_is_recorded_not_raised(kit):
    c, _ = client(kit, [kit.api_error()])
    response, rec = call(c)
    assert response is None and rec.outcome == "api_error" and rec.response is None
    assert "Error" in rec.validation_error


def test_a_bug_in_our_code_is_not_swallowed_as_an_api_error(kit):
    c, _ = client(kit, [KeyError("bug")])
    with pytest.raises(KeyError):
        call(c)


def test_the_real_client_is_not_built_when_a_fake_is_given(kit, monkeypatch):
    monkeypatch.setattr(type(LLMClient(kit.settings, create=FakeCreate([])).provider), "make_create",
                        lambda self: pytest.fail("real client built"))
    c, _ = client(kit, [kit.reply(VALID)])
    call(c)


# --- the retry loop (FR4), both providers --------------------------------------------------------

class Box(BaseModel):
    n: int

    @field_validator("n")
    @classmethod
    def positive(cls, v):
        if v <= 0:
            raise ValueError("must be positive")
        return v


def generate(c):
    return c.generate(agent="t", system="SYS", user="USER", schema=SCHEMA, validate=Box.model_validate)


def test_valid_first_try_makes_one_call(kit):
    c, fake = client(kit, [kit.reply({"n": 3})])
    parsed, records = generate(c)
    assert parsed.n == 3
    assert len(fake.requests) == 1 and len(records) == 1
    assert records[0].outcome == "ok" and records[0].parsed == {"n": 3}


def test_invalid_then_valid_retries_with_the_error_in_the_second_request(kit):
    c, fake = client(kit, [kit.reply({"n": -1}), kit.reply({"n": 2})])
    parsed, records = generate(c)
    assert parsed.n == 2 and [r.attempt for r in records] == [1, 2]
    assert [r.outcome for r in records] == ["invalid", "ok"]
    turns = kit.turns(fake.requests[1])
    assert [role for role, _ in turns] == ["user", "assistant", "user"]
    assert turns[0][1] == "USER"
    assert turns[1][1] == json.dumps({"n": -1})  # its own bad reply is shown back
    assert "Your output was invalid" in turns[2][1] and "n: must be positive" in turns[2][1]
    assert records[0].validation_error == turns[2][1]
    assert len(kit.turns(fake.requests[0])) == 1  # attempt 1 request was not changed afterwards


def test_always_invalid_stops_after_the_limit_with_all_records(kit):
    c, fake = client(kit, [kit.reply({"n": 0})] * 5)
    with pytest.raises(StructuredOutputFailed) as info:
        generate(c)
    assert len(fake.requests) == 3  # 1 try + 2 retries
    assert [r.attempt for r in info.value.records] == [1, 2, 3]
    assert all(r.outcome == "invalid" and r.provider == kit.name for r in info.value.records)
    assert "no valid output after 3 attempts" in str(info.value) and "must be positive" in str(info.value)


def test_the_retry_count_comes_from_config(kit):
    c, fake = client(kit, [kit.reply({"n": 0})] * 5, max_validation_retries=0)
    with pytest.raises(StructuredOutputFailed):
        generate(c)
    assert len(fake.requests) == 1
    c, fake = client(kit, [kit.reply({"n": 0})] * 6, max_validation_retries=4)
    with pytest.raises(StructuredOutputFailed):
        generate(c)
    assert len(fake.requests) == 5


def test_invalid_json_is_an_invalid_attempt_with_a_clear_message(kit):
    c, fake = client(kit, [kit.reply("not json {"), kit.reply({"n": 1})])
    parsed, _ = generate(c)
    assert parsed.n == 1
    assert "not valid JSON" in kit.turns(fake.requests[1])[-1][1]


def test_a_json_array_is_invalid(kit):
    c, fake = client(kit, [kit.reply("[1, 2]"), kit.reply({"n": 1})])
    generate(c)
    assert "must be a JSON object" in kit.turns(fake.requests[1])[-1][1]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "other"])
def test_a_bad_stop_counts_as_a_failed_attempt_and_is_resent_unchanged(kit, stop):
    c, fake = client(kit, [kit.reply({"n": 1}, stop=stop), kit.reply({"n": 1})])
    parsed, records = generate(c)
    assert [r.outcome for r in records] == [{"other": "other_stop"}.get(stop, stop), "ok"]
    assert kit.turns(fake.requests[1]) == kit.turns(fake.requests[0])  # discarded, not replayed


def test_only_bad_stops_use_up_all_attempts(kit):
    c, fake = client(kit, [kit.reply(None, stop="refusal")] * 3)
    with pytest.raises(StructuredOutputFailed) as info:
        generate(c)
    assert [r.outcome for r in info.value.records] == ["refusal"] * 3 and len(fake.requests) == 3


def test_an_api_error_ends_the_run_without_validation_retries(kit):
    c, fake = client(kit, [kit.api_error(), kit.reply({"n": 1})])
    with pytest.raises(StructuredOutputFailed) as info:
        generate(c)
    assert len(fake.requests) == 1 and info.value.records[0].outcome == "api_error"


def test_records_cover_every_call_in_order(kit):
    c, _ = client(kit, [kit.reply({"n": 0}, input_tokens=10, output_tokens=1),
                        kit.reply({"n": 5}, input_tokens=20, output_tokens=2)])
    _, records = generate(c)
    assert sum(r.input_tokens for r in records) == 30
    assert sum(r.output_tokens for r in records) == 3


def test_a_bug_in_validate_is_not_retried(kit):
    def broken(raw):
        raise ValueError("unknown agent slug")

    c, fake = client(kit, [kit.reply({"n": 1})] * 3)
    with pytest.raises(ValueError, match="unknown agent slug"):
        c.generate(agent="t", system="S", user="U", schema=SCHEMA, validate=broken)
    assert len(fake.requests) == 1
