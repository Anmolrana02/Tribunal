"""Read the asset pack .docx into ordered blocks (paragraphs AND tables).

Used by scripts/split_asset_pack.py to build assets/, and by the wording tests
to check that assets/ still matches the pack word for word.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass(frozen=True)
class Block:
    kind: str  # "p" paragraph, "num" numbered item, "h" heading, "row" table row
    text: str = ""  # full paragraph text
    label: str = ""  # leading bold label, e.g. "Task" (paragraphs only)
    body: str = ""  # text after the label
    cells: tuple[str, ...] = ()  # table row cells (kind == "row")
    table_start: bool = False  # first row of a table


def _is_numbered(p: Paragraph) -> bool:
    ppr = p._p.pPr
    return ppr is not None and ppr.numPr is not None


def _split_label(p: Paragraph) -> tuple[str, str]:
    """A leading bold run is a label ("Task  Argue that..."). Else no label."""
    label_parts: list[str] = []
    runs = [r for r in p.runs if r.text]
    i = 0
    while i < len(runs) and runs[i].bold:
        label_parts.append(runs[i].text)
        i += 1
    if not label_parts or i == len(runs):
        return "", ""
    label = "".join(label_parts).strip()
    body = "".join(r.text for r in runs[i:]).strip()
    return label, body


def read_blocks(path: str | Path) -> list[Block]:
    d = docx.Document(str(path))
    blocks: list[Block] = []
    for child in d.element.body.iterchildren():
        if child.tag == f"{NS}p":
            p = Paragraph(child, d)
            text = p.text.strip()
            if not text:
                continue
            if p.style.name.startswith("Heading"):
                blocks.append(Block("h", text))
            elif _is_numbered(p):
                blocks.append(Block("num", text))
            else:
                label, body = _split_label(p)
                blocks.append(Block("p", text, label, body))
        elif child.tag == f"{NS}tbl":
            t = Table(child, d)
            for n, row in enumerate(t.rows):
                cells = tuple(c.text.strip() for c in row.cells)
                blocks.append(Block("row", " | ".join(cells), cells=cells, table_start=n == 0))
    return blocks
