"""The smoke script's saving logic, with the fake API for each provider (no network, no key)."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import FakeCreate
from test_advocates import fixture, marked

from tribunal.assets import ADVOCATE_SLUGS
from tribunal.llm import LLMClient

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "smoke_advocates.py"
spec = importlib.util.spec_from_file_location("smoke_advocates", SCRIPT)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


def test_smoke_saves_outputs_records_and_totals(kit, tmp_path):
    replies = [kit.reply(marked("jon_snow"), thinking_tokens=10), kit.reply(fixture("invalid_advocate_2_arguments.json")),
               kit.reply(marked("tyrion"))]
    replies += [kit.reply(marked(s)) for s in ADVOCATE_SLUGS[2:]]
    path, saved = smoke.run_smoke(LLMClient(kit.settings, create=FakeCreate(replies)), tmp_path)
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert path.parent == tmp_path and path.name.startswith("session3_") and path.suffix == ".json"
    assert on_disk["status"] == "ok" and on_disk["provider"] == kit.name
    assert list(on_disk["advocates"]) == list(ADVOCATE_SLUGS)
    t = on_disk["totals"]
    assert t["calls"] == 5 and t["retries"] == 1
    assert (t["first_try_valid"], t["advocates_run"]) == (3, 4)  # tyrion needed a retry
    thinking = 0 if kit.name == "anthropic" else 10
    assert t["thinking_tokens"] == thinking
    assert t["total_tokens"] == 5 * 150 + thinking
    assert on_disk["advocates"]["tyrion"]["output"]["agent"]["name"] == "Tyrion Lannister"
    assert len(on_disk["advocates"]["tyrion"]["records"]) == 2
    assert on_disk["settings"]["model"] == kit.settings["model"]
    assert all(r["provider"] == kit.name for a in on_disk["advocates"].values() for r in a["records"])


def test_smoke_saves_a_failure_with_all_records(kit, tmp_path):
    bad = kit.reply(fixture("invalid_advocate_2_arguments.json"))
    replies = [kit.reply(marked("jon_snow")), bad, bad, bad]
    path, _ = smoke.run_smoke(LLMClient(kit.settings, create=FakeCreate(replies)), tmp_path)
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["status"] == "failed" and on_disk["failed_advocate"] == "tyrion"
    assert len(on_disk["failed_records"]) == 3
    assert list(on_disk["advocates"]) == ["jon_snow"]
    assert on_disk["totals"]["calls"] == 4
    assert (on_disk["totals"]["first_try_valid"], on_disk["totals"]["advocates_run"]) == (1, 2)


def test_the_saved_file_never_contains_an_api_key(kit, tmp_path, monkeypatch):
    marker = "FAKE" + "KEYMARKER" + "0123456789"  # built at runtime: no key-like string in the source
    monkeypatch.setenv("GEMINI_API_KEY", "AI" + "za" + marker)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk" + "-ant-" + marker)
    path, _ = smoke.run_smoke(LLMClient(kit.settings, create=FakeCreate([kit.reply(marked(s)) for s in ADVOCATE_SLUGS])), tmp_path)
    text = path.read_text(encoding="utf-8")
    assert marker not in text


@pytest.mark.parametrize("provider,key_env", [("gemini", "GEMINI_API_KEY"), ("anthropic", "GEMINI_API_KEY")])  # TRIBUNAL_PROVIDER no longer switches
def test_without_a_key_it_stops_before_any_call(provider, key_env):
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY")}
    env.update(TRIBUNAL_NO_DOTENV="1", TRIBUNAL_PROVIDER=provider)
    code = (
        "import importlib.util,sys;"
        f"spec=importlib.util.spec_from_file_location('s',r'{SCRIPT}');m=importlib.util.module_from_spec(spec);"
        "spec.loader.exec_module(m);"
        "m.load_dotenv=lambda *a,**k:None;"
        "sys.exit(m.main())"
    )
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert out.returncode == 2
    assert f"{key_env} is not set" in out.stderr and "No call was made" in out.stderr
