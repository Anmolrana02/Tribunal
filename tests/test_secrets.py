import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}"),  # a token start, not "...sk-" inside base64
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]"),
]


def _tracked_files():
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    return [ROOT / p for p in out if (ROOT / p).is_file()]


def test_no_secret_like_strings():
    hits = []
    for p in _tracked_files():
        if p.suffix in {".docx", ".png", ".jpg", ".lock"} or p.name == "test_secrets.py":
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for pat in PATTERNS:
            if pat.search(text):
                hits.append(f"{p.relative_to(ROOT)}: {pat.pattern}")
    assert not hits, hits


def test_env_is_ignored_and_not_tracked():
    assert not (ROOT / ".env").exists() or ".env" not in [
        p.name for p in _tracked_files() if p.name == ".env"
    ]
    assert re.search(r"(?m)^\.env$", (ROOT / ".gitignore").read_text())


def test_the_scanner_ignores_base64_that_contains_sk_but_catches_real_keys():
    pattern = PATTERNS[0]
    assert not pattern.search("Y-Ju8pbpwjkT-OSzvuquGQV5Esk-1MZkipx7K3xPuh8JIJrgdITUYO_uWY07")  # a thought signature
    fake_key = "sk" + "-ant-api03-" + "A1b2C3d4E5f6G7h8I9j0"
    assert pattern.search(f"key = {fake_key}") and pattern.search(fake_key)


def test_saved_runs_never_contain_the_real_api_keys():
    """Checks the committed run files against the actual keys, when this machine has them."""
    import os

    keys = []
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            name, _, value = line.partition("=")
            if name.strip().endswith("_API_KEY") and len(value.strip().strip("\"'")) >= 16:
                keys.append(value.strip().strip("\"'"))
    keys += [v for k, v in os.environ.items() if k.endswith("_API_KEY") and len(v) >= 16]
    for run_file in (ROOT / "runs").rglob("*.json"):
        text = run_file.read_text(encoding="utf-8", errors="ignore")
        assert not any(key in text for key in keys), f"{run_file.name} contains an API key"
