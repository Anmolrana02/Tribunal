"""The Case file page: the charge sheet and the seven profiles, straight from assets/ (exact wording)."""
from __future__ import annotations

import streamlit as st

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.ui import common


def _charge_sheet() -> None:
    cs = common.assets().charge_sheet
    st.subheader(cs.title)
    st.markdown(cs.subtitle)
    st.markdown("##### Case record")
    st.table([{"Field": k, "Case record": v} for k, v in cs.record.items()])
    st.markdown("##### Agreed factual record")
    st.caption("F1 to F8. Every argument and every ruling must rest on these facts or on events in the series up to S8E6.")
    for fid, text in cs.facts.items():
        st.markdown(f"**{fid}** {text}")
    st.markdown("##### Open questions")
    for qid, text in cs.questions.items():
        st.markdown(f"**{qid}** {text}")
    st.markdown(f"**Note to the judges** {cs.note_to_judges}")
    st.markdown("##### Rules for using evidence")
    for rid, text in cs.rules.items():
        st.markdown(f"**{rid}** {text}")
    st.markdown(f"**Not allowed as evidence** {cs.not_allowed}")


def _advocate(slug: str) -> None:
    a = common.assets().advocates[slug]
    st.markdown(f"#### {a.name}")
    st.caption(a.subtitle)
    for label, text in a.fields.items():
        st.markdown(f"**{label}** {text}")


def _judge(slug: str) -> None:
    j = common.assets().judges[slug]
    st.markdown(f"#### {j.name}")
    st.caption(j.subtitle)
    st.markdown(f"**Main focus** {j.fields['Main focus']}")
    st.markdown("**The three books behind this judge**")
    st.table([{"Book": book, "What the judge takes from it": takes} for book, takes in j.books])
    st.markdown("**Questions this judge must ask**")
    for i, q in enumerate(j.questions, 1):
        st.markdown(f"{i}. {q}")
    for label in ("What matters most", "Limits", "Your ruling"):
        st.markdown(f"**{label}** {j.fields[label]}")


def render() -> None:
    st.title("Case file")
    st.markdown("Everything the agents are given comes from here. The wording is the asset pack's, unchanged.")
    a = common.assets()
    tabs = st.tabs(["Charge sheet", *[a.advocates[s].name for s in ADVOCATE_SLUGS], *[a.judges[s].name for s in JUDGE_SLUGS]])
    with tabs[0]:
        _charge_sheet()
    for tab, slug in zip(tabs[1:5], ADVOCATE_SLUGS):
        with tab:
            _advocate(slug)
    for tab, slug in zip(tabs[5:], JUDGE_SLUGS):
        with tab:
            _judge(slug)
