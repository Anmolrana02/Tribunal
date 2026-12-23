"""The Gemini provider: request, schema, finish reasons, usage, replay. No network."""
import json

import pytest
from google.genai import errors, types
from helpers import GEMINI_SETTINGS, FakeCreate, make_gemini_response

from tribunal.llm import LLMClient
from tribunal.providers import (
    GEMINI_REFUSAL_REASONS,
    GEMINI_SCHEMA_KEYS,
    GeminiProvider,
    get_provider,
    map_gemini_finish,
    to_gemini_schema,
)
from tribunal.schemas import export_json_schema

VALID = {"x": 1}
PROVIDER = GeminiProvider(GEMINI_SETTINGS)


def client(replies, **overrides):
    fake = FakeCreate(replies)
    return LLMClient({**GEMINI_SETTINGS, **overrides}, create=fake), fake


def call(c):
    return c.call(system="SYS", messages=[c.provider.user_message("USER")],
                  schema=export_json_schema("advocate"), agent="jon_snow")


# --- the provider is chosen by config --------------------------------------------------------

def test_config_chooses_gemini():
    assert isinstance(get_provider(GEMINI_SETTINGS), GeminiProvider)
    assert LLMClient(GEMINI_SETTINGS, create=FakeCreate([])).provider.name == "gemini"


def test_unknown_provider_is_refused():
    with pytest.raises(ValueError, match="unknown provider"):
        get_provider({"provider": "openai"})


def test_default_client_uses_the_repo_config():
    from tribunal.config import llm_settings

    c = LLMClient(create=FakeCreate([]))
    assert c.settings == llm_settings() and c.provider.name == "gemini"


# --- the request ---------------------------------------------------------------------------------

def test_config_values_reach_the_gemini_call():
    c, fake = client([make_gemini_response(VALID)], model="gemini-test", max_tokens=4321, thinking_level="low")
    call(c)
    sent = fake.requests[0]
    cfg = sent["config"]
    assert sent["model"] == "gemini-test"
    assert cfg.max_output_tokens == 4321
    assert cfg.thinking_config.thinking_level == types.ThinkingLevel.LOW
    assert cfg.system_instruction == "SYS"
    assert cfg.response_mime_type == "application/json"
    assert sent["contents"][0].role == "user" and sent["contents"][0].parts[0].text == "USER"


def test_no_sampling_parameters_are_set():
    c, fake = client([make_gemini_response(VALID)])
    call(c)
    cfg = fake.requests[0]["config"]
    assert cfg.temperature is None and cfg.top_p is None and cfg.top_k is None
    dumped = c.provider.request_for_record(fake.requests[0])["config"]
    assert not {"temperature", "top_p", "top_k"} & set(dumped)


def test_thoughts_are_not_requested_back():
    c, fake = client([make_gemini_response(VALID)])
    call(c)
    assert fake.requests[0]["config"].thinking_config.include_thoughts is None


@pytest.mark.parametrize("level", ["minimal", "low", "medium", "high", "xhigh"])
def test_every_configured_thinking_level_is_a_valid_sdk_level(level):
    c, fake = client([make_gemini_response(VALID)], thinking_level=level)
    call(c)
    assert fake.requests[0]["config"].thinking_config.thinking_level.value == level.upper()


def test_the_record_holds_a_json_safe_copy_of_what_was_sent():
    c, _ = client([make_gemini_response(VALID)])
    _, rec = call(c)
    json.dumps(rec.request)
    assert rec.provider == "gemini"
    assert rec.request["model"] == "gemini-3.8-flash"
    assert rec.request["contents"] == [{"role": "user", "parts": [{"text": "USER"}]}]
    assert rec.request["config"]["system_instruction"] == "SYS"
    assert rec.request["config"]["thinking_config"]["thinking_level"] == "HIGH"
    assert rec.request["config"]["response_json_schema"]["required"]


# --- the schema ------------------------------------------------------------------------------------

def all_keys(node, names_are_keys=False):
    """Every keyword used in a schema (property names and $defs names are not keywords)."""
    keys = set()
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("properties", "$defs") and isinstance(v, dict):
                for sub in v.values():
                    keys |= all_keys(sub)
                keys.add(k)
            else:
                keys.add(k)
                keys |= all_keys(v)
    elif isinstance(node, list):
        for v in node:
            keys |= all_keys(v)
    return keys


@pytest.mark.parametrize("role", ["advocate", "judge"])
def test_the_schema_sent_uses_only_keywords_gemini_supports(role):
    out = to_gemini_schema(export_json_schema(role))
    assert all_keys(out) <= GEMINI_SCHEMA_KEYS


def test_unsupported_keywords_are_dropped_and_names_are_kept():
    schema = {
        "type": "object",
        "default": 1,
        "examples": [1],
        "minLength": 2,
        "uniqueItems": True,
        "properties": {"title": {"type": "string", "pattern": "x", "maxLength": 4}, "default": {"type": "integer"}},
        "$defs": {"enum": {"type": "string", "minLength": 1}},
    }
    out = to_gemini_schema(schema)
    assert out == {
        "type": "object",
        "properties": {"title": {"type": "string"}, "default": {"type": "integer"}},
        "$defs": {"enum": {"type": "string"}},
    }
    assert "default" in schema  # the original is untouched


def test_a_ref_node_keeps_only_dollar_keys():
    out = to_gemini_schema({"$ref": "#/$defs/A", "description": "x", "title": "T"})
    assert out == {"$ref": "#/$defs/A"}


def test_array_limits_are_kept_because_gemini_supports_them():
    out = to_gemini_schema(export_json_schema("advocate"))
    assert out["properties"]["arguments"]["minItems"] == 3
    assert out["properties"]["arguments"]["maxItems"] == 3
    assert to_gemini_schema(export_json_schema("judge"))["properties"]["reasons"]["minItems"] == 2


def test_tags_and_verdicts_stay_as_enums_and_additional_properties_stay_false():
    adv = to_gemini_schema(export_json_schema("advocate"))
    assert adv["$defs"]["ArgumentPoint"]["properties"]["evidence"]["items"]["enum"][:2] == ["F1", "F2"]
    assert adv["additionalProperties"] is False
    judge = to_gemini_schema(export_json_schema("judge"))
    assert judge["$defs"]["Verdict"]["enum"] == ["JUSTIFIED", "NOT JUSTIFIED"]


# --- finish reasons -> failed attempts ---------------------------------------------------------------

def test_stop_is_ok_and_max_tokens_is_max_tokens():
    assert map_gemini_finish("STOP") == "ok"
    assert map_gemini_finish("MAX_TOKENS") == "max_tokens"


@pytest.mark.parametrize("reason", sorted(GEMINI_REFUSAL_REASONS))
def test_blocks_count_as_refusals(reason):
    assert map_gemini_finish(reason) == "refusal"


@pytest.mark.parametrize("reason", [r.value for r in types.FinishReason])
def test_every_sdk_finish_reason_maps_to_a_known_outcome(reason):
    """Including values added in future SDKs: unknown ones become other_stop, never ok."""
    outcome = map_gemini_finish(reason)
    assert outcome in ("ok", "max_tokens", "refusal", "other_stop")
    assert (outcome == "ok") == (reason == "STOP")


def test_missing_or_unknown_finish_reason_is_not_ok():
    assert map_gemini_finish(None) == "other_stop"
    assert map_gemini_finish("SOMETHING_NEW") == "other_stop"


@pytest.mark.parametrize("reason,outcome", [
    ("SAFETY", "refusal"), ("RECITATION", "refusal"), ("PROHIBITED_CONTENT", "refusal"),
    ("BLOCKLIST", "refusal"), ("SPII", "refusal"), ("MAX_TOKENS", "max_tokens"),
    ("OTHER", "other_stop"), ("LANGUAGE", "other_stop"), ("MALFORMED_RESPONSE", "other_stop"),
    ("MISSING_THOUGHT_SIGNATURE", "other_stop"),
])
def test_a_response_with_a_bad_finish_reason_is_a_failed_attempt(reason, outcome):
    c, _ = client([make_gemini_response(VALID, finish_reason=reason)])
    _, rec = call(c)
    assert rec.outcome == outcome and rec.stop_reason == reason
    assert reason in rec.validation_error


def test_the_finish_message_is_added_to_the_problem():
    resp = make_gemini_response(None, finish_reason="SAFETY")
    resp.candidates[0].finish_message = "blocked for harassment"
    assert "blocked for harassment" in PROVIDER.interpret(resp).problem


def test_a_blocked_prompt_has_no_candidates_and_is_a_refusal():
    resp = make_gemini_response(None, no_candidates=True, block_reason="SAFETY")
    reply = PROVIDER.interpret(resp)
    assert reply.outcome == "refusal" and reply.text is None
    assert reply.stop_reason == "PROMPT_BLOCKED:SAFETY"
    assert "prompt was blocked" in reply.problem


def test_no_candidates_and_no_block_reason_is_a_failed_attempt():
    reply = PROVIDER.interpret(make_gemini_response(None, no_candidates=True))
    assert reply.outcome == "other_stop" and "no candidates" in reply.problem


def test_a_missing_finish_reason_fails_the_attempt():
    resp = make_gemini_response(VALID, finish_reason=None)
    assert PROVIDER.interpret(resp).outcome == "other_stop"


# --- reading a response -----------------------------------------------------------------------------------

def test_usage_ids_and_model_are_recorded_including_thinking_tokens():
    resp = make_gemini_response(VALID, prompt_tokens=1234, candidate_tokens=567, thoughts_tokens=890,
                                model_version="gemini-3.8-flash-001", response_id="resp_abc")
    c, _ = client([resp])
    _, rec = call(c)
    assert (rec.input_tokens, rec.output_tokens, rec.thinking_tokens) == (1234, 567, 890)
    assert rec.model == "gemini-3.8-flash-001" and rec.request_id == "resp_abc"
    assert rec.outcome == "ok" and rec.text == json.dumps(VALID)
    assert rec.latency_s >= 0 and rec.timestamp.endswith("+00:00")
    json.dumps(rec.model_dump(mode="json"))


def test_missing_usage_counts_as_zero():
    resp = make_gemini_response(VALID, thoughts_tokens=None)
    resp.usage_metadata = None
    reply = PROVIDER.interpret(resp)
    assert (reply.input_tokens, reply.output_tokens, reply.thinking_tokens) == (0, 0, 0)


def test_cached_tokens_are_recorded():
    resp = make_gemini_response(VALID)
    resp.usage_metadata.cached_content_token_count = 77
    assert PROVIDER.interpret(resp).cache_read_input_tokens == 77


def test_reply_text_joins_parts_and_skips_thought_parts():
    parts = [types.Part(text="hidden reasoning", thought=True), types.Part(text='{"x":'), types.Part(text=" 1}")]
    reply = PROVIDER.interpret(make_gemini_response(None, parts=parts))
    assert reply.text == '{"x": 1}'


def test_raw_response_is_json_safe_and_leaves_out_http_details():
    reply = PROVIDER.interpret(make_gemini_response(VALID))
    json.dumps(reply.raw)
    assert "sdk_http_response" not in reply.raw and "parsed" not in reply.raw
    assert reply.raw["candidates"][0]["finish_reason"] == "STOP"


# --- errors -----------------------------------------------------------------------------------------------------

def test_a_gemini_api_error_is_recorded_not_raised():
    err = errors.ClientError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    c, _ = client([err])
    response, rec = call(c)
    assert response is None and rec.outcome == "api_error" and rec.response is None
    assert "ClientError" in rec.validation_error and rec.provider == "gemini"


def test_a_bug_in_our_code_is_not_swallowed_as_a_gemini_api_error():
    c, _ = client([KeyError("bug")])
    with pytest.raises(KeyError):
        call(c)


def test_real_client_needs_the_key_and_is_not_built_when_a_fake_is_given(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY is not set"):
        GeminiProvider(GEMINI_SETTINGS).make_create()
    c, _ = client([make_gemini_response(VALID)])
    call(c)  # no key needed: the fake is used


# --- replaying the model's turn in a retry (thought signatures) -------------------------------------------

from pydantic import BaseModel, field_validator  # noqa: E402


class Box(BaseModel):
    n: int

    @field_validator("n")
    @classmethod
    def positive(cls, v):
        if v <= 0:
            raise ValueError("must be positive")
        return v


def signed_response(payload):
    parts = [
        types.Part(text="thinking...", thought=True, thought_signature=b"SIG-THOUGHT"),
        types.Part(text=json.dumps(payload), thought_signature=b"SIG-ANSWER"),
    ]
    return make_gemini_response(None, parts=parts)


def test_the_models_turn_is_replayed_unchanged_with_its_signatures():
    first = signed_response({"n": -1})
    c, fake = client([first, make_gemini_response({"n": 2})])
    parsed, records = c.generate(agent="t", system="S", user="U", schema=export_json_schema("advocate"),
                                 validate=Box.model_validate)
    assert parsed.n == 2 and [r.outcome for r in records] == ["invalid", "ok"]
    contents = fake.requests[1]["contents"]
    assert [c_.role for c_ in contents] == ["user", "model", "user"]
    replayed = contents[1]
    assert replayed == first.candidates[0].content  # exactly what the API returned
    assert [p.thought_signature for p in replayed.parts] == [b"SIG-THOUGHT", b"SIG-ANSWER"]
    assert [p.thought for p in replayed.parts] == [True, None]
    assert "n: must be positive" in contents[2].parts[0].text
    # the error is shown as the next user turn, and the record kept what was sent
    assert records[1].request["contents"][1]["parts"][1]["thought_signature"] is not None
    assert len(records[0].request["contents"]) == 1


def test_a_replayed_turn_without_a_role_gets_the_model_role():
    resp = make_gemini_response(None, parts=[types.Part(text="x")])
    resp.candidates[0].content.role = None
    assert PROVIDER.assistant_message(resp).role == "model"


def test_a_reply_with_no_content_is_replayed_as_empty_model_text():
    resp = make_gemini_response(None, finish_reason="STOP")
    assert PROVIDER.assistant_message(resp).role == "model"


def test_a_bad_finish_reason_is_resent_unchanged_and_not_replayed():
    c, fake = client([make_gemini_response(None, finish_reason="SAFETY"), make_gemini_response({"n": 1})])
    parsed, records = c.generate(agent="t", system="S", user="U", schema=export_json_schema("advocate"),
                                 validate=Box.model_validate)
    assert [r.outcome for r in records] == ["refusal", "ok"]
    assert fake.requests[1]["contents"] == fake.requests[0]["contents"]


# --- regression: the real client must stay alive (found in the first live run) -----------------------------

def test_the_real_client_is_kept_alive_and_built_from_config_and_key(monkeypatch):
    import gc

    import google.genai as genai

    made = {}

    class FakeClient:
        closed = False

        def __init__(self, **kwargs):
            made.update(kwargs)
            self.models = type("M", (), {"generate_content": staticmethod(lambda **k: "ok")})()

        def __del__(self):  # the real Client closes its HTTP client here
            FakeClient.closed = True

    monkeypatch.setattr(genai, "Client", FakeClient)
    monkeypatch.setenv("GEMINI_API_KEY", "key-for-" + "this-test")
    provider = GeminiProvider(GEMINI_SETTINGS)
    create = provider.make_create()
    gc.collect()
    assert FakeClient.closed is False, "the client was garbage-collected while its method is still in use"
    assert create() == "ok"
    assert made["api_key"] == "key-for-this-test"
    assert made["http_options"].timeout == 300_000
    assert made["http_options"].retry_options.attempts == 1  # retries are ours (llm.py), so each is recorded
