"""The About page: how the Tribunal works, its rules, and where the audit trail lives."""
from __future__ import annotations

import streamlit as st

from tribunal.config import load_config
from tribunal.ui import common

PIPELINE = """
digraph tribunal {
  rankdir=LR; bgcolor="transparent";
  node [shape=box, style="rounded", fontname="Helvetica", color="#808080", fontcolor="#808080"]; edge [color="#808080"];
  sheet [label="Charge sheet\\n(F1-F8, Q1-Q6, R1-R5)"];
  jon [label="Jon Snow\\n(defense)"]; tyrion [label="Tyrion Lannister\\n(defense)"];
  dany [label="Daenerys Targaryen\\n(prosecution)"]; gw [label="Grey Worm\\n(prosecution)"];
  args [label="4 validated arguments\\n(shuffled separately for each judge)"];
  a [label="Judge A\\nDuty and Right"]; b [label="Judge B\\nHarm and Liberty"]; c [label="Judge C\\nPower and Responsibility"];
  ra [label="Ruling A", shape=note]; rb [label="Ruling B", shape=note]; rc [label="Ruling C", shape=note];
  sheet -> jon; sheet -> tyrion; sheet -> dany; sheet -> gw;
  jon -> args; tyrion -> args; dany -> args; gw -> args;
  args -> a; args -> b; args -> c;
  a -> ra; b -> rb; c -> rc;
}
"""

AUDIT = (
    ("Build log, one entry per session", "docs/AUDIT_LOG.md"),
    ("Approved plan for each session", "docs/plans/"),
    ("Saved trials: every prompt, raw reply, retry and token count", "runs/"),
    ("Evaluation: findings, tables and limits", "eval/results/summary.md"),
    ("Evaluation records, one file per ruling", "eval/runs/"),
    ("Every requirement, with its code and tests", "docs/REQUIREMENTS_TRACE.md"),
    ("Full specification", "SPEC.md"),
    ("Rules for coding agents", "CLAUDE.md"),
)


def render() -> None:
    st.title("About the Tribunal")
    st.markdown(
        "The Tribunal is a classroom exercise built as a multi-agent system. It tries one fictional case: "
        "**was Jon Snow justified in killing Daenerys Targaryen** (Game of Thrones, S8E6)? "
        "Four advocates argue the case. Then three judges each rule on their own, and their rulings are shown "
        "side by side."
    )
    st.subheader("How a trial runs")
    st.graphviz_chart(PIPELINE)
    st.markdown(
        "1. **Four advocates** run at the same time: Jon Snow and Tyrion Lannister for the defense, Daenerys "
        "Targaryen and Grey Worm for the prosecution. Each gets the charge sheet and its own profile, nothing else.\n"
        "2. Every argument is checked against a fixed format (a position, exactly three points that each cite an "
        "agreed fact, a counterpoint, a doubt, a short closing). Invalid output is sent back to the model with the "
        "error, up to two times. After that the trial fails loudly and the failure is saved.\n"
        "3. **Three judges** run at the same time. Each gets the charge sheet, its own profile, the four arguments "
        "(in an order shuffled separately for each judge and recorded) and the verdict format.\n"
        "4. Each judge gives exactly one of two verdicts, **JUSTIFIED** or **NOT JUSTIFIED**, with its main "
        "principle, reasons, strongest objection and the doubt that could flip its ruling."
    )
    st.subheader("Two versions")
    st.markdown(
        "The same trial exists in two versions.\n\n"
        f"- **v1:** one model, `{common.roster_rows('v1')[0]['Model']}`, plays all seven roles.\n"
        "- **v2:** seven different models, each from a different family, play one role each:"
    )
    st.table(common.roster_rows("v2", families=True))
    st.markdown(
        "Everything else is the same in both: the charge sheet, the profiles, the sequence, the output formats and "
        f"the reasoning setting (`{load_config()['versions']['reasoning']}`). That setting is a name: two models set "
        "to it may not think equally long, and answers also change from run to run. One trial of each version shows "
        "how they can differ, not how they always do."
    )
    st.subheader("The rules that never bend")
    st.markdown(
        "- **Advocates are isolated.** An advocate never sees another advocate's argument.\n"
        "- **Judges are isolated.** A judge never sees another judge's profile, reasoning or ruling. The code gives "
        "every step its input through an explicit function, and tests check it.\n"
        "- **The rulings are never merged.** There is no vote, no count and no single answer for the whole bench. "
        "Each ruling stands alone, and so does each reader's judgment of them.\n"
        "- **Only the agreed facts and the series count.** Agents may cite the agreed facts (F1 to F8) and events in "
        "the HBO series up to S8E6. A prediction or a \"what if\" has to be labelled as one. Nothing from the novels, "
        "interviews, fan theories or modern criminal law is allowed.\n"
        "- **Jon is judged by what he knew at that moment.** Nothing that happened after the killing is evidence.\n"
        "- **Judges do not impersonate thinkers.** Each judge applies principles drawn from three books and says "
        "where this fictional case goes beyond them. It does not speak for Kant, Mill or Arendt."
    )
    st.subheader("The audit trail")
    st.markdown("Everything about how this was built and what each trial did is in the repository:")
    for label, path in AUDIT:
        kind = "tree" if path.endswith("/") else "blob"
        st.markdown(f"- [{label}]({common.REPO_URL}/{kind}/main/{path.rstrip('/')}) (`{path}`)")
    st.markdown(f"Source code: [{common.REPO_URL}]({common.REPO_URL})")
    st.caption(common.TEMPORARY_NOTE)
