"""The three judges, with the LLM mocked (no network), against both providers.

Tests that take ``kit`` run once per provider.
"""
import inspect
import json
from pathlib import Path

import pytest
from helpers import FakeCreate, advocate_outputs

from tribunal.agents import JudgeFailed, JudgeResult, run_judge, run_judges
from tribunal.assets import JUDGE_SLUGS
from tribunal.llm import LLMClient
from tribunal.prompts import build_judge_prompt
from tribunal.schemas import JudgeOutput

FIXTURES = Path(__file__).parent / "fixtures"
ARGS = advocate_outputs()
SEED = 2026


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


VALID = fixture("valid_judge.json")


def client(kit, replies, **overrides):
    fake = FakeCreate(replies)
    return LLMClient(kit.settings_with(**overrides), create=fake), fake


def marked(slug: str, verdict: str = "NOT JUSTIFIED") -> dict:
    out = json.loads(json.dumps(VALID))
    out["verdict"] = verdict
    out["main_principle"] = f"MARK-{slug.upper()} a principle taken from my own profile."
    return out


# --- 1. a valid reply passes ---------------------------------------------------------------------

def test_valid_reply_on_the_first_try_passes(kit):
    c, fake = client(kit, [kit.reply(VALID)])
    result = run_judge("judge_a_kant", ARGS, c, SEED)
    assert isinstance(result, JudgeResult) and isinstance(result.output, JudgeOutput)
    assert len(fake.requests) == 1 and result.retries == 0
    assert result.output.verdict.value == "NOT JUSTIFIED"
    assert result.output.agent.slug == "judge_a_kant" and result.output.agent.side == "Neutral"
    assert result.records[0].outcome == "ok" and result.records[0].agent == "judge_a_kant"
    assert result.records[0].parsed["agent"]["role"] == "judge"


def test_the_prompt_sent_is_that_judges_own_prompt_and_its_order_is_returned(kit):
    c, fake = client(kit, [kit.reply(VALID)])
    result = run_judge("judge_b_mill", ARGS, c, SEED)
    p = build_judge_prompt("judge_b_mill", ARGS, SEED)
    sent = fake.requests[0]
    assert kit.system_of(sent) == p.system
    assert kit.turns(sent) == [("user", p.user)]
    assert result.order == p.order and sorted(result.order) == sorted(ARGS)


def test_both_verdicts_are_accepted(kit):
    for verdict in ("JUSTIFIED", "NOT JUSTIFIED"):
        c, _ = client(kit, [kit.reply(marked("x", verdict))])
        assert run_judge("judge_c_arendt", ARGS, c, SEED).output.verdict.value == verdict


# --- 2. invalid then valid: the retry carries the validation error -------------------------------

def test_invalid_then_valid_retries_and_sends_the_error(kit):
    c, fake = client(kit, [kit.reply(fixture("invalid_judge_1_reason.json")), kit.reply(VALID)])
    result = run_judge("judge_a_kant", ARGS, c, SEED)
    assert result.retries == 1 and len(fake.requests) == 2
    assert [r.outcome for r in result.records] == ["invalid", "ok"]
    turns = kit.turns(fake.requests[1])
    assert [role for role, _ in turns] == ["user", "assistant", "user"]
    assert "reasons: needs at least 2 items" in turns[-1][1]
    assert kit.system_of(fake.requests[1]) == kit.system_of(fake.requests[0])


@pytest.mark.parametrize("bad,expected", [
    ("invalid_judge_reason_no_fid.json", "must cite at least one agreed fact"),
    ("invalid_judge_unknown_fact_F9.json", "unknown fact 'F9'"),
    ("invalid_judge_missing_field.json", "required field is missing"),
    ("invalid_judge_empty_field.json", "empty"),
])
def test_each_kind_of_bad_output_is_corrected_through_the_retry(kit, bad, expected):
    c, fake = client(kit, [kit.reply(fixture(bad)), kit.reply(VALID)])
    run_judge("judge_b_mill", ARGS, c, SEED)
    assert expected in kit.turns(fake.requests[1])[-1][1]


# --- 3. verdict values other than the two are rejected -------------------------------------------

@pytest.mark.parametrize("verdict", [
    "justified", "Not Justified", "NOT_JUSTIFIED", "JUSTIFIED.", " JUSTIFIED", "NOT JUSTIFIED ",
    "PARTLY JUSTIFIED", "GUILTY", "NOT GUILTY", "UNCLEAR", "", "JUSTIFIED / NOT JUSTIFIED",
    True, None, 1,
])
def test_any_other_verdict_is_rejected_and_retried(kit, verdict):
    bad = {**VALID, "verdict": verdict}
    c, fake = client(kit, [kit.reply(bad), kit.reply(VALID)])
    result = run_judge("judge_a_kant", ARGS, c, SEED)
    assert [r.outcome for r in result.records] == ["invalid", "ok"]
    assert "verdict" in kit.turns(fake.requests[1])[-1][1]


@pytest.mark.parametrize("name", [
    "invalid_judge_verdict_lowercase.json", "invalid_judge_verdict_partly.json",
    "invalid_judge_verdict_trailing_period.json",
])
def test_the_verdict_fixtures_are_rejected(kit, name):
    c, _ = client(kit, [kit.reply(fixture(name)), kit.reply(VALID)])
    assert [r.outcome for r in run_judge("judge_a_kant", ARGS, c, SEED).records] == ["invalid", "ok"]


def test_a_verdict_is_never_repaired(kit):
    bad = kit.reply({**VALID, "verdict": "justified"})
    c, fake = client(kit, [bad, bad, bad])
    with pytest.raises(JudgeFailed) as info:
        run_judge("judge_a_kant", ARGS, c, SEED)
    assert len(fake.requests) == 3
    assert all(r.outcome == "invalid" and r.parsed is None for r in info.value.records)


# --- 4. always invalid: JudgeFailed after the limit, with all CallRecords ------------------------

def test_always_invalid_raises_judge_failed_after_the_limit(kit):
    bad = kit.reply(fixture("invalid_judge_1_reason.json"))
    c, fake = client(kit, [bad] * 4)
    with pytest.raises(JudgeFailed) as info:
        run_judge("judge_c_arendt", ARGS, c, SEED)
    err = info.value
    assert len(fake.requests) == 3  # the first try plus 2 retries
    assert err.slug == "judge_c_arendt"
    assert err.order == build_judge_prompt("judge_c_arendt", ARGS, SEED).order
    assert [r.attempt for r in err.records] == [1, 2, 3]
    assert all(r.outcome == "invalid" and r.request and r.response and r.validation_error for r in err.records)
    assert "no valid output after 3 attempts" in str(err) and "reasons" in str(err)
    json.dumps([r.model_dump(mode="json") for r in err.records])  # can be saved to the run record


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_a_bad_stop_is_a_failed_attempt(kit, stop):
    c, _ = client(kit, [kit.reply(None, stop=stop), kit.reply(VALID)])
    assert [r.outcome for r in run_judge("judge_a_kant", ARGS, c, SEED).records] == [stop, "ok"]
    c, _ = client(kit, [kit.reply(VALID, stop=stop)] * 3)
    with pytest.raises(JudgeFailed) as info:
        run_judge("judge_a_kant", ARGS, c, SEED)
    assert [r.outcome for r in info.value.records] == [stop] * 3


def test_the_retry_limit_comes_from_config(kit):
    bad = kit.reply(fixture("invalid_judge_1_reason.json"))
    c, fake = client(kit, [bad] * 10, max_validation_retries=1)
    with pytest.raises(JudgeFailed):
        run_judge("judge_a_kant", ARGS, c, SEED)
    assert len(fake.requests) == 2


def test_an_unknown_judge_is_a_bug_not_a_retry(kit):
    c, fake = client(kit, [kit.reply(VALID)])
    with pytest.raises(ValueError, match="unknown judge"):
        run_judge("jon_snow", ARGS, c, SEED)
    assert fake.requests == []


# --- 5. the judges' thinking level comes from the judges role ------------------------------------

def test_the_judges_depth_comes_from_their_role_not_the_advocates(kit):
    judges_depth = "low" if kit.name == "gemini" else "medium"
    c, fake = client(kit, [kit.reply(VALID)], role_depth={"advocates": "high", "judges": judges_depth})
    run_judge("judge_a_kant", ARGS, c, SEED)
    assert kit.depth_of(fake.requests[0]) == judges_depth


def test_every_judge_call_including_retries_uses_the_judges_depth(kit):
    d = "low" if kit.name == "gemini" else "medium"
    c, fake = client(kit, [kit.reply(fixture("invalid_judge_1_reason.json")), kit.reply(VALID)],
                     role_depth={"advocates": "high", "judges": d})
    run_judge("judge_a_kant", ARGS, c, SEED)
    assert [kit.depth_of(r) for r in fake.requests] == [d, d]


def test_without_role_settings_the_default_depth_is_sent(kit):
    c, fake = client(kit, [kit.reply(VALID)])
    run_judge("judge_a_kant", ARGS, c, SEED)
    assert kit.depth_of(fake.requests[0]) == "high" and kit.sampling_of(fake.requests[0]) == set()


# --- all three, separately ----------------------------------------------------------------------

def test_run_judges_gives_three_valid_rulings_each_with_its_own_order(kit):
    c, fake = client(kit, [kit.reply(marked(s)) for s in JUDGE_SLUGS])
    results = run_judges(ARGS, c, SEED)
    assert list(results) == list(JUDGE_SLUGS) and len(fake.requests) == 3
    assert [r.output.agent.slug for r in results.values()] == list(JUDGE_SLUGS)
    for slug, r in results.items():
        assert r.order == build_judge_prompt(slug, ARGS, SEED).order


def test_no_judge_ever_sees_another_judges_ruling(kit):
    c, fake = client(kit, [kit.reply(marked(s)) for s in JUDGE_SLUGS])
    run_judges(ARGS, c, SEED)
    for i, request in enumerate(fake.requests):
        seen = kit.everything(request)
        for slug in JUDGE_SLUGS:
            assert f"MARK-{slug.upper()}" not in seen, f"request {i} contains {slug}'s ruling"
        for text in (VALID["main_principle"], VALID["doubt"], VALID["strongest_objection"]["statement"]):
            assert text not in seen


def test_a_retry_for_one_judge_never_shows_it_another_judges_text(kit):
    replies = [kit.reply(marked("judge_a_kant")), kit.reply(fixture("invalid_judge_1_reason.json")),
               kit.reply(marked("judge_b_mill")), kit.reply(marked("judge_c_arendt"))]
    c, fake = client(kit, replies)
    run_judges(ARGS, c, SEED)
    assert len(fake.requests) == 4
    assert "MARK-JUDGE_A_KANT" not in kit.everything(fake.requests[1])
    assert "MARK-JUDGE_A_KANT" not in kit.everything(fake.requests[2])
    assert "MARK-JUDGE_B_MILL" not in kit.everything(fake.requests[3])


def test_judges_do_not_see_the_advocates_raw_replies_or_thinking(kit):
    """An advocate's CallRecord (raw text, response, thinking) cannot be passed in, so it cannot be sent."""
    from tribunal.agents import run_advocate

    marker = "RAW-REPLY-MARKER"
    raw = {**fixture("valid_advocate.json"), "position": f"{marker} the killing was a last resort."}
    ac, _ = client(kit, [kit.reply(raw, thinking_tokens=5)])
    advocate = run_advocate("jon_snow", ac)
    record = advocate.records[0]
    assert marker in record.text  # the record does hold the raw reply
    jc, fake = client(kit, [kit.reply(VALID)])
    for smuggled in (record, advocate, record.model_dump(mode="json"), record.text):
        with pytest.raises(TypeError):
            run_judge("judge_a_kant", {**ARGS, "jon_snow": smuggled}, jc, SEED)
    assert fake.requests == []  # nothing was sent
    # the parsed output of that advocate is allowed: only the validated fields are shown
    okay = {**ARGS, "jon_snow": advocate.output}
    run_judge("judge_a_kant", okay, jc, SEED)
    seen = kit.everything(fake.requests[0])
    assert marker in seen  # it is in the parsed position, which is the advocate's own argument
    assert "thought_signature" not in seen and "stop_reason" not in seen and "input_tokens" not in seen


def test_the_four_arguments_are_in_each_judges_own_order(kit):
    c, fake = client(kit, [kit.reply(marked(s)) for s in JUDGE_SLUGS])
    results = run_judges(ARGS, c, SEED)
    for request, (slug, r) in zip(fake.requests, results.items()):
        user = kit.turns(request)[0][1]
        at = [user.index(f"POSITION-MARKER-{a.upper()}") for a in r.order]
        assert at == sorted(at)


def test_a_failing_judge_keeps_the_ones_that_already_succeeded(kit):
    bad = kit.reply(fixture("invalid_judge_1_reason.json"))
    c, _ = client(kit, [kit.reply(marked("judge_a_kant")), bad, bad, bad])
    with pytest.raises(JudgeFailed) as info:
        run_judges(ARGS, c, SEED)
    assert info.value.slug == "judge_b_mill"
    assert list(info.value.completed) == ["judge_a_kant"]
    assert len(info.value.records) == 3


def test_run_judge_and_run_judges_cannot_receive_a_ruling_or_a_record():
    assert list(inspect.signature(run_judge).parameters) == ["judge_slug", "arguments", "client", "seed", "assets"]
    assert list(inspect.signature(run_judges).parameters) == ["arguments", "client", "seed", "assets"]


def test_judges_reject_anything_but_parsed_advocate_outputs(kit):
    c, fake = client(kit, [kit.reply(VALID)])
    raw = {s: json.loads(a.model_dump_json()) for s, a in ARGS.items()}
    with pytest.raises(TypeError):
        run_judge("judge_a_kant", raw, c, SEED)
    assert fake.requests == []


# --- live (real API; costs money; skipped unless run with -m live) ------------------------------

@pytest.mark.live
def test_live_one_judge_gives_a_valid_ruling():
    result = run_judge("judge_a_kant", ARGS, LLMClient(), SEED)
    assert result.records[-1].outcome == "ok"
