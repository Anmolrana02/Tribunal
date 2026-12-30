# The Tribunal: was Jon Snow justified?

**Live app: <https://tribunal-1.streamlit.app/>** · Code: <https://github.com/Anmolrana02/Tribunal> · Case TRB-JS-001

A multi-agent LLM system that tries one fictional case: was Jon Snow justified in killing Daenerys Targaryen
(*Game of Thrones*, S8E6)? Four advocates argue the case. Three judges, applying principles drawn from Kant, Mill and Arendt, each
rule `JUSTIFIED` or `NOT JUSTIFIED` on their own. The three rulings are shown side by side and are **never merged** into one answer.

## Both required versions are here

| | Version 1 (`v1`) | Version 2 (`v2`) |
|---|---|---|
| Who plays the 7 roles | **one** model: Gemini 3.8 Flash | **7 different** models from 7 families ([roster](#the-two-versions)) |
| Read a saved trial (free, no login) | [Live app](https://tribunal-1.streamlit.app/) > **Trials** > filter **v1 (one model)** | same page > filter **v2 (7 models)** |
| Run a new trial in the app | **Run a trial** > choose v1 > code `1234567890` | **Run a trial** > choose v2 > code `1234567890` |
| Run it yourself | `uv run python -m tribunal.cli run --version v1` | `uv run python -m tribunal.cli run --version v2` |

Anyone may start a trial: the access code is **`1234567890`**, and the page shows it too. New trials cost real API money, so they are limited to
10 for v1 and 3 for v2 a day.

## Headline findings

Small samples, one judge at a time. Every number and limit is in **[eval/results/summary.md](eval/results/summary.md)**.

1. **The same model name with the same setting gave opposite verdicts on two hosting companies.** Judge C in v2, on its own version's
   arguments: NOT JUSTIFIED in 3 of 3 runs on Fireworks, JUSTIFIED in 2 of 2 on Modal, which returned no thinking. Pinned to Fireworks: NOT
   JUSTIFIED in 5 of 5.
2. **The order of the arguments moved one judge.** Judge A in v1 ruled JUSTIFIED in 7 of 10 runs with the defense first and in 0 of 10 with
   the prosecution first (p = 0.003).
3. **Judges B and C in v1 never moved without a change of facts.** Each gave its same verdict in 5 of 5 repeated runs, and in every order,
   swap and no-arguments run.
4. **When we made a judge's own stated doubt come true, it gave the verdict that doubt predicted,** in every run and seat. A neutral control supports this
   for Judges B and C in v1, but not clearly for Judge A.

More detail and the limit of each finding: [Evaluation](#evaluation).

## How it works

```mermaid
flowchart LR
  CS["Charge sheet<br/>facts F1-F8, questions Q1-Q6, rules R1-R5"]
  CS --> J["Jon Snow<br/>defense"] & T["Tyrion Lannister<br/>defense"] & D["Daenerys Targaryen<br/>prosecution"] & G["Grey Worm<br/>prosecution"]
  J & T & D & G --> ARGS["4 validated arguments<br/>shuffled for each judge"]
  ARGS --> A["Judge A<br/>Duty and Right (Kant)"] --> RA["Ruling A"]
  ARGS --> B["Judge B<br/>Harm and Liberty (Mill)"] --> RB["Ruling B"]
  ARGS --> C["Judge C<br/>Power and Responsibility (Arendt)"] --> RC["Ruling C"]
```

1. The four advocates run in parallel. Each sees only the charge sheet and its own profile.
2. Every output is checked against a strict format. An invalid one goes back to the model with the error, up to 2 times. Then the
   trial fails loudly, and the failure is saved.
3. The three judges run in parallel. Each sees the charge sheet, its own profile, the four arguments and the verdict format. It never sees
   another judge's profile, reasoning or ruling.
4. The full record is saved: every prompt, raw reply, retry, token count, time, model, argument order and git commit.

**Isolation** is enforced in code: each step builds its input with its own function and never gets the whole shared state
([graph.py](src/tribunal/graph.py), [tests/test_isolation.py](tests/test_isolation.py)). **No code path** adds up or compares the
rulings, and a test scans the source for it ([tests/test_no_verdict_merging.py](tests/test_no_verdict_merging.py)).

### The two versions

The course requires the same trial in two versions: one LLM in all 7 roles, and 7 different LLMs. Charge sheet, profiles, sequence, output
formats and the reasoning setting (`medium`) are the same in both. A test compares every prompt of the two versions.

**v1:** `gemini-3.8-flash` in every seat, through the Gemini API. **v2**, through OpenRouter:

| Seat | Model | Family | Pinned host |
|---|---|---|---|
| Jon Snow (defense) | `x-ai/grok-4.7` | xAI | xAI |
| Tyrion Lannister (defense) | `moonshotai/kimi-k3.2-flash` | Moonshot AI | Moonshot AI |
| Daenerys Targaryen (prosecution) | `stepfun/step-5` | StepFun | Together |
| Grey Worm (prosecution) | `meta/muse-ember-1.1` | Meta | Google Vertex |
| Judge A: Duty and Right | `google/gemini-3.8-flash` | Google | Google Vertex |
| Judge B: Harm and Liberty | `openai/gpt-6.1-terra` | OpenAI | OpenAI |
| Judge C: Power and Responsibility | `minimax/minimax-m4` | MiniMax | Fireworks |

Judge A has the same model as v1 on purpose. The roster is in [config.yaml](config.yaml) and nowhere else.

## Key design decisions

| Decision | Why |
|---|---|
| The asset pack's text is used word for word, checked against the original `.docx` | The agents get the course's case and not our version of it |
| Facts have IDs (F1 to F8), and every argument point and every reason must cite one | A claim can be traced to an agreed fact, and a made-up ID is rejected |
| Outputs are validated, with up to 2 retries that show the model its error | A small format slip does not lose a trial, and a bad output never gets through |
| The argument order is shuffled for each judge, with a saved seed | No side is always first, and any order can be repeated |
| Each v2 model is pinned to one host, without fallback | The same model behaved differently on two hosts (finding 1) |
| A budget guard runs before every OpenRouter call | Parallel calls and retries cannot spend more than our limit or the key's credit |
| New trials in the app have daily limits, and v2 trials a budget check. The access code is public | Reviewers can run a trial, but a public page cannot spend without limit |
| Temperature is never set | Some providers reject it or ignore it, so both versions use each model's default |

## Evaluation

153 single rulings by one judge at a time, 2 separate advocate calls and 2 extra v2 trials, all saved in [eval/runs/](eval/runs/). Design: [SPEC.md](SPEC.md),
section 8. Results: **[eval/results/summary.md](eval/results/summary.md)**.

Verdict of each judge in 5 repeated runs on its own version's arguments. Each cell is about one judge in one version:

| Seat | v1 | v2, with today's pinned host |
|---|---|---|
| Judge A: Duty and Right | NOT JUSTIFIED in 4 of 5 | NOT JUSTIFIED in 5 of 5 |
| Judge B: Harm and Liberty | JUSTIFIED in 5 of 5 | JUSTIFIED in 5 of 5 |
| Judge C: Power and Responsibility | JUSTIFIED in 5 of 5 | NOT JUSTIFIED in 5 of 5 |

| Finding | What we saw | Limit |
|---|---|---|
| **Host** | Judge C in v2, own arguments: NOT JUSTIFIED in 3 of 3 on Fireworks (thinking), JUSTIFIED in 2 of 2 on Modal (no thinking). With the charge sheet only, NOT JUSTIFIED in 1 of 1 on each | Noticed afterwards. Thinking cannot be told apart from other differences between the hosts |
| **Judge model** | Judge C, v1's arguments: the v1 model ruled JUSTIFIED in 5 of 5, the pinned v2 model NOT JUSTIFIED in 3 of 3. So the verdict followed the model and not the arguments | One seat, one set of arguments per version |
| **Order** | Judge A in v1: JUSTIFIED in 7 of 10 with the defense first, 0 of 10 with the prosecution first | One judge, one set of arguments. The other seats had 2 or 3 runs per order, too few to rule out a smaller effect |
| **No arguments** | In the first round, taking the arguments away changed no seat's most frequent verdict. Later, the pinned Judge C in v2 was split (1 of 2 each way) without them, against 5 of 5 with them | 2 or 3 runs per seat |
| **Doubt** | Each seat gave the verdict its own doubt predicted: 3 of 3 runs per v1 seat, 2 of 2 per v2 seat. With a neutral text instead, Judges B and C in v1 did not move | Judge A in v1 gave JUSTIFIED in 2 of 3 with the neutral text too, so its result is weak. No control in v2 |
| **Format** | One retry fixed each of the 3 invalid outputs in the evaluation: two closings over 120 words, one ruling that ran out of tokens | "Valid" means the format is right. It does not mean the reasoning is good |

A stable verdict is not a correct verdict: this case has no right answer to compare with.

## Known limitations

- **Small samples:** 2 to 5 runs per condition, 10 in the order test. "No change seen" does not mean "no effect".
- **`medium` is only the name of a setting.** The mean was about 2,300 thinking tokens per ruling for Gemini and 130 for GPT-6.1 Terra. A difference between v1
  and v2 can come from this and not only from the model.
- **Step-5 (Daenerys, v2) never thinks on Together,** the only host we tested. The setting has no visible effect there.
- **Judge A in v1 is sensitive to the order,** so the verdict of a single trial in that seat depends partly on the shuffle. The shuffle keeps this from
  always helping one side. It does not remove it.
- **Closings sometimes run over 120 words** (mostly Kimi, as Tyrion). A retry has fixed it every time, once only on the last allowed try.
- **Judge C in v2 can use up its 16,000 tokens on thinking** and need a retry, which makes the trial slower.
- **Speed:** v1 took 66 s (1 run). v2 took 121 to 160 s (3 runs, before the hosts were pinned), so v2 misses our 2-minute aim.
- **A pinned host that is down makes a v2 trial fail.** This is on purpose, and the failure is saved.
- **The checks cover format and fact IDs, not truth.** Nothing automatic proves that a cited fact really supports the point.
- **Trials run on the hosted app are temporary:** they disappear when the app restarts. Download the JSON to keep one.

## Setup

You need [uv](https://docs.astral.sh/uv/) and git. Reading the saved trials and running the tests needs no API key.

```
git clone https://github.com/Anmolrana02/Tribunal.git
cd Tribunal
uv sync                              # install the locked dependencies
python scripts/install_hooks.py      # once per clone: the pre-commit hook runs the full test suite
uv run pytest                        # the mocked test suite, no network, about 2 minutes
```

**Web app:** `uv run streamlit run app.py`, then open the address it prints (usually http://localhost:8501).

**Command line:**

```
uv run python -m tribunal.cli list                    # saved trials
uv run python -m tribunal.cli show 2ca5d153           # the v1 demo trial
uv run python -m tribunal.cli show f8a00ffd           # the v2 demo trial
uv run python -m tribunal.cli run --seed 20261228     # a new v1 trial, saved to runs/
uv run python -m tribunal.cli run --version v2        # a new v2 trial (about $0.09 to $0.11 so far)
uv run python -m tribunal.cli run --resume RUN_ID     # continue a failed trial: only what is missing runs
uv run python -m tribunal.cli spend                   # cost per model, and what is left
uv run python -m tribunal.cli eval --report           # rebuild the evaluation results from the records, no calls
```

**Keys, for new trials only:** `cp .env.example .env` and fill in `GEMINI_API_KEY` (v1) and `OPENROUTER_API_KEY` (v2). To start
trials from the page, type the public code above. The keys can also go in `.streamlit/secrets.toml` (copy
`.streamlit/secrets.toml.example`). Both files are git-ignored. Keys are never written to a run record.

## Audit trail

| What | Where |
|---|---|
| Every change, one commit per task | [git history](https://github.com/Anmolrana02/Tribunal/commits/main) |
| What each build session did, decided, tested and left open | [docs/AUDIT_LOG.md](docs/AUDIT_LOG.md) |
| The approved plan of each session | [docs/plans/](docs/plans/) |
| Trials: every prompt, raw reply, retry, token count and setting | [runs/](runs/) |
| Evaluation: one record per ruling, never edited | [eval/runs/](eval/runs/) |
| Every requirement with its code, tests and status | [docs/REQUIREMENTS_TRACE.md](docs/REQUIREMENTS_TRACE.md) |
| Specification and its changelog | [SPEC.md](SPEC.md) |
| The case: original pack, and the text the agents get | [docs/asset_pack.docx](docs/asset_pack.docx), [assets/](assets/) |

The two trials of 23 December are labelled "earlier v1 run, thinking high". They were made before the two versions existed and are not the ones
to compare with v2.

## Deploy (Streamlit Community Cloud)

The app is `app.py` at the repository root. Community Cloud installs from `uv.lock`. Do not add a `requirements.txt`: it would be ignored
and could go out of date.

1. Push the repository to GitHub.
2. Go to <https://share.streamlit.io>, sign in with GitHub, click **Create app**, then **Yup, I have an app**.
3. **Repository** `Anmolrana02/Tribunal`, **Branch** `main`, **Main file path** `app.py`.
4. Click **Advanced settings**. **Python version**: `3.12`. **Secrets**: paste this with your own values, then **Save**:

   ```toml
   GEMINI_API_KEY = "your-key-here"
   OPENROUTER_API_KEY = "your-key-here"
   ACCESS_CODE = "a-code-you-choose-and-share-only-with-people-who-may-use-your-quota"
   ```

5. Click **Deploy**. Check that **Trials** shows the four demo trials and that **Run a trial** asks for the access code.

Good to know:

- **Access code:** `app.public_access_code` in `config.yaml` is shown on the run page and is the one that counts. Remove that line to make the code
  private again: then the `ACCESS_CODE` secret counts, and without one the run page is closed.
- **Cost protection:** The limits are 10 new v1 trials and 3 new v2 trials a day and 2 at once
  (`app:` in `config.yaml`). A v2 trial starts only if its worst case fits the budget. The counters are in memory and reset when the app restarts,
  so set a spending limit on the API keys too.
- **Runs are temporary:** the server's disk is wiped on restart. Each trial has a **Download this run (JSON)** button. The demo trials come from the
  repository and are always there.
- **Secrets** are changed under **Settings > Secrets** in Streamlit, never in the repository.

## Sources

The case, profiles and formats come from the course's Jon Snow Case Asset Pack. It draws on D. Benioff and D. B. Weiss, *Game of Thrones* S8E5 and
S8E6 (HBO, 2019), and on books by Kant, Mill and Arendt, listed in [assets/judges/](assets/judges/). The judges apply principles from these books and do
not speak for their authors.
