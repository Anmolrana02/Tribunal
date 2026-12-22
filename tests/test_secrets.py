import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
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
