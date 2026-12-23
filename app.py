"""The Tribunal web app (Streamlit). Run it with:  uv run streamlit run app.py

This file only sets the page up and chooses the pages; the pages live in
``src/tribunal/ui/`` and ``app_pages/``.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:  # also works when the package is not installed (hosted deploy)
    sys.path.insert(0, str(ROOT / "src"))

import streamlit as st  # noqa: E402

from tribunal.ui import common  # noqa: E402

st.set_page_config(page_title="The Tribunal", page_icon="⚖️", layout="wide")
common.bootstrap()

pages = [
    st.Page("app_pages/trials.py", title="Trials", icon="📜", default=True),
    st.Page("app_pages/run_trial.py", title="Run a trial", icon="▶️", url_path="run"),
    st.Page("app_pages/case_file.py", title="Case file", icon="📂", url_path="case"),
    st.Page("app_pages/about.py", title="About", icon="ℹ️", url_path="about"),
]
st.navigation(pages).run()
st.sidebar.caption(f"Case {common.CASE_ID}")
