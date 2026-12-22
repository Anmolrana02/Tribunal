# Session 1 plan: setup, assets, loader (approved 22 Dec 2026)

Scope: SPEC section 10, session 1. No LLM calls. Commit after each task; run
`pytest` before every commit; push at the end.

## Problem found before starting
`docs/asset_pack.docx` was a 0-byte file and had been pushed in that state.
The real pack (SHA-256 `ff1af5391fb35dd5...`) was restored from the original
download. `.gitattributes` marks `*.docx` as binary so line-ending conversion
cannot corrupt it again.

## Tasks
0. Restore the pack; add `.gitattributes`; save this plan.
1. Project setup: `uv`, `pyproject.toml` (requires-python >=3.11), `.python-version`
   pinned to 3.12 (Streamlit Community Cloud), dependencies pydantic, pyyaml,
   python-docx, python-dotenv, pytest. `.gitignore` covers `.env` and `.venv`.
   `.env.example` (placeholders only). `config.yaml` (provider, model,
   temperature, retries). `src/tribunal/config.py`.
2. Split the docx into `assets/` with exact wording. Facts F1-F8, questions
   Q1-Q6, rules R1-R5. Text is extracted from paragraphs AND tables (the charge
   sheet header table and each judge's three-book table). One-off script in
   `scripts/`.
   - `assets/charge_sheet.md`
   - `assets/advocates/{jon_snow,tyrion,daenerys,grey_worm}.md`
   - `assets/judges/{judge_a_kant,judge_b_mill,judge_c_arendt}.md`
   - `assets/formats/{advocate_output,judge_output}.md`
3. Loader `src/tribunal/assets.py`: typed objects, `load_all()`, clear errors.
4. Tests, all in `tests/` at the repo root:
   - `tests/test_assets.py`: wording vs the pack (paragraphs and tables;
     markdown formatting `**`, headings and list markers stripped, and
     whitespace normalised, before comparing), IDs, counts.
   - `tests/test_config.py`: `config.yaml` parses.
   - `tests/test_secrets.py`: no secret-like strings in tracked files.
5. `docs/AUDIT_LOG.md` Session 1 entry, including the empty-docx problem (what,
   how found, how fixed). Push.
