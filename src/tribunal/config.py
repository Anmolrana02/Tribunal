"""Load config.yaml, with environment-variable overrides.

Provider: ``llm.provider`` (override: TRIBUNAL_PROVIDER). Model: GEMINI_MODEL /
ANTHROPIC_MODEL (from .env or the environment), else TRIBUNAL_MODEL, else the
provider's ``model`` in config.yaml. Effort / thinking level: TRIBUNAL_EFFORT /
TRIBUNAL_THINKING_LEVEL. Per role (advocates, judges): ``roles`` under the provider in
config.yaml; a role that is not set uses the provider default. Precedence for a role:
TRIBUNAL_EFFORT_<ROLE> / TRIBUNAL_THINKING_LEVEL_<ROLE>, then the global env override, then
``roles`` in config.yaml, then the provider default. API keys are never in config: GEMINI_API_KEY or
ANTHROPIC_API_KEY come from .env locally and Streamlit secrets when deployed.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SUPPORTED_PROVIDERS = ("gemini", "anthropic")
EFFORTS = ("low", "medium", "high", "xhigh", "max")  # anthropic
THINKING_LEVELS = ("minimal", "low", "medium", "high", "xhigh")  # gemini
MODEL_ENV = {"gemini": "GEMINI_MODEL", "anthropic": "ANTHROPIC_MODEL"}
SAMPLING_KEYS = ("temperature", "top_p", "top_k")
ROLES = ("advocates", "judges")


class ConfigError(Exception):
    """config.yaml is missing something we need. Stop and ask the user."""


def load_env() -> None:
    """Read .env into the environment (existing variables win). Skipped in tests."""
    if os.environ.get("TRIBUNAL_NO_DOTENV"):
        return
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or REPO_ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def llm_settings(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Settings for the chosen provider, flat and checked.

    Raises ConfigError (ask the user) if the provider or model is missing or unsupported.
    """
    load_env()
    cfg = cfg if cfg is not None else load_config()
    llm = cfg.get("llm") or {}
    provider = os.environ.get("TRIBUNAL_PROVIDER") or llm.get("provider")
    if not provider:
        raise ConfigError("config.yaml has no llm.provider: ask the user which provider to use")
    if provider not in SUPPORTED_PROVIDERS:
        raise ConfigError(f"llm.provider {provider!r} is not supported (supported: {SUPPORTED_PROVIDERS})")
    section = llm.get(provider) or {}
    for place in (llm, section):
        for key in SAMPLING_KEYS:
            if key in place:
                raise ConfigError(f"{key} is not allowed in config: it is rejected or ignored by the API")
    model = os.environ.get(MODEL_ENV[provider]) or os.environ.get("TRIBUNAL_MODEL") or section.get("model")
    if not model:
        raise ConfigError(f"no model for provider {provider!r}: set llm.{provider}.model or "
                          f"{MODEL_ENV[provider]}; ask the user which model to use")
    if not isinstance(llm.get("max_tokens"), int) or llm["max_tokens"] <= 0:
        raise ConfigError("llm.max_tokens must be a positive integer")
    retries = (cfg.get("retries") or {}).get("max_validation_retries")
    if not isinstance(retries, int) or retries < 0:
        raise ConfigError("retries.max_validation_retries must be an integer of 0 or more")
    wait = cfg.get("retries") or {}
    rate_retries = wait.get("max_rate_limit_retries")
    if not isinstance(rate_retries, int) or rate_retries < 0:
        raise ConfigError("retries.max_rate_limit_retries must be an integer of 0 or more")
    for key in ("backoff_base_s", "backoff_max_s"):
        if not isinstance(wait.get(key), (int, float)) or wait[key] <= 0:
            raise ConfigError(f"retries.{key} must be a positive number of seconds")
    if wait["backoff_max_s"] < wait["backoff_base_s"]:
        raise ConfigError("retries.backoff_max_s must be at least retries.backoff_base_s")
    out: dict[str, Any] = {
        "provider": provider,
        "model": model,
        "max_tokens": llm["max_tokens"],
        "max_validation_retries": retries,
        "max_rate_limit_retries": rate_retries,  # 429 / 5xx waits, separate from validation retries
        "backoff_base_s": wait["backoff_base_s"],
        "backoff_max_s": wait["backoff_max_s"],
    }
    key, allowed, env = (
        ("effort", EFFORTS, "TRIBUNAL_EFFORT") if provider == "anthropic"
        else ("thinking_level", THINKING_LEVELS, "TRIBUNAL_THINKING_LEVEL")
    )
    default = os.environ.get(env) or section.get(key)
    if default not in allowed:
        raise ConfigError(f"llm.{provider}.{key} must be one of {allowed}, not {default!r}")
    out[key] = default
    configured = section.get("roles") or {}
    for role in configured:
        if role not in ROLES:
            raise ConfigError(f"llm.{provider}.roles has unknown role {role!r} (known: {ROLES})")
    by_role = {}
    for role in ROLES:
        value = os.environ.get(f"{env}_{role.upper()}") or os.environ.get(env) or configured.get(role) or default
        if value not in allowed:
            raise ConfigError(f"llm.{provider}.roles.{role} must be one of {allowed}, not {value!r}")
        by_role[role] = value
    out["role_depth"] = by_role  # the effort / thinking level used for each role
    return out


APP_KEYS = ("daily_trial_cap", "max_concurrent_trials", "max_wrong_codes")


def app_settings(cfg: dict[str, Any] | None = None) -> dict[str, int]:
    """The web app's limits from config.yaml ``app:``. Every one must be a positive integer."""
    cfg = cfg if cfg is not None else load_config()
    app = cfg.get("app") or {}
    out: dict[str, int] = {}
    for key in APP_KEYS:
        value = app.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ConfigError(f"app.{key} must be a positive integer, not {value!r}")
        out[key] = value
    return out
