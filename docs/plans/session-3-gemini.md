# Session 3 amendment: Gemini provider (approved 23 Dec 2026)

Why: the key available for this project is a Gemini key (`GEMINI_API_KEY`,
`GEMINI_MODEL` in `.env`), and the user chose Gemini as the provider. Anthropic stays
supported. Switching provider needs only a config change (SPEC section 7).

## Findings from the docs and the installed SDK (google-genai 3.12.0)
- `response_json_schema` (with `response_mime_type="application/json"`) takes JSON
  Schema, but only: `$id $defs $ref $anchor type format title description enum items
  prefixItems minItems maxItems minimum maximum anyOf oneOf properties
  additionalProperties required propertyOrdering`. Unlike Anthropic, `minItems` and
  `maxItems` ARE supported. A `$ref` node may carry no sibling keywords except `$`ones.
  Our validators still enforce every limit.
- Thinking: Gemini 3 models use `ThinkingConfig(thinking_level=...)`
  (`MINIMAL LOW MEDIUM HIGH XHIGH` in the SDK); thinking tokens count against
  `max_output_tokens`, and `usage_metadata.thoughts_token_count` reports them
  (total = prompt + thoughts + candidates, so candidates excludes thoughts).
- Sampling: Gemini 3.8 Flash ignores `temperature`/`top_p`/`top_k`, and out-of-range
  values return 400 (prompting-strategies page). We leave all three unset.
- Thought signatures: the docs (Interactions API pages) say to resend model turns
  unchanged. For generateContent we replay `candidate.content` exactly as returned.
- Finish reasons: the SDK enum has 24 values (STOP, MAX_TOKENS, SAFETY, RECITATION,
  LANGUAGE, OTHER, BLOCKLIST, PROHIBITED_CONTENT, SPII, MALFORMED_*, MISSING_THOUGHT_SIGNATURE,
  ...). `prompt_feedback.block_reason` is set when the prompt itself is blocked
  (then there are no candidates).
- Caveat: the web pages read describe the newer Interactions API; the generateContent
  specifics above come from the installed SDK's own type docs.

## Tasks
1. Config: `provider: gemini`; per-provider sections; `GEMINI_MODEL` from `.env` beats
   `config.yaml`; hermetic tests; `.env.example`.
2. Provider layer: `providers.py` with `AnthropicProvider` (existing behaviour moved) and
   the `Provider` interface; `llm.py` uses it. All tests green with no behaviour change.
3. `GeminiProvider`: request building, schema allowlist, thinking level, finish-reason
   mapping, usage including thinking tokens, replay of the model turn, API errors.
4. Tests for both providers' fakes (wrapper, retry, isolation, advocates), finish-reason
   mapping over every SDK enum value, provider choice by config.
5. Docs: CLAUDE.md tech stack, SPEC.md changelog, Session 3 audit entry.
6. Live smoke run against Gemini; save `runs/smoke/session3_<timestamp>.json`; record
   tokens, retries and first-try validity; push.
