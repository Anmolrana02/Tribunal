# SPEC.md — The Tribunal (Case TRB-JS-001)

Version 1.2 (final) · 28 Dec 2026 (1.1: 28 Dec 2026, 1.0: 22 Dec 2026) · Author: Anmol Rana

## 1. Goal

Build a multi-agent LLM system that holds a structured moral and political trial of
one fictional act: Jon Snow killing Daenerys Targaryen (Game of Thrones, S8E6).
Four advocates argue the case. Three judges, each applying principles drawn from
one philosopher's books, rule independently. The system shows separate,
reasoned judgments. It never merges them into one answer.

Source of truth: `docs/asset_pack.docx` (Jon Snow Case Asset Pack).

### Two versions (added 28 Dec 2026)

The professor's updated asset pack, "How to use this pack", says:

> **Two versions** Build the Tribunal in 2 versions. In version 1, the same LLM plays all 7 participants: the 4 advocates and the 3 judges. In version 2, each of the 7 participants is played by a different LLM, so you use 7 LLMs. Everything else is the same in both versions: the charge sheet, the profiles, the sequence and the output formats.

| | Version 1 (`v1`) | Version 2 (`v2`) |
|---|---|---|
| Models | one LLM plays all 7 participants | 7 different LLMs, one per participant |
| Charge sheet, profiles, sequence, output formats | the same | the same |
| Reasoning setting | the same (`medium`) | the same (`medium`) |

Both versions live in this repository and in the same deployed app. The paragraph above is an
instruction to the builders: it is never put into an agent prompt.
Deadline for both versions: **Tue 29 Dec 2026, 23:55**.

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
| FR9 | The web app shows saved trials (filtered by version, with the model on every card) and can start a new v1 or v2 trial |
| FR10 | No code path computes or displays a majority or combined verdict |
| FR11 | A trial runs as v1 (one model for all 7 roles) or v2 (7 different models). Both get identical prompts and the same reasoning setting, and the run record stores the version and every agent's provider and model |
| FR12 | OpenRouter spending is limited by our own budget and by the credit OpenRouter reports for the key, both checked before every call, and every call's cost is recorded |

## 7. Non-functional requirements

- Model and provider are set in config only and can be swapped without code changes.
- API keys are never committed. The deployed app reads them from secrets.
- The public app is protected against cost abuse: browsing demo trials is free,
  and new trials are rate-limited, with a budget check for v2. The access code is public since 30 Dec 2026, so that
  reviewers can run a trial.
- Unit tests run without network access (LLM calls are mocked).
- A full trial makes 7 calls, plus up to 2 retries per agent if an output is invalid. The aim was under 2 minutes. Measured: v1 66 s
  (1 run), which meets it; v2 121, 138 and 160 s (3 runs), which does not do so reliably. All three v2 trials ran before the hosts were
  pinned. Judge C calls on its pinned host averaged 54 s or more in the evaluation, so a v2 trial can take longer.

## 8. Evaluation

The system is tested as it is, with the prompts, rosters and settings of a trial (`src/tribunal/eval.py`, `cli eval`).
Fixed inputs: v1 arguments from demo run `2ca5d153`, v2 arguments from demo run `f8a00ffd`. Every count belongs to
one judge seat, one version and one condition.

| # | Experiment | Method | Runs per judge seat | Metric |
|---|---|---|---|---|
| 1 | Stability | Own version's arguments, a different seed each run | v1 5, v2 5 | Modal verdict and its count |
| 2 | Argument swap | The other version's arguments; with 1, a 2x2 per seat (judge model x arguments) | v1 3, v2 3 | Verdict counts per cell |
| 3 | Order bias | Both defense arguments first vs both prosecution first | v1 3 + 3, v2 2 + 2 | Verdict counts per order |
| 4 | No arguments | Charge sheet only | v1 3, v2 2 | Verdict counts next to experiment 1 |
| 5 | Doubt test | The doubt the judge named in its demo run is made false, in a labelled hypothetical only that judge gets | v1 3, v2 2 | Runs with the predicted verdict |
| 6 | Advocate variation | Two more full v2 trials (seeds 20261229, 20261230) | | Attempts, closing length, facts cited, per advocate |
| 7 | Format compliance | Every evaluation call | | First-try valid, retries, failures, per model |

Follow-ups after the hosts were pinned: experiments 1 to 5 again for v2 Judge C, two calls for Grey Worm, order bias for v1 Judge A with
10 + 10 runs, and a neutral control for the v1 doubt test.

Tokens, OpenRouter cost and latency are recorded per experiment. Records are in `eval/runs/`, results in
`eval/results/results.json` and `eval/results/summary.md`, linked from the README.

## 9. Deliverables

**Checkpoint (Tue 22 Dec, 12:00):** this SPEC.md, CLAUDE.md, and a public GitHub
repo with the first build commits (project setup and assets split out).

**Submission (Tue 29 Dec, 23:55; first set for Thu 24 Dec, before the two versions were required):**
- v1 and v2 in the same repository and the same deployed app
- Public GitHub repo with an audit trail: commit history, `docs/AUDIT_LOG.md`, the approved plans in `docs/plans/`,
  saved trial records in `runs/` and evaluation records in `eval/runs/`
- Deployed web app (Streamlit Community Cloud) linked from the README: <https://tribunal-1.streamlit.app/>
- `docs/REQUIREMENTS_TRACE.md`: every requirement with its code, its tests and its status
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
| 7 | planned for Thu 24 | Evaluation | Ran as session 11, after the two versions were required |
| 8 | planned for Thu 24 | Polish, README, final deploy | Ran as session 12 |
| 9 | Mon 28 | Two versions: roster, OpenRouter, budget guard, v2 candidates | v1 and v2 differ only in models (tested); the user picks the v2 roster |
| 10 | Mon 28 | First live runs of v1 and v2, both versions in the web app | A demo run of each version is saved; the app starts and shows both |
| 11 | Mon 28 | Evaluation of both versions (planned as session 7), then pinned hosts | `eval/results/summary.md` is linked from the README |
| 12 | Mon 28 | Final polish (planned as session 8) | README and requirements trace done; a fresh clone passes the suite and starts the app; tag `v1.0-final` |

## 11. Known risks and decisions

- **LangGraph state leaks between judges:** each node builds its input through an
  explicit function, and a test checks this.
- **Pack tension:** Grey Worm's profile mentions events after the killing.
  They are kept as background only (rule R1).
- **Non-determinism:** this is measured, not hidden (see Section 8).
- **One model, several hosts:** the same model name behaved differently on two hosts, so every v2 seat is pinned to one, without
  fallback. A host that is down makes the trial fail, and the failure is saved.
- **API cost on a public app:** daily limits, budget guard and cached demo trials. The access code is public, so it does not limit who can run a trial.

## Changelog

- **2026-12-30 (after `v1.0-final`): the access code is public.** The run page shows it (`app.public_access_code` in `config.yaml`), so that a reviewer can
  start a trial. The daily limits, the concurrency limit and the budget guard are unchanged. Nothing in a trial changed.

- **2026-12-28 (Session 12): final version, 1.2.** No change to prompts, models, roster, host pins or reasoning settings. The final system:
  two versions, v1 on Gemini directly and v2 on OpenRouter with one pinned host per seat, `medium` for both. Section 7 gives the
  measured trial times next to the 2-minute aim, which v2 does not meet reliably. Section 9 has one submission date and the
  audit trail as it is: git history, `docs/AUDIT_LOG.md`, `docs/plans/`, `runs/`, `eval/runs/`. Section 10 maps the planned
  sessions 7 and 8 to the sessions that did the work, 11 and 12. New: `docs/REQUIREMENTS_TRACE.md`. Entries below are history: they
  describe the system on their date (the Claude model and the `high` setting of 23 Dec are no longer used).
- **2026-12-28 (Session 11): every v2 seat has one pinned host.** `versions.v2.agents.<role>.host` in `config.yaml` names the one
  OpenRouter host that may serve the model, without fallback: if it is down, the usual waits are made on the same host, then the call
  fails and is recorded. Reason: the evaluation found that one model with one setting was served by two hosts, one thinking and
  one not, with opposite verdicts on v2's arguments. Each seat is pinned to a host that honoured the reasoning setting, except Daenerys: step-5
  did no thinking on Together, the only host tested, and stays there because every evaluated v2 argument came from it. The run
  record stores the pin. Runs saved earlier, the v2 demo run included, are the unpinned system. Section 8 gains: the reruns of the seats that had
  two hosts, 10 + 10 order-bias runs for v1 Judge A, and a neutral control for the doubt test (v1).

- **2026-12-28 (Session 11): section 8 redesigned for two versions.** Each judge seat is measured separately in v1 and in v2, and
  verdicts are never added up across seats or versions. New: the argument swap, which separates the effect of the judge's model from
  the effect of the arguments, and two extra v2 trials. The metric is now the **modal verdict** of one judge's repeated runs, with
  counts instead of percentages because the samples are small (2 to 5 runs per condition). The doubt test adds a labelled hypothetical to one judge's
  prompt; `assets/` is not changed. The v1 and v2 variants of a seat differ, so that test is within-version only. Evaluation
  records replace thought signatures and encrypted reasoning by their SHA-256 hash.
- **2026-12-28 (Session 10): the budget guard asks OpenRouter.** Before a call it uses the key's
  usage and remaining credit from `GET /api/v1/key` as the source of truth, with reservations for
  calls in flight. If the endpoint cannot be reached it adds up our saved calls, as before.
  `budget.openrouter_usd` (4.50) stays as our own lower ceiling.
- **2026-12-28 (Session 10): the web app starts both versions.** v2 has its own daily cap
  (`app.daily_trial_cap_v2`, 3) and starts only if a whole trial's worst case fits the budget.
- **2026-12-28 (Session 9): two versions required.** The professor published an updated asset
  pack (SHA-256 `d3e4d486cb9e06a751cda38d5153975ec6bbb15522809c1d8783901e3bb3d916`, replacing
  `ff1af5391fb35dd5c4d53f330e1485a8aa0fc34d9c0fbc2f9863e8835c5c6ab4`). The only change is the "Two
  versions" paragraph quoted in section 1; the charge sheet, profiles and formats are unchanged.
  New: section 1 "Two versions", FR11, FR12. Deadline Tue 29 Dec 2026, 23:55.
- **2026-12-28 (Session 9): a roster replaces the single model setting.** `config.yaml` has
  `versions.v1` (one provider and model for all 7 roles: Gemini, `gemini-3.8-flash`) and
  `versions.v2` (one model per role through OpenRouter, all different). It is the only place that
  chooses a model: `GEMINI_MODEL`, `TRIBUNAL_PROVIDER` and the other environment overrides from
  Session 3 are removed, so a leftover variable or app secret cannot change a version.
- **2026-12-28 (Session 9): both versions use the `medium` reasoning setting.** It is set once
  (`versions.reasoning`) and sent as `thinking_level` to Gemini and `reasoning.effort` to
  OpenRouter, so the versions differ only in their models. **"medium" is the name of a setting: it
  may not mean identical thinking across models**, and a difference between v1 and v2 can partly
  come from that. The runs of 23 Dec used `high`; they stay unchanged, are read as v1 and are
  labelled "earlier v1 run, thinking high". They are not the v1 runs to compare with v2.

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

