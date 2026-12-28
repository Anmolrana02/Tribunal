"""The professor's "Two versions" paragraph: quoted word for word in the docs, never in a prompt."""
import re

from helpers import advocate_outputs

from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
from tribunal.config import REPO_ROOT
from tribunal.pack import read_blocks
from tribunal.prompts import build_advocate_prompt, build_judge_prompt


def paragraph() -> str:
    [block] = [b for b in read_blocks(REPO_ROOT / "docs" / "asset_pack.docx") if b.label == "Two versions"]
    assert block.body.startswith("Build the Tribunal in 2 versions.")
    return block.body


def test_spec_and_claude_md_quote_the_paragraph_word_for_word():
    for name in ("SPEC.md", "CLAUDE.md"):
        assert f"> **Two versions** {paragraph()}" in (REPO_ROOT / name).read_text(encoding="utf-8"), name


def test_the_paragraph_is_in_no_prompt_and_no_asset_file():
    args = advocate_outputs()
    prompts = [build_advocate_prompt(s) for s in ADVOCATE_SLUGS] + [build_judge_prompt(s, args, 1) for s in JUDGE_SLUGS]
    texts = [p.system + "\n" + p.user for p in prompts]
    texts += [p.read_text(encoding="utf-8") for p in (REPO_ROOT / "assets").rglob("*.md")]
    for sentence in re.split(r"(?<=\.)\s+", paragraph()):
        assert not [t for t in texts if sentence in t], sentence
    assert not [t for t in texts if re.search(r"two versions|different LLM|same LLM", t, re.IGNORECASE)]
