"""v1 (one model for 7 roles) and v2 (7 different models): same prompts, different models. No network."""
import json
from pathlib import Path

import pytest
from app_helpers import all_text, app
from helpers import GEMINI_KIT, OPENROUTER_KIT, Router
from test_config import SLUGS, good
from test_graph import BAD_JUDGE

from tribunal import cli
from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.config import ConfigError, load_config, model_key, roster
from tribunal.graph import run_trial
from tribunal.llm import LLMClient
from tribunal.storage import RunStore, list_runs, version_label

KITS = {"v1": GEMINI_KIT, "v2": OPENROUTER_KIT}
ROOT = Path(__file__).resolve().parents[1]


def factory(version, router, cfg=None):
    seats = roster(version, cfg or good())
    return lambda slug: LLMClient(seats[slug], create=router, sleep=lambda s: None)


def trial(version, tmp_path, router=None, cfg=None, **kw):
    router = router or Router(KITS[version])
    store = run_trial(version=version, factory=factory(version, router, cfg), runs_dir=tmp_path,
                      **{"seed": 20261228, **kw})
    return store, router


# --- the same trial, other models -------------------------------------------------------------------

def test_v1_and_v2_send_identical_prompts_and_differ_only_in_provider_model_and_reasoning_field(tmp_path):
    """The fake API gives both versions the same arguments, so the judges' prompts can be compared too."""
    seen = {}
    for version in ("v1", "v2"):
        store, router = trial(version, tmp_path)
        assert store.status == "ok"
        kit = KITS[version]
        seen[version] = {slug: {"system": kit.system_of(r), "turns": kit.turns(r), "max_tokens": kit.max_tokens_of(r),
                                "reasoning": kit.depth_of(r), "sampling": kit.sampling_of(r),
                                "required": kit.schema_of(r)["required"], "fields": sorted(kit.schema_of(r)["properties"])}
                         for slug, r in router.requests}
        seen[version + " prompts"] = {s: e["prompt"] for s, e in store.data["agents"].items()}
        seen[version + " orders"] = {j: store.agent(j)["argument_order"] for j in JUDGE_SLUGS}
        seen[version + " models"] = {slug: (kit.model_of(r)) for slug, r in router.requests}
    assert set(seen["v1"]) == set(SLUGS)
    assert seen["v1"] == seen["v2"]  # reasoning is the same word in both, sent in each provider's own field
    assert seen["v1 prompts"] == seen["v2 prompts"] and seen["v1 orders"] == seen["v2 orders"]
    assert len(set(seen["v1 models"].values())) == 1 and len(set(seen["v2 models"].values())) == 7


def test_both_rosters_have_the_same_settings_apart_from_provider_model_price_and_the_reasoning_field():
    v1, v2 = roster("v1", good()), roster("v2", good())
    own = {"provider", "model", "host", "price_in", "price_out", "thinking_level", "reasoning_effort"}
    for slug in SLUGS:
        assert {k: v for k, v in v1[slug].items() if k not in own} == {k: v for k, v in v2[slug].items() if k not in own}
        assert v1[slug]["thinking_level"] == v2[slug]["reasoning_effort"]


def test_each_role_is_played_by_its_own_roster_model(tmp_path):
    _, router = trial("v2", tmp_path)
    assert {slug: r["model"] for slug, r in router.requests} == {
        s: a["model"] for s, a in good()["versions"]["v2"]["agents"].items()}


def test_the_v2_roster_in_config_yaml_plays_a_trial_with_seven_models_of_seven_families(tmp_path):
    """The real roster against the fake API. The family is the vendor part of the OpenRouter name."""
    store, router = trial("v2", tmp_path, cfg=load_config())
    sent = {slug: r["model"] for slug, r in router.requests}
    assert store.status == "ok" and set(sent) == set(SLUGS)
    assert len({model_key(m) for m in sent.values()}) == 7
    assert len({m.split("/")[0] for m in sent.values()}) == 7


def test_a_retry_stays_with_the_same_model(tmp_path):
    router = Router(OPENROUTER_KIT, script={"judge_b_mill": [BAD_JUDGE]})
    trial("v2", tmp_path, router)
    assert len({r["model"] for s, r in router.requests if s == "judge_b_mill"}) == 1 and router.calls["judge_b_mill"] == 2


# --- the run record -----------------------------------------------------------------------------------

def test_the_record_has_the_version_and_every_agents_provider_and_model(tmp_path):
    for version in ("v1", "v2"):
        store, _ = trial(version, tmp_path)
        d = json.loads(store.path.read_text(encoding="utf-8"))
        assert d["version"] == version
        for slug, seat in roster(version, good()).items():
            assert d["roster"][slug] == {"provider": seat["provider"], "model": seat["model"], "reasoning": "medium",
                                         **({"host": seat["host"]} if version == "v2" else {})}
            assert (d["agents"][slug]["provider"], d["agents"][slug]["model"]) == (seat["provider"], seat["model"])
    assert "model" not in d["settings"] and d["settings"]["max_tokens"] == 16000  # v2: no single model to name


def test_a_trial_whose_clients_break_the_version_rule_is_refused_before_any_call(tmp_path):
    router = Router(GEMINI_KIT)
    with pytest.raises(ConfigError, match="7 different models"):
        run_trial(version="v2", factory=factory("v1", router), seed=1, runs_dir=tmp_path)
    with pytest.raises(ConfigError, match="one model for all 7"):
        run_trial(version="v1", factory=factory("v2", router), seed=1, runs_dir=tmp_path)
    assert router.total_calls() == 0 and not list(tmp_path.glob("*.json"))


# --- resume ------------------------------------------------------------------------------------------

def partial(version, tmp_path):
    return trial(version, tmp_path, Router(KITS[version], script={"judge_b_mill": [BAD_JUDGE] * 3}))[0]


def test_resume_keeps_the_version_and_refuses_the_other_one(tmp_path):
    store = partial("v2", tmp_path)
    with pytest.raises(ValueError, match="version changed"):
        trial("v1", tmp_path, resume=store.run_id, seed=None)
    router = Router(OPENROUTER_KIT)
    again = run_trial(factory=factory("v2", router), runs_dir=tmp_path, resume=store.run_id)  # no version given
    assert again.status == "ok" and again.data["version"] == "v2" and router.calls == {"judge_b_mill": 1}


def test_resume_refuses_a_changed_roster_even_for_one_role(tmp_path):
    store = partial("v2", tmp_path)
    cfg = good()
    cfg["versions"]["v2"]["agents"]["grey_worm"]["model"] = "vendor-9/model-9"
    with pytest.raises(ValueError, match="model changed for grey_worm"):
        trial("v2", tmp_path, cfg=cfg, resume=store.run_id, seed=None)
    cfg = good()
    cfg["versions"]["reasoning"] = "high"
    with pytest.raises(ValueError, match="reasoning changed"):
        trial("v2", tmp_path, cfg=cfg, resume=store.run_id, seed=None)


def test_a_resume_keeps_the_calls_of_the_failed_try_in_the_record(tmp_path):
    store = partial("v2", tmp_path)
    again, _ = trial("v2", tmp_path, resume=store.run_id, seed=None)
    [old] = again.data["superseded"]
    assert old["agent"] == "judge_b_mill" and old["status"] == "failed" and len(old["records"]) == 3


# --- runs from before the two versions ------------------------------------------------------------------

EARLIER = ("20261223T083129Z_13172617.json", "20261223T084144Z_775212c9.json")


def test_the_old_demo_runs_are_unchanged_read_as_v1_and_labelled_as_earlier():
    rows = {r["path"].name: r for r in list_runs(ROOT / "runs")}
    for name in EARLIER:
        data = json.loads((ROOT / "runs" / name).read_text(encoding="utf-8"))
        assert "version" not in data and "roster" not in data  # the file itself was never edited
        assert rows[name]["version"] == "v1" and rows[name]["label"] == "earlier v1 run, thinking high"
        assert version_label(data) == "earlier v1 run, thinking high"
        assert rows[name]["model"] == "gemini / gemini-3.8-flash"


def test_a_new_v1_run_is_not_labelled_as_earlier(tmp_path):
    store, _ = trial("v1", tmp_path)
    assert version_label(store.data) == "v1"


def test_an_old_high_run_cannot_be_resumed_at_medium(tmp_path):
    source = ROOT / "runs" / EARLIER[1]
    copy = tmp_path / source.name
    copy.write_bytes(source.read_bytes())
    cfg = good()
    cfg["versions"]["v1"]["model"] = "gemini-3.8-flash"
    with pytest.raises(ValueError, match="reasoning changed"):
        trial("v1", tmp_path, cfg=cfg, resume="775212c9", seed=None)
    assert copy.read_bytes() == source.read_bytes()


# --- the command line and the app ------------------------------------------------------------------------

def test_the_cli_takes_a_version_and_defaults_to_v1(tmp_path, capsys):
    parse = cli.build_parser().parse_args
    assert cli.cmd_run(parse(["run", "--version", "v2", "--seed", "1"]), tmp_path, factory("v2", Router(OPENROUTER_KIT))) == 0
    assert "version: v2" in capsys.readouterr().out
    assert cli.cmd_run(parse(["run", "--seed", "1"]), tmp_path, factory("v1", Router(GEMINI_KIT))) == 0
    assert "version: v1" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        parse(["run", "--version", "v3"])


def test_the_cli_refuses_to_resume_with_the_other_version(tmp_path, capsys):
    run_id = partial("v2", tmp_path).run_id
    args = cli.build_parser().parse_args(["run", "--resume", run_id, "--version", "v1"])
    assert cli.cmd_run(args, tmp_path, factory("v1", Router(GEMINI_KIT))) == 1
    assert "version changed" in capsys.readouterr().err


def test_an_unconfigured_v2_is_a_clear_error(tmp_path, monkeypatch, capsys):
    from tribunal import config

    cfg = good()
    cfg["versions"]["v2"]["agents"] = {}
    monkeypatch.setattr(config, "load_config", lambda path=None: cfg)
    assert cli.cmd_run(cli.build_parser().parse_args(["run", "--version", "v2"]), tmp_path) == 1
    assert "v2 is not configured yet" in capsys.readouterr().err and not list(tmp_path.glob("*.json"))


def test_list_and_show_name_the_version_and_the_models(tmp_path, capsys):
    store, _ = trial("v2", tmp_path)
    cli.cmd_list(None, tmp_path)
    out = capsys.readouterr().out
    assert "v2" in out and "7 different models" in out
    cli.cmd_show(cli.build_parser().parse_args(["show", store.run_id]), tmp_path)
    out = capsys.readouterr().out
    for i, slug in enumerate(SLUGS):
        assert f"  {slug}: openrouter / vendor-{i}/model-{i}\n" in out.split("ADVOCATES")[0]


def test_the_trials_page_names_the_version_and_who_played_each_role(tmp_path):
    trial("v2", tmp_path)
    text = all_text(app(tmp_path).run())
    assert "**Version**  \nv2" in text and "7 different models" in text
    for i in range(7):
        assert f"Played by openrouter / vendor-{i}/model-{i}" in text


def test_the_trials_page_labels_the_earlier_runs(tmp_path):
    source = ROOT / "runs" / EARLIER[0]
    (tmp_path / source.name).write_bytes(source.read_bytes())
    text = all_text(app(tmp_path).run())
    assert text.count("earlier v1 run, thinking high") >= 2  # in the picker and in the run info


def test_seven_different_keys():
    assert model_key("google/gemini-3.8-flash:nitro") == model_key("gemini-3.8-flash") == "gemini-3.8-flash"
    assert len(ADVOCATE_SLUGS) + len(JUDGE_SLUGS) == 7
