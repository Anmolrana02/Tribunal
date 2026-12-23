"""429 / temporary server errors: backoff and recording, apart from the validation retries."""
import json

import pytest
from helpers import RATE, FakeCreate
from test_advocates import VALID, fixture

from tribunal.agents import run_advocate
from tribunal.llm import LLMClient, StructuredOutputFailed
from tribunal.providers import NETWORK_ATTEMPTS, RETRYABLE_STATUS


def make(kit, replies, **overrides):
    sleeps: list[float] = []
    fake = FakeCreate(replies)
    c = LLMClient(kit.settings_with(**{**RATE, **overrides}), create=fake, sleep=sleeps.append)
    return c, fake, sleeps


def call(c, kit):
    return c.call(system="s", messages=[c.provider.user_message("u")], schema={"type": "object"}, agent="jon_snow")


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504, 408])
def test_a_temporary_error_is_waited_out_and_recorded(kit, status):
    c, fake, sleeps = make(kit, [kit.status_error(status), kit.reply(VALID)])
    _, record = call(c, kit)
    assert record.outcome == "ok" and record.attempt == 1  # not a validation retry
    assert len(fake.requests) == 2 and len(sleeps) == 1
    assert record.rate_limit_retries == 1
    assert record.rate_limit_events[0]["status"] == status
    assert record.rate_limit_events[0]["wait_s"] == round(sleeps[0], 3)
    assert "APIError" in record.rate_limit_events[0]["error"] or "Error" in record.rate_limit_events[0]["error"]
    json.dumps(record.model_dump(mode="json"))


def test_a_connection_error_is_waited_out_too(kit):
    c, fake, sleeps = make(kit, [kit.api_error(), kit.reply(VALID)])
    _, record = call(c, kit)
    assert record.outcome == "ok" and record.rate_limit_retries == 1 and len(sleeps) == 1


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_a_bad_request_or_key_is_not_retried(kit, status):
    c, fake, sleeps = make(kit, [kit.status_error(status), kit.reply(VALID)])
    response, record = call(c, kit)
    assert response is None and record.outcome == "api_error"
    assert len(fake.requests) == 1 and sleeps == [] and record.rate_limit_retries == 0


def test_after_the_limit_it_fails_as_an_api_error_with_every_wait_recorded(kit):
    c, fake, sleeps = make(kit, [kit.status_error(429)] * 10)
    response, record = call(c, kit)
    assert response is None and record.outcome == "api_error"
    assert len(fake.requests) == 5 and len(sleeps) == 4  # the first try plus 4 waits
    assert record.rate_limit_retries == 4 and len(record.rate_limit_events) == 4
    assert "429" in record.validation_error or "status error" in record.validation_error


def test_the_limit_comes_from_config(kit):
    c, fake, sleeps = make(kit, [kit.status_error(503)] * 10, max_rate_limit_retries=1)
    call(c, kit)
    assert len(fake.requests) == 2 and len(sleeps) == 1


def test_without_the_setting_there_are_no_waits(kit):
    fake = FakeCreate([kit.status_error(429), kit.reply(VALID)])
    c = LLMClient(kit.settings, create=fake, sleep=lambda s: pytest.fail("must not wait"))
    assert call(c, kit)[1].outcome == "api_error" and len(fake.requests) == 1


def test_backoff_grows_with_jitter_and_is_capped(kit):
    c, _, sleeps = make(kit, [kit.status_error(429)] * 10, max_rate_limit_retries=6, backoff_base_s=2, backoff_max_s=10)
    call(c, kit)
    ceilings = [2, 4, 8, 10, 10, 10]
    assert len(sleeps) == 6
    for wait, ceiling in zip(sleeps, ceilings):
        assert ceiling * 0.5 <= wait <= ceiling


def test_retry_after_is_honoured_but_capped(kit):
    c, _, sleeps = make(kit, [kit.status_error(429, retry_after="20"), kit.reply(VALID)])
    call(c, kit)
    assert sleeps[0] >= 20 and sleeps[0] <= 30
    c, _, sleeps = make(kit, [kit.status_error(429, retry_after="500"), kit.reply(VALID)])
    call(c, kit)
    assert sleeps[0] == 30  # never more than backoff_max_s
    c, _, sleeps = make(kit, [kit.status_error(429, retry_after="Wed, 21 Oct 2026 07:28:00 GMT"), kit.reply(VALID)])
    call(c, kit)
    assert 1 <= sleeps[0] <= 2  # a date is not parsed: our own backoff


def test_validation_retries_and_rate_limit_retries_are_counted_apart(kit):
    replies = [kit.status_error(429), kit.reply(fixture("invalid_advocate_2_arguments.json")),
               kit.status_error(503), kit.status_error(503), kit.reply(VALID)]
    c, fake, sleeps = make(kit, replies)
    result = run_advocate("jon_snow", c)
    assert [r.attempt for r in result.records] == [1, 2]
    assert [r.outcome for r in result.records] == ["invalid", "ok"]
    assert [r.rate_limit_retries for r in result.records] == [1, 2]
    assert len(fake.requests) == 5 and len(sleeps) == 3
    assert result.retries == 1  # validation retries only


def test_a_limit_that_runs_out_ends_the_agent_at_once_with_the_records(kit):
    c, fake, sleeps = make(kit, [kit.status_error(429)] * 10, max_rate_limit_retries=2)
    with pytest.raises(StructuredOutputFailed) as info:
        run_advocate("jon_snow", c)
    assert len(info.value.records) == 1 and info.value.records[0].rate_limit_retries == 2
    assert len(fake.requests) == 3


def test_a_bug_is_still_not_retried(kit):
    c, fake, sleeps = make(kit, [ValueError("a bug"), kit.reply(VALID)])
    with pytest.raises(ValueError):
        call(c, kit)
    assert sleeps == []


def test_the_sdks_own_hidden_retries_are_switched_off(monkeypatch):
    from tribunal.providers import AnthropicProvider, GeminiProvider
    from helpers import ANTHROPIC_KIT, GEMINI_KIT

    assert NETWORK_ATTEMPTS == 1 and {429, 503, 529} <= RETRYABLE_STATUS and 400 not in RETRYABLE_STATUS
    import anthropic

    seen = {}

    class FakeAnthropic:
        def __init__(self, **kw):
            seen["anthropic"] = kw
            self.messages = type("M", (), {"create": staticmethod(lambda **k: None)})()

    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic)
    AnthropicProvider(ANTHROPIC_KIT.settings).make_create()
    assert seen["anthropic"]["max_retries"] == 0

    from google import genai

    class FakeGenai:
        def __init__(self, **kw):
            seen["gemini"] = kw
            self.models = type("M", (), {"generate_content": staticmethod(lambda **k: None)})()

    monkeypatch.setattr(genai, "Client", FakeGenai)
    monkeypatch.setenv("GEMINI_API_KEY", "x" * 12)
    GeminiProvider(GEMINI_KIT.settings).make_create()
    assert seen["gemini"]["http_options"].retry_options.attempts == 1
