"""Secrets for the web app: st.secrets first, then .env / the environment (local runs).

Nothing here prints, logs or returns a secret to a page. The values go into ``os.environ``
(where the providers already look), and ``ACCESS_CODE`` is only
compared, never shown.
"""
from __future__ import annotations

import hmac
import os
from collections.abc import Mapping
from typing import Any

from tribunal.config import load_env

# What the app may take from st.secrets. Anything else in the file is ignored.
# Keys only: who plays each role is chosen in config.yaml and nowhere else.
ENV_NAMES = ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY")
ACCESS_CODE_NAME = "ACCESS_CODE"


def _streamlit_secrets() -> Mapping[str, Any]:
    """st.secrets, or nothing if there is no secrets file (local run without one)."""
    try:
        import streamlit as st

        return dict(st.secrets)  # raises when no secrets.toml exists
    except Exception:  # noqa: BLE001 - "no secrets configured" is a normal state
        return {}


def secret(name: str, secrets: Mapping[str, Any] | None = None) -> str | None:
    """One secret: st.secrets wins, then .env / the environment. Empty counts as missing."""
    load_env()
    source = _streamlit_secrets() if secrets is None else secrets
    value = source.get(name)
    if value is None or str(value).strip() == "":
        value = os.environ.get(name)
    value = None if value is None else str(value).strip()
    return value or None


def apply_to_environment(secrets: Mapping[str, Any] | None = None) -> list[str]:
    """Put the app's secrets into os.environ so the existing config and providers find them.

    Returns the NAMES that were set from st.secrets (never the values).
    """
    load_env()
    source = _streamlit_secrets() if secrets is None else secrets
    applied = []
    for name in ENV_NAMES:
        value = source.get(name)
        if value is not None and str(value).strip():
            os.environ[name] = str(value).strip()
            applied.append(name)
    return applied


def access_code(secrets: Mapping[str, Any] | None = None) -> str | None:
    return secret(ACCESS_CODE_NAME, secrets)


def check_access_code(entered: str | None, expected: str | None) -> bool:
    """Constant-time comparison. No configured code means no entry: the page fails closed."""
    if not expected or not entered:
        return False
    return hmac.compare_digest(entered.strip().encode("utf-8"), expected.encode("utf-8"))
