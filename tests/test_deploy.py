"""The repository deploys on Streamlit Community Cloud with Python 3.12, and stays that way."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_streamlit_and_the_app_dependencies_are_declared():
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    names = {re.split(r"[<>=\[; ]", d, maxsplit=1)[0].lower() for d in deps}
    assert {"streamlit", "langgraph", "google-genai", "pydantic", "pyyaml", "python-dotenv"} <= names


def test_python_3_12_is_allowed_and_chosen():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert meta["requires-python"].startswith(">=3.") and "<" not in meta["requires-python"]
    assert int(meta["requires-python"].split(".")[1]) <= 12
    assert (ROOT / ".python-version").read_text(encoding="utf-8").strip() == "3.12"
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert re.search(r'requires-python = ">=3\.\d+"', lock) and 'name = "streamlit"' in lock and 'name = "langgraph"' in lock


def test_there_is_exactly_one_dependency_file_family_uv_lock():
    """Community Cloud uses the first file it finds (uv.lock first). Another one would be ignored and drift."""
    for other in ("requirements.txt", "Pipfile", "environment.yml", "packages.txt"):
        assert not (ROOT / other).exists(), f"{other} would be ignored on Community Cloud (uv.lock wins)"
        assert not (ROOT / "app_pages" / other).exists()
    assert (ROOT / "uv.lock").is_file()


def test_the_entrypoint_and_its_pages_exist_and_the_secrets_are_not_committed():
    assert (ROOT / "app.py").is_file() and len(list((ROOT / "app_pages").glob("*.py"))) == 4
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".streamlit/secrets.toml" in ignore.splitlines()
    assert ".env" in ignore.splitlines()


def test_the_app_finds_its_files_when_the_package_is_not_installed():
    """app.py puts src/ on the path itself, so assets/ and config.yaml resolve in a plain checkout."""
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'ROOT / "src"' in source and "sys.path.insert" in source
    from tribunal.config import REPO_ROOT

    assert (REPO_ROOT / "assets").is_dir() and (REPO_ROOT / "config.yaml").is_file() and (REPO_ROOT / "app.py").is_file()


def test_demo_runs_are_committed_for_the_hosted_app_to_show():
    runs = [p for p in (ROOT / "runs").glob("*_*.json")]
    assert len(runs) >= 2
    import json

    for p in runs:
        d = json.loads(p.read_text(encoding="utf-8"))
        assert d["status"] == "ok" and d.get("source", "cli") != "app" and len(d["agents"]) == 7


def test_the_readme_deploy_section_has_the_exact_steps_and_secrets():
    deploy = README[README.index("## Deploy (Streamlit Community Cloud)"):]
    for needle in ("share.streamlit.io", "Create app", "Anmolrana02/Tribunal", "`main`", "`app.py`",
                   "Advanced settings", "Python version", "`3.12`", "GEMINI_API_KEY", "OPENROUTER_API_KEY", "ACCESS_CODE",
                   "uv.lock", "requirements.txt", "temporary", "Download this run"):
        assert needle in deploy, needle


def test_every_secret_the_readme_names_is_one_the_app_reads_and_the_example_lists():
    from tribunal import app_secrets

    example = (ROOT / ".streamlit" / "secrets.toml.example").read_text(encoding="utf-8")
    for name in ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "ACCESS_CODE"):
        assert name in README and name in example
        assert name in app_secrets.ENV_NAMES or name == app_secrets.ACCESS_CODE_NAME


def test_the_readme_shows_how_to_run_the_app_locally():
    assert "uv run streamlit run app.py" in README and "secrets.toml.example" in README
