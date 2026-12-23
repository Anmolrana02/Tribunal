"""The Run a trial page: access code, limits, progress, saving. Fake agents, no network."""
import json
import os

import pytest
import streamlit as st
from app_helpers import BANNED, all_text, app, fake_factory
from helpers import GEMINI_KIT, Router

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
    use(Router(GEMINI_KIT))
    global LIMITS
    LIMITS = TrialLimits(daily_cap=10, max_concurrent=2)
    yield
    st.cache_resource.clear()


LIMITS = TrialLimits(10, 2)


def use(router, missing_key=None):
    run_page.DEPS = run_page.Deps(factory=fake_factory(router), missing_key=lambda: missing_key)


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
    assert LIMITS.started_today == 0 and LIMITS.running == 0


def test_too_many_wrong_codes_lock_the_session_even_for_the_right_code(tmp_path):
    at = page(tmp_path)
    for _ in range(5):
        at = enter(at, "nope")
    assert any("Too many wrong access codes" in e.value for e in at.error)  # said at once, on the 5th wrong try
    at = button(at).click().run()  # the stale button is still there in that run: the lock holds on the next one
    assert button(at) is None and not at.text_input and "job" not in at.session_state
    assert any("Too many wrong access codes" in e.value for e in at.error)
    assert not list(tmp_path.glob("*.json")) and LIMITS.started_today == 0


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
    assert LIMITS.running == 1 and LIMITS.started_today == 1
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
    assert LIMITS.started_today == 1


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
    assert LIMITS.running == 0


def test_without_an_api_key_nothing_starts_and_nothing_is_counted(tmp_path):
    use(Router(GEMINI_KIT), missing_key="GEMINI_API_KEY")
    at = enter(page(tmp_path), CODE)
    assert any("no API key (GEMINI_API_KEY)" in e.value for e in at.error)
    assert "job" not in at.session_state and LIMITS.started_today == 0 and not list(tmp_path.glob("*.json"))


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
    assert LIMITS.running == 0  # the place is freed even after a crash
