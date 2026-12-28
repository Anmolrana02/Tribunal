"""The documents a reviewer reads point only to files and tests that exist."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ("README.md", "SPEC.md", "CLAUDE.md", "docs/REQUIREMENTS_TRACE.md")
TRACE = (ROOT / "docs" / "REQUIREMENTS_TRACE.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", DOCS)
def test_every_relative_link_leads_to_a_file(name):
    doc = ROOT / name
    links = re.findall(r"\]\(([^)#\s]+)[^)]*\)", doc.read_text(encoding="utf-8"))
    missing = [x for x in links if not x.startswith("http") and not (doc.parent / x).exists()]
    assert not missing, missing


def test_every_test_in_the_requirements_trace_exists():
    cited = set(re.findall(r"`(test_\w+\.py)::(test_\w+)`", TRACE))
    assert len(cited) > 40 and TRACE.count(".py::") == len(re.findall(r"`test_\w+\.py::test_\w+`", TRACE))
    missing = [f"{f}::{t}" for f, t in cited
               if not re.search(rf"^def {t}\(", (ROOT / "tests" / f).read_text(encoding="utf-8"), re.M)]
    assert not missing, missing


def test_the_trace_starts_with_the_two_versions_and_covers_every_fr_of_the_spec():
    first_row = re.search(r"^\|[-|]+\|\n(.*)$", TRACE, re.M).group(1)
    assert "Two versions" in first_row
    wanted = re.findall(r"^\| (FR\d+) \|", (ROOT / "SPEC.md").read_text(encoding="utf-8"), re.M)
    assert len(wanted) == 12 and re.findall(r"^\| (FR\d+) \|", TRACE, re.M) == wanted


def test_the_readme_first_screen_has_the_app_both_versions_and_the_findings():
    top = (ROOT / "README.md").read_text(encoding="utf-8").split("## How it works")[0]
    for needle in ("https://tribunal-1.streamlit.app/", "--version v1", "--version v2", "## Headline findings",
                   "eval/results/summary.md"):
        assert needle in top, needle


def test_the_readme_roster_is_the_one_in_config_yaml():
    from tribunal.config import roster

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert all(f"`{seat['model']}`" in readme for v in ("v1", "v2") for seat in roster(v).values())
