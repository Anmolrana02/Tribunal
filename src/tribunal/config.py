"""Load config.yaml: the roster (who plays each role), the app limits and the retry settings.

The roster is the only place that says which model plays which role. ``versions.v1`` names one
provider and model for all 7 roles. ``versions.v2`` names a different model for each role.
``versions.reasoning`` is one setting for both versions; every provider gets the same word in its
own field (Gemini ``thinking_level``, OpenRouter ``reasoning.effort``, Anthropic ``effort``).

Nothing here can be overridden from the environment, so a leftover variable or app secret can
never change who plays a role. API keys are never in config: they come from .env locally and
Streamlit secrets when deployed.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
VERSIONS = ("v1", "v2")
DEFAULT_VERSION = "v1"
# provider -> (the name of its reasoning setting, the values it accepts)
DEPTHS = {
    "gemini": ("thinking_level", ("minimal", "low", "medium", "high", "xhigh")),
    "openrouter": ("reasoning_effort", ("minimal", "low", "medium", "high", "xhigh", "max")),
    "anthropic": ("effort", ("low", "medium", "high", "xhigh", "max")),
}
SUPPORTED_PROVIDERS = tuple(DEPTHS)
SAMPLING_KEYS = ("temperature", "top_p", "top_k")
ROLES = ("advocates", "judges")
SEAT_KEYS = {"provider", "model", "usd_per_1m", "host"}  # all that may differ between two seats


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


def agent_slugs() -> tuple[str, ...]:
    from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS  # assets imports this module

    return (*ADVOCATE_SLUGS, *JUDGE_SLUGS)


# --- the roster -----------------------------------------------------------------------------------

def model_key(model: str) -> str:
    """The model itself, whatever route it is reached by: "google/gemini-x:free" is "gemini-x"."""
    return model.split("/")[-1].split(":")[0].strip().lower()


def check_roster(version: str, seats: dict[str, dict[str, Any]]) -> None:
    """v1 must have one provider and model for every role, v2 a different model for every role."""
    if version not in VERSIONS:
        raise ConfigError(f"unknown version {version!r} (known: {', '.join(VERSIONS)})")
    if version == "v1":
        used = sorted({f"{s['provider']}/{s['model']}" for s in seats.values()})
        if len(used) != 1:
            raise ConfigError(f"v1 must use one model for all 7 roles, but the roster has {len(used)}: {', '.join(used)}")
        return
    first: dict[str, str] = {}
    for slug, seat in seats.items():
        key = model_key(seat["model"])
        if key in first:
            raise ConfigError(f"v2 must use 7 different models, but {first[key]} and {slug} share {key!r}")
        first[key] = slug


def _no_sampling(*places: Any) -> None:
    for place in places:
        for key in SAMPLING_KEYS:
            if key in (place or {}):
                raise ConfigError(f"{key} is not allowed in config: it is rejected or ignored by the API")


def _common_settings(cfg: dict[str, Any]) -> dict[str, Any]:
    """Max tokens and retry settings: the same for every role in both versions."""
    max_tokens = (cfg.get("llm") or {}).get("max_tokens")
    if not isinstance(max_tokens, int) or max_tokens <= 0:
        raise ConfigError("llm.max_tokens must be a positive integer")
    wait = cfg.get("retries") or {}
    for key in ("max_validation_retries", "max_rate_limit_retries"):
        if not isinstance(wait.get(key), int) or wait[key] < 0:
            raise ConfigError(f"retries.{key} must be an integer of 0 or more")
    for key in ("backoff_base_s", "backoff_max_s"):
        if not isinstance(wait.get(key), (int, float)) or wait[key] <= 0:
            raise ConfigError(f"retries.{key} must be a positive number of seconds")
    if wait["backoff_max_s"] < wait["backoff_base_s"]:
        raise ConfigError("retries.backoff_max_s must be at least retries.backoff_base_s")
    return {
        "max_tokens": max_tokens,
        "max_validation_retries": wait["max_validation_retries"],
        "max_rate_limit_retries": wait["max_rate_limit_retries"],  # 429 / 5xx waits, apart from validation
        "backoff_base_s": wait["backoff_base_s"],
        "backoff_max_s": wait["backoff_max_s"],
    }


def seat_settings(seat: dict[str, Any], reasoning: Any, common: dict[str, Any], where: str) -> dict[str, Any]:
    """Everything one role's ``LLMClient`` needs, flat and checked."""
    provider, model = seat.get("provider"), seat.get("model")
    if provider not in SUPPORTED_PROVIDERS:
        raise ConfigError(f"{where}: provider {provider!r} is not supported (supported: {', '.join(SUPPORTED_PROVIDERS)})")
    if not model or not isinstance(model, str):
        raise ConfigError(f"{where} has no model: ask the user which model to use")
    key, allowed = DEPTHS[provider]
    if reasoning not in allowed:
        raise ConfigError(f"versions.reasoning must be one of {allowed} for {provider}, not {reasoning!r}")
    out = {"provider": provider, "model": model, **common, key: reasoning,
           "role_depth": {role: reasoning for role in ROLES}}
    host = seat.get("host")
    if host is not None:
        if provider != "openrouter" or not isinstance(host, str) or not host.strip():
            raise ConfigError(f"{where}: host must be the slug of one OpenRouter host, and only OpenRouter has hosts")
        out["host"] = host
    if provider == "openrouter":
        price = seat.get("usd_per_1m")
        if not (isinstance(price, list) and len(price) == 2
                and all(isinstance(p, (int, float)) and not isinstance(p, bool) and p > 0 for p in price)):
            raise ConfigError(f"{where} needs usd_per_1m: [input price, output price] (US dollars per million tokens)")
        out["price_in"], out["price_out"] = float(price[0]), float(price[1])
    return out


def roster(version: str = DEFAULT_VERSION, cfg: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    """{agent slug: settings} for one version, checked. Raises ConfigError if it is not usable."""
    load_env()
    cfg = cfg if cfg is not None else load_config()
    if version not in VERSIONS:
        raise ConfigError(f"unknown version {version!r} (known: {', '.join(VERSIONS)})")
    versions = cfg.get("versions") or {}
    section = versions.get(version) or {}
    agents = section.get("agents") or {}
    if not section.get("model") and not agents:
        raise ConfigError(f"{version} is not configured yet: config.yaml has no models under versions.{version}")
    _no_sampling(cfg.get("llm"), versions, section, *agents.values())
    slugs = agent_slugs()
    unknown = sorted(set(agents) - set(slugs))
    if unknown:
        raise ConfigError(f"versions.{version}.agents has unknown roles: {', '.join(unknown)}")
    default = {k: v for k, v in section.items() if k != "agents"}
    common = _common_settings(cfg)
    out = {}
    for slug in slugs:
        seat = {**default, **(agents.get(slug) or {})}
        extra = sorted(set(seat) - SEAT_KEYS)
        if extra:
            raise ConfigError(f"versions.{version}: {', '.join(extra)} cannot be set per version or role; "
                              "both versions share every other setting")
        out[slug] = seat_settings(seat, versions.get("reasoning"), common, f"versions.{version} ({slug})")
        if out[slug]["provider"] == "openrouter" and "host" not in out[slug]:
            raise ConfigError(f"versions.{version} ({slug}) needs a host: one model can behave differently on two hosts")
    check_roster(version, out)
    return out


def llm_settings(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """The settings of v1's one model (scripts and single calls)."""
    return next(iter(roster("v1", cfg).values()))


def seat_of(settings: dict[str, Any], slug: str) -> dict[str, Any]:
    """What the run record says about who plays a role: provider, model, reasoning setting."""
    from tribunal.assets import JUDGE_SLUGS

    role = "judges" if slug in JUDGE_SLUGS else "advocates"
    reasoning = (settings.get("role_depth") or {}).get(role) or settings.get(DEPTHS[settings["provider"]][0])
    seat = {"provider": settings["provider"], "model": settings["model"], "reasoning": reasoning}
    return {**seat, "host": settings["host"]} if settings.get("host") else seat  # the pinned host, if there is one


def budget_limit(cfg: dict[str, Any] | None = None) -> float:
    """``budget.openrouter_usd``: the most this project may spend on OpenRouter, in US dollars."""
    cfg = cfg if cfg is not None else load_config()
    value = (cfg.get("budget") or {}).get("openrouter_usd")
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise ConfigError(f"budget.openrouter_usd must be a positive number of dollars, not {value!r}")
    return float(value)


APP_KEYS = ("daily_trial_cap", "daily_trial_cap_v2", "max_concurrent_trials", "max_wrong_codes")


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


def public_access_code(cfg: dict[str, Any] | None = None) -> str | None:
    """``app.public_access_code``: a code the run page shows to everyone, or None to use the private secret."""
    cfg = cfg if cfg is not None else load_config()
    value = (cfg.get("app") or {}).get("public_access_code")
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"app.public_access_code must be text in quotes, not {value!r}")
    return value.strip()
