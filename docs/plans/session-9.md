# Session 9 plan: two versions, OpenRouter, budget guard, v2 candidates (approved 2026-12-28)

Requirement (professor): build the Tribunal in 2 versions, same repo and same deployed app.
v1: one LLM plays all 7 participants. v2: 7 different LLMs. Everything else is the same.
Deadline: Tue 29 Dec 2026, 23:55.

1. **Asset pack and requirement.** Verify by extracted text (paragraphs and tables) that the only
   change is the "Two versions" paragraph; copy over `docs/asset_pack.docx`; wording tests pass;
   quote the paragraph verbatim in SPEC.md and CLAUDE.md; test that it is in no agent prompt.
2. **Roster.** `versions.v1` and `versions.v2` in `config.yaml`; each graph node builds its client
   from its own entry. `cli run --version v1|v2` (default v1); resume refuses another version or
   roster. The run record stores version, roster and each agent's provider and model. Model names
   are compared without vendor prefix or `:suffix`. Tests: identical prompts; v2 with a shared
   model rejected; v1 with more than one model rejected; same reasoning setting in both.
3. **OpenRouter provider** (Chat Completions over httpx): strict JSON schema with
   `require_parameters`; `reasoning.effort`; `reasoning_details` replayed unchanged on retries;
   length / content_filter / refusal / 403 content policy = failed attempt; 408, 429, 5xx (also
   inside a 200 body) = backoff with Retry-After; bad key, no credits, bad request = stop.
   `usage.cost` in every CallRecord. Never a fallback to another model.
4. **Budget guard.** `budget.openrouter_usd` 4.50. Before each call: spend recorded in runs/ and
   eval/ + settled but unsaved calls + in-flight reservations + this call's estimate must fit.
   Estimate = (prompt bytes / 2 x input price + max tokens x output price) x 1.25; pinned prices are
   sent as `max_price`. Unknown cost (timeout) counts as the full estimate. `cli spend`.
5. **Candidates.** About 10 models, different families, one small call each (under $0.50 in total,
   saved in `eval/model_selection/`). Table: model, family, prices, valid on first try, latency,
   cost, plus estimated cost per advocate call, per judge call and per full trial from our real
   token counts. Propose a 7-model roster and stop for approval before writing it to config.yaml.
6. **Close.** Audit log, push, `cli spend`.

## Decisions from the approval

- Model, provider and thinking overrides from the environment and secrets are removed.
- Old demo runs stay byte-for-byte unchanged, are read as v1, and are labelled
  "earlier v1 run, thinking high" in `cli list`, `cli show` and the app.
- **v1 and v2 both use `medium`** (Gemini `thinking_level`, OpenRouter `reasoning.effort`), set once
  for both. "medium" is a setting name and may not mean identical thinking across models.
  New v1 demo runs at medium come in Session 10.
- The user sets a $4.50 credit limit on the OpenRouter key.

Not in this session: a full v2 trial, starting v2 from the web app, Sessions 7 and 8.
