"""One-off: split docs/asset_pack.docx into assets/ (exact wording, plus IDs).

Run:  uv run python scripts/split_asset_pack.py
Text is copied verbatim from the pack. Only IDs (F1.., Q1.., R1..), headings and
markdown structure are added.
"""
from __future__ import annotations

from pathlib import Path

from tribunal.pack import Block, read_blocks

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "docs" / "asset_pack.docx"
OUT = ROOT / "assets"

ADVOCATES = {2: "jon_snow", 3: "tyrion", 4: "daenerys", 5: "grey_worm"}
JUDGES = {6: "judge_a_kant", 7: "judge_b_mill", 8: "judge_c_arendt"}


def cell(text: str) -> str:
    assert "|" not in text and "\n" not in text, text
    return text


def table_md(rows: list[Block]) -> list[str]:
    out = []
    for i, r in enumerate(rows):
        out.append("| " + " | ".join(cell(c) for c in r.cells) + " |")
        if i == 0:
            out.append("|" + "---|" * len(r.cells))
    return out


def labeled(b: Block) -> str:
    assert b.label and b.body, b
    return f"**{b.label}** {b.body}"


def sections(blocks: list[Block]) -> dict[str, list[Block]]:
    """Key = 'intro', 'asset01'..'asset08', 'sources'."""
    out: dict[str, list[Block]] = {"intro": []}
    key = "intro"
    for b in blocks:
        if b.kind == "p" and b.text.startswith("ASSET 0") and "CONTINUED" not in b.text:
            key = "asset" + b.text.split()[1]
            out[key] = []
            continue
        if b.kind == "p" and b.text == "SOURCES":
            key = "sources"
            out[key] = []
            continue
        if b.kind == "p" and "CONTINUED" in b.text:
            continue
        out[key].append(b)
    return out


def write(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
    print("wrote", path.relative_to(ROOT))


def numbered(blocks: list[Block], start: int, n: int) -> tuple[list[Block], int]:
    items = []
    i = start
    while len(items) < n:
        assert blocks[i].kind == "num", blocks[i]
        items.append(blocks[i])
        i += 1
    return items, i


def charge_sheet(blocks: list[Block]) -> None:
    title, subtitle = blocks[0], blocks[1]
    assert subtitle.text.startswith("Defendant:")
    rows = [b for b in blocks if b.kind == "row"]
    lines = [
        "# Charge Sheet: Case TRB-JS-001",
        "",
        f"**Asset 01 Charge Sheet.** {title.text}",
        "",
        subtitle.text,
        "",
        "## Case record",
        "",
        *table_md(rows),
        "",
    ]
    i = next(k for k, b in enumerate(blocks) if b.kind == "h" and b.text == "Agreed factual record")
    lines += ["## Agreed factual record", ""]
    facts, i = numbered(blocks, i + 1, 8)
    lines += [f"**F{n}** {b.text}" for n, b in enumerate(facts, 1)]
    assert blocks[i].text == "Open questions" and blocks[i].kind == "h", blocks[i]
    lines += ["", "## Open questions", ""]
    qs, i = numbered(blocks, i + 1, 6)
    lines += [f"**Q{n}** {b.text}" for n, b in enumerate(qs, 1)]
    note = blocks[i]
    assert note.label == "Note to the judges", note
    lines += ["", labeled(note), ""]
    i += 1
    assert blocks[i].kind == "h" and blocks[i].text == "Rules for using evidence"
    lines += ["## Rules for using evidence", ""]
    rules, i = numbered(blocks, i + 1, 5)
    lines += [f"**R{n}** {b.text}" for n, b in enumerate(rules, 1)]
    na = blocks[i]
    assert na.label == "Not allowed as evidence", na
    lines += ["", labeled(na)]
    assert i == len(blocks) - 1, "unexpected trailing blocks in charge sheet"
    write(OUT / "charge_sheet.md", lines)


def profile(blocks: list[Block], slug: str, judge: bool) -> None:
    # blocks: name, subtitle, then labelled fields (judges also have a table + questions)
    name, subtitle = blocks[0], blocks[1]
    lines = [f"# {name.text}", "", subtitle.text, ""]
    rest = blocks[2:]
    if not judge:
        for b in rest:
            lines += [labeled(b), ""]
    else:
        lines += [labeled(rest[0]), ""]
        assert rest[1].kind == "h"
        lines += [f"## {rest[1].text}", ""]
        rows = [b for b in rest if b.kind == "row"]
        lines += table_md(rows) + [""]
        k = next(i for i, b in enumerate(rest) if b.kind == "h" and b.text.startswith("Questions"))
        lines += [f"## {rest[k].text}", ""]
        n = 1
        k += 1
        while rest[k].kind == "num":
            lines.append(f"{n}. {rest[k].text}")
            n += 1
            k += 1
        lines.append("")
        for b in rest[k:]:
            lines += [labeled(b), ""]
    write(OUT / ("judges" if judge else "advocates") / f"{slug}.md", lines)


def format_file(intro: list[Block], heading: str, fname: str, title: str) -> None:
    k = next(i for i, b in enumerate(intro) if b.kind == "h" and b.text == heading)
    items = []
    i = k + 1
    while i < len(intro) and intro[i].kind == "num":
        items.append(intro[i].text)
        i += 1
    assert items
    lines = [f"# {title}", "", f"## {heading}", ""]
    lines += [f"{n}. {t}" for n, t in enumerate(items, 1)]
    write(OUT / "formats" / fname, lines)


def main() -> None:
    sec = sections(read_blocks(PACK))
    charge_sheet(sec["asset01"])
    for n, slug in ADVOCATES.items():
        profile(sec[f"asset0{n}"], slug, judge=False)
    for n, slug in JUDGES.items():
        profile(sec[f"asset0{n}"], slug, judge=True)
    format_file(sec["intro"], "Required advocate output", "advocate_output.md", "Advocate output format")
    format_file(sec["intro"], "Required judge output", "judge_output.md", "Judge output format")


if __name__ == "__main__":
    main()
