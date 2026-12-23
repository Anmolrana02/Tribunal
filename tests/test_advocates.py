"""The four advocates, with the LLM mocked (no network). Session 2 fixtures are the replies."""
import json
from pathlib import Path

import pytest
from helpers import SETTINGS, FakeCreate, make_message

from tribunal.agents import AdvocateFailed, run_advocate, run_advocates
from tribunal.assets import ADVOCATE_SLUGS
from tribunal.llm import LLMClient

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


VALID = fixture("valid_advocate.json")


def client(replies, **overrides):
    fake = FakeCreate(replies)
    return LLMClient({**SETTINGS, **overrides}, create=fake), fake


# --- 1. a valid reply on the first try passes ---------------------------------------

def test_valid_reply_on_the_first_try_passes():
    c, fake = client([make_message(VALID)])
    result = run_advocate("jon_snow", c)
    assert len(fake.requests) == 1 and result.retries == 0
    assert result.output.position == VALID["position"]
    assert result.output.agent.slug == "jon_snow" and result.output.agent.side == "Defense"
    assert len(result.output.arguments) == 3
    assert result.records[0].outcome == "ok"
    assert result.records[0].parsed["agent"]["name"] == "Jon Snow"


def test_the_prompt_sent_is_the_advocates_own_prompt():
    from tribunal.prompts import build_advocate_prompt

    c, fake = client([make_message(VALID)])
    run_advocate("Grey Worm", c)
    p = build_advocate_prompt("grey_worm")
    sent = fake.requests[0]
    assert sent["system"] == p.system
    assert sent["messages"] == [{"role": "user", "content": p.user}]
    assert "Prosecution" in sent["system"]


# --- 2. invalid then valid: the retry carries the validation error -------------------

def test_invalid_then_valid_retries_and_sends_the_error():
    c, fake = client([make_message(fixture("invalid_advocate_unknown_fact_F9.json")), make_message(VALID)])
    result = run_advocate("tyrion", c)
    assert result.retries == 1 and len(fake.requests) == 2
    assert [r.outcome for r in result.records] == ["invalid", "ok"]
    retry_turn = fake.requests[1]["messages"][-1]
    assert retry_turn["role"] == "user"
    assert "arguments[1].evidence[0]: cites unknown fact 'F9'" in retry_turn["content"]
    assert fake.requests[1]["messages"][1]["role"] == "assistant"  # its own bad reply is shown back
    assert result.output.agent.slug == "tyrion"


@pytest.mark.parametrize("bad,expected", [
    ("invalid_advocate_2_arguments.json", "arguments: needs at least 3 items"),
    ("invalid_advocate_closing_121_words.json", "closing: has 121 words"),
    ("invalid_advocate_argument_no_fid.json", "must cite at least one agreed fact"),
    ("invalid_advocate_missing_field.json", "doubt: required field is missing"),
])
def test_each_kind_of_bad_output_is_corrected_through_the_retry(bad, expected):
    c, fake = client([make_message(fixture(bad)), make_message(VALID)])
    run_advocate("daenerys", c)
    assert expected in fake.requests[1]["messages"][-1]["content"]


# --- 3. always invalid: AdvocateFailed after the limit, with all CallRecords ---------

def test_always_invalid_raises_advocate_failed_after_the_limit():
    bad = make_message(fixture("invalid_advocate_closing_121_words.json"))
    c, fake = client([bad, bad, bad, bad])
    with pytest.raises(AdvocateFailed) as info:
        run_advocate("jon_snow", c)
    err = info.value
    assert len(fake.requests) == 3  # the first try plus 2 retries
    assert err.slug == "jon_snow"
    assert [r.attempt for r in err.records] == [1, 2, 3]
    assert all(r.outcome == "invalid" for r in err.records)
    assert all(r.request and r.response and r.validation_error for r in err.records)
    assert "no valid output after 3 attempts" in str(err) and "closing" in str(err)
    json.dumps([r.model_dump(mode="json") for r in err.records])  # can be saved to the run record


# --- 4. a refusal or max_tokens stop counts as a failed attempt ----------------------

@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_a_bad_stop_is_a_failed_attempt_then_a_valid_reply_passes(stop):
    c, fake = client([make_message(None, stop_reason=stop), make_message(VALID)])
    result = run_advocate("jon_snow", c)
    assert [r.outcome for r in result.records] == [stop, "ok"]
    assert result.retries == 1


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_only_bad_stops_raise_advocate_failed_with_all_records(stop):
    c, fake = client([make_message(VALID, stop_reason=stop)] * 3)
    with pytest.raises(AdvocateFailed) as info:
        run_advocate("grey_worm", c)
    assert len(fake.requests) == 3
    assert [r.outcome for r in info.value.records] == [stop] * 3
    assert stop in str(info.value)


def test_a_refusal_never_switches_model():
    c, fake = client([make_message(None, stop_reason="refusal"), make_message(VALID)])
    run_advocate("jon_snow", c)
    assert {r["model"] for r in fake.requests} == {"claude-sonnet-5-5"}
    assert all("fallbacks" not in r and "betas" not in r for r in fake.requests)


# --- 5. config values reach the API call ---------------------------------------------

def test_config_model_effort_and_max_tokens_reach_the_api():
    c, fake = client([make_message(VALID)], model="claude-model-from-config", effort="medium", max_tokens=777)
    run_advocate("jon_snow", c)
    sent = fake.requests[0]
    assert sent["model"] == "claude-model-from-config"
    assert sent["output_config"]["effort"] == "medium"
    assert sent["max_tokens"] == 777


def test_the_retry_limit_comes_from_config():
    bad = make_message(fixture("invalid_advocate_2_arguments.json"))
    c, fake = client([bad] * 10, max_validation_retries=1)
    with pytest.raises(AdvocateFailed):
        run_advocate("jon_snow", c)
    assert len(fake.requests) == 2


def test_the_repo_config_is_what_a_default_client_uses():
    c = LLMClient(create=FakeCreate([make_message(VALID)]))
    run_advocate("jon_snow", c)
    sent = c._create.requests[0]
    assert (sent["model"], sent["output_config"]["effort"], sent["max_tokens"]) == ("claude-sonnet-5-5", "high", 16000)


# --- all four, separately -------------------------------------------------------------

def marked(slug: str) -> dict:
    out = json.loads(json.dumps(VALID))
    out["position"] = f"MARK-{slug.upper()} the killing was justified as a last resort."
    return out


def test_run_advocates_gives_four_valid_arguments_in_order():
    c, fake = client([make_message(marked(s)) for s in ADVOCATE_SLUGS])
    results = run_advocates(c)
    assert list(results) == list(ADVOCATE_SLUGS)
    assert [r.output.agent.slug for r in results.values()] == list(ADVOCATE_SLUGS)
    assert [r.output.agent.side for r in results.values()] == ["Defense", "Defense", "Prosecution", "Prosecution"]
    assert len(fake.requests) == 4


def test_no_advocate_ever_sees_another_advocates_argument():
    c, fake = client([make_message(marked(s)) for s in ADVOCATE_SLUGS])
    run_advocates(c)
    for i, request in enumerate(fake.requests):
        seen = json.dumps(request)
        for slug in ADVOCATE_SLUGS:
            assert f"MARK-{slug.upper()}" not in seen, f"request {i} contains {slug}'s argument"
    assert len({r["system"] for r in fake.requests}) == 4
    assert len({json.dumps(r["messages"]) for r in fake.requests}) == 1  # same charge sheet for all


def test_a_failing_advocate_keeps_the_ones_that_already_succeeded():
    bad = make_message(fixture("invalid_advocate_2_arguments.json"))
    c, _ = client([make_message(marked("jon_snow")), bad, bad, bad])
    with pytest.raises(AdvocateFailed) as info:
        run_advocates(c)
    assert info.value.slug == "tyrion"
    assert list(info.value.completed) == ["jon_snow"]


# --- live (real API; costs money; skipped unless run with -m live) ---------------------

@pytest.mark.live
def test_live_one_advocate_gives_a_valid_argument():
    result = run_advocate("jon_snow", LLMClient())
    assert len(result.output.arguments) == 3
    assert result.records[-1].outcome == "ok"
