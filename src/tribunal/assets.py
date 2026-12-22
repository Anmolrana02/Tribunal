"""Load the case assets from assets/ into typed objects. No LLM calls.

Wording in assets/ matches docs/asset_pack.docx word for word (tests check it).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from tribunal.config import REPO_ROOT

ASSETS_DIR = REPO_ROOT / "assets"

FACT_IDS = tuple(f"F{i}" for i in range(1, 9))
QUESTION_IDS = tuple(f"Q{i}" for i in range(1, 7))
RULE_IDS = tuple(f"R{i}" for i in range(1, 6))

ADVOCATE_SLUGS = ("jon_snow", "tyrion", "daenerys", "grey_worm")
JUDGE_SLUGS = ("judge_a_kant", "judge_b_mill", "judge_c_arendt")

ADVOCATE_FIELDS = (
    "Task", "Background", "Values", "Key evidence to stress", "How to argue",
    "Must admit", "Blind spots", "Tone", "Must not",
)
JUDGE_FIELDS = ("Main focus", "What matters most", "Limits", "Your ruling")

_LABELED = re.compile(r"^\*\*(?P<label>[^*]+)\*\*\s+(?P<text>.+)$")
_NUMBERED = re.compile(r"^\d+\.\s+(?P<text>.+)$")


class AssetError(Exception):
    """An asset file or ID is missing or malformed."""


def _read(path: Path) -> list[str]:
    if not path.is_file():
        raise AssetError(f"missing asset file: {path}")
    return path.read_text(encoding="utf-8").splitlines()


def _labeled(lines: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in lines:
        m = _LABELED.match(line)
        if m:
            if m["label"] in out:
                raise AssetError(f"duplicate label {m['label']!r}")
            out[m["label"]] = m["text"]
    return out


def _numbered(lines: list[str]) -> list[str]:
    return [m["text"] for line in lines if (m := _NUMBERED.match(line))]


def _table(lines: list[str]) -> list[tuple[str, ...]]:
    """Rows of a markdown table, without the header and separator rows."""
    rows = [
        tuple(c.strip() for c in line.strip().strip("|").split(" | "))
        for line in lines
        if line.startswith("|")
    ]
    return rows[2:]


def _section(lines: list[str], heading: str) -> list[str]:
    """Lines under '## heading' up to the next '## ' heading."""
    out: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            if inside:
                break
            inside = line[3:].strip() == heading
            continue
        if inside:
            out.append(line)
    if not out:
        raise AssetError(f"missing section {heading!r}")
    return out


def _require_ids(found: dict[str, str], expected: tuple[str, ...], what: str) -> None:
    if tuple(found) != expected:
        raise AssetError(f"{what}: expected {expected}, found {tuple(found)}")


@dataclass(frozen=True)
class ChargeSheet:
    title: str
    subtitle: str
    record: dict[str, str]  # case-record table: field -> value
    facts: dict[str, str]  # F1..F8
    questions: dict[str, str]  # Q1..Q6
    rules: dict[str, str]  # R1..R5
    note_to_judges: str
    not_allowed: str

    @property
    def case_id(self) -> str:
        return self.record["Case ID"]

    def render(self) -> str:
        """The charge sheet as text for prompts, with IDs."""
        parts = [f"CASE {self.case_id}: {self.title}", self.subtitle, "", "CASE RECORD"]
        parts += [f"{k}: {v}" for k, v in self.record.items() if k != "Case ID"]
        for heading, items in (
            ("AGREED FACTUAL RECORD", self.facts),
            ("OPEN QUESTIONS", self.questions),
        ):
            parts += ["", heading] + [f"{i}. {t}" for i, t in items.items()]
        parts += ["", f"Note to the judges: {self.note_to_judges}"]
        parts += ["", "RULES FOR USING EVIDENCE"] + [f"{i}. {t}" for i, t in self.rules.items()]
        parts += ["", f"Not allowed as evidence: {self.not_allowed}"]
        return "\n".join(parts)


@dataclass(frozen=True)
class Advocate:
    slug: str
    name: str
    subtitle: str  # e.g. "Defense — speaks for himself  ·  The reluctant protector"
    fields: dict[str, str]  # Task .. Must not, in pack order

    @property
    def side(self) -> str:
        return self.subtitle.split(" ")[0]  # "Defense" or "Prosecution"


@dataclass(frozen=True)
class Judge:
    slug: str
    name: str
    subtitle: str
    fields: dict[str, str]  # Main focus, What matters most, Limits, Your ruling
    books: tuple[tuple[str, str], ...]  # (book, what the judge takes from it)
    questions: tuple[str, ...]


@dataclass(frozen=True)
class OutputFormat:
    title: str
    items: tuple[str, ...]


@dataclass(frozen=True)
class Assets:
    charge_sheet: ChargeSheet
    advocates: dict[str, Advocate] = field(default_factory=dict)
    judges: dict[str, Judge] = field(default_factory=dict)
    advocate_format: OutputFormat | None = None
    judge_format: OutputFormat | None = None


def load_charge_sheet(assets_dir: Path = ASSETS_DIR) -> ChargeSheet:
    lines = _read(assets_dir / "charge_sheet.md")
    labeled = _labeled(lines)
    facts = {k: v for k, v in labeled.items() if re.fullmatch(r"F\d+", k)}
    questions = {k: v for k, v in labeled.items() if re.fullmatch(r"Q\d+", k)}
    rules = {k: v for k, v in labeled.items() if re.fullmatch(r"R\d+", k)}
    _require_ids(facts, FACT_IDS, "facts")
    _require_ids(questions, QUESTION_IDS, "questions")
    _require_ids(rules, RULE_IDS, "rules")
    record = dict(_table(_section(lines, "Case record")))
    for key in ("Case ID", "Allowed verdicts", "Question"):
        if key not in record:
            raise AssetError(f"case record is missing {key!r}")
    asset_line = _LABELED.match(lines[2])
    if not asset_line:
        raise AssetError("charge sheet: missing title line")
    return ChargeSheet(
        title=asset_line["text"],
        subtitle=lines[4],
        record=record,
        facts=facts,
        questions=questions,
        rules=rules,
        note_to_judges=labeled["Note to the judges"],
        not_allowed=labeled["Not allowed as evidence"],
    )


def _name_and_subtitle(lines: list[str], path: Path) -> tuple[str, str]:
    if not lines or not lines[0].startswith("# "):
        raise AssetError(f"{path}: missing '# name' heading")
    return lines[0][2:].strip(), lines[2]


def load_advocate(slug: str, assets_dir: Path = ASSETS_DIR) -> Advocate:
    path = assets_dir / "advocates" / f"{slug}.md"
    lines = _read(path)
    name, subtitle = _name_and_subtitle(lines, path)
    fields = _labeled(lines)
    if tuple(fields) != ADVOCATE_FIELDS:
        raise AssetError(f"{path}: expected fields {ADVOCATE_FIELDS}, found {tuple(fields)}")
    return Advocate(slug, name, subtitle, fields)


def load_judge(slug: str, assets_dir: Path = ASSETS_DIR) -> Judge:
    path = assets_dir / "judges" / f"{slug}.md"
    lines = _read(path)
    name, subtitle = _name_and_subtitle(lines, path)
    fields = _labeled(lines)
    if tuple(fields) != JUDGE_FIELDS:
        raise AssetError(f"{path}: expected fields {JUDGE_FIELDS}, found {tuple(fields)}")
    books = tuple(_table(_section(lines, "The three books behind this judge")))
    questions = tuple(_numbered(_section(lines, "Questions this judge must ask")))
    if len(books) != 3 or len(questions) != 5:
        raise AssetError(f"{path}: expected 3 books and 5 questions")
    return Judge(slug, name, subtitle, fields, books, questions)  # type: ignore[arg-type]


def load_format(name: str, assets_dir: Path = ASSETS_DIR) -> OutputFormat:
    path = assets_dir / "formats" / f"{name}.md"
    lines = _read(path)
    items = tuple(_numbered(lines))
    if len(items) != 5:
        raise AssetError(f"{path}: expected 5 items, found {len(items)}")
    return OutputFormat(lines[0][2:].strip(), items)


def load_all(assets_dir: Path = ASSETS_DIR) -> Assets:
    return Assets(
        charge_sheet=load_charge_sheet(assets_dir),
        advocates={s: load_advocate(s, assets_dir) for s in ADVOCATE_SLUGS},
        judges={s: load_judge(s, assets_dir) for s in JUDGE_SLUGS},
        advocate_format=load_format("advocate_output", assets_dir),
        judge_format=load_format("judge_output", assets_dir),
    )
