"""The OpenRouter budget guard and the spend report. No network."""
import json
import threading

import httpx
import pytest
from helpers import OPENROUTER_KIT, OPENROUTER_SETTINGS, RATE, FakeCreate, Router, make_openrouter_body
from test_advocates import VALID, fixture
from test_config import good

from tribunal import budget, cli
from tribunal.agents import AdvocateFailed, run_advocate
from tribunal.assets import ADVOCATE_SLUGS
from tribunal.budget import BudgetExceeded, BudgetGuard, KeyCredit, estimate_usd, key_credit, spend_by_model
from tribunal.config import REPO_ROOT, ConfigError, budget_limit, load_config, roster
from tribunal.graph import run_trial
from tribunal.llm import LLMClient
from tribunal.providers import OpenRouterError


def client(replies, guard, **overrides):
    fake = FakeCreate(replies)
    return LLMClient({**OPENROUTER_SETTINGS, **RATE, **overrides}, create=fake, sleep=lambda s: None, guard=guard), fake


def call(c):
    return c.call(system="S", messages=[c.provider.user_message("U")], schema={"type": "object"}, agent="tyrion")[1]


def save(folder, *records, name="x.json"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps({"agents": {"tyrion": {"records": [
        r if isinstance(r, dict) else r.model_dump(mode="json") for r in records]}}}), encoding="utf-8")


# --- config ------------------------------------------------------------------------------------------

def test_the_repo_limit_is_4_50_and_both_folders_count():
    assert budget_limit() == load_config()["budget"]["openrouter_usd"] == 4.50
    assert budget.SPEND_DIRS == (REPO_ROOT / "runs", REPO_ROOT / "eval")


@pytest.mark.parametrize("bad", [None, 0, -1, "4.5", True])
def test_a_missing_or_bad_limit_is_refused(bad):
    with pytest.raises(ConfigError, match="openrouter_usd"):
        budget_limit({"budget": {"openrouter_usd": bad}})


# --- the estimate --------------------------------------------------------------------------------------

def test_the_estimate_is_the_whole_output_allowance_and_a_generous_input_count():
    assert estimate_usd(2_000_000, 1_000_000, 1.0, 5.0) == pytest.approx((1 + 5) * 1.25)
    c, fake = client([make_openrouter_body(VALID)], BudgetGuard(9, ()))
    call(c)
    assert c.provider.estimate_cost(fake.requests[0]) > 16000 * 5 / 1e6


def test_the_estimate_covers_the_dearest_call_the_request_allows():
    """Real prompts of our two demo runs: the true input count is below bytes / 2."""
    for name in ("20261223T083129Z_13172617.json", "20261223T084144Z_775212c9.json"):
        for e in json.loads((REPO_ROOT / "runs" / name).read_text(encoding="utf-8"))["agents"].values():
            size = len((e["prompt"]["system"] + e["prompt"]["user"]).encode("utf-8"))
            assert size / 2 > e["records"][0]["input_tokens"]


# --- refusing --------------------------------------------------------------------------------------------

def test_a_call_that_could_pass_the_limit_is_refused_and_not_sent():
    c, fake = client([make_openrouter_body(VALID)], BudgetGuard(0.05, ()))
    rec = call(c)
    assert fake.requests == [] and rec.outcome == "budget_refused" and rec.cost_usd == 0
    assert "OpenRouter budget" in rec.validation_error and "$0.05" in rec.validation_error and "No call was made" in rec.validation_error


def test_a_refused_call_fails_the_agent_at_once_with_the_reason():
    c, fake = client([make_openrouter_body(VALID)], BudgetGuard(0.05, ()))
    with pytest.raises(AdvocateFailed, match="OpenRouter budget"):
        run_advocate("tyrion", c)
    assert fake.requests == []


def test_spend_saved_in_runs_and_eval_counts(tmp_path):
    c, _ = client([make_openrouter_body(VALID, cost=1.0), make_openrouter_body(VALID, cost=2.0)], BudgetGuard(99, ()))
    save(tmp_path / "runs", call(c))
    save(tmp_path / "eval" / "deep", call(c))
    guard = BudgetGuard(3.05, (tmp_path / "runs", tmp_path / "eval"))
    assert guard.spent() == 3.0
    c, fake = client([make_openrouter_body(VALID)], guard)
    assert call(c).outcome == "budget_refused" and not fake.requests
    c, fake = client([make_openrouter_body(VALID)], BudgetGuard(3.5, (tmp_path / "runs", tmp_path / "eval")))
    assert call(c).outcome == "ok"


def test_a_call_counts_once_before_and_after_it_is_saved(tmp_path):
    guard = BudgetGuard(10, (tmp_path,))
    c, _ = client([make_openrouter_body(VALID, cost=0.5)], guard)
    rec = call(c)
    assert guard.spent() == 0.5  # not in any file yet
    save(tmp_path, rec)
    save(tmp_path, rec, name="copy.json")
    assert guard.spent() == 0.5


def test_calls_of_other_providers_do_not_use_the_budget(tmp_path):
    from helpers import GEMINI_KIT

    c = LLMClient(GEMINI_KIT.settings, create=FakeCreate([GEMINI_KIT.reply(VALID)]), guard=BudgetGuard(0.000001, ()))
    rec = call(c)
    assert rec.outcome == "ok" and rec.cost_usd is None and rec.cost_source is None


def test_calls_in_flight_are_reserved_so_parallel_calls_cannot_pass_the_limit_together():
    gate, inside = threading.Event(), threading.Semaphore(0)

    def slow(**request):
        inside.release()
        gate.wait(10)
        return make_openrouter_body(VALID, cost=0.01)

    guard = BudgetGuard(0.25, ())  # room for two estimates of about 0.10, not for three
    clients = [LLMClient({**OPENROUTER_SETTINGS, **RATE}, create=slow, guard=guard) for _ in range(2)]
    threads = [threading.Thread(target=call, args=(c,)) for c in clients]
    [t.start() for t in threads]
    inside.acquire(timeout=10), inside.acquire(timeout=10)
    third, fake = client([make_openrouter_body(VALID)], guard)
    assert call(third).outcome == "budget_refused" and not fake.requests
    gate.set()
    [t.join() for t in threads]
    assert guard.spent() == pytest.approx(0.02)  # the reservations were replaced by the real cost
    assert call(third).outcome == "ok"


# --- failed calls ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("error,known", [
    (OpenRouterError(429, "x"), True), (OpenRouterError(503, "x"), True), (httpx.ConnectError("x"), True),
    (httpx.ReadTimeout("x"), False), (OpenRouterError(504, "x"), False), (OpenRouterError(502, "x"), False),
])
def test_a_failed_call_costs_nothing_or_the_full_estimate_if_it_may_have_run(error, known):
    guard = BudgetGuard(10, ())
    c, fake = client([error, make_openrouter_body(VALID, cost=0.001)], guard)
    rec = call(c)
    estimate = c.provider.estimate_cost(fake.requests[0])
    assert rec.outcome == "ok" and rec.cost_source == ("reported" if known else "estimated")
    assert rec.cost_usd == pytest.approx(0.001 if known else 0.001 + estimate, abs=1e-7)
    assert guard.spent() == pytest.approx(rec.cost_usd, abs=1e-7)


def test_the_cost_an_error_reports_is_used():
    c, _ = client([OpenRouterError(502, "x", cost_usd=0.02), make_openrouter_body(VALID, cost=0.001)], BudgetGuard(10, ()))
    rec = call(c)
    assert rec.cost_usd == pytest.approx(0.021) and rec.cost_source == "reported"


def test_the_resend_after_a_wait_is_checked_again():
    guard = BudgetGuard(0.15, ())
    c, fake = client([httpx.ReadTimeout("x"), make_openrouter_body(VALID)], guard)
    rec = call(c)  # the timeout may have cost 0.10, so a second try no longer fits
    assert len(fake.requests) == 1 and rec.outcome == "budget_refused" and rec.cost_usd > 0.09


def test_a_bug_does_not_leave_money_reserved():
    guard = BudgetGuard(10, ())
    c, _ = client([KeyError("bug")], guard)
    with pytest.raises(KeyError):
        call(c)
    assert guard._reserved == {}


def test_validation_retries_are_each_paid():
    guard = BudgetGuard(10, ())
    c, _ = client([make_openrouter_body(fixture("invalid_advocate_2_arguments.json"), cost=0.1), make_openrouter_body(VALID, cost=0.2)], guard)
    run_advocate("tyrion", c)
    assert guard.spent() == pytest.approx(0.3)


def test_an_unreadable_file_stops_the_spending(tmp_path):
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    c, fake = client([make_openrouter_body(VALID)], BudgetGuard(10, (tmp_path,)))
    rec = call(c)
    assert rec.outcome == "budget_refused" and "could not be read" in rec.validation_error and not fake.requests


# --- the key's credit, as OpenRouter reports it ----------------------------------------------------------------

FAKE_KEY = "sk-or-v1-" + "f" * 24


def report(**data):
    return {"data": {"usage": 0.1, "limit": 5, "limit_remaining": 4.9, "budgets": [], **data}}


def ask(monkeypatch, answer):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    seen = []

    def handler(request):
        seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return key_credit(httpx.MockTransport(handler)), seen


def test_the_key_report_is_read_from_the_current_endpoint(monkeypatch):
    got, [request] = ask(monkeypatch, httpx.Response(200, json=report()))
    assert got == KeyCredit(used=0.1, limit=5.0, remaining=4.9)
    assert request.method == "GET" and str(request.url) == "https://openrouter.ai/api/v1/key"
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"


def test_the_tightest_budget_on_the_key_is_what_is_left(monkeypatch):
    budgets = [{"remaining_usd": 4.9}, {"remaining_usd": 1.5}]
    assert ask(monkeypatch, httpx.Response(200, json=report(budgets=budgets)))[0].remaining == 1.5
    assert ask(monkeypatch, httpx.Response(200, json=report(limit=None, limit_remaining=None)))[0] == KeyCredit(0.1, None, None)


@pytest.mark.parametrize("answer", [
    httpx.ConnectError("x"), httpx.ReadTimeout("x"), httpx.Response(401, json={}), httpx.Response(500, text="oops"),
    httpx.Response(200, text="not json"), httpx.Response(200, json={"data": {}}), httpx.Response(200, json=[]),
])
def test_a_report_that_cannot_be_had_is_none(monkeypatch, capsys, answer):
    assert ask(monkeypatch, answer)[0] is None
    assert FAKE_KEY not in "".join(capsys.readouterr())


def test_without_a_key_nothing_is_asked():
    assert key_credit(httpx.MockTransport(lambda r: pytest.fail("asked without a key"))) is None


def test_openrouters_report_wins_over_our_own_files(tmp_path):
    c, _ = client([make_openrouter_body(VALID, cost=4.4)], BudgetGuard(99, ()))
    save(tmp_path, call(c))
    assert BudgetGuard(4.5, (tmp_path,)).refusal(0.2)  # our files say 4.40 is gone
    assert BudgetGuard(4.5, (tmp_path,), credit=lambda: KeyCredit(0.1, 5, 4.9)).refusal(0.2) is None
    used_elsewhere = BudgetGuard(4.5, (), credit=lambda: KeyCredit(4.4, 5, 0.6))  # our files know nothing
    assert "$4.4000 is spent (reported by OpenRouter)" in used_elsewhere.refusal(0.2)


def test_the_credit_left_on_the_key_stops_a_call_below_our_own_ceiling():
    guard = BudgetGuard(4.5, (), credit=lambda: KeyCredit(0.1, 0.15, 0.05))
    c, fake = client([make_openrouter_body(VALID)], guard)
    rec = call(c)
    assert rec.outcome == "budget_refused" and "$0.0500 of credit left" in rec.validation_error and not fake.requests


def test_our_own_ceiling_still_holds_when_the_key_has_more():
    guard = BudgetGuard(4.5, (), credit=lambda: KeyCredit(4.45, 100, 95.55))
    assert "limit of $4.50" in guard.refusal(0.1) and guard.refusal(0.04) is None


def test_a_key_without_a_limit_leaves_only_our_ceiling():
    guard = BudgetGuard(4.5, (), credit=lambda: KeyCredit(1.0, None, None))
    assert guard.refusal(3.4) is None and guard.refusal(3.6)


def test_when_the_report_fails_the_local_total_is_used(tmp_path):
    c, _ = client([make_openrouter_body(VALID, cost=4.4)], BudgetGuard(99, ()))
    save(tmp_path, call(c))
    guard = BudgetGuard(4.5, (tmp_path,), credit=lambda: None)
    assert "$4.4000 is spent (saved in our files)" in guard.refusal(0.2) and guard.refusal(0.05) is None


def test_reservations_count_against_the_credit_left():
    guard = BudgetGuard(4.5, (), credit=lambda: KeyCredit(0, 5, 0.25))
    guard.reserve(0.1), guard.reserve(0.1)
    with pytest.raises(BudgetExceeded, match="credit left"):
        guard.reserve(0.1)


def test_a_call_just_finished_counts_until_the_report_must_have_it():
    now, asked = [0.0], []

    def credit():
        asked.append(now[0])
        return KeyCredit(1.0, 5, 4.0)  # a report that lags behind

    guard = BudgetGuard(1.5, (), credit=credit, clock=lambda: now[0])
    guard.settle(guard.reserve(0.4), "a", 0.3)
    assert guard.refusal(0.3) and guard.refusal(0.1) is None and asked == [0.0]  # one report for calls close together
    now[0] = 61.0
    assert guard.refusal(0.3) is None and asked == [0.0, 61.0]


def test_asking_whether_it_fits_holds_nothing():
    guard = BudgetGuard(1, ())
    assert guard.refusal(0.9) is None and guard.refusal(0.9) is None and "a v2 trial could cost" in guard.refusal(2, "a v2 trial")


def test_the_projects_guard_asks_openrouter(monkeypatch):
    import importlib.util

    # a fresh copy of the module: the test setup replaces default_guard in the shared one
    spec = importlib.util.spec_from_file_location("fresh_budget", budget.__file__)
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    guard = fresh.default_guard()
    assert guard.limit_usd == 4.5 and guard._credit is fresh.key_credit


# --- a whole trial ------------------------------------------------------------------------------------------

def v2_trial(tmp_path, guard, router=None, **kw):
    seats, router = roster("v2", good()), router or Router(OPENROUTER_KIT)
    store = run_trial(version="v2", runs_dir=tmp_path, **{"seed": 1, **kw},
                      factory=lambda s: LLMClient(seats[s], create=router, sleep=lambda x: None, guard=guard))
    return store, router


def test_a_trial_over_budget_is_saved_as_failed_and_says_why(tmp_path):
    store, router = v2_trial(tmp_path, BudgetGuard(0.01, (tmp_path,)))
    assert store.status == "failed" and "OpenRouter budget" in store.data["error"] and router.total_calls() == 0


def test_the_calls_of_a_failed_try_still_count_after_a_resume(tmp_path):
    bad = fixture("invalid_advocate_2_arguments.json")
    store, first = v2_trial(tmp_path, BudgetGuard(10, (tmp_path,)), Router(OPENROUTER_KIT, script={"tyrion": [bad] * 3}))
    _, second = v2_trial(tmp_path, BudgetGuard(10, (tmp_path,)), resume=store.run_id, seed=None)
    calls = first.total_calls() + second.total_calls()
    assert calls == 6 + 4 and len(ADVOCATE_SLUGS) == 4
    assert BudgetGuard(10, (tmp_path,)).spent() == pytest.approx(calls * 0.001)


# --- the report ------------------------------------------------------------------------------------------------

def test_spend_prints_the_cost_per_model(tmp_path, capsys):
    v2_trial(tmp_path, BudgetGuard(10, (tmp_path,)))
    rows = spend_by_model((tmp_path,))
    assert len(rows) == 7 and all(r["calls"] == 1 and r["cost_usd"] == 0.001 for r in rows)
    assert cli.build_parser().parse_args(["spend"]).func is cli.cmd_spend
    assert cli.cmd_spend(None, (tmp_path,)) == 0
    out = capsys.readouterr().out
    assert "openrouter / vendor-3/model-3" in out and "$0.0010" in out and "$0.0070 spent of our own limit of $4.50, $4.4930 left" in out
    assert "report on the key: not available" in out


@pytest.mark.parametrize("key,expected", [
    (KeyCredit(0.1, 5, 4.9), "$0.1000 used, limit $5.00, $4.9000 left"), (KeyCredit(0.1, None, None), "no limit on the key"),
    (KeyCredit(0.1, None, 2.0), "no key limit, $2.0000 left"),
])
def test_spend_prints_what_openrouter_says_about_the_key(tmp_path, capsys, key, expected):
    cli.cmd_spend(None, (tmp_path,), credit=lambda: key)
    assert expected in capsys.readouterr().out


def test_spend_shows_gemini_calls_as_not_reported(capsys):
    rows = [r for r in spend_by_model((REPO_ROOT / "runs",)) if r["provider"] == "gemini"]
    assert rows and all(r["cost_usd"] is None and r["calls"] >= 21 for r in rows)
    cli.cmd_spend(None, (REPO_ROOT / "runs",))
    assert "not reported" in capsys.readouterr().out
