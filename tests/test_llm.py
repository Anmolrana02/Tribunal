"""The LLM wrapper: what is sent, and what is recorded. No network."""
import json

import anthropic
import httpx2 as httpx
import pytest
from helpers import SETTINGS, FakeCreate, make_message

from tribunal.llm import CallRecord, LLMClient, to_wire_schema
from tribunal.schemas import export_json_schema

SCHEMA = export_json_schema("advocate")
VALID = {"x": 1}


def client(replies, **overrides):
    fake = FakeCreate(replies)
    return LLMClient({**SETTINGS, **overrides}, create=fake), fake


def call(c, **kw):
    return c.call(system="SYS", messages=[{"role": "user", "content": "USER"}], schema=SCHEMA, agent="jon_snow", **kw)


# --- config reaches the API call ----------------------------------------------------

def test_config_values_reach_the_api_call():
    c, fake = client([make_message(VALID)], model="claude-test-model", effort="low", max_tokens=4321)
    call(c)
    sent = fake.requests[0]
    assert sent["model"] == "claude-test-model"
    assert sent["max_tokens"] == 4321
    assert sent["output_config"]["effort"] == "low"
    assert sent["system"] == "SYS"
    assert sent["messages"] == [{"role": "user", "content": "USER"}]
    assert sent["output_config"]["format"]["type"] == "json_schema"


def test_no_sampling_parameters_are_ever_sent():
    c, fake = client([make_message(VALID)])
    call(c)
    assert not {"temperature", "top_p", "top_k"} & set(fake.requests[0])


def test_the_schema_sent_has_no_unsupported_keywords_but_keeps_the_rest():
    c, fake = client([make_message(VALID)])
    call(c)
    sent_schema = fake.requests[0]["output_config"]["format"]["schema"]
    text = json.dumps(sent_schema)
    for key in ("minItems", "maxItems", "minLength", "maxLength"):
        assert key not in text
    assert sent_schema["additionalProperties"] is False
    assert sent_schema["required"] == SCHEMA["required"]
    assert "Exactly 3 argument points" in sent_schema["properties"]["arguments"]["description"]
    assert "F8" in text and "WHAT_IF" in text
    assert "minItems" in json.dumps(SCHEMA)  # the original export is untouched


def test_to_wire_schema_strips_recursively_and_copies():
    original = {"a": {"minItems": 1, "items": [{"maxLength": 3, "type": "string"}]}, "type": "array"}
    out = to_wire_schema(original)
    assert out == {"a": {"items": [{"type": "string"}]}, "type": "array"}
    assert "minItems" in original["a"]


def test_the_settings_come_from_config_by_default():
    from tribunal.config import llm_settings

    assert LLMClient(create=FakeCreate([])).settings == llm_settings()


# --- the CallRecord -------------------------------------------------------------------

def test_record_holds_the_audit_fields():
    c, fake = client([make_message(VALID, input_tokens=1234, output_tokens=567, msg_id="msg_abc")])
    response, rec = call(c)
    assert isinstance(rec, CallRecord)
    assert rec.agent == "jon_snow" and rec.attempt == 1
    assert rec.request["system"] == "SYS"
    assert rec.request["messages"] == [{"role": "user", "content": "USER"}]
    assert rec.request["model"] == "claude-sonnet-5-5"
    assert rec.response["content"][0]["text"] == json.dumps(VALID)
    assert rec.text == json.dumps(VALID)
    assert rec.stop_reason == "end_turn" and rec.outcome == "ok"
    assert (rec.input_tokens, rec.output_tokens) == (1234, 567)
    assert rec.model == "claude-sonnet-5-5"
    assert rec.request_id == "msg_abc"
    assert rec.latency_s >= 0
    assert rec.timestamp.endswith("+00:00")
    json.dumps(rec.model_dump(mode="json"))  # JSON-safe, so it can go in runs/


def test_record_keeps_what_was_sent_even_if_messages_change_later():
    c, _ = client([make_message(VALID)])
    messages = [{"role": "user", "content": "USER"}]
    _, rec = c.call(system="S", messages=messages, schema=SCHEMA)
    messages.append({"role": "assistant", "content": "later"})
    assert len(rec.request["messages"]) == 1


def test_the_model_that_answered_is_recorded():
    c, _ = client([make_message(VALID, model="claude-other")])
    assert call(c)[1].model == "claude-other"


@pytest.mark.parametrize("stop,outcome", [
    ("refusal", "refusal"), ("max_tokens", "max_tokens"),
    ("schema_enforcement_failed", "schema_enforcement_failed"), ("pause_turn", "other_stop"),
])
def test_a_stop_other_than_end_turn_is_not_ok(stop, outcome):
    c, _ = client([make_message(VALID, stop_reason=stop)])
    _, rec = call(c)
    assert rec.outcome == outcome
    assert rec.stop_reason == stop
    assert stop in rec.validation_error


def test_an_empty_reply_has_no_text():
    c, _ = client([make_message(None, stop_reason="refusal")])
    assert call(c)[1].text is None


def test_an_api_error_is_recorded_not_raised():
    err = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    c, _ = client([err])
    response, rec = call(c)
    assert response is None
    assert rec.outcome == "api_error" and rec.response is None
    assert "APIConnectionError" in rec.validation_error


def test_a_bug_in_our_code_is_not_swallowed_as_an_api_error():
    c, _ = client([KeyError("bug")])
    with pytest.raises(KeyError):
        call(c)


def test_the_real_client_is_not_built_when_a_fake_is_given(monkeypatch):
    monkeypatch.setattr(anthropic, "Anthropic", lambda *a, **k: pytest.fail("real client built"))
    c, _ = client([make_message(VALID)])
    call(c)
