"""The Run a trial page: access code, limits, and live progress of the 7 agents.

Cost protection (SPEC section 7): starting a trial needs the access code. If config.yaml has a
``public_access_code``, the page shows it to everyone; otherwise it is the ACCESS_CODE secret, and
without one the page is closed. There is also one trial per browser session at a time, a daily cap for each version
and a shared concurrency cap from config.yaml, and room in the OpenRouter budget. Browsing saved trials is always free.
"""
from __future__ import annotations

import os
import random
from dataclasses import dataclass
from typing import Callable

import streamlit as st

from tribunal import app_secrets, budget
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.config import VERSIONS, app_settings, public_access_code, roster
from tribunal.graph import ClientFactory
from tribunal.llm import roster_factory
from tribunal.providers import PROVIDERS
from tribunal.ui import common
from tribunal.ui.jobs import TrialJob
from tribunal.ui.limits import TrialLimits

JOB, AUTHORIZED, WRONG, FOCUS = "job", "authorized", "wrong_codes", "focus_run"
STATE_TEXT = {"waiting": "⏳ waiting", "running": "🔄 running", "done": "✅ done", "failed": "❌ failed",
              "reused": "♻️ reused from the saved run"}


ABOUT_VERSION = {"v1": "v1: one model plays all 7 roles", "v2": "v2: 7 different models, one per role"}


def _missing_key(version: str) -> str | None:
    """Name of an API-key variable a trial of this version needs, if it is not set."""
    needed = {PROVIDERS[s["provider"]].api_key_env for s in roster(version).values()}
    return next((name for name in sorted(needed) if not os.environ.get(name)), None)


def _over_budget(version: str, already_running: int) -> str | None:
    """Why a trial of this version does not fit the OpenRouter budget now, or None. Trials of the
    version that are still running are counted in full, because most of their cost is yet to come."""
    one = budget.trial_estimate(roster(version))
    if not one:
        return None  # nothing in this version is paid through OpenRouter
    what = f"a {version} trial" + (f", with {already_running} still running," if already_running else "")
    return budget.default_guard().refusal(one * (1 + already_running), what)


@dataclass
class Deps:
    """What the page uses to reach the outside world. Tests replace this with fakes."""

    factory: Callable[[str], ClientFactory] = roster_factory
    missing_key: Callable[[str], str | None] = _missing_key
    over_budget: Callable[[str, int], str | None] = _over_budget


DEPS = Deps()


@st.cache_resource(show_spinner=False)
def limits() -> TrialLimits:
    """One per app process, shared by every visitor."""
    s = app_settings()
    return TrialLimits({"v1": s["daily_trial_cap"], "v2": s["daily_trial_cap_v2"]}, s["max_concurrent_trials"])


def _job() -> TrialJob | None:
    return st.session_state.get(JOB)


def _progress_rows(job: TrialJob) -> None:
    n = common.names()
    states = job.states()
    st.markdown("**Advocates** (they run at the same time)")
    for slug in ADVOCATE_SLUGS:
        st.markdown(f"- {n[slug]}: {STATE_TEXT[states[slug]]}")
    st.markdown("**Judges** (they start when all four advocates are done, and also run at the same time)")
    for slug in JUDGE_SLUGS:
        st.markdown(f"- {n[slug]}: {STATE_TEXT[states[slug]]}")


@st.fragment(run_every=1.0)
def _live(job: TrialJob) -> None:
    _progress_rows(job)
    if job.finished:
        st.rerun()  # the whole page, so the finished view replaces this one


def _finished_view(job: TrialJob) -> None:
    _progress_rows(job)
    if job.status == "ok":
        st.success("The trial finished and was saved.")
    elif job.status == "partial":
        st.warning(f"The trial finished partly: some agents failed. {common.plain(job.error or '')}")
    else:
        st.error(f"The trial did not complete. {common.plain(job.error or '')}")
    if job.run_id:
        st.session_state[FOCUS] = job.run_id
        st.page_link("app_pages/trials.py", label="Open this trial on the Trials page")
    st.caption(common.TEMPORARY_NOTE)
    if st.button("Start another trial"):
        st.session_state.pop(JOB, None)
        st.rerun()


def _start(version: str, seed: int | None) -> None:
    job_limits = limits()
    refused = DEPS.over_budget(version, job_limits.running(version))
    if refused:
        st.error(f"There is not enough OpenRouter budget left for a {version} trial, so nothing was started. "
                 f"Saved trials can still be read. {common.plain(refused)}")
        return
    ok = job_limits.try_start(version)
    if not ok.ok:
        st.warning(ok.reason)
        return
    seed = seed if seed else random.SystemRandom().randrange(1, 2**31)
    job = TrialJob(seed, DEPS.factory(version), common.runs_dir(), job_limits, version=version)
    st.session_state[JOB] = job
    job.start()
    st.rerun()


def render() -> None:
    st.title("Run a trial")
    st.markdown("A new trial makes 7 calls to the language models: a v1 trial takes about one to three "
                "minutes, a v2 trial about two to four, sometimes longer. "
                "Browsing saved trials is free; starting one needs the access code.")
    st.caption(common.TEMPORARY_NOTE)
    public = public_access_code()
    expected = public or app_secrets.access_code()
    if not expected:
        st.warning("Starting new trials is switched off on this deployment: no access code is configured. "
                   "You can still read every saved trial.")
        return
    job = _job()
    if job is not None:
        if job.finished:
            _finished_view(job)
        else:
            st.info(f"This is a {job.version} trial. A trial is already running in this session. Only one trial runs per browser session at a time.")
            _live(job)
        return
    max_wrong = app_settings()["max_wrong_codes"]
    if st.session_state.get(WRONG, 0) >= max_wrong:
        st.error("Too many wrong access codes in this session. Reload the page to try again later.")
        return
    version = st.radio("Version", VERSIONS, format_func=ABOUT_VERSION.get, key="version_input")
    st.markdown("**Who plays each seat**")
    st.table(common.roster_rows(version))
    if public:
        st.info(f"Anyone may start a trial. The access code is **{public}**")
    code = st.text_input("Access code", type="password", key="code_input")
    seed = st.number_input("Seed (optional)", min_value=1, step=1, value=None, placeholder="random",
                           help="The seed fixes the order in which each judge sees the four arguments.")
    st.caption(f"New {version} trials started today (all visitors): "
               f"{limits().started_today(version)} of {limits().daily_cap[version]}.")
    if st.button("Start a new trial", type="primary"):
        if not st.session_state.get(AUTHORIZED) and not app_secrets.check_access_code(code, expected):
            st.session_state[WRONG] = st.session_state.get(WRONG, 0) + 1
            left = max_wrong - st.session_state[WRONG]
            if left > 0:
                st.error(f"That access code is not right. {left} tries left in this session.")
            else:
                st.error("Too many wrong access codes in this session. Reload the page to try again later.")
            return
        st.session_state[AUTHORIZED] = True
        missing = DEPS.missing_key(version)
        if missing:
            st.error(f"This deployment has no API key ({missing}). No {version} trial was started.")
            return
        _start(version, int(seed) if seed else None)
