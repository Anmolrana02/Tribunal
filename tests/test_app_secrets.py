"""Secrets and app limits: st.secrets first, .env fallback, nothing leaked, fail closed."""
import subprocess
from pathlib import Path

import pytest

from tribunal import app_secrets
from tribunal.config import ConfigError, app_settings, public_access_code

ROOT = Path(__file__).resolve().parents[1]


def test_repo_app_settings_are_positive_integers():
    s = app_settings()
    assert s == {"daily_trial_cap": 10, "daily_trial_cap_v2": 3, "max_concurrent_trials": 2, "max_wrong_codes": 5}


@pytest.mark.parametrize("bad", [0, -1, "5", None, 2.5, True])
def test_bad_app_settings_are_refused(bad):
    for key in ("daily_trial_cap", "daily_trial_cap_v2", "max_concurrent_trials", "max_wrong_codes"):
        cfg = {"app": {"daily_trial_cap": 1, "daily_trial_cap_v2": 1, "max_concurrent_trials": 1, "max_wrong_codes": 1}}
        cfg["app"][key] = bad
        with pytest.raises(ConfigError, match=key):
            app_settings(cfg)
    with pytest.raises(ConfigError):
        app_settings({})


def test_the_public_access_code_is_optional_and_must_be_text():
    assert public_access_code({"app": {}}) is None
    assert public_access_code({"app": {"public_access_code": " abc "}}) == "abc"
    for bad in (1234567890, "", "  "):
        with pytest.raises(ConfigError, match="public_access_code"):
            public_access_code({"app": {"public_access_code": bad}})


def test_secrets_win_over_the_environment(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "from-env")
    assert app_secrets.secret("OPENROUTER_API_KEY", {"OPENROUTER_API_KEY": "from-secrets"}) == "from-secrets"
    assert app_secrets.secret("OPENROUTER_API_KEY", {}) == "from-env"
    assert app_secrets.secret("OPENROUTER_API_KEY", {"OPENROUTER_API_KEY": "  "}) == "from-env"  # blank counts as missing
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert app_secrets.secret("OPENROUTER_API_KEY", {}) is None


def test_apply_puts_only_the_known_names_into_the_environment(monkeypatch):
    for n in app_secrets.ENV_NAMES:
        monkeypatch.delenv(n, raising=False)
    monkeypatch.delenv("ACCESS_CODE", raising=False)
    applied = app_secrets.apply_to_environment(
        {"GEMINI_API_KEY": "k" * 12, "OPENROUTER_API_KEY": "o" * 12, "ACCESS_CODE": "code", "GEMINI_MODEL": "other-model",
         "TRIBUNAL_PROVIDER": "anthropic", "SOMETHING_ELSE": "x"})
    import os

    assert applied == ["GEMINI_API_KEY", "OPENROUTER_API_KEY"]  # names, never values
    assert os.environ["GEMINI_API_KEY"] == "k" * 12 and os.environ["OPENROUTER_API_KEY"] == "o" * 12
    assert "ACCESS_CODE" not in os.environ and "SOMETHING_ELSE" not in os.environ
    assert "GEMINI_MODEL" not in os.environ and "TRIBUNAL_PROVIDER" not in os.environ  # keys only: the roster is in config


def test_a_missing_secrets_file_is_not_an_error(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .streamlit/secrets.toml here
    monkeypatch.setenv("ACCESS_CODE", "from-env")
    assert app_secrets.access_code() == "from-env"
    assert app_secrets.apply_to_environment() is not None


def test_the_access_code_check_fails_closed_and_ignores_case_only_by_exact_match():
    check = app_secrets.check_access_code
    assert check("open-sesame", "open-sesame") and check("  open-sesame ", "open-sesame")
    assert not check("Open-Sesame", "open-sesame") and not check("nope", "open-sesame")
    assert not check("", "open-sesame") and not check(None, "open-sesame")
    assert not check("anything", None) and not check("", None) and not check("", "")


def test_the_check_uses_a_constant_time_comparison():
    import inspect

    assert "compare_digest" in inspect.getsource(app_secrets.check_access_code)


def test_the_secrets_file_is_git_ignored_and_the_example_has_placeholders_only():
    ignored = subprocess.run(["git", "check-ignore", ".streamlit/secrets.toml"], cwd=ROOT,
                             capture_output=True, text=True).stdout
    assert ".streamlit/secrets.toml" in ignored
    example = (ROOT / ".streamlit" / "secrets.toml.example").read_text(encoding="utf-8")
    for name in ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "ACCESS_CODE"):
        assert name in example
    assert "your-key-here" in example
    import re

    assert not re.search(r"AIza[0-9A-Za-z_-]{20,}|sk-ant-[A-Za-z0-9_-]{10,}", example)
    tracked = subprocess.run(["git", "ls-files", ".streamlit"], cwd=ROOT, capture_output=True, text=True).stdout
    assert "secrets.toml\n" not in tracked.replace("secrets.toml.example", "")


def test_the_python_version_file_says_3_12():
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.12"
