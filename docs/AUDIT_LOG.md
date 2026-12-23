# Audit log

One entry per build session.

## Session 1: setup, assets, loader

- **Date and time:** 2026-12-22, about 13:30 to 14:05
- **Goal (SPEC section 10, session 1):** project setup with uv; split the asset
  pack into `assets/` with exact wording and IDs F1-F8, Q1-Q6, R1-R5; a loader;
  wording and ID tests. No LLM calls.
- **Plan:** `docs/plans/session-1.md` (approved before any code was written, with
  five amendments: extract tables too; pin Python 3.12; strip markdown before
  comparing; tests in `tests/`; record the docx problem here).

### Problem found: empty asset pack in the repo

- **What:** `docs/asset_pack.docx` was a 0-byte file, and it had been committed and
  pushed to GitHub in that state (commit `1466190`, "Add project docs").
- **How it was found:** at the start of this session, reading the docx to split it
  failed with `BadZipFile: File is not a zip file`. `ls -l` showed 0 bytes, and
  `git show HEAD:docs/asset_pack.docx | wc -c` also gave 0, so the empty file was
  in history and not only in the working copy. The original pack was found in the
  user's Downloads folder (SHA-256 `ff1af5391fb35dd5c4d53f330e1485a8aa0fc34d9c0fbc2f9863e8835c5c6ab4`).
- **Fix:** the original was copied over `docs/asset_pack.docx` (commit `4c2f789`),
  and `.gitattributes` now marks `*.docx` as binary so line-ending conversion
  cannot corrupt it. A test (`test_pack_is_a_real_docx`) fails if the file is
  empty or not a zip again. The empty file remains in git history (`1466190`).
- **Related earlier incident:** `README.md` was corrupted by an outside edit that
  appended UTF-16 text. It was repaired and pushed in `78faa41`.

### What was built

- `pyproject.toml` (uv, requires-python >=3.11), `.python-version` (3.12, for
  Streamlit Community Cloud), `.env.example`, `config.yaml`, `src/tribunal/config.py`.
  `.gitignore` already ignored `.env` and `.venv`.
- `src/tribunal/pack.py`: reads the docx in document order, paragraphs and tables.
- `scripts/split_asset_pack.py`: one-off split of the pack into `assets/`
  (charge sheet, 4 advocates, 3 judges, 2 formats). Text is copied verbatim.
- `src/tribunal/assets.py`: typed loader (`load_all()`), loud `AssetError` on a
  missing file, section or ID.
- Tests in `tests/`: `test_assets.py`, `test_config.py`, `test_secrets.py`.

### Decisions and why

- **Tables are extracted too** (charge sheet header table, each judge's three-book
  table). Paragraph-only extraction would miss them.
- **Wording tests strip markdown (`**`, headings, list markers, table pipes) and
  collapse whitespace, and nothing else.** Bold IDs then cannot cause false
  failures, while any changed word still fails. This was checked by editing one
  fact and one table cell: three wording tests failed, then passed after restoring.
- **Pack text is not paraphrased.** Only IDs, headings and markdown were added.
  One added line: `**Asset 01 Charge Sheet.**` before the case title.
- **Not split into `assets/`:** the pack's "How to use this pack" paragraphs and
  the Sources section. Only the two required-output lists were used (as formats).
- **Dependencies:** only pydantic, pyyaml, python-docx, python-dotenv and pytest.
  LangGraph, Streamlit and the LLM SDK are left for the sessions that use them.
- **Pack tension (SPEC section 11):** Grey Worm's profile mentions events after the
  killing. It is kept word for word and treated as background only (rule R1).

### Tests

`uv run pytest`: 15 passed (wording of every paragraph, numbered item, heading and
table cell; IDs F1-F8, Q1-Q6, R1-R5; counts of 4 advocates, 3 judges, 2 formats;
config parses; no secret-like strings in files git would track; loader errors).

### Known issues

- Git warns that LF will become CRLF in the working copy on Windows (autocrlf).
  It does not affect the repo's contents.
- `test_secrets.py` uses simple patterns and is not a full secret scanner.
- The `ASSET 0N` title lines of the pack ("ASSET 02 ADVOCATE PROFILE") are not in
  `assets/`; the file names carry that information.

### Next step

Session 2: Pydantic schemas and validators (`AdvocateOutput`, `JudgeOutput`),
with tests that bad outputs are rejected.

## Session 2: schemas and validators

- **Date and time:** 2026-12-23, about 10:15 to 11:00
- **Goal (SPEC section 10, session 2):** Pydantic schemas and validators for agent
  output. No LLM calls and no prompts.
- **Plan:** `docs/plans/session-2.md` (approved before any code was written, with
  three default decisions confirmed: no keyword check on the closing,
  `main_principle` check deferred to Session 4, rule-3 test scans `src/tribunal` only).

### What was built

- `src/tribunal/schemas.py`: `Verdict` (exactly `JUSTIFIED`, `NOT JUSTIFIED`),
  `EvidenceTag`, `AgentInfo`, `ArgumentPoint`, `Reason`, `Exchange`, and the
  models `AdvocateBody`/`JudgeBody` (what the model writes) and
  `AdvocateOutput`/`JudgeOutput` (the body plus `agent`). `from_raw(raw, slug)`
  validates the model's output and attaches the agent. `export_json_schema(role)`
  and `export_all_schemas()` export the JSON Schema.
- `src/tribunal/validators.py`: the rules, plus `format_validation_error(exc)`,
  which turns a `ValidationError` into the bullet list we send back on a retry.
- `tests/test_schemas.py`, `tests/test_no_verdict_merging.py`, and 19 JSON
  fixtures in `tests/fixtures/` (2 valid, 17 invalid).

### Decisions and why

- **Agent identity is set by code, not by the model.** The exported schema is the
  body only, with no `agent` field, and a model that sends `agent` is rejected
  (`extra="forbid"`). A saved output records slug, name, role and side taken from
  the loaded assets, and `AgentInfo` rejects a name or side that does not match them.
- **Evidence tags come from the charge sheet** (`load_charge_sheet().facts`), cached,
  not hard-coded. Matching is exact: `F9`, `f1`, `F01` and `series` are rejected.
  Each argument and reason also needs at least one real F-ID, so tags like
  `SERIES` alone are not enough.
- **Verdict is not normalised at all.** `justified`, `Justified.`, ` JUSTIFIED`,
  `NOT_JUSTIFIED`, `PARTLY`, `1` and `True` are all rejected. Retrying with the error
  is safer than guessing what the model meant.
- **Other text** is trimmed at both ends and must not be empty. Non-strings (such as
  `5`) are rejected, not converted. Unknown fields are rejected.
- **Word count** is `len(text.split())`: whitespace-separated tokens, so "don't"
  and "well-known" are one word each. 120 words pass, 121 fail. Documented at the
  top of `validators.py`.
- **One sentence** (`position`): fails on a newline, or on `.`, `!` or `?` (optionally
  followed by closing quotes or brackets) followed by whitespace and more text.
  Decimals like 3.5 and a final full stop pass.
- **Schema descriptions** tell the model the closing limit, the one-sentence rule and
  the F-ID requirement, because JSON Schema cannot express them as constraints.
- **Rule 3 test** scans the AST of every file in `src/tribunal` for names such as
  majority, tally, consensus, aggregate, combine, merge, overall and vote, for
  `Counter`, and for any function that takes or returns more than one ruling. It
  also checks that the scanner itself catches 9 examples of bad code.

### Tests

`uv run pytest`: 141 passed (15 from Session 1). Mutation checks: weakening the
closing limit, the F-ID requirement, the tag check or the one-sentence check each
made tests fail, then passed after restoring the code.

### Problems found along the way

- `AgentInfo` first recursed forever, because its validator built a new `AgentInfo`
  that ran the same validator. Fixed by comparing against the assets directly.
- The 17 invalid fixtures were committed together with the valid ones in the schemas
  commit (`7ea3eef`), not in the later tests commit, because they were generated
  in one step. The tests that use them came in the next commit.

### Known issues and limits

- **Not checked:** the closing "must not announce a verdict as decided" and
  `main_principle` being "from the judge's own profile". The first is left to the
  prompt in Session 3, the second to Session 4. For now `main_principle` is only
  checked as non-empty.
- A mid-sentence abbreviation in `position` ("St. Paul") is wrongly rejected as two
  sentences. A retry would fix it, and it is unlikely in this case.
- The fixtures' text is written by hand as test data. It is not model output and is
  not a real ruling.
- The rule-3 test is name-based. It cannot catch code that combines verdicts under
  an innocent name, so review is still needed. It must be tightened in Session 7,
  when `eval/` measures each judge's stability across runs.

### Next step

Session 3: LLM wrapper (`llm.py`), prompts and the four advocates, with all LLM
calls mocked in unit tests.
