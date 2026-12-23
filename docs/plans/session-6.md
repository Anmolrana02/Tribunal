# Session 6 plan: Streamlit app and deployment prep (approved)

Scope: SPEC section 10 session 6; FR9, FR10, SPEC section 7 (secrets, cost protection).

0. Prompt fix: evidence tags only in the evidence fields, never inside text (judges AND advocates);
   labelling in plain words in the text. Tests. Live run `run --seed 20261224`, committed as the
   second demo run.
1. `uv add streamlit`, `.python-version` 3.12, `.streamlit/secrets.toml.example`, `app:` config
   (daily_trial_cap 10, max_concurrent_trials 2, max_wrong_codes 5), app_secrets helper
   (st.secrets first, then .env/env; never shown or logged).
2. Backend: `run_trial(progress=...)` via `graph.stream(stream_mode="tasks")`; run header gets
   `source` (cli/app) and `elapsed_s`. A demo run = any run not made by the hosted app.
3. `app.py` (thin, st.navigation; spike AppTest first) + `src/tribunal/ui/`. Trials page: demo runs
   first, run info, advocates grouped by side with full output, 3 judge cards side by side in fixed
   order A/B/C with the order each saw, header "ruled alone, never merged", failed/partial banners,
   download button. No metric, chart, count, or ordering/colour by verdict (FR10).
4. Run page: access code (compare_digest, fail closed, lock after 5 wrong), one trial at a time per
   session, global daily cap and concurrent cap from config, live 7-agent progress, saved with
   source=app, "temporary, download it" notice.
5. Case file (charge sheet + 7 profiles from assets/) and About (graphviz pipeline, rules, audit
   trail links).
6. Deployment: guard tests (streamlit dependency, no requirements.txt because uv.lock wins on
   Community Cloud, secrets.toml ignored), fresh-clone check with `uv sync --frozen --python 3.12`,
   app.py puts src/ on sys.path, README Deploy section, audit log, push.

Tests: tests/test_app.py with streamlit.testing.v1.AppTest (mocked, no network).
Defaults: as listed in the plan message (both roles for the prompt fix; caps 10/2/5; no requirements.txt).
