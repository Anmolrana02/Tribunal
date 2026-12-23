"""Run files: what is saved, that it is atomic, that keys never reach the disk."""
import json
import re
import threading

import pytest
from helpers import GEMINI_KIT, FakeCreate, advocate_outputs

from tribunal.agents import run_advocate
from tribunal.llm import LLMClient
from tribunal.prompts import build_advocate_prompt
from tribunal.storage import (
    KeyInRunFile, RunStorageError, RunStore, agent_entry, find_run, list_runs, prompt_hash, usage,
)

SETTINGS = {**GEMINI_KIT.settings, "role_depth": {"advocates": "high", "judges": "high"}}


def store(tmp_path, **kw):
    return RunStore.create(settings=SETTINGS, seed=7, case_id="TRB-JS-001", runs_dir=tmp_path, **kw)


def an_entry(slug="jon_snow", thinking=30):
    from test_advocates import VALID

    fake = FakeCreate([GEMINI_KIT.reply(VALID, thinking_tokens=thinking)])
    result = run_advocate(slug, LLMClient(GEMINI_KIT.settings, create=fake))
    p = build_advocate_prompt(slug)
    return agent_entry(role="advocate", system=p.system, user=p.user, records=result.records,
                       output=result.output.model_dump(mode="json")), result


def test_the_file_is_named_by_timestamp_and_run_id_and_exists_at_once(tmp_path):
    s = store(tmp_path, run_id="abc12345")
    assert re.fullmatch(r"\d{8}T\d{6}Z_abc12345\.json", s.path.name)
    d = json.loads(s.path.read_text(encoding="utf-8"))
    assert d["run_id"] == "abc12345" and d["status"] == "running" and d["agents"] == {} and d["seed"] == 7


def test_the_header_has_everything_the_audit_trail_needs(tmp_path):
    d = store(tmp_path).data
    for key in ("run_id", "created", "updated", "git_commit", "git_dirty", "provider", "settings",
                "seed", "status", "case_id", "agents", "resumes"):
        assert key in d, key
    assert d["settings"]["role_depth"] == {"advocates": "high", "judges": "high"}
    assert d["settings"]["model"] and d["provider"] == "gemini"
    assert re.fullmatch(r"[0-9a-f]{40}", d["git_commit"] or "")


def test_an_agent_entry_has_prompt_raw_parsed_errors_usage_and_records(tmp_path):
    entry, result = an_entry()
    for key in ("role", "status", "input_hash", "prompt", "raw_reply", "output", "error",
                "validation_errors", "usage", "records"):
        assert key in entry, key
    p = build_advocate_prompt("jon_snow")
    assert entry["prompt"] == {"system": p.system, "user": p.user}
    assert entry["input_hash"] == prompt_hash(p.system, p.user)
    assert json.loads(entry["raw_reply"]) and entry["output"]["agent"]["slug"] == "jon_snow"
    u = entry["usage"]
    assert (u["input_tokens"], u["output_tokens"], u["thinking_tokens"]) == (100, 50, 30)
    assert u["total_tokens"] == 180 and u["validation_retries"] == 0 and u["rate_limit_retries"] == 0
    assert entry["records"][0]["request"]  # exactly what was sent


def test_a_failed_agent_is_saved_with_its_error_and_every_record(tmp_path):
    from test_advocates import fixture

    bad = GEMINI_KIT.reply(fixture("invalid_advocate_2_arguments.json"))
    c = LLMClient(GEMINI_KIT.settings, create=FakeCreate([bad] * 3))
    from tribunal.agents import AdvocateFailed

    with pytest.raises(AdvocateFailed) as info:
        run_advocate("tyrion", c)
    p = build_advocate_prompt("tyrion")
    e = agent_entry(role="advocate", system=p.system, user=p.user, records=info.value.records,
                    output=None, error=str(info.value))
    assert e["status"] == "failed" and e["output"] is None and "no valid output" in e["error"]
    assert len(e["records"]) == 3 and len(e["validation_errors"]) == 3
    assert e["usage"]["validation_retries"] == 2


def test_every_save_rewrites_the_file_with_the_agents_so_far(tmp_path):
    s = store(tmp_path)
    entry, _ = an_entry()
    s.save_agent("jon_snow", entry)
    on_disk = json.loads(s.path.read_text(encoding="utf-8"))
    assert list(on_disk["agents"]) == ["jon_snow"] and on_disk["status"] == "running"
    s.save_agent("tyrion", an_entry("tyrion")[0])
    assert list(json.loads(s.path.read_text(encoding="utf-8"))["agents"]) == ["jon_snow", "tyrion"]
    s.finish("ok")
    assert json.loads(s.path.read_text(encoding="utf-8"))["status"] == "ok"
    assert not list(tmp_path.glob("*.tmp"))  # the atomic write leaves no temp file behind


def test_it_loads_back_the_same(tmp_path):
    s = store(tmp_path, run_id="deadbeef")
    s.save_agent("jon_snow", an_entry()[0])
    s.finish("partial", "judge_b_mill failed")
    again = RunStore.load("deadbeef", tmp_path)
    assert again.data == json.loads(json.dumps(s.data)) and again.status == "partial"
    assert find_run(s.path, tmp_path) == s.path and RunStore.load(s.path).run_id == "deadbeef"
    from tribunal.schemas import AdvocateOutput

    assert AdvocateOutput.model_validate(again.agent("jon_snow")["output"]).agent.name == "Jon Snow"


def test_an_unknown_run_or_status_is_an_error(tmp_path):
    with pytest.raises(RunStorageError):
        RunStore.load("nope", tmp_path)
    with pytest.raises(RunStorageError):
        store(tmp_path).finish("won")


def test_parallel_saves_all_survive(tmp_path):
    s = store(tmp_path)
    entry, _ = an_entry()
    threads = [threading.Thread(target=s.save_agent, args=(f"agent_{i}", entry)) for i in range(16)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(json.loads(s.path.read_text(encoding="utf-8"))["agents"]) == 16


def test_a_crash_while_writing_keeps_the_last_good_file(tmp_path, monkeypatch):
    s = store(tmp_path)
    s.save_agent("jon_snow", an_entry()[0])
    before = s.path.read_text(encoding="utf-8")
    import os

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        s.save_agent("tyrion", an_entry("tyrion")[0])
    assert s.path.read_text(encoding="utf-8") == before


# --- keys never reach the disk ------------------------------------------------------------------

def test_the_real_key_values_are_refused_and_nothing_is_written(tmp_path, monkeypatch):
    marker = "FAKE" + "KEYMARKER" + "0123456789"
    monkeypatch.setenv("GEMINI_API_KEY", "AI" + "za" + marker)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk" + "-ant-" + marker)
    s = store(tmp_path)
    before = s.path.read_text(encoding="utf-8")
    entry, _ = an_entry()
    entry["raw_reply"] = "oops " + "AI" + "za" + marker
    with pytest.raises(KeyInRunFile):
        s.save_agent("jon_snow", entry)
    entry["raw_reply"] = "oops " + "sk" + "-ant-" + marker
    with pytest.raises(KeyInRunFile):
        s.save_agent("jon_snow", entry)
    assert s.path.read_text(encoding="utf-8") == before


def test_a_key_shaped_string_is_refused_but_an_opaque_signature_is_not(tmp_path):
    s = store(tmp_path)
    entry, _ = an_entry()
    entry["raw_reply"] = "AI" + "za" + "A" * 35
    with pytest.raises(KeyInRunFile):
        s.save_agent("jon_snow", entry)
    entry["raw_reply"] = "CiQBase64" + "x" * 40 + "sk-" + "y" * 40  # a thought signature with "sk-" inside
    s.save_agent("jon_snow", entry)


def test_the_settings_saved_hold_no_key(tmp_path):
    text = store(tmp_path).path.read_text(encoding="utf-8")
    assert "API_KEY" not in text and "api_key" not in text.lower().replace("api_key_env", "")


# --- listing ------------------------------------------------------------------------------------

def test_list_runs_shows_id_date_and_status_and_skips_the_smoke_folder(tmp_path):
    a, b = store(tmp_path, run_id="aaaaaaaa"), store(tmp_path, run_id="bbbbbbbb")
    b.finish("failed", "x")
    (tmp_path / "smoke").mkdir()
    (tmp_path / "smoke" / "session9_x.json").write_text("{}", encoding="utf-8")
    (tmp_path / "20260101T000000Z_cccccccc.json").write_text("{not json", encoding="utf-8")
    rows = {r["run_id"]: r for r in list_runs(tmp_path)}
    assert rows["aaaaaaaa"]["status"] == "running" and rows["bbbbbbbb"]["status"] == "failed"
    assert rows["cccccccc"]["status"] == "unreadable" and len(rows) == 3
    assert rows["aaaaaaaa"]["created"] and rows["aaaaaaaa"]["model"]


def test_usage_sums_every_call_including_thinking():
    entry, _ = an_entry(thinking=10)
    u = usage(entry["records"] + entry["records"])
    assert u["calls"] == 2 and u["thinking_tokens"] == 20 and u["total_tokens"] == 320


def test_redact_keys_removes_the_real_values_and_key_shapes(monkeypatch):
    from tribunal.storage import redact_keys

    marker = "FAKE" + "KEYMARKER" + "0123456789"
    monkeypatch.setenv("GEMINI_API_KEY", "AI" + "za" + marker)
    text = f"failed at https://x?key={'AI' + 'za' + marker} and again {'sk' + '-ant-' + 'A' * 30}"
    out = redact_keys(text)
    assert marker not in out and "sk-ant-" not in out and out.count("***") == 2
    assert redact_keys("nothing secret here") == "nothing secret here"
