# Session 12 plan: final polish for submission (approved 2026-12-28, transcripts removed at approval)

No prompt, model, roster, host pin or reasoning setting changes. No paid calls.

1. **Session transcripts are dropped** (user's decision at approval): remove `docs/sessions/` and every pointer to it in the README,
   CLAUDE.md, SPEC.md, the About page and the tests. The audit trail is the git history, `docs/AUDIT_LOG.md`, `docs/plans/`, `runs/`
   and `eval/runs/`.
2. **README** for a reviewer with 10 minutes. First screen: live app, both versions and how to try each, headline findings. Then how
   it works, decisions with a reason, evaluation with counts and limits, known limitations, setup, deploy, audit trail.
3. **`docs/REQUIREMENTS_TRACE.md`**: the two-version requirement first, then FR1 to FR12 and SPEC section 7, each with its code, its
   tests and an honest status. A test checks that every named test and every linked file exists.
4. **Consistency**: SPEC.md, CLAUDE.md and the app's text match the final system; speed as measured; final SPEC changelog entry.
5. **Security**: scan the tree and the whole git history for keys, the access code and secrets. Stop if anything leaked.
6. **Audit trail check**: which plans exist for sessions 1 to 12, and how the original session numbers map to what ran.
7. **Fresh clone** of the pushed repository: `uv sync --frozen`, the full mocked suite, `cli show` on a v1 and a v2 demo run, the app
   with every page.
8. Audit log entry, push, tag `v1.0-final`, push the tag.
