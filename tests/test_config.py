import pytest

from tribunal.config import ConfigError, llm_settings, load_config


def good(provider="gemini"):
    return {
        "llm": {
            "provider": provider,
            "max_tokens": 16000,
            "gemini": {"model": "gemini-from-yaml", "thinking_level": "high"},
            "anthropic": {"model": "claude-from-yaml", "effort": "high"},
        },
        "retries": {"max_validation_retries": 2, "max_rate_limit_retries": 4,
                    "backoff_base_s": 2, "backoff_max_s": 30},
    }


def test_config_parses():
    cfg = load_config()
    assert cfg["llm"]["provider"] == "gemini"
    assert cfg["retries"]["max_validation_retries"] == 2


def test_repo_config_is_valid_and_chooses_gemini():
    s = llm_settings()
    assert s["provider"] == "gemini"
    assert s["model"] == "gemini-3.8-flash"
    assert s["thinking_level"] == "high"
    assert s["max_tokens"] >= 16000
    assert "effort" not in s


def test_the_repo_config_has_no_sampling_parameters_anywhere():
    text = (load_config.__globals__["REPO_ROOT"] / "config.yaml").read_text(encoding="utf-8")
    code_lines = [l for l in text.splitlines() if not l.lstrip().startswith("#")]
    for key in ("temperature", "top_p", "top_k"):
        assert not any(key in l for l in code_lines)


# --- config chooses the provider --------------------------------------------------------

def test_provider_choice_comes_from_config():
    g, a = llm_settings(good("gemini")), llm_settings(good("anthropic"))
    assert (g["provider"], g["model"], g["thinking_level"]) == ("gemini", "gemini-from-yaml", "high")
    assert (a["provider"], a["model"], a["effort"]) == ("anthropic", "claude-from-yaml", "high")
    assert "thinking_level" not in a and "effort" not in g


def test_provider_can_be_switched_by_environment(monkeypatch):
    monkeypatch.setenv("TRIBUNAL_PROVIDER", "anthropic")
    assert llm_settings(good("gemini"))["provider"] == "anthropic"


def test_gemini_model_from_env_beats_config(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-from-env")
    assert llm_settings(good("gemini"))["model"] == "gemini-from-env"
    assert llm_settings(good("anthropic"))["model"] == "claude-from-yaml"  # not used for the other provider


def test_model_precedence_is_provider_env_then_tribunal_env_then_yaml(monkeypatch):
    monkeypatch.setenv("TRIBUNAL_MODEL", "from-tribunal-env")
    assert llm_settings(good("gemini"))["model"] == "from-tribunal-env"
    monkeypatch.setenv("GEMINI_MODEL", "from-gemini-env")
    assert llm_settings(good("gemini"))["model"] == "from-gemini-env"


def test_anthropic_model_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-env")
    assert llm_settings(good("anthropic"))["model"] == "claude-env"


def test_effort_and_thinking_level_overrides(monkeypatch):
    monkeypatch.setenv("TRIBUNAL_THINKING_LEVEL", "low")
    monkeypatch.setenv("TRIBUNAL_EFFORT", "max")
    assert llm_settings(good("gemini"))["thinking_level"] == "low"
    assert llm_settings(good("anthropic"))["effort"] == "max"


# --- refusals ------------------------------------------------------------------------------

def test_missing_provider_asks_the_user():
    cfg = good()
    del cfg["llm"]["provider"]
    with pytest.raises(ConfigError, match="ask the user which provider"):
        llm_settings(cfg)


@pytest.mark.parametrize("provider", ["gemini", "anthropic"])
def test_missing_model_asks_the_user(provider):
    cfg = good(provider)
    cfg["llm"][provider]["model"] = ""
    with pytest.raises(ConfigError, match="ask the user which model"):
        llm_settings(cfg)


@pytest.mark.parametrize("where", ["llm", "gemini"])
@pytest.mark.parametrize("key", ["temperature", "top_p", "top_k"])
def test_sampling_parameters_are_refused(where, key):
    cfg = good()
    (cfg["llm"] if where == "llm" else cfg["llm"]["gemini"])[key] = 0.7
    with pytest.raises(ConfigError, match=key):
        llm_settings(cfg)


@pytest.mark.parametrize("change", [
    lambda c: c["llm"]["gemini"].update(thinking_level="extreme"),
    lambda c: c["llm"].update(max_tokens=0),
    lambda c: c["llm"].update(provider="openai"),
    lambda c: c["retries"].update(max_validation_retries=-1),
])
def test_bad_values_are_refused(change):
    cfg = good()
    change(cfg)
    with pytest.raises(ConfigError):
        llm_settings(cfg)


def test_bad_anthropic_effort_is_refused():
    cfg = good("anthropic")
    cfg["llm"]["anthropic"]["effort"] = "extreme"
    with pytest.raises(ConfigError, match="effort"):
        llm_settings(cfg)


# --- per-role depth (Session 4) ------------------------------------------------------------

@pytest.mark.parametrize("provider,key", [("gemini", "thinking_level"), ("anthropic", "effort")])
def test_roles_default_to_the_provider_value(provider, key):
    s = llm_settings(good(provider))
    assert s["role_depth"] == {"advocates": "high", "judges": "high"} and s[key] == "high"


def test_the_repo_config_keeps_both_roles_at_the_current_value():
    s = llm_settings()
    assert s["role_depth"] == {"advocates": "high", "judges": "high"}


def test_roles_can_differ_and_an_unset_role_uses_the_default():
    cfg = good("gemini")
    cfg["llm"]["gemini"]["roles"] = {"judges": "low"}
    assert llm_settings(cfg)["role_depth"] == {"advocates": "high", "judges": "low"}


def test_role_env_beats_global_env_beats_yaml(monkeypatch):
    cfg = good("gemini")
    cfg["llm"]["gemini"]["roles"] = {"advocates": "medium", "judges": "medium"}
    monkeypatch.setenv("TRIBUNAL_THINKING_LEVEL", "low")
    assert llm_settings(cfg)["role_depth"] == {"advocates": "low", "judges": "low"}
    monkeypatch.setenv("TRIBUNAL_THINKING_LEVEL_JUDGES", "minimal")
    assert llm_settings(cfg)["role_depth"] == {"advocates": "low", "judges": "minimal"}


def test_bad_or_unknown_roles_are_refused():
    cfg = good("gemini")
    cfg["llm"]["gemini"]["roles"] = {"judges": "extreme"}
    with pytest.raises(ConfigError):
        llm_settings(cfg)
    cfg["llm"]["gemini"]["roles"] = {"clerks": "low"}
    with pytest.raises(ConfigError):
        llm_settings(cfg)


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
