"""Load config.yaml, with optional environment-variable overrides.

Environment overrides: TRIBUNAL_PROVIDER, TRIBUNAL_MODEL, TRIBUNAL_EFFORT.
The API key is never in config: it comes from ANTHROPIC_API_KEY (.env locally,
Streamlit secrets when deployed).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SUPPORTED_PROVIDERS = ("anthropic",)
EFFORTS = ("low", "medium", "high", "xhigh", "max")


class ConfigError(Exception):
    """config.yaml is missing something we need. Stop and ask the user."""


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or REPO_ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    llm = cfg.setdefault("llm", {})
    for key, env in (("provider", "TRIBUNAL_PROVIDER"), ("model", "TRIBUNAL_MODEL"), ("effort", "TRIBUNAL_EFFORT")):
        if value := os.environ.get(env):
            llm[key] = value
    return cfg


def llm_settings(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """The llm section, checked. Raises ConfigError if the provider or model is not set."""
    cfg = cfg if cfg is not None else load_config()
    llm = cfg.get("llm") or {}
    if not llm.get("provider"):
        raise ConfigError("config.yaml has no llm.provider: ask the user which provider to use")
    if llm["provider"] not in SUPPORTED_PROVIDERS:
        raise ConfigError(f"llm.provider {llm['provider']!r} is not supported (supported: {SUPPORTED_PROVIDERS})")
    if not llm.get("model"):
        raise ConfigError("config.yaml has no llm.model: ask the user which model to use")
    if "temperature" in llm:
        raise ConfigError("llm.temperature is not allowed: the API rejects it. Use llm.effort")
    if llm.get("effort") not in EFFORTS:
        raise ConfigError(f"llm.effort must be one of {EFFORTS}, not {llm.get('effort')!r}")
    if not isinstance(llm.get("max_tokens"), int) or llm["max_tokens"] <= 0:
        raise ConfigError("llm.max_tokens must be a positive integer")
    retries = (cfg.get("retries") or {}).get("max_validation_retries")
    if not isinstance(retries, int) or retries < 0:
        raise ConfigError("retries.max_validation_retries must be an integer of 0 or more")
    return {**llm, "max_validation_retries": retries}
