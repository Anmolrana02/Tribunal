"""The smoke script's saving logic, with the fake API (no network, no key)."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import SETTINGS, FakeCreate, make_message
from test_advocates import fixture, marked

from tribunal.assets import ADVOCATE_SLUGS
from tribunal.llm import LLMClient

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "smoke_advocates.py"
spec = importlib.util.spec_from_file_location("smoke_advocates", SCRIPT)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def test_smoke_saves_outputs_records_and_totals(tmp_path):
    replies = [make_message(marked("jon_snow")), make_message(fixture("invalid_advocate_2_arguments.json")),
               make_message(marked("tyrion"))]
    replies += [make_message(marked(s)) for s in ADVOCATE_SLUGS[2:]]
    path, saved = smoke.run_smoke(LLMClient(SETTINGS, create=FakeCreate(replies)), tmp_path)
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert path.parent == tmp_path and path.name.startswith("session3_") and path.suffix == ".json"
    assert on_disk["status"] == "ok"
    assert list(on_disk["advocates"]) == list(ADVOCATE_SLUGS)
    assert on_disk["totals"]["calls"] == 5 and on_disk["totals"]["retries"] == 1
    assert on_disk["totals"]["total_tokens"] == 5 * 150
    assert on_disk["advocates"]["tyrion"]["output"]["agent"]["name"] == "Tyrion Lannister"
    assert len(on_disk["advocates"]["tyrion"]["records"]) == 2
    assert on_disk["settings"]["model"] == "claude-sonnet-5-5"


def test_smoke_saves_a_failure_with_all_records(tmp_path):
    bad = make_message(fixture("invalid_advocate_2_arguments.json"))
    replies = [make_message(marked("jon_snow")), bad, bad, bad]
    path, _ = smoke.run_smoke(LLMClient(SETTINGS, create=FakeCreate(replies)), tmp_path)
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["status"] == "failed" and on_disk["failed_advocate"] == "tyrion"
    assert len(on_disk["failed_records"]) == 3
    assert list(on_disk["advocates"]) == ["jon_snow"]
    assert on_disk["totals"]["calls"] == 4


def test_without_a_key_it_stops_before_any_call():
    import os

    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    code = (
        "import importlib.util,sys,os;"
        f"spec=importlib.util.spec_from_file_location('s',r'{SCRIPT}');m=importlib.util.module_from_spec(spec);"
        "spec.loader.exec_module(m);"
        "m.load_dotenv=lambda *a,**k:None;"
        "sys.exit(m.main())"
    )
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert out.returncode == 2
    assert "ANTHROPIC_API_KEY is not set" in out.stderr and "No call was made" in out.stderr
