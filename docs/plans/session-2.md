# Session 2 plan: schemas and validators (approved 23 Dec 2026)

Scope: SPEC section 10, session 2. Pydantic schemas and validators for agent
output. No LLM calls, no prompts. Commit after each task; run `pytest` before
every commit; all Session 1 tests must still pass.

## Design decisions
1. **Agent identity.** Each output carries `agent: {slug, name, role}` (advocates
   also `side`). Code sets it, not the model: the JSON Schema sent to the model
   leaves `agent` out. `validate_output(cls, raw, agent)` adds it. Slug must be one
   of the 4 advocate or 3 judge slugs from `assets.py`.
2. **Evidence tags.** `EvidenceTag` is a string: an F-ID from the loaded charge
   sheet (cached, never hard-coded) or `SERIES`, `PREDICTION`, `WHAT_IF`. Exact
   match only (`F9`, `f1`, `F01` rejected). Exported schema lists the enum.
3. **Strictness.** `Verdict` accepts exactly `JUSTIFIED` and `NOT JUSTIFIED`; no
   normalisation of case, whitespace or punctuation. Other text fields are
   stripped, then rejected if empty. Unknown fields are rejected.
4. **Word count.** `len(text.split())`: whitespace-separated tokens. 120 passes,
   121 fails.
5. **One-sentence `position`.** Fails on a newline, or on `.`/`!`/`?` (optionally
   followed by closing quotes or brackets) followed by whitespace and more text.
   Known limit: a mid-sentence abbreviation such as "St. Paul" is rejected.
6. **Citations.** Each advocate argument and judge reason needs at least one real
   F-ID. Every tag is also checked, so `F9` is rejected with a message naming it.
7. **Retry message.** `format_validation_error(exc)` returns a short bullet list
   naming each failing field by path, in plain words, without echoing long input.

## Tasks
0. Save this plan.
1. `schemas.py` (`Verdict`, `EvidenceTag`, `AgentInfo`, `AdvocateOutput`,
   `JudgeOutput`) and the valid fixtures.
2. `validators.py` rules and the invalid fixtures: 2 and 4 arguments, 121-word
   closing, `PARTLY`, `F9`, no F-ID, 1 reason, empty field, missing field, plus
   `Justified.` and lowercase `justified`.
3. Retry-message helper, with tests that it names the failing field.
4. `export_json_schema(model)` and `export_all_schemas()`, with tests.
5. Test that no code combines or counts verdicts across judges (scans
   `src/tribunal` only).
6. `docs/AUDIT_LOG.md` Session 2 entry, push, full pytest output.

## Decided defaults (confirmed)
- No keyword check on `closing` for "verdict announced as decided"; the prompt
  enforces it in Session 3 and the audit log notes it.
- `main_principle` is only checked as non-empty now; checking it against the
  judge's own profile is deferred to Session 4.
- The Session 7 stability metric (majority verdict per judge across runs) is not a
  combination across judges. The rule-3 test scans `src/tribunal` only and will be
  tightened then.
