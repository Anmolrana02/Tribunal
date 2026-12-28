"""config.yaml: the roster for v1 and v2, and the settings every role shares."""
import pytest

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.config import (
    REPO_ROOT, ConfigError, llm_settings, load_config, model_key, roster,
)

SLUGS = (*ADVOCATE_SLUGS, *JUDGE_SLUGS)


def good(provider="gemini"):
    return {
        "versions": {
            "reasoning": "medium",
            "v1": {"provider": provider, "model": "model-from-yaml",
                   **({"usd_per_1m": [1, 5], "host": "host-1"} if provider == "openrouter" else {})},
            "v2": {"provider": "openrouter",
                   "agents": {s: {"model": f"vendor-{i}/model-{i}", "host": f"host-{i}", "usd_per_1m": [0.5, 2]} for i, s in enumerate(SLUGS)}},
        },
        "llm": {"max_tokens": 16000},
        "retries": {"max_validation_retries": 2, "max_rate_limit_retries": 4,
                    "backoff_base_s": 2, "backoff_max_s": 30},
    }


# --- the repo's own config -------------------------------------------------------------------

def test_the_repo_v1_is_one_gemini_model_at_medium_for_all_seven_roles():
    r = roster("v1")
    assert tuple(r) == SLUGS
    assert {(s["provider"], s["model"], s["thinking_level"]) for s in r.values()} == {("gemini", "gemini-3.8-flash", "medium")}
    assert all(s["max_tokens"] >= 16000 and s["role_depth"] == {"advocates": "medium", "judges": "medium"} for s in r.values())


def test_the_repo_v2_is_seven_different_models_at_the_same_setting_or_not_configured():
    if not load_config()["versions"]["v2"]["agents"]:
        with pytest.raises(ConfigError, match="v2 is not configured yet"):
            roster("v2")
        return
    r = roster("v2")
    assert len({model_key(s["model"]) for s in r.values()}) == 7
    assert {s["reasoning_effort"] for s in r.values()} == {"medium"} and {s["provider"] for s in r.values()} == {"openrouter"}


def test_the_repo_config_has_no_sampling_parameters_anywhere():
    text = (REPO_ROOT / "config.yaml").read_text(encoding="utf-8")
    code_lines = [l for l in text.splitlines() if not l.lstrip().startswith("#")]
    for key in ("temperature", "top_p", "top_k"):
        assert not any(key in l for l in code_lines)


# --- the version rules --------------------------------------------------------------------------

def test_a_good_config_gives_both_rosters():
    v1, v2 = roster("v1", good()), roster("v2", good())
    assert len({s["model"] for s in v1.values()}) == 1 and len({s["model"] for s in v2.values()}) == 7
    assert v2["tyrion"]["price_in"] == 0.5 and v2["tyrion"]["price_out"] == 2.0


@pytest.mark.parametrize("same_as_jon", ["vendor-0/model-0", "other-vendor/model-0", "vendor-0/model-0:free", "vendor-0/MODEL-0"])
def test_a_v2_config_where_any_two_roles_share_a_model_is_rejected(same_as_jon):
    for slug in SLUGS[1:]:
        cfg = good()
        cfg["versions"]["v2"]["agents"][slug]["model"] = same_as_jon
        with pytest.raises(ConfigError, match=f"jon_snow and {slug} share"):
            roster("v2", cfg)


def test_a_v2_config_that_reaches_one_model_through_two_providers_is_rejected():
    cfg = good()
    cfg["versions"]["v2"]["agents"]["tyrion"] = {"provider": "gemini", "model": "gemini-3.8-flash"}
    cfg["versions"]["v2"]["agents"]["judge_a_kant"]["model"] = "google/gemini-3.8-flash"
    with pytest.raises(ConfigError, match="tyrion and judge_a_kant share"):
        roster("v2", cfg)


@pytest.mark.parametrize("slug", SLUGS)
def test_a_v1_config_with_more_than_one_model_is_rejected(slug):
    cfg = good()
    cfg["versions"]["v1"]["agents"] = {slug: {"model": "another-model"}}
    with pytest.raises(ConfigError, match="v1 must use one model"):
        roster("v1", cfg)


def test_a_v1_config_with_two_providers_is_rejected():
    cfg = good()
    cfg["versions"]["v1"]["agents"] = {"tyrion": {"provider": "anthropic"}}
    with pytest.raises(ConfigError, match="v1 must use one model"):
        roster("v1", cfg)


def test_a_v2_role_without_a_model_is_rejected():
    cfg = good()
    del cfg["versions"]["v2"]["agents"]["judge_c_arendt"]
    with pytest.raises(ConfigError, match="judge_c_arendt.* has no model"):
        roster("v2", cfg)


# --- one reasoning setting for both versions ------------------------------------------------------

@pytest.mark.parametrize("level", ["low", "medium", "high"])
def test_v1_and_v2_get_the_same_reasoning_setting(level):
    cfg = good()
    cfg["versions"]["reasoning"] = level
    assert {s["thinking_level"] for s in roster("v1", cfg).values()} == {level}
    assert {s["reasoning_effort"] for s in roster("v2", cfg).values()} == {level}


@pytest.mark.parametrize("key", ["reasoning", "thinking_level", "reasoning_effort", "effort", "max_tokens"])
@pytest.mark.parametrize("place", ["v1", "v2", "agent"])
def test_no_version_or_role_can_have_its_own_reasoning_or_token_setting(key, place):
    cfg = good()
    v = cfg["versions"]
    (v["v2"]["agents"]["tyrion"] if place == "agent" else v[place])[key] = "high"
    with pytest.raises(ConfigError, match=f"{key} cannot be set per version or role"):
        roster("v1" if place == "v1" else "v2", cfg)


# --- nothing outside config.yaml chooses a model ----------------------------------------------------

def test_the_environment_cannot_change_the_roster(monkeypatch):
    before = roster("v1"), roster("v2", good())
    for name in ("GEMINI_MODEL", "ANTHROPIC_MODEL", "TRIBUNAL_MODEL", "TRIBUNAL_EFFORT", "TRIBUNAL_THINKING_LEVEL",
                 "TRIBUNAL_THINKING_LEVEL_JUDGES"):
        monkeypatch.setenv(name, "low")
    monkeypatch.setenv("TRIBUNAL_PROVIDER", "anthropic")
    assert (roster("v1"), roster("v2", good())) == before


# --- refusals ------------------------------------------------------------------------------------

@pytest.mark.parametrize("provider", ["gemini", "anthropic", "openrouter"])
def test_every_provider_can_play_v1(provider):
    assert llm_settings(good(provider))["provider"] == provider


@pytest.mark.parametrize("where", ["llm", "versions", "v1", "agent"])
@pytest.mark.parametrize("key", ["temperature", "top_p", "top_k"])
def test_sampling_parameters_are_refused(where, key):
    cfg = good()
    v = cfg["versions"]
    {"llm": cfg["llm"], "versions": v, "v1": v["v1"], "agent": v["v2"]["agents"]["tyrion"]}[where][key] = 0.7
    with pytest.raises(ConfigError, match=key):
        roster("v2" if where == "agent" else "v1", cfg)


@pytest.mark.parametrize("change", [
    lambda c: c["versions"].update(reasoning="extreme"),
    lambda c: c["versions"].pop("reasoning"),
    lambda c: c["llm"].update(max_tokens=0),
    lambda c: c["versions"]["v2"].update(provider="openai"),
    lambda c: c["versions"]["v2"].pop("provider"),
    lambda c: c["retries"].update(max_validation_retries=-1),
    lambda c: c["versions"]["v2"]["agents"].update(clerk={"model": "x"}),
    lambda c: c["versions"]["v2"]["agents"]["tyrion"].pop("usd_per_1m"),
    lambda c: c["versions"]["v2"]["agents"]["tyrion"].update(usd_per_1m=[1]),
    lambda c: c["versions"]["v2"]["agents"]["tyrion"].pop("host"),
    lambda c: c["versions"]["v2"]["agents"]["tyrion"].update(host=["a", "b"]),
    lambda c: c["versions"]["v2"]["agents"]["tyrion"].update(host=" "),
    lambda c: c["versions"]["v2"]["agents"]["tyrion"].update(usd_per_1m=[0, 1]),
    lambda c: c["versions"].pop("v2"),
])
def test_bad_values_are_refused(change):
    cfg = good()
    change(cfg)
    with pytest.raises(ConfigError):
        roster("v2", cfg)


def test_an_unknown_version_is_refused():
    with pytest.raises(ConfigError, match="unknown version"):
        roster("v3", good())


# --- rate-limit retries (Session 5) --------------------------------------------------------

def test_rate_limit_settings_are_read_from_config():
    s = llm_settings(good("gemini"))
    assert (s["max_rate_limit_retries"], s["backoff_base_s"], s["backoff_max_s"]) == (4, 2, 30)
    r = llm_settings()  # the repo's config.yaml
    assert r["max_rate_limit_retries"] >= 1 and 0 < r["backoff_base_s"] <= r["backoff_max_s"]
    assert r["max_validation_retries"] == 2  # a separate setting


@pytest.mark.parametrize("change", [
    lambda r: r.update(max_rate_limit_retries=-1),
    lambda r: r.update(max_rate_limit_retries="4"),
    lambda r: r.update(backoff_base_s=0),
    lambda r: r.update(backoff_max_s=1, backoff_base_s=2),
    lambda r: r.pop("backoff_max_s"),
    lambda r: r.pop("max_rate_limit_retries"),
])
def test_bad_rate_limit_settings_are_refused(change):
    cfg = good("gemini")
    change(cfg["retries"])
    with pytest.raises(ConfigError):
        llm_settings(cfg)


# --- host pins (Session 11) ------------------------------------------------------------------

def test_every_v2_seat_in_config_yaml_is_pinned_to_one_host():
    assert {slug: seat["host"] for slug, seat in roster("v2").items()} == {
        "jon_snow": "xai", "tyrion": "moonshotai", "daenerys": "together", "grey_worm": "google-vertex/global",
        "judge_a_kant": "google-vertex/global", "judge_b_mill": "openai", "judge_c_arendt": "fireworks"}


def test_a_host_makes_no_sense_for_a_provider_that_is_not_openrouter():
    cfg = good("gemini")
    cfg["versions"]["v1"]["host"] = "somewhere"
    with pytest.raises(ConfigError, match="host"):
        roster("v1", cfg)
