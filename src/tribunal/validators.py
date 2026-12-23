"""Validation rules for agent output, beyond basic types. No LLM calls.

Rules (all strict; nothing is silently corrected except trimming the ends of text):

* Text fields are trimmed at both ends, then must not be empty.
* Words are counted as ``len(text.split())``: whitespace-separated tokens.
  "don't" and "well-known" are one word each. Used for the closing limit.
* A one-sentence field must not contain a newline, nor a ``.``, ``!`` or ``?``
  (optionally followed by closing quotes or brackets) that is followed by
  whitespace and more text. Known limit: an abbreviation inside a sentence
  ("St. Paul") is rejected too.
* Evidence tags match exactly: an F-ID that exists in the loaded charge sheet, or
  SERIES, PREDICTION, WHAT_IF. "F9", "f1" and "F01" are rejected.
* Every advocate argument and judge reason needs at least one real F-ID.
* The verdict is never normalised: only the exact strings JUSTIFIED and
  NOT JUSTIFIED pass (see ``schemas.Verdict``).
"""
from __future__ import annotations

import re
from functools import lru_cache

from pydantic import ValidationError

from tribunal.assets import load_charge_sheet

SPECIAL_TAGS = ("SERIES", "PREDICTION", "WHAT_IF")
MAX_CLOSING_WORDS = 120

_SENTENCE_BREAK = re.compile(r"[.!?][\"'”’)\]]*\s+\S")


@lru_cache(maxsize=1)
def fact_ids() -> tuple[str, ...]:
    """Valid F-IDs, read from the loaded charge sheet."""
    return tuple(load_charge_sheet().facts)


def allowed_tags() -> tuple[str, ...]:
    return fact_ids() + SPECIAL_TAGS


def count_words(text: str) -> int:
    return len(text.split())


def clean_text(text: str) -> str:
    text = text.strip()
    if not text:
        raise ValueError("must not be empty or only whitespace")
    return text


def check_one_sentence(text: str) -> str:
    if "\n" in text or _SENTENCE_BREAK.search(text):
        raise ValueError("must be a single sentence")
    return text


def check_closing(text: str) -> str:
    n = count_words(text)
    if n > MAX_CLOSING_WORDS:
        raise ValueError(f"has {n} words; the limit is {MAX_CLOSING_WORDS}")
    return text


def check_tag(tag: str) -> str:
    if tag not in allowed_tags():
        if re.fullmatch(r"[Ff]\d+", tag):
            raise ValueError(
                f"cites unknown fact {tag!r} (valid facts: {fact_ids()[0]}-{fact_ids()[-1]})"
            )
        raise ValueError(f"unknown evidence tag {tag!r} (valid: {', '.join(allowed_tags())})")
    return tag


def check_evidence(tags: list[str]) -> list[str]:
    """Every tag valid, and at least one real F-ID."""
    if not any(t in fact_ids() for t in tags):
        raise ValueError(
            f"must cite at least one agreed fact ({fact_ids()[0]}-{fact_ids()[-1]})"
        )
    return tags


# --- messages to send back to the model on a retry -------------------------------

def _path(loc: tuple) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "(output)"


def _short(value: object, limit: int = 40) -> str:
    text = value if isinstance(value, str) else repr(value)
    text = " ".join(text.split())
    return repr(text if len(text) <= limit else text[: limit - 3] + "...")


def _explain(err: dict) -> str:
    kind, ctx = err["type"], err.get("ctx") or {}
    if kind == "missing":
        return "required field is missing"
    if kind == "extra_forbidden":
        return "unexpected field; remove it"
    if kind == "too_short":
        return f"needs at least {ctx.get('min_length')} items"
    if kind == "too_long":
        return f"needs at most {ctx.get('max_length')} items"
    if kind == "enum":
        return f"must be exactly {ctx.get('expected')} (got {_short(err.get('input'))})"
    if kind == "string_type":
        return "must be a string"
    if kind == "list_type":
        return "must be a list"
    if kind == "value_error":
        return str(err["msg"]).removeprefix("Value error, ")
    return err["msg"]


def format_validation_error(exc: ValidationError) -> str:
    """A short bullet list naming each failing field, to send back to the model."""
    lines = [f"- {_path(e['loc'])}: {_explain(e)}" for e in exc.errors()]
    return "Your output was invalid. Fix these problems and answer again:\n" + "\n".join(lines)
