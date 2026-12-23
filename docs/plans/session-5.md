# Session 5 plan: LangGraph pipeline, run storage, CLI (approved)

Scope: SPEC section 10 session 5; FR2, FR5, FR6, FR7, FR8, FR10.

0. Pre-commit hook `.githooks/pre-commit` runs `uv run pytest -q`; `scripts/install_hooks.py`
   sets `core.hooksPath`; README setup step. After this, rely on the hook, never `--no-verify`.
1. Thread safety: one LLMClient per node (client factory); lock around lazy API-function creation; test.
2. Rate limits: backoff on 429/408/5xx/529/connection errors, separate from validation retries;
   SDK-internal retries turned off so ours are visible; recorded in CallRecord
   (`rate_limit_retries`, `rate_limit_events`); config `retries.max_rate_limit_retries`,
   `backoff_base_s`, `backoff_max_s`; injectable sleep for tests.
3. `graph.py`: StateGraph, 4 advocate nodes in parallel -> join -> 3 judge nodes in parallel ->
   join -> END. Nodes built by factories; state read only through explicit input functions;
   each agent writes its own key; failures are written into the agent's own key (not raised).
   Advocate failure -> judges do not run, status "failed". Judge failure -> others saved, "partial".
4. `storage.py`: runs/<UTC timestamp>_<run_id>.json, saved atomically after every node, with
   prompts, raw/parsed outputs, errors, retries, rate-limit retries, tokens, latency, argument
   order per judge, git commit, settings, seed, status. Never writes API keys.
5. Resume: `--resume RUN_ID` reuses valid saved outputs; a judge's ruling is reused only if its
   freshly built prompt hash equals the saved one; stored seed is used (a different --seed errors).
6. `cli.py`: run [--seed N] [--resume RUN_ID], list, show RUN_ID (no count, majority or summary).
7. Tests (mocked): end to end, parallelism, judge isolation in the graph, advocate failure,
   judge failure, resume, run file fields/no keys/loads back, CLI show has no tally,
   thread safety, rate limits, hook.
8. Live run: `run --seed 20261223`; report wall-clock, tokens per agent, retries; commit the
   run file in runs/ as the first demo run.

Defaults: hook runs `uv run pytest -q`; demo runs in runs/ (not runs/smoke/); thinking levels
stay `high`; `run` always makes a new run id.
