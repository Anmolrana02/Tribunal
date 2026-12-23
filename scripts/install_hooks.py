"""Install the repo's git hooks: points git at .githooks/ (run once on a fresh clone).

    python scripts/install_hooks.py
"""
from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".githooks"


def install() -> int:
    hooks = sorted(p for p in HOOKS.iterdir() if p.is_file())
    if not hooks:
        print("no hooks found in .githooks/", file=sys.stderr)
        return 1
    for hook in hooks:
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=ROOT, check=True)
    print(f"installed: core.hooksPath = .githooks ({', '.join(h.name for h in hooks)})")
    return 0


if __name__ == "__main__":
    sys.exit(install())
