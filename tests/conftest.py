import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

ENV_VARS = (
    "GEMINI_MODEL", "ANTHROPIC_MODEL", "TRIBUNAL_MODEL", "TRIBUNAL_PROVIDER",
    "TRIBUNAL_EFFORT", "TRIBUNAL_THINKING_LEVEL",
)


@pytest.fixture(params=["anthropic", "gemini"])
def kit(request):
    """Run the test once per provider, against that provider's fake API."""
    from helpers import ANTHROPIC_KIT, GEMINI_KIT

    return ANTHROPIC_KIT if request.param == "anthropic" else GEMINI_KIT


def pytest_configure(config):
    config.addinivalue_line("markers", "live: calls the real API (costs money); skipped by default")


@pytest.fixture(autouse=True)
def hermetic_env(monkeypatch, request):
    """Tests must not depend on the developer's .env or shell variables."""
    if "live" in request.keywords:
        return
    monkeypatch.setenv("TRIBUNAL_NO_DOTENV", "1")
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def pytest_collection_modifyitems(config, items):
    if "live" in (config.getoption("-m") or ""):
        return
    skip = pytest.mark.skip(reason="live test: run with -m live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
