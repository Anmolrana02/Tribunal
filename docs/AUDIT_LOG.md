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

## Session 3: LLM wrapper and the 4 advocates

- **Date and time:** 2026-12-23, about 10:50 to 11:20
- **Goal (SPEC section 10, session 3; FR2, FR3, FR4):** the LLM wrapper, the advocate
  prompts, the retry loop and the 4 advocates as plain functions. No judges, no LangGraph.
- **Plan:** `docs/plans/session-3.md` (approved before any code was written).

### Status: built and tested with a fake API; the live run did NOT happen

The session's last step was to run `scripts/smoke_advocates.py` once for real and
record its token count and retries here. **That run has not been made.** The key was
said to be in `.env` as `ANTHROPIC_API_KEY`, but `.env` has no such variable. Only the
variable names were read (never the values): it contains `GEMINI_API_KEY` and
`GEMINI_MODEL`. `ANTHROPIC_API_KEY` is not set in the environment either, and the `ant`
CLI (browser sign-in) is not installed, so no Anthropic credential was available. No
API call was made, and no other provider's key was used. `scripts/smoke_advocates.py`
stops with exit code 2 and "No call was made" when the key is missing. **Tokens: not
measured. Retries: not measured.** The numbers go in here once the run is made, and
SPEC section 10's "all 4 give valid arguments" is not yet shown against the real model.

### What was built

- `config.yaml` / `config.py`: `llm_settings()` checks provider, model, effort,
  `max_tokens` and retries, and raises `ConfigError` (ask the user) if the provider or
  model is missing. `temperature` in config is refused.
- `src/tribunal/prompts.py`: `build_advocate_prompt(slug_or_name)`. System part: framing
  (an AI taking the role, not the real character, argues but does not decide), the
  advocate's own profile verbatim, a note that events after the killing are background
  only, rules R1-R5 and the "not allowed" line verbatim, the evidence tags with the
  labelling rule, and the pack's advocate output format. User part: the charge sheet.
- `src/tribunal/llm.py`: `LLMClient` (the API call is one injectable function),
  `CallRecord`, `StructuredOutputFailed`, `to_wire_schema`, and `generate()`, the retry loop.
- `src/tribunal/agents.py`: `run_advocate`, `run_advocates` (sequential), `AdvocateFailed`.
- `scripts/smoke_advocates.py` and the tests: `test_llm.py`, `test_isolation.py`,
  `test_advocates.py`, `test_smoke_script.py`; `@pytest.mark.live` tests are skipped
  by default (`-m live` runs them).

### Decisions and why

- **Temperature removed from the config, CLAUDE.md and SPEC.md** (changelog at the end
  of SPEC.md). The API rejects `temperature`, `top_p` and `top_k` with HTTP 400 (every
  model since 2026-10-21; non-default values already failed on `claude-sonnet-5-5`).
  Depth is set with `effort: high`. **Consequence for the evaluation: the stability and
  order-bias experiments measure the model's default sampling.** All runs, including
  evaluation, use `claude-sonnet-5-5`.
- **`max_tokens` is 16000** (it was 2000): thinking tokens count against it.
- **The schema sent to the API is a copy without keywords the structured-output API
  does not support** (`minItems`, `maxItems`, `minLength`, and similar). The limits
  stay enforced by our validators, and the field descriptions tell the model
  ("Exactly 3 argument points", "At most 120 words"). The exported schema from Session 2
  is unchanged.
- **Retry:** invalid output goes back as the model's own reply (content blocks unchanged)
  plus a user turn with the Session 2 error message, up to `max_validation_retries`
  (2) more times. A `refusal`, `max_tokens` or other abnormal stop fails the attempt:
  the reply is discarded and the same messages are sent again. An API error ends the run
  at once (the SDK has already retried network errors). Exhausted attempts raise
  `AdvocateFailed` with every `CallRecord`; `run_advocates` also attaches the advocates
  that had succeeded.
- **No refusal fallback.** A refusal fails the attempt and is recorded, so every output
  was written by the model named in its record (a test checks that no `fallbacks` or
  `betas` are ever sent).
- **A bug is not a retry:** only invalid JSON, a non-object reply and a Pydantic
  `ValidationError` trigger a retry. Other errors, such as an unknown agent slug, propagate.
- **Advocates run one after another;** parallel runs come with LangGraph in Session 5.

### Tests

`uv run pytest`: 231 passed, 1 skipped (the live test). Mutation checks: sending a
fixed message instead of the validation error, hard-coding `effort`, and not treating
a bad stop as a failed attempt each made tests fail, then passed after restoring.

### Known issues and limits

- **The live run is outstanding** (above), so nothing is known yet about the real
  model's first-try validity, the schema being accepted by the API, token use or latency.
  If the API rejects the wire schema, the likely fix is in `to_wire_schema`.
- `.env` holds Gemini variables, but the code supports only the `anthropic` provider
  (`config.SUPPORTED_PROVIDERS`). If Gemini was intended, that is a decision to make
  before Session 4, not something to switch silently.
- The retry replays the assistant turn as returned by the API. This has only been tested
  against fakes, so how the real API treats thinking blocks in that replay is unverified.
- `tests/helpers.py` builds fake replies with `Message.construct`, so SDK field changes
  could slip past them.
- Tests take about 13 s, mostly from importing the SDK.

### Next step

Make the live smoke run (needs `ANTHROPIC_API_KEY`), fill in the token and retry numbers
above, then Session 4: judges and the full isolation test.
