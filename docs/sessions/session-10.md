 ▐▛███▛█   Claude Code v2.1.357
▝▜██████▀  Opus 5.6 with medium effort · Claude Pro
 ▝▝   ▝▝   D:\Tribunal

  Dream even bigger with Opus 5.6 and Sonnet 5.6. /model to switch

❯ /rename Tribunal 2 
  ⎿  Session renamed to: Tribunal 2

❯ /model                                                                        
  ⎿  Set model to Opus 5.6 and saved as your default for new sessions

❯ Read CLAUDE.md, SPEC.md and the last entry in docs/AUDIT_LOG.md.              
                                                                                
  New requirement from the professor (record it in SPEC.md with a changelog     
  entry,                                                                        
  and in CLAUDE.md): build the Tribunal in 2 versions, in the same repo and the 
  same deployed app. Version 1: the same LLM plays all 7 participants. Version  
  2:                                                                            
  each of the 7 participants is played by a different LLM. Everything else      
  stays                                                                         
  the same in both versions: the charge sheet, the profiles, the sequence and   
  the                                                                           
  output formats. Deadline: Tue 29 Dec 2026, 23:55.                             
                                                                                
  Do Session 9 only:                                                            
                                                                                
  1. Updated asset pack: the professor published an updated pack at             
     "C:\Users\anmol\Downloads\The Tribunal_ the Jon Snow case asset pack       
  (1).docx"                                                                     
     (SHA-256                                                                   
  d3e4d486cb9e06a751cda38d5153975ec6bbb15522809c1d8783901e3bb3d916).            
     I've checked it: the only change is one new "Two versions" paragraph in    
     "How to use this pack"; all charge sheet, profile and format text is       
     unchanged. Verify this yourself by comparing the extracted text            
  (paragraphs                                                                   
     and tables), then copy it over docs/asset_pack.docx, confirm the wording   
     tests still pass, and quote the new paragraph verbatim in SPEC.md and      
     CLAUDE.md as the source of the two-version requirement. Do not add it to   
  any                                                                           
     agent prompt. Record both SHA-256 hashes (old ff1af539…c6ab4, new          
     d3e4d486…bd3916) in the audit log.                                         
  2. Roster: replace the single model setting with a roster in config.yaml:     
     versions.v1 (one provider+model for all 7 roles) and versions.v2 (one      
     provider+model per role, all 7 different). Each graph node gets its model  
     from the roster. Add --version v1|v2 to cli run (resume refuses a          
     different version or roster). The run record stores the version and every  
     agent's provider and model. Existing demo runs are labelled v1.            
     v1 = provider gemini, model gemini-3.8-flash (existing key), thinking      
  high.                                                                         
     v2 = provider openrouter, reasoning medium.                                
     Tests:                                                                     
     - v1 and v2 send identical prompts and differ only in provider/model/      
       reasoning setting                                                        
     - a v2 config where any two roles share a model is rejected                
     - a v1 config with more than one model is rejected                         
  3. OpenRouter provider (OPENROUTER_API_KEY in .env), behind the existing      
     provider interface. Read the current OpenRouter docs first for: structured 
     outputs (JSON schema), the reasoning setting, passing reasoning back on    
     retries, usage and cost reporting, and error/finish-reason codes. Map      
  finish                                                                        
     reasons and errors like the other providers (refusal, length, content      
  filter                                                                        
     = failed attempt; 429/5xx = backoff). Record the cost of every call in the 
     CallRecord. Mocked tests like the other providers.                         
  4. Budget guard: config budget.openrouter_usd = 4.50. Before every OpenRouter 
     call, add up the spend recorded across runs/ and eval/; refuse with a      
  clear                                                                         
     error if the next call could pass the limit (use a conservative estimate   
     from max tokens and the model's price). cli spend prints total spend per   
     model. Tests for the guard.                                                
  5. Model selection for v2 (do NOT pick the final models yourself):            
     - from OpenRouter's model list, propose ~10 candidates that support        
       structured outputs, are cheap-to-mid priced, and come from different     
  model                                                                         
       families; one of them must be gemini-3.8-flash, so v1 and v2 share a     
  model                                                                         
     - make 1 small test call to each (under $0.50 in total), check the reply   
       validates against our schema, and show me a table: model, family, price  
       in/out, valid on first try, latency, cost                                
     - propose a 7-model v2 roster: all different families; the two defense and 
       the two prosecution advocates of similar strength; no judge from the     
  same                                                                          
       family as any advocate if possible. Wait for my approval before writing  
       it into config.yaml.                                                     
                                                                                
  Rules: save the approved plan to docs/plans/session-9.md before coding.       
  Commit                                                                        
  after each task (the hook runs the tests). Never commit .env or keys. Add the 
  Session 9 audit log entry, push, and show me cli spend.                       
                                                                                
  Show me your plan first.                                                      

● I'll read the three files and the current code first, then write the plan.

  Read 2 files, listed 1 directory, ran 4 shell commands (ctrl+o to expand)

● The pack is verified: one new paragraph and nothing else changed. Next, the
  OpenRouter docs and model list, fetched in parallel.

  Searched for 1 pattern, ran 9 shell commands (ctrl+o to expand)

● Three last read-only checks: whether the remote has work I'm missing, the
  schema shape, and which HTTP libraries are available.

  Ran 2 shell commands (ctrl+o to expand)

● Session 9 plan: two versions, OpenRouter, budget guard, v2 model candidates

  I have only read files and public pages so far. I haven't changed anything or
  made any model calls.

  Already checked
  - Asset pack: both SHA-256 hashes match yours. Comparing paragraphs and tables
    shows exactly one added paragraph, "Two versions", and no other change.
  - Repo: local and GitHub are at the same commit. The audit log stops at
    Session 6 and there is no eval/ folder, so the evaluation (Session 7) and 
    final polish (Session 8) aren't in the repo. I'll log that and won't start
    them.

  Tasks (one commit each, tests included)

  0. Save the plan to docs/plans/session-9.md.

  1. Asset pack and requirement
  - Copy the new pack over the old one and run the wording tests.
  - Quote the new paragraph verbatim in SPEC.md (with a changelog entry) and
    CLAUDE.md, with the 29 Dec 23:55 deadline.
  - Add a test that the paragraph never appears in an agent prompt.

  2. Roster
  - config.yaml gets versions.v1 and versions.v2, and each graph node builds its
    client from its own roster entry.
  - cli run --version v1|v2 defaults to v1. Resume refuses a different version
    or roster.
  - The run record stores the version, the roster, and each agent's provider and
    model.
  - The model check ignores vendor prefixes and suffixes such as :free, so one
    model can't count as two.
  - Your three tests go in. "Identical prompts" is checked on the system text,
    user text, source schema and max tokens, using the same fixed arguments for
    the judges.
  - cli list, cli show and the Trials page show the version and each agent's
    model.

  3. OpenRouter provider (Chat Completions over httpx)

  ┌───────────────┬─────────────────────────────────────────────────────────┐
  │     Topic     │                         Design                          │
  ├───────────────┼─────────────────────────────────────────────────────────┤
  │ Structured    │ Strict JSON schema, with require_parameters: true so    │
  │ output        │ only hosts that support it are used                     │
  ├───────────────┼─────────────────────────────────────────────────────────┤
  │ Schema limits │ Same reduced schema for every model; our validators     │
  │               │ still enforce the counts                                │
  ├───────────────┼─────────────────────────────────────────────────────────┤
  │ Reasoning     │ reasoning.effort: medium; reasoning_details sent back   │
  │               │ unchanged on retries                                    │
  ├───────────────┼─────────────────────────────────────────────────────────┤
  │ Failed        │ length, content_filter, a refusal, or a 403             │
  │ attempt       │ content-policy error                                    │
  ├───────────────┼─────────────────────────────────────────────────────────┤
  │ Backoff       │ 408, 429 and 5xx, including errors inside an HTTP 200   │
  │               │ reply; honours Retry-After                              │
  ├───────────────┼─────────────────────────────────────────────────────────┤
  │ Stops at once │ Bad key, no credits, bad request                        │
  ├───────────────┼─────────────────────────────────────────────────────────┤
  │ Cost          │ usage.cost saved in every CallRecord, along with the    │
  │               │ host that served the call                               │
  └───────────────┴─────────────────────────────────────────────────────────┘

  There is never a fallback to another model. The new key is also added to the
  key redaction, the run-file key check and the app secrets.

  4. Budget guard
  - Estimate: (prompt bytes ÷ 2 × input price + max tokens × output price) ×
    1.25. Prices are pinned in config and sent as max_price, so OpenRouter can't
    use a dearer host.
  - Parallel calls: adding up saved files alone would miss the other advocates'
    calls in progress. The guard therefore also reserves money for in-flight and
    not-yet-saved calls, under a lock.
  - Timeouts: if the cost is unknown, the full estimate is counted.
  - cli spend: prints spend per model. Gemini reports no cost, so its calls show
    tokens and "not reported".

  5. Model candidates: one real advocate prompt to each, capped at 10,000
  tokens. The worst case is about $0.44 and I expect about $0.17. The script
  refuses to pass $0.50, and results are saved in eval/model_selection/ so they
  count as spend.

  ┌──────────────────┬───────────────────┬───────────────────┐
  │    Candidate     │      Family       │ $ in / out per 1M │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ gemini-3.8-flash │ Google            │ 0.83 / 4.13       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ gpt-6.1-terra    │ OpenAI            │ 1.00 / 5.00       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ claude-haiku-5.5 │ Anthropic         │ 0.10 / 0.50       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ muse-ember-1.1   │ Meta              │ 0.07 / 0.35       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ minimax-m4       │ MiniMax           │ 0.80 / 3.10       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ kimi-k3.2-flash  │ Moonshot          │ 0.30 / 1.20       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ grok-4.7         │ xAI               │ 2.00 / 6.00       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ step-5           │ StepFun           │ 1.00 / 2.70       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ inkling-2-small  │ Thinking Machines │ 0.15 / 0.50       │
  ├──────────────────┼───────────────────┼───────────────────┤
  │ qwen3.8-max-0902 │ Qwen              │ 2.00 / 6.00       │
  └──────────────────┴───────────────────┴───────────────────┘

  All ten list structured outputs and medium reasoning. The newest DeepSeek, GLM
  and Mistral models don't offer medium, so I left them out. I'll then show you
  the results and a proposed 7-model roster, and stop for your approval before
  writing v2 into config. Until then --version v2 gives a clear "not configured"
  error.

  6. Close: audit log entry with both hashes, push, and show cli spend.

  Choices to check

  1. GEMINI_MODEL and the other model, provider and thinking overrides stop 
     working. Otherwise a leftover .env line or app secret could silently change
     v1.
  2. Old demo runs stay byte-for-byte unchanged. A run with no version field is
     read as v1, so the audit trail isn't edited.
  3. v1 at high and v2 at medium is a confound. The professor says everything
     except the models stays the same, so a v1/v2 difference could come from
     reasoning depth. I'll build it as you specified and record the limitation.
     Setting v1 to medium would remove it, but would need new v1 demo runs.
  4. The guard only sees this machine's files. The hosted app loses its runs on
     restart, so also set a $4.50 credit limit on the OpenRouter key itself.

  Not in this session: a full v2 trial, and starting v2 trials from the web app.
  Both are still needed before tomorrow's 23:55 deadline. The build should take
  me about 30 minutes, plus your model approval.

  Do you approve this plan, including up to $0.50 of OpenRouter test calls and
  pushing the commits to main on GitHub, and should v1 stay at high thinking?

✻ Baked for 2m 37s · done 12:36 PM

※ recap: Goal: build the two-version Tribunal; Session 9's plan is written but nothing is changed yet. Next, approve the plan in the chat above, including $0.50 of OpenRouter tests and pushing to main, and decide whether v1 stays at high thinking. (turn off recaps in /config)

❯ Approved, including up to $0.50 of OpenRouter test calls and pushing to main. 
                                                                                
  Answers:                                                                      
  1. Agreed: remove the model/provider/thinking overrides from env and secrets. 
  2. Agreed: old demo runs stay byte-for-byte unchanged and are read as v1.     
  Label                                                                         
     them in cli list/show and the app as "earlier v1 run, thinking high", so   
     they aren't mistaken for the v1 runs we compare with v2.                   
  3. Remove the confound: v1 and v2 both use medium. Map v1's Gemini            
     thinking_level and v2's OpenRouter reasoning.effort to the same "medium"   
     setting in the roster, and add a test that both versions get the same      
     reasoning setting. Record in SPEC and the audit log that "medium" is a     
     setting name and may not mean identical thinking across models. New v1     
     demo runs at medium come in Session 10 (Gemini key, no OpenRouter cost).   
  4. Agreed: I'll set a $4.50 credit limit on the OpenRouter key myself.        
                                                                                
  For step 5, also show estimated cost per full trial and per judge call for    
  each candidate (using our real token counts), so I can see what each would    
  cost                                                                          
  in a judge seat versus an advocate seat.                                      
                                                                                
  Go ahead.                                                                     

● Approved, so I'm starting with the plan file, the asset pack and the
  requirement text.

● Bash(git config core.hooksPath; cat > docs/plans/session-9.md <<'E'
      # Session 9 plan: two versions, OpenRouter, budget guard, v2 candidates
      (approved 2026-12-28)…)
  ⎿  .githooks
     d3e4d486cb9e06a751cda38d5153975ec6bbb15522809c1d8783901e3bb3d916 *docs
     /asset_pack.docx
     … +130 lines (ctrl+o to expand)
  ⎿  Created docs\plans\session-9.md +40
       1 +# Session 9 plan: two versions, OpenRouter, budget guard, v2 ca
         +ndidates (approved 2026-12-28)                                 
       2 +                                                               
       3 +Requirement (professor): build the Tribunal in 2 versions, same
         + repo and same deployed app.                                   
       4 +v1: one LLM plays all 7 participants. v2: 7 different LLMs. Eve
         +rything else is the same.                                      
       5 +Deadline: Tue 29 Dec 2026, 23:55.                              
       6 +                                                               
       7 +1. **Asset pack and requirement.** Verify by extracted text (pa
         +ragraphs and tables) that the only                             
       8 +   change is the "Two versions" paragraph; copy over `docs/asse
         +t_pack.docx`; wording tests pass;                              
       9 +   quote the paragraph verbatim in SPEC.md and CLAUDE.md; test 
         +that it is in no agent prompt.                                 
      10 +2. **Roster.** `versions.v1` and `versions.v2` in `config.yaml`
         +; each graph node builds its client                            
      11 +   from its own entry. `cli run --version v1|v2` (default v1); 
         +resume refuses another version or                              
      12 +   roster. The run record stores version, roster and each agent
         +'s provider and model. Model names                             
      13 +   are compared without vendor prefix or `:suffix`. Tests: iden
         +tical prompts; v2 with a shared                                
      14 +   model rejected; v1 with more than one model rejected; same r
         +easoning setting in both.                                      
      15 +3. **OpenRouter provider** (Chat Completions over httpx): stric
         +t JSON schema with                                             
      16 +   `require_parameters`; `reasoning.effort`; `reasoning_details
         +` replayed unchanged on retries;                               
      17 +   length / content_filter / refusal / 403 content policy = fai
         +led attempt; 408, 429, 5xx (also                               
      18 +   inside a 200 body) = backoff with Retry-After; bad key, no c
         +redits, bad request = stop.                                    
      19 +   `usage.cost` in every CallRecord. Never a fallback to anothe
         +r model.                                                       
      20 +4. **Budget guard.** `budget.openrouter_usd` 4.50. Before each 
         +call: spend recorded in runs/ and                              
      21 +   eval/ + settled but unsaved calls + in-flight reservations +
         + this call's estimate must fit.                                
      22 +   Estimate = (prompt bytes / 2 x input price + max tokens x ou
         +tput price) x 1.25; pinned prices are                          
      23 +   sent as `max_price`. Unknown cost (timeout) counts as the fu
         +ll estimate. `cli spend`.                                      
      24 +5. **Candidates.** About 10 models, different families, one sma
         +ll call each (under $0.50 in total,                            
      25 +   saved in `eval/model_selection/`). Table: model, family, pri
         +ces, valid on first try, latency,                              
      26 +   cost, plus estimated cost per advocate call, per judge call 
         +and per full trial from our real                               
      27 +   token counts. Propose a 7-model roster and stop for approval
         + before writing it to config.yaml.                             
      28 +6. **Close.** Audit log, push, `cli spend`.                    
      29 +                                                               
      30 +## Decisions from the approval                                 
      31 +                                                               
      32 +- Model, provider and thinking overrides from the environment a
         +nd secrets are removed.                                        
      33 +- Old demo runs stay byte-for-byte unchanged, are read as v1, a
         +nd are labelled                                                
      34 +  "earlier v1 run, thinking high" in `cli list`, `cli show` and
         + the app.                                                      
      35 +- **v1 and v2 both use `medium`** (Gemini `thinking_level`, Ope
         +nRouter `reasoning.effort`), set once                          
      36 +  for both. "medium" is a setting name and may not mean identic
         +al thinking across models.                                     
      37 +  New v1 demo runs at medium come in Session 10.               
      38 +- The user sets a $4.50 credit limit on the OpenRouter key.    
      39 +                                                               
      40 +Not in this session: a full v2 trial, starting v2 from the web 
         +app, Sessions 7 and 8.                                         
  ⎿  … +1 file changed
     docs\asset_pack.docx

  Searched for 1 pattern, read 1 file, ran 4 shell commands (ctrl+o to expand)

● Task 1: requirement text in SPEC and CLAUDE, plus its tests.

  Ran 1 shell command (ctrl+o to expand)

● The pre-commit hook takes over two minutes when run serially, so I'm checking
  whether parallel workers can speed it up without touching the hook. Meanwhile
  I'll stay out of the tree and draft the next module in the scratchpad. 
  · summary

  Ran 2 shell commands (ctrl+o to expand)

● Background command "cat > "$TEMP/t1.py" <<'E' import sys;
  sys.path.insert(0,'src') from pathlib import Path from tribunal.pack import
  read_blocks b=next(b for b in read_blocks('docs/asset_pack.docx') if
  b.label=='Two versions'); body=b.body; print(repr(b.text[:60])) def
  sub(f,pairs): p=Path(f); t=p.read_text(encoding='utf-8') for a,c in pairs:
  assert t.count(a)==1,(f,a,t.count(a)); t=t.replace(a,c)
  p.write_text(t,encoding='utf-8',newline='\n') sub('SPEC.md',[ ('Version 1.0 ·
  ... [4557 characters truncated] ... ail -5 sed -i 's/^# Session 9/&/'
  docs/plans/session-9.md git add -A && git commit -qm "docs(spec): two-versions
  requirement, updated asset pack, Session 9 plan Co-Authored-By: Claude Opus
  5.6 <noreply@anthropic.com>" 2>&1 | tail -4; git log --oneline -1; git status
  --short" completed (exit code 0)

● Commit 1 is in with all 754 tests passing. I'm adding pytest-xdist to the
  local venv only, since the machine has 12 cores, then moving on to the
  OpenRouter provider. · summary

● Bash(uv pip install -q pytest-xdist 2>&1 | tail -1
      S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad"…)
  ⎿  # --- the CallRecord (both providers) --------------------------------
     --------------------------
     … +252 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\providers.py +186 -1
      34      cache_read_input_tokens: int = 0
      35      cache_creation_input_tokens: int = 0
      36      problem: str | None = None  # why the attempt failed, in pl
          ain words (when outcome != "ok")
      37 +    cost_usd: float | None = None  # what the provider says the
         + call cost (OpenRouter only)                                   
      38 +    host: str | None = None  # OpenRouter: the company that ser
         +ved the model for this call                                    
      39 
      40 
      41  RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504, 529
          })
     ...
      396          return None
      397 
      398 
      397 -PROVIDERS: dict[str, type[Provider]] = {"gemini": GeminiProvid
          -er, "anthropic": AnthropicProvider}                           
      399 +# --- OpenRouter ---------------------------------------------
          +------------------------------                                
      400 +#                                                             
      401 +# Chat Completions over plain HTTP (docs read 2026-12-28: stru
          +ctured outputs, reasoning tokens,                             
      402 +# usage accounting, provider routing, errors). One model per r
          +equest, never a list of models, so                            
      403 +# OpenRouter cannot answer with another model. It may pick ano
          +ther host for the same model; the                             
      404 +# host is recorded.                                           
      405 
      406 +OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completion
          +s"                                                            
      407 
      408 +# Errors that mean "declined" or "cut off": a failed attempt, 
          +like Gemini's SAFETY or MAX_TOKENS.                           
      409 +OPENROUTER_REFUSAL_TYPES = frozenset({"refusal", "content_poli
          +cy_violation"})                                               
      410 +OPENROUTER_LENGTH_TYPES = frozenset({"max_tokens_exceeded"})  
      411 +OPENROUTER_FINISH: dict[str, Outcome] = {"stop": "ok", "length
          +": "max_tokens", "content_filter": "refusal"}                 
      412 +                                                              
      413 +                                                              
      414 +class OpenRouterError(Exception):                             
      415 +    """An error OpenRouter reported, with an HTTP error status
          + or inside a 200 body."""                                     
      416 +                                                              
      417 +    def __init__(self, status: int | None, message: str, *, er
          +ror_type: str | None = None,                                  
      418 +                 limit_source: str | None = None, retry_after_
          +s: float | None = None,                                       
      419 +                 cost_usd: float | None = None):              
      420 +        super().__init__(f"{status} {error_type or 'error'}: {
          +message}")                                                    
      421 +        self.status, self.error_type, self.limit_source = stat
          +us, error_type, limit_source                                  
      422 +        self.retry_after_s, self.cost_usd = retry_after_s, cos
          +t_usd                                                         
      423 +                                                              
      424 +                                                              
      425 +def _openrouter_error(body: dict[str, Any]) -> dict[str, Any] 
          +| None:                                                       
      426 +    """The error in a body: at the top level, or on the first 
          +choice next to partial content."""                            
     … +161 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\llm.py +9 -5
      1 -"""One thin wrapper around the LLM provider (Gemini or Anthropic
        -, chosen in config).                                            
      1 +"""One thin wrapper around the LLM provider (Gemini, OpenRouter 
        +or Anthropic, chosen in config).                                
      2 
      3  * Provider, model, thinking setting, max tokens and retry count
         come from config.yaml /
      4    env vars (``config.llm_settings``). There is no temperature: i
         t is left at the model default.
      5 -* The API key is read from GEMINI_API_KEY or ANTHROPIC_API_KEY (
        -.env locally, Streamlit                                         
      6 -  secrets later). Everything provider-specific lives in ``provid
        -ers.py``.                                                       
      5 +* The API key is read from GEMINI_API_KEY, OPENROUTER_API_KEY or
        + ANTHROPIC_API_KEY (.env                                        
      6 +  locally, Streamlit secrets when deployed). Everything provider
        +-specific lives in ``providers.py``.                            
      7  * Structured output: the Session 2 JSON Schema is sent in the pr
         ovider's own format.
      8  * Every call returns a ``CallRecord`` with everything needed for
          the audit trail.
      9  * The API call is one injectable function (``create``), so tests
          use a fake and
     ...
      39      """One request/response pair, saved to the run record."""
      40 
      41      agent: str | None
      42 -    provider: str  # "gemini" or "anthropic"                   
      42 +    provider: str  # "gemini", "openrouter" or "anthropic"     
      43      attempt: int  # 1 = first try
      44      request: dict[str, Any]  # exactly what was sent (provider 
          format), JSON-safe
      45      response: dict[str, Any] | None  # raw API response (JSON-s
          afe), None if the call failed
     ...
      50      outcome: Outcome
      51      input_tokens: int = 0
      52      output_tokens: int = 0
      53 -    thinking_tokens: int = 0  # Gemini reports these apart; on 
         -Anthropic they are inside output_tokens                        
      53 +    thinking_tokens: int = 0  # reported apart (Gemini, OpenRou
         +ter); on Anthropic they are inside output_tokens               
      54      cache_read_input_tokens: int = 0
      55      cache_creation_input_tokens: int = 0
      56      latency_s: float
      57      model: str  # the model that answered (from the response; t
          he requested one on API error)
      58      timestamp: str  # UTC, ISO 8601, when the request started
      59      request_id: str | None = None
      60 +    host: str | None = None  # OpenRouter: the company that ser
         +ved the model                                                  
      61 +    cost_usd: float | None = None  # what this call cost; None 
         +if the provider does not report a cost                         
      62      # 429 / 5xx / connection waits inside this one call, apart 
          from validation retries (attempt)
      63      rate_limit_retries: int = 0
      64      rate_limit_events: list[dict[str, Any]] = []  # one per wai
          t: status, error, wait_s
     ...
      164              model=reply.model,
      165              timestamp=started,
      166              request_id=reply.request_id,
      167 +            host=reply.host,                                  
     … +4 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\storage.py +5 -2
      27  from tribunal.llm import CallRecord
      28 
      29  RUNS_DIR = REPO_ROOT / "runs"
      30 -KEY_ENV_NAMES = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY")        
      30 +KEY_ENV_NAMES = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENRO
         +UTER_API_KEY")                                                 
      31  # Shapes of real keys, anchored to a token start (an opaque bas
          e64 string can contain "sk-").
      32  KEY_SHAPES = (
      33      re.compile(r"(?<![A-Za-z0-9_-])sk-ant-[A-Za-z0-9_-]{20,}"),
      34 +    re.compile(r"(?<![A-Za-z0-9_-])sk-or-[A-Za-z0-9_-]{20,}"), 
      35      re.compile(r"(?<![A-Za-z0-9_-])AIza[0-9A-Za-z_-]{35}(?![0-9
          A-Za-z_-])"),
      36  )
      37  STATUSES = ("running", "ok", "partial", "failed")
     ...
      50 
      51 
      52  def usage(records: list[CallRecord | dict]) -> dict[str, Any]:
      52 -    """Tokens, retries and latency over one agent's calls. Gemi
         -ni reports thinking apart."""                                  
      53 +    """Tokens, retries, latency and reported cost over one agen
         +t's calls."""                                                  
      54      rs = [r if isinstance(r, dict) else r.model_dump(mode="json
          ") for r in records]
      55 +    costs = [r["cost_usd"] for r in rs if r.get("cost_usd") is 
         +not None]                                                      
      56      return {
      57          "calls": len(rs),
      58          "validation_retries": sum(1 for r in rs if r["attempt"]
           > 1),
     ...
      62          "thinking_tokens": sum(r["thinking_tokens"] for r in rs
          ),
      63          "total_tokens": sum(r["input_tokens"] + r["output_token
          s"] + r["thinking_tokens"] for r in rs),
      64          "latency_s": round(sum(r["latency_s"] for r in rs), 2),
      65 +        "cost_usd": round(sum(costs), 6) if costs else None,  #
         + None: the provider reports no cost                            
      66      }
      67 
      68 
  ⎿  Updated tests\conftest.py +3 -3
      11  )
      12 
      13 
      14 -@pytest.fixture(params=["anthropic", "gemini"])                
      14 +@pytest.fixture(params=["anthropic", "gemini", "openrouter"])  
      15  def kit(request):
      16      """Run the test once per provider, against that provider's 
          fake API."""
      17 -    from helpers import ANTHROPIC_KIT, GEMINI_KIT              
      17 +    from helpers import KITS                                   
      18 
      19 -    return ANTHROPIC_KIT if request.param == "anthropic" else G
         -EMINI_KIT                                                      
      19 +    return next(k for k in KITS if k.name == request.param)    
      20 
      21 
      22  def pytest_configure(config):
  ⎿  Updated tests\helpers.py +59 -4
      105      )
      106 
      107 
      108 +# --- OpenRouter fakes ---------------------------------------
          +------------------------------                                
      109 +                                                              
      110 +OPENROUTER_SETTINGS = {                                       
      111 +    "provider": "openrouter",                                 
      112 +    "model": "vendor-a/model-a",                              
      113 +    "reasoning_effort": "high",                               
      114 +    "max_tokens": 16000,                                      
      115 +    "max_validation_retries": 2,                              
      116 +    "price_in": 1.0,                                          
      117 +    "price_out": 5.0,                                         
      118 +}                                                             
      119 +                                                              
      120 +                                                              
      121 +def make_openrouter_body(text=None, *, finish_reason: str | No
          +ne = "stop", prompt_tokens: int = 100,                        
      122 +                         output_tokens: int = 50, reasoning_to
          +kens: int = 0, model: str = "vendor-a/model-a",               
      123 +                         cost: float | None = 0.001, message: 
          +dict | None = None, **top) -> dict:                           
      124 +    """A Chat Completions body as OpenRouter documents it: com
          +pletion_tokens includes the reasoning."""                     
      125 +    if isinstance(text, dict):                                
      126 +        text = json.dumps(text)                               
      127 +    return {                                                  
      128 +        "id": "gen-test", "model": model, "provider": "HostCo"
          +, "object": "chat.completion",                                
      129 +        "choices": [{"index": 0, "finish_reason": finish_reaso
          +n, "native_finish_reason": finish_reason,                     
      130 +                     "message": {"role": "assistant", "content
          +": text, **(message or {})}}],                                
      131 +        "usage": {"prompt_tokens": prompt_tokens, "completion_
          +tokens": output_tokens + reasoning_tokens,                    
      132 +                  "total_tokens": prompt_tokens + output_token
          +s + reasoning_tokens,                                         
      133 +                  "completion_tokens_details": {"reasoning_tok
          +ens": reasoning_tokens},                                      
      134 +                  "prompt_tokens_details": {"cached_tokens": 0
          +}, "cost": cost},                                             
      135 +        **top,                                                
      136 +    }                                                         
      137 +                                                              
      138 +                                                              
      139  # --- one kit per provider, so the same tests run against both
            ----------------------------
      140 
      141  class Kit:
     ...
      151              reason = {"ok": "end_turn", "refusal": "refusal",
           "max_tokens": "max_tokens", "other": "pause_turn"}[stop]
      152              return make_message(text, stop_reason=reason, inpu
           t_tokens=input_tokens, output_tokens=output_tokens,
      153                                  model=model or self.settings["
           model"])
     … +90 lines (ctrl+o to expand)
  ⎿  … +4 files changed
     tests\test_graph.py
     tests\test_llm.py
     tests\test_smoke_judges_script.py
     +1 more

● Bash(uv add -q "httpx>=0.28" 2>&1 | tail -2; uv pip install -q pytest-xdist;
      git diff --stat uv.lock pyproject.toml
      sed -i 's/rec.stop_reason in ("end_turn", "STOP")…)
  ⎿  warning: in the working copy of 'pyproject.toml', LF will be replaced
     by CRLF the next time Git touches it
     warning: in the working copy of 'uv.lock', LF will be replaced by CRLF
     … +46 lines (ctrl+o to expand)
  ⎿  Updated pyproject.toml +1
      13      "google-genai>=3.12.0",
      14      "langgraph>=1.3.6",
      15      "streamlit>=1.69.0",
      16 +    "httpx>=0.28",                                             
      17  ]
      18 
      19  [project.scripts]
  ⎿  Updated uv.lock +2
      2275  dependencies = [
      2276      { name = "anthropic" },
      2277      { name = "google-genai" },
      2278 +    { name = "httpx" },                                      
      2279      { name = "langgraph" },
      2280      { name = "pydantic" },
      2281      { name = "python-docx" },
     ...
      2293  requires-dist = [
      2294      { name = "anthropic", specifier = ">=2.25.0" },
      2295      { name = "google-genai", specifier = ">=3.12.0" },
      2296 +    { name = "httpx", specifier = ">=0.28" },                
      2297      { name = "langgraph", specifier = ">=1.3.6" },
      2298      { name = "pydantic", specifier = ">=2.6" },
      2299      { name = "python-docx", specifier = ">=1.1" },
  ⎿  Updated tests\test_llm.py +3 -3
      93      assert rec.agent == "jon_snow" and rec.attempt == 1 and rec
          .provider == kit.name
      94      assert rec.model == kit.settings["model"]
      95      assert rec.text == json.dumps(VALID)
      96 -    assert rec.stop_reason in ("end_turn", "STOP") and rec.outc
         -ome == "ok"                                                    
      96 +    assert rec.stop_reason in ("end_turn", "STOP", "stop") and 
         +rec.outcome == "ok"                                            
      97      assert (rec.input_tokens, rec.output_tokens) == (1234, 567)
      98      assert rec.thinking_tokens == (0 if kit.name == "anthropic"
           else 89)
      99      assert rec.request_id
     ...
      108      messages = [c.provider.user_message("USER")]
      109      _, rec = c.call(system="S", messages=messages, schema=SCHE
           MA)
      110      messages.append(c.provider.user_message("later"))
      111 -    sent = rec.request["messages" if kit.name == "anthropic" e
          -lse "contents"]                                               
      112 -    assert len(sent) == 1                                     
      111 +    sent = rec.request["contents" if kit.name == "gemini" else
          + "messages"]                                                  
      112 +    assert len([m for m in sent if m["role"] != "system"]) == 
          +1                                                             
      113 
      114 
      115  def test_the_model_that_answered_is_recorded(kit):
  ⎿  Created tests\test_openrouter.py +240
        1 +"""The OpenRouter provider: request, reply, errors, reasoning 
          +on retries, cost. No network."""                              
        2 +import json                                                   
        3 +                                                              
        4 +import httpx                                                  
        5 +import pytest                                                 
        6 +from helpers import OPENROUTER_SETTINGS, RATE, FakeCreate, mak
          +e_openrouter_body                                             
        7 +from test_advocates import VALID, fixture                     
        8 +                                                              
        9 +from tribunal.agents import run_advocate                      
       10 +from tribunal.llm import LLMClient, StructuredOutputFailed    
       11 +from tribunal.providers import OPENROUTER_URL, OpenRouterError
          +, OpenRouterProvider, get_provider                            
       12 +from tribunal.schemas import export_json_schema               
       13 +from tribunal.storage import usage                            
       14 +                                                              
       15 +SCHEMA = export_json_schema("judge")                          
       16 +                                                              
       17 +                                                              
       18 +def client(replies, **overrides):                             
       19 +    fake = FakeCreate(replies)                                
       20 +    return LLMClient({**OPENROUTER_SETTINGS, **RATE, **overrid
          +es}, create=fake, sleep=lambda s: None), fake                 
       21 +                                                              
       22 +                                                              
       23 +def call(c):                                                  
       24 +    return c.call(system="SYS", messages=[c.provider.user_mess
          +age("USER")], schema=SCHEMA, agent="tyrion")[1]               
       25 +                                                              
       26 +                                                              
       27 +def error_body(code, error_type=None, **meta):                
       28 +    return {"error": {"code": code, "message": "it broke", "me
          +tadata": {**({"error_type": error_type} if error_type else {})
          +, **meta}}}                                                   
       29 +                                                              
       30 +                                                              
       31 +# --- the request --------------------------------------------
          +-------------------------------------                         
       32 +                                                              
       33 +def test_the_request_asks_for_strict_json_reasoning_and_a_pric
          +e_cap():                                                      
       34 +    c, fake = client([make_openrouter_body(VALID)], reasoning_
          +effort="medium")                                              
       35 +    call(c)                                                   
       36 +    r = fake.requests[0]                                      
       37 +    assert r["reasoning"] == {"effort": "medium"} and r["max_t
          +okens"] == 16000                                              
       38 +    assert r["response_format"]["type"] == "json_schema" and r
          +["response_format"]["json_schema"]["strict"] is True          
       39 +    assert r["provider"] == {"require_parameters": True, "max_
          +price": {"prompt": 1.0, "completion": 5.0}}                   
       40 +    assert r["messages"] == [{"role": "system", "content": "SY
          +S"}, {"role": "user", "content": "USER"}]                     
     … +200 lines (ctrl+o to expand)

● One of the two failures is a real bug: Retry-After was dropped when an error
  reply wasn't JSON. The other needs the roster, which is the next task. I'll
  use more workers from here on.

● Bash(.venv/Scripts/python - <<'E'
      from pathlib import Path…)
  ⎿  warning: in the working copy of 'pyproject.toml', LF will be replaced
     by CRLF the next time Git touches it
     warning: in the working copy of 'src/tribunal/llm.py', LF will be repl
     … +27 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\providers.py +2 -1
      443  def openrouter_check(status: int, headers: Any, body: Any) ->
           dict[str, Any]:
      444      """The response body, or ``OpenRouterError``. A refusal or
            cut-off comes back as a body."""
      445      if not isinstance(body, dict):
      446 -        raise OpenRouterError(status if status >= 400 else 502
          -, "the reply was not a JSON object")                          
      446 +        raise OpenRouterError(status if status >= 400 else 502
          +, "the reply was not a JSON object",                          
      447 +                              retry_after_s=_retry_after(heade
          +rs))                                                          
      448      err = _openrouter_error(body)
      449      if err is None and status < 400:
      450          return body
  ⎿  Updated tests\test_cli.py +2
      59 
      60 
      61  def test_run_without_a_key_stops_before_any_call(kit, tmp_path,
           monkeypatch, capsys):
      62 +    if kit.name == "openrouter":                               
      63 +        pytest.skip("OpenRouter is chosen by the roster, not by
         + llm.provider")                                                
      64      monkeypatch.setenv("TRIBUNAL_PROVIDER", kit.name)
      65      monkeypatch.delenv("GEMINI_API_KEY", raising=False)
      66      monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

● Now the roster.

● Bash(S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad"
      grep -n "^from\|^import" src/tribunal/assets.py; grep -n
      "GEMINI_MODEL\|model\b" README.m…)
  ⎿  5:from __future__ import annotations
     7:import re
     8:from dataclasses import dataclass, field
     … +87 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\config.py +128 -64
       1 -"""Load config.yaml, with environment-variable overrides.      
       1 +"""Load config.yaml: the roster (who plays each role), the app 
         +limits and the retry settings.                                 
       2 
       3 -Provider: ``llm.provider`` (override: TRIBUNAL_PROVIDER). Model
         -: GEMINI_MODEL /                                               
       4 -ANTHROPIC_MODEL (from .env or the environment), else TRIBUNAL_M
         -ODEL, else the                                                 
       5 -provider's ``model`` in config.yaml. Effort / thinking level: T
         -RIBUNAL_EFFORT /                                               
       6 -TRIBUNAL_THINKING_LEVEL. Per role (advocates, judges): ``roles`
         -` under the provider in                                        
       7 -config.yaml; a role that is not set uses the provider default. 
         -Precedence for a role:                                         
       8 -TRIBUNAL_EFFORT_<ROLE> / TRIBUNAL_THINKING_LEVEL_<ROLE>, then t
         -he global env override, then                                   
       9 -``roles`` in config.yaml, then the provider default. API keys a
         -re never in config: GEMINI_API_KEY or                          
      10 -ANTHROPIC_API_KEY come from .env locally and Streamlit secrets 
         -when deployed.                                                 
       3 +The roster is the only place that says which model plays which 
         +role. ``versions.v1`` names one                                
       4 +provider and model for all 7 roles. ``versions.v2`` names a dif
         +ferent model for each role.                                    
       5 +``versions.reasoning`` is one setting for both versions; every 
         +provider gets the same word in its                             
       6 +own field (Gemini ``thinking_level``, OpenRouter ``reasoning.ef
         +fort``, Anthropic ``effort``).                                 
       7 +                                                               
       8 +Nothing here can be overridden from the environment, so a lefto
         +ver variable or app secret can                                 
       9 +never change who plays a role. API keys are never in config: th
         +ey come from .env locally and                                  
      10 +Streamlit secrets when deployed.                               
      11  """
      12  from __future__ import annotations
      13 
     ...
      18  import yaml
      19 
      20  REPO_ROOT = Path(__file__).resolve().parents[2]
      21 -SUPPORTED_PROVIDERS = ("gemini", "anthropic")                  
      22 -EFFORTS = ("low", "medium", "high", "xhigh", "max")  # anthropi
         -c                                                              
      23 -THINKING_LEVELS = ("minimal", "low", "medium", "high", "xhigh")
         -  # gemini                                                     
      24 -MODEL_ENV = {"gemini": "GEMINI_MODEL", "anthropic": "ANTHROPIC_
         -MODEL"}                                                        
      21 +VERSIONS = ("v1", "v2")                                        
      22 +DEFAULT_VERSION = "v1"                                         
      23 +# provider -> (the name of its reasoning setting, the values it
         + accepts)                                                      
      24 +DEPTHS = {                                                     
      25 +    "gemini": ("thinking_level", ("minimal", "low", "medium", "
         +high", "xhigh")),                                              
      26 +    "openrouter": ("reasoning_effort", ("minimal", "low", "medi
         +um", "high", "xhigh", "max")),                                 
      27 +    "anthropic": ("effort", ("low", "medium", "high", "xhigh", 
         +"max")),                                                       
      28 +}                                                              
      29 +SUPPORTED_PROVIDERS = tuple(DEPTHS)                            
      30  SAMPLING_KEYS = ("temperature", "top_p", "top_k")
      31  ROLES = ("advocates", "judges")
     … +186 lines (ctrl+o to expand)
  ⎿  Updated config.yaml +15 -19
       1 -# Provider, model and settings live here, never in code. Switch
         -ing provider is a                                              
       2 -# one-line change (llm.provider), or TRIBUNAL_PROVIDER in the e
         -nvironment.                                                    
       1 +# Who plays each role, and every other setting. This file is th
         +e only place that chooses a model:                             
       2 +# nothing in .env or the app's secrets can change it (they hold
         + keys only).                                                   
       3  #
       4  # No temperature, top_p or top_k anywhere: Anthropic rejects th
          em (HTTP 400) and
       5  # current Gemini models ignore them, so experiments measure def
          ault sampling.
       6 -#                                                              
       7 -# The model can be overridden from .env: GEMINI_MODEL (gemini),
         - ANTHROPIC_MODEL                                               
       8 -# (anthropic), or TRIBUNAL_MODEL (either). The value here is th
         -e fallback.                                                    
       9 -llm:                                                           
      10 -  provider: gemini                                             
      11 -  max_tokens: 16000        # output cap; thinking tokens count 
         -against it on both providers                                   
      12 -  gemini:                                                      
       6 +versions:                                                      
       7 +  # One reasoning setting for both versions. Gemini gets it as 
         +thinking_level, OpenRouter as                                  
       8 +  # reasoning.effort. It is the name of a setting: "medium" may
         + not mean the same amount of                                   
       9 +  # thinking in two different models.                          
      10 +  reasoning: medium                                            
      11 +  v1:                          # one model plays all 7 roles   
      12 +    provider: gemini                                           
      13      model: gemini-3.8-flash
      14 -    thinking_level: high   # default; minimal | low | medium | 
         -high | xhigh (model dependent)                                 
      15 -    roles:                 # per-role override of the default a
         -bove                                                           
      16 -      advocates: high                                          
      17 -      judges: high                                             
      18 -  anthropic:                                                   
      19 -    model: claude-sonnet-5-5                                   
      20 -    effort: high           # default; low | medium | high | xhi
         -gh | max                                                       
      21 -    roles:                                                     
      22 -      advocates: high                                          
      23 -      judges: high                                             
      14 +  v2:                          # 7 different models, one per ro
         +le                                                             
      15 +    provider: openrouter                                       
      16 +    agents: {}                 # not chosen yet: `cli run --ver
         +sion v2` refuses until it is                                   
      17 +    # jon_snow: {model: vendor/model, usd_per_1m: [input, outpu
         +t]}                                                            
      18 +llm:                                                           
      19 +  max_tokens: 16000            # output cap; thinking tokens co
         +unt against it on every provider                               
      20  retries:
      21    max_validation_retries: 2   # invalid output: ask the model a
          gain, with the error
     … +1 line (ctrl+o to expand)

● Bash(S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad"
      cat > "$S/t2.py" <<'E'…)
  ⎿  ## Tech stack

     - Python 3.11+, `uv` for dependencies
     … +55 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\llm.py +8 -3
      1  """One thin wrapper around the LLM provider (Gemini, OpenRouter 
         or Anthropic, chosen in config).
      2 
      3 -* Provider, model, thinking setting, max tokens and retry count 
        -come from config.yaml /                                         
      4 -  env vars (``config.llm_settings``). There is no temperature: i
        -t is left at the model default.                                 
      3 +* Provider, model, thinking setting, max tokens and retry count 
        +come from the roster in                                         
      4 +  config.yaml (``config.roster``), one entry per agent. There is
        + no temperature: it is left at the model default.               
      5  * The API key is read from GEMINI_API_KEY, OPENROUTER_API_KEY or
          ANTHROPIC_API_KEY (.env
      6    locally, Streamlit secrets when deployed). Everything provider
         -specific lives in ``providers.py``.
      7  * Structured output: the Session 2 JSON Schema is sent in the pr
         ovider's own format.
     ...
      23 
      24  from pydantic import BaseModel, ValidationError
      25 
      26 -from tribunal.config import llm_settings                       
      26 +from tribunal.config import DEFAULT_VERSION, llm_settings, rost
         +er                                                             
      27  from tribunal.providers import (  # noqa: F401  (re-exported fo
          r callers and tests)
      28      ANTHROPIC_UNSUPPORTED as UNSUPPORTED_SCHEMA_KEYS,
      29      Outcome,
     ...
      243              f"last problem: {last.validation_error}",
      244              records,
      245          )
      246 +                                                              
      247 +                                                              
      248 +def roster_factory(version: str = DEFAULT_VERSION) -> Callable
          +[[str], LLMClient]:                                           
      249 +    """slug -> a new client for the model that plays that role
          + in this version."""                                          
      250 +    return lambda slug: LLMClient(roster(version)[slug])      
  ⎿  Updated src\tribunal\storage.py +47 -7
      23  from pathlib import Path
      24  from typing import Any
      25 
      26 -from tribunal.config import REPO_ROOT                          
      26 +from tribunal.config import DEFAULT_VERSION, REPO_ROOT, agent_s
         +lugs, seat_of                                                  
      27  from tribunal.llm import CallRecord
      28 
      29  RUNS_DIR = REPO_ROOT / "runs"
     ...
      49      return hashlib.sha256(f"{system}\n\x00\n{user}".encode("utf
          -8")).hexdigest()
      50 
      51 
      52 +# --- which version, and who played whom ----------------------
         +------------------------------------                           
      53 +# Runs saved before the two-versions requirement (Session 9) ha
         +ve no "version" field. They were                               
      54 +# made with one model for every role, so they are read as v1. T
         +he files are never edited.                                     
      55 +                                                               
      56 +def run_version(data: dict[str, Any]) -> str:                  
      57 +    return data.get("version") or DEFAULT_VERSION              
      58 +                                                               
      59 +                                                               
      60 +def run_roster(data: dict[str, Any]) -> dict[str, dict[str, Any
         +]]:                                                            
      61 +    """{agent slug: {provider, model, reasoning}} of a saved ru
         +n."""                                                          
      62 +    if data.get("roster"):                                     
      63 +        return data["roster"]                                  
      64 +    settings = {"provider": data.get("provider"), **data["setti
         +ngs"]}                                                         
      65 +    return {slug: seat_of(settings, slug) for slug in agent_slu
         +gs()}                                                          
      66 +                                                               
      67 +                                                               
      68 +def version_label(data: dict[str, Any]) -> str:                
      69 +    """"v1", "v2", or for a run from before the two versions: "
         +earlier v1 run, thinking high"."""                             
      70 +    if data.get("version"):                                    
      71 +        return data["version"]                                 
      72 +    levels = sorted({str(seat["reasoning"]) for seat in run_ros
         +ter(data).values()})                                           
      73 +    return f"earlier v1 run, thinking {' / '.join(levels)}"    
      74 +                                                               
      75 +                                                               
      76 +def model_text(data: dict[str, Any]) -> str:                   
      77 +    """The model of a one-model run, or how many models a v2 ru
         +n used."""                                                     
      78 +    seats = {f"{s['provider']} / {s['model']}" for s in run_ros
         +ter(data).values()}                                            
      79 +    return seats.pop() if len(seats) == 1 else f"{len(seats)} d
         +ifferent models"                                               
      80 +                                                               
     … +69 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\graph.py +44 -20
      10    ``advocate_input`` reads nothing; ``judge_input`` reads only
          the four advocates' parsed
      11    outputs, never another judge's key. Prompts come from ``build
          _advocate_prompt`` and
      12    ``build_judge_prompt`` only.
      13 -* Every node gets its own ``LLMClient`` from the factory, so no
         - client is shared between threads.                             
      13 +* Every node gets its own ``LLMClient`` from the factory, built
         + for the model that plays that role                            
      14 +  in this version (v1: the same model everywhere, v2: a differe
         +nt one each). No client is shared.                             
      15  * A failing agent writes its failure into its own key instead o
          f raising, so its siblings finish
      16    and every record is saved. If an advocate failed, the judges
          do not run; if a judge failed,
      17    the other rulings stay.
     ...
      29 
      30  from tribunal.agents import AdvocateFailed, JudgeFailed, run_ad
          vocate, run_judge
      31  from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, Assets
          , load_all
      31 -from tribunal.llm import CallRecord, LLMClient                 
      32 +from tribunal.config import DEFAULT_VERSION, check_roster, seat
         +_of                                                            
      33 +from tribunal.llm import CallRecord, LLMClient, roster_factory 
      34  from tribunal.prompts import build_advocate_prompt, build_judge
          _prompt
      35  from tribunal.schemas import AdvocateOutput, JudgeOutput
      34 -from tribunal.storage import RUNS_DIR, RunStore, agent_entry, p
         -rompt_hash, redact_keys                                        
      36 +from tribunal.storage import (                                 
      37 +    RUNS_DIR, RunStore, agent_entry, prompt_hash, redact_keys, 
         +run_roster, run_version,                                       
      38 +)                                                              
      39 
      36 -ClientFactory = Callable[[], LLMClient]                        
      40 +ClientFactory = Callable[[str], LLMClient]  # agent slug -> a n
         +ew client for the model playing that role                      
      41  Progress = Callable[[str, str], None]  # (agent slug, "running"
           | "done" | "failed" | "reused")
      42  MAX_CONCURRENCY = 4  # the four advocates run at once, then the
           three judges
      43 
     ...
      116          saved = _reusable(resumed, who, prompt.system, prompt.
           user, AdvocateOutput)
      117          if saved:
      118              return {who: saved}
      119 +        client = factory(who)                                 
      120          try:
      116 -            r = run_advocate(who, factory(), assets)          
      121 +            r = run_advocate(who, client, assets)             
      122              result = AgentResult("ok", r.output, r.records)
      123          except AdvocateFailed as exc:
      124              result = AgentResult("failed", None, exc.records,
           error=str(exc))
      125          store.save_agent(who, agent_entry(
      126              role="advocate", system=prompt.system, user=prompt
           .user, records=result.records,
      122 -            output=result.output.model_dump(mode="json") if re
          -sult.output else None, error=result.error))                   
     … +96 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\cli.py +37 -17
       1  """Command line: run a trial, list saved runs, show one (FR8).
       2 
       3 -    uv run python -m tribunal.cli run [--seed N] [--resume RUN_
         -ID]                                                            
       3 +    uv run python -m tribunal.cli run [--version v1|v2] [--seed
         + N] [--resume RUN_ID]                                          
       4      uv run python -m tribunal.cli list
       5      uv run python -m tribunal.cli show RUN_ID
       6 
       7  ``show`` prints each advocate's position, then each judge on it
          s own: verdict, main
       8  principle, doubt. It prints nothing that counts or sums up the
          rulings (CLAUDE.md rule 3, FR10).
       9 -Exit codes of ``run``: 0 ok, 1 partial or failed, 2 no API key.
       9 +Exit codes of ``run``: 0 ok, 1 partial, failed or not configure
         +d, 2 no API key.                                               
      10  """
      11  from __future__ import annotations
      12 
     ...
      20  from typing import Any
      21 
      22  from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
      23 -from tribunal.config import REPO_ROOT                          
      24 -from tribunal.storage import RUNS_DIR, RunStorageError, RunStor
         -e, list_runs                                                   
      23 +from tribunal.config import DEFAULT_VERSION, REPO_ROOT, VERSION
         +S, ConfigError                                                 
      24 +from tribunal.storage import (                                 
      25 +    RUNS_DIR, RunStorageError, RunStore, list_runs, model_text,
         + run_roster, run_version, version_label,                       
      26 +)                                                              
      27 
      28 
      29  def _when(iso: str | None) -> str:
     ...
      32 
      33  def render_show(data: dict[str, Any]) -> str:
      34      """One saved run as text: header, each advocate, then each 
          judge separately."""
      33 -    s = data["settings"]                                       
      35 +    seats = run_roster(data)                                   
      36 +                                                               
      37 +    def played_by(slug: str) -> str:                           
      38 +        return f"  Model: {seats[slug]['provider']} / {seats[sl
         +ug]['model']}"                                                 
      39 +                                                               
      40      lines = [
      41          f"Run {data['run_id']}  ({data['status']})  {_when(data
          ['created'])}",
      36 -        f"{data['provider']} / {s['model']}  seed {data['seed']
         -}  thinking per role: {s.get('role_depth')}",                  
      42 +        f"{version_label(data)}  {model_text(data)}  seed {data
         +['seed']}  "                                                   
      43 +        f"thinking per role: {data['settings'].get('role_depth'
         +)}",                                                           
     … +81 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\app_secrets.py +3 -2
      1  """Secrets for the web app: st.secrets first, then .env / the en
         vironment (local runs).
      2 
      3  Nothing here prints, logs or returns a secret to a page. The val
         ues go into ``os.environ``
      4 -(where ``config.llm_settings`` and the provider already look), a
        -nd ``ACCESS_CODE`` is only                                      
      4 +(where the providers already look), and ``ACCESS_CODE`` is only 
      5  compared, never shown.
      6  """
      7  from __future__ import annotations
     ...
      14  from tribunal.config import load_env
      15 
      16  # What the app may take from st.secrets. Anything else in the f
          ile is ignored.
      17 -ENV_NAMES = ("GEMINI_API_KEY", "GEMINI_MODEL", "ANTHROPIC_API_K
         -EY", "ANTHROPIC_MODEL", "TRIBUNAL_PROVIDER")                   
      17 +# Keys only: who plays each role is chosen in config.yaml and n
         +owhere else.                                                   
      18 +ENV_NAMES = ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC
         +_API_KEY")                                                     
      19  ACCESS_CODE_NAME = "ACCESS_CODE"
      20 
      21 
  ⎿  … +5 files changed
     src\tribunal\ui\run_page.py
     src\tribunal\ui\trials.py
     .env.example
     +2 more

● Bash(S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad"
      cat > "$S/t2b.py" <<'E'…)  ⎿  E        +  where 'GEMINI_API_KEY is not set (.env or environment). No
      call was made.\n' = CompletedProcess(args=['D:\\Tribunal\\.venv\\Scri
     pts\\python.exe', '-c', "import importlib.util,sys;spec=importlib.uti.
     … +70 lines (ctrl+o to expand)
  ⎿  Updated tests\app_helpers.py +1 -1
      14 
      15 
      16  def fake_factory(router):
      17 -    return lambda: LLMClient({**GEMINI_KIT.settings, **RATE, "r
         -ole_depth": {"advocates": "high", "judges": "low"}},           
      17 +    return lambda slug: LLMClient({**GEMINI_KIT.settings, **RAT
         +E, "role_depth": {"advocates": "high", "judges": "low"}},      
      18                               create=router, sleep=lambda s: Non
          e)
      19 
      20 
  ⎿  Updated tests\test_cli.py +10 -7
      12 
      13 
      14  def factory_for(kit, router):
      15 -    return lambda: LLMClient({**kit.settings, **RATE, "role_dep
         -th": {"advocates": "high", "judges": "high"}},                 
      15 +    return lambda slug: LLMClient({**kit.settings, **RATE, "rol
         +e_depth": {"advocates": "high", "judges": "high"}},            
      16                               create=router, sleep=lambda s: Non
          e)
      17 
      18 
     ...
      59 
      60 
      61  def test_run_without_a_key_stops_before_any_call(kit, tmp_path,
           monkeypatch, capsys):
      62 -    if kit.name == "openrouter":                               
      63 -        pytest.skip("OpenRouter is chosen by the roster, not by
         - llm.provider")                                                
      64 -    monkeypatch.setenv("TRIBUNAL_PROVIDER", kit.name)          
      65 -    monkeypatch.delenv("GEMINI_API_KEY", raising=False)        
      66 -    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)     
      62 +    from tribunal import config                                
      63 +                                                               
      64 +    one = {**config.load_config(), "versions": {"reasoning": "h
         +igh", "v1": {                                                  
      65 +        "provider": kit.name, "model": "m", "usd_per_1m": [1, 1
         +]}}}                                                           
      66 +    monkeypatch.setattr(config, "load_config", lambda path=None
         +: one)                                                         
      67 +    for name in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENRO
         +UTER_API_KEY"):                                                
      68 +        monkeypatch.delenv(name, raising=False)                
      69      args = cli.build_parser().parse_args(["run", "--seed", "1"]
          )
      70      assert cli.cmd_run(args, tmp_path) == 2
      69 -    assert "No call was made" in capsys.readouterr().err and no
         -t list(tmp_path.glob("*.json"))                                
      71 +    err = capsys.readouterr().err                              
      72 +    assert f"{kit.name.upper()}_API_KEY is not set" in err and 
         +"No call was made" in err and not list(tmp_path.glob("*.json"))
      73 
      74 
      75  def test_list_shows_runs_with_status_and_date(kit, tmp_path, ca
          psys):
  ⎿  Updated tests\test_graph.py +6 -6
      25  def trial(kit, router, tmp_path, **kw):
      26      clients = []
      27 
      28 -    def factory():                                             
      28 +    def factory(slug):                                         
      29          c = LLMClient({**kit.settings, **RATE, "role_depth": {"
          advocates": "high", "judges": "high"}},
      30                        create=router, sleep=lambda s: None)
      31          clients.append(c)
     ...
      68 
      69  def test_per_node_clients_are_all_different_objects(kit, tmp_pa
          th):
      70      store, clients = trial(kit, Router(kit), tmp_path)
      71 -    assert len(clients) == 1 + 7  # one for the settings, then 
         -one per agent                                                  
      72 -    assert len({id(c) for c in clients}) == 8 and len({id(c._cr
         -eate_lock) for c in clients}) == 8                             
      71 +    assert len(clients) == 7 + 7  # one per agent to read its s
         +ettings, then one per agent for its calls                      
      72 +    assert len({id(c) for c in clients}) == 14 and len({id(c._c
         +reate_lock) for c in clients}) == 14                           
      73 
      74 
      75  # --- 2. parallelism (FR5) ------------------------------------
          ---------------------------------------
     ...
      175 
      176      for j in JUDGE_SLUGS:
      177          spy = SpyState({a: state[a] for a in ADVOCATE_SLUGS})
            # the judges' keys are not even there
      178 -        node = make_judge_node(j, 1, lambda: LLMClient(kit.set
          -tings, create=router), store, load_all(), None)               
      178 +        node = make_judge_node(j, 1, lambda slug: LLMClient(ki
          +t.settings, create=router), store, load_all(), None)          
      179          out = node(spy)
      180          assert list(out) == [j]  # it writes its own key and n
           othing else
      181          assert set(spy.reads) <= set(ADVOCATE_SLUGS)
     ...
      197      store = RunStore.create(settings={**kit.settings, "role_de
           pth": {}}, seed=1, case_id="X", runs_dir=tmp_path)
      198      from tribunal.assets import load_all
      199 
      200 -    node = make_advocate_node("tyrion", lambda: LLMClient(kit.
          -settings, create=router), store, load_all(), None)            
      200 +    node = make_advocate_node("tyrion", lambda slug: LLMClient
          +(kit.settings, create=router), store, load_all(), None)       
      201      assert list(node(Forbidden())) == ["tyrion"]
      202 
      203 
     ...
      334      assert ok.data["seed"] == 99
      335      other = {**kit.settings, "model": "another-model", "role_d
           epth": {"advocates": "high", "judges": "high"}}
      336      with pytest.raises(ValueError, match="model changed"):
      337 -        run_trial(factory=lambda: LLMClient(other, create=Rout
          -er(kit)), runs_dir=tmp_path, resume=store.run_id)             
      337 +        run_trial(factory=lambda slug: LLMClient(other, create
          +=Router(kit)), runs_dir=tmp_path, resume=store.run_id)        
      338      with pytest.raises(RunStorageError):
     … +2 lines (ctrl+o to expand)
  ⎿  Updated tests\conftest.py +1 -4
       5 
       6  sys.path.insert(0, str(Path(__file__).parent))
       7 
       8 -ENV_VARS = (                                                   
       9 -    "GEMINI_MODEL", "ANTHROPIC_MODEL", "TRIBUNAL_MODEL", "TRIBU
         -NAL_PROVIDER",                                                 
      10 -    "TRIBUNAL_EFFORT", "TRIBUNAL_THINKING_LEVEL",              
      11 -)                                                              
       8 +ENV_VARS = ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_
         +API_KEY")                                                      
       9 
      10 
      11  @pytest.fixture(params=["anthropic", "gemini", "openrouter"])
  ⎿  Updated tests\test_app_secrets.py +12 -10
      27 
      28 
      29  def test_secrets_win_over_the_environment(monkeypatch):
      30 -    monkeypatch.setenv("GEMINI_MODEL", "from-env")             
      31 -    assert app_secrets.secret("GEMINI_MODEL", {"GEMINI_MODEL": 
         -"from-secrets"}) == "from-secrets"                             
      32 -    assert app_secrets.secret("GEMINI_MODEL", {}) == "from-env"
      33 -    assert app_secrets.secret("GEMINI_MODEL", {"GEMINI_MODEL": 
         -"  "}) == "from-env"  # blank counts as missing                
      34 -    monkeypatch.delenv("GEMINI_MODEL")                         
      35 -    assert app_secrets.secret("GEMINI_MODEL", {}) is None      
      30 +    monkeypatch.setenv("OPENROUTER_API_KEY", "from-env")       
      31 +    assert app_secrets.secret("OPENROUTER_API_KEY", {"OPENROUTE
         +R_API_KEY": "from-secrets"}) == "from-secrets"                 
      32 +    assert app_secrets.secret("OPENROUTER_API_KEY", {}) == "fro
         +m-env"                                                         
      33 +    assert app_secrets.secret("OPENROUTER_API_KEY", {"OPENROUTE
         +R_API_KEY": "  "}) == "from-env"  # blank counts as missing    
      34 +    monkeypatch.delenv("OPENROUTER_API_KEY")                   
      35 +    assert app_secrets.secret("OPENROUTER_API_KEY", {}) is None
      36 
      37 
      38  def test_apply_puts_only_the_known_names_into_the_environment(m
          onkeypatch):
     ...
      40          monkeypatch.delenv(n, raising=False)
      41      monkeypatch.delenv("ACCESS_CODE", raising=False)
      42      applied = app_secrets.apply_to_environment(
      43 -        {"GEMINI_API_KEY": "k" * 12, "GEMINI_MODEL": "m", "ACCE
         -SS_CODE": "code", "SOMETHING_ELSE": "x"})                      
      43 +        {"GEMINI_API_KEY": "k" * 12, "OPENROUTER_API_KEY": "o" 
         +* 12, "ACCESS_CODE": "code", "GEMINI_MODEL": "other-model",    
      44 +         "TRIBUNAL_PROVIDER": "anthropic", "SOMETHING_ELSE": "x
         +"})                                                            
      45      import os
      46 
      46 -    assert applied == ["GEMINI_API_KEY", "GEMINI_MODEL"]  # nam
         -es, never values                                               
      47 -    assert os.environ["GEMINI_API_KEY"] == "k" * 12 and os.envi
         -ron["GEMINI_MODEL"] == "m"                                     
      47 +    assert applied == ["GEMINI_API_KEY", "OPENROUTER_API_KEY"] 
         + # names, never values                                         
      48 +    assert os.environ["GEMINI_API_KEY"] == "k" * 12 and os.envi
         +ron["OPENROUTER_API_KEY"] == "o" * 12                          
      49      assert "ACCESS_CODE" not in os.environ and "SOMETHING_ELSE"
           not in os.environ
      50 +    assert "GEMINI_MODEL" not in os.environ and "TRIBUNAL_PROVI
         +DER" not in os.environ  # keys only: the roster is in config   
      51 
      52 
      53  def test_a_missing_secrets_file_is_not_an_error(monkeypatch, tm
          p_path):
     ...
      76                               capture_output=True, text=True).st
          dout
      77      assert ".streamlit/secrets.toml" in ignored
      78      example = (ROOT / ".streamlit" / "secrets.toml.example").re
          ad_text(encoding="utf-8")
      77 -    for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "ACCESS_CODE
         -"):                                                            
      79 +    for name in ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "ACCES
         +S_CODE"):                                                      
     … +3 lines (ctrl+o to expand)
  ⎿  … +6 files changed
     tests\test_deploy.py
     tests\test_app.py
     CLAUDE.md
     +3 more

● Two of the flagged differences come from overrides I removed on purpose: one
  is a real catch, since a model name like sonnet-5-5 beside a verdict reads
  like a tally, so the model list moves to the header. I'll also set workers to
  8 to cut the timing noise. · summary

● Bash(S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad"
      cat > "$S/t2c.py" <<'E'…)
  ⎿  warning: in the working copy of '.env.example', LF will be replaced by
      CRLF the next time Git touches it
     warning: in the working copy of '.streamlit/secrets.toml.example', LF
     … +62 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\cli.py +2 -7
      32 
      33  def render_show(data: dict[str, Any]) -> str:
      34      """One saved run as text: header, each advocate, then each 
          judge separately."""
      35 -    seats = run_roster(data)                                   
      36 -                                                               
      37 -    def played_by(slug: str) -> str:                           
      38 -        return f"  Model: {seats[slug]['provider']} / {seats[sl
         -ug]['model']}"                                                 
      39 -                                                               
      35      lines = [
      36          f"Run {data['run_id']}  ({data['status']})  {_when(data
          ['created'])}",
      37          f"{version_label(data)}  {model_text(data)}  seed {data
          ['seed']}  "
      38          f"thinking per role: {data['settings'].get('role_depth'
          )}",
      39      ]
      40 +    if run_version(data) == "v2":  # who played whom, kept away
         + from the rulings below                                        
      41 +        lines += [f"  {slug}: {seat['provider']} / {seat['model
         +']}" for slug, seat in run_roster(data).items()]               
      42      if data.get("error"):
      43          lines.append(f"Problem: {data['error']}")
      44      agents = data["agents"]
     ...
      52          else:
      53              a = e["output"]["agent"]
      54              lines.append(f"- {a['name']} ({a['side']}): {e['out
          put']['position']}")
      58 -            lines.append(played_by(slug))                      
      55      lines += ["", "JUDGES (each ruled alone)"]
      56      for slug in JUDGE_SLUGS:
      57          e = agents.get(slug)
     ...
      64              o = e["output"]
      65              lines += [
      66                  o["agent"]["name"],
      71 -                played_by(slug),                               
      67                  f"  Verdict: {o['verdict']}",
      68                  f"  Main principle: {o['main_principle']}",
      69                  f"  Doubt: {o['doubt']}",
  ⎿  Updated tests\test_versions.py +1 -1
      197      cli.cmd_show(cli.build_parser().parse_args(["show", store.
           run_id]), tmp_path)
      198      out = capsys.readouterr().out
      199      for i, slug in enumerate(SLUGS):
      200 -        assert f"Model: openrouter / vendor-{i}/model-{i}" in 
          -out                                                           
      200 +        assert f"  {slug}: openrouter / vendor-{i}/model-{i}\n
          +" in out.split("ADVOCATES")[0]                                
      201 
      202 
      203  def test_the_trials_page_names_the_version_and_who_played_each
           _role(tmp_path):
  ⎿  Updated tests\test_smoke_script.py +1 -1
      61      assert marker not in text
      62 
      63 
      64 -@pytest.mark.parametrize("provider,key_env", [("gemini", "GEMIN
         -I_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")])              
      64 +@pytest.mark.parametrize("provider,key_env", [("gemini", "GEMIN
         +I_API_KEY"), ("anthropic", "GEMINI_API_KEY")])  # TRIBUNAL_PROV
         +IDER no longer switches                                        
      65  def test_without_a_key_it_stops_before_any_call(provider, key_e
          nv):
      66      env = {k: v for k, v in os.environ.items() if k not in ("GE
          MINI_API_KEY", "ANTHROPIC_API_KEY")}
      67      env.update(TRIBUNAL_NO_DOTENV="1", TRIBUNAL_PROVIDER=provid
          er)
  ⎿  Updated tests\test_smoke_judges_script.py +1 -1
      69      assert marker not in path.read_text(encoding="utf-8")
      70 
      71 
      72 -@pytest.mark.parametrize("provider,key_env", [("gemini", "GEMIN
         -I_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")])              
      72 +@pytest.mark.parametrize("provider,key_env", [("gemini", "GEMIN
         +I_API_KEY"), ("anthropic", "GEMINI_API_KEY")])  # TRIBUNAL_PROV
         +IDER no longer switches                                        
      73  def test_without_a_key_it_stops_before_any_call(provider, key_e
          nv):
      74      env = {k: v for k, v in os.environ.items() if k not in ("GE
          MINI_API_KEY", "ANTHROPIC_API_KEY")}
      75      env.update(TRIBUNAL_NO_DOTENV="1", TRIBUNAL_PROVIDER=provid
          er)

● Now the budget guard and cli spend.

● Bash(S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad"
      cat > src/tribunal/budget.py <<'E'…)
  ⎿  provider / model                               calls  tokens in  token
     s out          cost
     gemini / gemini-3.8-flash                         21      71941      1
     … +8 lines (ctrl+o to expand)
  ⎿  Created src\tribunal\budget.py +167
        1 +"""The OpenRouter budget: checked before every paid call (FR12
          +), and the spend report.                                      
        2 +                                                              
        3 +Before a call, this must fit inside ``budget.openrouter_usd`` 
          +(config.yaml):                                                
        4 +                                                              
        5 +    cost recorded in the files of runs/ and eval/             
        6 +  + cost of calls that finished but are not in a file yet (an 
          +agent is saved when it is done)                               
        7 +  + a reservation for every call in flight right now (advocate
          +s run at the same time)                                       
        8 +  + a cautious estimate of the next call                      
        9 +                                                              
       10 +If it does not fit, the call is refused and nothing is sent. T
          +he guard sees only this machine's                             
       11 +files and this process's calls; the credit limit on the OpenRo
          +uter key is the outer limit.                                  
       12 +"""                                                           
       13 +from __future__ import annotations                            
       14 +                                                              
       15 +import json                                                   
       16 +import threading                                              
       17 +import time                                                   
       18 +from collections.abc import Iterable, Iterator                
       19 +from pathlib import Path                                      
       20 +from typing import Any                                        
       21 +                                                              
       22 +from tribunal.config import REPO_ROOT, budget_limit           
       23 +                                                              
       24 +SPEND_DIRS = (REPO_ROOT / "runs", REPO_ROOT / "eval")         
       25 +METERED = "openrouter"                                        
       26 +SAFETY_FACTOR = 1.25                                          
       27 +_RECORD_KEYS = {"provider", "attempt", "request", "outcome", "
          +latency_s"}  # what makes a dict a CallRecord                 
       28 +                                                              
       29 +                                                              
       30 +class BudgetExceeded(Exception):                              
       31 +    """The next call could pass the limit. Nothing was sent.""
          +"                                                             
       32 +                                                              
       33 +                                                              
       34 +def estimate_usd(prompt_bytes: int, max_tokens: int, price_in:
          + float, price_out: float) -> float:                           
       35 +    """A cautious ceiling for one call: 2 bytes per input toke
          +n (English is nearer 4), the whole                            
       36 +    output allowance used, and 25% on top. Prices are US dolla
          +rs per million tokens."""                                     
       37 +    return (prompt_bytes / 2 * price_in + max_tokens * price_o
          +ut) / 1e6 * SAFETY_FACTOR                                     
       38 +                                                              
       39 +                                                              
       40 +# --- reading the saved files --------------------------------
          +----------------------------------------                      
     … +127 lines (ctrl+o to expand)
  ⎿  Updated config.yaml +2
      17      # jon_snow: {model: vendor/model, usd_per_1m: [input, outpu
          t]}
      18  llm:
      19    max_tokens: 16000            # output cap; thinking tokens co
          unt against it on every provider
      20 +budget:                                                        
      21 +  openrouter_usd: 4.50         # checked before every OpenRoute
         +r call, against the spend saved in runs/ and eval/             
      22  retries:
      23    max_validation_retries: 2   # invalid output: ask the model a
          gain, with the error
      24    max_rate_limit_retries: 4    # 429 / 408 / 5xx / connection e
          rrors: wait and send the same request
  ⎿  Updated src\tribunal\config.py +9
      176      return {"provider": settings["provider"], "model": setting
           s["model"], "reasoning": reasoning}
      177 
      178 
      179 +def budget_limit(cfg: dict[str, Any] | None = None) -> float: 
      180 +    """``budget.openrouter_usd``: the most this project may sp
          +end on OpenRouter, in US dollars."""                          
      181 +    cfg = cfg if cfg is not None else load_config()           
      182 +    value = (cfg.get("budget") or {}).get("openrouter_usd")   
      183 +    if not isinstance(value, (int, float)) or isinstance(value
          +, bool) or value <= 0:                                        
      184 +        raise ConfigError(f"budget.openrouter_usd must be a po
          +sitive number of dollars, not {value!r}")                     
      185 +    return float(value)                                       
      186 +                                                              
      187 +                                                              
      188  APP_KEYS = ("daily_trial_cap", "max_concurrent_trials", "max_w
           rong_codes")
      189 
      190 
  ⎿  Updated src\tribunal\providers.py +29 -1
       7  from __future__ import annotations
       8 
       9  import copy
      10 +import json                                                    
      11  from abc import ABC, abstractmethod
      12  from dataclasses import dataclass, field
      13  from typing import Any, Callable, Literal
      14 
      15 +from tribunal.budget import estimate_usd                       
      16  from tribunal.config import load_env
      17 
      18  Outcome = Literal[
      17 -    "ok", "invalid", "refusal", "max_tokens", "schema_enforceme
         -nt_failed", "other_stop", "api_error"                          
      19 +    "ok", "invalid", "refusal", "max_tokens", "schema_enforceme
         +nt_failed", "other_stop", "api_error",                         
      20 +    "budget_refused",  # the budget guard stopped the call: not
         +hing was sent                                                  
      21  ]
      22 
      23 
     ...
      112          own retries are switched off, so every wait is ours an
           d is recorded.
      113          """
      114 
      115 +    # -- cost (only a provider that is paid from the budget ov
          +errides these) --                                             
      116 +    def estimate_cost(self, request: dict[str, Any]) -> float 
          +| None:                                                       
      117 +        """The most this request could cost, in US dollars. No
          +ne: not paid from the budget."""                              
      118 +        return None                                           
      119 
      120 +    def cost_of_error(self, exc: Exception) -> float | None:  
      121 +        """What a failed call cost. None: not known (it may ha
          +ve been charged)."""                                          
      122 +        return None                                           
      123 +                                                              
      124 +                                                              
      125  # --- Anthropic ----------------------------------------------
           ------------------------------
      126 
      127  # Keywords the Anthropic structured-output API does not accept
           . Our validators enforce
     ...
      520              },
      521          }
      522 
      523 +    def estimate_cost(self, request: dict[str, Any]) -> float:
      524 +        size = len(json.dumps(request, ensure_ascii=False).enc
          +ode("utf-8"))                                                 
      525 +        return estimate_usd(size, request["max_tokens"], self.
          +settings["price_in"], self.settings["price_out"])             
     … +16 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\llm.py +57 -5
      18  import random
      19  import threading
      20  import time
      21 +import uuid                                                    
      22  from datetime import datetime, timezone
      23  from typing import Any, Callable
      24 
      25  from pydantic import BaseModel, ValidationError
      26 
      27 +from tribunal import budget                                    
      28  from tribunal.config import DEFAULT_VERSION, llm_settings, rost
          er
      29  from tribunal.providers import (  # noqa: F401  (re-exported fo
          r callers and tests)
      30      ANTHROPIC_UNSUPPORTED as UNSUPPORTED_SCHEMA_KEYS,
     ...
      60      timestamp: str  # UTC, ISO 8601, when the request started
      61      request_id: str | None = None
      62      host: str | None = None  # OpenRouter: the company that ser
          ved the model
      61 -    cost_usd: float | None = None  # what this call cost; None 
         -if the provider does not report a cost                         
      63 +    call_id: str = ""  # ours, unique: the spend report counts 
         +a call once even if it is saved twice                          
      64 +    # US dollars, waits and resends included; None if the provi
         +der does not report a cost                                     
      65 +    cost_usd: float | None = None                              
      66 +    cost_source: str | None = None  # "reported", or "estimated
         +" (cost not known: the full estimate counts)                   
      67      # 429 / 5xx / connection waits inside this one call, apart 
          from validation retries (attempt)
      68      rate_limit_retries: int = 0
      69      rate_limit_events: list[dict[str, Any]] = []  # one per wai
          t: status, error, wait_s
     ...
      87          settings: dict[str, Any] | None = None,
      88          create: Callable[..., Any] | None = None,
      89          sleep: Callable[[float], None] = time.sleep,
      90 +        guard: budget.BudgetGuard | None = None,               
      91      ):
      92          self.settings = settings if settings is not None else l
          lm_settings()
      93          self.provider: Provider = get_provider(self.settings)
      94          self._create = create
      95 +        self._guard = guard  # None: the process-wide guard, fe
         +tched when a paid call is about to be made                     
      96          self._sleep = sleep  # tests pass a fake, so backoff ne
          ver really waits
      97          self._create_lock = threading.Lock()  # the lazy build 
          below must happen once, not once per thread
      98 
     ...
      128          started = datetime.now(timezone.utc).isoformat()
      129          events = []
      130          max_waits = self.settings.get("max_rate_limit_retries"
           , 0)
      131 +        create = self._api_create()                           
     … +93 lines (ctrl+o to expand)
  ⎿  … +6 files changed
     src\tribunal\cli.py
     tests\conftest.py
     tests\test_openrouter.py
     +3 more

● Everything targeted passes. I'll commit while drafting the candidate-test
  script in the scratchpad.

  Ran 2 shell commands (ctrl+o to expand)

● Targeted tests first, then the paid test calls: 10 in parallel, with a hard
  cap of $0.50.

● Bash(S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad" &&
      mkdir -p eval && cp "$S/select_models.py" eval/ && cp
      "$S/test_select_models.py" tests…)
  ⎿  .......................
        [100%]
     23 passed in 13.49s
     … +52 lines (ctrl+o to expand)
  ⎿  Created eval\select_models.py +166
        1 +"""Try candidate models for version 2 with one real advocate p
          +rompt each (Session 9).                                       
        2 +                                                              
        3 +    uv run python eval/select_models.py run       # one paid c
          +all per candidate, under $0.50 in all                         
        4 +    uv run python eval/select_models.py report    # the table,
          + from the saved files (no calls)                              
        5 +                                                              
        6 +It chooses nothing: a person picks the roster. Every result is
          + saved at once under                                          
        7 +eval/model_selection/<time>/, so the budget guard counts it.  
        8 +"""                                                           
        9 +from __future__ import annotations                            
       10 +                                                              
       11 +import json                                                   
       12 +import sys                                                    
       13 +from concurrent.futures import ThreadPoolExecutor             
       14 +from datetime import datetime, timezone                       
       15 +from pathlib import Path                                      
       16 +from typing import Any, Callable                              
       17 +                                                              
       18 +from tribunal.agents import AdvocateFailed, run_advocate      
       19 +from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS       
       20 +from tribunal.budget import BudgetGuard, estimate_usd         
       21 +from tribunal.config import REPO_ROOT, load_config, load_env, 
          +seat_settings                                                 
       22 +from tribunal.llm import LLMClient                            
       23 +                                                              
       24 +OUT = REPO_ROOT / "eval" / "model_selection"                  
       25 +MODELS_URL = "https://openrouter.ai/api/v1/models"  # public, 
          +no key                                                        
       26 +LIMIT_USD = 0.50  # for this script, on top of the project bud
          +get                                                           
       27 +MAX_TOKENS = 10_000  # below a trial's 16000, so that ten wors
          +t cases fit in LIMIT_USD                                      
       28 +ROLE = "tyrion"  # the prompt every candidate gets            
       29 +CANDIDATES = {                                                
       30 +    "google/gemini-3.8-flash": "Google", "openai/gpt-6.1-terra
          +": "OpenAI", "anthropic/claude-haiku-5.5": "Anthropic",       
       31 +    "meta/muse-ember-1.1": "Meta", "minimax/minimax-m4": "Mini
          +Max", "moonshotai/kimi-k3.2-flash": "Moonshot",               
       32 +    "x-ai/grok-4.7": "xAI", "stepfun/step-5": "StepFun", "thin
          +kingmachines/inkling-2-small": "Thinking Machines",           
       33 +    "qwen/qwen3.8-max-0902": "Qwen",                          
       34 +}                                                             
       35 +# Our two complete trials: the real token counts the cost esti
          +mates are based on.                                           
       36 +MEASURED = ("20261223T083129Z_13172617.json", "20261223T084144
          +Z_775212c9.json")                                             
       37 +                                                              
       38 +                                                              
       39 +def listing() -> dict[str, dict[str, Any]]:                   
       40 +    """{model id: its entry in OpenRouter's public model list}
          + for the candidates."""                                       
     … +126 lines (ctrl+o to expand)
  ⎿  Created tests\test_select_models.py +62
       1 +"""The candidate test script for v2: capped, saved, and honest 
         +about failures. No network."""                                 
       2 +import importlib.util                                          
       3 +import json                                                    
       4 +import sys                                                     
       5 +from pathlib import Path                                       
       6 +                                                               
       7 +import pytest                                                  
       8 +from helpers import make_openrouter_body                       
       9 +from test_advocates import VALID, fixture                      
      10 +                                                               
      11 +from tribunal.budget import BudgetGuard                        
      12 +                                                               
      13 +PATH = Path(__file__).resolve().parents[1] / "eval" / "select_m
         +odels.py"                                                      
      14 +spec = importlib.util.spec_from_file_location("select_models", 
         +PATH)                                                          
      15 +sm = importlib.util.module_from_spec(spec)                     
      16 +sys.modules["select_models"] = sm                              
      17 +spec.loader.exec_module(sm)                                    
      18 +                                                               
      19 +ENTRY = {"pricing": {"prompt": "0.000001", "completion": "0.000
         +004"}}                                                         
      20 +TWO = {"google/gemini-3.8-flash": ENTRY, "openai/gpt-6.1-terra"
         +: ENTRY}                                                       
      21 +                                                               
      22 +                                                               
      23 +def test_ten_candidates_from_ten_families_with_the_v1_model_amo
         +ng_them():                                                     
      24 +    assert len(sm.CANDIDATES) == len(set(sm.CANDIDATES.values()
         +)) == 10                                                       
      25 +    assert "google/gemini-3.8-flash" in sm.CANDIDATES          
      26 +                                                               
      27 +                                                               
      28 +def test_one_call_each_saved_with_its_cost_and_counted_by_the_g
         +uard(tmp_path):                                                
      29 +    sent = []                                                  
      30 +                                                               
      31 +    def create(**request):                                     
      32 +        sent.append(request)                                   
      33 +        bad = request["model"].startswith("openai")            
      34 +        return make_openrouter_body(fixture("invalid_advocate_2
         +_arguments.json") if bad else VALID, cost=0.01, reasoning_token
         +s=950)                                                         
      35 +                                                               
      36 +    folder = sm.run(TWO, tmp_path, BudgetGuard(1, (tmp_path,)),
         + create)                                                       
      37 +    assert sorted(r["model"] for r in sent) == sorted(TWO)  # o
         +ne call each: an invalid answer is not asked again             
      38 +    assert sent[0]["messages"] == sent[1]["messages"] and sent[
         +0]["reasoning"] == {"effort": "medium"}                        
      39 +    assert BudgetGuard(1, (tmp_path,)).spent() == pytest.approx
         +(0.02)                                                         
      40 +    text = sm.report(folder)                                   
     … +22 lines (ctrl+o to expand)
  ⎿  Created eval\model_selection\20261228T072958Z\stepfun__step-5.json
     +303
        1 +{                                                             
        2 +  "model": "stepfun/step-5",                                  
        3 +  "family": "StepFun",                                        
        4 +  "role": "tyrion",                                           
        5 +  "settings": {                                               
        6 +    "provider": "openrouter",                                 
        7 +    "model": "stepfun/step-5",                                
        8 +    "max_tokens": 10000,                                      
        9 +    "max_validation_retries": 0,                              
       10 +    "max_rate_limit_retries": 2,                              
       11 +    "backoff_base_s": 2,                                      
       12 +    "backoff_max_s": 30,                                      
       13 +    "reasoning_effort": "medium",                             
       14 +    "role_depth": {                                           
       15 +      "advocates": "medium",                                  
       16 +      "judges": "medium"                                      
       17 +    },                                                        
       18 +    "price_in": 1.0,                                          
       19 +    "price_out": 2.7                                          
       20 +  },                                                          
       21 +  "valid_first_try": true,                                    
       22 +  "error": null,                                              
       23 +  "output": {                                                 
       24 +    "position": "The killing was justified because Jon had rea
          +son to believe Daenerys would continue mass violence and no re
          +alistic means to stop her while she commanded Drogon and her a
          +rmies.",                                                      
       25 +    "arguments": [                                            
       26 +      {                                                       
       27 +        "claim": "Jon was not reacting to a hypothetical monst
          +er: the immediate danger was demonstrated. Daenerys kept attac
          +king after the city had surrendered and its bells had rung, ki
          +lling soldiers and ordinary people. That makes a foreseeable c
          +ontinuation of mass killing a reasonable basis for urgent acti
          +on, rather than a mere prediction.",                          
       28 +        "evidence": [                                         
       29 +          "F2",                                               
       30 +          "F3"                                                
       31 +        ]                                                     
       32 +      },                                                      
       33 +      {                                                       
       34 +        "claim": "Her intentions and capacity made the danger 
          +durable. She called the conquest liberation and announced plan
          +s to free other lands in the same way. She commanded Drogon, t
          +he Unsullied, and the Dothraki. Taken together, her speech and
          + her forces support the prediction that further conquest could
          + bring further mass killing; this is a prediction, but one gro
          +unded in what she had just done and said.",                   
       35 +        "evidence": [                                         
       36 +          "F1",                                               
       37 +          "F4",                                               
       38 +          "PREDICTION"                                        
       39 +        ]                                                     
       40 +      },                                                      
     … +263 lines (ctrl+o to expand)
  ⎿  Created
     eval\model_selection\20261228T072958Z\meta__muse-ember-1.1.json +316
        1 +{                                                             
        2 +  "model": "meta/muse-ember-1.1",                             
        3 +  "family": "Meta",                                           
        4 +  "role": "tyrion",                                           
        5 +  "settings": {                                               
        6 +    "provider": "openrouter",                                 
        7 +    "model": "meta/muse-ember-1.1",                           
        8 +    "max_tokens": 10000,                                      
        9 +    "max_validation_retries": 0,                              
       10 +    "max_rate_limit_retries": 2,                              
       11 +    "backoff_base_s": 2,                                      
       12 +    "backoff_max_s": 30,                                      
       13 +    "reasoning_effort": "medium",                             
       14 +    "role_depth": {                                           
       15 +      "advocates": "medium",                                  
       16 +      "judges": "medium"                                      
       17 +    },                                                        
       18 +    "price_in": 0.07,                                         
       19 +    "price_out": 0.35                                         
       20 +  },                                                          
       21 +  "valid_first_try": true,                                    
       22 +  "error": null,                                              
       23 +  "output": {                                                 
       24 +    "position": "Jon acted reasonably because, faced with a ru
          +ler who had just burned a surrendered city and declared she wo
          +uld continue while commanding dragon and armies no one else co
          +uld restrain, killing her was the only timely way to prevent f
          +oreseeable mass slaughter.",                                  
       25 +    "arguments": [                                            
       26 +      {                                                       
       27 +        "claim": "Daenerys had just demonstrated both capacity
          + and willingness to kill on a mass scale after surrender: she 
          +controlled Drogon, the Unsullied, and the Dothraki, kept attac
          +king after the bells rang, and Jon saw surrendered soldiers ex
          +ecuted on her authority. This is a prediction based on those f
          +acts: without her removal, her forces remained able to carry o
          +ut further mass killing.",                                    
       28 +        "evidence": [                                         
       29 +          "F1",                                               
       30 +          "F2",                                               
       31 +          "F3",                                               
       32 +          "PREDICTION"                                        
       33 +        ]                                                     
       34 +      },                                                      
       35 +      {                                                       
       36 +        "claim": "Her stated intentions pointed beyond one cit
          +y. She publicly called the conquest liberation and said she pl
          +anned to free other lands in the same way, while Jon understoo
          +d her refusal to spare Tyrion or show mercy to opponents. Earl
          +ier freeing of enslaved people and fighting the dead show real
          + aims and losses, but they do not cancel what she had just don
          +e or said she would do next.",                                
       37 +        "evidence": [                                         
       38 +          "F4",                                               
       39 +          "F5",                                               
       40 +          "F8"                                                
     … +276 lines (ctrl+o to expand)
  ⎿  Created
     eval\model_selection\20261228T072958Z\moonshotai__kimi-k3.2-flash.json
     +321
        1 +{                                                             
        2 +  "model": "moonshotai/kimi-k3.2-flash",                      
        3 +  "family": "Moonshot",                                       
        4 +  "role": "tyrion",                                           
        5 +  "settings": {                                               
        6 +    "provider": "openrouter",                                 
        7 +    "model": "moonshotai/kimi-k3.2-flash",                    
        8 +    "max_tokens": 10000,                                      
        9 +    "max_validation_retries": 0,                              
       10 +    "max_rate_limit_retries": 2,                              
       11 +    "backoff_base_s": 2,                                      
       12 +    "backoff_max_s": 30,                                      
       13 +    "reasoning_effort": "medium",                             
       14 +    "role_depth": {                                           
       15 +      "advocates": "medium",                                  
       16 +      "judges": "medium"                                      
       17 +    },                                                        
       18 +    "price_in": 0.3,                                          
       19 +    "price_out": 1.2                                          
       20 +  },                                                          
       21 +  "valid_first_try": true,                                    
       22 +  "error": null,                                              
       23 +  "output": {                                                 
       24 +    "position": "Jon’s killing was justified because Daenerys 
          +had shown both the will and the unmatched power to continue ma
          +ss killing, and by then no peaceful restraint that Jon could r
          +easonably trust remained available.",                         
       25 +    "arguments": [                                            
       26 +      {                                                       
       27 +        "claim": "The decisive fact was not what Daenerys had 
          +been, but what she had just done. She burned King’s Landing af
          +ter its surrender, and Jon saw prisoners executed under her au
          +thority. Her earlier liberation of slaves and sacrifice agains
          +t the dead were real, and I valued them; I also helped give he
          +r power, betrayed Varys, and repeatedly misjudged her. Yet non
          +e of her past goodness could answer for what she now did.",   
       28 +        "evidence": [                                         
       29 +          "F2",                                               
       30 +          "F3",                                               
       31 +          "F8"                                                
       32 +        ]                                                     
       33 +      },                                                      
       34 +      {                                                       
       35 +        "claim": "She did not present the massacre as an aberr
          +ation to be corrected. She called it liberation and announced 
          +that she would free other lands the same way, while retaining 
          +Drogon, the Unsullied, and the Dothraki. This is a prediction,
          + not a certainty: given her statement, her immediate example, 
          +and her control of those forces, further mass killing was a gr
          +ave and credible prospect. When Jon begged for mercy for Tyrio
          +n and opponents, he understood her answer as refusal.",       
       36 +        "evidence": [                                         
       37 +          "F1",                                               
       38 +          "F4",                                               
       39 +          "F5",                                               
       40 +          "PREDICTION"                                        
     … +281 lines (ctrl+o to expand)
  ⎿  … +8 files changed
     eval\model_selection\20261228T072958Z\anthropic__claude-haiku-5.5.json
     eval\model_selection\20261228T072958Z\openai__gpt-6.1-terra.json
     eval\model_selection\20261228T072958Z\thinkingmachines__inkling-2-smal
     l.json
     +5 more
  ⎿  (timeout 7m)

● Eight of ten were valid first time, for $0.10 in total. Before proposing a
  roster I'll check how much each model really reasoned and read their answers.
  The test commit runs alongside.

  Ran 2 shell commands (ctrl+o to expand)

● The most useful finding is that medium produced anywhere from 0 to 4,316
  thinking tokens, depending on the model. That shapes how I'd seat them. Now
  the audit log, then push.

● Bash(S="C:/Users/anmol/AppData/Local/Temp/claude/s/823732254096/scratchpad";
      NOW=$(date +%H:%M); START=$(git log -1 --format=%cd --date=format:%H:%M
      4fd630c)
      cat > "…)
  ⎿  ch the user is
       setting, is the outer limit.
     - The guard refuses while up to about $0.40 is still left, because it
     … +18 lines (ctrl+o to expand)
  ⎿  Updated docs\AUDIT_LOG.md +84
      671  Deploy (user): follow the README "Deploy" section, then run on
           e real trial from the **Run a
      672  trial** page and put the app URL in the README. Then Session 7
           : the evaluation (stability, order
      673  bias, advocate impact), including a measured comparison of the
            judges' thinking level.
      674 +                                                              
      675 +---                                                           
      676 +                                                              
      677 +## Session 9: two versions, OpenRouter, budget guard, v2 candi
          +dates                                                         
      678 +                                                              
      679 +- **Date and time:** 2026-12-28, first commit 12:43, this entr
          +y 13:02                                                       
      680 +- **Goal:** the professor's new requirement: v1 (one LLM plays
          + all 7 roles) and v2 (7 different LLMs),                      
      681 +  same repository and same deployed app, deadline Tue 29 Dec 2
          +026, 23:55.                                                   
      682 +- **Plan:** `docs/plans/session-9.md` (approved before any cod
          +e was written).                                               
      683 +                                                              
      684 +### Status: done, except the v2 roster, which waits for the us
          +er's choice                                                   
      685 +                                                              
      686 +`versions.v2.agents` is empty, so `run --version v2` stops wit
          +h "v2 is not configured yet".                                 
      687 +**Sessions 7 (evaluation) and 8 (polish) have no entry here an
          +d no `eval/results/`: they were not done.**                   
      688 +                                                              
      689 +### Task 1: the updated asset pack                            
      690 +                                                              
      691 +- SHA-256 old: `ff1af5391fb35dd5c4d53f330e1485a8aa0fc34d9c0fbc
          +2f9863e8835c5c6ab4`                                           
      692 +- SHA-256 new: `d3e4d486cb9e06a751cda38d5153975ec6bbb15522809c
          +1d8783901e3bb3d916`                                           
      693 +- Compared the extracted text of both files (every paragraph a
          +nd table row, in order): 192 and 193                          
      694 +  blocks, one added, none changed or removed. The added one is
          + "Two versions" in "How to use this pack".                    
      695 +- Copied over `docs/asset_pack.docx`; `assets/` did not change
          +; the wording tests pass. The paragraph is                    
      696 +  quoted word for word in SPEC.md and CLAUDE.md, and a test ch
          +ecks that it is in no prompt.                                 
      697 +                                                              
      698 +### What was built                                            
      699 +                                                              
      700 +- **Roster** (`config.py`, `config.yaml`): `versions.v1`, `ver
          +sions.v2`, and one `versions.reasoning`. Every                
      701 +  graph node builds its client from its own entry. `run --vers
          +ion v1|v2`; a resume keeps its version and                    
      702 +  refuses a changed roster. The run record has `version`, `ros
          +ter`, and each agent's provider and model;                    
      703 +  `list`, `show` and the Trials page show them.               
      704 +- **OpenRouter provider** (`providers.py`, over `httpx`): stri
          +ct JSON schema with `require_parameters`,                     
      705 +  `reasoning.effort`, `reasoning_details` replayed unchanged o
          +n retries, errors inside a 200 body, Retry-After.             
      706 +  One model per request, so no other model can answer; the ser
          +ving host is recorded.                                        
      707 +- **Budget guard** (`budget.py`): limit $4.50, checked before 
          +every OpenRouter call and every resend.                       
      708 +  `cli spend`.                                                
      709 +- **Candidate test** (`eval/select_models.py`), results in `ev
          +al/model_selection/`.                                         
      710 +                                                              
     … +47 lines (ctrl+o to expand)
  ⎿  Updated CLAUDE.md +2 -1
      137    formats/{advocate_output,judge_output}.md
      138  src/tribunal/
      139    config.py  assets.py  schemas.py  validators.py  llm.py  pro
           viders.py
      140 -  prompts.py  agents.py  graph.py  storage.py  cli.py         
      140 +  budget.py  prompts.py  agents.py  graph.py  storage.py  cli.
          +py  app_secrets.py  ui/                                       
      141 +app_pages/               Streamlit pages                      
      142  app.py                   Streamlit entry point
      143  runs/                    saved trial records (JSON); demo runs
            are committed
      144  eval/                    experiment scripts and results

● Session 9 is built and pushed to main, except the v2 roster, which needs your
  choice. All 1,037 tests pass (2 live tests skipped), and the old demo runs are
  unchanged. I haven't run a full v2 trial, or a live v1 trial at medium, yet.

  Model test

  Each model got one call with Tyrion's real prompt. Seat costs use the token
  counts from our two demo runs, which were at high, so they are probably on the
  high side.

  Model: gemini-3.8-flash
  Family: Google
  $ in / out per 1M: 0.83 / 4.13
  Valid first try: yes
  Latency: 39 s
  Test cost: $0.0214
  Thinking tokens: 4,316
  Advocate call: $0.026
  Judge call: $0.044
  Full trial (all 7 seats): $0.24
  ────────────────────────────────────────
  Model: gpt-6.1-terra
  Family: OpenAI
  $ in / out per 1M: 1.00 / 5.00
  Valid first try: yes
  Latency: 18 s
  Test cost: $0.0078
  Thinking tokens: 199
  Advocate call: $0.032
  Judge call: $0.053
  Full trial (all 7 seats): $0.29
  ────────────────────────────────────────
  Model: claude-haiku-5.5
  Family: Anthropic
  $ in / out per 1M: 0.10 / 0.50
  Valid first try: no (closing 142 words, limit 120)
  Latency: 10 s
  Test cost: $0.0010
  Thinking tokens: 0
  Advocate call: $0.003
  Judge call: $0.005
  Full trial (all 7 seats): $0.03
  ────────────────────────────────────────
  Model: muse-ember-1.1
  Family: Meta
  $ in / out per 1M: 0.07 / 0.35
  Valid first try: yes
  Latency: 6 s
  Test cost: $0.0008
  Thinking tokens: 1,054
  Advocate call: $0.002
  Judge call: $0.004
  Full trial (all 7 seats): $0.02
  ────────────────────────────────────────
  Model: minimax-m4
  Family: MiniMax
  $ in / out per 1M: 0.80 / 3.10
  Valid first try: yes
  Latency: 48 s
  Test cost: $0.0179
  Thinking tokens: 4,166
  Advocate call: $0.020
  Judge call: $0.034
  Full trial (all 7 seats): $0.18
  ────────────────────────────────────────
  Model: kimi-k3.2-flash
  Family: Moonshot
  $ in / out per 1M: 0.30 / 1.20
  Valid first try: yes
  Latency: 8 s
  Test cost: $0.0019
  Thinking tokens: 58
  Advocate call: $0.008
  Judge call: $0.013
  Full trial (all 7 seats): $0.07
  ────────────────────────────────────────
  Model: grok-4.7
  Family: xAI
  $ in / out per 1M: 2.00 / 6.00
  Valid first try: yes
  Latency: 56 s
  Test cost: $0.0268
  Thinking tokens: 2,805
  Advocate call: $0.040
  Judge call: $0.068
  Full trial (all 7 seats): $0.36
  ────────────────────────────────────────
  Model: step-5
  Family: StepFun
  $ in / out per 1M: 1.00 / 2.70
  Valid first try: yes
  Latency: 6 s
  Test cost: $0.0043
  Thinking tokens: 0
  Advocate call: $0.018
  Judge call: $0.031
  Full trial (all 7 seats): $0.17
  ────────────────────────────────────────
  Model: inkling-2-small
  Family: Thinking Machines
  $ in / out per 1M: 0.15 / 0.50
  Valid first try: yes
  Latency: 18 s
  Test cost: $0.0007
  Thinking tokens: 604
  Advocate call: $0.003
  Judge call: $0.006
  Full trial (all 7 seats): $0.03
  ────────────────────────────────────────
  Model: qwen3.8-max-0902
  Family: Qwen
  $ in / out per 1M: 2.00 / 6.00
  Valid first try: no (closing 131 words, limit 120)
  Latency: 33 s
  Test cost: $0.0190
  Thinking tokens: 866
  Advocate call: $0.040
  Judge call: $0.068
  Full trial (all 7 seats): $0.36

  medium really does differ between models: thinking ranged from 0 to 4,316
  tokens on the same prompt. This is recorded in the audit log.

  Proposed v2 roster

  ┌───────────────────────┬────────────────────────────────┬───────────────┐
  │         Seat          │             Model              │   Strength    │
  │                       │                                │    index*     │
  ├───────────────────────┼────────────────────────────────┼───────────────┤
  │ Jon Snow (defense)    │ step-5                         │ 37            │
  ├───────────────────────┼────────────────────────────────┼───────────────┤
  │ Tyrion (defense)      │ gpt-6.1-terra                  │ 47            │
  ├───────────────────────┼────────────────────────────────┼───────────────┤
  │ Daenerys              │ muse-ember-1.1                 │ 37            │
  │ (prosecution)         │                                │               │
  ├───────────────────────┼────────────────────────────────┼───────────────┤
  │ Grey Worm             │ kimi-k3.2-flash                │ 44            │
  │ (prosecution)         │                                │               │
  ├───────────────────────┼────────────────────────────────┼───────────────┤
  │ Judge A               │ gemini-3.8-flash (shared with  │ not listed    │
  │                       │ v1)                            │               │
  ├───────────────────────┼────────────────────────────────┼───────────────┤
  │ Judge B               │ minimax-m4                     │ 43            │
  ├───────────────────────┼────────────────────────────────┼───────────────┤
  │ Judge C               │ grok-4.7                       │ 34            │
  └───────────────────────┴────────────────────────────────┴───────────────┘

  *Artificial Analysis intelligence index, from OpenRouter's model list.

  - Balance: each side has one 37 and one mid-40s model. The three judges are
    the models that thought most in the test.
  - Families: all seven differ, so no judge shares one with an advocate.
  - Cost: about $0.13 to $0.21 per trial, so the remaining budget covers roughly
    20 trials.
  - Risks: this is one sample per model, and none has been tested as a judge.
    kimi-k3.2-flash was only listed on 25 December.

  cli spend

  OpenRouter: $0.1016 spent of $4.50, $4.3984 left. Gemini's 21 earlier calls
  show as "not reported".

  Before tomorrow's 23:55 deadline

  - You: set the $4.50 limit on the OpenRouter key, and add OPENROUTER_API_KEY
    to the Streamlit secrets. Any GEMINI_MODEL left there is now ignored.
  - Session 10: new v1 and v2 demo runs, and starting v2 from the web app, which
    can only start v1 for now.
  - Still missing: the evaluation (Session 7) and final polish (Session 8) were
    never done.

  Do you approve this v2 roster for config.yaml, or would you like to swap any
  seats?

✻ Brewed for 22m 33s · done 1:03 PM

※ recap: We're building the Tribunal's two versions; Session 9 is pushed, except version 2's models. Next, approve or swap the proposed seven-model roster (table in my last message, test results under eval/model_selection), so I can write it into config.yaml. (turn off recaps in /config)
  ⎿  Referenced file C:\Users\anmol\.claude\projects\D--Tribunal\a24d6a6a-2da4-4
     aff-b8f0-6cdf9979def9\tool-results\bjjo6i1cp.txt
  ⎿  Referenced file C:\Users\anmol\.claude\projects\D--Tribunal\a24d6a6a-2da4-4
     aff-b8f0-6cdf9979def9\tool-results\bpp24tkjt.txt

∷ Compacted while idle, before the prompt cache expired · turn off with 
  "idleCompaction": false in settings.json

❯ Approved with seat changes. Put the strongest models in the judge seats,      
  since                                                                         
  judges get the longest prompts and their rulings are the output:              
                                                                                
  - Jon Snow:   grok-4.7                                                        
  - Tyrion:     kimi-k3.2-flash                                                 
  - Daenerys:   step-5                                                          
  - Grey Worm:  muse-ember-1.1                                                  
  - Judge A:    gemini-3.8-flash (same model as v1)                             
  - Judge B:    gpt-6.1-terra                                                   
  - Judge C:    minimax-m4                                                      
                                                                                
  Write this into config.yaml as v2, with the strength index and cost per seat  
  recorded in the Session 9 audit log, and the reasons: judges get the          
  strongest                                                                     
  models; defense 78 vs prosecution 74 index; all 7 families differ; Judge A    
  keeps                                                                         
  Gemini so its v1-vs-v2 comparison isolates the effect of the advocates'       
  models.                                                                       
  Also record that "medium" gave 0 to 4,316 thinking tokens on the same prompt, 
  and                                                                           
  that claude-haiku-5.5 and qwen3.8-max went over the 120-word closing limit on 
  the                                                                           
  first try.                                                                    
                                                                                
  Add one mocked test that the v2 roster in config.yaml has 7 different models  
  and families. Commit, push, and stop. Session 10 comes next.                  

● I'll check the config, the tests that assume v2 is empty, and the audit entry.

  Ran 3 shell commands (ctrl+o to expand)

● Bash(cd /d/Tribunal; cat > "$TEMP/ed.py" <<'E'
      from pathlib import Path…)
  ⎿  ......................................................................
     .. [ 62%]
     ......................................................................
     … +31 lines (ctrl+o to expand)
  ⎿  Updated config.yaml +9 -2
      13      model: gemini-3.8-flash
      14    v2:                          # 7 different models, one per ro
          le
      15      provider: openrouter
      16 -    agents: {}                 # not chosen yet: `cli run --ver
         -sion v2` refuses until it is                                   
      17 -    # jon_snow: {model: vendor/model, usd_per_1m: [input, outpu
         -t]}                                                            
      16 +    agents:                    # chosen by the user on 2026-12-
         +28; reasons in docs/AUDIT_LOG.md, Session 9                    
      17 +      # usd_per_1m is [input, output]: OpenRouter's list price,
         + also sent as the most we will pay                             
      18 +      jon_snow: {model: x-ai/grok-4.7, usd_per_1m: [2.00, 6.00]
         +}                                                              
      19 +      tyrion: {model: moonshotai/kimi-k3.2-flash, usd_per_1m: [
         +0.30, 1.20]}                                                   
      20 +      daenerys: {model: stepfun/step-5, usd_per_1m: [1.00, 2.70
         +]}                                                             
      21 +      grey_worm: {model: meta/muse-ember-1.1, usd_per_1m: [0.07
         +, 0.35]}                                                       
      22 +      judge_a_kant: {model: google/gemini-3.8-flash, usd_per_1m
         +: [0.825, 4.125]}   # the same model as v1                     
      23 +      judge_b_mill: {model: openai/gpt-6.1-terra, usd_per_1m: [
         +1.00, 5.00]}                                                   
      24 +      judge_c_arendt: {model: minimax/minimax-m4, usd_per_1m: [
         +0.80, 3.10]}                                                   
      25  llm:
      26    max_tokens: 16000            # output cap; thinking tokens co
          unt against it on every provider
      27  budget:
  ⎿  Updated docs\AUDIT_LOG.md +40 -4
      681    same repository and same deployed app, deadline Tue 29 Dec 2
           026, 23:55.
      682  - **Plan:** `docs/plans/session-9.md` (approved before any cod
           e was written).
      683 
      684 -### Status: done, except the v2 roster, which waits for the us
          -er's choice                                                   
      684 +### Status: done. The user chose the v2 roster and it is in `c
          +onfig.yaml`                                                   
      685 
      686 -`versions.v2.agents` is empty, so `run --version v2` stops wit
          -h "v2 is not configured yet".                                 
      686  **Sessions 7 (evaluation) and 8 (polish) have no entry here an
           d no `eval/results/`: they were not done.**
      687 
      688  ### Task 1: the updated asset pack
     ...
      734  candidate has been tested in a judge seat. The newest DeepSeek
           , GLM and Mistral models were left out because
      735  they do not offer `medium`.
      736 
      737 +### The v2 roster (chosen by the user, added after the first v
          +ersion of this entry)                                         
      738 +                                                              
      739 +| Seat | Model | Family | Index | $/1M in, out | Cost per call
          +, our token counts | Cost per call, its own test length |     
      740 +|---|---|---|---|---|---|---|                                 
      741 +| Jon Snow (defense) | x-ai/grok-4.7 | xAI | 34 | 2.00, 6.00 |
          + $0.0400 | $0.0252 |                                          
      742 +| Tyrion (defense) | moonshotai/kimi-k3.2-flash | Moonshot | 4
          +4 | 0.30, 1.20 | $0.0078 | $0.0017 |                          
      743 +| Daenerys (prosecution) | stepfun/step-5 | StepFun | 37 | 1.0
          +0, 2.70 | $0.0182 | $0.0042 |                                 
      744 +| Grey Worm (prosecution) | meta/muse-ember-1.1 | Meta | 37 | 
          +0.07, 0.35 | $0.0022 | $0.0008 |                              
      745 +| Judge A | google/gemini-3.8-flash | Google | not listed | 0.
          +825, 4.125 | $0.0435 | $0.0384 |                              
      746 +| Judge B | openai/gpt-6.1-terra | OpenAI | 47 | 1.00, 5.00 | 
          +$0.0527 | $0.0126 |                                           
      747 +| Judge C | minimax/minimax-m4 | MiniMax | 43 | 0.80, 3.10 | $
          +0.0336 | $0.0300 |                                            
      748 +| **One trial** | | | | | **$0.198** | **$0.113** |           
      749 +                                                              
      750 +Index: the Artificial Analysis intelligence index as shown in 
          +OpenRouter's model list on 2026-12-28. "Our                   
      751 +token counts" are the averages of the two 23 Dec runs (at `hig
          +h`). "Its own test length" uses the output                    
      752 +length each model showed in its one test, scaled up for judges
          +. Both are estimates, without retries.                        
      753 +                                                              
      754 +The user's reasons:                                           
      755 +                                                              
      756 +- **Judges get the strongest models:** they get the longest pr
          +ompts, and their rulings are the output.                      
      757 +- **The two sides are close:** defense 78 (34 + 44), prosecuti
          +on 74 (37 + 37) on the index.                                 
      758 +- **All 7 families differ,** so no judge shares a family with 
          +an advocate.                                                  
      759 +- **Judge A keeps v1's Gemini model,** so its v1-against-v2 co
          +mparison isolates the effect of the advocates' models.        
      760 +                                                              
      761 +Limits of these reasons, for the write-up:                    
      762 +                                                              
      763 +- On the index, kimi-k3.2-flash (Tyrion, 44) is one point abov
          +e minimax-m4 (Judge C, 43), and Judge A's model               
     … +23 lines (ctrl+o to expand)
  ⎿  Updated tests\test_versions.py +10 -1
      10 
      11  from tribunal import cli
      12  from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
      13 -from tribunal.config import ConfigError, model_key, roster     
      13 +from tribunal.config import ConfigError, load_config, model_key
         +, roster                                                       
      14  from tribunal.graph import run_trial
      15  from tribunal.llm import LLMClient
      16  from tribunal.storage import RunStore, list_runs, version_label
     ...
      67          s: a["model"] for s, a in good()["versions"]["v2"]["age
          nts"].items()}
      68 
      69 
      70 +def test_the_v2_roster_in_config_yaml_plays_a_trial_with_seven_
         +models_of_seven_families(tmp_path):                            
      71 +    """The real roster against the fake API. The family is the 
         +vendor part of the OpenRouter name."""                         
      72 +    store, router = trial("v2", tmp_path, cfg=load_config())   
      73 +    sent = {slug: r["model"] for slug, r in router.requests}   
      74 +    assert store.status == "ok" and set(sent) == set(SLUGS)    
      75 +    assert len({model_key(m) for m in sent.values()}) == 7     
      76 +    assert len({m.split("/")[0] for m in sent.values()}) == 7  
      77 +                                                               
      78 +                                                               
      79  def test_a_retry_stays_with_the_same_model(tmp_path):
      80      router = Router(OPENROUTER_KIT, script={"judge_b_mill": [BA
          D_JUDGE]})
      81      trial("v2", tmp_path, router)
  ⎿  (timeout 10m)

● All tests pass, so I'm committing and pushing. The hook runs the full suite
  again on 8 parallel workers, the most that has been reliable here.

  Ran 1 shell command (ctrl+o to expand)

● Your v2 roster is now in config.yaml, committed and pushed to main (6598bfc).
  The full suite passes: 1,038 passed, 2 live tests skipped. I made no paid
  calls, so OpenRouter spend is still $0.1016 of $4.50.

  - Roster: the seven seats are exactly as you listed them, each with its
    OpenRouter price, which is also the most we'll pay for that model.
  - New test: it runs a mocked trial with the real config.yaml roster and checks
    that 7 different models from 7 different families are called.
  - Audit log: the Session 9 entry now has the index and cost for each seat,
    your reasons, the 0 to 4,316 thinking-token range, and the two models that
    went over the closing limit.
  - Cost: a v2 trial should cost about $0.11 to $0.20 before retries.

  I also recorded two limits on your reasons in the audit log, because they
  affect what you can claim in the write-up:

  1. "Judges get the strongest models" is not strictly true. Tyrion's
     kimi-k3.2-flash (44) is one point above Judge C's minimax-m4 (43), and
     Judge A's Gemini has no index listed.
  2. Judge A's v1 and v2 comparison doesn't fully isolate the advocates' effect.
     Gemini is called through Google directly in v1 but through OpenRouter in
     v2, and its answers vary from run to run. You'd need several runs of each
     version to support that claim.

  No live v2 trial has been run yet, and none of the three judge models has been
  tried with a judge prompt through OpenRouter. I'd start Session 10 with one
  v2 trial from the command line, before the web app work, so any problem shows
  up well before tomorrow's 23:55 deadline.

✻ Cogitated for 4m 21s · done 2:29 PM

❯ /export                                                                       
  ⎿  Conversation exported to D:\Tribunal\2026-12-28-143225-read-claudemd-specmd
     -and-the-last-entry-in-doc.txt

❯ /context 
  ⎿  Context usage
     ⛁ ⛁ ⛁ ⛁ ⛁ ⛁ ⛀ ⛀ ⛁ ⛁   Opus 5.6
     ⛀ ⛁ ⛁ ⛁ ⛁ ⛁ ⛁ ⛁ ⛁ ⛁   claude-opus-5-6
     ⛁ ⛁ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶   81.7k/400k tokens (20%)
     ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ 
     ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶   Estimated tokens by category
     ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶   ⛁ System prompt: 3.2k (0.8%)
     ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶   ⛁ System tools: 15.7k (4%)
     ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶   ⛁ MCP tools: 6.5k (2%)
     ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶ ⛶   ⛁ MCP server instructions: 2k (0.5%)
     ⛶ ⛶ ⛝ ⛝ ⛝ ⛝ ⛝ ⛝ ⛝ ⛝   ⛁ Memory files: 4k (1%)
                           ⛁ Skills: 6.7k (2%)
                           ⛁ Messages: 43.6k (11%)
                           ⛶ Free space: 285.3k (71%)
                           ⛝ Autocompact buffer: 33k (8%)

     Auto-compact window:  auto (400k tokens)

     100 MCP tools (loaded on-demand) · 1 memory file · 33 skills
     /context all to expand

❯ Read CLAUDE.md, SPEC.md and the last entry in docs/AUDIT_LOG.md.              
                                                                                
  Do Session 10 only: first live runs of both versions, and the web app for     
  both                                                                          
  versions. Deadline is Tue 29 Dec 23:55, so keep strictly to this scope.       
                                                                                
  Task 1 (first, before any app work): one live v2 trial from the CLI,          
  cli run --version v2 --seed 20261228. Report status, wall-clock time, cost    
  per agent, total cost, retries per agent, and each agent's first-try          
  validity.                                                                     
  If any agent fails after retries, stop and show me why. Do not swap any model 
  without my approval. Commit the run file as the first v2 demo run.            
                                                                                
  Task 2: one live v1 trial at medium (Gemini key), same seed 20261228, so v1   
  and                                                                           
  v2 demo runs are directly comparable. Commit it as the v1 demo run at medium. 
                                                                                
  Task 3: app support for both versions:                                        
  - Run page: choose v1 or v2. Show the roster (seat -> model) before starting. 
    The access code is still required. Daily cap: 3 v2 trials per day; v1 keeps 
    its cap. If the OpenRouter budget guard would refuse, show a clear message  
    instead of starting.                                                        
  - Trials page: a version label on every run, the model name on every advocate 
    and judge card, and a filter by version. Earlier runs at high thinking are  
    labelled "earlier v1 run, thinking high". Demo runs order: v1 medium, v2,   
    then the earlier runs.                                                      
  - About page: explain the two versions with the v2 roster table (seat, model, 
    family), and that both versions use the same charge sheet, profiles,        
    sequence, formats and reasoning setting.                                    
  - No count, tally or combined verdict anywhere, including across versions     
  (FR10).                                                                       
  - Read OPENROUTER_API_KEY from st.secrets with .env fallback.                 
                                                                                
  Task 4: tests (mocked, AppTest):                                              
  - a v2 trial runs from the Run page with fake clients and shows 7 different   
  models                                                                        
  - version filter and labels work; model names appear on every card            
  - the budget-guard refusal shows a message and starts nothing                 
  - FR10 scan still passes on every page                                        
                                                                                
  Task 5: run the app locally once (server start, pages render), add the        
  Session                                                                       
  10 audit log entry with both live trials' numbers, push, and tell me exactly  
  what to check after I redeploy.                                               
                                                                                
  Rules: save the approved plan to docs/plans/session-10.md before coding.      
  Commit                                                                        
  after each task (the hook runs the tests). Show cli spend at the end.         
                                                                                
  Show me your plan first.                                                      
● I'll read the docs and the app code the plan depends on. No live calls until
  you approve.

  Ran 5 shell commands (ctrl+o to expand)

● Session 10 plan

  I've read the docs and the app code. I haven't changed anything or made any
  live calls. Expect about 30 minutes of work after approval, including the two
  live trials.

  Before the first trial

  Save this plan to docs/plans/session-10.md and commit it, so both run records
  point to a clean commit.

  Task 1: live v2 trial

  - Run cli run --version v2 --seed 20261228, expected cost $0.11 to $0.20.
    Retries could raise that, and the budget guard still caps it.
  - Report status, wall-clock time, total cost, and each agent's cost, retries
    and first-try validity.
  - If any agent fails after its retries, I stop and show you the error and raw
    reply. I won't resume, rerun or swap a model without you. The file stays on
    disk because its cost counts towards the budget.
  - If it succeeds, commit it as the first v2 demo run.

  Task 2: live v1 trial at medium

  - Same seed, with the same report and stop rule. Gemini doesn't report a cost,
    so I'll give tokens instead.
  - The seed gives each judge the same argument order in both versions. It
    doesn't fix the models' wording, so this is one matched pair, not a
    measurement of the difference.

  Task 3: the app

  Run page
  - Choose v1 or v2, and see the seat and model table before starting. The
    access code is still required.
  - Separate daily caps: v1 stays at 10, and v2 gets 3 (new
    app.daily_trial_cap_v2). The limit of 2 trials at once stays shared.
  - Before a v2 trial starts, its worst-case cost (about $0.53 without retries)
    must fit in the remaining budget, counting v2 trials already running. If it
    doesn't, the page shows a message, starts nothing and uses up no daily
    trial.
  - The key check depends on the version. OPENROUTER_API_KEY is already read
    from st.secrets with .env as fallback, so I'll only add a test.

  Trials page
  - Add a filter: All, v1, v2, Earlier v1 (thinking high). It shows no counts,
    and still shows one trial at a time.
  - Order demo runs as v1 medium, v2, then the earlier runs. Hosted runs come
    last.
  - Version labels and model names on cards exist from Session 9. I'll check
    them with the real v2 names.

  About page
  - Explain the two versions, with a v2 table (seat, model, family) read from
    config.yaml, and what stays the same in both.
  - Note that medium may not mean equal thinking across models.

  Task 4: tests

  All mocked, and committed with the code they cover:
  - a v2 trial from the Run page shows 7 different models
  - filter, labels, demo order, and a model name on every card
  - a budget refusal shows a message, makes no calls and creates no run file
  - the v1 and v2 caps are separate, and a missing OpenRouter key blocks only v2
  - the FR10 scan covers every page, with v1, v2 and earlier runs loaded and the
    real model names

  Task 5: close

  - Start the app locally, check that the server responds and all four pages
    render, then stop it. I won't start a paid trial from the page.
  - Update the README and SPEC where they describe the app, and add the audit
    log entry with both trials' numbers.
  - Push, show cli spend, and give you the checklist for after you redeploy.

  Things to know

  - Hosted spending: the hosted app forgets its own spending and daily counts
    when it restarts. The $4.50 limit on the OpenRouter key is the real ceiling,
    so please confirm it's set.
  - Transcripts: docs/sessions/ doesn't exist in the repo, so the About page's
    transcript link is broken. The Session 9 export is no longer in the project
    root either. Please put your exports there as session-N.md, after checking
    them for keys or personal details.
  - Out of scope: Sessions 7 (evaluation) and 8 (polish) are still not done.

  Do you approve this plan, including one live v2 trial on your OpenRouter key,
  one live v1 trial on your Gemini key, and pushing the commits to main?

✻ Sautéed for 46s · done 2:34 PM

※ recap: We're getting both Tribunal versions running live and into the web app by Tuesday 23:55. Next, you approve the Session 10 plan in my last message (not saved yet), covering two live trials and pushing to main. (turn off recaps in /config)

❯ Approved, including one live v2 trial on the OpenRouter key, one live v1      
  trial                                                                         
  on my Gemini key, and pushing to main.                                        
                                                                                
  About the OpenRouter key: my professor issued it, and I believe it has a $5   
  cap                                                                           
  set on his side. I can't change it. Before the v2 trial:                      
  - query OpenRouter's key-info endpoint with the key (read the docs for the    
    current endpoint) and show me the key's limit, usage so far and remaining   
    credit, without printing the key                                            
  - make the budget guard use the remaining credit reported by OpenRouter as    
  the                                                                           
    source of truth (with our in-flight reservation on top), falling back to    
  the                                                                           
    local spend total if the endpoint can't be reached. Keep                    
  budget.openrouter_usd                                                         
    = 4.50 as our own lower ceiling. Add mocked tests.                          
  - record the key's limit and usage in the audit log                           
    Go ahead.                                                                   

● Starting with the current docs for the key endpoint, and the guard's call
  sites.

  Ran 2 shell commands (ctrl+o to expand)

● The current endpoint is GET /api/v1/key. It also lists other enforced budgets,
  not just the key's own limit. I'll query it and print only the money fields,
  never the key, label or account IDs.

  Ran 1 shell command (ctrl+o to expand)

● The key has a $5.00 limit that never resets, with $0.1016 used and $4.8984
  left, and that matches our records, so nothing else has drawn on it. I'm
  saving the plan and then building the guard change. · summary

● Bash(cd /d/Tribunal; cat > docs/plans/session-10.md <<'E'
      # Session 10 plan: first live runs of both versions, and the app for both
      (approved 2026-12-28)…)
  ⎿  def v2_trial(tmp_path, guard, router=None, **kw):
         seats, router = roster("v2", good()), router or Router(OPENROUTER_
     KIT)
     … +42 lines (ctrl+o to expand)
  ⎿  Created docs\plans\session-10.md +29
       1 +# Session 10 plan: first live runs of both versions, and the ap
         +p for both (approved 2026-12-28)                               
       2 +                                                               
       3 +Deadline: Tue 29 Dec 2026, 23:55. Strictly this scope; Sessions
         + 7 (evaluation) and 8 (polish) are not in it.                  
       4 +                                                               
       5 +0. **Budget guard on the key's real credit** (added at approval
         +). The OpenRouter key was issued by the                        
       6 +   professor with a cap set on his side. Query `GET /api/v1/key
         +`; the guard uses the remaining credit                         
       7 +   it reports, with our in-flight reservations on top, and fall
         +s back to the local spend total if the                         
       8 +   endpoint cannot be reached. `budget.openrouter_usd` 4.50 sta
         +ys as our own lower ceiling. Mocked tests;                     
       9 +   limit and usage go in the audit log; the key is never printe
         +d.                                                             
      10 +1. **One live v2 trial**, `cli run --version v2 --seed 20261228
         +`. Report status, wall-clock time, cost,                       
      11 +   retries and first-try validity per agent. If any agent fails
         + after its retries: stop and show why. No                      
      12 +   resume, rerun or model change without the user's approval. C
         +ommit it as the first v2 demo run.                             
      13 +2. **One live v1 trial at medium** (Gemini key), same seed, sam
         +e report and stop rule. The seed fixes the                     
      14 +   order of the arguments for each judge, not the models' wordi
         +ng: this is one matched pair, not a measurement.               
      15 +3. **The app for both versions.**                              
      16 +   - Run page: choose v1 or v2, roster table before starting, a
         +ccess code as before. Daily caps are separate:                 
      17 +     v1 keeps 10, v2 gets 3 (`app.daily_trial_cap_v2`); the lim
         +it on trials at the same moment is shared. A v2                
      18 +     trial starts only if its worst case fits the budget; if no
         +t, a message, nothing started, nothing counted.                
      19 +     The API-key check follows the version. `OPENROUTER_API_KEY
         +` from `st.secrets`, then `.env`.                              
      20 +   - Trials page: filter All / v1 / v2 / Earlier v1 (thinking h
         +igh), no counts. Demo order: v1 medium, v2,                    
      21 +     earlier runs. Version label on every run, model name on ev
         +ery card.                                                      
      22 +   - About page: the two versions, the v2 roster (seat, model, 
         +family) read from `config.yaml`, what is the                   
      23 +     same in both, and that `medium` may not mean equal thinkin
         +g.                                                             
      24 +   - No count, tally or combined verdict anywhere, including ac
         +ross versions (FR10).                                          
      25 +4. **Tests** (mocked, AppTest), committed with the code they co
         +ver: a v2 trial from the Run page shows 7                      
      26 +   models; filter, labels, order, model names on cards; the bud
         +get refusal; separate caps and keys; the FR10                  
      27 +   scan on every page with v1, v2 and earlier runs and the real
         + model names.                                                  
      28 +5. **Close.** Local app start, README and SPEC, audit log with 
         +both trials' numbers, push, `cli spend`,                       
      29 +   checklist for after the redeploy.                           
  ⎿  Updated src\tribunal\budget.py +87 -14
       2 
       3  Before a call, this must fit inside ``budget.openrouter_usd`` (
          config.yaml):
       4 
       5 -    cost recorded in the files of runs/ and eval/              
       6 -  + cost of calls that finished but are not in a file yet (an a
         -gent is saved when it is done)                                 
       5 +    what the key has used, as OpenRouter reports it (``GET /api
         +/v1/key``)                                                     
       6 +  + calls this process finished in the last minute (the report 
         +may not have them yet)                                         
       7    + a reservation for every call in flight right now (advocates
           run at the same time)
       8    + a cautious estimate of the next call
       9 
      10 -If it does not fit, the call is refused and nothing is sent. Th
         -e guard sees only this machine's                               
      11 -files and this process's calls; the credit limit on the OpenRou
         -ter key is the outer limit.                                    
      10 +and the last three must also fit in the credit the key has left
         +. OpenRouter's report is the source                            
      11 +of truth: it knows about every machine that uses the key. If it
         + cannot be reached, the spend is                               
      12 +added up from the files of runs/ and eval/ plus this process's 
         +calls, which is all we can know.                               
      13 +If the next call does not fit, it is refused and nothing is sen
         +t.                                                             
      14  """
      15  from __future__ import annotations
      16 
      17  import json
      18 +import os                                                      
      19  import threading
      20  import time
      18 -from collections.abc import Iterable, Iterator                 
      21 +from collections.abc import Callable, Iterable, Iterator       
      22  from pathlib import Path
      20 -from typing import Any                                         
      23 +from typing import Any, NamedTuple                             
      24 
      25  from tribunal.config import REPO_ROOT, budget_limit
      26 
      27  SPEND_DIRS = (REPO_ROOT / "runs", REPO_ROOT / "eval")
      28  METERED = "openrouter"
      29  SAFETY_FACTOR = 1.25
      30 +KEY_URL = "https://openrouter.ai/api/v1/key"                   
      31 +REPORT_MAX_AGE_S = 5  # one report serves the calls that start 
         +together                                                       
      32 +REPORT_LAG_S = 60  # a call finished more recently than this ma
         +y be missing from the report                                   
      33  _RECORD_KEYS = {"provider", "attempt", "request", "outcome", "l
          atency_s"}  # what makes a dict a CallRecord
      34 
      35 
     … +117 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\cli.py +11 -3
      150      return 0
      151 
      152 
      153 -def cmd_spend(args: argparse.Namespace, dirs=None) -> int:    
      153 +def cmd_spend(args: argparse.Namespace, dirs=None, credit=None
          +) -> int:                                                     
      154      """What every saved call cost, per model, and what is left
            of the OpenRouter budget."""
      155 -    from tribunal.budget import METERED, SPEND_DIRS, spend_by_
          -model                                                         
      155 +    from tribunal.budget import METERED, SPEND_DIRS, key_credi
          +t, spend_by_model                                             
      156      from tribunal.config import budget_limit
      157 
      158      rows = spend_by_model(dirs or SPEND_DIRS)
     ...
      162          note = f"  ({r['estimated_calls']} estimated)" if r["e
           stimated_calls"] else ""
      163          print(f"{r['provider'] + ' / ' + r['model']:<46}{r['ca
           lls']:>6}{r['tokens_in']:>11}{r['tokens_out']:>12}{cost:>14}{n
           ote}")
      164      spent, limit = sum(r["cost_usd"] or 0.0 for r in rows if r
           ["provider"] == METERED), budget_limit()
      165 -    print(f"\nOpenRouter: ${spent:.4f} spent of ${limit:.2f}, 
          -${limit - spent:.4f} left")                                   
      165 +    print(f"\nOpenRouter, from our saved calls: ${spent:.4f} s
          +pent of our own limit of ${limit:.2f}, ${limit - spent:.4f} le
          +ft")                                                          
      166 +    key = (credit or key_credit)()                            
      167 +    if key is None:                                           
      168 +        print("OpenRouter's own report on the key: not availab
          +le")                                                          
      169 +    elif key.remaining is None:                               
      170 +        print(f"OpenRouter's own report on the key: ${key.used
          +:.4f} used, no limit on the key")                             
      171 +    else:                                                     
      172 +        cap = "no key limit" if key.limit is None else f"limit
          + ${key.limit:.2f}"                                            
      173 +        print(f"OpenRouter's own report on the key: ${key.used
          +:.4f} used, {cap}, ${key.remaining:.4f} left")                
      174      print("Tokens out include thinking. Gemini does not report
            a cost per call.")
      175      return 0
      176 

● Bash(cd /d/Tribunal; cat > "$TEMP/ed2.py" <<'E'
      from pathlib import Path…)
  ⎿  ......................................................................
        [100%]
     70 passed in 9.38s
     … +6 lines (ctrl+o to expand)
  ⎿  Updated config.yaml +1 -1
      25  llm:
      26    max_tokens: 16000            # output cap; thinking tokens co
          unt against it on every provider
      27  budget:
      28 -  openrouter_usd: 4.50         # checked before every OpenRoute
         -r call, against the spend saved in runs/ and eval/             
      28 +  openrouter_usd: 4.50         # our own ceiling; the credit le
         +ft on the key (asked from OpenRouter) is checked too           
      29  retries:
      30    max_validation_retries: 2   # invalid output: ask the model a
          gain, with the error
      31    max_rate_limit_retries: 4    # 429 / 408 / 5xx / connection e
          rrors: wait and send the same request
  ⎿  Updated CLAUDE.md +2 -2
      111    setting, `versions.reasoning: medium`, for both versions (se
           nt as `thinking_level` to
      112    Gemini, `reasoning.effort` to OpenRouter). It is a setting n
           ame and may not mean
      113    identical thinking across models. See the SPEC.md changelog.
      114 -- OpenRouter spending is capped by `budget.openrouter_usd`, ch
          -ecked before every call                                       
      115 -  (`src/tribunal/budget.py`). Never bypass the guard. Anything
          - that calls OpenRouter saves                                  
      114 +- OpenRouter spending is capped by `budget.openrouter_usd` and
          + by the credit left on the key                                
      115 +  (`GET /api/v1/key`), checked before every call (`src/tribuna
          +l/budget.py`). Never bypass the guard. Anything that calls Ope
          +nRouter saves                                                 
      116    its CallRecords under `runs/` or `eval/`, or the spend is no
           t counted.
      117  - Structured output (JSON Schema) for every agent call, in eac
           h provider's own format
      118  - pytest for tests; LLM calls are mocked in unit tests
  ⎿  Updated SPEC.md +5 -1
      93  | FR9 | The web app shows saved trials and can start a new tria
          l |
      94  | FR10 | No code path computes or displays a majority or combin
          ed verdict |
      95  | FR11 | A trial runs as v1 (one model for all 7 roles) or v2 (
          7 different models). Both get identical prompts and the same re
          asoning setting, and the run record stores the version and ever
          y agent's provider and model |
      96 -| FR12 | OpenRouter spending is limited by a budget checked bef
         -ore every call, and every call's cost is recorded |            
      96 +| FR12 | OpenRouter spending is limited by our own budget and b
         +y the credit OpenRouter reports for the key, both checked befor
         +e every call, and every call's cost is recorded |              
      97 
      98  ## 7. Non-functional requirements
      99 
     ...
      155 
      156  ## Changelog
      157 
      158 +- **2026-12-28 (Session 10): the budget guard asks OpenRouter.
          +** Before a call it uses the key's                            
      159 +  usage and remaining credit from `GET /api/v1/key` as the sou
          +rce of truth, with reservations for                           
      160 +  calls in flight. If the endpoint cannot be reached it adds u
          +p our saved calls, as before.                                 
      161 +  `budget.openrouter_usd` (4.50) stays as our own lower ceilin
          +g.                                                            
      162  - **2026-12-28 (Session 9): two versions required.** The profe
           ssor published an updated asset
      163    pack (SHA-256 `d3e4d486cb9e06a751cda38d5153975ec6bbb15522809
           c1d8783901e3bb3d916`, replacing
      164    `ff1af5391fb35dd5c4d53f330e1485a8aa0fc34d9c0fbc2f9863e8835c5
           c6ab4`). The only change is the "Two
  ⎿  Updated tests\test_budget.py +130 -2
      11  from tribunal import budget, cli
      12  from tribunal.agents import AdvocateFailed, run_advocate
      13  from tribunal.assets import ADVOCATE_SLUGS
      14 -from tribunal.budget import BudgetExceeded, BudgetGuard, estima
         -te_usd, spend_by_model                                         
      14 +from tribunal.budget import BudgetExceeded, BudgetGuard, KeyCre
         +dit, estimate_usd, key_credit, spend_by_model                  
      15  from tribunal.config import REPO_ROOT, ConfigError, budget_limi
          t, load_config, roster
      16  from tribunal.graph import run_trial
      17  from tribunal.llm import LLMClient
     ...
      181      assert rec.outcome == "budget_refused" and "could not be r
           ead" in rec.validation_error and not fake.requests
      182 
      183 
      184 +# --- the key's credit, as OpenRouter reports it -------------
          +---------------------------------------------------           
      185 +                                                              
      186 +FAKE_KEY = "sk-or-v1-" + "f" * 24                             
      187 +                                                              
      188 +                                                              
      189 +def report(**data):                                           
      190 +    return {"data": {"usage": 0.1, "limit": 5, "limit_remainin
          +g": 4.9, "budgets": [], **data}}                              
      191 +                                                              
      192 +                                                              
      193 +def ask(monkeypatch, answer):                                 
      194 +    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)        
      195 +    seen = []                                                 
      196 +                                                              
      197 +    def handler(request):                                     
      198 +        seen.append(request)                                  
      199 +        if isinstance(answer, Exception):                     
      200 +            raise answer                                      
      201 +        return answer                                         
      202 +                                                              
      203 +    return key_credit(httpx.MockTransport(handler)), seen     
      204 +                                                              
      205 +                                                              
      206 +def test_the_key_report_is_read_from_the_current_endpoint(monk
          +eypatch):                                                     
      207 +    got, [request] = ask(monkeypatch, httpx.Response(200, json
          +=report()))                                                   
      208 +    assert got == KeyCredit(used=0.1, limit=5.0, remaining=4.9
          +)                                                             
      209 +    assert request.method == "GET" and str(request.url) == "ht
          +tps://openrouter.ai/api/v1/key"                               
      210 +    assert request.headers["authorization"] == f"Bearer {FAKE_
          +KEY}"                                                         
      211 +                                                              
      212 +                                                              
     … +112 lines (ctrl+o to expand)

● The guard works against the live key. I'll commit, then start the v2 trial
  only if the full suite passes.

  Ran 1 shell command (ctrl+o to expand)

● The full suite and commit are running now, and the live v2 trial starts right
  after if they pass. I won't edit anything until it finishes, so the run record
  points to a clean commit.

✻ Brewed for 2m 0s · done 2:41 PM

❯ show me the v2 trial results when it finishes                                 

● You'll get them as soon as it finishes: status, wall-clock time, and each
  agent's cost, retries and first-try validity, plus the total cost. If any
  agent fails, I'll stop there and show you why.

✻ Cogitated for 2s · done 2:43 PM

● Background command "cd /d/Tribunal; git add -A && git status --short &&
  PYTEST_ADDOPTS="-n 8" git commit -q -m "feat(budget): the guard uses the key's
  credit reported by OpenRouter, local total as fallback Co-Authored-By: Claude
  Opus 5.6 <noreply@anthropic.com>" 2>&1 | tail -3 && git log --oneline -1 &&
  test -z "$(git status --short)" && git log -1 --format=%s | grep -q "guard
  uses" && time uv run python -m tribunal.cli run --version v2 --seed 20261228;
  echo "exit $?"" completed (exit code 0)

  Ran 1 shell command (ctrl+o to expand)

● All seven v2 agents succeeded in 137.9 s for $0.1136, but Tyrion only passed
  on its last allowed attempt, so that seat could fail in later runs. Jon Snow
  costs about half as much, and OpenRouter's $0.2151 spend matches our records;
  I'll commit this run and then start the v1 trial at medium. · summary

  Ran 1 shell command (ctrl+o to expand)

● The v2 run is being committed, and the v1 trial at medium starts right after.
  I'll show you the same table for v1 when it finishes, then build the app
  support.

✻ Cogitated for 18s · done 2:44 PM

● Background command "cd /d/Tribunal; git add
  runs/20261228T091221Z_f8a00ffd.json && PYTEST_ADDOPTS="-n 8" git commit -q -m
  "feat(runs): first v2 demo run, 7 different models, seed 20261228
  Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>" 2>&1 | tail -3 && git
  log --oneline -1 && test -z "$(git status --short)" && git log -1 --format=%s
  | grep -q "first v2 demo" && uv run python -m tribunal.cli run --version v1
  --seed 20261228; echo "exit $?"; uv run python "$TEMP/rep.py" $(ls -t
  runs/2*.json | head -1)" completed (exit code 0)

  Ran 1 shell command (ctrl+o to expand)

● The v1 trial at medium passed on the first try: all seven agents returned
  valid output with no retries, in 66 seconds. I'm committing that now and then
  moving on to building the app support. · summary

∷ API Error: Connection lost mid-response. The response above may be 
  incomplete.

❯ check again                                                                   

● I'll check both saved run files again, independently of the CLI's summary,
  including that they are truly comparable and contain no keys.

  Ran 1 shell command (ctrl+o to expand)

● All seven agents finished the v1 trial (run 2ca5d153) with status ok, no
  retries, and 66.0 s wall-clock, and the OpenRouter balance is unchanged at
  $4.7849 left. I'm committing the v1 run and building the app support next. 
  · summary

  Ran 2 shell commands (ctrl+o to expand)

● Both demo runs are committed. Now the app: limits per version, the Run page,
  the Trials filter and the About page.

● Bash(cd /d/Tribunal; grep -rn "TrialJob(\|started_today\|run_page.Deps\|Deps("
      tests | grep -v pyc; cat > "$TEMP/ed.py" <<'E'
      from pathlib import Path…)
  ⎿  tests/test_app_run.py:36:    run_page.DEPS = run_page.Deps(factory=fak
     e_factory(router), missing_key=lambda: missing_key)
     tests/test_app_run.py:78:    assert LIMITS.started_today == 0 and LIMI
     … +41 lines (ctrl+o to expand)
  ⎿  Updated config.yaml +2 -1
      35    assets: assets
      36    runs: runs
      37  app:                           # the web app's cost protection 
          (SPEC section 7)
      38 -  daily_trial_cap: 10          # new trials per UTC day, all vi
         -sitors together                                                
      38 +  daily_trial_cap: 10          # new v1 trials per UTC day, all
         + visitors together                                             
      39 +  daily_trial_cap_v2: 3        # the same for v2, which spends 
         +the OpenRouter budget                                          
      40    max_concurrent_trials: 2     # trials running at the same mom
          ent, all visitors together
      41    max_wrong_codes: 5           # wrong access codes before a br
          owser session is locked
  ⎿  Updated src\tribunal\budget.py +9
      43      return (prompt_bytes / 2 * price_in + max_tokens * price_ou
          t) / 1e6 * SAFETY_FACTOR
      44 
      45 
      46 +TRIAL_REQUEST_BYTES = 40_000  # more than any request of a tria
         +l, the judges' included (tested on the v2 demo run)            
      47 +                                                               
      48 +                                                               
      49 +def trial_estimate(seats: dict[str, dict[str, Any]]) -> float: 
      50 +    """A cautious ceiling for one whole trial, one call per rol
         +e. 0 if no role is played through OpenRouter."""               
      51 +    return sum(estimate_usd(TRIAL_REQUEST_BYTES, s["max_tokens"
         +], s["price_in"], s["price_out"])                              
      52 +               for s in seats.values() if s["provider"] == METE
         +RED)                                                           
      53 +                                                               
      54 +                                                               
      55  # --- what OpenRouter says about the key ----------------------
          ----------------------------------------
      56 
      57  class KeyCredit(NamedTuple):
  ⎿  Updated src\tribunal\config.py +1 -1
      185      return float(value)
      186 
      187 
      188 -APP_KEYS = ("daily_trial_cap", "max_concurrent_trials", "max_w
          -rong_codes")                                                  
      188 +APP_KEYS = ("daily_trial_cap", "daily_trial_cap_v2", "max_conc
          +urrent_trials", "max_wrong_codes")                            
      189 
      190 
      191  def app_settings(cfg: dict[str, Any] | None = None) -> dict[st
           r, int]:
  ⎿  Updated src\tribunal\ui\about.py +14
      3 
      4  import streamlit as st
      5 
      6 +from tribunal.config import load_config                         
      7  from tribunal.ui import common
      8 
      9  PIPELINE = """
     ...
      54          "4. Each judge gives exactly one of two verdicts, **JUS
          TIFIED** or **NOT JUSTIFIED**, with its main "
      55          "principle, reasons, strongest objection and the doubt 
          that could flip its ruling."
      56      )
      57 +    st.subheader("Two versions")                               
      58 +    st.markdown(                                               
      59 +        "The same trial exists in two versions.\n\n"           
      60 +        f"- **v1:** one model, `{common.roster_rows('v1')[0]['M
         +odel']}`, plays all seven roles.\n"                            
      61 +        "- **v2:** seven different models, each from a differen
         +t family, play one role each:"                                 
      62 +    )                                                          
      63 +    st.table(common.roster_rows("v2", families=True))          
      64 +    st.markdown(                                               
      65 +        "Everything else is the same in both: the charge sheet,
         + the profiles, the sequence, the output formats and "          
      66 +        f"the reasoning setting (`{load_config()['versions']['r
         +easoning']}`). That setting is a name: two models set "        
      67 +        "to it may not think equally long, and answers also cha
         +nge from run to run. One trial of each version shows "         
      68 +        "how they can differ, not how they always do."         
      69 +    )                                                          
      70      st.subheader("The rules that never bend")
      71      st.markdown(
      72          "- **Advocates are isolated.** An advocate never sees a
          nother advocate's argument.\n"
  ⎿  Updated src\tribunal\ui\common.py +22
      13 
      14  from tribunal import app_secrets
      15  from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS, Assets
          , load_all
      16 +from tribunal.config import roster                             
      17  from tribunal.storage import RUNS_DIR
      18 
      19  CASE_ID = "TRB-JS-001"
     ...
      27      "Download a run (JSON) if you want to keep it."
      28  )
      29 
      30 +# vendor part of an OpenRouter model name -> the model family, 
         +as a reader knows it                                           
      31 +FAMILIES = {"google": "Google", "meta": "Meta", "minimax": "Min
         +iMax", "moonshotai": "Moonshot AI",                            
      32 +            "openai": "OpenAI", "stepfun": "StepFun", "x-ai": "
         +xAI"}                                                          
      33 +                                                               
      34 
      35  def bootstrap() -> None:
      36      """Once per script run: take the app's secrets (st.secrets,
           then .env) into the environment."""
     ...
      59      return {s: a.advocates[s].side for s in ADVOCATE_SLUGS}
      60 
      61 
      62 +def roster_rows(version: str, families: bool = False) -> list[d
         +ict[str, str]]:                                                
      63 +    """One row per seat, from config.yaml: who plays it in this
         + version."""                                                   
      64 +    rows = []                                                  
      65 +    for slug, seat in roster(version).items():                 
      66 +        row = {"Seat": names()[slug], "Model": seat["model"]}  
      67 +        if families:                                           
      68 +            vendor = seat["model"].split("/")[0]               
      69 +            row["Family"] = FAMILIES.get(vendor, vendor)       
      70 +        rows.append(row)                                       
      71 +    return rows                                                
      72 +                                                               
      73 +                                                               
      74 +def plain(text: str) -> str:                                   
      75 +    """An error message as it is: Streamlit would read the text
         + between two dollar signs as a formula."""                     
      76 +    return text.replace("$", "\\$")                            
      77 +                                                               
      78 +                                                               
      79  def friendly_time(iso: str | None) -> str:
      80      from datetime import datetime
      81 
  ⎿  … +4 files changed
     src\tribunal\ui\jobs.py
     src\tribunal\ui\limits.py
     src\tribunal\ui\run_page.py
     +1 more
● Now the tests, including the FR10 scan with real v1, v2 and earlier runs
  loaded.

● Bash(cd /d/Tribunal; sed -i 's/started_today\b/started_today()/;
      s/\.running\b/.running()/' tests/test_limits.py; sed -i
      's/LIMITS\.started_today\b/LIMITS.started_to…)
  ⎿  bringing up nodes...

     ........F.............................................................
     … +87 lines (ctrl+o to expand)
  ⎿  Updated tests\test_limits.py +19 -6
      12          lim.finish()
      13      blocked = lim.try_start()
      14      assert not blocked.ok and "daily limit of 2" in blocked.rea
          son and "midnight UTC" in blocked.reason
      15 -    assert lim.started_today == 2 and lim.running == 0         
      15 +    assert lim.started_today() == 2 and lim.running() == 0     
      16 
      17 
      18  def test_the_concurrency_cap_blocks_until_a_trial_finishes():
     ...
      20      assert lim.try_start().ok
      21      blocked = lim.try_start()
      22      assert not blocked.ok and "running right now" in blocked.re
          ason
      23 -    assert lim.started_today == 1  # a refused start is not cou
         -nted                                                           
      23 +    assert lim.started_today() == 1  # a refused start is not c
         +ounted                                                         
      24      lim.finish()
      25 -    assert lim.try_start().ok and lim.started_today == 2       
      25 +    assert lim.try_start().ok and lim.started_today() == 2     
      26 
      27 
      28  def test_the_count_resets_at_midnight_utc():
     ...
      32      lim.finish()
      33      assert not lim.try_start().ok
      34      day["d"] += timedelta(days=1)
      35 -    assert lim.started_today == 0 and lim.try_start().ok       
      35 +    assert lim.started_today() == 0 and lim.try_start().ok     
      36 
      37 
      38  def test_finish_never_goes_below_zero():
      39      lim = TrialLimits(5, 2)
      40      lim.finish()
      41      lim.finish()
      42 -    assert lim.running == 0 and lim.try_start().ok and lim.try_
         -start().ok and not lim.try_start().ok                          
      42 +    assert lim.running() == 0 and lim.try_start().ok and lim.tr
         +y_start().ok and not lim.try_start().ok                        
      43 
      44 
      45  def test_many_visitors_at_once_cannot_get_past_the_cap():
     ...
      53      threads = [threading.Thread(target=visitor) for _ in range(
          50)]
      54      [t.start() for t in threads]
      55      [t.join() for t in threads]
      56 -    assert sum(results) == 10 and lim.started_today == 10      
      56 +    assert sum(results) == 10 and lim.started_today() == 10    
     … +13 lines (ctrl+o to expand)
  ⎿  Updated tests\test_app_run.py +115 -11
       4 
       5  import pytest
       6  import streamlit as st
       7 -from app_helpers import BANNED, all_text, app, fake_factory    
       8 -from helpers import GEMINI_KIT, Router                         
       7 +from app_helpers import BANNED, all_text, app, fake_factory, v2
         +_factory                                                       
       8 +from helpers import GEMINI_KIT, OPENROUTER_KIT, Router         
       9 
      10 +from tribunal import budget                                    
      11 +from tribunal.budget import BudgetGuard, KeyCredit, trial_estim
         +ate                                                            
      12 +from tribunal.config import REPO_ROOT, load_config, roster     
      13  from tribunal.ui import run_page
      14  from tribunal.ui.limits import TrialLimits
      15 
     ...
      35  LIMITS = TrialLimits(10, 2)
      36 
      37 
      35 -def use(router, missing_key=None):                             
      36 -    run_page.DEPS = run_page.Deps(factory=fake_factory(router),
         - missing_key=lambda: missing_key)                              
      38 +def use(router, missing_key=None, v2_router=None):             
      39 +    v2 = v2_router or Router(OPENROUTER_KIT)                   
      40 +    run_page.DEPS = run_page.Deps(factory=lambda version: v2_fa
         +ctory(v2) if version == "v2" else fake_factory(router),        
      41 +                                  missing_key=lambda version: m
         +issing_key)                                                    
      42 
      43 
      44  def page(tmp_path):
     ...
      80      assert not at.exception
      81      assert "job" not in at.session_state and not list(tmp_path.
          glob("*.json"))
      82      assert any("not right" in e.value for e in at.error)
      78 -    assert LIMITS.started_today == 0 and LIMITS.running == 0   
      83 +    assert LIMITS.started_today() == 0 and LIMITS.running() == 
         +0                                                              
      84 
      85 
      86  def test_too_many_wrong_codes_lock_the_session_even_for_the_rig
          ht_code(tmp_path):
     ...
      91      at = button(at).click().run()  # the stale button is still 
          there in that run: the lock holds on the next one
      92      assert button(at) is None and not at.text_input and "job" n
          ot in at.session_state
      93      assert any("Too many wrong access codes" in e.value for e i
          n at.error)
      89 -    assert not list(tmp_path.glob("*.json")) and LIMITS.started
         -_today == 0                                                    
      94 +    assert not list(tmp_path.glob("*.json")) and LIMITS.started
         +_today() == 0                                                  
      95 
     … +140 lines (ctrl+o to expand)
  ⎿  Updated tests\test_app_secrets.py +3 -3
      12 
      13  def test_repo_app_settings_are_positive_integers():
      14      s = app_settings()
      15 -    assert s == {"daily_trial_cap": 10, "max_concurrent_trials"
         -: 2, "max_wrong_codes": 5}                                     
      15 +    assert s == {"daily_trial_cap": 10, "daily_trial_cap_v2": 3
         +, "max_concurrent_trials": 2, "max_wrong_codes": 5}            
      16 
      17 
      18  @pytest.mark.parametrize("bad", [0, -1, "5", None, 2.5, True])
      19  def test_bad_app_settings_are_refused(bad):
      20 -    for key in ("daily_trial_cap", "max_concurrent_trials", "ma
         -x_wrong_codes"):                                               
      21 -        cfg = {"app": {"daily_trial_cap": 1, "max_concurrent_tr
         -ials": 1, "max_wrong_codes": 1}}                               
      20 +    for key in ("daily_trial_cap", "daily_trial_cap_v2", "max_c
         +oncurrent_trials", "max_wrong_codes"):                         
      21 +        cfg = {"app": {"daily_trial_cap": 1, "daily_trial_cap_v
         +2": 1, "max_concurrent_trials": 1, "max_wrong_codes": 1}}      
      22          cfg["app"][key] = bad
      23          with pytest.raises(ConfigError, match=key):
      24              app_settings(cfg)
  ⎿  Updated tests\app_helpers.py +21 -1
       4  import re
       5  from pathlib import Path
       6 
       7 -from helpers import GEMINI_KIT, RATE, Router                   
       7 +from helpers import GEMINI_KIT, OPENROUTER_KIT, RATE, Router   
       8  from streamlit.testing.v1 import AppTest
       9 
      10 +from tribunal.config import roster                             
      11  from tribunal.graph import run_trial
      12  from tribunal.llm import LLMClient
      13 
     ...
      24      return run_trial(seed=seed, factory=fake_factory(router), r
          uns_dir=runs_dir, source=source)
      25 
      26 
      27 +def v2_factory(router):                                        
      28 +    """Fake clients for the real v2 roster of config.yaml."""  
      29 +    seats = roster("v2")                                       
      30 +    return lambda slug: LLMClient({**seats[slug], **RATE}, crea
         +te=router, sleep=lambda s: None)                               
      31 +                                                               
      32 +                                                               
      33 +def make_v2_run(runs_dir: Path, *, script=None, seed=20261228, 
         +source="cli"):                                                 
      34 +    return run_trial(seed=seed, version="v2", factory=v2_factor
         +y(Router(OPENROUTER_KIT, script=script)),                      
      35 +                     runs_dir=runs_dir, source=source)         
      36 +                                                               
      37 +                                                               
      38 +def copy_earlier_run(runs_dir: Path) -> str:                   
      39 +    """One of the real runs from before the two versions, byte 
         +for byte. Returns its run id."""                               
      40 +    source = ROOT / "runs" / "20261223T083129Z_13172617.json"  
      41 +    runs_dir.mkdir(parents=True, exist_ok=True)                
      42 +    (runs_dir / source.name).write_bytes(source.read_bytes())  
      43 +    return "13172617"                                          
      44 +                                                               
      45 +                                                               
      46  def app(runs_dir: Path, **env) -> AppTest:
      47      import os
      48 
  ⎿  Updated tests\test_app.py +81 -1
       3  import os
       4 
       5  import pytest
       6 -from app_helpers import BANNED, all_text, app, make_run        
       6 +from app_helpers import BANNED, all_text, app, copy_earlier_run
         +, make_run, make_v2_run                                        
       7  from helpers import GEMINI_KIT
       8  from test_graph import BAD_ADVOCATE, BAD_JUDGE
       9 
      10  from tribunal.assets import ADVOCATE_SLUGS, JUDGE_SLUGS
      11 +from tribunal.config import roster                             
      12 
      13 
      14  @pytest.fixture(autouse=True)
     ...
      183      assert "Runs made on the hosted app are temporary" in all_
           text(at)
      184 
      185 
      186 +def three_kinds(folder):                                      
      187 +    """v2 first and v1 last in time, so the order on the page 
          +cannot come from the dates alone."""                          
      188 +    earlier = copy_earlier_run(folder)                        
      189 +    v1 = make_run(folder, seed=1).run_id                      
      190 +    v2 = make_v2_run(folder).run_id                           
      191 +    return v1, v2, earlier                                    
      192 +                                                              
      193 +                                                              
      194 +def test_demo_runs_are_ordered_v1_then_v2_then_the_earlier_run
          +s_and_each_has_its_label(tmp_path):                           
      195 +    v1, v2, earlier = three_kinds(tmp_path)                   
      196 +    hosted = make_v2_run(tmp_path, source="app").run_id       
      197 +    at = app(tmp_path).run()                                  
      198 +    options = list(at.selectbox[0].options)                   
      199 +    assert [next(i for i in (v1, v2, earlier, hosted) if i in 
          +o) for o in options] == [v1, v2, earlier, hosted]             
      200 +    assert "Demo · v1 · " in options[0] and "Demo · v2 · " in 
          +options[1] and "Hosted app · v2 · " in options[3]             
      201 +    assert "Demo · earlier v1 run, thinking high · " in option
          +s[2]                                                          
      202 +                                                              
      203 +                                                              
      204 +def test_the_version_filter_shows_only_that_version(tmp_path):
      205 +    v1, v2, earlier = three_kinds(tmp_path)                   
      206 +    at = app(tmp_path).run()                                  
      207 +    assert len(at.selectbox[0].options) == 3                  
      208 +    for wanted, run_id, label in (("v1", v1, "v1"), ("v2", v2,
          + "v2"), ("earlier", earlier, "earlier v1 run, thinking high"))
          +:                                                             
      209 +        at = at.radio(key="version_filter").set_value(wanted).
          +run()                                                         
     … +64 lines (ctrl+o to expand)
  ⎿  (timeout 5m)

● Two failures, both from the FR10 scan matching "tally" in real agent text.
  I'll check which word it is before touching the scan.

● Bash(cd /d/Tribunal; grep -ohiE "\w*tall(y|ie)\w*" runs/2*.json | sort | uniq
      -c; sed -i
      's/r"majority|tally|unanimous/r"majority|\\btall(?:y|ies|ied)|unanimous/'
      te…)
  ⎿       32 fundamentally
     78:    r"majority|\btall(?:y|ies|ied)|unanimous|consensus|overall (?:v
     erdict|ruling|result|outcome)|combined (?:verdict|ruling)|"
     … +48 lines (ctrl+o to expand)
  ⎿  Updated tests\app_helpers.py +1 -1
      75 
      76  # What no page may say (FR10). The About page states the rule w
          ithout these words.
      77  BANNED = re.compile(
      78 -    r"majority|tally|unanimous|consensus|overall (?:verdict|rul
         -ing|result|outcome)|combined (?:verdict|ruling)|"              
      78 +    r"majority|\btall(?:y|ies|ied)|unanimous|consensus|overall 
         +(?:verdict|ruling|result|outcome)|combined (?:verdict|ruling)|"
      79      r"verdict count|\b(?:one|two|three|[0-3]) (?:of|out of) (?:
          the )?(?:three|3) (?:judges|rulings)\b|"
      80      r"\b\d\s*[-\u2013:]\s*\d\s*(?:for|to|in favou?r)|split (?:d
          ecision|verdict|ruling)",
      81      re.IGNORECASE,
  ⎿  Updated tests\test_app.py +7
      248          assert same in text
      249 
      250 
      251 +def test_the_fr10_words_are_found_but_not_inside_other_words()
          +:                                                             
      252 +    for bad in ("the tally", "Tally: 2", "a tallied result", "
          +2-1 for Jon", "majority", "two of three judges", "combined ver
          +dict"):                                                       
      253 +        assert BANNED.search(bad), bad                        
      254 +    for fine in ("she acted brutally", "it is totally unclear"
          +, "a mentally hard choice"):                                  
      255 +        assert not BANNED.search(fine), fine                  
      256 +                                                              
      257 +                                                              
      258  def test_the_repos_own_runs_render_and_say_no_tally():
      259      """The real demo runs, with real model names and real ruli
           ngs."""
      260      from app_helpers import ROOT
  ⎿  Updated README.md +7 -4
      33    setting (`medium`). `medium` is the name of a setting and may
           not mean the same amount of thinking
      34    in two different models.
      35  - The models are chosen in `config.yaml` under `versions`, and
          nowhere else.
      36 +- One demo trial of each version is in `runs/`, both with seed 
         +20261228, so each judge saw the arguments in the same          
      37 +  order. It is one pair of runs: it shows how the versions can 
         +differ, not how they always do.                                
      38  - Trials saved before the two versions existed are labelled "ea
          rlier v1 run, thinking high". They are
      39    not the v1 runs to compare with v2.
      40 
     ...
      46 
      47  Open the address it prints (usually http://localhost:8501). Bro
          wsing the saved demo trials needs no key.
      48  To start a new trial from the page, create `.streamlit/secrets.
          toml` from `.streamlit/secrets.toml.example`
      47 -(it is git-ignored) with your `GEMINI_API_KEY` and an `ACCESS_C
         -ODE`. A `.env` file with `GEMINI_API_KEY`                      
      48 -also works for the key. The command line does the same job with
         -out the page:                                                  
      49 +(it is git-ignored) with your `GEMINI_API_KEY` (v1), `OPENROUTE
         +R_API_KEY` (v2) and an `ACCESS_CODE`. A `.env` file            
      50 +also works for the keys. The **Run a trial** page lets you choo
         +se v1 or v2 and shows who plays each seat. The command line doe
         +s the same job without the page:                               
      51 
      52  ```
      53  uv run python -m tribunal.cli run --seed 20261223     # one ful
          l trial, saved to runs/
     ...
      79 
      80     Click **Save**.
      81  5. Click **Deploy**. The first build takes a few minutes.
      80 -6. Open the app. Check that the **Trials** page shows the two d
         -emo trials, and that **Run a trial** asks for                  
      82 +6. Open the app. Check that the **Trials** page shows the four 
         +demo trials (v1, v2, two earlier v1), and that **Run a trial** 
         +asks for                                                       
      83     the access code. Put the app's URL here in this README.
      84 
      85  What to know about the hosted app:
      86 
      87  - **Cost protection.** Reading saved trials is free. A new tria
          l needs the access code (with no `ACCESS_CODE` set, the
      88    page is closed), runs one at a time per browser session, and
          is capped for the whole app by `app:` in
      87 -  `config.yaml` (10 new trials a day and 2 at once, by default)
         -. These counters live in memory, so they reset                 
      89 +  `config.yaml` (10 new v1 trials and 3 new v2 trials a day, an
         +d 2 at once, by default). A v2 trial also starts only if       
      90 +  its worst case fits the OpenRouter budget: our own ceiling an
         +d the credit left on the key. These counters live in memory, so
         + they reset                                                    
      91    when the app restarts or wakes up. Keep the access code priva
          te, and set a spending limit on the API key.
      92  - **Runs are temporary.** The server's disk is wiped when the a
          pp restarts, so trials made on the hosted app
      93    disappear. Each trial has a **Download this run (JSON)** butt
          on. The demo trials come from the repository
  ⎿  Updated SPEC.md +4 -1
      90  | FR6 | Argument order is shuffled per judge, seeded and record
          ed |
      91  | FR7 | Each trial is saved as JSON with prompts, raw and parse
          d outputs, retries, model settings, tokens, latency and git com
          mit |
      92  | FR8 | One CLI command runs a full trial, and a failed trial c
          an be resumed from saved state |
      93 -| FR9 | The web app shows saved trials and can start a new tria
         -l |                                                            
      93 +| FR9 | The web app shows saved trials (filtered by version, wi
         +th the model on every card) and can start a new v1 or v2 trial 
         +|                                                              
      94  | FR10 | No code path computes or displays a majority or combin
          ed verdict |
      95  | FR11 | A trial runs as v1 (one model for all 7 roles) or v2 (
          7 different models). Both get identical prompts and the same re
          asoning setting, and the run record stores the version and ever
          y agent's provider and model |
      96  | FR12 | OpenRouter spending is limited by our own budget and b
          y the credit OpenRouter reports for the key, both checked befor
          e every call, and every call's cost is recorded |
     ...
      143  | 7 | Thu 24 | Evaluation | Results table is in the README |
      144  | 8 | Thu 24, by 20:00 | Polish, README, final deploy | Fresh
           clone runs from the README |
      145  | 9 | Mon 28 | Two versions: roster, OpenRouter, budget guard,
            v2 candidates | v1 and v2 differ only in models (tested); the
            user picks the v2 roster |
      146 +| 10 | Mon 28 | First live runs of v1 and v2, both versions in
          + the web app | A demo run of each version is saved; the app st
          +arts and shows both |                                         
      147 
      148  ## 11. Known risks and decisions
      149 
     ...
      160    usage and remaining credit from `GET /api/v1/key` as the sou
           rce of truth, with reservations for
      161    calls in flight. If the endpoint cannot be reached it adds u
           p our saved calls, as before.
      162    `budget.openrouter_usd` (4.50) stays as our own lower ceilin
           g.
      163 +- **2026-12-28 (Session 10): the web app starts both versions.
          +** v2 has its own daily cap                                   
      164 +  (`app.daily_trial_cap_v2`, 3) and starts only if a whole tri
          +al's worst case fits the budget.                              
      165  - **2026-12-28 (Session 9): two versions required.** The profe
           ssor published an updated asset
      166    pack (SHA-256 `d3e4d486cb9e06a751cda38d5153975ec6bbb15522809
           c1d8783901e3bb3d916`, replacing
      167    `ff1af5391fb35dd5c4d53f330e1485a8aa0fc34d9c0fbc2f9863e8835c5
           c6ab4`). The only change is the "Two
  ⎿  (timeout 5m)

● It was "fundamentally", a false alarm now fixed with a word boundary. Next,
  what the real runs still match.

  Ran 1 shell command (ctrl+o to expand)

● That quote is Daenerys's own argument, not the app's summary, so for real runs
  I'll strip the agents' lines before scanning and leave the banned word list
  alone. · summary

● Bash(cd /d/Tribunal; cat > "$TEMP/ed.py" <<'E'
      from pathlib import Path…)
  ⎿  27 passed in 37.13s
  ⎿  Updated tests\test_app.py +16 -1
      255          assert not BANNED.search(fine), fine
      256 
      257 
      258 +def strings(node) -> list[str]:                               
      259 +    """Every sentence an agent wrote (not the short tags and v
          +erdict words)."""                                             
      260 +    if isinstance(node, str):                                 
      261 +        return [node] if len(node) > 20 else []               
      262 +    return [s for child in (node.values() if isinstance(node, 
          +dict) else node) for s in strings(child)]                     
      263 +                                                              
      264 +                                                              
      265  def test_the_repos_own_runs_render_and_say_no_tally():
      266      """The real demo runs, with real model names and real ruli
           ngs."""
      267      from app_helpers import ROOT
     ...
      271      assert kinds == ["v1", "v2"] + ["earlier v1 run, thinking 
           high"] * 2
      272      for i in range(4):
      273          at = at.selectbox[0].select_index(i).run()
      267 -        assert not at.exception and not BANNED.search(all_text
          -(at)), BANNED.search(all_text(at))                            
      274 +        assert not at.exception                               
      275 +        page, run_id = all_text(at), at.selectbox[0].value    
      276 +        [path] = (ROOT / "runs").glob(f"*_{run_id}.json")     
      277 +        said = sorted((s for e in json.loads(path.read_text(en
          +coding="utf-8"))["agents"].values()                           
      278 +                       for s in strings(e["output"])), key=len
          +, reverse=True)                                               
      279 +        assert len(said) > 50 and all(s in page for s in said)
      280 +        for sentence in said:  # an advocate may say "consensu
          +s"; the app around it may not                                 
      281 +            page = page.replace(sentence, "")                 
      282 +        assert not BANNED.search(page), BANNED.search(page)   
      283 
      284 
      285  def test_the_run_json_can_be_downloaded(tmp_path):
  ⎿  (timeout 5m)

● Committing with the full suite. Alongside it, I'm starting the real server and
  taking a headless browser screenshot of each page.

  Read 3 files, ran 2 shell commands (ctrl+o to expand)

● The About page renders well, but two shots were taken before the first load
  finished, so that's not proof yet. I'll fix the dark-mode diagram contrast and
  retake the screenshots once the server is warmed up. · summary

● Bash(cd /d/Tribunal; sed -i 's/node \[shape=box, style="rounded",
      fontname="Helvetica"\]; edge \[color="#666666"\];/node [shape=box,
      style="rounded", fontname="Helve…)
  ⎿  12:  node [shape=box, style="rounded", fontname="Helvetica", color="#8
     08080", fontcolor="#808080"]; edge [color="#808080"];
     SUCCESS: The process with PID 24204 has been terminated.
     … +6 lines (ctrl+o to expand)
  ⎿  Updated src\tribunal\ui\about.py +1 -1
       9  PIPELINE = """
      10  digraph tribunal {
      11    rankdir=LR; bgcolor="transparent";
      12 -  node [shape=box, style="rounded", fontname="Helvetica"]; edge
         - [color="#666666"];                                            
      12 +  node [shape=box, style="rounded", fontname="Helvetica", color
         +="#808080", fontcolor="#808080"]; edge [color="#808080"];      
      13    sheet [label="Charge sheet\\n(F1-F8, Q1-Q6, R1-R5)"];
      14    jon [label="Jon Snow\\n(defense)"]; tyrion [label="Tyrion Lan
          nister\\n(defense)"];
      15    dany [label="Daenerys Targaryen\\n(prosecution)"]; gw [label=
          "Grey Worm\\n(prosecution)"];
  ⎿  (timeout 3m 20s)

  Read 3 files (ctrl+o to expand)

● The pages render correctly in a real browser. What's left is the audit log
  entry, the final commit and the push.

● Bash(cd /d/Tribunal; cat >> docs/AUDIT_LOG.md <<'E'…)
  ⎿  be7ec08 17:29 feat(ui): v1 and v2 in the web app: version choice with
     roster, separate daily caps, budget check, filter, About
     ae141b8 17:24 feat(runs): v1 demo run at medium, same seed as the v2 d
     … +28 lines (ctrl+o to expand)
  ⎿  Updated docs\AUDIT_LOG.md +81
      791 
      792  Session 10: v1 demo runs at medium, v2 demo runs, and
      793  starting v2 from the web app.
      794 +                                                              
      795 +## Session 10: first live runs of v1 and v2, both versions in 
          +the web app                                                   
      796 +                                                              
      797 +- **Date and time:** 2026-12-28, first commit 14:42, this entr
          +y 17:35                                                       
      798 +- **Goal:** one live trial of each version with the same seed,
          + and web app support for both. Deadline Tue 29 Dec, 23:55.    
      799 +- **Plan:** `docs/plans/session-10.md` (approved before any co
          +de was written).                                              
      800 +                                                              
      801 +### The OpenRouter key                                        
      802 +                                                              
      803 +Issued by the professor; its cap is set on his side. Read from
          + `GET /api/v1/key` before the v2 trial (14:39 local time):    
      804 +**limit $5.00, no reset, $0.1016 used, $4.8984 left.** After t
          +he v2 trial: $0.2151 used, $4.7849 left. Both times the       
      805 +usage equals the sum of our saved calls.                      
      806 +                                                              
      807 +**Budget guard:** the remaining credit OpenRouter reports is n
          +ow the source of truth, with reservations for calls in        
      808 +flight on top. A call finished in the last minute is counted a
          +s well, because the report could lag. If the endpoint cannot  
      809 +be reached, the guard adds up our saved calls as before. `budg
          +et.openrouter_usd` (4.50) stays as our own lower ceiling.     
      810 +This also fixes a gap from Session 9: the hosted app forgets i
          +ts runs on a restart, but OpenRouter does not.                
      811 +                                                              
      812 +### The two live trials (seed 20261228, `medium`, clean commit
          +)                                                             
      813 +                                                              
      814 +| | v2, run `f8a00ffd` | v1, run `2ca5d153` |                 
      815 +|---|---|---|                                                 
      816 +| Status | ok | ok |                                          
      817 +| Wall-clock time | 137.9 s | 66.0 s |                        
      818 +| Cost | $0.1136 | not reported by Gemini |                   
      819 +| Valid on the first try | 6 of the 7 agents | all 7 agents | 
      820 +| Calls | 9 | 7 |                                             
      821 +                                                              
      822 +v2, per agent:                                                
      823 +                                                              
      824 +| Seat | Model | Cost | Retries | First try valid | Time | Thi
          +nking tokens |                                                
      825 +|---|---|---|---|---|---|---|                                 
      826 +| Jon Snow | x-ai/grok-4.7 | $0.0554 | 0 | yes | 82.7 s | 7301
          + |                                                            
      827 +| Tyrion | moonshotai/kimi-k3.2-flash | $0.0050 | 2 | no | 22.
          +6 s | 79 |                                                    
      828 +| Daenerys | stepfun/step-5 | $0.0042 | 0 | yes | 7.7 s | 0 | 
      829 +| Grey Worm | meta/muse-ember-1.1 | $0.0008 | 0 | yes | 9.2 s 
          +| 1240 |                                                      
      830 +| Judge A | google/gemini-3.8-flash | $0.0134 | 0 | yes | 24.9
          + s | 1630 |                                                   
     … +44 lines (ctrl+o to expand)
  ⎿  (timeout 6m 40s)

  Read 1 file (ctrl+o to expand)

● Session 10 is finished and pushed to main (dc4eccd). Both versions ran live,
  and the app can now start and show both. The full suite passes: 1,077 passed,
  2 live tests skipped. All four pages also rendered in a real browser on your
  machine, but I didn't start a trial from the page with real keys.

  Live trials (seed 20261228, medium)

  ┌─────────────────┬───────────────┬────────────────────────┐
  │                 │ v2 (f8a00ffd) │     v1 (2ca5d153)      │
  ├─────────────────┼───────────────┼────────────────────────┤
  │ Status          │ ok            │ ok                     │
  ├─────────────────┼───────────────┼────────────────────────┤
  │ Wall-clock time │ 137.9 s       │ 66.0 s                 │
  ├─────────────────┼───────────────┼────────────────────────┤
  │ Cost            │ $0.1136       │ not reported by Gemini │
  ├─────────────────┼───────────────┼────────────────────────┤
  │ Valid first try │ 6 of 7 agents │ 7 of 7 agents          │
  └─────────────────┴───────────────┴────────────────────────┘

  Main risk: in v2, Tyrion (kimi-k3.2-flash) went over the 120-word closing
  limit twice and passed on the last allowed attempt. A later v2 trial could
  fail there. If one does, just run it again.

  OpenRouter key and cli spend

  - Your professor's cap is confirmed: $5.00, and it never resets.
  - Spend: $0.2151 used and $4.7849 left on the key, or $4.2849 under our own
    $4.50 ceiling. OpenRouter's figure matches our records.
  - Budget guard: it now uses the credit OpenRouter reports, so it stays correct
    even after the hosted app restarts.

  Before you redeploy

  In Streamlit, open Settings > Secrets and check that GEMINI_API_KEY,
  OPENROUTER_API_KEY and ACCESS_CODE are all there. Then reboot the app.

  What to check afterwards

  1. Trials: the list shows four demo runs in this order: v1, v2, then two
     labelled "earlier v1 run, thinking high".
  2. Filter: each version option shows only its own runs.
  3. v2 run: the seven cards each name a different model, and no page shows a
     count or combined verdict.
  4. About: the v2 table has seven models and seven families, and the diagram is
     readable.
  5. Run a trial, without spending: choose v2 and check that the table changes
     and the counter says "0 of 3". Then enter a wrong code and check that it is
     refused.
  6. One real v2 trial: this costs about $0.11 and takes 2 to 4 minutes. It's
     the only way to prove the hosted OpenRouter key works. Download its JSON,
     because hosted runs are wiped on restart.

  Still open before Tue 29 Dec, 23:55

  - Transcripts: docs/sessions/ doesn't exist, so that link on the About page is
    broken. Export the sessions there as session-N.md, after checking them for
    keys and personal details.
  - App URL: make sure it's in the README.
  - Evaluation and polish: Sessions 7 and 8 still aren't done. The spec promises
    evaluation results in the README, so do Session 7 next if there's time.

✻ Baked for 9m 59s · done 5:33 PM

※ recap: The Tribunal needs its one-model and seven-model versions live by Tuesday 23:55; both ran successfully and the app supports both, pushed to main. Next, add OPENROUTER_API_KEY to Streamlit secrets, reboot the app, and check the hosted pages.