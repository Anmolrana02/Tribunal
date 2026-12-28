# CLAUDE.md — The Tribunal (Case TRB-JS-001)

Context file for Claude Code and any other coding agent working on this repo.
Read this fully at the start of every session. (AGENTS.md points other agents here.)
The full specification is in `SPEC.md`. The source of truth for all case content
is `docs/asset_pack.docx`.

## What we are building

A multi-agent LLM system that tries one fictional case: was Jon Snow justified in
killing Daenerys Targaryen (Game of Thrones, S8E6)?

- 4 advocates argue: Jon Snow and Tyrion Lannister (defense), Daenerys Targaryen
  and Grey Worm (prosecution).
- 3 judges each rule separately: Judge A (Duty and Right, based on Kant),
  Judge B (Harm and Liberty, based on Mill), Judge C (Power and Responsibility,
  based on Arendt).
- Output: 4 arguments and 3 separate rulings, shown side by side, with a full
  audit record of every run.

**Two versions are required** (same repo, same deployed app). The professor's asset pack says:

> **Two versions** Build the Tribunal in 2 versions. In version 1, the same LLM plays all 7 participants: the 4 advocates and the 3 judges. In version 2, each of the 7 participants is played by a different LLM, so you use 7 LLMs. Everything else is the same in both versions: the charge sheet, the profiles, the sequence and the output formats.

- `v1`: one model for all 7 roles. `v2`: 7 different models. Same prompts, same reasoning setting.
- This paragraph is an instruction to us. Never put it into an agent prompt.

Pipeline for one trial (7 LLM calls, plus retries):

```
charge sheet ─┬─> Jon ───────┐
              ├─> Tyrion ────┤
              ├─> Daenerys ──┼─> 4 validated arguments ─┬─> Judge A ─> ruling
              └─> Grey Worm ─┘                          ├─> Judge B ─> ruling
                                                        └─> Judge C ─> ruling
```

## Non-negotiable rules (never break these)

1. **Advocates are isolated.** Each advocate gets only the charge sheet and its
   own profile. An advocate never sees another advocate's argument.
2. **Judges are isolated.** Each judge gets only: the charge sheet, its own
   profile, all 4 arguments, and the verdict format. A judge never sees another
   judge's ruling, profile or reasoning. Enforce this in code with explicit
   input functions per node. Never pass the whole shared state to a node.
3. **Verdicts are never merged.** No majority, no "2–1", no tally, no overall
   verdict, no summary that combines the rulings. Not in code, the UI, the
   README, or logs.
4. **Only two verdicts exist:** `JUSTIFIED` or `NOT JUSTIFIED`. Anything else
   is invalid output and must be retried.
5. **No invented facts.** Agents may cite only agreed facts (F1–F8) and events
   from the HBO series up to S8E6. Predictions and "what ifs" must be labelled
   as such. Never put content from the novels, actor/writer interviews, fan
   theories or modern criminal law into prompts.
6. **Judge by what Jon knew at the moment** (rule R1). Nothing that happened
   after the killing counts as evidence. Grey Worm arresting Jon is background
   in his profile only, never evidence.
7. **Judges do not impersonate thinkers.** Prompts say the judge applies
   principles drawn from the books. The judge must not claim to be, or speak
   for, Kant, Mill or Arendt.
8. **Asset wording is exact.** Text in `assets/` must match the asset pack word
   for word. Do not paraphrase, "improve" or shorten it. Only add IDs and
   structure.

## Case content IDs

- Agreed facts: **F1–F8** (charge sheet, "Agreed factual record", in order)
- Open questions: **Q1–Q6** (urgency, necessity, authority, motive,
  proportion, responsibility)
- Evidence rules: **R1–R5** ("Rules for using evidence", in order)
- Evidence tags used in agent output:
  - `F1`…`F8` for an agreed fact
  - `SERIES` for an event in the show that is not in the agreed facts
  - `PREDICTION` for a guess about the future
  - `WHAT_IF` for an alternative Jon could have tried
- Each of an advocate's 3 argument points must cite at least one F-ID.
- Each of a judge's reasons must cite at least one F-ID.

## Required output formats (validated with Pydantic)

**Advocate** (`AdvocateOutput`)
1. `position`: one sentence, justified or not and why
2. `arguments`: exactly 3 points, each with `claim` and `evidence` (list of tags)
3. `strongest_counterpoint`: `statement` + `response`
4. `doubt`: one unclear fact or "what if" that could change the outcome
5. `closing`: 120 words or fewer, no verdict announced as decided

**Judge** (`JudgeOutput`)
1. `verdict`: exactly `JUSTIFIED` or `NOT JUSTIFIED`
2. `main_principle`: a principle from that judge's own profile
3. `reasons`: at least 2, each with `reason` and `evidence`
4. `strongest_objection`: `statement` + `response`
5. `doubt`: the assumption most likely to flip the verdict

Invalid output: retry up to 2 times, sending the validation error back to the
model. After that, fail loudly and save the failure to the run record.

## Tech stack

- Python 3.11+, `uv` for dependencies
- Pydantic v2 for schemas and validation
- LangGraph for orchestration (parallel advocates, then parallel judges)
- LLM provider behind one thin wrapper (`src/tribunal/llm.py`, providers in
  `src/tribunal/providers.py`): Gemini (official `google-genai` SDK), OpenRouter (plain
  HTTP, `httpx`) and Anthropic. **Who plays each role is the roster in `config.yaml`**
  (`versions.v1`, `versions.v2`) and nowhere else: no environment variable or app secret
  can change a provider, model or reasoning setting. Each graph node builds its client
  from its own roster entry. v1 is Gemini, v2 is OpenRouter. Every v2 seat is pinned to one OpenRouter `host`, with no
  fallback: the same model can behave differently on another host. No temperature, `top_p` or `top_k` anywhere: they are
  left at the model default (Anthropic rejects them with HTTP 400, current Gemini
  models ignore them), so experiments measure default sampling. Depth is one shared
  setting, `versions.reasoning: medium`, for both versions (sent as `thinking_level` to
  Gemini, `reasoning.effort` to OpenRouter). It is a setting name and may not mean
  identical thinking across models. See the SPEC.md changelog.
- OpenRouter spending is capped by `budget.openrouter_usd` and by the credit left on the key
  (`GET /api/v1/key`), checked before every call (`src/tribunal/budget.py`). Never bypass the guard. Anything that calls OpenRouter saves
  its CallRecords under `runs/` or `eval/`, or the spend is not counted.
- Structured output (JSON Schema) for every agent call, in each provider's own format
- pytest for tests; LLM calls are mocked in unit tests
- Streamlit for the web app, deployed on Streamlit Community Cloud
- API keys (`GEMINI_API_KEY`, `OPENROUTER_API_KEY`, or `ANTHROPIC_API_KEY`) only in `.env` locally and
  Streamlit secrets in deployment.
  Never commit keys. `.env` is in `.gitignore`.

## Repository layout

```
AGENTS.md  CLAUDE.md  SPEC.md  README.md  config.yaml  pyproject.toml  .env.example
docs/
  asset_pack.docx        original pack, never edited
  AUDIT_LOG.md           one entry per build session
  plans/                 approved plan for each session
  REQUIREMENTS_TRACE.md  every requirement, its code and its tests
assets/
  charge_sheet.md        facts F1–F8, questions Q1–Q6, rules R1–R5
  advocates/{jon_snow,tyrion,daenerys,grey_worm}.md
  judges/{judge_a_kant,judge_b_mill,judge_c_arendt}.md
  formats/{advocate_output,judge_output}.md
src/tribunal/
  config.py  assets.py  pack.py  schemas.py  validators.py  llm.py  providers.py
  budget.py  prompts.py  agents.py  graph.py  storage.py  cli.py  app_secrets.py
  eval.py  eval_report.py  ui/
app_pages/               Streamlit pages
app.py                   Streamlit entry point
runs/                    saved trial records (JSON); demo runs are committed
eval/                    evaluation: runs/ (records, never edited), results/summary.md, the doubt variants
tests/
```

## Audit trail (required for the final submission)

The audit trail is the git history, `docs/AUDIT_LOG.md`, `docs/plans/`, `runs/` and `eval/runs/`.
It covers the build and the trials. Keep both parts up to date.

**Build audit trail**
- One git commit per completed task, with a clear message
  (e.g. `feat(schemas): validate judge verdict enum`). No giant commits.
- At the end of every session, append an entry to `docs/AUDIT_LOG.md`:
  date and time, session goal, what was built, decisions made and why,
  tests run and results, known issues, next step.
- Before building, save the approved plan to `docs/plans/session-N.md`.

**Trial audit trail.** Every trial run is saved to `runs/<timestamp>_<run_id>.json` with:
run id, timestamp, git commit hash, model and parameters, the exact prompt sent
to each agent, raw model output, parsed output, validation errors and retries,
token usage and latency per call, and the order in which arguments were shown to
each judge.

## Working rules for coding agents

- Start each session by reading `CLAUDE.md`, `SPEC.md` and the last entry
  of `docs/AUDIT_LOG.md`.
- Propose a plan (in Claude Code: plan mode) and wait for approval before writing code.
- Build only the current session's scope. Note other ideas in the audit log.
- Write tests alongside code. Run `pytest` before every commit. Never commit
  failing tests.
- Keep the isolation test (`tests/test_isolation.py`) passing at all times.
- Shuffle the order of the 4 arguments for each judge (seeded, recorded),
  so the defense is not always first.
- Prefer simple, readable code over clever abstractions.
- If the asset pack, SPEC.md and this file conflict, stop and ask the user.

## Commands

```
uv sync                                  # install
uv run pytest                            # tests
uv run python -m tribunal.cli run        # one full trial, saved to runs/ (v1)
uv run python -m tribunal.cli run --version v2   # the same with 7 different models
uv run python -m tribunal.cli spend      # cost per model, and what is left of the budget
uv run python -m tribunal.cli eval --report      # rebuild the evaluation results from the records (no calls)
uv run python -m tribunal.cli eval --estimate    # what is missing and its cost; without a flag, `eval` runs it (paid calls)
uv run streamlit run app.py              # web app
```

## Deadlines

- Checkpoint: Tue 22 Dec 2026, 12:00. SPEC.md, CLAUDE.md, repo with first build turns.
- First final date: Thu 24 Dec 2026, 23:59 (set before the two versions were required).
- **Submission, with both versions (v1 and v2): Tue 29 Dec 2026, 23:55.** Public GitHub repo with audit trail, and deployed web app.