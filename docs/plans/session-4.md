# Session 4 plan: judges and full isolation tests (approved)

Scope: SPEC section 10 session 4; FR2, FR3, FR4, FR6, FR10. Plain functions, no LangGraph.

1. Per-role thinking level (advocates, judges): `roles` under each provider in config.yaml;
   an unset role uses the provider default; env: `TRIBUNAL_<DEPTH>_<ROLE>` > global env > yaml.
   Both roles default to the current value (`high`). `LLMClient.call/generate` take `role`.
2. `build_judge_prompt(judge_slug, arguments, seed)` in prompts.py. Input: charge sheet,
   this judge's own profile (verbatim), judge format, evidence rules, and the 4 parsed
   `AdvocateOutput`s labelled with name and side. Shuffled per judge from `(seed, judge_slug)`;
   the order is returned. Framing: applies principles from the books, never claims to be or
   speak for Kant/Mill/Arendt, says where the case goes beyond the books, decides only at
   that moment on what Jon could know (R1), predictions labelled.
3. `run_judge` / `run_judges` in agents.py; sequential; `JudgeFailed` carries all CallRecords;
   no parameter can carry another judge's ruling; no count or combined field.
4. Tests (mocked): tests/test_judges.py, judge section of tests/test_isolation.py, FR10 scan,
   per-role depth reaches the API call on both providers.
5. Live run: scripts/smoke_judges.py reads runs/smoke/session3_20261223T060936Z.json (UTF-8,
   advocates are NOT re-run), runs the 3 judges, saves runs/smoke/session4_<timestamp>.json.
6. Audit log entry, push; report per-judge verdict, main principle and doubt, no count.

Decisions: one seed per trial, per-judge order derived from (seed, judge slug); labels come
from assets, not model output; R1-R5 and tag help included for judges; format asset verbatim.
Rule for commits: full pytest must pass before each commit, and the command chain stops on failure.
