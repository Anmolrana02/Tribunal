"""Load config.yaml, with optional environment-variable overrides."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or REPO_ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if provider := os.environ.get("TRIBUNAL_PROVIDER"):
        cfg["llm"]["provider"] = provider
    if model := os.environ.get("TRIBUNAL_MODEL"):
        cfg["llm"]["model"] = model
    return cfg
