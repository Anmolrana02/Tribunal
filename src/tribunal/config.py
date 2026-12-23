"""Load config.yaml, with environment-variable overrides.

Provider: ``llm.provider`` (override: TRIBUNAL_PROVIDER). Model: GEMINI_MODEL /
ANTHROPIC_MODEL (from .env or the environment), else TRIBUNAL_MODEL, else the
provider's ``model`` in config.yaml. Effort / thinking level: TRIBUNAL_EFFORT /
TRIBUNAL_THINKING_LEVEL. API keys are never in config: GEMINI_API_KEY or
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
    out: dict[str, Any] = {
        "provider": provider,
        "model": model,
        "max_tokens": llm["max_tokens"],
        "max_validation_retries": retries,
    }
    if provider == "anthropic":
        effort = os.environ.get("TRIBUNAL_EFFORT") or section.get("effort")
        if effort not in EFFORTS:
            raise ConfigError(f"llm.anthropic.effort must be one of {EFFORTS}, not {effort!r}")
        out["effort"] = effort
    else:
        level = os.environ.get("TRIBUNAL_THINKING_LEVEL") or section.get("thinking_level")
        if level not in THINKING_LEVELS:
            raise ConfigError(f"llm.gemini.thinking_level must be one of {THINKING_LEVELS}, not {level!r}")
        out["thinking_level"] = level
    return out
