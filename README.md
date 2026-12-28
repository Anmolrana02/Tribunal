# Tribunal: The Jon Snow Case Asset Pack

**Case TRB-JS-001 · Based on the HBO TV series *Game of Thrones* · Version 1.0**

A running course project. The pack has a neutral charge sheet, four advocate profiles written as prompts, and three judge profiles. Each judge profile draws on three books by one thinker.

Source document: `The Tribunal_ the Jon Snow case asset pack.docx`

## The question

> Was Jon Snow justified in killing Daenerys Targaryen on purpose? Judge this by what he knew at that moment, and by what he could sensibly expect to happen next.

- **Allowed verdicts:** `JUSTIFIED` or `NOT JUSTIFIED`
- **Type of judgment:** Moral and political. Real-world criminal law plays no part.
- **Source of facts:** HBO series up to and including S8E6, "The Iron Throne". S8E5, "The Bells", covers the events just before it.

## Setup

```
uv sync                              # install dependencies
python scripts/install_hooks.py      # once per clone: install the pre-commit hook
cp .env.example .env                 # then put GEMINI_API_KEY (v1) and OPENROUTER_API_KEY (v2) in .env
uv run pytest                        # the mocked test suite (no network)
```

The pre-commit hook (`.githooks/pre-commit`) runs the full mocked test suite and blocks the
commit if any test fails. `install_hooks.py` points git at `.githooks/`; run it once after cloning.

## Two versions

- **v1:** one model plays all 7 roles. **v2:** 7 different models, one per role.
- Everything else is the same: the prompts, the order of steps, the output formats and the reasoning
  setting (`medium`). `medium` is the name of a setting and may not mean the same amount of thinking
  in two different models.
- The models are chosen in `config.yaml` under `versions`, and nowhere else. Each v2 model is pinned to one OpenRouter host,
  without fallback, because the same model behaved differently on two hosts (see Evaluation).
- One demo trial of each version is in `runs/`, both with seed 20261228, so each judge saw the arguments in the same
  order. It is one pair of runs: it shows how the versions can differ, not how they always do.
- Trials saved before the two versions existed are labelled "earlier v1 run, thinking high". They are
  not the v1 runs to compare with v2.

## Evaluation

**Results, tables and limits: [eval/results/summary.md](eval/results/summary.md)** (data: [results.json](eval/results/results.json),
every record: [eval/runs/](eval/runs/), design: [SPEC.md](SPEC.md), section 8).

Each judge seat was tested on its own, in v1 and in v2, with repeated runs: stability, the other version's arguments, the order
of the arguments, no arguments at all, and a changed version of the fact the judge itself named as its doubt. Two extra v2 trials
and the format of every output were checked too.

What we saw, mostly with small samples (2 to 5 runs per condition):

- **The same model name and the same setting gave opposite verdicts on different hosts.** On v2's arguments, the model of Judge C in v2
  ruled one way on a host where it did its thinking and the other way on a host where it did none. With the charge sheet only, both hosts gave
  the same verdict. Every v2 seat is now pinned to one host, and the pinned judge kept its verdict in every run that had arguments.
- **The order of the arguments moved one judge.** Judge A in v1 often ruled JUSTIFIED when the defense came first and never when
  the prosecution came first (10 runs each). The trials shuffle the order and record it.
- Removing the arguments changed no seat's modal verdict in the first round. The pinned Judge C, tested later, was split without them.
- Each seat gave the verdict its own doubt predicted. A neutral control supports this for Judges B and C in v1, less so for Judge A.
- Invalid outputs were rare, and one retry fixed each of them.
- Step-5 (Daenerys in v2) did no thinking on the only host we tested, so the reasoning setting has no visible effect there.

These runs cannot give reliable rates, and "no change seen" does not mean "no effect".

```
uv run python -m tribunal.cli eval --estimate   # what each experiment should cost, no calls
uv run python -m tribunal.cli eval              # run what is missing (finished hearings are skipped)
uv run python -m tribunal.cli eval --report     # rebuild the results from the saved records
```

## Run the web app

```
uv run streamlit run app.py
```

Open the address it prints (usually http://localhost:8501). Browsing the saved demo trials needs no key.
To start a new trial from the page, create `.streamlit/secrets.toml` from `.streamlit/secrets.toml.example`
(it is git-ignored) with your `GEMINI_API_KEY` (v1), `OPENROUTER_API_KEY` (v2) and an `ACCESS_CODE`. A `.env` file
also works for the keys. The **Run a trial** page lets you choose v1 or v2 and shows who plays each seat. The command line does the same job without the page:

```
uv run python -m tribunal.cli run --seed 20261223     # one full trial, saved to runs/
uv run python -m tribunal.cli run --version v2        # the same trial with 7 different models
uv run python -m tribunal.cli spend                   # what the saved calls cost, per model
uv run python -m tribunal.cli list                    # saved runs
uv run python -m tribunal.cli show RUN_ID             # each advocate, then each judge on its own
```

## Deploy (Streamlit Community Cloud)

The app is `app.py` at the repository root. Community Cloud installs dependencies from the **first**
dependency file it finds (`uv.lock` comes before `requirements.txt`), and this repository has a
`uv.lock`, so that is what it uses. Do not add a `requirements.txt`: it would be ignored, and it could go out of date.

1. Push the repository to GitHub (it must be readable by Streamlit; public is simplest).
2. Go to <https://share.streamlit.io>, sign in with GitHub, click **Create app**, then **Yup, I have an app**.
3. Fill in: **Repository** `Anmolrana02/Tribunal`, **Branch** `main`, **Main file path** `app.py`.
   Optionally pick an **App URL** subdomain.
4. Click **Advanced settings**:
   - **Python version**: `3.12` (it is the default, and the version this repository is developed on).
   - **Secrets**: paste this, with your own values:

     ```toml
     GEMINI_API_KEY = "your-key-here"
     OPENROUTER_API_KEY = "your-key-here"
     ACCESS_CODE = "a-code-you-choose-and-share-only-with-people-who-may-use-your-quota"
     ```

   Click **Save**.
5. Click **Deploy**. The first build takes a few minutes.
6. Open the app. Check that the **Trials** page shows the four demo trials (v1, v2, two earlier v1), and that **Run a trial** asks for
   the access code. Put the app's URL here in this README.

What to know about the hosted app:

- **Cost protection.** Reading saved trials is free. A new trial needs the access code (with no `ACCESS_CODE` set, the
  page is closed), runs one at a time per browser session, and is capped for the whole app by `app:` in
  `config.yaml` (10 new v1 trials and 3 new v2 trials a day, and 2 at once, by default). A v2 trial also starts only if
  its worst case fits the OpenRouter budget: our own ceiling and the credit left on the key. These counters live in memory, so they reset
  when the app restarts or wakes up. Keep the access code private, and set a spending limit on the API key.
- **Runs are temporary.** The server's disk is wiped when the app restarts, so trials made on the hosted app
  disappear. Each trial has a **Download this run (JSON)** button. The demo trials come from the repository
  (`runs/`), so they are always there.
- **Secrets** are changed under the app's **Settings > Secrets** in your Streamlit workspace, never in the repository.

## How to run the Tribunal

The Tribunal produces **separate judgments**. Each judge explains their reasons, and the verdicts are **never merged** into one answer.

1. Run each of the four advocates separately. Give each of them the same charge sheet.
2. Give each judge the charge sheet, all four arguments, and the verdict format.
3. Run each judge separately. **Never show one judge another judge's ruling.**

### What counts as evidence

- Only two sources of facts are allowed. They are the agreed facts in the charge sheet and what happens in the HBO TV series.
- A guess about the future, or about what Jon could have done instead, must be clearly labeled as a guess.
- Not allowed:
  - events that appear only in the novels
  - interviews with actors or writers
  - fan theories
  - modern criminal law
- The exercise leader may allow any of these by saying so clearly.

## Cast

### Advocates

| # | Advocate | Side | Speaks for | Role |
|---|----------|------|------------|------|
| 02 | **Jon Snow** | Defense | Himself | The reluctant protector. He argues the killing was a tragic last resort. |
| 03 | **Tyrion Lannister** | Defense | Jon | The strategist who weighs outcomes. He argues Jon stopped a reign of terror when nothing else could. |
| 04 | **Daenerys Targaryen** | Prosecution | Herself | The betrayed queen. She argues this was a private execution that nobody authorized. |
| 05 | **Grey Worm** | Prosecution | Daenerys | The soldier who demands justice. He argues a follower may not kill a ruler over grief, fear, or a guess. |

Each profile has these fields:

- Task
- Background
- Values
- Key evidence to stress
- How to argue
- Must admit
- Blind spots
- Tone
- Must not

### Judges

| # | Judge | Based on | Focus | Books |
|---|-------|----------|-------|-------|
| 06 | **A: Duty and Right** | Kant | The rule behind the act, equal respect for every person, and lawful authority | *Groundwork of the Metaphysics of Morals*; *The Metaphysics of Morals*; *Perpetual Peace* |
| 07 | **B: Harm and Liberty** | Mill | Likely results for everyone, counted fairly, including effects on institutions and general rules | *Utilitarianism*; *On Liberty*; *Considerations on Representative Government* |
| 08 | **C: Power and Responsibility** | Arendt | How power, violence, many voices, and personal responsibility connect | *The Human Condition*; *On Violence*; *Eichmann in Jerusalem* |

The judges **do not pretend to be** Kant, Mill, or Arendt. They turn ideas from the books into working rules. They make no claim to know what these thinkers would have decided.

## Required output formats

### Advocate (about 120 words for the closing)

1. **Position:** one sentence saying whether the killing was justified, and why.
2. **Argument:** three points, each backed by facts from the charge sheet.
3. **Strongest point against you:** state it fairly, then answer it.
4. **Doubt:** name one unclear fact, or one "what if", that could change the outcome.
5. **Closing:** 120 words or fewer. Argue your side and leave the verdict to the judges.

### Judge

1. **Verdict:** `JUSTIFIED` or `NOT JUSTIFIED`, and nothing else.
2. **Main principle:** the principle from your profile that matters most to your decision.
3. **Reasons:** at least two, each based on facts.
4. **Strongest objection:** state it, then answer it.
5. **Doubt:** the assumption that would most likely flip your verdict if it were wrong.

## Charge sheet (Asset 01)

**Defendant:** Jon Snow (Aegon Targaryen) · **Deceased:** Daenerys Targaryen

After the fall of King's Landing, Jon stabbed Daenerys to death in the throne room. He did it on purpose.

### Agreed factual record

- Daenerys had claimed the Iron Throne. She commanded the dragon Drogon, the Unsullied army, and the Dothraki riders.
- King's Landing's defenses had collapsed and the bells had rung to signal surrender. Daenerys kept attacking the city with Drogon. She killed huge numbers of soldiers and ordinary people.
- Jon saw the city destroyed and its people killed. He also saw Grey Worm, acting on Daenerys's authority, execute Lannister soldiers who had surrendered.
- After the battle, Daenerys gave a public speech. She called the conquest a liberation. She said she planned to free other lands beyond King's Landing in the same way.
- Tyrion warned Jon that Daenerys was a danger to others, including Jon's sisters. Jon then asked Daenerys to spare Tyrion and to show mercy to people who opposed her. As Jon understood her answer, she refused.
- Jon met Daenerys alone in the throne room. She was not attacking him when he stabbed her. She had no trial and no warning.
- Jon loved Daenerys and had sworn loyalty to her. By birth, he also had his own claim to the throne, which competed with hers. He had said many times that he did not want to use it.
- Earlier, Daenerys had freed enslaved people. She had also fought the Army of the Dead, and she lost much in that war, both personally and militarily.

### Open questions

| Issue | Question |
|-------|----------|
| **Urgency** | Was more mass killing close enough, and likely enough, to justify killing Daenerys to prevent it? |
| **Necessity** | Could Jon realistically have stopped her without killing her? He might have arrested or restrained her, negotiated, withdrawn his support, or opposed her in public. |
| **Authority** | Did Jon have any right to kill without a public process? Does it matter that the lawful institutions had collapsed? |
| **Motive** | Why did Jon act? Was it mainly to protect others, because Tyrion persuaded him, out of fear for his family, or for a mix of these reasons? |
| **Proportion** | Was killing one ruler a fair price for the harm it might prevent? Weigh this against the risks it created: a fight over who rules next, revenge, and civil war. |
| **Responsibility** | How much should each of these count: Daenerys's earlier achievements, her recent losses, her orders, her stated plans, and what she was still able to do? |

**Note to the judges:** Leave aside whether Daenerys was a good or evil person. Decide one thing only: was Jon justified in killing her *at that moment*, based on these facts?

### Rules for using evidence

- Judge Jon's decision by what he could reasonably know at the time. Ignore what viewers learned later and anything that happened afterwards.
- Keep what people actually did apart from guesses about what they would do. If you make a prediction, say so, and list the facts behind it.
- Treat each suggested alternative as a "what if". For each one, ask:
  - Could it work?
  - Was there time?
  - Who controlled Drogon and the armies?
  - What would failure cost?
- Weigh Daenerys's good deeds and her later wrongs together. Her earlier good acts do not cancel what she did later. Her later wrongs do not wipe out what her past shows about her aims and character.
- An advocate's claim counts as evidence only when the agreed facts or the TV series support it.

## Sources

- **Course source:** ASE textbook, full manuscript, section "The running project." See especially the description of the Tribunal and the official charge sheet.
- **Case text:** David Benioff and D. B. Weiss, "The Iron Throne," *Game of Thrones*, Season 8, Episode 6 (2019), with Episode 5, "The Bells," for the events just before it.
- **Judge A:** Immanuel Kant, *Groundwork of the Metaphysics of Morals* (1785); *The Metaphysics of Morals* (1797); *Perpetual Peace* (1795).
- **Judge B:** John Stuart Mill, *Utilitarianism* (1861/1863); *On Liberty* (1859); *Considerations on Representative Government* (1861).
- **Judge C:** Hannah Arendt, *The Human Condition* (1958); *On Violence* (1970); *Eichmann in Jerusalem* (1963).

The short summaries of each book are the pack's own readings, written for this fictional trial exercise. Check them against the books themselves if the course needs close academic reading or exact quotations.

Names are spelled as in the TV series: Tyrion Lannister and Daenerys Targaryen.
