# Session 10 plan: first live runs of both versions, and the app for both (approved 2026-12-28)

Deadline: Tue 29 Dec 2026, 23:55. Strictly this scope; Sessions 7 (evaluation) and 8 (polish) are not in it.

0. **Budget guard on the key's real credit** (added at approval). The OpenRouter key was issued by the
   professor with a cap set on his side. Query `GET /api/v1/key`; the guard uses the remaining credit
   it reports, with our in-flight reservations on top, and falls back to the local spend total if the
   endpoint cannot be reached. `budget.openrouter_usd` 4.50 stays as our own lower ceiling. Mocked tests;
   limit and usage go in the audit log; the key is never printed.
1. **One live v2 trial**, `cli run --version v2 --seed 20261228`. Report status, wall-clock time, cost,
   retries and first-try validity per agent. If any agent fails after its retries: stop and show why. No
   resume, rerun or model change without the user's approval. Commit it as the first v2 demo run.
2. **One live v1 trial at medium** (Gemini key), same seed, same report and stop rule. The seed fixes the
   order of the arguments for each judge, not the models' wording: this is one matched pair, not a measurement.
3. **The app for both versions.**
   - Run page: choose v1 or v2, roster table before starting, access code as before. Daily caps are separate:
     v1 keeps 10, v2 gets 3 (`app.daily_trial_cap_v2`); the limit on trials at the same moment is shared. A v2
     trial starts only if its worst case fits the budget; if not, a message, nothing started, nothing counted.
     The API-key check follows the version. `OPENROUTER_API_KEY` from `st.secrets`, then `.env`.
   - Trials page: filter All / v1 / v2 / Earlier v1 (thinking high), no counts. Demo order: v1 medium, v2,
     earlier runs. Version label on every run, model name on every card.
   - About page: the two versions, the v2 roster (seat, model, family) read from `config.yaml`, what is the
     same in both, and that `medium` may not mean equal thinking.
   - No count, tally or combined verdict anywhere, including across versions (FR10).
4. **Tests** (mocked, AppTest), committed with the code they cover: a v2 trial from the Run page shows 7
   models; filter, labels, order, model names on cards; the budget refusal; separate caps and keys; the FR10
   scan on every page with v1, v2 and earlier runs and the real model names.
5. **Close.** Local app start, README and SPEC, audit log with both trials' numbers, push, `cli spend`,
   checklist for after the redeploy.
