"""Assets must match docs/asset_pack.docx word for word (FR1), and all IDs exist."""
import re
import zipfile

import pytest

from tribunal.assets import (
    ADVOCATE_FIELDS,
    ADVOCATE_SLUGS,
    ASSETS_DIR,
    FACT_IDS,
    JUDGE_FIELDS,
    JUDGE_SLUGS,
    QUESTION_IDS,
    RULE_IDS,
    AssetError,
    load_all,
    load_charge_sheet,
)
from tribunal.config import REPO_ROOT
from tribunal.pack import Block, read_blocks

PACK = REPO_ROOT / "docs" / "asset_pack.docx"


def norm(text: str) -> str:
    """Strip markdown formatting and whitespace differences, nothing else."""
    text = text.replace("**", "")
    text = re.sub(r"(?m)^\s*(#+\s+|\d+\.\s+|[-*]\s+)", "", text)
    text = text.replace("|", " ")
    text = re.sub(r"(?m)^[\s-]*$", " ", text)  # table separator rows
    return re.sub(r"\s+", " ", text).strip()


@pytest.fixture(scope="module")
def blocks() -> list[Block]:
    return read_blocks(PACK)


@pytest.fixture(scope="module")
def assets():
    return load_all()


def _section(blocks: list[Block], start: str, end: str | None) -> list[Block]:
    i = next(k for k, b in enumerate(blocks) if b.text.startswith(start))
    j = next((k for k, b in enumerate(blocks) if end and k > i and b.text.startswith(end)), len(blocks))
    return blocks[i + 1 : j]


def _corpus() -> str:
    return norm("\n".join(p.read_text(encoding="utf-8") for p in sorted(ASSETS_DIR.rglob("*.md"))))


def test_pack_is_a_real_docx():
    """Guards the earlier incident where docs/asset_pack.docx was a 0-byte file."""
    assert PACK.stat().st_size > 10_000
    assert zipfile.is_zipfile(PACK)


def test_norm_strips_formatting_only():
    assert norm("**F1** Daenerys  had\nclaimed") == "F1 Daenerys had claimed"
    assert norm("## Heading") == "Heading"
    assert norm("3. Reasons: at least two") == "Reasons: at least two"
    assert norm("| a | b |\n|---|---|") == "a b"
    assert norm("one two") != norm("one three")


def test_every_pack_unit_appears_in_assets_word_for_word(blocks):
    """Paragraphs, numbered items, headings AND table cells from Assets 01-08 and the two formats."""
    corpus = _corpus()
    units: list[str] = []
    start = next(k for k, b in enumerate(blocks) if b.text.startswith("ASSET 01"))
    end = next(k for k, b in enumerate(blocks) if b.text == "SOURCES")
    for b in blocks[start:end]:
        if b.kind == "row":
            units += list(b.cells)
        elif not b.text.startswith("ASSET 0"):
            units.append(b.text)
    for heading in ("Required advocate output", "Required judge output"):
        k = next(i for i, b in enumerate(blocks) if b.text == heading)
        units.append(heading)
        units += [b.text for b in blocks[k + 1 : k + 6]]
    missing = [u for u in units if norm(u) not in corpus]
    assert not missing, f"not found word for word in assets/: {missing}"
    assert len(units) > 150  # sanity: the extraction really covered the pack


def test_charge_sheet_ids(assets):
    cs = assets.charge_sheet
    assert tuple(cs.facts) == FACT_IDS
    assert tuple(cs.questions) == QUESTION_IDS
    assert tuple(cs.rules) == RULE_IDS


def test_charge_sheet_items_equal_the_pack_in_order(blocks):
    cs = load_charge_sheet()
    sec = _section(blocks, "ASSET 01", "ASSET 02")
    nums = [b.text for b in sec if b.kind == "num"]
    assert len(nums) == 19
    assert [norm(t) for t in cs.facts.values()] == [norm(t) for t in nums[:8]]
    assert [norm(t) for t in cs.questions.values()] == [norm(t) for t in nums[8:14]]
    assert [norm(t) for t in cs.rules.values()] == [norm(t) for t in nums[14:]]
    assert cs.facts["F1"].startswith("Daenerys had claimed the Iron Throne.")
    assert cs.questions["Q1"].startswith("Urgency:")
    assert cs.rules["R1"].startswith("Judge Jon")


def test_charge_sheet_header_table_equals_the_pack(blocks):
    cs = load_charge_sheet()
    rows = [b.cells for b in _section(blocks, "ASSET 01", "ASSET 02") if b.kind == "row"][1:]
    assert len(rows) == 8
    assert {k: norm(v) for k, v in cs.record.items()} == {k: norm(v) for k, v in rows}
    assert cs.case_id == "TRB-JS-001"
    assert cs.record["Allowed verdicts"] == "JUSTIFIED or NOT JUSTIFIED"


def test_counts(assets):
    assert len(assets.advocates) == 4
    assert len(assets.judges) == 3
    assert tuple(assets.advocates) == ADVOCATE_SLUGS
    assert tuple(assets.judges) == JUDGE_SLUGS
    assert {a.side for a in assets.advocates.values()} == {"Defense", "Prosecution"}
    assert [a.side for a in assets.advocates.values()] == ["Defense", "Defense", "Prosecution", "Prosecution"]
    for a in assets.advocates.values():
        assert tuple(a.fields) == ADVOCATE_FIELDS
    for j in assets.judges.values():
        assert tuple(j.fields) == JUDGE_FIELDS
        assert len(j.books) == 3
        assert len(j.questions) == 5


def test_advocate_fields_equal_the_pack(blocks, assets):
    for n, slug in zip(range(2, 6), ADVOCATE_SLUGS):
        sec = _section(blocks, f"ASSET 0{n}", f"ASSET 0{n + 1}")
        pack_fields = {b.label: norm(b.body) for b in sec if b.label}
        mine = {k: norm(v) for k, v in assets.advocates[slug].fields.items()}
        assert mine == pack_fields, slug


def test_judge_fields_books_and_questions_equal_the_pack(blocks, assets):
    for n, slug in zip(range(6, 9), JUDGE_SLUGS):
        end = f"ASSET 0{n + 1}" if n < 8 else "SOURCES"
        sec = _section(blocks, f"ASSET 0{n}", end)
        judge = assets.judges[slug]
        assert {k: norm(v) for k, v in judge.fields.items()} == {
            b.label: norm(b.body) for b in sec if b.label
        }
        rows = [b.cells for b in sec if b.kind == "row"][1:]
        assert [tuple(map(norm, r)) for r in judge.books] == [tuple(map(norm, r)) for r in rows]
        assert [norm(q) for q in judge.questions] == [norm(b.text) for b in sec if b.kind == "num"]


def test_output_formats_equal_the_pack(blocks, assets):
    for heading, fmt in (
        ("Required advocate output", assets.advocate_format),
        ("Required judge output", assets.judge_format),
    ):
        k = next(i for i, b in enumerate(blocks) if b.text == heading)
        assert [norm(t) for t in fmt.items] == [norm(b.text) for b in blocks[k + 1 : k + 6]]
    assert assets.advocate_format.items[4].startswith("Closing: 120 words or fewer")
    assert "JUSTIFIED or NOT JUSTIFIED" in assets.judge_format.items[0]


def test_loader_reports_a_missing_id(tmp_path):
    """A missing F-ID must fail loudly, not load silently."""
    (tmp_path / "advocates").mkdir()
    text = (ASSETS_DIR / "charge_sheet.md").read_text(encoding="utf-8")
    (tmp_path / "charge_sheet.md").write_text(re.sub(r"(?m)^\*\*F8\*\*.*\n", "", text), encoding="utf-8")
    with pytest.raises(AssetError, match="facts"):
        load_charge_sheet(tmp_path)


def test_loader_reports_a_missing_file(tmp_path):
    with pytest.raises(AssetError, match="missing asset file"):
        load_charge_sheet(tmp_path)
