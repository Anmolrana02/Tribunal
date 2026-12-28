"""The command line, with the fake API: run, list, show, and that show never tallies (FR10)."""
import re

import pytest
from helpers import RATE, Router
from test_graph import BAD_ADVOCATE, BAD_JUDGE

from tribunal import cli
from tribunal.assets import JUDGE_SLUGS
from tribunal.llm import LLMClient
from tribunal.storage import RunStore


def factory_for(kit, router):
    return lambda slug: LLMClient({**kit.settings, **RATE, "role_depth": {"advocates": "high", "judges": "high"}},
                             create=router, sleep=lambda s: None)


def run(kit, router, tmp_path, *argv):
    args = cli.build_parser().parse_args(["run", *argv])
    return cli.cmd_run(args, tmp_path, factory_for(kit, router))


def test_run_prints_the_run_id_and_wall_clock_time_and_exits_0(kit, tmp_path, capsys):
    assert run(kit, Router(kit), tmp_path, "--seed", "20261223") == 0
    out = capsys.readouterr().out
    [path] = list(tmp_path.glob("*.json"))
    run_id = path.stem.split("_")[-1]
    assert f"run id: {run_id}" in out and "status: ok" in out and "seed: 20261223" in out
    assert re.search(r"wall-clock time: \d+\.\d+s", out)
    assert "think" in out and "grey_worm" in out and "judge_c_arendt" in out  # tokens per agent
    assert f"show {run_id}" in out


def test_run_without_a_seed_picks_one_and_saves_it(kit, tmp_path, capsys):
    run(kit, Router(kit), tmp_path)
    [path] = list(tmp_path.glob("*.json"))
    assert isinstance(RunStore.load(path).data["seed"], int)


def test_run_exits_1_for_a_failed_or_partial_run(kit, tmp_path, capsys):
    assert run(kit, Router(kit, script={"tyrion": [BAD_ADVOCATE] * 3}), tmp_path, "--seed", "1") == 1
    assert "status: failed" in capsys.readouterr().out
    assert run(kit, Router(kit, script={"judge_b_mill": [BAD_JUDGE] * 3}), tmp_path, "--seed", "2") == 1
    assert "status: partial" in capsys.readouterr().out


def test_resume_through_the_cli(kit, tmp_path, capsys):
    run(kit, Router(kit, script={"judge_c_arendt": [BAD_JUDGE] * 3}), tmp_path, "--seed", "3")
    [path] = list(tmp_path.glob("*.json"))
    run_id = path.stem.split("_")[-1]
    capsys.readouterr()
    second = Router(kit)
    assert run(kit, second, tmp_path, "--resume", run_id) == 0
    assert second.calls == {"judge_c_arendt": 1}
    assert f"resuming run {run_id}" in capsys.readouterr().out
    assert run(kit, Router(kit), tmp_path, "--resume", run_id, "--seed", "4") == 1  # another seed is refused
    assert "keeps its seed" in capsys.readouterr().err


def test_run_without_a_key_stops_before_any_call(kit, tmp_path, monkeypatch, capsys):
    from tribunal import config

    one = {**config.load_config(), "versions": {"reasoning": "high", "v1": {
        "provider": kit.name, "model": "m", "usd_per_1m": [1, 1], **({"host": "h"} if kit.name == "openrouter" else {})}}}
    monkeypatch.setattr(config, "load_config", lambda path=None: one)
    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    args = cli.build_parser().parse_args(["run", "--seed", "1"])
    assert cli.cmd_run(args, tmp_path) == 2
    err = capsys.readouterr().err
    assert f"{kit.name.upper()}_API_KEY is not set" in err and "No call was made" in err and not list(tmp_path.glob("*.json"))


def test_list_shows_runs_with_status_and_date(kit, tmp_path, capsys):
    run(kit, Router(kit), tmp_path, "--seed", "1")
    run(kit, Router(kit, script={"tyrion": [BAD_ADVOCATE] * 3}), tmp_path, "--seed", "2")
    capsys.readouterr()
    assert cli.cmd_list(cli.build_parser().parse_args(["list"]), tmp_path) == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 3 and "ok" in out and "failed" in out and re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", out)
    empty = tmp_path / "none"
    empty.mkdir()
    cli.cmd_list(None, empty)
    assert "no saved runs" in capsys.readouterr().out


def _show(kit, tmp_path, capsys, router=None):
    run(kit, router or Router(kit), tmp_path, "--seed", "5")
    [path] = list(tmp_path.glob("*.json"))
    capsys.readouterr()
    assert cli.cmd_show(cli.build_parser().parse_args(["show", path.stem.split("_")[-1]]), tmp_path) == 0
    return capsys.readouterr().out


def test_show_prints_each_advocate_then_each_judge_on_its_own(kit, tmp_path, capsys):
    out = _show(kit, tmp_path, capsys)
    names = ["Jon Snow (Defense)", "Tyrion Lannister (Defense)", "Daenerys Targaryen (Prosecution)", "Grey Worm (Prosecution)"]
    at = [out.index(n) for n in names]
    assert at == sorted(at) and out.index("JUDGES") > at[-1]
    for n in ("Judge A", "Judge B", "Judge C"):
        assert n in out
    assert out.count("  Verdict: ") == 3 and out.count("  Main principle: ") == 3 and out.count("  Doubt: ") == 3
    for slug in ("JON_SNOW", "GREY_WORM"):
        assert f"MARK-{slug}" in out
    for j in JUDGE_SLUGS:
        assert f"MARK-{j.upper()}" in out  # each judge's own principle, printed under its own name
    first, second = out.index("Judge A"), out.index("Judge B")
    assert "MARK-JUDGE_A_KANT" in out[first:second] and "MARK-JUDGE_B_MILL" not in out[first:second]


def test_show_has_no_tally_count_majority_or_summary(kit, tmp_path, capsys):
    out = _show(kit, tmp_path, capsys).lower()
    for word in ("majority", "tally", "unanimous", "consensus", "overall", "combined", "total", "in favour", "in favor",
                 "split", "outcome", "result", "agree"):
        assert word not in out, word
    body = out.split("advocates", 1)[1]  # below the header, which holds the date and the model name
    assert not re.search(r"\b\d\s*(?:-|:|to|of|out of)\s*\d\b", body)
    assert not re.search(r"\b(one|two|three|\d+) (?:judges?|rulings?|verdicts?)\b", body)
    assert out.count("verdict:") == 3  # one per judge; nothing else mentions a verdict


def test_show_with_the_same_verdict_from_every_judge_still_does_not_summarise(kit, tmp_path, capsys):
    out = _show(kit, tmp_path, capsys, Router(kit)).lower()  # the default fake gives all three the same verdict
    assert out.count("not justified") == 3 and "all " not in out and "every judge" not in out


def test_show_a_failed_run_says_which_agent_failed_and_why(kit, tmp_path, capsys):
    out = _show(kit, tmp_path, capsys, Router(kit, script={"tyrion": [BAD_ADVOCATE] * 3}))
    assert "(failed)" in out and "tyrion: FAILED" in out and "judges did not run" in out
    assert out.count("did not run") >= 3  # the three judges


def test_show_a_partial_run_prints_the_rulings_that_exist(kit, tmp_path, capsys):
    out = _show(kit, tmp_path, capsys, Router(kit, script={"judge_b_mill": [BAD_JUDGE] * 3}))
    assert "(partial)" in out and "judge_b_mill: FAILED" in out and out.count("  Verdict: ") == 2


def test_show_an_unknown_run_is_an_error(tmp_path, capsys):
    assert cli.cmd_show(cli.build_parser().parse_args(["show", "nope"]), tmp_path) == 1
    assert "no saved run" in capsys.readouterr().err


def test_main_parses_and_dispatches(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "RUNS_DIR", tmp_path)
    assert cli.build_parser().parse_args(["run", "--seed", "7", "--resume", "abc"]).resume == "abc"
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args([])
