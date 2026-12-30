"""The Run a trial page: access code, limits, progress, saving. Fake agents, no network."""
import json
import os

import pytest
import streamlit as st
from app_helpers import BANNED, all_text, app, fake_factory, v2_factory
from helpers import GEMINI_KIT, OPENROUTER_KIT, Router

from tribunal import budget
from tribunal.budget import BudgetGuard, KeyCredit, trial_estimate
from tribunal.config import REPO_ROOT, load_config, public_access_code, roster
from tribunal.ui import run_page
from tribunal.ui.limits import TrialLimits

RUN = "app_pages/run_trial.py"
CODE = "open-sesame-for-tests"
START = "Start a new trial"


@pytest.fixture(autouse=True)
def setup(monkeypatch, tmp_path):
    st.cache_resource.clear()
    monkeypatch.setenv("TRIBUNAL_RUNS_DIR", str(tmp_path))
    monkeypatch.setenv("ACCESS_CODE", CODE)
    monkeypatch.setenv("GEMINI_API_KEY", "AI" + "za" + "FAKE" + "KEYMARKER" + "0123456789")
    monkeypatch.setattr(run_page, "limits", lambda: LIMITS)
    monkeypatch.setattr(run_page, "public_access_code", lambda: None)  # the private code, unless a test says otherwise
    use(Router(GEMINI_KIT))
    global LIMITS
    LIMITS = TrialLimits(daily_cap=10, max_concurrent=2)
    yield
    st.cache_resource.clear()


LIMITS = TrialLimits(10, 2)


def use(router, missing_key=None, v2_router=None):
    v2 = v2_router or Router(OPENROUTER_KIT)
    run_page.DEPS = run_page.Deps(factory=lambda version: v2_factory(v2) if version == "v2" else fake_factory(router),
                                  missing_key=lambda version: missing_key)


def page(tmp_path):
    return app(tmp_path).run().switch_page(RUN).run()


def button(at, label=START):
    found = [b for b in at.button if b.label == label]
    return found[0] if found else None


def enter(at, code, seed=None):
    at.text_input(key="code_input").set_value(code)
    if seed is not None:
        at.number_input[0].set_value(seed)
    return button(at).click().run()


def finish(at):
    job = at.session_state["job"]
    job.thread.join(timeout=60)
    assert job.finished
    return at.run()


# --- the access code ---------------------------------------------------------------------------------

def test_with_no_access_code_configured_the_page_is_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("ACCESS_CODE")
    at = page(tmp_path)
    assert not at.exception and button(at) is None and not at.text_input
    assert any("no access code is configured" in w.value for w in at.warning)
    assert "job" not in at.session_state


@pytest.mark.parametrize("wrong", ["nope", "", "OPEN-SESAME-FOR-TESTS", CODE + "x"])
def test_a_wrong_access_code_starts_nothing(tmp_path, wrong):
    at = enter(page(tmp_path), wrong)
    assert not at.exception
    assert "job" not in at.session_state and not list(tmp_path.glob("*.json"))
    assert any("not right" in e.value for e in at.error)
    assert LIMITS.started_today() == 0 and LIMITS.running() == 0


def test_too_many_wrong_codes_lock_the_session_even_for_the_right_code(tmp_path):
    at = page(tmp_path)
    for _ in range(5):
        at = enter(at, "nope")
    assert any("Too many wrong access codes" in e.value for e in at.error)  # said at once, on the 5th wrong try
    at = button(at).click().run()  # the stale button is still there in that run: the lock holds on the next one
    assert button(at) is None and not at.text_input and "job" not in at.session_state
    assert any("Too many wrong access codes" in e.value for e in at.error)
    assert not list(tmp_path.glob("*.json")) and LIMITS.started_today() == 0


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_the_public_code_of_config_yaml_is_shown_and_starts_a_trial_without_any_secret(tmp_path, monkeypatch, version):
    monkeypatch.delenv("ACCESS_CODE")
    monkeypatch.setattr(run_page, "public_access_code", public_access_code)
    at = page(tmp_path)
    assert public_access_code() == "1234567890" and any("1234567890" in i.value for i in at.info)
    at.radio(key="version_input").set_value(version).run()
    at = finish(enter(at, "1234567890"))
    assert not at.exception and any("finished and was saved" in s.value for s in at.success)
    [path] = list(tmp_path.glob("*.json"))
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == version


def test_with_a_public_code_the_private_one_is_never_shown_and_the_daily_cap_still_holds(tmp_path, monkeypatch):
    monkeypatch.setattr(run_page, "public_access_code", public_access_code)
    global LIMITS
    LIMITS = TrialLimits(daily_cap=1, max_concurrent=2)
    assert LIMITS.try_start("v1").ok
    at = page(tmp_path)
    assert CODE not in all_text(at)
    at = enter(at, "1234567890")
    assert at.warning and "job" not in at.session_state and not list(tmp_path.glob("*.json"))


def test_the_right_code_starts_a_trial_that_runs_and_is_listed(tmp_path):
    router = Router(GEMINI_KIT)
    use(router)
    at = enter(page(tmp_path), CODE, seed=4242)
    assert not at.exception and "job" in at.session_state
    at = finish(at)
    assert not at.exception and any("finished and was saved" in s.value for s in at.success)
    assert router.total_calls() == 7
    [path] = list(tmp_path.glob("*.json"))
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["source"] == "app" and d["status"] == "ok" and d["seed"] == 4242
    assert "Runs made on the hosted app are temporary" in all_text(at)
    # it appears on the Trials page, already selected
    at = at.switch_page("app_pages/trials.py").run()
    assert not at.exception
    assert at.selectbox[0].value == d["run_id"]
    assert any(o.startswith("Hosted app") and d["run_id"] in o for o in at.selectbox[0].options)
    assert "MARK-JUDGE_A_KANT" in all_text(at)


def test_a_random_seed_is_used_and_saved_when_none_is_given(tmp_path):
    at = finish(enter(page(tmp_path), CODE))
    [path] = list(tmp_path.glob("*.json"))
    assert isinstance(json.loads(path.read_text(encoding="utf-8"))["seed"], int)


def test_the_right_code_is_remembered_for_the_next_trial_in_the_session(tmp_path):
    at = finish(enter(page(tmp_path), CODE))
    at = button(at, "Start another trial").click().run()
    at = button(at).click().run()  # no code typed this time
    assert "job" in at.session_state
    finish(at)
    assert len(list(tmp_path.glob("*.json"))) == 2


# --- progress ------------------------------------------------------------------------------------------

def wait_for(job, slug, state):
    import time

    for _ in range(200):
        if job.states()[slug] == state:
            return
        time.sleep(0.05)
    raise AssertionError(f"{slug} never became {state}: {job.states()}")


def test_progress_shows_each_agent_waiting_running_then_done(tmp_path):
    import threading

    hold = threading.Event()
    use(Router(GEMINI_KIT, hold=hold))
    at = enter(page(tmp_path), CODE)
    job = at.session_state["job"]
    for slug in ("jon_snow", "tyrion", "daenerys", "grey_worm"):
        wait_for(job, slug, "running")
    text = all_text(at.run())  # advocates are running (held open), the judges have not started
    assert text.count("🔄 running") == 4 and text.count("⏳ waiting") == 3
    assert text.index("Grey Worm") < text.index("Judge A")
    hold.set()
    wait_for(job, "judge_c_arendt", "done")
    at = finish(at)
    text = all_text(at)
    assert text.count("✅ done") == 7 and "⏳" not in text and "🔄" not in text
    assert not BANNED.search(text)


def test_a_failed_agent_is_shown_as_failed_and_the_judges_never_start(tmp_path):
    from test_graph import BAD_ADVOCATE

    use(Router(GEMINI_KIT, script={"tyrion": [BAD_ADVOCATE] * 3}))
    at = finish(enter(page(tmp_path), CODE))
    text = all_text(at)
    assert "❌ failed" in text and text.count("⏳ waiting") == 3
    assert any("did not complete" in e.value or "failed" in e.value.lower() for e in [*at.error, *at.warning])


# --- one at a time, and the shared caps -------------------------------------------------------------------

def test_a_second_trial_in_the_same_session_is_blocked_while_one_runs(tmp_path):
    import threading

    hold = threading.Event()
    router = Router(GEMINI_KIT, hold=hold)
    use(router)
    at = enter(page(tmp_path), CODE)
    at = at.run()
    assert button(at) is None  # there is nothing to click to start another
    assert any("already running in this session" in i.value for i in at.info)
    assert LIMITS.running() == 1 and LIMITS.started_today() == 1
    hold.set()
    finish(at)
    assert router.total_calls() == 7  # still just the one trial


def test_the_daily_cap_blocks_a_trial_and_says_so(tmp_path, monkeypatch):
    global LIMITS
    LIMITS = TrialLimits(daily_cap=1, max_concurrent=2)
    at = finish(enter(page(tmp_path), CODE))
    at = button(at, "Start another trial").click().run()
    at = button(at).click().run()
    assert any("daily limit of 1" in w.value for w in at.warning)
    assert "job" not in at.session_state and len(list(tmp_path.glob("*.json"))) == 1
    assert LIMITS.started_today() == 1


def test_the_concurrency_cap_is_shared_between_browser_sessions(tmp_path):
    global LIMITS
    LIMITS = TrialLimits(daily_cap=10, max_concurrent=1)
    import threading

    hold = threading.Event()
    use(Router(GEMINI_KIT, hold=hold))
    first = enter(page(tmp_path), CODE)
    second = enter(page(tmp_path), CODE)  # another visitor
    assert any("running right now" in w.value for w in second.warning)
    assert "job" not in second.session_state
    hold.set()
    finish(first)
    third = enter(page(tmp_path), CODE)  # now there is room
    assert "job" in third.session_state
    finish(third)


def test_a_finished_trial_frees_its_place(tmp_path):
    finish(enter(page(tmp_path), CODE))
    assert LIMITS.running() == 0


def test_without_an_api_key_nothing_starts_and_nothing_is_counted(tmp_path):
    use(Router(GEMINI_KIT), missing_key="GEMINI_API_KEY")
    at = enter(page(tmp_path), CODE)
    assert any("no API key (GEMINI_API_KEY)" in e.value for e in at.error)
    assert "job" not in at.session_state and LIMITS.started_today() == 0 and not list(tmp_path.glob("*.json"))


# --- both versions ----------------------------------------------------------------------------------------------

def choose_v2(at):
    return at.radio(key="version_input").set_value("v2").run()


def test_the_roster_is_shown_before_starting_and_follows_the_chosen_version(tmp_path):
    at = page(tmp_path)
    assert at.radio(key="version_input").value == "v1"
    assert list(at.table[0].value["Model"]) == ["gemini-3.8-flash"] * 7
    at = choose_v2(at)
    table = at.table[0].value
    assert list(table["Model"]) == [s["model"] for s in load_config()["versions"]["v2"]["agents"].values()]
    assert list(table["Seat"])[:4] == ["Jon Snow", "Tyrion Lannister", "Daenerys Targaryen", "Grey Worm"]
    assert len(set(table["Model"])) == 7 and "New v2 trials started today" in all_text(at)


def test_a_v2_trial_runs_from_the_page_and_shows_seven_different_models(tmp_path):
    v1, v2 = Router(GEMINI_KIT), Router(OPENROUTER_KIT)
    use(v1, v2_router=v2)
    at = finish(enter(choose_v2(page(tmp_path)), CODE, seed=20261228))
    assert not at.exception and any("finished and was saved" in s.value for s in at.success)
    assert v2.total_calls() == 7 and v1.total_calls() == 0
    [path] = list(tmp_path.glob("*.json"))
    d = json.loads(path.read_text(encoding="utf-8"))
    assert (d["version"], d["source"], d["status"]) == ("v2", "app", "ok")
    text = all_text(at.switch_page("app_pages/trials.py").run())
    models = [s["model"] for s in roster("v2").values()]
    assert len(set(models)) == 7 and all(f"Played by openrouter / {m}" in text for m in models)
    assert "**Version**  \nv2" in text and not BANNED.search(text)


def test_v2_still_needs_the_access_code(tmp_path):
    at = enter(choose_v2(page(tmp_path)), "nope")
    assert "job" not in at.session_state and any("not right" in e.value for e in at.error)


def test_a_v2_trial_that_does_not_fit_the_budget_shows_a_message_and_starts_nothing(tmp_path, monkeypatch):
    v2 = Router(OPENROUTER_KIT)
    use(Router(GEMINI_KIT), v2_router=v2)
    tight = BudgetGuard(4.5, (), credit=lambda: KeyCredit(4.8, 5, 0.2))
    monkeypatch.setattr(budget, "default_guard", lambda: tight)
    at = enter(choose_v2(page(tmp_path)), CODE)
    assert not at.exception
    [message] = [e.value for e in at.error]
    assert "not enough OpenRouter budget left for a v2 trial" in message and "nothing was started" in message
    assert "\\$0.2000 of credit left" in message  # escaped, or the page would draw it as a formula
    assert "job" not in at.session_state and v2.total_calls() == 0 and not list(tmp_path.glob("*.json"))
    assert LIMITS.started_today("v2") == 0 and LIMITS.running("v2") == 0
    at = enter(at.radio(key="version_input").set_value("v1").run(), CODE)  # v1 does not use that budget
    assert "job" in at.session_state
    finish(at)


def test_running_v2_trials_count_in_the_budget_check(monkeypatch):
    one = trial_estimate(roster("v2"))
    guard = BudgetGuard(one * 1.5, ())
    monkeypatch.setattr(budget, "default_guard", lambda: guard)
    assert run_page._over_budget("v2", 0) is None and "with 1 still running" in run_page._over_budget("v2", 1)
    assert run_page._over_budget("v1", 5) is None


def test_the_trial_estimate_is_above_every_request_and_the_cost_of_the_real_v2_run():
    d = json.loads((REPO_ROOT / "runs" / "20261228T091221Z_f8a00ffd.json").read_text(encoding="utf-8"))
    sizes = [len(json.dumps(r["request"], ensure_ascii=False).encode("utf-8"))
             for e in d["agents"].values() for r in e["records"][:1]]
    assert len(sizes) == 7 and max(sizes) < budget.TRIAL_REQUEST_BYTES
    assert sum(e["usage"]["cost_usd"] for e in d["agents"].values()) < trial_estimate(roster("v2")) < 1
    assert trial_estimate(roster("v1")) == 0


def test_the_daily_caps_of_the_two_versions_are_separate(tmp_path):
    global LIMITS
    LIMITS = TrialLimits({"v1": 10, "v2": 1}, 2)
    at = finish(enter(choose_v2(page(tmp_path)), CODE))
    at = button(at, "Start another trial").click().run()
    at = button(choose_v2(at)).click().run()
    assert any("daily limit of 1 new v2 trials" in w.value for w in at.warning) and "job" not in at.session_state
    at = button(at.radio(key="version_input").set_value("v1").run()).click().run()
    assert "job" in at.session_state
    finish(at)


def test_the_page_uses_the_caps_of_config_yaml():
    from importlib import reload

    from tribunal.config import app_settings

    s, fresh = app_settings(), reload(run_page).limits()
    assert fresh.daily_cap == {"v1": s["daily_trial_cap"], "v2": s["daily_trial_cap_v2"]} == {"v1": 10, "v2": 3}


def test_each_version_needs_only_its_own_key(monkeypatch):
    assert run_page._missing_key("v1") is None and run_page._missing_key("v2") == "OPENROUTER_API_KEY"
    monkeypatch.setenv("OPENROUTER_API_KEY", "x" * 12)
    monkeypatch.delenv("GEMINI_API_KEY")
    assert run_page._missing_key("v2") is None and run_page._missing_key("v1") == "GEMINI_API_KEY"


# --- secrets never reach a page -----------------------------------------------------------------------------

def test_neither_the_access_code_nor_the_api_key_appears_on_any_page(tmp_path):
    key = os.environ["GEMINI_API_KEY"]
    at = page(tmp_path)
    for t in (all_text(at), all_text(finish(enter(at, CODE)))):
        assert key not in t
    at2 = at.switch_page("app_pages/trials.py").run()
    assert key not in all_text(at2)
    text = all_text(page(tmp_path))
    assert CODE not in text and key not in text  # before anything is typed


def test_a_crash_is_shown_without_the_key_in_it(tmp_path):
    key = os.environ["GEMINI_API_KEY"]
    use(Router(GEMINI_KIT, script={"judge_c_arendt": [ValueError(f"the request to https://x?key={key} failed")]}))
    at = finish(enter(page(tmp_path), CODE))
    assert any("did not complete" in e.value and "ValueError" in e.value for e in at.error)
    assert key not in all_text(at) and "***" in all_text(at)
    assert LIMITS.running() == 0  # the place is freed even after a crash
