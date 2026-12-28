"""Helpers for the web-app tests: real run files from the fake API, and all the text of a page."""
from __future__ import annotations

import re
from pathlib import Path

from helpers import GEMINI_KIT, OPENROUTER_KIT, RATE, Router
from streamlit.testing.v1 import AppTest

from tribunal.config import roster
from tribunal.graph import run_trial
from tribunal.llm import LLMClient

ROOT = Path(__file__).resolve().parents[1]


def fake_factory(router):
    return lambda slug: LLMClient({**GEMINI_KIT.settings, **RATE, "role_depth": {"advocates": "high", "judges": "low"}},
                             create=router, sleep=lambda s: None)


def make_run(runs_dir: Path, *, script=None, seed=20261223, source="cli"):
    router = Router(GEMINI_KIT, script=script)
    return run_trial(seed=seed, factory=fake_factory(router), runs_dir=runs_dir, source=source)


def v2_factory(router):
    """Fake clients for the real v2 roster of config.yaml."""
    seats = roster("v2")
    return lambda slug: LLMClient({**seats[slug], **RATE}, create=router, sleep=lambda s: None)


def make_v2_run(runs_dir: Path, *, script=None, seed=20261228, source="cli"):
    return run_trial(seed=seed, version="v2", factory=v2_factory(Router(OPENROUTER_KIT, script=script)),
                     runs_dir=runs_dir, source=source)


def copy_earlier_run(runs_dir: Path) -> str:
    """One of the real runs from before the two versions, byte for byte. Returns its run id."""
    source = ROOT / "runs" / "20261223T083129Z_13172617.json"
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / source.name).write_bytes(source.read_bytes())
    return "13172617"


def app(runs_dir: Path, **env) -> AppTest:
    import os

    os.environ["TRIBUNAL_RUNS_DIR"] = str(runs_dir)
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)


def all_text(at: AppTest) -> str:
    """Every piece of text on the page (main area and sidebar), lower-level elements included."""
    parts: list[str] = []

    def walk(node) -> None:
        for el in getattr(node, "children", {}).values():
            for attr in ("value", "body", "label"):  # the first that exists: value and body are the same text
                v = getattr(el, attr, None)
                if isinstance(v, str):
                    parts.append(v)
                    break
                if v is not None and hasattr(v, "to_string"):
                    parts.append(v.to_string())
                    break
            for opt in getattr(el, "options", None) or []:
                parts.append(str(opt))
            walk(el)

    walk(at.main)
    walk(at.sidebar)
    return "\n".join(parts)


# What no page may say (FR10). The About page states the rule without these words.
BANNED = re.compile(
    r"majority|\btall(?:y|ies|ied)|unanimous|consensus|overall (?:verdict|ruling|result|outcome)|combined (?:verdict|ruling)|"
    r"verdict count|\b(?:one|two|three|[0-3]) (?:of|out of) (?:the )?(?:three|3) (?:judges|rulings)\b|"
    r"\b\d\s*[-\u2013:]\s*\d\s*(?:for|to|in favou?r)|split (?:decision|verdict|ruling)",
    re.IGNORECASE,
)
