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

### Status: done. Provider switched to Gemini, and the live run was made

The first version of this session was built for Anthropic and tested with a fake API. The
live run could not be made then, because `.env` had no `ANTHROPIC_API_KEY` (only
`GEMINI_API_KEY` and `GEMINI_MODEL`; only the variable names were read, never the values).
The user then chose **Gemini as the project's provider**. A provider layer was added
(plan: `docs/plans/session-3-gemini.md`), Anthropic was kept behind it, and the live run
was made against Gemini.

**Live run** (`scripts/smoke_advocates.py`, saved to
`runs/smoke/session3_20261223T060936Z.json`, git commit `cb4a708`; provider `gemini`,
model `gemini-3.8-flash` from `GEMINI_MODEL`, `thinking_level: high`, no temperature):

| | |
|---|---|
| Calls | 4 (one per advocate) |
| Retries | 0 |
| First-try validity | 4 of 4 advocates valid on the first reply |
| Finish reasons | all `STOP` |
| Tokens in / out / thinking / total | 8,588 / 2,501 / 16,099 / 27,188 |
| Latency | 140.3 s in total (30 to 43 s per call, one after another) |
| Closing lengths | 110, 111, 110 and 116 words (limit 120) |

The 4 positions each cite real facts (F1-F8) plus `PREDICTION` / `SERIES` tags where they
go beyond the agreed facts. The two defense positions say "justified", the two prosecution
positions say "not justified". The file was checked: it contains no API key.

What this does and does not show: it is **one run of 4 calls**, so "4 of 4 valid on the
first try" says the schema, the prompt and the validators work together, not how often a
reply will be valid. The retry path was **not exercised live** (no reply needed one), so
how Gemini treats a replayed model turn with thought signatures is still unverified
against the real API; it is covered only by fakes.

**Bug found only by the live run:** `GeminiProvider.make_create()` returned just
`client.models.generate_content`, so the `genai.Client` was garbage-collected and closed
its HTTP client before the first request (`RuntimeError: Cannot send a request, as the
client has been closed`). No request had been sent, so nothing was billed. Fixed in
`cb4a708` by keeping a reference, with a regression test. The mocked tests could not catch it.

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

### Gemini decisions and why (added when the provider changed)

- **Reason for the switch:** the key available for the project is a Gemini key, and the
  user chose Gemini. `llm.provider` in `config.yaml` selects the provider (SPEC section 7:
  config change only). CLAUDE.md (tech stack) and the SPEC.md changelog say so.
- **Model:** read from `GEMINI_MODEL` in `.env` (`gemini-3.8-flash`), with `config.yaml` as
  the fallback. Tests are hermetic (`TRIBUNAL_NO_DOTENV`, env vars cleared) so they never
  depend on the developer's `.env`.
- **Structured output:** `response_mime_type="application/json"` plus `response_json_schema`,
  reduced to the keywords Gemini supports (allowlist from the google-genai SDK). Unlike
  Anthropic, `minItems` / `maxItems` are supported and kept; a `$ref` node keeps only `$`
  keys. Our validators still enforce every limit.
- **Thinking:** `ThinkingConfig(thinking_level=...)`, `high`, set in config. Thinking tokens
  count against `max_output_tokens` (16000) and are reported apart as `thoughts_token_count`;
  `CallRecord.thinking_tokens` holds them (always 0 for Anthropic, where they are inside
  `output_tokens`). Thoughts are not requested back.
- **No sampling parameters:** `temperature`, `top_p` and `top_k` stay unset on both
  providers, so **the stability and order-bias experiments (SPEC section 8) measure the
  model's default sampling.** Current Gemini models ignore these parameters anyway.
- **Retry replay:** the model's `Content` is sent back exactly as returned (thought parts and
  signatures included), then the validation error as a user turn.
- **Finish reasons:** `STOP` is ok; `MAX_TOKENS` is `max_tokens`; `SAFETY`, `RECITATION`,
  `BLOCKLIST`, `PROHIBITED_CONTENT`, `SPII`, `MODEL_ARMOR` and the image variants are
  `refusal`; a blocked prompt (no candidates, `block_reason` set) is a `refusal`; every other
  value, including ones added in future SDKs, is `other_stop`. All fail the attempt and are
  recorded. A test maps every value in the SDK's `FinishReason` enum.
- **Network retries:** the Gemini SDK is configured for 3 attempts on 408/429/5xx and a
  300 s timeout (high thinking can take minutes). These are separate from validation retries.
- **Docs reading:** a subagent read the Gemini web docs, but those pages describe the newer
  Interactions API, not `generateContent`. The generateContent specifics (supported schema
  keywords, finish reasons, usage fields, `thinking_level`) were taken from the installed
  SDK's own type documentation instead. Its claim that Gemini 3.8 Flash ignores
  `temperature` comes from the prompting-strategies page and is unverified.

### Tests

`uv run pytest`: **374 passed, 1 skipped** (the live test, `-m live`). The wrapper, retry,
advocate and smoke tests run against both providers' fakes. Mutation checks: sending a fixed
message instead of the validation error, hard-coding `effort`, not treating a bad stop as a
failed attempt, breaking the refusal mapping, hard-coding the thinking level, rebuilding the
replayed turn without its signatures, and not keeping the client alive each made tests fail,
then passed after restoring.

### Known issues and limits

- **Speed:** the 4 advocates took 140 s one after another (30 to 43 s per call, mostly
  thinking). A full trial is 7 calls, so SPEC section 7's "under 2 minutes" needs the parallel
  runs of Session 5, and probably a lower `thinking_level`, which should be measured.
- **Thinking dominates cost:** 16,099 of 27,188 tokens (59%) were thinking tokens.
- The Anthropic provider is covered by fakes only; it has not been run live (no key).
- The retry path and thought-signature replay are not yet verified against the real Gemini API.
- A Gemini client is built lazily and kept on the provider; `LLMClient` is not thread-safe
  yet. Check this before running the advocates in parallel.
- `tests/helpers.py` builds fake replies with SDK constructors, so SDK field changes could
  slip past them. Tests take about 15 s, mostly from importing the SDKs.
- The 198 KB run file `runs/smoke/session3_20261223T060936Z.json` is committed as part of
  the audit trail.
- **A red test was pushed once:** commit `4a17271` (the audit-log and run-file commit) was
  pushed while `test_no_secret_like_strings` failed, because my command chain did not stop
  on the failure. The cause was a false positive: the run file holds Gemini's opaque
  `thought_signature` base64 strings, and one contains the letters `sk-` mid-string, which
  the scanner took for an `sk-...` key. The next commit anchors the pattern to a token start
  and adds a test that run files do not contain the real keys from `.env`. The key itself
  was never in the file.
- Gemini `thought_signature` values make run files large (about 200 KB for 4 calls); a
  full trial will be bigger.

### Next step

Session 4: judges and the full isolation test (judge input functions; no judge sees
another's ruling). Consider `thinking_level` and parallel runs before Session 5.

## Session 4: the 3 judges and the full isolation tests

- **Date and time:** 2026-12-23, about 11:35 to 12:10
- **Goal (SPEC section 10, session 4; FR2, FR3, FR4, FR6, FR10):** the 3 judges as plain
  functions, judge prompts, isolation tests, per-role thinking level. No LangGraph.
- **Plan:** `docs/plans/session-4.md` (approved before any code was written).

### Status: done

### What was built

- **Per-role thinking level** (`config.py`, `config.yaml`, `llm.py`, `providers.py`):
  `roles: {advocates, judges}` under each provider; an unset role uses the provider default.
  Both are `high`, the current value, so nothing changed in behaviour. Precedence for a role:
  `TRIBUNAL_THINKING_LEVEL_<ROLE>` / `TRIBUNAL_EFFORT_<ROLE>`, then the global env override,
  then `roles` in `config.yaml`, then the provider default. `LLMClient.call/generate` take a
  `role`, and every attempt (retries too) sends that role's level.
- **`build_judge_prompt(judge_slug, arguments, seed)`** (`prompts.py`): returns `JudgePrompt`
  (system, user, order). Inputs: the charge sheet, this judge's own profile (verbatim), the
  evidence rules and tags, the judge output format asset, and the 4 parsed `AdvocateOutput`s
  labelled with the advocate's name and side (from the assets). Anything that is not an
  `AdvocateOutput` under its own advocate's slug (a dict, a string, a `CallRecord`, another
  advocate's output) raises `TypeError` before a prompt is built. The framing says the judge
  applies principles drawn from its books, must not claim to be or speak for its thinker,
  must say where the case goes beyond the books, and decides only the moment of the killing
  on what Jon could know then (R1).
- **Shuffle (FR6):** `argument_order(judge, seed)` uses `random.Random(f"{seed}:{judge}")`.
  The same seed and judge always give the same order; the 3 judges can get different orders;
  one recorded seed reproduces all three. The order is returned with each result and saved.
- **`run_judge` / `run_judges`** (`agents.py`): sequential. `run_judge(judge_slug, arguments,
  client, seed, assets)` has no parameter that could carry another judge's ruling. Results are
  `JudgeResult(output, records, order)`; `run_judges` returns a plain dict with one entry per
  judge and nothing else. `JudgeFailed` carries all `CallRecord`s, the slug and the order, and
  (from `run_judges`) the judges that had already succeeded.
- **`scripts/smoke_judges.py`:** loads only the parsed advocate outputs from the Session 3
  run file, runs the 3 judges, saves `runs/smoke/session4_<timestamp>.json`.

### Decisions and why

- **The framing names only the judge's own thinker.** The first draft said "You are not
  Kant, Mill or Arendt" in every judge prompt. That told each judge about the other two, so
  it now names one, derived from the slug. A test checks that no judge prompt contains another
  judge's thinker name, profile text, books or questions.
- **"Your ruling" is the same text in all 3 profiles** (asset wording, rule 8), so the
  isolation test treats it as shared text, not a leak. Every other field is checked.
- **Seed per trial, order per judge.** One seed (the smoke run uses 20261223) is recorded;
  each judge's order comes from `(seed, judge slug)`.
- **Evidence rules R1 to R5 and the tag help are in the judge prompt.** They are part of the
  charge sheet, so this is within the allowed input.
- **Unknown judge slug is a bug, not a retry**, as for advocates.
- **FR10 scan widened** to `scripts/`, `app.py`, `eval/` and `README.md`, with a prose check
  (no "majority", "tally", "2-1 for ...", "combined/overall verdict"). `JudgeResult` and
  `run_judges`' return value are checked for fields or attributes that count or combine.
- **My commit chain bug, noticed and fixed:** the first commit gate was `pytest | tail -1 |
  grep passed`, which also matches "3 failed, 380 passed". From the second commit on, the
  chain is `uv run pytest -q && git commit`, which stops on any failure.
- One real bug found by the full suite while building: the Gemini `build_request` kept its
  old signature after the provider interface changed (74 tests failed); fixed before any commit.

### Live run (`scripts/smoke_judges.py`, `runs/smoke/session4_20261223T062817Z.json`)

Provider `gemini`, model `gemini-3.8-flash`, judges' thinking level `high`, no temperature,
seed 20261223, advocates not re-run. 3 calls, 0 retries, every judge valid on the first try.

| Judge | Argument order shown | Tokens in / out / thinking | Time |
|---|---|---|---|
| A (Duty and Right) | jon_snow, grey_worm, daenerys, tyrion | 4741 / 989 / 7067 | 70.6 s |
| B (Harm and Liberty) | grey_worm, jon_snow, tyrion, daenerys | 4760 / 938 / 7585 | 63.7 s |
| C (Power and Responsibility) | grey_worm, tyrion, daenerys, jon_snow | 4768 / 960 / 6715 | 69.1 s |

Each ruling is in the run file and stands alone. None names Kant, Mill or Arendt or speaks
as them; B and C each say where the case goes beyond the books, and A's doubt names the
"state of nature" assumption.

### Tests

`uv run pytest`: **507 passed, 2 skipped** (the two live tests, `-m live`). New: per-role
config and depth tests (both providers), `tests/test_judges.py`, judge section of
`tests/test_isolation.py`, widened `tests/test_no_verdict_merging.py`,
`tests/test_smoke_judges_script.py`. Mutation checks, each made tests fail and then passed
after restoring: sending the advocates' role from a judge, ignoring the judge in the shuffle
seed, and putting a second judge's profile into a prompt.

### Known issues and limits

- **Speed:** each judge took 64 to 71 s (60 to 70% of it thinking). Run one after another,
  the judges took about 3.4 minutes, the advocates 2.3 minutes. SPEC section 7's "under 2
  minutes" needs the parallel runs of Session 5 and probably a lower judges' thinking level
  (now configurable per role; the effect on rulings should be measured, not assumed).
- **Provider thread safety** is still unchecked before running judges and advocates in
  parallel (see Session 3).
- Judges sometimes write the tag twice in prose ("WHAT_IF [WHAT_IF]"), copying the advocates'
  style. It is harmless to validation, but it reads oddly in the UI; consider a prompt line.
- Judges have no check that they use only the agreed facts: `SERIES` / `PREDICTION` / `WHAT_IF`
  labels are validated, but an invented "fact" inside a reason is not caught by code. Judge A's
  principle also adds the phrase "deceitfully weaponize trust", which is the judge's own
  reading rather than an agreed fact. Consider a manual review step in Session 7.
- The Anthropic provider is still covered by fakes only.
- `session4_...json` is 273 KB (Gemini thought signatures); committed as audit trail.
- The order bias and stability experiments (SPEC section 8) have not run; this live run is
  one sample and says nothing about stability.

### Next step

Session 5: LangGraph pipeline (parallel advocates, then parallel judges), run storage in
`runs/<timestamp>_<run_id>.json` and the CLI. Check `LLMClient` thread safety first, and
decide the judges' thinking level with a measured comparison.

## Session 5: LangGraph pipeline, run storage and the CLI

- **Date and time:** 2026-12-23, about 13:00 to 14:10
- **Goal (SPEC section 10, session 5; FR2, FR5, FR6, FR7, FR8, FR10):** one command runs a
  full trial; every trial is saved; a failed trial can be resumed.
- **Plan:** `docs/plans/session-5.md` (approved before any code was written).

### Status: done

### What was built

0. **Pre-commit hook** (`.githooks/pre-commit`, `scripts/install_hooks.py`, README "Setup").
   It runs `uv run pytest -q` (the mocked suite; live tests are skipped by default) and blocks
   the commit on any failure. Proven by trying to commit a deliberately failing test: exit 1,
   HEAD unchanged. `.gitattributes` pins the hook to LF so Windows does not break `#!/bin/sh`.
   From the second commit on I relied on the hook, not on command chains. It then blocked two
   commits for real reasons (below).
1. **Thread safety.** Decision: the graph gives every node its own `LLMClient` (one factory
   call per agent), so nothing is shared between threads; I could not confirm that a shared
   `genai.Client` is safe, so I did not rely on it. A shared `LLMClient` is also safe now: the
   lazy API-function build is behind a lock (a test with 8 threads and a barrier fails without
   it) and `call` / `generate` keep their state in locals.
2. **Rate limits.** `LLMClient.call` retries 429, 408, 500, 502, 503, 504, 529 and connection
   errors with exponential backoff and jitter (`base * 2^n`, never above `backoff_max_s`),
   honours a numeric `Retry-After` (capped; a date is ignored), and does not retry 400, 401,
   403, 404 or 422. The SDKs' own hidden retries are off (Gemini `attempts=1`, Anthropic
   `max_retries=0`), so every wait is ours. Config: `retries.max_rate_limit_retries: 4`,
   `backoff_base_s: 2`, `backoff_max_s: 30`. `CallRecord` has `rate_limit_retries` and
   `rate_limit_events` (status, error, wait). These are separate from validation retries
   (`attempt`). Gemini connection errors (`httpx` or `httpx2`, whichever the SDK uses) count as
   temporary. Backoff sleeps are injected in tests, so nothing waits.
3. **`graph.py`.** `START -> 4 advocate nodes -> join -> 3 judge nodes -> join -> END`.
   Every agent has its own state key, written by one node only (no reducers). A node reads the
   state only through `advocate_input` (reads nothing) or `judge_input` (reads the four parsed
   advocate outputs, never a judge key). A failing agent writes its failure into its own key,
   so siblings finish and every record is kept. An advocate failure routes to END (judges do
   not run, status `failed`); a judge failure leaves the other rulings (`partial`); all three
   judges failing is `failed`. A bug (not a validation or API failure) saves what exists, marks
   the run `failed` ("crashed: ...") and re-raises.
4. **`storage.py`.** `runs/<UTC timestamp>_<run_id>.json`, rewritten atomically after every
   agent, with run id, times, git commit and dirty flag, provider, settings (thinking level
   per role), seed, status and, per agent: exact prompt, input hash, raw reply, parsed output,
   validation errors, usage (tokens incl. thinking, validation retries, rate-limit retries,
   latency), every `CallRecord`, and for judges the argument order. Before writing, the text is
   checked against the real keys in the environment and key-shaped strings; a match raises and
   writes nothing.
5. **Resume (FR8).** `--resume RUN_ID` reuses an agent's saved output only if it is valid and
   the hash of the prompt we would send now equals the saved one, so a judge's ruling is redone
   when an argument it saw changed (tested). A resume keeps the saved seed; a different seed,
   provider, model or thinking level is refused ("start a new run"). If the advocates fail
   again on resume, old rulings are dropped from the file, since they saw other arguments.
6. **`cli.py`.** `run [--seed N] [--resume RUN_ID]` (prints run id, status, seed, wall-clock
   time, tokens and retries per agent; exit 0 ok, 1 partial/failed, 2 no key), `list`, and
   `show RUN_ID` (each advocate's position, then each judge in its own block: verdict, main
   principle, doubt; nothing that counts or sums up). `python -m tribunal.cli ...` and a
   `tribunal` script entry.

### Live run (first demo run, committed): `runs/20261223T083129Z_13172617.json`

Gemini `gemini-3.8-flash`, thinking `high` for both roles, seed 20261223, git commit `e53b3b6`
(tree clean). **Wall-clock time: 114.8 s.** Status `ok`. 7 calls, 0 validation retries,
0 rate-limit waits, every agent valid on the first try.

| Agent | Tokens in | out | thinking | Time |
|---|---|---|---|---|
| Jon Snow | 2155 | 712 | 3460 | 32.8 s |
| Tyrion | 2174 | 613 | 6291 | 45.4 s |
| Daenerys | 2154 | 558 | 3786 | 36.0 s |
| Grey Worm | 2105 | 492 | 3934 | 44.9 s |
| Judge A | 4667 | 1143 | 8772 | 68.8 s |
| Judge B | 4686 | 1011 | 7419 | 63.3 s |
| Judge C | 4694 | 985 | 7130 | 58.4 s |

The sum of the agents' times is 349.6 s; the run took 114.8 s, about 45 s for the advocates
(the slowest was Tyrion's, 45.4 s) plus 69 s for the judges. Each judge's argument order for
this seed is the same as in the Session 4 run, as it should be. The file is 632 KB (Gemini
thought signatures). Resuming this real file on a scratch copy reused all 7 agents and made
no API call.

### Decisions and why

- **Per-node clients, not one shared client.** See task 1.
- **Resume lives in our run file, not in LangGraph checkpoints.** The file is the audit
  record anyway, and a prompt-hash check is what makes reuse safe.
- **Graph and resume are one commit** (the resume check sits inside the nodes).
- **Windows: `os.replace` can be denied while a reader has the file open** (found by a test
  that read the file while another thread wrote it). `_write` retries up to 20 times, 50 ms
  apart. The same would hit `show` or the app reading a run in progress.
- **The pre-commit hook caught two real problems:** a Session 3 test that still asserted the
  Gemini SDK's own 3 retries (now 1, by design), and a docstring of mine containing the word
  the FR10 scan forbids (reworded; the scan was not loosened).
- **`show` header** carries the date, model and thinking levels; the FR10 test checks the
  body below it, because a model name such as `claude-sonnet-5-5` looks like a score.

### Tests

`uv run pytest`: **652 passed, 2 skipped** (the live tests). New: `test_hooks`, `test_threads`,
`test_rate_limits`, `test_storage`, `test_graph`, `test_cli`, plus config tests. All run on both
providers' fakes where a provider matters. Mutation checks, each made tests fail and then passed
after restoring: no lock on the lazy client build, ignoring `Retry-After`, running the judges
after an advocate failure, skipping the prompt-hash check on resume, a judge reading another
judge's key, and a tally line added to `show` (caught by the CLI test and by the FR10 scan).

### Known issues and limits

- **Speed:** 115 s for a full trial, close to SPEC section 7's 2 minutes but with no margin.
  The judges' phase (about 69 s) is the floor at `high` thinking. A lower judges' level is
  now a config setting; its effect on the rulings is for Session 7 to measure.
- **Four calls at once** have not yet hit a 429 live, so the backoff has only been tested with
  fakes. The Anthropic provider is still fakes only.
- **Run files are 0.6 MB** each (thought signatures). Fine for a few demo runs; the evaluation
  runs in Session 7 should store a compact form or live outside the repo.
- Judges still write a tag twice ("what if [WHAT_IF]") and one doubt says "[evidence: F1, F7]"
  inline; harmless, but visible in `show`. A prompt line could fix it.
- `show` is a plain-text view; the Streamlit app (Session 6) will need its own, with the same
  rule: each ruling on its own.
- A run interrupted by a hard kill stays `running` until it is resumed.

### Next step

Session 6: the Streamlit app (list and show saved trials, start a new one, access code and rate
limit for a public app), first deploy. Keep the isolation of rulings in the UI.

## Session 6: the Streamlit app and deployment prep

- **Date and time:** 2026-12-23, about 14:10 to 16:00
- **Goal (SPEC section 10, session 6; FR9, FR10, SPEC section 7):** a web app that shows saved
  trials, can start a new one behind an access code, and is ready to deploy.
- **Plan:** `docs/plans/session-6.md` (approved before any code was written).

### Status: done, except the deploy itself (the user does that; steps are in the README)

### Task 0: prompt fix and the second demo run

- **Cause:** the judge prompt said predictions and "what ifs" must be labelled "in your text and
  with its tag", so the models wrote `what if [WHAT_IF]` and `[evidence: F1, F7]` into prose.
- **Fix** (advocates and judges, as agreed): tags and fact IDs go only in the evidence fields;
  in text, say it in plain words ("this is a prediction"); never write a tag name, an F-number
  or a bracketed list in a text field. The shared tag block is now per role, which also fixed a
  small bug: judges were told "each of your 3 argument points", which is advocate wording; they
  now read "each of your reasons".
- **Second demo run:** `runs/20261223T084144Z_775212c9.json`, seed 20261224, `ok`, 7 agents valid
  first try, 0 retries, **156.1 s** wall-clock (run 1 took 114.8 s; Tyrion alone took 71.9 s,
  mostly thinking, so the 2-minute target is not reliably met at `high` thinking).
- **Result of the fix, measured:** tag-like strings (tag names, F-IDs, brackets) inside text
  fields: **128 in run 1, 0 in run 2**. The plain word "prediction" now appears, as asked. This
  is a prompt effect on one sample; no validator enforces it.

### What was built

- **Config and secrets:** `app:` in `config.yaml` (`daily_trial_cap` 10, `max_concurrent_trials` 2,
  `max_wrong_codes` 5). `app_secrets.py` reads `st.secrets` first, then `.env` / the environment,
  copies only known names into `os.environ`, and never prints or logs a value. Blank counts as
  missing. `.streamlit/secrets.toml.example` has placeholders only; `.streamlit/secrets.toml` and
  `.env` are git-ignored (a test checks it).
- **Backend:** `run_trial(progress=..., source=...)` now uses `graph.stream(stream_mode="tasks")`
  and reports each agent as running / done / failed / reused, from the calling thread. The run
  header gained `source` (`cli` or `app`) and `elapsed_s` (summed over resumes). `list_runs`
  reports `source`. Crash messages now pass through `redact_keys` before they are saved.
- **App:** `app.py` (thin; `st.navigation` with four file pages in `app_pages/`) and
  `src/tribunal/ui/`.
  - **Trials:** saved-run picker (demo runs first, newest first; a demo run is any run not made
    by the hosted app); run info (date, model, seed, thinking per role, status, total time);
    advocates grouped Defense / Prosecution with their full output; the three judges in three
    columns, always A, B, C, each with verdict, main principle, reasons with evidence, objection,
    doubt and the argument order that judge saw; header "Each judge ruled alone ... never merged
    into one answer"; failed / partial / unfinished banners with the reason; tokens and time per
    agent; download button for the run JSON. No metric, chart, count or ordering by verdict.
  - **Run a trial:** access code (constant-time compare; no configured code closes the page);
    wrong-code lock per session; one trial per session at a time; a daily cap and a concurrency
    cap shared by all visitors; a seven-row live status list (waiting / running / done / failed /
    reused); the new run is saved with `source: app` and opens on the Trials page; a note that
    hosted runs are temporary.
  - **Case file:** charge sheet (F1-F8, Q1-Q6, R1-R5) and the seven profiles, taken from `assets/`.
  - **About:** pipeline diagram (each judge has its own ruling node and nothing joins them), the
    rules, and links to `docs/AUDIT_LOG.md`, `docs/plans/`, `docs/sessions/`, `runs/` on GitHub.
- **Deployment prep:** `streamlit` added (`uv.lock` updated), `.python-version` 3.12, README
  "Run the web app" and "Deploy" sections, `tests/test_deploy.py`.

### Decisions and why

- **Trials run in a background thread, not in the page script.** In Streamlit, touching any
  widget while a script runs stops that script, so a stray click would cancel a trial whose API
  calls were already paid for. The thread writes only to a plain status object (never to
  Streamlit), and the page polls it with a self-refreshing fragment. The concurrency slot is
  released in a `finally`, also after a crash. A consequence: closing the tab does not cancel a
  trial; it finishes and is saved.
- **No `requirements.txt`.** Community Cloud uses the first dependency file it finds and
  `uv.lock` comes before `requirements.txt`, so a second file would be ignored and could drift.
  A test fails if one is added. (Checked on the current Streamlit docs; the forum answer I found
  first disagreed with the table's order, so I read the official page.)
- **Python 3.12.** Community Cloud defaults to 3.12 and offers a dropdown in Advanced settings;
  `requires-python` stays `>=3.11`. I verified with a fresh clone, `uv sync --frozen --python
  3.12` (3.12.16) and the real server: health `ok`, `/` 200, all four pages render, the Run page
  is closed when no secrets exist, and no server was left running.
- **`app.py` puts `src/` on `sys.path`**, so `assets/` and `config.yaml` resolve even if the
  package is installed non-editably.
- **`st.navigation` with page files, not page functions:** AppTest can switch to file pages only
  (checked with a small spike first).
- **Limits live in memory.** They reset when the app restarts or wakes, and a visitor can reload
  to clear the per-session wrong-code lock. The shared daily and concurrency caps are the real
  guard; the README says to keep the code private and to set a spending limit on the key.
- **Crash messages are redacted.** A test found that a crash message containing the API key made
  the run store (correctly) refuse to write it, leaving the file stuck at `running` with no
  note. `redact_keys` now cleans the message first.
- **Two commits on the pre-commit hook:** none blocked this session after the first fixes; the
  suite now takes about 70 s per commit.

### Tests

`uv run pytest`: **752 passed, 2 skipped** (the live tests). New: `test_prompt_tags`,
`test_app_secrets`, `test_limits`, `test_app` (Trials, Case file, About, every page against the
FR10 words, failed / partial / unfinished / unreadable runs), `test_app_run` (closed page, wrong
code, lock, right code, progress, one-at-a-time, daily cap, shared concurrency, missing key,
secrets never on a page, crash), `test_deploy`, plus graph progress and storage tests. The app
tests use Streamlit's AppTest with fake agents, so no network and no key. Mutation checks, each
made tests fail and then passed after restoring: sorting the judge cards by verdict, removing the
access-code check, removing the limits check, a tally line in `show` (Session 5), and the lock
on the lazy client (Session 5).

### Known issues and limits

- **The app has been tested with AppTest and a real server start, not clicked through in a
  browser, and the Run page has not run a real trial.** AppTest does not fire the fragment's
  1-second refresh, so the live refresh itself is untested; the status object it reads is tested
  with held-open fake calls. First thing to do after deploying: run one real trial from the page.
- **Speed:** 114.8 s and 156.1 s for two full trials; the 2-minute target is not reliable at
  `high` thinking. The judges' level is a per-role config setting, still `high`; measure the
  effect on rulings before lowering it (Session 7).
- **The prompt fix is a prompt, not a rule.** Nothing rejects a tag in a text field; if it comes
  back, a validator is the next step.
- **Hosted limits reset on restart;** runs made on the hosted app are lost on restart.
- **Run files are 0.6 MB each;** the hosted app and the repository can hold a few, not many.
- CLAUDE.md's repository layout does not yet list `src/tribunal/ui/` and `app_pages/`.
- The Anthropic provider is still covered by fakes only; the live app has only used Gemini.

### Next step

Deploy (user): follow the README "Deploy" section, then run one real trial from the **Run a
trial** page and put the app URL in the README. Then Session 7: the evaluation (stability, order
bias, advocate impact), including a measured comparison of the judges' thinking level.

---

## Session 9: two versions, OpenRouter, budget guard, v2 candidates

- **Date and time:** 2026-12-28, first commit 12:43, this entry 13:02
- **Goal:** the professor's new requirement: v1 (one LLM plays all 7 roles) and v2 (7 different LLMs),
  same repository and same deployed app, deadline Tue 29 Dec 2026, 23:55.
- **Plan:** `docs/plans/session-9.md` (approved before any code was written).

### Status: done. The user chose the v2 roster and it is in `config.yaml`

**Sessions 7 (evaluation) and 8 (polish) have no entry here and no `eval/results/`: they were not done.**

### Task 1: the updated asset pack

- SHA-256 old: `ff1af5391fb35dd5c4d53f330e1485a8aa0fc34d9c0fbc2f9863e8835c5c6ab4`
- SHA-256 new: `d3e4d486cb9e06a751cda38d5153975ec6bbb15522809c1d8783901e3bb3d916`
- Compared the extracted text of both files (every paragraph and table row, in order): 192 and 193
  blocks, one added, none changed or removed. The added one is "Two versions" in "How to use this pack".
- Copied over `docs/asset_pack.docx`; `assets/` did not change; the wording tests pass. The paragraph is
  quoted word for word in SPEC.md and CLAUDE.md, and a test checks that it is in no prompt.

### What was built

- **Roster** (`config.py`, `config.yaml`): `versions.v1`, `versions.v2`, and one `versions.reasoning`. Every
  graph node builds its client from its own entry. `run --version v1|v2`; a resume keeps its version and
  refuses a changed roster. The run record has `version`, `roster`, and each agent's provider and model;
  `list`, `show` and the Trials page show them.
- **OpenRouter provider** (`providers.py`, over `httpx`): strict JSON schema with `require_parameters`,
  `reasoning.effort`, `reasoning_details` replayed unchanged on retries, errors inside a 200 body, Retry-After.
  One model per request, so no other model can answer; the serving host is recorded.
- **Budget guard** (`budget.py`): limit $4.50, checked before every OpenRouter call and every resend.
  `cli spend`.
- **Candidate test** (`eval/select_models.py`), results in `eval/model_selection/`.

### Decisions and why

- **Both versions use `medium`** (user's decision), set once, so a version or role cannot have its own.
  **"medium" is a setting name and may not mean identical thinking across models.** The candidate test shows
  how much this matters: with the same prompt and setting, thinking tokens ran from 0 (reported by step-5 and
  claude-haiku-5.5) to 4316 (gemini-3.8-flash). A difference between v1 and v2 can partly come from this.
- **Old demo runs are not edited.** No `version` field means v1; they are labelled "earlier v1 run,
  thinking high" and are not the v1 runs to compare with v2. New ones at medium: Session 10.
- **No model, provider or thinking overrides from the environment or app secrets** (user's decision). A
  `GEMINI_MODEL` left in `.env` or in the app's secrets is now ignored.
- **The guard reserves money for calls in flight.** The four advocates run at once and an agent is saved
  only when it is done, so adding up the files alone would let parallel calls pass the limit together. A cost
  that is not known (timeout, 502, 504) counts as the full estimate and is marked "estimated".
- **Failed agents stay in the record after a resume** (`superseded`). Before, a resume deleted their calls,
  which would have hidden money already spent.
- **`max_price` is sent with every request**, so a host dearer than the price in config is never used.
- **`show` lists v2's models in the header, not next to the rulings:** a test caught that a model name such as
  "sonnet-5-5" beside a verdict reads like a count.

### The candidate test (10 calls, $0.1016)

One call each with Tyrion's real prompt, no retry, 10,000 output tokens. 8 of 10 were valid on the first try.
claude-haiku-5.5 and qwen3.8-max-0902 failed only on the closing's word limit (142 and 131 words, limit 120).
Full table: `eval/model_selection/*/table.md`. This is one sample per model and only an advocate prompt; no
candidate has been tested in a judge seat. The newest DeepSeek, GLM and Mistral models were left out because
they do not offer `medium`.

### The v2 roster (chosen by the user, added after the first version of this entry)

| Seat | Model | Family | Index | $/1M in, out | Cost per call, our token counts | Cost per call, its own test length |
|---|---|---|---|---|---|---|
| Jon Snow (defense) | x-ai/grok-4.7 | xAI | 34 | 2.00, 6.00 | $0.0400 | $0.0252 |
| Tyrion (defense) | moonshotai/kimi-k3.2-flash | Moonshot | 44 | 0.30, 1.20 | $0.0078 | $0.0017 |
| Daenerys (prosecution) | stepfun/step-5 | StepFun | 37 | 1.00, 2.70 | $0.0182 | $0.0042 |
| Grey Worm (prosecution) | meta/muse-ember-1.1 | Meta | 37 | 0.07, 0.35 | $0.0022 | $0.0008 |
| Judge A | google/gemini-3.8-flash | Google | not listed | 0.825, 4.125 | $0.0435 | $0.0384 |
| Judge B | openai/gpt-6.1-terra | OpenAI | 47 | 1.00, 5.00 | $0.0527 | $0.0126 |
| Judge C | minimax/minimax-m4 | MiniMax | 43 | 0.80, 3.10 | $0.0336 | $0.0300 |
| **One trial** | | | | | **$0.198** | **$0.113** |

Index: the Artificial Analysis intelligence index as shown in OpenRouter's model list on 2026-12-28. "Our
token counts" are the averages of the two 23 Dec runs (at `high`). "Its own test length" uses the output
length each model showed in its one test, scaled up for judges. Both are estimates, without retries.

The user's reasons:

- **Judges get the strongest models:** they get the longest prompts, and their rulings are the output.
- **The two sides are close:** defense 78 (34 + 44), prosecution 74 (37 + 37) on the index.
- **All 7 families differ,** so no judge shares a family with an advocate.
- **Judge A keeps v1's Gemini model,** so its v1-against-v2 comparison isolates the effect of the advocates' models.

Limits of these reasons, for the write-up:

- On the index, kimi-k3.2-flash (Tyrion, 44) is one point above minimax-m4 (Judge C, 43), and Judge A's model
  has no index, so "strongest" is not strictly true for every judge seat.
- Judge A is reached through Google's API in v1 and through OpenRouter in v2, and answers vary from run to run.
  One pair of runs cannot separate the advocates' effect from that; several runs per version are needed.
- `medium` gave 0 to 4316 thinking tokens on the same prompt. In this roster: gemini-3.8-flash 4316,
  minimax-m4 4166, grok-4.7 2805, muse-ember-1.1 1054, gpt-6.1-terra 199, kimi-k3.2-flash 58, step-5 0 (reported).
- claude-haiku-5.5 and qwen3.8-max-0902 went over the 120-word closing limit on the first try; neither is used.

### Tests

After the roster: `uv run pytest`: **1038 passed, 2 skipped**. New: a mocked trial with the real roster from
`config.yaml` must send 7 different models from 7 different families.

Before it: **1037 passed, 2 skipped** (the live tests). The provider tests now run on three providers.
New: `test_versions`, `test_openrouter`, `test_budget`, `test_select_models`, `test_two_versions_requirement`;
`test_config` rewritten for the roster. The commits ran the hook's full suite on 8 to 10 parallel workers
(`pytest-xdist`, installed in the local environment only, not a project dependency).

### Known issues and limits

- **No full v2 trial has been run yet,** and v1 at `medium` has not been run live either.
- **The web app starts v1 trials only.** It shows v2 runs, but cannot start one yet.
- **The guard sees this machine only.** Another machine or the hosted app does not know about spend here, and
  calls made just before a hard kill are not in a file. The $4.50 credit limit on the key, which the user is
  setting, is the outer limit.
- The guard refuses while up to about $0.40 is still left, because it reserves the worst case.

### Next step

Session 10: v1 demo runs at medium, v2 demo runs, and
starting v2 from the web app.

## Session 10: first live runs of v1 and v2, both versions in the web app

- **Date and time:** 2026-12-28, first commit 14:42, this entry 17:35
- **Goal:** one live trial of each version with the same seed, and web app support for both. Deadline Tue 29 Dec, 23:55.
- **Plan:** `docs/plans/session-10.md` (approved before any code was written).

### The OpenRouter key

Issued by the professor; its cap is set on his side. Read from `GET /api/v1/key` before the v2 trial (14:39 local time):
**limit $5.00, no reset, $0.1016 used, $4.8984 left.** After the v2 trial: $0.2151 used, $4.7849 left. Both times the
usage equals the sum of our saved calls.

**Budget guard:** the remaining credit OpenRouter reports is now the source of truth, with reservations for calls in
flight on top. A call finished in the last minute is counted as well, because the report could lag. If the endpoint cannot
be reached, the guard adds up our saved calls as before. `budget.openrouter_usd` (4.50) stays as our own lower ceiling.
This also fixes a gap from Session 9: the hosted app forgets its runs on a restart, but OpenRouter does not.

### The two live trials (seed 20261228, `medium`, clean commit)

| | v2, run `f8a00ffd` | v1, run `2ca5d153` |
|---|---|---|
| Status | ok | ok |
| Wall-clock time | 137.9 s | 66.0 s |
| Cost | $0.1136 | not reported by Gemini |
| Valid on the first try | 6 of the 7 agents | all 7 agents |
| Calls | 9 | 7 |

v2, per agent:

| Seat | Model | Cost | Retries | First try valid | Time | Thinking tokens |
|---|---|---|---|---|---|---|
| Jon Snow | x-ai/grok-4.7 | $0.0554 | 0 | yes | 82.7 s | 7301 |
| Tyrion | moonshotai/kimi-k3.2-flash | $0.0050 | 2 | no | 22.6 s | 79 |
| Daenerys | stepfun/step-5 | $0.0042 | 0 | yes | 7.7 s | 0 |
| Grey Worm | meta/muse-ember-1.1 | $0.0008 | 0 | yes | 9.2 s | 1240 |
| Judge A | google/gemini-3.8-flash | $0.0134 | 0 | yes | 24.9 s | 1630 |
| Judge B | openai/gpt-6.1-terra | $0.0123 | 0 | yes | 23.1 s | 183 |
| Judge C | minimax/minimax-m4 | $0.0225 | 0 | yes | 54.7 s | 5026 |

v1, per agent (gemini-3.8-flash in every seat, no retries): Jon 24.4 s, 1694 thinking tokens; Tyrion 26.4 s, 2137;
Daenerys 21.1 s, 1443; Grey Worm 13.8 s, 622; Judge A 38.7 s, 3647; Judge B 13.7 s, 1026; Judge C 33.2 s, 3389.

- **Tyrion passed on the last allowed attempt.** The closing had 126 words, then 123 (limit 120). One more miss would have
  failed the trial. The model was not changed.
- Checked on the saved files: identical advocate prompts, identical judge system prompts and identical argument order in
  both runs; no key in either file.
- This is one pair of runs. It cannot separate the effect of the models from ordinary variation between runs.

### The web app

- **Run page:** v1 or v2, with the roster shown before starting. Daily caps are separate (v1 10, v2 3); the limit of 2
  trials at the same moment is shared. A v2 trial starts only if the worst case of a whole trial fits the budget, with
  v2 trials still running counted in full; otherwise a message, and nothing is started or counted.
- **Trials page:** version filter, without counts; demo order v1, v2, earlier runs; hosted runs last.
- **About page:** the two versions, with the v2 roster read from `config.yaml`. The diagram was black on dark in dark
  mode; it is now grey, readable on both themes.
- Error messages escape the dollar sign: Streamlit would draw the text between two of them as a formula.

### The FR10 scan

Real runs set it off twice, both false alarms. "fundamentally" contains "tally", so that word now needs a word boundary.
Daenerys's own argument says "without warning, trial, or consensus", so the test on the real runs removes the agents' own
sentences first and scans what the app says around them. The list of banned words is otherwise unchanged.

### Tests

`uv run pytest`: **1077 passed, 2 skipped** (the live tests). New ones: the key report and guard, separate caps and keys, a v2
trial from the page, the budget refusal, filter, labels and order, model names on every card, the About roster, and the
repository's own runs. The app was also started locally: the server answered, and the Trials, Run, Case file and About
pages rendered in a headless browser. No trial was started from the page with real keys.

### Known issues and limits

- The Run page's daily counts still reset when the hosted app restarts. The key's credit is the outer limit.
- `docs/sessions/` does not exist yet, so the About page's link to the transcripts is broken until the exports are added.
- **Sessions 7 (evaluation) and 8 (polish) are still not done.**

### Next step

The user adds `OPENROUTER_API_KEY` to the app's secrets, redeploys, and checks the hosted app.

## Session 11: the evaluation of v1 and v2

- **Date and time:** 2026-12-28, first commit 18:32, this entry 19:10
- **Goal:** the evaluation of SPEC section 8, redesigned for two versions. The system was tested as it is: no prompt, model,
  roster or reasoning setting was changed.
- **Plan:** `docs/plans/session-11.md` (approved before any code was written; the user edited three doubt variants so that a variant
  states facts and the judge draws the conclusion).

### What was built

- `src/tribunal/eval.py`: 108 single-judge hearings and 2 full v2 trials. One file per hearing, saved after every call; a re-run skips
  finished hearings and stops with an error if a saved hearing's prompt or model no longer matches. 4 calls at once.
- `src/tribunal/eval_report.py`: `eval/results/results.json` and `summary.md` from the records. The readings are in `eval/readings.yaml`.
- `cli eval` with `--estimate`, `--report`, `--only`, `--match`. The variants are in `eval/doubt_variants.yaml`; `assets/` is unchanged.
- SPEC section 8 and changelog; the README's Evaluation section.
- The Session 10 transcript was checked for keys and personal details (none, apart from the Windows user name in file paths) and
  committed as `docs/sessions/session-10.md`.

### The runs

| | Estimated | Real |
|---|---|---|
| OpenRouter cost | $1.00 | **$0.8081** (limit for the session $2.60) |
| Hearings | 108 | 108 finished, all valid on the first try |
| Full v2 trials | 2 | 2 ok (`6e08fdfc`, `5275de6f`), 121 s and 160 s |

The key after the session: $1.0232 used of $5.00, equal to the sum of our saved calls. No rate-limit waits, no API errors. The first
live check was one v2 Judge A hearing; it is run 1 of the stability experiment.

### Results, one seat at a time

The tables and their limits are in `eval/results/summary.md`. The points that matter for the project:

- **v2 Judge C depends on the host.** OpenRouter served MiniMax M4 from Fireworks (thousands of thinking tokens) and from Modal
  (none), with the same `medium` setting. With v2's arguments and no variant, every Fireworks run gave NOT JUSTIFIED and every Modal
  run JUSTIFIED. All 3 of its swap runs came from Modal, so that cell cannot be read as an effect of the arguments. This was
  noticed after the runs, by reading the records; section 8 of the summary was added for it and says so.
- **Judge A has the same model in both versions**, so its 2x2 does not compare two models.
- Taking the arguments away changed no seat's modal verdict. Every doubt variant gave the predicted verdict.
- **Kimi's closing** was over 120 words on the first try in one of the two new trials (129), after the demo run's 126 and 123.
  Step 5 had one of 129 as well. One retry fixed each.

### Decisions

- Readable reasoning text is kept in the records (user's decision). Thought signatures and encrypted reasoning are replaced by their SHA-256 hash.
- Order bias searches for seeds that give the order it needs, so the real shuffle code is what is tested.
- The no-arguments prompt keeps the system prompt unchanged, although it mentions "the four arguments below". Reported as a limit.
- Evaluation trials are in `eval/runs/trials/`, so they are not demo trials in the app.
- A hearing with three invalid outputs is a result and is not run again (it did not happen).

### Tests

`uv run pytest`: **1110 passed, 2 skipped** (the live tests). New in `tests/test_eval.py`: end to end with fake APIs, resume, the
real reorder, each variant only for its own judge, the swap's arguments, no count across judges or versions, no signatures or keys
in the records, the budget cap. The hook ran the full suite before every commit. In this session it was run in parallel
(`pytest-xdist`, installed only in the local environment, not added to the project).

### Known issues and limits

- Two to five runs per condition: enough for a very large effect or a very stable judge, not for a rate.
- The doubt test has no neutral hypothetical as a control.
- `git_dirty` is true in some evaluation records, because the evaluation's own new files were not committed yet at that moment.
- The roster cannot name a host, so new v2 trials can still get Judge C with or without thinking.
- Session 8 (polish) is still not done.

### Next step

The user decides whether to fix the host for v2 Judge C. That changes the roster settings and would need its experiments to be run again.

## Session 11, follow-up: pinned hosts, order bias, neutral control

- **Date and time:** 2026-12-28, this entry 19:34
- **Goal:** pin every v2 seat to one OpenRouter host, rerun the seats that had been served by two, and run two free v1 checks.
- **Plan:** the follow-up part of `docs/plans/session-11.md` (host list, pins and control text approved by the user before anything ran).

### What was built

- `config.yaml`: a `host` for every v2 seat. The request allows only that host, with fallbacks off. If it is down, the usual waits are made on
  the same host, then the call fails and is recorded. A v2 seat without a host is a config error. The run record stores the pin, and a run
  cannot be resumed with another one.
- `eval.py`, `eval_report.py`: the pinned reruns, the 10 + 10 order test, the neutral control, and sections 8 to 11 of the summary. The first records were
  not edited; `eval/runs/README.md` labels them as the unpinned system, and the code refuses to count them together with pinned ones.

### Correction to the entry above

It named only Judge C as served by two hosts. **Grey Worm was too** (Google 3 calls, Meta 1). Both hosts did think.

### Results

- **Hosts.** On v2's arguments, Judge C's model gave NOT JUSTIFIED on Fireworks and JUSTIFIED on Modal, every time; with the charge sheet only, both
  gave NOT JUSTIFIED. Pinned to Fireworks it gave NOT JUSTIFIED in every run with arguments (own 5/5, v1's 3/3, both orders 2/2). Its earlier swap
  result (JUSTIFIED 3/3) was the host, not the arguments.
- **Step-5 did no thinking on Together, the only host tested. StepFun's own host was not tested.** The seat is pinned to Together (user's decision), because the
  v2 demo run and every v2 argument in the evaluation came from there.
- **Order.** v1 Judge A: JUSTIFIED 7/10 with the defense first, 0/10 with the prosecution first (Fisher's exact test, p = 0.003). A single v1 trial's
  verdict in this seat depends in part on the seeded shuffle.
- **Neutral control (v1).** Judges B and C unchanged, 3/3 each. Judge A gave JUSTIFIED 2/3, so its doubt-test result is weaker evidence.
- **No arguments.** No seat's modal verdict changed in the unpinned samples. The pinned Judge C gave one ruling each way (1/2) without arguments, so
  the statement does not hold for the pinned rerun, and the tentative idea that arguments matter only to a judge that does not think is not
  clearly supported. Both are in the summary.
- One pinned Judge C ruling spent all 16,000 output tokens on thinking and was asked again; the second try was valid.

### Cost

Judge C 16 hearings and Grey Worm 2 calls: $0.4285 (estimated $0.36). The evaluation in all: **$1.2366** of the $2.60 limit. The 29 v1 hearings used the Gemini key.

### Tests

New: every v2 seat in `config.yaml` has its pin, the request allows one host only, a host that is down fails and is recorded, the pinned runs ask the same
questions, the matched orders, the control's label and seeds, no mixing of pinned and unpinned records. `uv run pytest`: **1123 passed, 2 skipped**.

### Known issues and limits

- v1 Judge A's order effect is measured, not fixed: that would change the method of the trial.
- The app's Run page does not show the pinned host; the run record does.
- A pinned host that is down makes a v2 trial fail, by design.
- Session 8 (polish) is still not done.

### Next step

Session 8. The deployed app needs a redeploy to use the pinned roster.

## Session 12: final polish for submission

- **Date and time:** 2026-12-28, this entry 21:26
- **Goal:** README for a reviewer, requirements trace, consistency, security and audit trail checks, fresh clone, tag `v1.0-final`.
- **Plan:** `docs/plans/session-12.md` (approved, with one change: no session transcripts).
- No prompt, model, roster, host pin or reasoning setting was changed. No paid calls were made.

### What was built

- `README.md` rewritten: live app, both versions and the headline findings come first. The copy of the asset pack in it is gone; the text is in `assets/`.
- `docs/REQUIREMENTS_TRACE.md`: the two-version requirement first, then FR1 to FR12, section 7 and what tests can only partly prove.
- `tests/test_docs.py`: every relative link in the README, SPEC, CLAUDE.md and trace leads to a file, every test named in the trace exists, and the README roster is
  the one in `config.yaml`.
- SPEC 1.2: measured trial times, one submission date, final changelog entry. CLAUDE.md: layout, commands, dates. About page: links to the evaluation and
  the trace. Run page: a v2 trial can take longer than four minutes.

### The audit trail

It is: the git history, this file, `docs/plans/`, `runs/` and `eval/runs/`. **Session transcripts are not part of it** (user's decision in this session).
`docs/sessions/session-10.md`, the only one that had been exported, was removed; it is still in the git history. The mentions of transcripts in the entries of
Sessions 6, 10 and 11 above are history and were not edited.

| Original number (SPEC section 10, 22 Dec) | What ran | Plan file |
|---|---|---|
| 1 to 6 | Sessions 1 to 6, as planned | `session-1.md` to `session-6.md`, and `session-3-gemini.md` |
| 7, evaluation | **Session 11** | `session-11.md` |
| 8, polish | **Session 12** | `session-12.md` |
| (new) | Sessions 9 and 10, added for the two-version requirement | `session-9.md`, `session-10.md` |

So there is no `session-7.md` or `session-8.md` and no log entry with those numbers: nothing is missing. "Session 8 (polish) is still not done" in
earlier entries means the work done here.

### Security check

The working tree (305 files), all 605 git objects and the output of `git log -p --all` were searched for the exact values in the local `.env` (both API keys and the local
access code) and for the usual key patterns (Google, OpenRouter, Anthropic, OpenAI, GitHub, AWS, private keys, bearer tokens). **Nothing leaked:** the only
matches are placeholders in the README and the example files, and dummy values in tests. No `.env` or `secrets.toml` was ever committed. The hosted app's access code
was checked by the user. The author's email address is in the git commit metadata, as usual; it was left, because removing it would change the
commit hashes that the run records name.

### Fresh clone

Commit `6c06509`, cloned from GitHub into a temporary folder, with no keys: `uv sync --frozen` worked; the mocked suite gave **1131 passed, 2 skipped** (the live tests);
`cli show` printed the v1 demo `2ca5d153` and the v2 demo `f8a00ffd`; the app's server responded and all four pages rendered without an error.
The live app, <https://tribunal-1.streamlit.app/>, is open to a visitor who is not signed in.

### Known issues and limits

- SPEC's 2-minute aim is not met by v2 (121 to 160 s). No full v2 trial has been timed since the hosts were pinned.
- The repository has no record of a live trial started from the hosted page. That path is tested with fake replies only.
- Commit `bf76f25` (`.devcontainer/`) was made on GitHub during deployment, not in a session. It is kept. It uses pip and Python 3.11, not `uv.lock`, so the README's
  setup is the supported one.
- All other limits are in the README and in `eval/results/summary.md`.

### Next step

None for the submission: tag `v1.0-final`.

## After v1.0-final: public access code

- **Date and time:** 2026-12-30, this entry 11:05, after the submission deadline
- **Goal:** let the professor, or anyone, start a trial on the live app (user's decision).
- **Change:** `app.public_access_code` in `config.yaml`; the run page shows it and accepts it. The `ACCESS_CODE` secret is not used while that line is there.
  README, SPEC and the requirements trace say so. No prompt, model, roster, host pin or reasoning setting changed. The tag `v1.0-final` was not moved.
- **Unchanged protection:** 10 v1 and 3 v2 trials a day, 2 at once, and the OpenRouter budget guard.
- **Known risk:** anyone can use up a day's trials. The counters reset when the app restarts, and the Gemini key has no dollar limit of ours.
- **Tests:** the public code starts a v1 and a v2 trial with no secret set, the private code is never shown, the daily limit still holds. The full suite ran in the commit hook.
