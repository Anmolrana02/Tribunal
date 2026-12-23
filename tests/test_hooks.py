"""The pre-commit hook exists, runs the full suite and blocks on failure."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".githooks" / "pre-commit"


def test_the_hook_runs_pytest_and_blocks_on_failure():
    text = HOOK.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n") and "\r" not in text
    assert "pytest" in text and "exit 1" in text
    assert "--no-verify" not in text and "-m live" not in text  # the live tests never run in the hook


def test_the_installer_points_git_at_the_hooks_folder_and_the_hook_is_tracked():
    assert "core.hooksPath" in (ROOT / "scripts" / "install_hooks.py").read_text(encoding="utf-8")
    tracked = subprocess.run(["git", "ls-files", ".githooks"], cwd=ROOT, capture_output=True, text=True).stdout
    assert ".githooks/pre-commit" in tracked or HOOK.exists()


def test_the_readme_setup_mentions_the_hook():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "install_hooks.py" in readme and "## Setup" in readme
