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
