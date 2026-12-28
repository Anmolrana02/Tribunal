"""Shared bits of the web app: start-up, where runs live, names, and the one rule every page keeps.

The rule (CLAUDE.md rule 3, FR10): the judges' rulings are shown apart. Nothing in the app
counts them, sums them up, orders them by verdict or draws them in a chart.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import streamlit as st

from tribunal import app_secrets
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, Assets, load_all
from tribunal.config import roster
from tribunal.storage import RUNS_DIR

CASE_ID = "TRB-JS-001"
REPO_URL = "https://github.com/Anmolrana02/Tribunal"
APART_NOTE = (
    "Each judge ruled alone, without seeing the other judges or their rulings. "
    "The rulings are kept apart and are never merged into one answer."
)
TEMPORARY_NOTE = (
    "Runs made on the hosted app are temporary: the server's disk is wiped when the app restarts. "
    "Download a run (JSON) if you want to keep it."
)

# vendor part of an OpenRouter model name -> the model family, as a reader knows it
FAMILIES = {"google": "Google", "meta": "Meta", "minimax": "MiniMax", "moonshotai": "Moonshot AI",
            "openai": "OpenAI", "stepfun": "StepFun", "x-ai": "xAI"}


def bootstrap() -> None:
    """Once per script run: take the app's secrets (st.secrets, then .env) into the environment."""
    app_secrets.apply_to_environment()


def runs_dir() -> Path:
    """Where saved runs are read and written. ``TRIBUNAL_RUNS_DIR`` overrides it (tests)."""
    override = os.environ.get("TRIBUNAL_RUNS_DIR")
    return Path(override) if override else RUNS_DIR


@st.cache_resource(show_spinner=False)
def assets() -> Assets:
    return load_all()


def names() -> dict[str, str]:
    """slug -> display name for the 4 advocates and 3 judges."""
    a = assets()
    return {**{s: a.advocates[s].name for s in ADVOCATE_SLUGS}, **{s: a.judges[s].name for s in JUDGE_SLUGS}}


def sides() -> dict[str, str]:
    a = assets()
    return {s: a.advocates[s].side for s in ADVOCATE_SLUGS}


def roster_rows(version: str, families: bool = False) -> list[dict[str, str]]:
    """One row per seat, from config.yaml: who plays it in this version."""
    rows = []
    for slug, seat in roster(version).items():
        row = {"Seat": names()[slug], "Model": seat["model"]}
        if families:
            vendor = seat["model"].split("/")[0]
            row["Family"] = FAMILIES.get(vendor, vendor)
        rows.append(row)
    return rows


def plain(text: str) -> str:
    """An error message as it is: Streamlit would read the text between two dollar signs as a formula."""
    return text.replace("$", "\\$")


def friendly_time(iso: str | None) -> str:
    from datetime import datetime

    if not iso:
        return "unknown"
    return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d %H:%M")


def total_time(data: dict[str, Any]) -> str:
    """Wall-clock time of the run. Older files have no ``elapsed_s``: use created to updated if
    the run was never resumed (then that gap is the run); otherwise say it is not known."""
    from datetime import datetime

    seconds = data.get("elapsed_s")
    if not seconds:
        if data.get("resumes") or data.get("status") == "running":
            return "not recorded"
        try:
            seconds = (datetime.fromisoformat(data["updated"]) - datetime.fromisoformat(data["created"])).total_seconds()
        except (KeyError, TypeError, ValueError):
            return "not recorded"
    minutes, secs = divmod(round(seconds), 60)
    return f"{minutes} min {secs:02d} s" if minutes else f"{secs} s"
