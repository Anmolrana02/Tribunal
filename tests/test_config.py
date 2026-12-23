import pytest

from tribunal.config import ConfigError, llm_settings, load_config


def good():
    return {
        "llm": {"provider": "anthropic", "model": "claude-sonnet-5-5", "effort": "high", "max_tokens": 16000},
        "retries": {"max_validation_retries": 2},
    }


def test_config_parses():
    cfg = load_config()
    assert cfg["llm"]["provider"]
    assert cfg["llm"]["model"]
    assert cfg["retries"]["max_validation_retries"] == 2


def test_repo_config_is_valid_and_has_no_temperature():
    s = llm_settings()
    assert s["model"] == "claude-sonnet-5-5"
    assert s["effort"] == "high"
    assert s["max_tokens"] >= 16000
    assert "temperature" not in load_config()["llm"]


def test_missing_provider_asks_the_user():
    cfg = good()
    del cfg["llm"]["provider"]
    with pytest.raises(ConfigError, match="ask the user which provider"):
        llm_settings(cfg)


def test_missing_model_asks_the_user():
    cfg = good()
    cfg["llm"]["model"] = ""
    with pytest.raises(ConfigError, match="ask the user which model"):
        llm_settings(cfg)


def test_temperature_is_refused_because_the_api_rejects_it():
    cfg = good()
    cfg["llm"]["temperature"] = 0.7
    with pytest.raises(ConfigError, match="temperature"):
        llm_settings(cfg)


@pytest.mark.parametrize("key,value", [("effort", "extreme"), ("max_tokens", 0), ("provider", "openai")])
def test_bad_values_are_refused(key, value):
    cfg = good()
    cfg["llm"][key] = value
    with pytest.raises(ConfigError):
        llm_settings(cfg)


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("TRIBUNAL_EFFORT", "low")
    monkeypatch.setenv("TRIBUNAL_MODEL", "claude-haiku-5-5")
    s = llm_settings()
    assert (s["effort"], s["model"]) == ("low", "claude-haiku-5-5")
