# Session 11 plan: evaluation of v1 and v2 (approved 2026-12-28, doubt variants edited at approval)

The evaluation tests the system as it is: no prompt, model, roster or reasoning setting changes.

## Fixed inputs
- v1 arguments: run `2ca5d153`. v2 arguments: run `f8a00ffd`. v1 judges: Gemini direct. v2 judges: the v2 roster (OpenRouter).
- Prompts come from `build_judge_prompt`, with the schema, validation and retries of a trial.

## Experiments
A "hearing" is one ruling, its retries included.

| # | Experiment | v1 judges | v2 judges | OpenRouter estimate |
|---|---|---|---|---|
| 1 | Stability: own arguments, 5 runs per seat | 15 | 15 | $0.24 |
| 2 | Argument swap: the other version's arguments, 3 per seat | 9 | 9 | $0.14 |
| 3 | Order bias: defense first / prosecution first, v1 3 + 3, v2 2 + 2 per seat | 18 | 12 | $0.19 |
| 4 | No arguments: v1 3, v2 2 per seat | 9 | 6 | $0.08 |
| 5 | Doubt test: v1 3, v2 2 per seat | 9 | 6 | $0.10 |
| 6 | Two full v2 trials, seeds 20261229 and 20261230 | | 2 trials | $0.23 |
| 7 | Format compliance, per model, from every call above | | | $0 |
| | **Total** | **60** | **48 + 2 trials** | **about $0.98** |

Hard cap: $2.60 above the $0.2151 spent before the session, kept by its own guard, however often the run is restarted.

## Method
1. Stability seeds 20261101 to 20261105. Swap and doubt tests reuse the first 2 or 3, so each has a stability run with the same
   argument order. Stability therefore measures sampling and order together.
2. Order bias: seeds are searched for the order needed, so the real shuffle code is used. The order within each side varies and is
   the same in both arms.
3. No arguments: the system prompt is unchanged (it still mentions "the four arguments below"); the user message says none were
   submitted. This mismatch is reported as a limit.
4. Doubt test: the variant is added at the end of the user message, only for its own judge. Everything before it is unchanged. The
   v1 and v2 variants of a seat differ (each comes from that version's own demo doubt), so the test is within-version only.
   **Principle: a variant states facts; the judge draws the conclusion.**
5. Three invalid outputs are a finished result and are reported, not rerun. Only API errors and interrupted hearings run again.
6. The rulings of the two full trials saw new arguments: shown per trial, never added to the stability counts.
7. A tie is reported as "no modal verdict (tie)".

## Doubt variants (final wording: `eval/doubt_variants.yaml`)
Edited at approval: sentences that stated the conclusion ("nobody else could call it off", "Only her death at that moment would stop
the killing", "every way of stopping her without killing her ... would have failed") were removed from v1 A, v2 A and v2 C.

## Storage
One file per hearing in `eval/runs/`, saved after every call. Gemini thought signatures and encrypted reasoning are replaced by their
SHA-256 hash, and the record says so. Readable reasoning text is kept.

## Order of work
Plan and SPEC; hearings, storage, cap and CLI with tests; results and summary with tests; one live check call; experiments 1 to 6 with
a commit after each; readings, README, audit log, push.

# Follow-up: pinned hosts and two extras (approved 2026-12-28)

- **Finding:** in the first round OpenRouter served two v2 seats from two hosts. Judge C: Fireworks (thinking) and Modal (no thinking). Grey Worm:
  Google and Meta (both thinking).
- **Pins, no fallback:** Jon `xai`, Tyrion `moonshotai`, Daenerys `together`, Grey Worm and Judge A `google-vertex/global`, Judge B `openai`,
  Judge C `fireworks`. Daenerys stays on Together (user's decision): step-5 did no thinking there, but every evaluated v2 argument came
  from it, so the deployed system stays the evaluated one. StepFun's own host was not tested.
- **Reruns:** Judge C, its 16 hearings; Grey Worm, 2 calls of its own (advocates are isolated, so no whole trial is needed). About $0.39, under the
  same $2.60 cap. The first records stay as the "unpinned system"; pinned results are reported apart.
- **v1 extras (Gemini key):** order bias for Judge A, 10 + 10 new runs, all four within-side orders matched across the arms; a neutral control
  for the doubt test, 3 runs per judge, same label, place and seeds.
- **Tentative observation to report:** on Modal, Judge C ruled JUSTIFIED with arguments and NOT JUSTIFIED without them.
