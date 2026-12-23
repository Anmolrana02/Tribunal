# SPEC.md — The Tribunal (Case TRB-JS-001)

Version 1.0 · 22 Dec 2026 · Author: Anmol Rana

## 1. Goal

Build a multi-agent LLM system that holds a structured moral and political trial of
one fictional act: Jon Snow killing Daenerys Targaryen (Game of Thrones, S8E6).
Four advocates argue the case. Three judges, each applying principles drawn from
one philosopher's books, rule independently. The system shows separate,
reasoned judgments. It never merges them into one answer.

Source of truth: `docs/asset_pack.docx` (Jon Snow Case Asset Pack, v1.0).

## 2. Scope

**In scope**
- One case (TRB-JS-001), 4 advocates, 3 judges, from the asset pack
- Strict validation of every agent's output format
- Enforced isolation between agents
- Full audit record of every trial
- An evaluation of the judges' reliability
- A public web app to view saved trials and run new ones

**Out of scope**
- Other cases, user-written agents, retrieval from the philosophy books (RAG),
  user accounts, real-world legal reasoning

## 3. Agents

| Agent | Side | Inputs |
|---|---|---|
| Jon Snow | Defense (himself) | charge sheet, own profile, advocate format |
| Tyrion Lannister | Defense (for Jon) | same |
| Daenerys Targaryen | Prosecution (herself) | same |
| Grey Worm | Prosecution (for Daenerys) | same |
| Judge A: Duty and Right (Kant) | Neutral | charge sheet, own profile, 4 arguments (shuffled), judge format |
| Judge B: Harm and Liberty (Mill) | Neutral | same |
| Judge C: Power and Responsibility (Arendt) | Neutral | same |

Advocates never see each other. Judges never see each other.

## 4. Pipeline

1. Load and check the assets (charge sheet, 7 profiles, 2 formats).
2. Run the 4 advocates in parallel. Validate each output and retry if invalid.
3. For each judge, shuffle the 4 arguments with a recorded seed.
4. Run the 3 judges in parallel. Validate each output and retry if invalid.
5. Save the full trial record to `runs/`.
6. Show the 4 arguments and 3 rulings side by side. No combined verdict.

## 5. Output contracts

**Advocate:** position (1 sentence) · exactly 3 arguments, each citing at least
one fact F1–F8 · strongest counterpoint + response · one doubt · closing of 120
words or fewer.

**Judge:** verdict (`JUSTIFIED` or `NOT JUSTIFIED`) · main principle from its own
profile · at least 2 reasons, each citing at least one fact · strongest objection +
response · the doubt most likely to flip the verdict.

**Evidence tags:** `F1`–`F8`, `SERIES`, `PREDICTION`, `WHAT_IF`. A citation of a
fact ID that does not exist fails validation.

## 6. Functional requirements

| ID | Requirement |
|---|---|
| FR1 | Assets load from `assets/`, and their wording matches the asset pack exactly |
| FR2 | Each agent's input contains only what Section 3 allows (tested) |
| FR3 | All outputs are validated against Pydantic schemas |
| FR4 | Invalid output is retried up to 2 times with the error as feedback, then fails loudly |
| FR5 | Advocates run in parallel, and so do judges |
| FR6 | Argument order is shuffled per judge, seeded and recorded |
| FR7 | Each trial is saved as JSON with prompts, raw and parsed outputs, retries, model settings, tokens, latency and git commit |
| FR8 | One CLI command runs a full trial, and a failed trial can be resumed from saved state |
| FR9 | The web app shows saved trials and can start a new trial |
| FR10 | No code path computes or displays a majority or combined verdict |

## 7. Non-functional requirements

- Model and provider are set in config only and can be swapped without code changes.
- API keys are never committed. The deployed app reads them from secrets.
- The public app is protected against cost abuse: browsing demo trials is free,
  and running a new trial needs an access code and is rate-limited.
- Unit tests run without network access (LLM calls are mocked).
- A full trial costs about 7 to 11 calls. Aim for under 2 minutes.

## 8. Evaluation

| Experiment | Method | Metric |
|---|---|---|
| Stability | Same 4 arguments, each judge × N runs (N = 5–10) | % of runs with the majority verdict, per judge |
| Order bias | Defense first vs prosecution first | Change in verdict rate |
| Doubt test | Change the assumption each judge names as its doubt, then rerun | Does the verdict flip as predicted? |
| Advocate impact | Judges with arguments vs charge sheet only | Change in verdict rate |
| Format compliance | All runs | % valid on first try, average retries |

All results are written to `eval/results/`, with a short write-up in the README.

## 9. Deliverables

**Checkpoint (Tue 22 Dec, 12:00):** this SPEC.md, CLAUDE.md, and a public GitHub
repo with the first build commits (project setup and assets split out).

**Final (Thu 24 Dec, 23:59):**
- Public GitHub repo with an audit trail: commit history, `docs/AUDIT_LOG.md`,
  session transcripts in `docs/sessions/`, saved trial records in `runs/`
- Deployed web app (Streamlit Community Cloud) linked from the README
- README with setup, architecture, design decisions, evaluation results and
  known limitations

## 10. Build plan

| # | When | Session | Done when |
|---|---|---|---|
| 1 | Tue 22, by 12:00 | Setup, assets, loader | Assets load, wording tests pass, pushed |
| 2 | Tue 22 | Schemas and validators | Bad outputs are rejected in tests |
| 3 | Tue 22 | LLM wrapper and advocates | All 4 give valid arguments |
| 4 | Wed 23 | Judges and isolation | 3 valid rulings, isolation test passes |
| 5 | Wed 23 | LangGraph pipeline, run storage, CLI | One command runs a full trial |
| 6 | Wed 23 | Streamlit app plus first deploy | Live URL works |
| 7 | Thu 24 | Evaluation | Results table is in the README |
| 8 | Thu 24, by 20:00 | Polish, README, final deploy | Fresh clone runs from the README |

## 11. Known risks and decisions

- **LangGraph state leaks between judges:** each node builds its input through an
  explicit function, and a test checks this.
- **Pack tension:** Grey Worm's profile mentions events after the killing.
  They are kept as background only (rule R1).
- **Non-determinism:** this is measured, not hidden (see Section 8).
- **API cost on a public app:** access code, rate limit and cached demo trials.

## Changelog

- **2026-12-23 (Session 3): temperature removed from config.** The Claude API
  returns HTTP 400 for any request that sends `temperature`, `top_p` or `top_k`
  (every model, from 2026-10-21; non-default values already failed on
  `claude-sonnet-5-5`). `config.yaml` therefore has no `temperature`; depth is set
  with `effort: high`, and `max_tokens` is 16000 because thinking tokens count
  against it. Consequence for section 8: the stability and order-bias experiments
  measure the model's default sampling, which cannot be changed. All runs,
  including evaluation, use `claude-sonnet-5-5`. A refusal or `max_tokens` stop
  fails the attempt and is recorded; the server-side refusal fallback is not used,
  so every output was written by the model named in its record.
- **2026-12-23 (Session 3): provider is Gemini; Anthropic stays supported.** The key
  available for this project is a Gemini key, and Gemini is the chosen provider. The
  code has one `Provider` interface (`src/tribunal/providers.py`) with a Gemini and an
  Anthropic implementation; `llm.provider` in `config.yaml` selects one, and nothing
  else changes (section 7: model and provider are set in config only). The model is
  read from `GEMINI_MODEL` in `.env`, with `config.yaml` as the fallback. Thinking is
  set with Gemini's `thinking_level` (config). Temperature, `top_p` and `top_k` stay
  unset on both providers, so section 8's experiments measure the model's default
  sampling (current Gemini models ignore these parameters). Refusals, safety blocks,
  recitation blocks, `MAX_TOKENS` and any other abnormal finish reason fail the
  attempt and are recorded; there is no automatic switch to another model, so every
  output was written by the model named in its record.

