"""The Trials page: pick a saved run and read it. Advocates by side, judges side by side.

Every judge is drawn the same way, in the fixed order A, B, C, whatever it ruled. There is no
metric, chart, count or colour tied to a verdict anywhere on this page (FR10).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.storage import RunStorageError, RunStore, list_runs, model_text, run_roster, version_label
from tribunal.ui import common

SELECTED = "selected_run"  # session_state key: the run id shown on this page
FILTER = "version_filter"
KINDS = {"all": "All", "v1": "v1 (one model)", "v2": "v2 (7 models)", "earlier": "Earlier v1 (thinking high)"}
DEMO_ORDER = ("v1", "v2", "earlier")


def is_demo(row: dict[str, Any]) -> bool:
    """A demo run is any run not made by the hosted app (the hosted app's runs are temporary)."""
    return row.get("source", "cli") != "app"


def kind(row: dict[str, Any]) -> str | None:
    """"v1", "v2", or "earlier" for a run from before the two versions (None: unreadable file)."""
    return row.get("version") if row.get("label") == row.get("version") else "earlier"


def ordered_runs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Demo runs first (v1, v2, then the earlier runs), then hosted runs. Newest first in each group."""
    def group(r: dict[str, Any]) -> int:
        return DEMO_ORDER.index(kind(r)) if is_demo(r) and kind(r) in DEMO_ORDER else len(DEMO_ORDER)

    return sorted(rows, key=lambda r: (group(r), -(datetime.fromisoformat(r["created"]).timestamp() if r.get("created") else 0)))


def run_label(row: dict[str, Any]) -> str:
    origin = "Demo" if is_demo(row) else "Hosted app"
    return " · ".join([origin, row.get("label") or "unknown version", common.friendly_time(row.get("created")),
                       row["run_id"], row["status"]])


def tags(evidence: list[str]) -> str:
    return " · ".join(evidence)


def _info_row(data: dict[str, Any]) -> None:
    s = data.get("settings", {})
    depth = s.get("role_depth") or {}
    cols = st.columns(7)
    cols[0].markdown(f"**Date**  \n{common.friendly_time(data.get('created'))}")
    cols[1].markdown(f"**Model**  \n{model_text(data)}")
    cols[2].markdown(f"**Seed**  \n{data.get('seed', '?')}")
    cols[3].markdown(f"**Thinking level**  \nadvocates: {depth.get('advocates', '?')}  \njudges: {depth.get('judges', '?')}")
    cols[4].markdown(f"**Status**  \n{data.get('status', '?')}")
    cols[5].markdown(f"**Total time**  \n{common.total_time(data)}")
    cols[6].markdown(f"**Version**  \n{version_label(data)}")


def _status_banner(data: dict[str, Any]) -> None:
    status, error = data.get("status"), data.get("error")
    if status == "failed":
        st.error(f"This trial failed. {common.plain(error) if error else 'No reason was saved.'}")
    elif status == "partial":
        st.warning(f"This trial is partial: some agents failed, and the rest are shown below. {common.plain(error or '')}")
    elif status == "running":
        st.info("This trial is not finished: it is still running, or it was interrupted. "
                "An interrupted run can be continued with `python -m tribunal.cli run --resume " + str(data.get("run_id")) + "`.")


def _played_by(seat: dict[str, Any]) -> None:
    st.caption(f"Played by {seat['provider']} / {seat['model']}")


def _advocate_card(slug: str, entry: dict[str, Any] | None, seat: dict[str, Any]) -> None:
    name = common.names()[slug]
    with st.container(border=True):
        st.markdown(f"#### {name}")
        _played_by(seat)
        if entry is None:
            st.caption("This advocate did not run.")
            return
        if entry.get("status") != "ok" or not entry.get("output"):
            st.error(f"This advocate failed. {common.plain(entry.get('error') or '')}")
            return
        o = entry["output"]
        st.markdown(f"**Position.** {o['position']}")
        for i, point in enumerate(o["arguments"], 1):
            st.markdown(f"**Argument {i}.** {point['claim']}")
            st.caption(f"Evidence: {tags(point['evidence'])}")
        c = o["strongest_counterpoint"]
        st.markdown(f"**Strongest counterpoint.** {c['statement']}")
        st.markdown(f"**Response.** {c['response']}")
        st.markdown(f"**Doubt.** {o['doubt']}")
        st.markdown(f"**Closing.** {o['closing']}")


def _judge_card(slug: str, entry: dict[str, Any] | None, seat: dict[str, Any]) -> None:
    a = common.assets().judges[slug]
    with st.container(border=True):
        st.markdown(f"#### {a.name}")
        st.caption(a.subtitle)
        _played_by(seat)
        if entry is None:
            st.caption("This judge did not run.")
            return
        if entry.get("status") != "ok" or not entry.get("output"):
            st.error(f"This judge failed. {common.plain(entry.get('error') or '')}")
        else:
            o = entry["output"]
            st.markdown(f"**Verdict: {o['verdict']}**")
            st.markdown(f"**Main principle.** {o['main_principle']}")
            st.markdown("**Reasons**")
            for r in o["reasons"]:
                st.markdown(f"- {r['reason']}")
                st.caption(f"Evidence: {tags(r['evidence'])}")
            x = o["strongest_objection"]
            st.markdown(f"**Strongest objection.** {x['statement']}")
            st.markdown(f"**Response.** {x['response']}")
            st.markdown(f"**Doubt.** {o['doubt']}")
        order = entry.get("argument_order")
        if order:
            n = common.names()
            st.caption("The four arguments were shown to this judge in this order: "
                       + ", ".join(f"{i}. {n[s]}" for i, s in enumerate(order, 1)))


def render_run(data: dict[str, Any]) -> None:
    agents, seats = data.get("agents", {}), run_roster(data)
    _info_row(data)
    _status_banner(data)
    st.subheader("The advocates")
    st.caption("Each advocate saw only the charge sheet and its own profile.")
    by_side: dict[str, list[str]] = {"Defense": [], "Prosecution": []}
    for slug in ADVOCATE_SLUGS:
        by_side[common.sides()[slug]].append(slug)
    for side, slugs in by_side.items():
        st.markdown(f"### {side}")
        cols = st.columns(len(slugs))
        for col, slug in zip(cols, slugs):
            with col:
                _advocate_card(slug, agents.get(slug), seats[slug])
    st.subheader("The judges")
    st.info(common.APART_NOTE)
    cols = st.columns(len(JUDGE_SLUGS))
    for col, slug in zip(cols, JUDGE_SLUGS):  # always A, B, C: never ordered by what they ruled
        with col:
            _judge_card(slug, agents.get(slug), seats[slug])
    with st.expander("Tokens and time per agent"):
        rows = [{"Agent": common.names()[s], "Tokens in": e["usage"]["input_tokens"], "Tokens out": e["usage"]["output_tokens"],
                 "Thinking tokens": e["usage"]["thinking_tokens"], "Retries": e["usage"]["validation_retries"],
                 "Rate-limit waits": e["usage"]["rate_limit_retries"], "Seconds": e["usage"]["latency_s"]}
                for s in (*ADVOCATE_SLUGS, *JUDGE_SLUGS) if (e := agents.get(s)) and "usage" in e]
        if rows:
            st.table(rows)
        else:
            st.caption("No agent has finished yet.")


def render() -> None:
    st.title("Trials")
    st.markdown("Was Jon Snow justified in killing Daenerys Targaryen (Game of Thrones, S8E6)? "
                "Four advocates argue, then three judges each rule on their own.")
    rows = ordered_runs(list_runs(common.runs_dir()))
    if not rows:
        st.info("There are no saved trials yet. Start one on the **Run a trial** page.")
        return
    focus = st.session_state.pop("focus_run", None)  # set by the Run page when a trial has just finished
    if focus in {r["run_id"] for r in rows}:
        st.session_state[SELECTED], st.session_state[FILTER] = focus, "all"
    wanted = st.radio("Version", list(KINDS), format_func=KINDS.get, key=FILTER, horizontal=True)
    by_id = {r["run_id"]: r for r in rows if wanted in ("all", kind(r))}
    if not by_id:
        st.info("There are no saved trials of this version yet.")
        return
    if st.session_state.get(SELECTED) not in by_id:
        st.session_state[SELECTED] = next(iter(by_id))
    st.selectbox("Saved trial", list(by_id), format_func=lambda rid: run_label(by_id[rid]), key=SELECTED,
                 help="Demo trials come first: v1, v2, then the earlier v1 runs.")
    row = by_id[st.session_state[SELECTED]]
    if not is_demo(row):
        st.caption(common.TEMPORARY_NOTE)
    try:
        store = RunStore.load(row["path"], common.runs_dir())
    except (RunStorageError, OSError, ValueError):
        st.error("This run file could not be read.")
        return
    render_run(store.data)
    st.download_button("Download this run (JSON)", data=store.path.read_bytes(), file_name=store.path.name,
                       mime="application/json")
