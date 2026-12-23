"""CLAUDE.md rule 3: verdicts are never merged, counted or combined across judges.

Scans the source of src/tribunal (not eval/, which will measure each judge's
stability across runs, a different thing) for code that could combine rulings.
"""
import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "tribunal"

# Identifiers that suggest combining or counting rulings.
FORBIDDEN_NAME = re.compile(
    r"majority|tally|consensus|aggregate|combin|merg|overall|unanim|"
    r"vote|split_decision|verdict_count|count_verdict|n_justified|num_justified",
    re.IGNORECASE,
)
JUDGE_TYPE = re.compile(r"\bJudge(Output|Body)\b")


def scan(source: str, filename: str = "<src>") -> list[str]:
    """Return a list of problems found in one module's source."""
    problems: list[str] = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(node.name)
        elif isinstance(node, ast.Name):
            names.append(node.id)
        elif isinstance(node, ast.Attribute):
            names.append(node.attr)
        elif isinstance(node, ast.arg):
            names.append(node.arg)
        elif isinstance(node, ast.keyword) and node.arg:
            names.append(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names += [a.name for a in node.names]
            if isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module)
        for name in names:
            if FORBIDDEN_NAME.search(name):
                problems.append(f"{filename}:{node.lineno}: suspicious name {name!r}")
            if name.split(".")[-1] == "Counter":
                problems.append(f"{filename}:{node.lineno}: Counter could count verdicts")

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            judge_params = []
            for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs:
                text = ast.unparse(a.annotation) if a.annotation else ""
                if JUDGE_TYPE.search(text):
                    judge_params.append((a.arg, text))
            for arg, text in judge_params:
                if not re.fullmatch(r"JudgeOutput|JudgeBody", text.strip("'\"")):
                    problems.append(
                        f"{filename}:{node.lineno}: {node.name}({arg}: {text}) takes several rulings"
                    )
            if len(judge_params) > 1:
                problems.append(f"{filename}:{node.lineno}: {node.name} takes more than one ruling")
            if node.args.vararg and node.args.vararg.annotation and JUDGE_TYPE.search(
                ast.unparse(node.args.vararg.annotation)
            ):
                problems.append(f"{filename}:{node.lineno}: {node.name} takes *rulings")
            if node.returns and JUDGE_TYPE.search(ast.unparse(node.returns)):
                if not re.fullmatch(r"JudgeOutput|JudgeBody|Self", ast.unparse(node.returns).strip("'\"")):
                    problems.append(f"{filename}:{node.lineno}: {node.name} returns several rulings")
    return problems


def source_files() -> list[Path]:
    files = sorted(SRC.rglob("*.py"))
    assert files, "no source files found: the scan would be vacuous"
    return files


def test_no_code_combines_or_counts_verdicts_across_judges():
    problems = []
    for path in source_files():
        problems += scan(path.read_text(encoding="utf-8"), str(path.relative_to(SRC.parents[1])))
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("bad_source", [
    "def majority_verdict(rulings): ...",
    "def decide(rulings: list[JudgeOutput]): ...",
    "def decide(a: JudgeOutput, b: JudgeOutput): ...",
    "def decide(*rulings: JudgeOutput): ...",
    "def go() -> list[JudgeOutput]: ...",
    "tally = {}",
    "from collections import Counter",
    "x = obj.overall_verdict",
    "def combine(r): ...",
])
def test_the_scanner_really_catches_merging_code(bad_source):
    assert scan(bad_source), bad_source


@pytest.mark.parametrize("fine_source", [
    "def render(ruling: JudgeOutput) -> str: ...",
    "def parse(raw: dict) -> JudgeBody: ...",
    "class JudgeOutput: ...",
])
def test_the_scanner_allows_handling_one_ruling_at_a_time(fine_source):
    assert scan(fine_source) == []


def test_output_models_have_no_summary_or_tally_fields():
    from tribunal.schemas import AdvocateOutput, JudgeOutput

    for model in (AdvocateOutput, JudgeOutput):
        for field in model.model_fields:
            assert not FORBIDDEN_NAME.search(field), (model.__name__, field)


# --- Session 4: judges exist now, so scan everything that could display or count rulings ----------

ROOT = SRC.parents[1]
# Words in prose that would announce a combined result (the README states the rule without them).
FORBIDDEN_PROSE = re.compile(
    r"majority|tally|(?:judge|verdict|ruling|split|vote).{0,25}\b[0-3]\s*[-\u2013:/]\s*[0-3]\b|"
    r"\b[0-3]\s*[-\u2013:/]\s*[0-3]\b.{0,25}(?:judge|verdict|ruling)|"
    r"combined (?:verdict|ruling)|overall (?:verdict|ruling)|verdict count|unanimous|consensus",
    re.IGNORECASE,
)


def code_and_doc_files() -> list[Path]:
    files = sorted(SRC.rglob("*.py")) + sorted((ROOT / "scripts").glob("*.py"))
    files += sorted((ROOT / "app_pages").glob("*.py")) if (ROOT / "app_pages").exists() else []
    files += [p for p in (ROOT / "app.py", ROOT / "README.md") if p.exists()]
    files += sorted((ROOT / "eval").rglob("*.py")) if (ROOT / "eval").exists() else []
    return files


def test_scripts_and_app_also_never_combine_or_count_rulings():
    problems = []
    for path in code_and_doc_files():
        if path.suffix == ".py":
            problems += scan(path.read_text(encoding="utf-8"), str(path.relative_to(ROOT)))
    assert not problems, "\n".join(problems)


def test_no_prose_or_log_message_announces_a_count_or_combined_verdict():
    problems = []
    for path in code_and_doc_files():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN_PROSE.search(line):
                problems.append(f"{path.relative_to(ROOT)}:{n}: {line.strip()}")
    assert not problems, "\n".join(problems)


def test_the_prose_scanner_really_catches_announcements():
    for bad in ("The judges split 2-1 for the defense", "a majority of judges", "overall verdict: JUSTIFIED",
                "tally of verdicts", "ruling 2 : 1 by the judges"):
        assert FORBIDDEN_PROSE.search(bad), bad
    assert not FORBIDDEN_PROSE.search("Judge A rules NOT JUSTIFIED. Judge B rules JUSTIFIED.")


def test_judge_results_carry_no_count_summary_or_verdict_of_their_own():
    import dataclasses

    from tribunal.agents import JudgeFailed, JudgeResult

    assert [f.name for f in dataclasses.fields(JudgeResult)] == ["output", "records", "order"]
    for name in dir(JudgeResult) + list(vars(JudgeFailed)):
        assert not FORBIDDEN_NAME.search(name), name


def test_run_judges_returns_one_result_per_judge_and_nothing_else(monkeypatch):
    import json

    from helpers import FakeCreate, GEMINI_KIT, advocate_outputs

    from tribunal.agents import run_judges
    from tribunal.assets import JUDGE_SLUGS
    from tribunal.llm import LLMClient

    reply = json.loads((Path(__file__).parent / "fixtures" / "valid_judge.json").read_text(encoding="utf-8"))
    client = LLMClient(GEMINI_KIT.settings, create=FakeCreate([GEMINI_KIT.reply(reply) for _ in JUDGE_SLUGS]))
    results = run_judges(advocate_outputs(), client, 1)
    assert type(results) is dict and tuple(results) == JUDGE_SLUGS
    for result in results.values():
        assert not [a for a in dir(result) if FORBIDDEN_NAME.search(a)]
