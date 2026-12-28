"""The OpenRouter provider: request, reply, errors, reasoning on retries, cost. No network."""
import json

import httpx
import pytest
from helpers import OPENROUTER_SETTINGS, RATE, FakeCreate, make_openrouter_body
from test_advocates import VALID, fixture

from tribunal.agents import run_advocate
from tribunal.llm import LLMClient, StructuredOutputFailed
from tribunal.providers import OPENROUTER_URL, OpenRouterError, OpenRouterProvider, get_provider
from tribunal.schemas import export_json_schema
from tribunal.storage import usage

SCHEMA = export_json_schema("judge")


def client(replies, **overrides):
    fake = FakeCreate(replies)
    return LLMClient({**OPENROUTER_SETTINGS, **RATE, **overrides}, create=fake, sleep=lambda s: None), fake


def call(c):
    return c.call(system="SYS", messages=[c.provider.user_message("USER")], schema=SCHEMA, agent="tyrion")[1]


def error_body(code, error_type=None, **meta):
    return {"error": {"code": code, "message": "it broke", "metadata": {**({"error_type": error_type} if error_type else {}), **meta}}}


# --- the request ---------------------------------------------------------------------------------

def test_the_request_asks_for_strict_json_reasoning_and_a_price_cap():
    c, fake = client([make_openrouter_body(VALID)], reasoning_effort="medium")
    call(c)
    r = fake.requests[0]
    assert r["reasoning"] == {"effort": "medium"} and r["max_tokens"] == 16000
    assert r["response_format"]["type"] == "json_schema" and r["response_format"]["json_schema"]["strict"] is True
    assert r["provider"] == {"require_parameters": True, "max_price": {"prompt": 1.0, "completion": 5.0}}
    assert r["messages"] == [{"role": "system", "content": "SYS"}, {"role": "user", "content": "USER"}]


def test_no_other_model_can_ever_answer():
    c, fake = client([make_openrouter_body(VALID)])
    call(c)
    assert fake.requests[0]["model"] == "vendor-a/model-a"
    assert not {"models", "route", "plugins", "user"} & set(fake.requests[0])


def test_strict_mode_gets_a_schema_every_model_accepts():
    c, fake = client([make_openrouter_body(VALID)])
    call(c)
    schema = fake.requests[0]["response_format"]["json_schema"]["schema"]
    assert "minItems" not in json.dumps(schema)

    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                yield node
            for v in node.values():
                yield from objects(v)
        elif isinstance(node, list):
            for v in node:
                yield from objects(v)

    found = list(objects(schema))
    assert found and all(o["additionalProperties"] is False and set(o["required"]) == set(o["properties"]) for o in found)


# --- the reply -----------------------------------------------------------------------------------

def test_tokens_cost_and_host_are_recorded():
    c, _ = client([make_openrouter_body(VALID, prompt_tokens=200, output_tokens=60, reasoning_tokens=40, cost=0.0123)])
    rec = call(c)
    assert (rec.input_tokens, rec.output_tokens, rec.thinking_tokens) == (200, 60, 40)  # reasoning is not counted twice
    assert rec.cost_usd == 0.0123 and rec.host == "HostCo" and rec.request_id == "gen-test"
    assert usage([rec, rec])["cost_usd"] == 0.0246


def test_a_missing_cost_counts_as_the_full_estimate_and_says_so():
    c, fake = client([make_openrouter_body(VALID, cost=None), make_openrouter_body(VALID, cost=0.0)])
    rec = call(c)
    assert rec.cost_source == "estimated" and rec.cost_usd == round(c.provider.estimate_cost(fake.requests[0]), 8) > 0.05
    rec = call(c)
    assert rec.cost_source == "reported" and rec.cost_usd == 0.0


@pytest.mark.parametrize("finish,outcome", [
    ("stop", "ok"), ("length", "max_tokens"), ("content_filter", "refusal"), ("error", "other_stop"),
    ("tool_calls", "other_stop"), (None, "other_stop"), ("something_new", "other_stop"),
])
def test_finish_reasons_map_like_the_other_providers(finish, outcome):
    c, _ = client([make_openrouter_body(VALID, finish_reason=finish)])
    rec = call(c)
    assert rec.outcome == outcome and bool(rec.validation_error) == (outcome != "ok")


def test_a_refusal_message_is_a_refusal_even_with_a_normal_stop():
    c, _ = client([make_openrouter_body(None, message={"refusal": "I cannot help"})])
    rec = call(c)
    assert rec.outcome == "refusal" and "I cannot help" in rec.validation_error


def test_an_empty_reply_is_a_failed_attempt_and_the_prompt_is_sent_again():
    c, fake = client([make_openrouter_body(None), make_openrouter_body(VALID)])
    result = run_advocate("tyrion", c)
    assert [r.outcome for r in result.records] == ["other_stop", "ok"]
    assert fake.requests[1]["messages"] == fake.requests[0]["messages"]  # no empty assistant turn
    c, _ = client([{"id": "x", "choices": []}])
    assert call(c).outcome == "other_stop"


# --- reasoning goes back unchanged on a retry -----------------------------------------------------

DETAILS = [{"type": "reasoning.encrypted", "data": "b64==", "id": "r1", "format": "x", "index": 0},
           {"type": "reasoning.text", "text": "hm", "signature": "sig", "index": 1}]


def test_reasoning_details_are_replayed_unchanged():
    bad = make_openrouter_body(fixture("invalid_advocate_2_arguments.json"),
                               message={"reasoning_details": DETAILS, "reasoning": "hm"})
    c, fake = client([bad, make_openrouter_body(VALID)])
    run_advocate("tyrion", c)
    assistant = fake.requests[1]["messages"][2]
    assert assistant["role"] == "assistant" and assistant["reasoning_details"] == DETAILS
    assert "reasoning" not in assistant and assistant["content"] == bad["choices"][0]["message"]["content"]


def test_plain_reasoning_text_is_replayed_when_there_are_no_blocks():
    bad = make_openrouter_body(fixture("invalid_advocate_2_arguments.json"), message={"reasoning": "plain"})
    c, fake = client([bad, make_openrouter_body(VALID)])
    run_advocate("tyrion", c)
    assert fake.requests[1]["messages"][2]["reasoning"] == "plain"


# --- HTTP and errors, through the real create function --------------------------------------------

def over_http(monkeypatch, *answers, **overrides):
    """A client whose real ``create`` talks to a fake transport. Returns (client, sent, waits)."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-value")
    sent, waits, queue = [], [], list(answers)

    def handler(request):
        sent.append(request)
        a = queue.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    settings = {**OPENROUTER_SETTINGS, **RATE, **overrides}
    create = OpenRouterProvider(settings).make_create(transport=httpx.MockTransport(handler))
    return LLMClient(settings, create=create, sleep=waits.append), sent, waits


def test_the_call_goes_to_openrouter_with_the_key_in_the_header_only(monkeypatch):
    c, sent, _ = over_http(monkeypatch, httpx.Response(200, json=make_openrouter_body(VALID)))
    rec = call(c)
    assert rec.outcome == "ok" and str(sent[0].url) == OPENROUTER_URL
    assert sent[0].headers["authorization"] == "Bearer test-key-value"
    assert "test-key-value" not in rec.model_dump_json() and json.loads(sent[0].content)["model"] == "vendor-a/model-a"
    assert not {"http-referer", "x-title"} & set(sent[0].headers)  # nothing about us is sent


def test_without_a_key_nothing_is_sent(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY is not set"):
        get_provider(OPENROUTER_SETTINGS).make_create()


@pytest.mark.parametrize("first", [
    httpx.Response(429, json=error_body(429, "rate_limit_exceeded"), headers={"Retry-After": "7"}),
    httpx.Response(503, json=error_body(503, "provider_overloaded"), headers={"Retry-After": "7"}),
    httpx.Response(200, json=error_body(502, "provider_unavailable"), headers={"Retry-After": "7"}),
    httpx.Response(200, json=make_openrouter_body("half", finish_reason="error") | {
        "choices": [{"finish_reason": "error", "message": {"content": "half"}, **error_body(504, "timeout")}]},
        headers={"Retry-After": "7"}),
    httpx.Response(502, text="<html>bad gateway</html>", headers={"Retry-After": "7"}),
    httpx.Response(402, json=error_body(402, limit_source="openrouter_in_flight_budget"), headers={"Retry-After": "7"}),
])
def test_temporary_errors_wait_as_long_as_the_server_asks_also_inside_a_200(monkeypatch, first):
    c, sent, waits = over_http(monkeypatch, first, httpx.Response(200, json=make_openrouter_body(VALID)))
    rec = call(c)
    assert rec.outcome == "ok" and rec.rate_limit_retries == 1 and len(sent) == 2 and waits[0] >= 7


@pytest.mark.parametrize("answer", [
    httpx.Response(400, json=error_body(400, "invalid_request")),
    httpx.Response(401, json=error_body(401, "authentication")),
    httpx.Response(402, json=error_body(402, "payment_required")),
    httpx.Response(403, json=error_body(403, limit_source="openrouter_key_limit")),
    httpx.Response(404, json=error_body(404, "not_found")),
])
def test_errors_that_waiting_cannot_fix_stop_at_once(monkeypatch, answer):
    c, sent, waits = over_http(monkeypatch, answer)
    rec = call(c)
    assert rec.outcome == "api_error" and "it broke" in rec.validation_error and len(sent) == 1 and not waits


@pytest.mark.parametrize("status,body,outcome", [
    (403, error_body(403, "content_policy_violation"), "refusal"),
    (403, error_body(403, "refusal"), "refusal"),
    (403, error_body(403, flagged_input="x", reasons=["violence"]), "refusal"),
    (400, error_body(400, "max_tokens_exceeded"), "max_tokens"),
    (200, error_body(403, "content_policy_violation"), "refusal"),
])
def test_a_content_filter_or_cut_off_reported_as_an_error_is_a_failed_attempt(monkeypatch, status, body, outcome):
    ok = httpx.Response(200, json=make_openrouter_body(VALID))
    c, sent, waits = over_http(monkeypatch, httpx.Response(status, json=body), ok)
    result = run_advocate("tyrion", c)
    assert [r.outcome for r in result.records] == [outcome, "ok"] and not waits
    assert sent[0].content == sent[1].content  # the same messages again


def test_a_timeout_is_waited_out(monkeypatch):
    c, sent, waits = over_http(monkeypatch, httpx.ReadTimeout("slow"), httpx.Response(200, json=make_openrouter_body(VALID)))
    assert call(c).outcome == "ok" and len(waits) == 1


def test_an_api_error_ends_the_agent(monkeypatch):
    c, _, _ = over_http(monkeypatch, httpx.Response(401, json=error_body(401)))
    with pytest.raises(StructuredOutputFailed, match="401"):
        run_advocate("tyrion", c)


def test_the_error_keeps_the_cost_of_partial_output():
    from tribunal.providers import openrouter_check

    with pytest.raises(OpenRouterError) as info:
        openrouter_check(200, {}, {**error_body(502), "usage": {"cost": 0.004}})
    assert info.value.cost_usd == 0.004 and info.value.status == 502


def test_an_openrouter_key_never_reaches_a_run_file(monkeypatch):
    from tribunal.storage import KeyInRunFile, _check_no_keys, redact_keys

    shaped = "sk" + "-or-v1-" + "a1" * 32
    with pytest.raises(KeyInRunFile):
        _check_no_keys(f"x {shaped}")
    monkeypatch.setenv("OPENROUTER_API_KEY", "an-odd-looking-key")
    with pytest.raises(KeyInRunFile):
        _check_no_keys("x an-odd-looking-key")
    assert redact_keys(f"{shaped} an-odd-looking-key") == "*** ***"


# --- the pinned host (Session 11) ------------------------------------------------------------------

def test_a_pinned_host_is_the_only_one_allowed():
    c, fake = client([make_openrouter_body(VALID)], host="fireworks")
    call(c)
    assert fake.requests[0]["provider"] == {"require_parameters": True, "max_price": {"prompt": 1.0, "completion": 5.0},
                                            "only": ["fireworks"], "allow_fallbacks": False}


def test_when_the_pinned_host_is_down_the_call_fails_and_is_recorded():
    down = OpenRouterError(503, "no available provider")
    c, fake = client([down] * 5, host="fireworks")
    rec = call(c)
    assert rec.outcome == "api_error" and rec.rate_limit_retries == 4 and "no available provider" in rec.validation_error
    assert all(r["provider"]["only"] == ["fireworks"] for r in fake.requests)  # no wait ever moves to another host
