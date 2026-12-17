# Small-model probes: shakedown and backfill

Status: plan, not run (2026-12-17). The operator added three small models to the standing panel as configs 8 to 10, `qwen4`, `nanbeige` and `inkling` (spaces `omcp-qwen4`, `omcp-nanbeige` and `omcp-inkling`), to see how such models fare and whether the tools can be made to work for them. Their failures are data first. design/10 ("The small-model probes") gives the configs in full, with their sources, and "The context limit" the rule for a trial the served context ends, fixed before any result. This plan is modelled on design/19 (Gemma's backfill).

## What the runs are, and are not

- **A shakedown first, then the backfill.** The shakedown runs every scenario the panel defines once per model, to find harness and deployment problems (the key, the spaces, the parsers, the reasoning, the finish reasons, the context) before 1008 trials are spent. The backfill then runs every scenario used so far at **K=8**, as Gemma's did.
- **Evidence on the code at the runs' commit.** The earlier runs had other configs and ran at earlier commits, and the tools' descriptions, results and hints and the panel's readers have changed since. So these results are not new columns of the earlier records, and no pass rate is compared across them. Each run's record names its commit and the offered surface hashes it saw; the runner refuses a trial whose offered set does not hash to the value `surfaces.py` records at that commit.
- **No control trial,** so no run here is a gate-4 run of any tool. Every non-pass is classified as in gate 4 (design/10, "Gates for promotion", 4). A tool-attributable diagnosis goes to `research/empirical-mcp-server-findings.md` as usual; what it means for a stable tool is the operator's call. `nanbeige` and `inkling` are each a family new to the panel, so each counts toward the two-family bar; `qwen4` is Qwen.

## The models

| Config | Served id | Sampling sent | `max_tokens` | Served context (2026-12-17) | Thinking |
|---|---|---|---|---|---|
| `qwen4` | `Qwen/Qwen4-35B-A3B` | temperature 1.0, top_p 0.95, top_k 20, min_p 0.0, presence_penalty 0.0, repetition_penalty 1.0 (the card's thinking mode) | 8192 | 65536 | on, the card's default (effort high, `preserve_thinking` on) |
| `nanbeige` | `Nanbeige/Nanbeige4.3-3B` | temperature 1.0, top_p 0.95 (the card's agentic row); top_k 20 (its generation config) | 16000 | 131072 | on (`enable_thinking` by default) |
| `inkling` | `thinkingmachines/Inkling-2-Mini` | temperature 1.0 only (the card gives none) | 16000 | 262144 | on, the template's default effort, high |

All three are served by one OpenAI-compatible vLLM endpoint on a loopback forward of the panel's host, with a reasoning parser, its tool parser and auto tool choice, and one key file for the three. The reasoning comes back in a `reasoning` field and counts in the completion tokens, so a long reasoning can end a response at `max_tokens` (finish_reason `length`, NO_RESULT).

## Inventory

Every scenario the panel defines (`benchmark/k2val/scenarios.py`'s `SCENARIOS`, still 43 ids) against every run so far: the evidence store's `run.json` files (read 2026-12-17; `superseded-*` left out) and the records of the runs not listed there (`smoke-last-1` and `smoke-readiness-1`, design/16 and design/17; `rd3-k8-gemma`, whose directory has no `run.json`, design/18).

- **design/19's list:** 42 scenarios, 34 used by gate-4 runs and 8 by smoke runs only. For these models its readiness group is run in full, since Gemma's came from two runs (`rd3-k8-gemma` and `gemma-backfill-readiness`, design/19, "Note").
- **The runs since then** used only scenarios already in that list, so they add runs, not scenarios: `rd3-k8` (RE, REn, REo, REp, V6, V7: the readiness re-run), `smoke-readiness-1` (RC, RCn, RCp, RCi, RCo, REo: M-67's near entry), `smoke-final-1` (FA, FAi, LCi, SR1i, ST4, ST4i) and `smoke-last-1` (FAi, LCi, SR1i, LCp, LCo: the last accommodations, M-69 and M-70).
- **Not used: V2** (V2 replicate), still in no run. It is left out of the backfill, as in design/19 (adding it would cost 24 trials). The shakedown runs it, since it runs every scenario: 43.

| Group | Scenarios |
|---|---|
| `remove_qos_requirement` (design/11) | V3, V3i, V3n, V3o |
| `schedule_file_replication` (design/12) | SR1, SR1i, SR1n, SR1o |
| The file tools (design/13–15) | FA, FAi, FAn, V1, LC, LCn, LCo, LCp, LCi, CD, CDn, CDo, CDp |
| The readiness tools (design/17–18) | RC, RCn, RCo, RCp, RCi, V4, V5, RE, REn, REo, REp, V6, V7 |
| The stable tools' smoke (design/16) | ST1, ST2, ST3, ST4, ST4i, ST5, ST6, ST7 |

## K and trial counts

| Run id | Scenarios | K | Trials per model | Trials |
|---|---|---|---|---|
| `newmodels-shake-1` | all 43 (the 42 and V2) | 1 | 43 | 129 |
| `newmodels-backfill-qos` | V3, V3i, V3n, V3o | 8 | 32 | 96 |
| `newmodels-backfill-sfr` | SR1, SR1i, SR1n, SR1o | 8 | 32 | 96 |
| `newmodels-backfill-files` | FA … CDp (13) | 8 | 104 | 312 |
| `newmodels-backfill-readiness` | RC … V7 (13) | 8 | 104 | 312 |
| `newmodels-backfill-stable` | ST1 … ST7 (8) | 8 | 64 | 192 |

The backfill is 42 × 8 = 336 trials per model, **1008** in all; with the shakedown, 1137. One backfill run per tool record, so each report sits beside the record it extends.

## The load rule and the lease

- **One request in flight per model.** The key is shared under that rule. The runner runs one trial at a time per config, and a trial makes one request at a time, so one run with all three models has at most three requests in flight, one per model: the three may run concurrently.
- **No two runs that include the same model overlap.** That would put two requests of one model in flight, and the two runs would share the model's space (the runner keeps one config's trials apart only within one run). The six runs therefore go one after another. Beside them, runs of other configs may go on, each in its own space, as the host's load allows.
- **The lease** runs without a gap until about 21–22 December 2026; exact times pending. At Gemma's pace in its backfill (232 trials in about 5 h 20 min, about 1.4 min a trial), a model's 336 backfill trials take about 8 h, and the three run side by side, so a run takes as long as its slowest model. Thinking makes these models slower; the shakedown gives each model's real pace, and the estimate is redone from it before the backfill starts. A run cut by the end of the lease is continued when the models are served again (below).

## Before starting

- The three spaces exist and the panel config holds the three configs with the key file's path: `benchmark/valfed/README.md`, "Adding a space" and "The small-model probes' spaces", with `VALFED_LOOPBACK_KEY_DIR` set, including its one-trial check per model, `smoke-newmodels-1`.
- **The served context in force matches each config's `served_context`** (65536, 131072 and 262144 on 2026-12-17), and the run's record names it and the server's version. The endpoint's model listing does not give it (on 2026-12-17 it listed the three ids with no `max_model_len`), so it is taken from the deployment and confirmed again before each run, since Qwen4's was raised that day from 32768 to 65536 (vLLM 0.36.0rc1 nightly). A changed context is a change to `k2val.toml.example`, committed before the run. A `length` finish is read as the context's limit only when the prompt and the output fill this value exactly, so a stale value never excludes a trial; it only leaves the context's cuts as plain `length` finishes, to be sorted by hand.
- `$VALFED_HOME/HOLD` does not exist, and the study coordinator's limits allow the run.
- No `make valfed-reset` is needed: the three spaces start empty and each trial tears down its own directory. If one is run, it empties every space, so it must not run while any other run is in progress.

## Commands

From a checkout at the runs' commit, with the panel config `make valfed-up` wrote there. The shakedown:

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=qwen4,nanbeige,inkling K2VAL_K=1 \
      K2VAL_RID=newmodels-shake-1 \
      K2VAL_SCENARIOS=V3,V3i,V3n,V3o,SR1,SR1i,SR1n,SR1o,FA,FAi,FAn,V1,LC,LCn,LCo,LCp,LCi,CD,CDn,CDo,CDp,RC,RCn,RCo,RCp,RCi,V4,V5,RE,REn,REo,REp,V6,V7,ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7,V2

Before the backfill, the shakedown's record checks two things the unit tests cannot:

- **What the forward returns for a refusal.** The context-limit reader is tested against vLLM's own error body, not against what the loopback forward passes on. Every ADAPTER_ERROR's text is read against the reader's markers ("maximum context length", "max_model_len"): a context refusal reshaped on the way would be an ADAPTER_ERROR that a resume runs again to the same end, and the reader is fixed before the backfill.
- **A chat template's own refusal.** Inkling's template refuses a call whose arguments are not an object, and Nanbeige's reads a call's arguments as a mapping; a malformed call echoed back can make the next request fail with HTTP 400. Such a trial is an ADAPTER_ERROR and runs again on a resume, though the malformed call was the model's; its record stays in the run's files, and each one is read and classified by hand.

Then, once the shakedown is classified and what it found is fixed or accepted, the backfill, one run after another:

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=qwen4,nanbeige,inkling K2VAL_K=8 \
      K2VAL_RID=newmodels-backfill-qos K2VAL_SCENARIOS=V3,V3i,V3n,V3o
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=qwen4,nanbeige,inkling K2VAL_K=8 \
      K2VAL_RID=newmodels-backfill-sfr K2VAL_SCENARIOS=SR1,SR1i,SR1n,SR1o
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=qwen4,nanbeige,inkling K2VAL_K=8 \
      K2VAL_RID=newmodels-backfill-files K2VAL_SCENARIOS=FA,FAi,FAn,V1,LC,LCn,LCo,LCp,LCi,CD,CDn,CDo,CDp
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=qwen4,nanbeige,inkling K2VAL_K=8 \
      K2VAL_RID=newmodels-backfill-readiness K2VAL_SCENARIOS=RC,RCn,RCo,RCp,RCi,V4,V5,RE,REn,REo,REp,V6,V7
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=qwen4,nanbeige,inkling K2VAL_K=8 \
      K2VAL_RID=newmodels-backfill-stable K2VAL_SCENARIOS=ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7

A run that stops (the end of the lease, a model reloading) is continued with the same line plus `K2VAL_RESUME=1`. A trial lost to the endpoint (a 503, a refused connection) is an ADAPTER_ERROR and runs again on the resume; a context limit is a result and does not. Each run writes its report to `research/k2val-<run id>.md`.

## The context limit

Fixed before any result (design/10, "The context limit"): a trial that the served context ends is NO_RESULT, `context limit …`, with the flag `context_overflow`. It is a deployment limit (L2), counted and reported separately (the report's table shows `NO_RESULT (context limit)`, and "Harness and deployment problems" lists each), and excluded from the model-failure counts. It shows as vLLM's HTTP 400 refusal of a prompt that does not fit, or as a `length` finish below `max_tokens` with the prompt and the output filling the config's `served_context` exactly, when vLLM has lowered `max_tokens` to the room left. It matters most for `qwen4`. vLLM refuses its request only when the prompt alone fills the 65536 tokens; a prompt from 57345 to 65535 tokens is not refused but given less than its 8192 tokens of room, and a reply that runs into the end is cut there. Up to 57344 prompt tokens, the full 8192 fit.

## Reading the results

- Every non-pass is classified as in gate 4, after the context limits are set apart. Cases to look for first:
  - a `length` finish outside the context-limit rule: at `max_tokens`, the reasoning used the budget (each round records its reasoning length and token counts); below it, short of the context, some cap in front of the model. NO_RESULT, not a failure; if it is common for one model, the record says so and the cap is the operator's to change;
  - an ADAPTER_ERROR whose text is a context refusal the reader missed, or a chat template's refusal after a malformed call (above);
  - an answer that is a tool call the server did not parse, in the model's own markup (Qwen's or Nanbeige's `<tool_call>`, Inkling's own tokens), or reasoning left in the content: as for Gemma, a proposed deployment artefact (design/10, "Gemma, the seventh config");
  - a round with no tool call and no answer, and repeated calls to the round cap, which the earlier probes showed (M-35).
- The record names the runs' commit, each run's surface hashes, the endpoint's serving fingerprint (`serving_fingerprint` in each trial) and each model's served context.

## The LLM Lab trio: the backfill for `bielik` and `llama33`

> **Changed 2026-12-17 (operator):** `llama33` is not run: an older model that was not in PPAM, and LLM Lab retires it on
> 2026-12-21. The backfill below runs `bielik` only (336 trials); read the plan without `llama33`, and options (A) and (B)
> no longer apply.


Status: plan, not run (2026-12-17). The operator added `bielik`, `llama33` and `deepseek41` to the standing panel (design/10, "The LLM Lab trio"). design/21's queue (its third lane) gives all three PPAM's 18 scenarios on both servers, which is phase A of design/23. Phase B iterates the server's design with the newer models, and a model used there needs a baseline on the panel's own scenarios too, the ones the batches are measured on. This section plans that baseline for `bielik` and `llama33`, as design/19 did for Gemma and the plan above for the small models. `deepseek41` is not in it: it runs PPAM's scenarios in phase A only.

### What the runs are, and are not

- **Evidence on the code at the runs' commit,** as above: the harness's own server code (no `K2VAL_SERVER_CHECKOUT`), the offered surface hashes checked as for any run, no pass rate compared with an earlier record. **No control trial,** so no run here is a gate-4 run of any tool; each non-pass is classified as in gate 4 (design/10, "Gates for promotion", 4). `bielik` (SpeakLeash) and `llama33` (Meta) are each a family new to the panel, so each counts toward the two-family bar.
- **No separate shakedown.** The two configs' PPAM runs come first (below) and exercise the key, the spaces and the adapter path. The `qos` run, the smallest (64 trials), goes first and is read before the rest, so a harness or deployment problem shows after 64 trials, not 672.
- **Settings as design/10 gives them:** `bielik` temperature 0.3, `llama33` temperature 0.6 and top_p 0.9, `max_tokens` 16000 for both, no served context stated (LLM Lab's listing gives none: a `length` finish short of `max_tokens` is a plain one, classified by hand from the rounds' token counts).

### Inventory and trial counts

The same 42 scenarios as "Inventory" above, in its five groups: the scenarios of the tools' gate-4 and smoke runs. PPAM's 18 come from phase A, and V2 is in no run, so it is left out, as there. K=8, both models in each run (one trial at a time per model, so at most two requests in flight).

| Run id | Scenarios | K | Trials per model | Trials |
|---|---|---|---|---|
| `llmlab3-backfill-qos` | V3, V3i, V3n, V3o | 8 | 32 | 64 |
| `llmlab3-backfill-sfr` | SR1, SR1i, SR1n, SR1o | 8 | 32 | 64 |
| `llmlab3-backfill-files` | FA … CDp (13) | 8 | 104 | 208 |
| `llmlab3-backfill-readiness` | RC … V7 (13) | 8 | 104 | 208 |
| `llmlab3-backfill-stable` | ST1 … ST7 (8) | 8 | 64 | 128 |

That is 336 trials per model, **672** in all.

### When they run

- **After phase A's PPAM runs of the same configs** (design/21, lane 3). A config's space is shared by all its runs, so no two runs that include the same config overlap, and the backfill cannot start for a model until its two PPAM runs have ended. The five runs go one after another. No change batch is validated before phase A is complete (design/23).
- **Pace: not measured.** Two figures bound it. Gemma's backfill ran at about 1.4 min a trial (232 trials in about 5 h 20 min, above): about 8 h for a model's 336 trials. The PPAM re-run's leg checks took 22–31 s a trial (design/21): about 3 h. The two models side by side, a run takes as long as the slower, so the five runs take about 3 to 8 h altogether. The first PPAM runs of these configs give the pace before the backfill starts.
- **`llama33` may not be served for long.** LLM Lab's listing gives the model a `shutdown_date` of 2026-12-21 (read 2026-12-17). If that means it is not served after that day (inferred, not confirmed with LLM Lab), its two PPAM runs (about 3 h, first in lane 3) and then its 336 backfill trials (3 to 8 h) have to be done by then. Two ways, for the operator to choose:
  - **(A) As planned,** both models in each run after phase A. If the shutdown comes first, `llama33`'s runs stop where they are, and are continued (`K2VAL_RESUME=1`) only if the model is served again; otherwise its backfill stays partial, with the groups it finished.
  - **(B) `llama33` first.** Its five groups go straight after its own PPAM runs, with `K2VAL_MODELS=llama33` and the run ids `llmlab3-backfill-<group>-llama33`; `bielik`'s follow when its PPAM runs end, as `llmlab3-backfill-<group>-bielik`. Same scenarios, K and commands, one model a run.

  (B) is the safer if the shutdown is real. It costs ten runs instead of five, with the suffixed ids, and the two models' runs may then overlap, since each model has its own space.

### Before starting

- The spaces and the panel config's two configs: `benchmark/valfed/README.md`, "The LLM Lab trio's spaces", and its one-trial check (`smoke-llmlab3-1`).
- `$VALFED_HOME/HOLD` does not exist, the study coordinator's limits allow the run, and the models are served: LLM Lab's listing still has both ids, and `llama33`'s `shutdown_date` has not passed.
- LLM Lab's listing's `max_model_len` for the two, read again: if it gives a value, it goes in `k2val.toml.example` as `served_context` and is committed before the run (design/10, "The context limit").

### Commands

From a checkout at the runs' commit, with the panel config `make valfed-up` wrote there, one run after another (plan A; for plan B, `K2VAL_MODELS` is one model and the run id has its suffix):

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=bielik,llama33 K2VAL_K=8 \
      K2VAL_RID=llmlab3-backfill-qos K2VAL_SCENARIOS=V3,V3i,V3n,V3o
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=bielik,llama33 K2VAL_K=8 \
      K2VAL_RID=llmlab3-backfill-sfr K2VAL_SCENARIOS=SR1,SR1i,SR1n,SR1o
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=bielik,llama33 K2VAL_K=8 \
      K2VAL_RID=llmlab3-backfill-files K2VAL_SCENARIOS=FA,FAi,FAn,V1,LC,LCn,LCo,LCp,LCi,CD,CDn,CDo,CDp
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=bielik,llama33 K2VAL_K=8 \
      K2VAL_RID=llmlab3-backfill-readiness K2VAL_SCENARIOS=RC,RCn,RCo,RCp,RCi,V4,V5,RE,REn,REo,REp,V6,V7
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=bielik,llama33 K2VAL_K=8 \
      K2VAL_RID=llmlab3-backfill-stable K2VAL_SCENARIOS=ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7

A run that stops is continued with the same line plus `K2VAL_RESUME=1`; a trial lost to the endpoint (a 503, a refused connection) is an ADAPTER_ERROR and runs again on the resume. Each run writes its report to `research/k2val-<run id>.md`.

### Reading the results

Every non-pass is classified as in gate 4. Cases to look for first, besides those under "Reading the results" above:

- `bielik`: a `length` finish short of 16000 (the server's context may be 32768, as the card's recipe is; its template adds a built-in system prompt of about 1000 tokens to every request, which the probe's prompt count showed); a tool call left in the content as `<tool_call>…</tool_call>`, which the adapter does not parse (a proposed deployment artefact, design/10, "Gemma, the seventh config").
- `llama33`: a call left in the content as JSON text, the same; and a model that answers without calling.
- Whether LLM Lab's listing still serves the model's id when a run starts, and its serving fingerprint in each trial.
