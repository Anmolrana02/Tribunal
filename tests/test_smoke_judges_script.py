"""The judge smoke script's loading and saving, with the fake API (no network, no key)."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import FakeCreate, advocate_outputs

from tribunal.assets import JUDGE_SLUGS
from tribunal.llm import LLMClient

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "smoke_judges.py"
spec = importlib.util.spec_from_file_location("smoke_judges", SCRIPT)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)

VALID = json.loads((Path(__file__).parent / "fixtures" / "valid_judge.json").read_text(encoding="utf-8"))
BAD = json.loads((Path(__file__).parent / "fixtures" / "invalid_judge_1_reason.json").read_text(encoding="utf-8"))


def test_the_session3_run_file_loads_as_four_parsed_arguments_and_nothing_else():
    args = smoke.load_arguments()
    assert list(args) == ["jon_snow", "tyrion", "daenerys", "grey_worm"]
    assert all(type(a).__name__ == "AdvocateOutput" for a in args.values())


def test_a_failed_advocate_run_is_refused(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"status": "failed", "advocates": {}}), encoding="utf-8")
    with pytest.raises(ValueError):
        smoke.load_arguments(p)


def test_smoke_saves_rulings_orders_usage_and_records(kit, tmp_path):
    replies = [kit.reply(VALID, thinking_tokens=10), kit.reply(BAD), kit.reply(VALID), kit.reply(VALID)]
    path, _ = smoke.run_smoke(LLMClient(kit.settings, create=FakeCreate(replies)), advocate_outputs(), tmp_path, seed=5, source=None)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert path.parent == tmp_path and path.name.startswith("session4_")
    assert d["status"] == "ok" and d["seed"] == 5 and d["provider"] == kit.name
    assert list(d["judges"]) == list(JUDGE_SLUGS)
    for slug, j in d["judges"].items():
        assert sorted(j["argument_order"]) == ["daenerys", "grey_worm", "jon_snow", "tyrion"]
        assert j["output"]["agent"]["slug"] == slug and j["output"]["verdict"] in ("JUSTIFIED", "NOT JUSTIFIED")
    assert d["judges"]["judge_a_kant"]["usage"]["thinking_tokens"] == (0 if kit.name == "anthropic" else 10)
    assert d["judges"]["judge_b_mill"]["usage"]["retries"] == 1
    assert len(d["judges"]["judge_b_mill"]["records"]) == 2
    assert not [k for k in d if k in ("verdicts", "tally", "summary", "result", "count")]


def test_smoke_saves_a_failure_with_all_records(kit, tmp_path):
    bad = kit.reply(BAD)
    replies = [kit.reply(VALID), bad, bad, bad]
    path, _ = smoke.run_smoke(LLMClient(kit.settings, create=FakeCreate(replies)), advocate_outputs(), tmp_path, source=None)
    d = json.loads(path.read_text(encoding="utf-8"))
    assert d["status"] == "failed" and d["failed_judge"] == "judge_b_mill"
    assert len(d["failed_records"]) == 3 and len(d["failed_order"]) == 4
    assert list(d["judges"]) == ["judge_a_kant"]


def test_the_saved_file_never_contains_an_api_key(kit, tmp_path, monkeypatch):
    marker = "FAKE" + "KEYMARKER" + "0123456789"
    monkeypatch.setenv("GEMINI_API_KEY", "AI" + "za" + marker)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk" + "-ant-" + marker)
    c = LLMClient(kit.settings, create=FakeCreate([kit.reply(VALID) for _ in JUDGE_SLUGS]))
    path, _ = smoke.run_smoke(c, advocate_outputs(), tmp_path, source=None)
    assert marker not in path.read_text(encoding="utf-8")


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
