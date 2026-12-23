# Session 3 plan: LLM wrapper and the 4 advocates (approved 23 Dec 2026)

Scope: SPEC section 10, session 3 (FR2, FR3, FR4). No judges, no LangGraph.
Commit after each task; run `pytest` before every commit.

## Problems found in the Session 1 config (and decisions)
- `temperature` is rejected by the API (400 on every model since 2026-10-21; a
  non-default value already 400s on claude-sonnet-5-5). **Dropped.** Depth is
  controlled with `effort` (`high`). CLAUDE.md and SPEC.md are updated to match,
  and the audit log notes that the stability experiments measure the model's
  default sampling.
- `max_tokens: 2000` was too small: thinking tokens count against it. Now 16000.
- **Model: `claude-sonnet-5-5` for all runs, including evaluation.**
- **Refusal fallback: left off.** A refusal, `max_tokens` or
  `schema_enforcement_failed` stop fails the attempt and is recorded.

## Tasks
0. Save this plan.
1. Config and docs: add `anthropic`; `config.yaml` (no temperature, `effort`,
   `max_tokens: 16000`); `.env.example` uses `ANTHROPIC_API_KEY`; `.env` loaded with
   python-dotenv; clear error if provider or model is missing. CLAUDE.md tech-stack
   line and a changelog entry at the bottom of SPEC.md.
2. `prompts.py`: `build_advocate_prompt(slug_or_name)` returns the system part
   (own profile verbatim, R1-R5, evidence tags, rule that predictions and "what ifs"
   are labelled, advocate output format, a line that events after the killing are
   background only, and framing that the agent argues the role as the profile
   describes without claiming to be the real character speaking outside the
   exercise) and the user part (the charge sheet). Isolation tests in
   `tests/test_isolation.py` (FR2).
3. `llm.py`: thin wrapper, structured output with the Session 2 schema, `CallRecord`
   (exact prompt, raw response, parsed output, validation errors, attempt, tokens
   in/out, latency, model, UTC timestamp, request id). The API call sits behind one
   injectable function so tests use a fake.
4. Retry loop (FR4): the Session 2 error message goes back as a new user turn, up to
   `max_validation_retries` (default 2). A refusal or `max_tokens` stop counts as a
   failed attempt. Then `AdvocateFailed` carries all CallRecords.
5. `agents.py`: `run_advocate(slug, client)` and `run_advocates(client)`, plain
   sequential functions. `tests/test_advocates.py` with the five agreed cases, using
   the Session 2 fixtures as mock replies; `@pytest.mark.live` tests skipped by default.
6. `scripts/smoke_advocates.py`: runs the 4 advocates for real and saves outputs and
   all CallRecords to `runs/smoke/session3_<timestamp>.json`, printing total tokens
   and retries. Run once; record tokens and retries in the audit log. Push.
