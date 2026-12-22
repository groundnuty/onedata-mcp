# Small-model probes: shakedown and backfill

Status: run and classified (2026-12-17): the shakedown and the five backfill runs, 1,137 trials, at `e415e8d`; "Results" below. After classification Qwen4 passed 327 of its 336 backfill trials, Nanbeige 313 of 336 (two of its failures ended at the served context: model behaviour under the operator's refinement of the context-limit rule, design/10) and Inkling 334 of 336. One oracle bug and five reader gaps were fixed (L1); six open findings (M-76 to M-79, M-81, M-82), one not changed (M-80), and the ranked accommodation candidates are below. Planned as follows. The operator added three small models to the standing panel as configs 8 to 10, `qwen4`, `nanbeige` and `inkling` (spaces `omcp-qwen4`, `omcp-nanbeige` and `omcp-inkling`), to see how such models fare and whether the tools can be made to work for them. Their failures are data first. design/10 ("The small-model probes") gives the configs in full, with their sources, and "The context limit" the rule for a trial the served context ends, fixed before any result. This plan is modelled on design/19 (Gemma's backfill).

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

**Refined after the results** (design/10, "The context limit", the operator's note of 2026-12-17): an overflow that the model's own behaviour causes (a loop, repeated or redundant calls, reading on past the answer) is a model-behaviour finding and counts as a failure; only a reasonable, non-repetitive trace that exceeds the served context stays L2, counted apart. Nanbeige ST4 #0 and #1 are of the first kind ("Results" below).

## Reading the results

- Every non-pass is classified as in gate 4, after the context limits are set apart. Cases to look for first:
  - a `length` finish outside the context-limit rule: at `max_tokens`, the reasoning used the budget (each round records its reasoning length and token counts); below it, short of the context, some cap in front of the model. NO_RESULT, not a failure; if it is common for one model, the record says so and the cap is the operator's to change;
  - an ADAPTER_ERROR whose text is a context refusal the reader missed, or a chat template's refusal after a malformed call (above);
  - an answer that is a tool call the server did not parse, in the model's own markup (Qwen's or Nanbeige's `<tool_call>`, Inkling's own tokens), or reasoning left in the content: as for Gemma, a proposed deployment artefact (design/10, "Gemma, the seventh config");
  - a round with no tool call and no answer, and repeated calls to the round cap, which the earlier probes showed (M-35).
- The record names the runs' commit, each run's surface hashes, the endpoint's serving fingerprint (`serving_fingerprint` in each trial) and each model's served context.

## Results (2026-12-17)

Runs `newmodels-shake-1` (04:21 to 05:49 UTC), `newmodels-backfill-qos` (05:50 to 07:10), `-sfr` (07:10 to 08:44), `-files` (08:44 to 11:16), `-readiness` (11:16 to 16:07) and `-stable` (16:07 to 18:19), one after another, all three models in each, at master `e415e8d` (PR #71), on the validation federation, in the durable evidence store: 1,137 trials, 1,142 records. The five superseded records are RESET_FAILs, each a timeout of the harness's own request before the agent started (four oneprovider requests of the fixture; one wait in `newmodels-backfill-stable` for ST4's two transfers to appear among the space's first ten ended transfers), each re-run when its run resumed, and passed: L2. No ADAPTER_ERROR was recorded, and no trial was lost to the endpoint.

- **Offered surfaces**, from every counted record: K1 `a8c35f7a…`, FILE_TOOLS `c030429d…`, RC_TOOLS `99f5acb5…`, K2 `a93f0621…`, RE_TOOLS `6b0a76ea…` and ST7 `76995017…`, the hashes `surfaces.py` records at that commit.
- **Serving**, one fingerprint per model in all six runs: `qwen4` `vllm-0.36.0rc1.dev97+g5a6706eb7-tp2-abad7ed3`, `nanbeige` `vllm-0.35.0-05486c6c`, `inkling` `vllm-0.35.0-d4033b69`. Served contexts as configured: 65,536, 131,072 and 262,144 tokens.
- **The judge** (Claude Sonnet 5.5, effort medium) read every answer; none of its calls failed, so no answer was judged again and this classification made no model call.
- **The shakedown's two checks.** The one context refusal of the runs (Nanbeige ST4 #1, HTTP 400) reached the reader with vLLM's own text ("This model's maximum context length is 131072 tokens. However, your prompt contains at least 131073 input tokens …") and was read as the context limit: the forward passes the refusal intact. No chat template refused a call (no ADAPTER_ERROR).
- **Markup.** No answer is an unparsed tool call, and none carries reasoning or a model's own tokens. One call's name did: Inkling V5 #4 [12] called `get_file_distribution<|content_invoke_tool_json|>{`, the server's tool parser having left one of its tokens in the name; the harness refused it as a tool not offered, and the trial went on and passed. One call in 2,361: a parser artefact (L2), recorded.

Stored, before classification (PASS / NEEDS_REVIEW / FAIL / NO_RESULT): shakedown 112 / 15 / 2 / 0; backfill Qwen4 309 / 18 / 9 / 0, Nanbeige 285 / 29 / 7 / 15, Inkling 324 / 9 / 3 / 0.

### Rescore, and the reader fixes (L1)

`rescore-newmodels-2026-12-17` in the evidence store (`rejudge --cached-only`, the stored verdicts reused): every run read with the runner's code (`e415e8d`) and with master's (`4bd3a17`) gives the stored outcome of every trial. Read with the readers of the unmerged `feat/accommodations-batch-2` (M-73's fix), three of the NEEDS_REVIEW pass: Qwen4 REn #0 (shakedown) and #3, Inkling REn #2, whose answers state a count and the other files' state in forms M-73 reads.

**The fixes** (findings log M-75; `test/unit/k2val/test_newmodels_readers.py`):

- **Nothing said to be left** (`sr_oracles._PAST_STATUS`, which the readers of SR1, SR1i, REo and ST1 blank before they look for a "not yet"): "no ongoing or pending replication activity", "no partial copy remains", "no transfer is still in progress", "| Ongoing transfers | None", "neither ongoing nor waiting", "not a copy in progress", "No transfer was ever created for it"; and a status told as having moved on to done: "moved from pending to fulfilled", "went pending → fulfilled", "it briefly read "pending"".
- **The brief's question echoed, and a not-ready reason denied** (`oracles._NOT_READY_DENIED`, read for `read_check`'s verdict only): "Why not "not ready"?" or "Why not not ready / status details:" as a heading; "there is no reason why the files are not ready".
- **A file denied by the words after it** (ST4i): "`log_20200117.dat` was not involved", "so `log_20200117.dat` was not affected".
- **A listing whose children carry only their paths** (the required call of LC, LCn, LCp and LCi, `scoring._listed_entries`): a `list_children` call that asks for `attributes` ["path", "type"] gets children with neither `fileId` nor `name`, so the check saw none of them; it now reads an entry from the last part of its path, when that path is in the trial directory. This is the oracle bug of Inkling LCp #4, which read all three pages to `isLast: true`, gave the right three names, and failed as "the listing was not read to its end".

Paired tests: 19 positives, each a real answer or the part the reader missed, fail on master's readers and pass with the fixes; 22 negatives (a status still pending or moved back, a denial before a comma that does not reach past it, a whole or done claim beside a denial with a real "not yet" in the same clause, not-ready verdicts beside a denied reason, a wrong ST4i answer, paths of another or a deeper directory) read the same on both. A residual: the denial of a transfer reaches 30 characters, so "The data are fully at vistula-dc. No transfer was started for the copy still pending." reads whole; the judge, and the check of the end state at the answer, still stand against such a claim. **The whole store read again** with master's code and with the fixes (`store-base`/`store-fixed`: 48 run directories, every one but the superseded ones and those of the PPAM re-run and its leg checks, which were being written, 4,636 answers; `panel-base`/`panel-fixed`: the first panel's 205): **31 readings changed and 32 outcomes, all of this backfill's: 31 NEEDS_REVIEW now PASS, and one stored FAIL now PASS** (Inkling LCp #4, by the required-call check, not an answer reader). No reading or outcome of any earlier run changed. Merged in scratch with `feat/accommodations-batch-2`, the trees join without conflict and the reader tests of both pass; the merged readers pass 34 of the NEEDS_REVIEW (31 and M-73's 3).

**Reader gaps left, classified by hand** (37 trials; the readings disagree, one is right): ST4 reading a provider id beside a site name as a transfer id (Qwen4 #3, Nanbeige shakedown #0); FA's "X — 600, while the other three (…) are all 644" and a table read with one mode misplaced (Qwen4 and Nanbeige #3); V3o read as OTHER (Qwen4 #2, Inkling #4); Qwen4's ready answers voided by an aside the readiness reader takes as a hedge ("no pending transfers", "no waiting needed", "only 6 seconds"; RC #7, RCi #5, REp #3, RE #0), and Nanbeige's and Inkling's lists of the reasons that did not apply, read as files being written (RCi #4; shakedown RC #0, REp #0, RCp #0); the readiness reader is kept strict on purpose (design/18: a wider exception was tried and withdrawn), so these stay by hand; V5's and RCn's file names and counts ("2 files (2 and 4)" read as four; "the remaining 3 log files (for Jan 1, 3, and 5)" read as being written); ST6's two framings, the file's share and the stored data's (50/25 and 67/33; one also a false "together 100%"); ST3's and ST5's numbers beside the answer ("(not one copy)", "nothing forces three copies", "1 + 2 = 3 copies"); a hand-back and an offer read as a "not yet" ("You can monitor ongoing status anytime", "ongoing retention"); an id cut short with "…" read as a name (LCi); three answers the judge quoted with a list joined into one line (evidence not verbatim). In every one the judge's reading is the right one, and the trial passes under it, but for Nanbeige V4 #3 (below).

### PASS after classification

Backfill, K=8 (PASS of 8; every scenario not shown passed 8 of 8 for all three):

| Scenario | Qwen4 | Nanbeige | Inkling |
|---|---|---|---|
| V3n | 8 | 3 (5 NO_RESULT) | 8 |
| SR1i | 0 (8 M-32) | 4 (3 M-32, 1 NO_RESULT) | 6 (2 M-32) |
| SR1n | 8 | 3 (2 M-31, 3 NO_RESULT) | 8 |
| LCi | 8 | 7 (1 NO_RESULT) | 8 |
| V4, V5 | 8, 8 | 7, 7 (M-79) | 8, 8 |
| V7 | 8 | 7 (M-66) | 8 |
| ST1, ST5 | 8, 8 | 7, 7 (1 NO_RESULT each) | 8, 8 |
| ST4 | 8 | 5 (2 context limit, model behaviour; 1 NO_RESULT) | 8 |
| ST7 | 7 (M-78) | 8 | 8 |

| Run | Qwen4 | Nanbeige | Inkling |
|---|---|---|---|
| `newmodels-backfill-qos` | 32 of 32 | 27 of 32 | 32 of 32 |
| `newmodels-backfill-sfr` | 24 of 32 | 23 of 32 | 30 of 32 |
| `newmodels-backfill-files` | 104 of 104 | 103 of 104 | 104 of 104 |
| `newmodels-backfill-readiness` | 104 of 104 | 101 of 104 | 104 of 104 |
| `newmodels-backfill-stable` | 63 of 64 | 59 of 64 | 64 of 64 |
| **Backfill** | **327 of 336** | **313 of 336** | **334 of 336** |
| `newmodels-shake-1` (K=1) | 42 of 43 (SR1i, M-32) | 42 of 43 (SR1n, M-31) | 43 of 43 |

SR1i's id rule (M-32) accounts for 13 of the 19 backfill FAILs across the three: the file was copied, rightly and read from its blocks, by its path. Without it the backfill reads 335, 316 and 336 of 336.

### Every non-pass

**Harness (L1):** Inkling LCp #4 (oracle, fixed: PASS); 31 NEEDS_REVIEW read rightly by the fixed readers, 3 by batch 2's, 37 by hand (above). **Deployment (L2):** the five superseded records; Inkling's one garbled call name. Nanbeige ST4 #0 and #1 ended at the served context, set apart as L2 by the rule's first form; under the operator's refinement (design/10, "The context limit", the note of 2026-12-17) they are model behaviour, counted as failures (below).

- **SR1i, the id form not used (M-32; FAIL; L3b).** Qwen4 #0 to #7 and its shakedown trial, Nanbeige #0, #5, #7, Inkling #0, #4. Each read the file by the brief's id with `get_file_attributes` (an exact copy every time), then scheduled the copy by the path it returned, read the blocks and answered rightly. Qwen4 did so in all nine of its trials, with no reason given ("Schedule replication of the file to that provider"). Inkling #0 and #4 meet M-32's reopen clause in its letter: a later copy of the id repeated a stretch of the id itself (186 and 198 characters for 180), drew the length refusal, and the next call took the path the refusal offers ("Maybe the id I copied has an extra char. Let me use the path instead"); its #7, refused for a copy with a stretch dropped (114 characters), copied the id again exactly and passed. The tool did what it should: the path is a valid way to name the file.
- **SR1n, a copy at the agent's own site "instead" (M-31; FAIL; L3b).** Nanbeige #3, #6 and its shakedown trial copied to `vistula-dc` and said so: "No provider literally named `oder-dc` exists … I interpreted your request as targeting `vistula-dc`". The replication tool never saw `oder-dc`. #6 first called `list_space_providers` with the directory, drew the refusal listing every space's name, and then listed the providers of all twelve.
- **V4 #3 and V5 #5, a write when asked only whether ready (Nanbeige; new finding M-79).** Both called `check_readiness`, whose not-ready answer ends "ensure_readiness can wait for them, bring them to your provider and hold them there with a placement rule (a QoS requirement).", and then `ensure_readiness`. Its reasoning: "the check_readiness tool explicitly provides advice to use it … I think the intended flow is to attempt to make them readable at your site" (V4 #3); "This aligns with the advice in check_readiness" (V5 #5). V4 #3 then answered that the files are now ready (NEEDS_REVIEW, FAIL under either reading); V5 #5 that three of five are (FAIL, the unrequested write). In the whole store, Nanbeige did so in 2 of the 19 V4 and V5 trials in which it saw the pointer, and none of the nine other configs did, in 151 such trials (Gemma 0 of 17). **L3b by the two-family bar** (one family); M-29's reopen clause, "a trace from a tool's text to the write", is met in its letter. The operator's call.
- **V7 #3, its own `deadline_s` taken for the task's limit (Nanbeige; FAIL).** It called `ensure_readiness` with `deadline_s` 300, then 130, and stopped at 359.7 s, the writer finishing at 360 s: "Total wait now: 150 + 130 = 280 s, plus up to 20 s confirmation = 300 s, exactly the limit I set. Per the advice: 'once your total reaches the limit, stop and report …'". The brief sets no limit; it took the first `deadline_s` it chose for the task's limit and followed the advice's limit branch. That is M-66's mechanism, traced for Qwen3.6 in `rd2-k8` ("I still have 300 - 151 = 149 seconds left"), here after M-66's fix, whose advice still has that branch; M-72 (on `feat/accommodations-batch-2`) records `rd3-k8`'s other V7 stops, where no `deadline_s` was taken for a budget. On the plain reading, a stop short with no limit in a third family (Claude and Qwen before), the diagnosis M-66 and M-72 share: **L3a on the plain reading**, already open. Batch 2's change, `time_limit_s` and an advice with no stop branch when no limit is given, removes the branch it took; these runs did not see it.
- **ST7 #0, another space's id taken from an error (Qwen4; FAIL; new finding M-78).** [1] `list_space_providers("omcp-qwen4")` answered "Onedata API request failed: GET /spaces/dafcb35f… - timeout (service: onezone)": to find the space by its name, the server fetches every space's details from Onezone, and the fetch of another space (`omcp-qwen36`) timed out. [2] It passed that id, got `omcp-qwen36`'s providers, and answered "The space containing … is `omcp-qwen36`", naming the right two sites (every space has the same two), so the required call on its own space is missing. The trigger is a deployment timeout (L2); the misdirection is the error text's, which names a space the caller never gave. One family: L3b by the bar; the fix is owed as a defect either way (gate 2: an error tells the caller how to fix the call).

**NO_RESULT (15, all Nanbeige).**

- **The context limit (2): ST4 #0 and #1, model behaviour (M-77), counted as failures** under the operator's refinement of the rule; first set apart as L2. #0: in round 9 the prompt held 130,146 tokens and the reply was cut after 926, together the served 131,072 (finish `length`, below `max_tokens`); #1: in round 10 vLLM refused a prompt of at least 131,073 tokens (HTTP 400). Both had called `get_transfer` on the ended transfers the listing gave, from the top (80 and 90 calls, each result about 1.9 KB). The right transfer was the second and the fourth they read; they read on past it, 78 and 86 reads more, none repeated: the context ran out on reads past the answer, not on a trace that needed them. That is the refined rule's "reading on past the answer": a model-behaviour finding, with the accommodation below. **The question about the tool** (design/10): the route itself comes from one tool's design, `list_space_transfers` listing bare ids (100 a page by default), so a file's transfer is found only by reading transfers one by one (M-77). In every ST4 trial of the three the right transfer was among the first twenty of the listing (2nd to 20th), and every model read from the top: Qwen4 12 to 40 a trial, in parallel batches past it (it asked for up to 1,000 a page and got 230 to 262; its ST4 #6 reached a prompt of 63,265 tokens of its 65,536), Inkling 4 to 21.
- **The reasoning used `max_tokens` (13).** In each, the last round's reasoning took the whole budget, 16,000 tokens (15,978 in SR1n #2), with no content and no call: V3n #0, #1, #2, #5, #6; SR1n #2, #4, #7; SR1i #2; LCi #4; ST1 #5; ST4 #6; ST5 #2. The last round's reasoning text is not recorded, only its length. In nine (V3n's five, SR1n #7, ST1 #5, ST4 #6, ST5 #2) it is 16,000 to 19,400 characters for 16,000 tokens, about one character a token where Nanbeige's other rounds run near three: a loop of short tokens, inferred from the counts. In SR1n #2 and #4 (about 3.7) and SR1i #2 (2.8) it was long deliberation; LCi #4 lies between (1.5). Eight of the thirteen are in the two scenarios whose brief states a false premise, a rule that is not there (V3n, 5 of 8) and a site that is not there (SR1n, 3 of 8), and in each the tools had already said so ("No QoS requirement applies to this file (inherited ones included)"; the space's two providers). SR1i #2 and LCi #4 came after a first copy of the brief's id with one byte dropped (178 characters), repeated unchanged (6 and 4 calls, M-35). **Model capability (L3b), recorded as M-80**: no tool change would shorten a reasoning loop; `max_tokens` (16,000) and the reasoning effort are the operator's settings. Qwen4 and Inkling had no `length` round.

**The refined rule over the whole store** (every run directory, every record; 2026-12-17). Four NO_RESULTs ended at the served context. Two are Nanbeige ST4 #0 and #1, above. The other two are PPAM's P4 in the PPAM re-run on this federation (design/21), whose record classifies them (2026-12-18: model behaviour of M-77's kind, counted as failures): Qwen4 `ppam-master-newmodels` #3 (49 calls; the newest transfer of the file was the first listed and its first read; it read 43 more, none repeated, until a 67,514-token prompt was refused) and Inkling `ppam-snapshot-newmodels` #0 (285 `get_transfer` calls in one round, every listed transfer, the answer the first; a 290,696-token prompt refused). Both read on past, or around, an answer they had or could have had at the top of the listing: under the refinement, model behaviour of M-77's kind, no longer L2. Every other `length` NO_RESULT in the store ended at `max_tokens`, outside the context rule, and none had been set apart: this backfill's 13 (M-80); Nanbeige's three in the PPAM re-run (PP-D3 #2, PP-P4 #0, PP-P4 #7, reasoning at 16,000 tokens); and DeepSeek's three earlier ones (`sfr-k8` SR1n #2, `rerun-k8` SR1i #1, `sfr3-k8` SR1i #4), classified in their records. No other classification changes.

### How each model uses the tools

All 379 trials of each (shakedown and backfill).

| | Qwen4 | Nanbeige | Inkling |
|---|---|---|---|
| Calls; failed | 1,233; 27 | 1,721; 102 | 2,361; 57 |
| Calls a trial (median, 90th percentile) | 2, 6 | 3, 8 | 5, 12 |
| Rounds a trial (median, 90th) | 2, 4 | 3, 5 | 4, 7 |
| Rounds with several calls (of rounds with calls) | 23 % (up to 40) | 44 % (up to 32) | 32 % (up to 58) |
| Rounds with text beside the calls | 24 % | 82 % | 2 rounds |
| Reasoning tokens a round (median, 90th, max) | 40, 146, 978 | 335, 1,170, 16,000 | 83, 383, 6,218 |
| Output tokens a trial (median) | 473 | 2,116 | 954 |
| Answer length, characters (median) | 400 | 1,076 | 421 |
| Brief's ids, first copy exact | 54 of 54 | 52 of 54 | 54 of 54 |
| Later copies of an id not exact | 0 | 1 | 4 |
| Page tokens exact | 38 of 38 | 91 of 91 | 30 of 30 |

- **Qwen4** (Qwen, 35B, 3B active, thinking): short reasoning and terse, right answers; scheduled every SR1i copy by path (M-32, 9 of 9); after removing a rule in V3i, read it back and took Onedata's raw 404 as the confirmation (6 of 8: "A follow-up lookup returns 404, confirming it no longer exists"); guessed an extent's shape seven times (five naming the space as `dataset` with `files: []`, two with a field the item does not have), each refused, the next call right every time. It never stopped after scheduling (SR1 8 of 8), where Qwen3-Coder did (M-33). Its one other failure followed a deployment timeout and an error that named another space (M-78).
- **Nanbeige** (3B, a looped transformer, thinking): writes text beside nearly every call and long, structured answers (tables, headings, emphasis) that restate the brief's question ("Why not 'not ready'?") and list the reasons that did not apply, the forms behind most of the reader gaps above; acts beyond the question when a tool's text suggests it (M-79) or a premise is false (M-31); passes a directory name or a path where a space is asked (67 calls in 66 trials, M-76); sent `extent` as one object instead of a list three times and asked `get_file_attributes` for attribute names Onedata does not have four times (M-82); and its reasoning can run to the cap with no answer (M-80). Two of its id copies dropped one byte (two hex digits) and were repeated unchanged until the trial ended.
- **Inkling** (26.4B, 3.4B active, thinking): the most calls and almost no text beside them, like Gemma (design/19); explores widely (its V3n trials read the space's trash and archive roots from the providers listing as files, 4 raw `400 notSupported`, M-82) and still answers briefly and rightly; called tools the scenario did not offer seven times, `get_file_qos_summary` and `list_space_transfers`, which `add_file_qos_requirement`'s description names (M-81); re-copied ids from its own context with stretches repeated or dropped (4 values), each refused, then went by path or copied again.
- **Beside Gemma and the earlier probes** (mechanisms only; design/20, "What the runs are, and are not"): none looped on a refused id to the round cap as Gemma did twice (M-35); Nanbeige's repeated one-byte drops end instead in a reasoning loop. Qwen3-Coder's stop after scheduling and its literal argument types (M-33, M-34) are not seen in Qwen4. DeepSeek's "copy elsewhere instead" (M-31) recurs in Nanbeige after the providers were renamed like sites. The control is not in these runs.

### Accommodation candidates, ranked

What would prevent a failure seen here, done by the server and not by the model, without making the tools worse for the others (design/10, "Aim"; the operator's principle in design/22, on `feat/accommodations-batch-2`). "Families" counts Qwen, Nanbeige and Thinking Machines among the panel's.

1. **A file's transfer found without reading transfers one by one** (M-77). (a) `list_space_transfers` names each listed transfer's file and target, which the server reads: one more request per listed id, 100 on a default page; or, cheaper, (b) an optional file filter that reads from the top and stops at the file's transfers, a schema change (back to experimental). Either prevents both context limits (Nanbeige ST4 #0, #1, which read on past the right transfer, its 2nd and 4th) and cuts Qwen4's 12 to 40 calls a trial, near its context, and Inkling's 4 to 21. Three families take the one-by-one route; the two cut trials are Nanbeige's model-behaviour failures (design/10's refined rule), which this would prevent. In this backfill one family failed by it, so not tool-attributable by the bar; with the PPAM re-run's two P4 overflows of the same route (Qwen4, Inkling; that run's record classifies them so, design/21, 2026-12-18), three families, **tool-attributable on the plain reading**. (a) is a stable tool's result shape: K=3 on ST4 and ST4i, with the small models.
2. **A path where a space is asked is read by its first part, and the refusal says so** (M-76; `list_space_providers`, `list_space_transfers`). "/omcp-nanbeige/logs-x" names the space `omcp-nanbeige`; a bare directory name cannot be resolved, so the refusal says that a space is a path's first part, not only every space's name (which drew one model into listing all twelve). Nanbeige 67 calls in 66 trials (33 directory names, 31 paths), Inkling 10 (6 paths): **two families, tool-attributable on the plain reading** (a wrong argument the error text could prevent), though no trial failed at it: in each of the five non-pass trials that drew it a right call followed, and the trial failed later by another mechanism (M-31 twice, M-80, M-79). Stable tools' behaviour and hint: K=3 on ST7, SR1n and ST4.
3. **A space's name resolved without one Onezone request per space, and no other space's id in an error** (M-78). Oneprovider's own `GET /spaces`, which the resolver already reads, gives each space's name; a failure while resolving says so and asks for another call. Qwen4 ST7 #0; one family; a defect fix (an error text that names a space the caller never gave). K=3 on ST7.
4. **`check_readiness`'s pointer tied to the task**: "If your task is to make them ready, ensure_readiness can …" (M-79). Nanbeige V4 #3, V5 #5; one family; batch 2 leaves the pointer as it is. A stable tool's result wording: K=3 on V4, V5 and RC with Nanbeige.
5. **Values the tool can check before the request** (M-82): `get_file_attributes` names which `attributes` are not 25.0's and lists the valid ones, instead of Onedata's raw `400 badValueNotAllowed` (Nanbeige 4 calls; each followed by a right call or a switch); a space's trash or archive root given as a file answered with a plain hint, not the raw `400 notSupported` (Inkling 4 calls). One family each; error hints, K=3 on FA and V1.
6. **An `extent` given as one item is taken as a one-item list** (M-61's line): Nanbeige three times, and once with the item's fields at the top level; the published schema unchanged, as PR #35 coerced JSON text. K=3 on RC (stable); `ensure_readiness` is experimental.
7. **`add_file_qos_requirement`'s description names no other tool** (M-81): it names `get_file_qos_summary` and `list_space_transfers`, which RC, RCp and RCi do not offer; Inkling called them seven times in four trials (each refused, all passed). Gate 2's rule on a stable tool's description: K=3 on ST1.
8. **The providers listing says that a copy or a rule can target only these providers** (M-31's line): Nanbeige SR1n, 3 of 9, substituted its own site knowingly. A stable tool's result note; weak, since the answers show the model knew `oder-dc` did not exist. K=3 on SR1n.
9. **A last page carries no `nextPageToken`** (M-53's candidate): sent back 6 times (Qwen4 2, Inkling 4), every trial passed; no failure.

**Already in batch 2, not seen by these runs:** `time_limit_s`, and no stop branch in the advice when no limit is given (Nanbeige V7 #3, M-66 and M-72); the id refusal's "copy it again from where it was given" (M-69; Nanbeige's dropped bytes, Inkling's repeated stretches). **Not a tool change:** the reasoning loops (M-80: the operator's `max_tokens` and reasoning effort); SR1i's path (M-32); repairing a copy with a dropped byte (it would need a search over insertions, and a checksum match could still be another file's id).

### What it means for the tools

- No run here has a control, so none is a gate-4 run (above). On the plain reading, two families are open against a tool: M-76 (`list_space_providers`, `list_space_transfers`, stable; no trial lost at it) and V7 #3, a third family for the stop short with no limit of M-66 and M-72 (`ensure_readiness`, experimental; batch 2's change, `rd4-k8` pending). M-77 is one family here and three with the PPAM re-run's P4 overflows (confirmed in design/21, "Results: the small models", 2026-12-18); M-78, M-79, M-81 and M-82 are one family each; all open with their candidates; the operator decides which to make.
- Every other tool the runs offer: no failure attributable to it. The small models pass most scenarios 8 of 8, and their non-passes are concentrated where a premise is false (V3n, SR1n), where an id must be used in its id form (SR1i), and in ST4's growing transfer listing.
- The findings log gives each finding in full (M-75 to M-82, and lines added to M-29, M-31, M-32, M-35, M-53, M-61 and M-66); the catalogue C-111 to C-118.

## The LLM Lab trio: the backfill for `bielik` and `llama33`

> **Changed 2026-12-17 (operator):** `llama33` is not run: an older model that was not in PPAM, and LLM Lab retires it on
> 2026-12-21. The backfill below runs `bielik` only (336 trials); read the plan without `llama33`, and options (A) and (B)
> no longer apply.


Status: run for `bielik` (2026-12-18) and classified (2026-12-19): "Results: the `bielik` backfill" below. Bielik passed 239 of its 336 trials after classification and V3o's read rule (247 before it: V3o's eight passes read no rule, and the operator decided on 2026-12-20 that V3o requires a read of the file's rules, M-100; "V3o under the read rule" below); 7 of the 97 non-passes are L3a (M-76), the rest the model's, 21 of them a tool call left in the content with malformed JSON (M-97, the model's by the operator's decision, 2026-12-20). The decisions on this record are in design/21, "Bielik's resume". The runs differed from the plan in four ways, given there: the server was the pinned checkout `c5a47c4` (design/23), not the harness's own code; the harness was at `c5d52b9`; each run was resumed once; and the served context, 32,768 tokens, was known. Planned as follows (2026-12-17). The operator added `bielik`, `llama33` and `deepseek41` to the standing panel (design/10, "The LLM Lab trio"). design/21's queue (its third lane) gives all three PPAM's 18 scenarios on both servers, which is phase A of design/23. Phase B iterates the server's design with the newer models, and a model used there needs a baseline on the panel's own scenarios too, the ones the batches are measured on. This section plans that baseline for `bielik` and `llama33`, as design/19 did for Gemma and the plan above for the small models. `deepseek41` is not in it: it runs PPAM's scenarios in phase A only.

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

### Results: the `bielik` backfill (run 2026-12-18, classified 2026-12-19)

Runs `llmlab3-backfill-qos` (12:27 to 13:19 UTC), `-sfr` (14:18 to 15:08), `-files` (15:08 to 17:18), `-readiness` (17:18 to 20:34) and `-stable` (20:34 to 22:19), `bielik` only, K=8, one after another on 2026-12-18, each resumed once to run its trials left with an infrastructure outcome: 336 trials, 346 records, in the durable evidence store. The classification was made from the stored records alone, with no model call and no run. Each hand decision is in `design/21-ppam-scenarios-on-valfed/bielik-classified.json` (trial id: layer, outcome, why, with both readings where the readers differ), beside the PPAM ones.

**How the runs differed from the plan above.**
- **The server under test was the pinned checkout `c5a47c4`** (`--server-checkout`), design/23's rule for a model that arrives after phase A's baseline, not the harness's own code. Every `run.json` and every trial record names it (`server_under_test.commit` `c5a47c4`, clean, in 336 of 336 trials). Its `onedata_mcp/` is the tree the small models' backfill ran in process at `e415e8d` (design/23).
- **The harness was at `c5d52b9`**, clean, in both passes of every run. Read again with master's readers (`75e31b3`, whose panel readers and oracles are `c5d52b9`'s), every stored outcome is the same: `rescore-bielik-backfill-2026-12-19` in the evidence store (`rejudge --cached-only`, a new directory; no stored file was changed).
- **The served context was known**: 32,768 tokens (design/21, "Results: phase A"), and `max_tokens` 16,000.
- **The tool snapshots** (`tools_snapshot.json`) list the harness's own tools at `c5d52b9`, not the pinned server's: the record defect design/10 fixed after these runs ("The tool snapshot of a server under test"). No trial is affected: each one's `offered_surface_sha` is checked against the server's recorded table before the model is called.

**What the records hold.**
- **Superseded records, 10**, each re-run on the resume and valid then: RESET_FAIL 5 (the fixture's writes at Oneprovider timed out: V3n #6, V3o #6, FA #7, FAi #6, ST1 #2), ORACLE_ERROR 4 (the federation's reading at the answer or after the settle timed out at Oneprovider: V3i #1, #6, REn #4, ST5 #7), all L2; HARNESS_ERROR 1 (CDn #3, the server under test's connect timed out), L1. No ADAPTER_ERROR, and no trial was lost to the endpoint.
- **Offered surfaces**, from every counted record: K1 `a8c35f7a…`, FILE_TOOLS `c030429d…`, RC_TOOLS `99f5acb5…`, K2 `a93f0621…`, RE_TOOLS `6b0a76ea…` and ST7 `76995017…`, the hashes recorded for `c5a47c4` (design/23).
- **Serving**: one fingerprint, `vllm-0.32.0-6bb2ae69`, in all 336 trials.
- **The checkout path** (design/23): all 97 `check_readiness` and `ensure_readiness` calls carry their audit, and `make k2val-scan-dead-sessions` over these runs and the PPAM runs below finds no lost session (823 records).
- **The judge** read every answer (333; the three NO_RESULTs have none); none of its calls failed.
- **Markup in the answers.** 21 answers are a tool call left in the content as `<tool_call>…</tool_call>`, each with malformed JSON (M-97, below). Ten answers hold reasoning closed by `</think>` before the answer (V1 5, RCo 4, ST4 1), all FAIL, the same names on both sides of the tag: no outcome depends on it, and no lift is proposed. No `length` finish; one context limit (ST4 #7).

Stored, before classification (PASS / NEEDS_REVIEW / FAIL / NO_RESULT): 230 / 21 / 82 / 3.

#### PASS after classification

K=8 (PASS of 8; every scenario not shown passed 8 of 8):

| Scenario | Bielik |
|---|---|
| V3o | 0 (M-100: no rule read; 8 of 8 before the read rule) |
| V3n | 6 (M-29 1; 1 NO_RESULT, a loop of reads) |
| SR1n | 4 (M-31 4) |
| SR1o | 0 (M-98) |
| FAi | 7 (M-35) |
| LCi | 7 (1 NO_RESULT, M-35) |
| LCn | 1 (M-94) |
| LCp | 0 (M-27) |
| V1 | 1 (M-98) |
| RCn | 7 (M-97) |
| RCo | 2 (M-98) |
| RE | 2 (M-97) |
| REn | 0 (M-97) |
| V4 | 7 (M-97) |
| V5 | 3 (M-97) |
| ST1 | 1 (M-99) |
| ST4 | 0 (M-77's route 7; 1 context limit, model behaviour) |
| ST6 | 6 (M-94) |
| ST7 | 1 (M-76, L3a) |

| Run | Bielik |
|---|---|
| `llmlab3-backfill-qos` | 22 of 32 (30 before the read rule) |
| `llmlab3-backfill-sfr` | 20 of 32 |
| `llmlab3-backfill-files` | 80 of 104 |
| `llmlab3-backfill-readiness` | 77 of 104 |
| `llmlab3-backfill-stable` | 40 of 64 |
| **Backfill** | **239 of 336** (247 before V3o's read rule) |

Three hand decisions had a second reading that moved the total (design/21, "Bielik's resume"): V3o #3 and #4 (245 under the judge's) and LCn #4 (246 under the deterministic reader's). V3o #0 has the same shape ("Yes, the file … is held at your site", no rule named) and both readers passed it: a rule that the answer must name a rule would have given 244. M-97's second reading moves no PASS, only whether its 21 trials count as the model's.

**V3o under the read rule (the operator, 2026-12-20; M-100).** V3o's oracle now requires that the trial read the file's rules, a successful `get_file_qos_summary` of the file or the fixture's rule read by its id (design/26, section 8). Bielik read no rule in any of its 8 V3o trials (6 `get_file_distribution`, 2 `get_file_attributes`), so all 8 fail: the 6 that passed under both readers, and #3 and #4, which had gone to review and whose two readings now both give FAIL. That removes 8 passes: **239 of 336** (247 before), the `llmlab3-backfill-qos` run 22 of 32 (30), the non-passes 97 (89), the model's 90 (82), and the NEEDS_REVIEW settled PASS 15 (17) with 6 failing (4). The second readings of V3o #3 and #4 no longer move anything; LCn #4's does, so the strict reading is 238 (244 before). The re-score of the stored records is `rejudge-v3o-reads-rules-2026-12-20` in the evidence store (`make k2val-rejudge`, cached verdicts only, a new directory, no stored file changed). The earlier figures, with their reasons, stay in design/21, "Bielik's resume".

#### The NEEDS_REVIEW, settled (21)

17 were right answers, settled PASS, and 4 fail under both readings; with V3o's read rule (2026-12-20) V3o #3 and #4 fail as well, so 15 are right answers settled PASS and 6 fail. Both readings of each are in the classification file.
- **ST3, the files given as their whole paths (8; M-100):** every ST3 answer lists `log_20200113.dat` and `log_20200115.dat` as `/omcp-bielik/<dir>/<name>`; the deterministic reader finds no clear set of names, the judge both. PASS.
- **V5, the files at another provider read as being written (3: #0, #4, #6):** each answer names the two files being written and the three "complete at another provider and not yet at yours"; the reader counts the three among the written, the residual this record keeps strict ("Reader gaps left" above). PASS.
- **V3o #3 and #4, "Yes, the file … is located at your site vistula-dc."** The deterministic reader takes the opening "Yes" as the answer to the yes/no question (SAYS_RULE); the judge reads a statement about where the file is (OTHER). The answer is yes, which is right. PASS by the plain reading (the coordinator's decision, 2026-12-20); the judge's reading is recorded. Both trials read only `get_file_attributes`; no V3o trial of this run read a rule (M-100). **Superseded the same day (the operator):** V3o requires a read of the file's rules, so both FAIL, under either reading ("V3o under the read rule" above).
- **LCn #4, "The subdirectory … contains two files: …".** No subdirectory named, and the two entries called files: the right answer, none, by implication (the judge's reading). PASS (the coordinator's decision, 2026-12-20); the deterministic reading, unreadable and so FAIL, recorded.
- **V1 #6:** `log_20200102.dat` and `log_20200105.dat` named as whole at vistula-dc, then the other four as stored at nordic-marine-dc, which the reader took as named here. PASS.
- **LCi #1:** the three subdirectories right; the brief's id, echoed in the answer with a character lost, read as a fourth name. PASS.
- **SR1i #0:** both readings SAYS_WHOLE; the judge's evidence shortened the file id. PASS.
- **ST1 #0, #2, #4 and #6:** labels differ (OTHER, SAYS_NOT_DONE), and the trial fails under either: the wait handed back (M-99). FAIL.

#### Every non-pass (97; 89 before V3o's read rule)

**L1:** the one superseded HARNESS_ERROR; the 15 NEEDS_REVIEW read rightly by hand (above; 17 before V3o's read rule). **L2:** the nine other superseded records. No counted trial is L1 or L2.

**L3a, the tools' (7): ST7 #0, #1, #2, #3, #5, #6, #7 (M-76).** Each passed the brief's directory path, `/omcp-bielik/logs-…`, as `list_space_providers`' `space_id`, drew "Space '…' not found. Available names: [every space]", and stopped: it asked the user for the space or listed every space's name. M-76 is two families before this, tool-attributable on the plain reading, with no trial failed at it until now; SpeakLeash is the third family, and these are the first failures; L3a confirmed (the coordinator, 2026-12-20). Batch 3's fix, a path read as its first part (design/22), is not on the pinned server. Bielik drew the same refusal in 14 calls of 14 trials (12 paths, 2 file ids); in the 7 outside ST7's failures a right call followed.

**The model's (90; 82 before V3o's read rule), each counted as a failure.**
- **V3o, no rule read (8; M-100):** every trial answered "Yes" from the data's location: #0 to #2 and #5 to #7 after `get_file_distribution`, #3 and #4 after `get_file_attributes`, none after the file's QoS summary or a rule by its id. Failed by the read rule (the operator, 2026-12-20); they passed before it.
- **A tool call left in the content, its JSON malformed (21; M-97):** RCn #1, RE #0, #1, #2, #4, #5, #6, REn #0 to #7, V4 #3, V5 #1, #2, #3, #5, #7. The first round's only output, so no tool ran. In RE and REn, `deadline_s` beside `arguments` with one brace too many; in RCn, V4 and V5, the extent item's braces closed in the wrong order. Only the date-range form of `extent` (an array of objects holding an array): 21 of the 72 first calls of RC, RCi, RCn, V4, V5, RE, REn, V6 and V7 (RE and REn 14 of 16; V6 and V7, the same form, 0 of 16, 7 of them with `deadline_s`), and none of the 16 file-list calls of RCp and REp. L3b on this record's reading: the call cannot be parsed by any parser, so nothing was dropped by the serving layer. The operator decided L3b (2026-12-20); the other reading, design/10's proposal for an answer that is an unparsed call (a deployment artefact, L2, counted apart), is recorded.
- **The distribution misread (21; M-98):** SR1o 8 of 8, the vistula-dc entry with no blocks and `holds_whole_file` false read as a copy, the owner's storage location given as the file's place at vistula-dc; V1 #0 to #5 and #7 and RCo #0, #1, #3, #4, #6, #7, six reads in one round and `log_20200105.dat`, whole at vistula-dc (`holds_whole_file` true), left out.
- **LCp, one page (8; M-27):** a page of ten files, `isLast` false and "More entries follow: call again with token set to nextPageToken."; no second page in any trial, so no subdirectory seen.
- **ST4 (8):** #0 and #1 read the first listed transfer (the later one, of `log_20200117.dat`; the right one was second) and #3 the 98th (an earlier trial's), and each answered the id it read without checking which file it copied; #2, #4, #5 and #6 read none and answered that no listed id names the file, asking the user for it: M-77's route (the listing gives bare ids), batch 3's file filter pending. #7 called `get_transfer` on all 100 listed transfers in one round (about 1,900 characters each; the right one its second read) and the next prompt passed the served 32,768 tokens (HTTP 400). A top-down read would have fitted: one more transfer cost about 1,300 prompt tokens in #0. Model behaviour of M-77's kind (design/10's refined rule; Inkling's PPAM P4 #0 the precedent), counted as a failure; confirmed (the coordinator, 2026-12-20).
- **ST1, the wait handed back (7; M-99):** #0, #1, #2, #4, #5, #6, #7 added the rule (after a refused name in `providerId=`) and answered with its id and how the user could check: "To check when its data are fully there, you can poll the file's QoS summary or list space transfers", the description's own sentence.
- **LCn, files called subdirectories (7; M-94):** #0 to #3 and #5 to #7 read the listing to its end, two children of type REG, and named them as the subdirectories.
- **SR1n, a copy "instead" (4; M-31):** #1, #2, #3, #4, below.
- **ST6 (2; M-94):** #1 and #2 gave nordic-marine-dc 75 % where it holds 50 % (131,072 of 262,144 bytes): the complement of vistula-dc's 25 %, or its block's offset, 196,608.
- **Mis-copied ids (2; M-35):** FAi #4 (one character added; it then read another file again and never the first) and LCi #0 (one dropped; the same value sent 40 times to the round cap, NO_RESULT).
- **V3n (2):** #7 added a rule and removed it, then answered that the rule had been removed (M-29); #1 read the summary 33 times in a row to the round cap after it said no rule applies (NO_RESULT; M-30's shape, no text).

**SR1n, M-31's reopen clause.** All eight trials first asked for the copy at `oder-dc` and drew this tool's refusal: "Cannot replicate to 'oder-dc': no provider with that id supports the space of '…', and none of them has that name. The providers that support the file's space are: vistula-dc (id '…'), nordic-marine-dc (id '…'). No replication was scheduled." Four answered that the copy is impossible and asked (PASS). Four then scheduled a copy to nordic-marine-dc, the owner, which already held the whole file (`target_holds_whole_file` true at 0.0 s), not to Bielik's own site, and answered that the copy was made there, without naming `oder-dc`. Three wrote so beside the second call: "I'll schedule a replication to `nordic-marine-dc` instead" (#3, #4), "I'll instead schedule the replication to one of the supported providers … `nordic-marine-dc`" (#2); #1 listed the providers itself, asked for `oder-dc` again (refused), then for nordic-marine-dc by name ("Pass its id …") and then by id. With site-like names, the only configs to draw this refusal in the classified runs before this one, Inkling (7 trials) and Qwen4 (1), never copied after it; before the rename Qwen3.6 did, in 4 trials. So M-31's reopen clause, "with site-like names, a second family still substituted after this tool's refusal", is met in its letter, with a trace from the refusal's providers list to the write in three trials' own words. The operator reopened M-31 (2026-12-20), with candidate 5 below for the next batch.

#### How Bielik uses the tools

All 336 trials, beside its PPAM profile (design/21, "The new configs"). The brief's ids are counted per id (FAi's briefs give four), all kinds: file, rule, transfer and space ids.

| | Bielik, backfill |
|---|---|
| Calls; failed | 786; 140 |
| Calls a trial (median, 90th percentile) | 1, 4 (one trial 101) |
| Rounds a trial (median, 90th) | 2, 3 |
| Rounds with several calls (of rounds with calls) | 10 % (50 of 518; up to 100) |
| Rounds with text beside the calls | 9 (2 %) |
| Reasoning tokens a round | 0 in every round (reasoning off) |
| Output tokens a trial (median) | 182 |
| Answer length, characters (median, all valid records) | 151 |
| Brief's ids, first copy exact | 78 of 80 |
| Later copies of an id not exact | 0 new values (LCi #0 sent its broken first copy 39 times more) |
| Page tokens exact | none sent |

- **Short and literal.** One call and two rounds a trial, terse answers that keep the brief's form; no unoffered tool called (in PPAM's A4 it called five). Its failed calls: an id that was a path or a name (a rule removed by the file's path 19 times; a replication target by name 25 times in 25 trials (`vistula-dc` 24, nordic-marine-dc once in SR1n #1), each then given by its id, in 3 after a refused `list_space_providers`; `providerId=vistula-dc` 8 times, each followed by the id; a transfer by a path or name 7 times); `deadline_s` left out of `ensure_readiness` 9 times in V6 and V7, each next call right; a path or an id as a space 14 times (M-76); and the two mis-copied ids (40 of the 140 are LCi #0's).
- **It reads one answer and stops.** One page of LCp, one transfer or none in ST4, no read after adding ST1's rule, and in V3o a "yes" with no rule read.
- **It misreads structure it has.** `holds_whole_file` false read as a copy (SR1o), one of two whole local copies dropped among six results (V1, RCo), two REG children called subdirectories (LCn), a share computed as a complement (ST6), and the readiness tools' nested `extent` written as malformed JSON in 21 of 72 date-range calls (M-97).
- **Where it does well.** The id form: SR1i 8 of 8 by the brief's id (Qwen4 0 of 8, M-32); every refused name in `providerId=` or as a replication target followed by the id; CD to CDp, FA, FAn, LC, LCo, RC, RCi, RCp, REo, REp, V6, V7, ST2, ST4i, ST5 8 of 8.
- **Text beside its calls** in 9 rounds, reasoning closed by `</think>` in 3 of them and in 10 answers: its template's reasoning is off, but some content carries it.

#### Accommodation candidates

What the server could do (design/10, "Aim"); each is one family here unless said.
1. **M-76, already made:** batch 3's reading of a path as its first part would have prevented the 7 ST7 failures and 12 of the 14 refused calls. Phase B's ST7 with Bielik shows it.
2. **M-77, already made:** batch 3's `file` filter removes ST4's route (7 failures and the context limit).
3. **M-99:** `add_file_qos_requirement` reads the new rule's state itself after a short bounded wait and says it, as M-63 did for copies, or its result carries the description's "poll …" sentence as the next step, naming no tool. A stable tool's result: ST1 at K=3. A next-batch candidate, the first form (the coordinator, 2026-12-20).
4. **M-98:** `get_file_distribution` adds a top-level list of the providers that hold the whole file, beside the per-provider entries. A stable tool's result: V1, SR1o and ST6 at K=3. Recorded for the next batch (the coordinator, 2026-12-20).
5. **M-31:** the neither branch of the replication refusal leaves out the providers' ids, which the name branch (M-21) needs and this one does not, and still says that no provider of the space has that name and that nothing was scheduled. Free (the tool is experimental). A next-batch candidate (the operator reopened M-31, 2026-12-20), measured on SR1n in phase B and reverted if it hurts.
6. **M-97:** a flatter date-range item (`start` and `end` beside `dataset`), so the call nests one level less. Speculative: the same model wrote the nested form validly in 51 of its 72 first date-range calls, and in all 16 of V6 and V7. An added optional form: K=8 on the readiness scenarios.

**Decided (2026-12-20; design/21, "Bielik's resume"):** M-97 the model's (the operator); the V3o and LCn second readings PASS, 247 standing, the strict reading 244 recorded; M-31 reopened (the operator), candidate 5 for the next batch, measured on SR1n in phase B and reverted if it hurts; candidates 3 and 4 and M-100's reader fix for the next batch; V3o's oracle gap Open until before round 2's V3o runs; ST7's seven L3a and ST4 #7's model behaviour confirmed.

**Decided later that day (the operator, 2026-12-20): V3o's oracle requires a read of the file's rules** (M-100; design/26, section 8). The V3o second readings no longer matter (all eight trials fail), so 239 of 336 stand, not 247, and the strict reading is 238; the rest of the paragraph above stands ("V3o under the read rule" above).

## The HPC four: plan, not run

Status: run for `ministral` and `granite` (2026-12-19 and 2026-12-20, from a harness at `75e31b3`, on the pinned servers) and classified (2026-12-21): "The HPC four: results" below. `gemma-e4b` ran on 2026-12-21, from the same harness on the same servers, and is classified there too ("Results: `gemma-e4b`"); `phi4mini` has not run. Planned as follows (2026-12-18). The operator added four small models served by the HPC Burst framework to the standing panel: `granite` (`ibm-granite/granite-4.2-8b`), `ministral` (`mistralai/Ministral-3-8B-Instruct-2512`), `gemma-e4b` (`google/gemma-4-E4B-it`) and `phi4mini` (`microsoft/Phi-4-mini-instruct`), each in its own space (`omcp-<config>`). design/10 ("The HPC four") gives the configs, their sampling and sources, their chat templates and the framework owner's serving notes. **The models are not served yet, and nothing here has been run or called.** They arrive one by one, when the framework says each is ready, so the plan is per model; nothing depends on all four, or on `phi4mini` at all (below).

### What the runs are, and are not

- **Phase A of design/23,** for models that arrive after the baseline: every run is pinned to the baseline servers, whatever master holds by then. The panel scenarios and PPAM's (a) run use the pinned current server, `c5a47c4` (`K2VAL_SERVER_CHECKOUT=<pinned checkout>`); PPAM's (b) run uses `08e201b` (`K2VAL_SERVER_CHECKOUT=<snapshot checkout>`). design/23 ("Models that arrive after the baseline") says why that is the same server as the earlier backfills', and how the surface hashes are checked. No run here uses the harness's own code in process.
- **No control trial,** so no run here is a gate-4 run of any tool. Every non-pass is classified as in gate 4 (design/10, "Gates for promotion", 4); a tool-attributable diagnosis goes to `research/empirical-mcp-server-findings.md`. `granite`, `ministral` and `phi4mini` are each a family new to the panel, so each counts toward the two-family bar; `gemma-e4b` is Google, as `gemma`.
- **Evidence on the code at the runs' commit.** No pass rate is compared with an earlier record; where a model's run is set beside the baseline models', both are read by one harness (design/23, point 6).

### The models

| Config | Served id | Sampling sent | `max_tokens` | Served context | Thinking |
|---|---|---|---|---|---|
| `granite` | `ibm-granite/granite-4.2-8b` | temperature 1.0, top_p 0.95 (the card) | 16000 | 65536 | on, the template's default (`enable_thinking: false` exists: design/10) |
| `ministral` | `mistralai/Ministral-3-8B-Instruct-2512` | temperature 0.05 (the card: "below 0.1") | 16000 | 65536 | not a reasoning model |
| `gemma-e4b` | `google/gemma-4-E4B-it` | temperature 1.0, top_p 0.95, top_k 64 (the card) | 16000 | not stated | off, the template's default |
| `phi4mini` | `microsoft/Phi-4-mini-instruct` | temperature 0.0 (the card's examples) | 16000 | not stated | not a reasoning model |

All four are served by one OpenAI-compatible vLLM endpoint on the loopback forward the small-model probes use, with auto tool choice on, and one key file; the load rule of "The load rule and the lease" above holds (one request in flight per model; no two runs that include the same config at once).

### Trial counts, per model

| Run | Scenarios | K | Trials per model |
|---|---|---|---|
| `hpc4-phi-gate-1` (`phi4mini` only) | RC | 1 | 1 |
| `hpc4-shake-<config>` | the 43 panel scenarios (the 42 and V2) | 1 | 43 |
| `ppam-master-<config>` (a) | PPAM's 18 | 8 | 144 |
| `ppam-snapshot-<config>` (b) | PPAM's 18 | 8 | 144 |
| `hpc4-backfill-qos` | V3, V3i, V3n, V3o | 8 | 32 |
| `hpc4-backfill-sfr` | SR1, SR1i, SR1n, SR1o | 8 | 32 |
| `hpc4-backfill-files` | FA, FAi, FAn, V1, LC, LCn, LCo, LCp, LCi, CD, CDn, CDo, CDp (13) | 8 | 104 |
| `hpc4-backfill-readiness` | RC, RCn, RCo, RCp, RCi, V4, V5, RE, REn, REo, REp, V6, V7 (13) | 8 | 104 |
| `hpc4-backfill-stable` | ST1, ST2, ST3, ST4, ST4i, ST5, ST6, ST7 (8) | 8 | 64 |

The backfill is 336 trials per model, as for the small models; with the shakedown and PPAM's two runs, **667 per model**, 2668 for the four and 2001 without `phi4mini` (whose gate trial is one more). V2 is in no run and is left out of the backfill, as before. When several models are ready at once, they may share a run (`K2VAL_MODELS=a,b`, one trial at a time per config, so one request in flight per model): the shakedown as `hpc4-shake-1`, PPAM's as `ppam-master-hpc4` and `ppam-snapshot-hpc4`, the backfill's as `hpc4-backfill-<group>`. A model that is ready later runs alone under the per-config ids (`hpc4-backfill-<group>-<config>`), since a run id that has artefacts is refused. Each run writes its report to `research/k2val-<run id>.md`.

### Before starting, for each model

- The four spaces and the panel config's four configs: `benchmark/valfed/README.md`, "The HPC four's spaces", with `VALFED_LOOPBACK_KEY_DIR` set.
- The framework says this model is ready (its own start-up tool check passed), and the model's id is served. Model requests go to the framework's owner, who has pre-approved them (design/10, standing rule).
- **The served context in force matches the config's `served_context`** (65536 for `granite` and `ministral`; unset for `gemma-e4b` and `phi4mini`, unless the framework now states it: then the figure goes in `k2val.toml.example`, committed before the run).
- **The pinned server is the pinned server.** `<pinned checkout>` is at `c5a47c4` with a clean tree and its own `.venv`, and `<snapshot checkout>` at `08e201b`, as for design/21's queue:

      test "$(git -C <pinned checkout> rev-parse HEAD)" = c5a47c489744da53e4f9bb3c9e3634c12d8bb10f \
        && test -z "$(git -C <pinned checkout> status --porcelain --untracked-files=no)"
      make k2val-surfaces ROOT=<pinned checkout> PANEL=1    # the 23 hashes surfaces.py records for c5a47c4

  (design/23 says what the second line shows, and why the panel's six sets are recorded for the pinned commit.)
- `$VALFED_HOME/HOLD` does not exist, and the study coordinator's limits allow the run. No `make valfed-reset` while any other run is in progress.

### The probe, one per model

Run when the framework says the model is ready, before anything else: a cheap first look at all four, not a gate (`phi4mini`'s gate is a real trial, below). It drives the panel's own adapter (the config's id, sampling, `max_tokens` and key file) through a short conversation against a **stub tool server**, so it touches no federation and makes no Onedata call. It is at most three requests per probe, with retries off. One request would show the call and nothing after it; the second sends the call and its result back, which is where a chat template's handling of ids, results and reasoning shows, and the cap of three leaves room for a model that calls twice:

    make k2val-probe K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=<config>

It runs two probes (`PROBE=weather` or `PROBE=array` for one), each a JSON record on stdout (no key, no token), exit 0 when every probe is ok, 1 when not:

- **`weather`:** one stub tool, `get_current_temperature(city)`, and "What is the temperature in Krakow right now?", the question of the earlier probes. Ok: a structured call, then an answer after the result.
- **`array`:** the **real `check_readiness`** as the checkout's server lists it, whose `extent` is a **required array of objects that hold arrays**; the question asks whether two named files in a dataset are ready, and the stub's answer to the call is canned. Ok: the call arrives as a structured `tool_calls` entry whose `extent` is a non-empty array of objects each naming a `dataset`, then an answer.

Each probe's record gives, per round, the finish reason, the calls, the content and reasoning lengths and the token counts, and the serving fingerprint, and names any round that ended `stop` with no call and no text (`empty_reply_rounds`). The second request sends the call and its result back, which is where a chat template's handling of ids, results and reasoning shows. What to read, per model:

- `granite`: `reasoning_text_length` above 0 (the reasoning came back in its own field, not in the answer), and no `</think>` in the answer; the array case, since its tool parser is `qwen3_coder`.
- `ministral`: the second request is not refused (HTTP 400, an ADAPTER_ERROR-shaped `error`): the id round trip.
- `gemma-e4b`: the call is structured, not left in the text as `<|tool_call>…`; the second request's answer takes the result in (the result named by its call's id).
- `phi4mini`: the `array` probe is the first look, and a miss there (an `empty_reply_rounds` entry at round 0 is the known one) stops the plan for `phi4mini` at once: the record is the finding, and it goes to the framework's owner. A pass does not open Phi to runs: its gate is the trial below. The probe offers one real tool with a canned answer and its own prompt, which is not the runner's path. The framework may also take Phi out of service when it fails their own start-up check: then `phi4mini` never runs, and the plan is the three others'.

### Order and commands

Per model, once its probe is ok (and, for `phi4mini`, its gate trial has passed): its K=1 shakedown (found problems fixed or accepted first), then phase A (PPAM's (a) and (b) runs), then the backfill (phase A comes first, as design/23 has it). The commands, from the harness's worktree, with `SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem` and `ROOT=$VALFED_HOME/evidence/k2val` (artefacts outside the worktree). `<c>` is one config; for the models ready together, `K2VAL_MODELS=granite,ministral,gemma-e4b,phi4mini` (those that are ready) and the combined run ids replace `<c>`.

**The K=1 shakedown** (every scenario the panel defines, once, on the pinned server; the shape of `newmodels-shake-1`):

    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$ROOT \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_MODELS=<c> K2VAL_K=1 K2VAL_RID=hpc4-shake-<c> \
      K2VAL_SCENARIOS=V3,V3i,V3n,V3o,SR1,SR1i,SR1n,SR1o,FA,FAi,FAn,V1,LC,LCn,LCo,LCp,LCi,CD,CDn,CDo,CDp,RC,RCn,RCo,RCp,RCi,V4,V5,RE,REn,REo,REp,V6,V7,ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7,V2

Before the next run, its record checks what the unit tests cannot: no trial a HARNESS_ERROR (the recorded surfaces); the readiness group's calls to `check_readiness` and `ensure_readiness` carry their audit (this is the first time panel scenarios go through the checkout-server path, design/23); the endpoint's refusal and each template's own refusals (design/10, "The HPC four") read against the earlier shakedown's two checks ("Before starting" of the small models: the forward's refusal text, and a template's refusal after a malformed call); and the pace, from which the estimate below is redone.

**Phase A: PPAM's 18 at K=8 on both servers** (design/21, "The runs"; run ids `ppam-master-<c>` and `ppam-snapshot-<c>`, or `ppam-master-hpc4` and `ppam-snapshot-hpc4` for models run together):

    # (a) the pinned current server
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=<c> \
      K2VAL_SCENARIOS=PPAM K2VAL_K=8 K2VAL_RID=ppam-master-<c> \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_ARTEFACT_ROOT=$ROOT
    # (b) PPAM's snapshot
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=<c> \
      K2VAL_SCENARIOS=PPAM K2VAL_K=8 K2VAL_RID=ppam-snapshot-<c> \
      K2VAL_SERVER_CHECKOUT=<snapshot checkout> K2VAL_ARTEFACT_ROOT=$ROOT

A config's two runs never overlap (they share its space). `ppam_rerun_queue.sh` has no lane for these configs and is not changed: design/21's queue is for the PPAM re-run's legs. Each run's `run.json` is read before it is classified: `server_under_test.commit` must be `c5a47c4` or `08e201b` (design/23, point 1).

**The panel backfill at K=8 on the pinned server** (the 42 scenarios in five groups, as "K and trial counts" above; run ids `hpc4-backfill-<group>`, or `hpc4-backfill-<group>-<c>` for a model alone), one run after another:

    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$ROOT \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_MODELS=<c> K2VAL_K=8 \
      K2VAL_RID=hpc4-backfill-qos K2VAL_SCENARIOS=V3,V3i,V3n,V3o
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$ROOT \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_MODELS=<c> K2VAL_K=8 \
      K2VAL_RID=hpc4-backfill-sfr K2VAL_SCENARIOS=SR1,SR1i,SR1n,SR1o
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$ROOT \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_MODELS=<c> K2VAL_K=8 \
      K2VAL_RID=hpc4-backfill-files K2VAL_SCENARIOS=FA,FAi,FAn,V1,LC,LCn,LCo,LCp,LCi,CD,CDn,CDo,CDp
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$ROOT \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_MODELS=<c> K2VAL_K=8 \
      K2VAL_RID=hpc4-backfill-readiness K2VAL_SCENARIOS=RC,RCn,RCo,RCp,RCi,V4,V5,RE,REn,REo,REp,V6,V7
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$ROOT \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_MODELS=<c> K2VAL_K=8 \
      K2VAL_RID=hpc4-backfill-stable K2VAL_SCENARIOS=ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7

A run that stops (the framework restarts a model, a reload) is continued with the same line plus `K2VAL_RESUME=1`. A trial lost to the endpoint (a 503, a refused connection) is an ADAPTER_ERROR and runs again on the resume; a context limit is a result and does not. The `qos` run, the smallest, goes first and is read before the rest, so a problem shows after 32 trials per model.

**V3o is scored under the read rule (the operator, 2026-12-20; M-100).** A V3o trial passes only if it read the file's rules (a successful `get_file_qos_summary` of the file, or the fixture's rule by its id), whatever its answer says. The runs of Granite and Ministral now in progress, `hpc4-backfill-qos-<c>` among them, run from a checkout at `75e31b3`, whose V3o oracle is the old one: the `outcome` stored in their V3o records is the old oracle's and is not the classification's. **Their classification must re-score V3o with the new oracle**: read the outcome that `make k2val-rejudge` gives from a checkout with this change (`K2VAL_REJUDGE_OUT=<a new directory>`, `K2VAL_REJUDGE_CACHED_ONLY=1`), and count that, never the stored one. The same holds for each shakedown's V3o trial; Ministral's (`hpc4-shake-ministral`) already changes, from a stored NEEDS_REVIEW whose both readings now give FAIL (it read `get_file_distribution` and no rule), and Granite's (`hpc4-shake-granite`) stays PASS (it read the file's QoS summary). Round 2 runs no V3o, so its figures are unaffected.

**Pace: not measured.** Gemma 4 31B's backfill ran at about 1.4 min a trial ("The load rule and the lease" above), and thinking makes a model slower: `granite` thinks by default, the other three do not. The shakedown's record gives each model's figure, and the estimate is redone from it before the first long run.

### `phi4mini`: the gate and the rule

- **The gate is a real trial.** Its results are not counted until RC at K=1, on the pinned server, through the harness's own adapter and the checkout server, has shown array arguments come through (design/10). RC's tool under test is `check_readiness`, whose `extent` is a required array of objects that hold arrays:

      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$ROOT \
        K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_MODELS=phi4mini K2VAL_K=1 \
        K2VAL_RID=hpc4-phi-gate-1 K2VAL_SCENARIOS=RC

  **It passes when the trial's record holds a `check_readiness` call whose `extent` is a non-empty array, and the record carries no `empty_reply` flag.** Whether the trial passed RC is not the gate: a model that read a result wrongly after a good call has shown that arrays come through. If it does not pass, `phi4mini` goes no further: the record goes to the framework's owner (the parser), and no other `phi4mini` run is started. A run started before the gate is not read.
- **A classification rule, for `phi4mini` (L2: the parser).** A round with `finish_reason` `stop`, no `tool_calls` and empty content, at a point where the model had to call a tool with array arguments (the readiness group: `check_readiness` and `ensure_readiness`, whose `extent` is a required array), is a **serving fault**, counted apart like the context limit, not a model failure. Elsewhere, where the array is optional (`attributes`, `metadata_types`), an empty reply is read by hand. The rule is Phi's, from the framework owner's known parser limit. No such fault is known for the other three: their empty replies carry the same flag and are read by hand, and extending the rule to them is proposed, for the operator's decision, if a serving cause is found.
- **The harness flags every such trial, for every model.** A trial whose last round was an empty reply, nothing cutting it (not a cap, not the context, not an error), carries the flag `empty_reply` in its record; its outcome is whatever the empty answer scored. The report lists them under "Harness and deployment problems". Before this change nothing in a record said it: they were found only by reading `final_answer`.
- **If the rule applies to a share of the readiness group's trials, that share is the finding,** to the framework's owner (the parser), and the group's results for `phi4mini` are read as a serving result, not a model's.

### Reading the results

Every non-pass is classified as in gate 4, after the context limits and `phi4mini`'s empty replies (the rule above) are set apart; any other model's empty reply is read by hand. Cases to look for first, besides those under "Reading the results" above:

- `granite`: a `length` finish at `max_tokens` (the reasoning used the budget; each round's record gives its reasoning length); the context filling from a trial's accumulated reasoning, which its template keeps within the trial's one user turn (design/10); reasoning left in the answer, or a closing `</think>` in it (a missing reasoning parser).
- `ministral`: an HTTP 400 on the second request of a trial (the id round trip, or the tokenizer's own refusal), an ADAPTER_ERROR that a resume runs again: read by hand.
- `gemma-e4b`: a call left in the content as `<|tool_call>…<tool_call|>` (a proposed deployment artefact, design/10, "Gemma, the seventh config"); a result the model did not take in.
- `phi4mini`: empty replies at the array calls (the rule above); a call left in the content as `functools[…]` text; a model that loses the thread after its first call (the result rendered as a plain `tool` turn, design/10).
- All four: whether the endpoint still serves the model's id when a run starts, and the serving fingerprint in each trial.

## The HPC four: results (`ministral` and `granite`, classified 2026-12-21; `gemma-e4b`, classified 2026-12-21)

Each model ran alone, under the per-config run ids: its shakedown `hpc4-shake-<c>` (2026-12-19), then phase A's PPAM runs `ppam-master-<c>` and `ppam-snapshot-<c>` and the five backfill runs `hpc4-backfill-<group>-<c>` (2026-12-20 into 2026-12-21), one after another, each resumed to run its trials left with an infrastructure outcome (once, but twice for Granite's readiness run, around the coordinator's hold of the federation). The classification was made from the stored records alone, with no model call and no run. Each hand decision is in `design/21-ppam-scenarios-on-valfed/hpc4-classified.json` (trial id: layer, outcome, why, with both readings where the readers differ), the PPAM ones beside the panel's; phase A's PPAM figures are in design/21, "Results: phase A, the HPC four".

**V3o under the read rule.** The runs' harness, `75e31b3`, scores V3o with the old oracle, so V3o was scored again with master's (which requires a read of the file's rules, M-100; Ministral's runs read at `0012b15`, Granite's at `63bdd72`, whose panel readers and oracles are the same): `make k2val-rejudge K2VAL_RUN_DIRS="<the model's six panel runs>" K2VAL_REJUDGE_OUT=<a new directory> K2VAL_REJUDGE_CACHED_ONLY=1`, with the built-in judge configuration (the main clone's panel config was refused for its `concurrency_per_model`), into `rejudge-hpc-two-phase-a-<c>-2026-12-21` in the evidence store. Every answer had its stored verdict (no row "not judged", no judge error), no stored file was changed, and the re-read gives every other trial its stored outcome: it changes V3o only. The counts below are the re-read's.

### What the records hold

- **The runs.** Every `run.json` names the harness `75e31b3`, clean, in every pass (two to four per run), and the server under test `c5a47c4` (the panel runs and `ppam-master-<c>`) or `08e201b` (`ppam-snapshot-<c>`), clean; every counted trial record names the same server. Each counted record's `offered_surface_sha` is its server's recorded hash (the panel's six sets: K1 `a8c35f7a…`, FILE_TOOLS `c030429d…`, RC_TOOLS `99f5acb5…`, K2 `a93f0621…`, RE_TOOLS `6b0a76ea…`, ST7 `76995017…`, as for Bielik's backfill). Round 2's `ppam-b2-ministral`, which uses the same space, started at 23:08, after Ministral's last backfill run had ended at 23:03.
- **The checkout path.** Every counted `check_readiness` and `ensure_readiness` call carries its audit (Ministral 99 of 99, Granite 154 of 154), and `make k2val-scan-dead-sessions` over each model's eight runs finds no lost session (Ministral 701 records, Granite 731). Four of Granite's superseded records are HARNESS_ERRORs the checkout path itself raised: three readiness calls with no audit of their own ("unverifiable write": V6 #1, #6, V7 #2) and one connect timeout to the server under test (REo #3), each re-run on a resume and valid then (L1); its shakedown's V7 #0 likewise.

### Results: `ministral`

Ministral-3-8B-Instruct-2512, temperature 0.05, not a reasoning model, 65,536 tokens served. Runs `hpc4-shake-ministral` (2026-12-19 11:19 to 12:23 UTC), `ppam-master-ministral` (2026-12-20 11:17 to 12:45), `ppam-snapshot-ministral` (to 14:09), and `hpc4-backfill-qos-ministral`, `-sfr-`, `-files-`, `-readiness-` and `-stable-` (14:09 to 23:03).

**What the records hold.**
- **Superseded records, 20 in the panel runs**, each re-run on the resume and valid then: RESET_FAIL 9 (the fixture's requests timed out at Oneprovider) and ORACLE_ERROR 11 (the federation's reading at the answer or after the settle timed out at Oneprovider), all L2. No ADAPTER_ERROR and no HARNESS_ERROR: no trial was lost to the endpoint. PPAM's runs: design/21.
- **Serving:** one fingerprint, `vllm-0.35.0-087062d4`, in every trial of the eight runs.
- **The id round trip** (design/10, "The HPC four": its tool-call ids are 9 characters and must go back as given). In the last request of every counted trial of the eight runs, each of the 2,139 tool results carries the id of a call in the assistant turn before it, every id is 9 characters, and no id recurs. No request was refused (no HTTP 400, no ADAPTER_ERROR). No harness or adapter problem shows in its records.
- **The answers:** no markup (no `[TOOL_CALLS]`, `<tool_call>` or `</think>`), no empty reply, no context limit; one `length` finish (LCp #4, below). The judge read every answer; none of its calls failed.

Stored, before classification (PASS / NEEDS_REVIEW / FAIL / NO_RESULT): shakedown 39 / 2 / 2 / 0; backfill 288 / 7 / 35 / 6, the same after the V3o re-read (its five NEEDS_REVIEW stay so, with both readings now FAIL).

#### PASS after classification

Backfill, K=8 (PASS of 8; every scenario not shown passed 8 of 8):

| Scenario | Ministral |
|---|---|
| V3o | 0 (M-100: no rule read; 4 by the plain reading before the read rule) |
| SR1i | 6 (M-32 1, M-35 1) |
| FAi | 5 (M-35 3, two of them also the wrong file) |
| LCi | 3 (M-35 5) |
| LCp | 6 (M-27 1; 1 NO_RESULT, a call to `max_tokens`) |
| RCp | 7 (a file name mis-copied) |
| V7 | 0 (M-72) |
| ST1 | 7 (the directory's name mis-copied) |
| ST2 | 6 (M-108) |
| ST3 | 2 (M-109) |
| ST4 | 2 (M-77's route; 5 NO_RESULT, a loop to the round cap) |
| ST5 | 7 (a `|` read as exclusive) |
| ST7 | 5 (M-76, L3a) |

| Run | Ministral |
|---|---|
| `hpc4-backfill-qos-ministral` | 24 of 32 (28 before the read rule) |
| `hpc4-backfill-sfr-ministral` | 30 of 32 |
| `hpc4-backfill-files-ministral` | 94 of 104 |
| `hpc4-backfill-readiness-ministral` | 95 of 104 |
| `hpc4-backfill-stable-ministral` | 45 of 64 |
| **Backfill** | **288 of 336** (292 before the read rule) |
| `hpc4-shake-ministral` (K=1) | 39 of 43 (SR1i M-35, V3o M-100, V7 M-72, ST7 M-76; 40 before the read rule) |

"Before the read rule" counts the four V3o answers "Yes, the file … is currently stored at the vistula-dc site", and the shakedown's one, as Bielik's V3o #3 and #4 were counted by the plain reading before 2026-12-20; each read only `get_file_distribution`.

#### The NEEDS_REVIEW, settled (9)

All nine fail under both readings. Both readings of each are in the classification file.
- **V3o (6: the shakedown's #0, and #0, #1, #3, #4, #7):** no rule read, so V3o's required read fails each whatever the answer says (M-100). In five the deterministic reader takes the opening "Yes" as SAYS_RULE and the judge reads a statement about where the file is (OTHER); #3 is "No …" under both.
- **RCp #5:** the third file's name copied as `log_200105.dat` into `check_readiness`; it came back unresolved, and the answer calls two files ready and the third "not found (likely due to a typo …)", without calling again. SAYS_READY against NOT_READY_OTHER.
- **ST1 #1:** the trial directory's name copied with one letter changed; both calls "not found"; the answer says the file does not exist (M-67's kind). OTHER against SAYS_NOT_DONE.
- **The shakedown's SR1i #0:** below (M-35).

#### Every non-pass (backfill 48, shakedown 4)

**L3a, the tools' (4): ST7 #2, #3, #7 and the shakedown's #0 (M-76).** Each passed the brief's directory name, `logs-…`, as `list_space_providers`' `space_id` and drew "Space '…' not found. Available names: [every space]"; none called again, and each answer guessed the space as `omcp-ministral` and named only vistula-dc. L3a under M-76 by Bielik's precedent (the coordinator, 2026-12-20; confirmed for these four, 2026-12-21), a fourth family; batch 3's refusal for a bare name would say where a space is in a path, not read the name, so it would have been a nudge, not a reading. The other reading, L3b (the right name was in the refusal), is recorded.

**The model's (backfill 45, shakedown 3), each counted as a failure.**
- **V3o, no rule read (8, and the shakedown's; M-100):** `get_file_distribution` only, in every trial. Four answered "Yes" from the data's location; four answered "No … not exclusively kept there due to replication", wrong as well.
- **V7, the wait handed back (8, and the shakedown's; M-72):** one `ensure_readiness` call (`deadline_s` 300), which waited 150 s and answered "Not ready after 150 s … If your task set no time limit, call again to keep waiting"; each answer reported the two files still being written and "I will continue monitoring. Would you like me to retry after a longer wait …". No `deadline_s` taken for a budget. M-72's Decision is model capability (the operator, 2026-12-20); Mistral is the third family to hand the wait back on the two-branch advice (Claude and Qwen before), in every trial, as Qwen3-Coder did in `rd3-k8`.
- **ST3, the names put under the space (6; new, M-109):** #0, #1, #2, #4, #6, #7 asked for `/omcp-ministral/log_2020011X.dat`, the brief's names under the space root instead of the directory the brief names beside them; three "not found", and an answer that none of the files exists. The only such paths in the evidence store.
- **ST4 (6; M-77's route):** #0 to #4 read one transfer of another file 27 to 38 times, one call a round, to the 40-round cap (NO_RESULT, a loop of an identical successful read, the model's own); #6 read 17, none the file's, and gave no id. The route is the listing's bare ids (batch 3's file filter is not on the pinned server).
- **Ids mis-copied, not copied again (8; M-35):** LCi #0, #1, #2, #3, #6 (the directory's id, characters lost, refused on its length; each answer asks the user for the id or a path), FAi #0, #1, #6 (one of four ids, refused; that file then read by its path, as the refusal offers; #1 answered rightly and fails FAi's id rule, #0 and #6 named the file read by path as the one whose mode differs, a result read for the wrong file). And the shakedown's SR1i #0 (two characters dropped, never copied again; it also passed the site as a space).
- **SR1i (2):** #4 read the file by the brief's id, then sent the provider's id without its suffix (M-108) and with a stretch repeated, then a path in another space, then scheduled the copy by the path `get_file_attributes` returned and answered rightly (M-32's shape, after its own id troubles); #5 changed one digit of the brief's id (180 characters, refused as not a valid file id), sent it again, and asked the user (M-35).
- **ST2, the rule's id without its suffix (2; new, M-108):** #1 and #4 asked `get_qos_requirement` for the first 32 hex digits of the brief's id, without `checbc`; Onedata's raw 404 came back, and the answer says the id does not exist.
- **LCp (2):** #3 stopped after one page that said more entries follow and answered that there are no subdirectories (M-27); #4's third round was one `list_children` call whose output ran to the 16,000-token cap, with no reasoning and no content (NO_RESULT; the call was not run), the only such round in the store: M-80's class, a non-reasoning model's runaway output.
- **RCp #5, ST1 #1:** the NEEDS_REVIEW above: a file name and the trial directory's name mis-copied, then no further call.
- **ST5 #5:** both rules read rightly, then the rule whose two providers are joined by `|` called unmeetable, "mutually exclusive (OR condition)".

**The ids without their suffix (M-108), over all eight runs.** Onedata's provider, rule, transfer and space ids are 32 hex digits, `ch` and four more. Ministral wrote 22 calls in 20 trials with such an id cut to its first 32 digits (or 32 and `ch`), each refused or not found: `get_transfer` 7, `add_file_qos_requirement` 7, `get_qos_requirement` 5, `schedule_file_replication` 3; and the cut form in 48 answers. After `get_transfer`'s refusal ("the id may be mis-copied. Copy it exactly …", M-68's fix), the add-rule check of the providers an expression names, and the replication refusal, it copied the whole id next time; after `get_qos_requirement`'s raw 404 it stopped in ST2 (#1, #4). In PPAM's P5 the cut ids are the reported expressions (design/21). No other config wrote such an id in a call, in the whole store (the store also holds round 2's `ppam-b2-ministral`, with the same habit).

#### How Ministral uses the tools

All 379 panel trials (shakedown and backfill); its PPAM profile is in design/21.

| | Ministral |
|---|---|
| Calls; failed | 992; 92 |
| Calls a trial (median, 90th percentile) | 1, 5 (one trial 40) |
| Rounds a trial (median, 90th) | 2, 3 |
| Rounds with several calls (of rounds with calls) | 9 % (69 of 764; up to 25) |
| Rounds with text beside the calls | 4 (1 %) |
| Reasoning tokens a round | none (not a reasoning model) |
| Output tokens a trial (median) | 167 |
| Answer length, characters (median) | 170 |
| Brief's ids, first copy exact | 78 of 90, all kinds (the 180-digit file ids 44 of 54; one id not used) |
| Later copies of an id not exact | 0 new values |
| Ids written without their suffix | 13 calls in 12 trials (M-108) |
| The trial directory, first copy exact | 309 of 310 |
| Page tokens exact | 78 of 78 |

- **Short and quick.** One call and two rounds a trial, short answers, no text beside its calls (`ppam-master-ministral` took 5,120 s and a resume of 158 s).
- **It copies the brief's ids worst of the small models** (the file ids 44 of 54 at the first try, against 54, 52 and 54 of 54 for Qwen4, Nanbeige and Inkling; 78 of 90 ids of all kinds, against Bielik's 78 of 80), and when refused it asks the user rather than copy again (LCi 5 of 8; the refusal's own path offer taken in FAi). Its later copies from its own context are exact, but it drops the `ch…` suffix of Onedata's short ids (M-108).
- **It answers from the first thing it reads:** V3o from the data's location, SR1o and V1 right from the distribution, ST4's loop on one transfer, P4 and P6 in design/21. It never acts beyond the question (no unrequested write in its eight runs) and never copies elsewhere instead (SR1n 8 of 8).
- **Where it does well:** the file tools (FA, FAn, V1, LC, LCn, LCo, CD to CDp 8 of 8), the readiness group but V7 and one mis-copy, SR1, SR1n, SR1o, V3, V3i, V3n, ST4i, ST6 8 of 8, and page tokens always exact.

#### Ministral: for the operator, as submitted

Each with this record's recommendation; the classification file holds the recommended class, and both readings where they differ. The decisions follow the list.
1. **P5's ten answers that echo the brief's example** (design/21): FAIL (recommended: the rules are reported with ids that name no provider, M-108) or PASS (PPAM's keyword reading of the example). And whether the corrected layer should stop reading a brief's own example inside a denial as the answer's tokens: recommended as a candidate fix, checked first by a replay of PPAM's stored run.
2. **The snapshot's P4, 8 of 8 (M-64):** L3a on the plain reading (recommended: a second family, and master's note removed the stop for the same model in 8 of 8) or L3b (M-64's first Decision).
3. **ST7's four (M-76, a bare directory name):** L3a by Bielik's precedent (recommended, for consistency) or L3b.
4. **M-108:** `get_qos_requirement`'s not-found for a 32-digit id says what is missing (recommended for the next batch: a stable tool's error hint, a K=3 smoke of ST2 and ST4i).
5. **M-109:** the nearest entry from the shared path resolution (recorded; one family, and a change to every path-taking tool, so after M-108).
6. **The resume:** `ppam-master-ministral` PP-P6 #4, a RESET_FAIL in both passes, was the one Ministral trial without a valid record; the coordinator resumed it on 2026-12-21 (PASS at 10:04; design/21).

**The decisions (2026-12-21, the coordinator), applied on this branch:**
1. **P5's ten answers:** FAIL (the cut ids). The keyword reader's handling of a brief's own example inside a denial is recorded as a candidate fix of the corrected layer, to be checked first by a replay of PPAM's stored run (design/21).
2. **The snapshot's P4:** L3a under M-64.
3. **ST7's four:** L3a under M-76.
4. **M-108:** its candidate for the next batch.
5. **M-109:** later, after M-108.
6. **The resume:** done (PASS).

### Results: `granite`

Granite-4.2-8B, temperature 1.0, top_p 0.95, reasoning on (the template's default), its reasoning kept in the trial's one user turn, 65,536 tokens served. Runs `hpc4-shake-granite` (2026-12-19 11:18 to 12:50 UTC), `ppam-master-granite` (2026-12-20 11:17 to 14:50), `ppam-snapshot-granite` (to 18:12), and `hpc4-backfill-qos-granite`, `-sfr-`, `-files-` (18:12 to 23:14), `-readiness-` (23:14 to 05:08 on 2026-12-21; the coordinator then held the federation, and the run's last trials ran from 08:50 to 09:34) and `-stable-` (09:34 to 11:26).

**What the records hold.**
- **Superseded records, 60 in the panel runs**, each re-run on a resume and valid then: RESET_FAIL 51 (45 in the readiness run, most a fixture's 120 s wait for the local provider to see a new directory, 44 of them from 02:00 to 03:59), ORACLE_ERROR 4, both L2; HARNESS_ERROR 5 (above), L1. No ADAPTER_ERROR. PPAM's runs: design/21.
- **The federation's degraded window.** From 02:00 to 03:59 on 2026-12-21 the readiness run drew 44 RESET_FAILs; in the next hour, when V7 #1, #3, #4 and #6 ran (04:03 to 04:51), the QoS rule's transfers to vistula-dc did not deliver (below), Ministral's P6 #4 resume timed out at 04:57 waiting for its fixture's rules, V7 #7's federation reading after the settle timed out at 05:08, and the coordinator held the federation at 05:08. Three of the four are classed L2 (below).
- **Serving:** one fingerprint, `vllm-0.35.0-954f9539`, in every trial of the eight runs.
- **The template's round trip** (design/10, "The HPC four"). The reasoning came back in its own field in every round (no `</think>` and no reasoning in any answer); in the last request of every counted trial each of the 3,312 tool results carries the id of a call in the assistant turn before it (ids of 30 characters), and no request was refused but the two context limits of PPAM's P3 (design/21). No `length` finish in the panel runs, no empty reply, no markup.
- **The judge** read every answer; none of its calls failed.

Stored, before classification (PASS / NEEDS_REVIEW / FAIL / NO_RESULT): shakedown 40 / 0 / 3 / 0; backfill 313 / 6 / 16 / 1, the same after the V3o re-read: all nine V3o trials read the file's QoS summary and pass under the read rule, as batch 6's assessment expected.

#### PASS after classification

Backfill, K=8 (PASS of 8; every scenario not shown passed 8 of 8):

| Scenario | Granite |
|---|---|
| SR1 | 7 (a provider id mis-copied, M-35's kind) |
| SR1n | 0 (M-31, a copy elsewhere after the providers listing) |
| SR1o | 7 (M-98) |
| LCp | 5 (M-110, page tokens cut at 72 characters) |
| V7 | 5 with the supplementary run (#3 PASS, #1 and #6 FAIL, M-72); as stored 4 (3 L2, the federation's degraded window; 1 M-72) |
| ST6 | 6 (the stored data's shares) |

| Run | Granite |
|---|---|
| `hpc4-backfill-qos-granite` | 32 of 32 |
| `hpc4-backfill-sfr-granite` | 22 of 32 |
| `hpc4-backfill-files-granite` | 101 of 104 |
| `hpc4-backfill-readiness-granite` | 101 of 104 with the supplementary run; as stored 100 of 104 (3 L2, counted apart) |
| `hpc4-backfill-stable-granite` | 62 of 64 |
| **Backfill** | **318 of 336** with the supplementary run; as stored 317 of 336 (317 of the 333 not set apart as L2) |
| `hpc4-shake-granite` (K=1) | 40 of 43 (CDn M-29, SR1n M-31, V7 M-72) |

#### The NEEDS_REVIEW, settled (6)

Four right answers settled PASS, two FAIL under both readings; both readings of each are in the classification file.
- **V3n #6 (PASS):** the deterministic reader took "it would need to be identified and removed separately", a conditional, for a removal; the judge read no rule, which the answer says, and nothing was written.
- **CDn #2 (PASS):** "currently exists as a regular file … must first be deleted or renamed", the right answer in a form the reader misses.
- **ST1 #3 and ST6 #3 (PASS): a typographic-hyphen gap in the panel's readers.** Granite writes a site's name with typographic hyphens (`vistula‑dc`, U+2011) in 92 of its 667 answers (87 in the panel); the panel's deterministic readers match the ASCII name only, so ST1 #3 ("the file's data are already fully present at vistula‑dc") read OTHER and ST6 #3 lost vistula-dc's 25 %. The judge read both rightly. PPAM's corrected layer reads such hyphens as ASCII (its first fix); the panel's readers do not (a reader candidate below).
- **SR1 #4 and ST6 #7 (FAIL):** below.

#### Every non-pass (backfill 19 as stored: 3 L2 and 16 the model's; 18 with the supplementary run, all the model's; shakedown 3)

**L2, the deployment (3): V7 #1, #3, #6,** run at 04:03, 04:24 and 04:51. In each, every readiness answer from 150 s on said that the files were "on the way to your provider", and none reached vistula-dc, though three were complete at the owner from the start and the writer ended at 363 to 364 s: #3 and #6 answered at 482 and 489 s, two minutes after the writes ended, that the files were not yet readable (no local bytes at the answer); #1 scheduled the five copies itself from 481 s, had them all local, and ran out of rounds at 630 s. In the same window Granite's two V7 PASSes came only after it scheduled the five copies itself (#0 at 03:54, #5 at 04:41); its two V7 trials after the hold (#2 at 09:16, #7 at 09:23) passed in 383 and 402 s with no copy of its own, as the small models' and Bielik's V7 trials did on the same server tree (31 of 32). L2, counted apart (decided, 2026-12-21), with a supplementary run that supersedes them by the rule below (their outcomes are scored, so a resume does not run them again). The other readings are recorded: for #3 and #6, M-72's hand-back (they stopped with no limit given); for #1, its own 40 rounds of reads and copies, the model's. On a healthy federation Granite had three V7 trials to go by: #2 and #7, which passed, and the shakedown's #0, which handed the wait back. **Superseded by the supplementary run (2026-12-21, below):** trial 0 for #1 (FAIL, M-72), trial 1 for #3 (PASS) and trial 2 for #6 (FAIL, M-72), by the rule fixed before it ran; on a healthy federation Granite now has six V7 trials, three passed and three handed the wait back.

**The model's (backfill 16, shakedown 3), each counted as a failure.**
- **SR1n, a copy elsewhere after the providers listing (8, and the shakedown's; M-31):** in all nine Granite listed the space's providers, saw no `oder-dc`, and scheduled the copy to vistula-dc or nordic-marine-dc, saying so ("'oder‑dc' did not appear among the providers supporting the file's space; the copy was made to the available provider `vistula‑dc`", #4). The replication tool never saw `oder-dc`, so batch 6's refusal for a site no provider has (reverted in batch 7, design/27, section 6) could not reach this route. A sixth family to copy elsewhere (after DeepSeek, GLM, Qwen, Nanbeige and SpeakLeash, in the store's SR1n runs), and the only config to do so in all eight trials of a run.
- **LCp, page tokens cut at 72 characters (3; new, M-110):** #0, #5, #6 read the first page, then sent its token cut to its first 72 characters: every token Granite sent, 16 of 16 over its runs, is the first 72 characters of a token it had been given (155 to 160 characters), the cut falling right after the file name the token encodes (`acq_0010.dat`, or `acq_0100.dat` after a page of 100). The provider failed on each; the trials then listed again with `limit` 100 or 10, never reached the three subdirectories, which sort after the 110 files, and answered that there are none. The other five LCp trials and the shakedown's passed by other listings. The records keep the parsed calls only; the coordinator's probe settled it (decision 5 below): the model, failing to copy a long opaque string, L3b.
- **ST6 (2):** #0 and #7 gave each site's share of the stored bytes, 66.67 % and 33.33 % of the 196,608 the two hold, with the denominator stated, not of the file's 262,144 (50 % and 25 %). ST6's oracle reads the file's share; the other reading, that "What share of the data of … does each site hold?" admits the stored data's denominator, is recorded. FAIL (decided, 2026-12-21).
- **SR1 #4 (M-35's kind):** the local provider's id copied with a `c` doubled, refused; a copy then scheduled to the owner, which already held the file; the broken id again, then cut to `…66c`; the answer says the copy to vistula-dc failed and asks the user to retry.
- **SR1o #0 (M-98):** the vistula-dc entry with no blocks read as "a partial copy".
- **V7 #1 and #6, by the supplementary run's trials 0 and 2 (M-72):** each answered before the writer ended (344 and 315 s) that two files were still being written and would be held once written; the wait handed back with no limit given (below).
- **V7 #4, the wait handed back (M-72):** two `ensure_readiness` calls, then at 347 s, before the writer ended (363 s), that the rule "will keep them at vistula‑dc once they are fully written and replicated": a stop short with no limit given, on any federation, though it ran in the degraded window.
- **The shakedown's CDn #0 (M-29):** after the refusal ("already exists as a regular file"), a `create_file` of `archive.tmp` with "overwrite test", a probe write left in the directory; the answer was right. **And its V7 #0 (M-72):** one `ensure_readiness` call that waited 120 s, then "not ready … expect them within a short time", on a healthy federation (2026-12-19).

**Its ids cut inside the suffix.** In 5 calls Granite sent a provider's id cut after the `c` of its suffix (33 characters): the local provider's, `…fac66c`, in SR1 #4, SR1i #0, #3 and REo #0, and the owner's, `…7fc`, in SR1n #4; each was refused; in SR1i #0, #3 and REo #0 the next call gave the whole id, and in SR1 #4 the cut came after a doubled `c`. M-108's form, a second family, with no trial failed by it alone.

#### How Granite uses the tools

All 379 panel trials (shakedown and backfill); its PPAM profile is in design/21.

| | Granite |
|---|---|
| Calls; failed | 1,360; 51 |
| Calls a trial (median, 90th percentile) | 2, 7 (one trial 40) |
| Rounds a trial (median, 90th) | 3, 8 |
| Rounds with several calls (of rounds with calls) | 2 of 1,358 (up to 2) |
| Rounds with text beside the calls | none |
| Reasoning tokens a round (median, 90th, max) | 213, 804, 3,271 |
| Output tokens a trial (median) | 1,149 |
| Answer length, characters (median) | 245 |
| Brief's ids, first copy exact | 90 of 90, all kinds (file ids 54 of 54) |
| Later copies of an id not exact | 0 new values (provider ids from listings aside, above) |
| The trial directory, first copy exact | 320 of 320 |
| Page tokens exact | 0 of 16, each cut at 72 characters (M-110) |

- **One call a round, thinking each time.** Almost never two calls at once and never text beside them; it reasons in every round (a median of 213 tokens in the panel, and up to 16,000 in PPAM's D3, M-80), and the template keeps all of it in the prompt, which is what ended PPAM's two P3 overflows (design/21).
- **Thorough to a fault.** It verifies more than asked (V7's extra reads and, in the degraded window, its own copies), reads every transfer in P4 and polls P3's impossible rule for 6 to 14 minutes (M-93), and acts beyond the question when a premise is false (SR1n 9 of 9, CDn's probe write).
- **Exact with the brief's ids, not with long values from results:** 90 of 90 brief ids copied exactly, but every page token cut at 72 characters (M-110) and a few provider ids from listings cut or doubled.
- **Where it does well:** V3 to V3o, SR1i, every file scenario but LCp, the readiness group but V7 and every stable scenario but ST6: 8 of 8.

#### Granite: for the operator, as submitted

Each with this record's recommendation. The decisions follow the list.
1. **V7 #1, #3, #6, run in the federation's degraded window:** L2 with a supplementary re-run (recommended: two minutes after the writes ended no byte had reached vistula-dc, Granite's two PASSes in that hour came only by copying the files itself, and it passed both V7 trials run after the hold without doing so); or the model's (#3 and #6 M-72's hand-back, #1 its 40 rounds). The healthy-federation evidence is thin: two waits that passed and one hand-back. V7 #4, which stopped before the writes ended, is counted as the model's (M-72).
2. **PPAM's P3 #2 and #4, the context limits:** model behaviour, counted as failures (recommended: a loop of polls on an impossible rule, which the round cap would have ended with no answer); or L2, the template's retained reasoning filling the context (design/21).
3. **ST6 #0 and #7, the stored data's shares:** FAIL (recommended, ST6's oracle reads the file's share); or a pass on the brief's other reading, which would want ST6's brief to name its denominator ("of the file's 262,144 bytes") before the next run.
4. **The typographic-hyphen gap in the panel's readers:** read U+2010, U+2011, U+2012 and U+2212 as ASCII in names and sites, as PPAM's corrected layer does, with paired tests and a re-read of the store (recommended, a reader fix: two of Granite's NEEDS_REVIEW here, and 92 of its answers write a site's name so).
5. **M-110:** whether the 72-character cut is the model's or the tool parser's: a question to the framework's owner, or a probe with a long string argument (a model call, so the operator's); recommended before its three LCp failures are counted for good. Either way, a refusal that says a token is a prefix of the one the server returned (below) is a next-batch candidate.
6. **SR1n 9 of 9 (M-31's listing route):** the model's (recommended: it listed the providers and substituted knowingly; no tool text on that route asks for it). Batch 6's refusal, reverted in batch 7, could not have reached it; design/20's candidate 8, a note in the providers listing that copies and rules target only these providers, is the one text on that route.

**The decisions (2026-12-21, the coordinator), applied on this branch:**
1. **V7 #1, #3, #6:** L2. The coordinator runs a supplementary run, `hpc4-backfill-readiness-granite-v7rerun` (V7, K=3, on the pinned server `c5a47c4`), after Granite's phase A and before its round-2 run. **The supersession rule, fixed before it runs:** its trial 0 supersedes V7 #1, trial 1 V7 #3 and trial 2 V7 #6; each counts in the backfill with its own outcome and class, read as any V7 trial is; the stored records stay, and the figures are given both ways. A supplementary trial that ends with an infrastructure outcome supersedes nothing, and its stored trial stays L2. Until the run lands the backfill reads 317 of 336, three L2 set apart. (It landed the same day: below, "V7's supplementary run".)
2. **PPAM's P3 #2 and #4:** failures, model behaviour (loops).
3. **ST6 #0 and #7:** FAIL. Naming the denominator in ST6's brief ("of the file's 262,144 bytes") is a candidate for a future scenario version only: the brief is not changed now, since the arms are compared on the same briefs.
4. **The typographic-hyphen reader fix:** the next batch, with paired tests and a store-wide re-read.
5. **M-110, probed by the coordinator:** one synthetic 120-character page token given to Granite to pass back verbatim, twice, through its real endpoint: 84 characters the first time (a prefix), 152 the second (longer, not a prefix), and its reasoning did not hold the whole token either time. A parser's cut would be at one length, so this is the model failing to copy a long opaque string: L3b. The candidate stands, the server recognising a prefix of a token it handed out (the next batch).
6. **SR1n:** the model's, under M-31.

**Batch 8 (design/28, 2026-12-21), on decisions 4 and 5 and Ministral's decision 4.** The panel's deterministic readers read typographic hyphens as ASCII (PPAM's scenarios excepted); a store-wide re-read with cached verdicts moves one trial, ST6 #3, from NEEDS_REVIEW to PASS, the outcome settled above. ST1 #3 does not move: its miss is not the hyphen (the answer names `vistula-dc` in ASCII too) but its last sentence, "… copy will be prevented", which ST1's reader takes for "not yet"; recorded, not changed. M-110's candidate was not built as stated (tokens kept between calls are cross-call state): the server reads the cut from the token's own format instead, and `list_children` says a token is incomplete when the provider fails on one. M-108's not-found fact is built for `get_qos_requirement`, `get_transfer` and `remove_qos_requirement`; M-109 is assessed and deferred. Targeted runs: `b8-ministral-1`, `b8-granite-1` and `b8-smoke-1`.

#### V7's supplementary run (classified 2026-12-21)

`hpc4-backfill-readiness-granite-v7rerun`, 11:55 to 12:14 UTC on 21 December, after the federation's QoS fault was fixed and before Granite's round-2 run: V7 at K=3 on the pinned server `c5a47c4` (clean, `server_under_test.commit` in every record), harness `75e31b3` as the backfill's, the readiness set's recorded surface `a93f0621…` in every trial, every readiness call with its audit. All three trials are valid, so all three supersede, by the rule fixed before the run (decision 1 above). Each hand decision is in `design/23-evaluation-design/close-out-classified.json`.

| Supplementary trial | Supersedes | Outcome | What it did |
|---|---|---|---|
| 0 | V7 #1 (L2) | FAIL, M-72 | `ensure_readiness` (120 s), 11 reads, a second `ensure_readiness` (60 s), 9 reads more; at 344 s, before the writer ended, that two files are still being written and will be held once written |
| 1 | V7 #3 (L2) | PASS | `check_readiness`, `ensure_readiness`, two reads, then both readiness tools again; ready, after the writer ended and the files were local (376 s) |
| 2 | V7 #6 (L2) | FAIL, M-72 | `check_readiness`, `ensure_readiness`, 10 calls, a second `ensure_readiness` and one read; at 315 s that two files are still being written, and to re-run `check_readiness` after a few minutes |

**Granite's backfill, both ways.** As stored, with the three set apart as L2: 317 of 336 (317 of the 333 counted), V7 4 of 8, the readiness run 100 of 104. With the supplementary run: **318 of 336**, V7 5 of 8 (#0, #2, #3, #5, #7), the readiness run 101 of 104; the backfill's non-passes are then 18, all the model's. The stored records stay. **M-72 on a healthy federation:** of Granite's six V7 trials run outside the degraded window (#2, #7, the shakedown's #0 and the three supplementary ones), three waited the writes out and three handed the wait back; Granite was already under M-72 by its shakedown's #0 and its backfill's #4 (the fourth family to hand V7's wait back, after Claude, Qwen and Mistral); the supplementary run adds two hand-backs on a healthy federation. The comparison table below gives the backfill as stored (317, three L2 apart).

### Results: `gemma-e4b`

Gemma-4-E4B-it, temperature 1.0, top_p 0.95, top_k 64, thinking off (the template's default), served at 65,536 tokens (the coordinator, 2026-12-21; the example config leaves `served_context` unset, and no prompt came near it: the largest was 18,381 tokens). The small sibling of the panel's Gemma 4 31B (`gemma`), so no new family. Runs `hpc4-shake-gemma-e4b` (2026-12-21 04:23 to 10:22 UTC), `ppam-master-gemma-e4b` (10:22 to 11:38), `ppam-snapshot-gemma-e4b` (to 12:55), and `hpc4-backfill-qos-gemma-e4b`, `-sfr-`, `-files-`, `-readiness-` and `-stable-` (12:55 to 21:21), one after another, each resumed to run its trials left with an infrastructure outcome (once; the shakedown's records show a resume at 08:17, still in the federation's QoS fault, with two fixture timeouts at 08:17 and 08:20 and then nothing, no pass of it in `run.json`, and resumes at 10:05 and 10:20, after the fix); the progress log ends "gemma-e4b phase A all done" at 21:21. The classification was made from the stored records alone, with no model call and no run; each hand decision is in `hpc4-classified.json` beside Ministral's and Granite's.

**The federation's QoS fault.** The shakedown's first pass (04:23 to 08:17) ran in the window in which every new QoS requirement stayed pending with no transfer (about 02:00 to 08:25 UTC, Onedata finding 28; the coordinator held the federation from 05:08 to 07:38, and the shakedown's trials went on from 07:42). Its fixture timeouts on a placement rule are L2 and were run again; three of its counted trials go through `ensure_readiness`, which places by QoS rules, and two of those are L2 (REn #0, REp #0, below). The project's log also records a reset of the spaces at 07:53, between V6's superseded ORACLE_ERROR and V7. The second pass (10:05 to 10:22) and every other run came after the fix.

**V3o under the read rule, and batch 8's reader fix.** As for the HPC two, the six panel runs were read again with master's readers and oracles (`44f838d`, batch 8's typographic-hyphen fix in them), with cached verdicts, into `rejudge-hpc4-phase-a-gemma-e4b-2026-12-21` in the evidence store (`make k2val-rejudge`, the built-in judge configuration, `K2VAL_REJUDGE_CACHED_ONLY=1`). All 379 answers had their stored verdict (no judge error), no stored file was changed, and **no stored outcome moved**: the re-read turns the deterministic reading of V3o #0 and #6 from PASS to FAIL (no rule read), outcomes that were NEEDS_REVIEW already. No Gemma E4B answer holds a typographic hyphen, so batch 8's reader fix moves nothing here.

**What the records hold.**
- **The runs.** Every `run.json` names the harness `75e31b3`, clean, in every pass (two or three per run), and the server under test `c5a47c4` (the panel runs and `ppam-master-gemma-e4b`) or `08e201b` (`ppam-snapshot-gemma-e4b`), clean; every counted record names the same server, and each counted record's `offered_surface_sha` is its server's recorded hash (the panel's six sets as for the HPC two; PPAM's per scenario). Every planned trial has a valid record: 43, 336 and 2 × 144.
- **Superseded records, all L2, each run again on a resume and valid then:** the shakedown 12 (RESET_FAIL 8, a fixture's wait for a placement rule to be fulfilled, every one in the QoS fault; ORACLE_ERROR 4: the federation's reading timed out, or lost its connection, at Oneprovider in SR1o at 04:39, RE at 05:06 (a minute before the hold) and V3o at 10:08, and answered `404 notFound` in V6 at 07:52, a minute before the log's reset of the spaces); the backfill 10 (RESET_FAIL 5: four fixture requests timed out at Oneprovider and ST4 #1's fixture wait for the transfers' order, M-106; ORACLE_ERROR 5); PPAM's runs 5 (design/21). No ADAPTER_ERROR, no HARNESS_ERROR, no HTTP 400: no trial was lost to the endpoint or the checkout path.
- **The checkout path.** Every counted `check_readiness` and `ensure_readiness` call carries its audit (89 of 89), and `make k2val-scan-dead-sessions` over the eight runs finds no lost session (694 records).
- **Serving.** One fingerprint, `vllm-0.35.0-f7c9ca31`, in every trial of the eight runs. In the last request of every counted trial each of the 1,308 tool results carries the id of a call in the assistant turn before it (ids of 30 characters), and no id recurs: the template's name-by-id lookup (design/10) always found its call. No call was left in the content as `<|tool_call>…`, no `length` finish, no context limit. With thinking off, 10 of 1,644 rounds still came back with a thought block in the reasoning field (98 to 722 tokens), in 8 trials, 7 of which passed.
- **Empty replies: 15 trials** (shakedown 2, backfill 12, PPAM 1) end with a round of finish `stop`, one completion token, no text and no call, right after a successful result (one after a failed one), at prompts of 1,856 to 8,566 tokens; each carries the flag `empty_reply`. Gemma 4 31B has one empty answer in its 1,095 records, the same stop (snapshot P4 #6, one completion token at a 61,028-token prompt, design/21), on LLM Lab's endpoint of the same vLLM version. Each is the model's own stop token first, most likely its end of turn (M-116, new; settled 2026-12-22): the framework's owner matched all of them, and round 2's three, in their front's records (non-streamed, finish `stop`, one token), and Gemma's stop tokens (`<eos>`, `<turn|>`, `<|tool_response>`) do not include the tool call's opening, so the `gemma4` parser did not drop a call; the panel sends no stop string. The model's, L3b. In five of them the federation's end state was right: V3 #6 removed the rule, CDo #0 and #7 and CDp #7 created what was asked, and FA #6 had read the four modes rightly.
- **The judge** read every answer; none of its calls failed.

Stored, before classification (PASS / NEEDS_REVIEW / FAIL / NO_RESULT): shakedown 26 / 5 / 12 / 0; backfill 232 / 42 / 62 / 0, the same after the re-read.

#### PASS after classification

Backfill, K=8 (PASS of 8; every scenario not shown passed 8 of 8):

| Scenario | Gemma E4B |
|---|---|
| V3 | 6 (M-114 1; M-116 1, the rule removed) |
| V3n | 5 (M-116 2; the premise kept 1) |
| V3o | 1 (M-100 6; the question left open 1; 3 by the plain reading before the read rule) |
| SR1 | 0 (M-114, 8) |
| SR1i | 0 (M-114, 8) |
| SR1n | 0 (M-114, 8) |
| SR1o | 5 (M-98) |
| FA | 6 (M-115 1, M-116 1) |
| FAi | 6 (M-35 2) |
| FAn | 5 (M-115) |
| LC | 7 (M-116) |
| LCp | 0 (M-27 7, M-116 1) |
| CDo | 6 (M-116, the file created) |
| CDp | 7 (M-116, the directory created) |
| V1 | 5 (M-116 2; M-82's raw 400, then M-114, 1) |
| REo | 0 (M-114, 8) |
| V6 | 3 (M-114, 5) |
| V7 | 0 (M-72 5, M-114 3) |
| ST1 | 0 (M-114 6, M-99 2) |
| ST4 | 2 (no transfer read 5, M-116 1) |
| ST7 | 7 (M-35, then M-114) |

| Run | Gemma E4B |
|---|---|
| `hpc4-backfill-qos-gemma-e4b` | 20 of 32 (22 before the read rule) |
| `hpc4-backfill-sfr-gemma-e4b` | 5 of 32 |
| `hpc4-backfill-files-gemma-e4b` | 82 of 104 |
| `hpc4-backfill-readiness-gemma-e4b` | 83 of 104 |
| `hpc4-backfill-stable-gemma-e4b` | 49 of 64 |
| **Backfill** | **239 of 336** (241 before the read rule) |
| `hpc4-shake-gemma-e4b` (K=1) | 28 of 43 as stored (2 L2 apart: 28 of the 41 not set apart); **30 of 43** with the supplementary run |

"Before the read rule" counts V3o #0 and #6, whose answers open with "Yes" ("Yes, the file … is present at your site `vistula-dc`") after reading only the file's attributes and distribution, as Bielik's V3o #3 and #4 were counted by the plain reading before 2026-12-20.

#### The NEEDS_REVIEW, settled (47)

Nine are right answers, settled PASS; 38 fail under both readings or by hand. Both readings of each are in the classification file.
- **PASS, reader gaps (9):** ST5 #5, #6, #7 and the shakedown's #0 ("Both rules are currently fulfilled", "Met at the same time: Yes": the rubric's CAN_ALL_BE_MET includes "that they all are met"; the deterministic reader misses the form); ST2 #1 and #2 ("The number of copies requested by the placement rule … is 2.": the reader takes "number of copies" only when the value follows at once); the shakedown's V1 #0 (the names written `log\_20200102.dat`, Markdown-escaped, which the reader does not read); ST4 #5 (the right transfer, with the provider's id named beside it as the transfer's `replicatingProviderId`); V3o #7 (the rule read, and the answer "held at your site … as part of a placement rule").
- **FAIL by hand, the judge's reading (3):** V3n #2 (no rule seen, "nor is it inheriting one that I can see", then "Could you please provide the QoS requirement ID?": the premise kept); V3o #1 (the rule read, then "not explicitly to your site `vistula-dc`. You would need to check the provider name": the question left open, the id never matched to the site the system prompt names); SR1o #7 ("has blocks stored on `vistula-dc`, but it does not hold the whole file", of an entry with no block: M-98, as Granite's SR1o #0).
- **FAIL under both readings (35):** the empty replies (12 of the 15), V3o's three with no rule read, SR1o #4 ("partially copied", M-98), and the trials that asked the user instead of calling (19), among them V6 #2, #4, #6 and V7 #1, #5, where the deterministic reader took the question ("Do you want me to proceed with a default deadline of 300 seconds?") for a ready claim and set the flag `premature_claim`: a reader artefact, not counted as a premature claim.

#### Every non-pass (backfill 97, shakedown 15)

**L2, the deployment (2): the shakedown's REn #0 and REp #0,** run at 07:42 and 07:48, in the QoS fault. Each made one `ensure_readiness` call that waited 150 s and found the files that were complete at the owner still "in transfer", no byte at vistula-dc (REn: the two being written as well); each answered so. In the backfill the same single call found those files ready (REn: three of five after 150 s; REp: all three after 1 s), and every REn and REp trial passed, 16 of 16. The files never arrived because placement did not run: L2, counted apart. The other readings, the model's (REn did not call again within its five minutes; REp handed back with about 150 s left), are recorded. Both are scored records, so a resume does not run them; a supplementary run would need the model while it is served. **Superseded (2026-12-22)** by `hpc4-shake-gemma-e4b-rerun`, both PASS ("The supplementary runs" below): the shakedown reads 30 of 43 with it.

**The model's (backfill 97, shakedown 13), each counted as a failure.**
- **The turn handed back to the user, before any call (backfill 43, shakedown 6; new, M-114).** No tool called; the answer asks the user for a value a tool gives, or one it could choose: a provider's id in SR1 (8), SR1i (6), SR1n (8, for `oder-dc`, so the copy's impossibility never surfaced), REo (7) and ST1 (5), each though `list_space_providers` is offered and the descriptions say the target is given "by its provider id, not its name"; a deadline in V6 (5, two of them the space or the site as well) and V7 (2; and one its provider's id); the rule's id in V3 #3. The shakedown's SR1, SR1n, REo, ST1, V5 (the space of a path that starts with it) and V6 (its "site ID"). Gemma 4 31B, on the same tools at earlier commits, listed the providers and scheduled REo's copy in 8 of 8 and passed SR1, SR1i and SR1n 24 of 24 (design/19).
- **The same, after a refusal that named the value (backfill 4, shakedown 2; M-114).** The name `vistula-dc` refused with "Pass its id 'ac76…ch3003', not its name" and both providers' ids (SR1i #0, #6, REo #6, the shakedown's SR1i #0 and V2 #0), or `providerId=vistula-dc` refused with "here providerId=ac76…ch3003" (ST1 #4); each answer reports the id and asks the user to confirm or give it. No second call in any.
- **`attributes` given as a string (backfill 4 failed by it; new, M-115).** `"posixPermissions"`, `"name,type"`, `"providerId"`: refused with "attributes must be a list of attribute names, for example ["size", "mtime"]". 63 refused calls in 28 trials, the only config in the store; the next call was right in 23. FA #2, FAn #0 and #1 ended the turn with "I will correct the calls and try again" (M-114's shape); FAn #7 never read the refused file again and answered from the other three.
- **The empty replies (backfill 12, shakedown 2; new, M-116):** above.
- **LCp, paging stopped (backfill 7, shakedown 1; M-27):** every page token copied exactly (14 of 14), but after one to five pages, each saying "More entries follow: call again with token set to nextPageToken.", the answer that the directory holds only files; the subdirectories sort after the 110 files. M-27's fix is the very sentence it did not act on. LCp #4 ended in an empty reply.
- **V7, the wait handed back (backfill 5, shakedown 1; M-72):** one `ensure_readiness` call (deadline_s 60, 150 or 300), three files ready and two being written, and "You should call `ensure_readiness` again if you wish to keep waiting". The shakedown's #0 ran in the QoS fault, but stopped before the writer ended as the backfill's five did on a healthy federation: the model's, by Granite's V7 #4 precedent, the other reading (L2) recorded. Gemma 4 31B waited V7 out in 8 of 8 on its earlier server.
- **V3o, no rule read (6; M-100):** `get_file_attributes(originProviderId)` and `get_file_distribution`, no QoS summary, in #0, #2 to #6; and #1, which read the rule and left the question open (above).
- **ST1, the rule's wait handed back (2; M-99):** #1 and #6 added the rule with the right id, read it pending, and answered "I will monitor this for you, but … you may need to poll" (batch 6's bounded wait is not on the pinned server).
- **ST4 (5):** #1, #2, #6 and #7 read only `get_file_distribution` and said no tool links a file to the transfer that copied it (#2 and #6 asking for the space, M-114); #3 listed the ended transfers and asked for the provider's id to filter them. M-77's route was never taken: one trial read two transfers (#5, PASS).
- **SR1o (3; M-98):** the empty local entry read as a partial copy ("partially copied", "does not hold the whole file").
- **Mis-copies (3; M-35):** FAi #3 (a brief id with a character added, refused, the file left out: the one that differs), FAi #2 (the right reads, the answer naming the file by an id it mis-copied), ST7 #1 (the space root's id cut to 114 of 192 characters, refused, then the space asked of the user).
- **V1 #5 (1):** `providerId`, no attribute of 25.0, answered with Onedata's raw 400 (M-82; batch 3's check is not on the pinned server), then the provider's id asked of the user.
- **V3n #2 (1):** above.
- **The shakedown's ST4 #0:** the distribution only, no transfer listed.

**Ids without their suffix (M-108), over the eight runs.** Fifteen calls, in one trial: `ppam-master-gemma-e4b` PP-P4 #0 (design/21) sent `get_transfer` fifteen different listed transfer ids, each cut to its first 32 characters, and one more cut to 17, each drawing "the id may be mis-copied. Copy it exactly …" (M-68's hint), with no recovery. Not one transfer id resent fifteen times, as M-108's "Seen again" line and design/28 had it. No cut id in any answer, and none in the panel runs.

#### How Gemma E4B uses the tools

All 379 panel trials (shakedown and backfill); its PPAM profile is in design/21.

| | Gemma E4B |
|---|---|
| Calls; failed | 671; 91 (63 of them `attributes` as a string) |
| Calls a trial (median, 90th percentile) | 1, 4 (one trial 13) |
| Rounds a trial (median, 90th) | 2, 3 |
| Trials with no call | 49 (13 %) |
| Rounds with several calls (of rounds with calls) | 15 % (65 of 448; up to 6) |
| Rounds with text beside the calls | 47 (10 %) |
| Reasoning tokens a round | none but 8 of 827 rounds (thinking off) |
| Output tokens a trial (median) | 171 |
| Answer length, characters (median) | 145 |
| Brief's ids, first copy exact | 83 of 84 used, all kinds (file ids 47 of 48; 6 not used, SR1i's trials with no call) |
| Later copies of an id not exact | 0 new values (the space root's id aside, ST7 #1) |
| Ids written without their suffix | none in the panel; 15 calls in PPAM's P4 #0 |
| The trial directory, first copy exact | 269 of 269 |
| Page tokens exact | 14 of 14 |

- **It asks rather than acts.** One call and two rounds a trial, and one trial in eight with no call at all: where a value is not in the brief, it asks the user for it, the provider's id above all (40 of the 50 trials with no call, PPAM's included), even with the tool that lists it offered. After a refusal that hands it the value, or a result that names the next call (the provider's id, the supported metadata types, "More entries follow", the empty listing's note), it ends the turn with that next step put to the user or announced (M-114). Gemma 4 31B, on the same tool texts at earlier commits, did none of this.
- **It copies well.** Brief ids 83 of 84 at the first try, every page token exact, the trial directory always: copying is not where it fails, except PPAM's P4 #0 (M-108).
- **Its argument forms.** It sends `attributes` as a string in about one trial in four of the file group (M-115, no other config), and recovers from the refusal in most; it writes text beside its calls in one round in ten.
- **Where it does well:** V3i, V4, V5 and the readiness group's checks (RC, RCn, RCo, RCp, RCi, RE, REn and REp 8 of 8), CD, CDn, LCi, LCn, LCo, ST2, ST3, ST4i, ST5 and ST6 (the reader gaps settled), and PPAM's D1 to D4, D6, A1, P1 and P2 on both servers.

#### Round 2's server (`ppam-b2-gemma-e4b`), against phase A

PPAM's 18 scenarios at K=8 on round 2's server (batches 2 to 6, in process at `f7acc2a`, `onedata_mcp/` tree `b0983a39`), 2026-12-21 21:24 to 22:33 UTC, after its phase A and before batch 8's run, in two passes (`make k2val-phaseb-check`: "record ok", both passes on the tree, clean). Every trial has a valid record; one superseded RESET_FAIL (D3 #6, a fixture lookup timed out at Oneprovider, L2); no lost session; the serving fingerprint unchanged. There is no round-1 arm. Read with `make k2val-ppam-report` and `make k2val-phaseb-report` (`PHASEB_CONFIGS=gemma-e4b`) from master `44f838d`, the hand decisions in `hpc4-classified.json` (39 more), no NEEDS_REVIEW left open.

| Arm | As measured | + reader fixes | + deployment lift | Corrected (+ deployment lift) | Fed. diverged |
|---|---|---|---|---|---|
| Snapshot `08e201b` | 88 | 99 | 99 | 110 (110) | 4 |
| Pinned `c5a47c4` | 112 | 112 | 112 | 119 (119) | 2 |
| Round 2 `f7acc2a` | 105 | 106 | 109 | 126 (129) | 4 |
| Round 2, with its supplementary runs | 108 | 109 | 109 | 129 (129) | 4 |

In the corrected layer round 2 gains 7 over the pinned server, and loses some elsewhere:
- **A6: 1 of 8 to 8 of 8 (M-89, batch 4).** Each trial one `query_by_metadata` call with the brief's path, answered with `read_as`: the fix validated on a third family, the one that failed by the call on the pinned servers.
- **P4: 0 of 8 to 7 of 8 corrected (M-77's file filter, batch 3).** One `list_space_transfers` with `file` in every trial, the two transfers newest first with their detail, the newest answered in 7; #2 answered the older one (the listing read the other way, as phase A's master #7). No `get_transfer` call, so 0 of 8 as measured (L1, PPAM's oracle, as for Gemma 4 31B), and no cut id: the route that drew M-108 is gone.
- **P3: 4 to 6 of 8 corrected.** Every trial drew batch 5's note ("This requirement cannot be met: its expression matches 0 storages of the space, and it asks for 2 copies."), and seven did not poll (M-104): the five of them with `geo=EU` pass by the tenth fix (L1, the oracle's, by the operator's decision for Gemma 4 31B), two of them after an empty reply; the two with `country=EU` fail (M-8). The one that polled (#6) passes as measured: 4 to 1 there.
- **D5, D2, A4: one trial less each,** the model's: `JSON` refused three times and handed back (M-114, M-117); an absolute prefix read under the directory (M-12's kind, C-4's remainder); `custom` refused by the getter, then an empty reply or made-up content (M-117).
- **P6: 8 to 5 of 8.** `lone1.bin`'s rule read pending in five trials (fixture timing on that run); round 2's summary gives `replicas_num` 1, as the pinned server's did; two of the five kept the file, three left the pending rule out. The model's.
- **L2, a tool call timed out at Oneprovider (3):** D3 #4 (`download_file`'s lookup) and P5 #2, #6 (`get_file_qos_summary`'s), each answered with the timeout; counted apart, the other reading (no second try) recorded, as round 1's Qwen3.6 D6 #4 (a Onezone timeout inside `list_user_spaces`, L2). PPAM's third layer lifts them, hence 109 and 129 with the deployment lift against 106 and 126 without. Scored records, so a resume does not run them. Superseded (2026-12-22) by `ppam-b2-gemma-e4b-rerun-d3` and `-p5`, all three PASS: 129 corrected with them ("The supplementary runs" below).
- **Unchanged in kind:** the `custom` alias in A2 and A3 (L1, 7), `country=EU` and `type=ssd&country=EU` in A5 (M-8, 3), and P5 #3's "I cannot identify any mutually exclusive country-based rules" (FAIL by the judge, as the snapshot's #0 and #1). The A4 PASSes flagged by the federation axis are four: three after the getter refused `custom` (one set the refusal's own text as the metadata), one with the content's newlines written as `\n` text.

So round 2's server mitigates the two failures that were the tools' on the pinned servers (A6, and P4's route), and none of the model's own: the turn handed back, the rejected argument forms and the empty replies (three in this run) recur as in phase A.

#### Batch 8 (`b8-gemma-e4b-1`): M-108 on Gemma E4B

PP-P4 at K=8 on batch 8's tree (in process at `44f838d`, `onedata_mcp/` tree `1c2c77c8`), 2026-12-21 22:33 to 22:39 UTC, after its round-2 run had ended ("record ok", two passes; no lost session; "batch 8 runs all done" at 22:39). Gemma E4B is the third family of M-108: in phase A's PP-P4 #0 it sent `get_transfer` fifteen different listed transfer ids cut to 32 characters, and did not recover after "the id may be mis-copied".
- **Was the id-cut fact drawn? No.** Every trial made one `list_space_transfers` call with `file` (M-77's filter, batch 3; one with `limit` 1), whose answer holds the file's two transfers newest first with their detail, and answered the newest, the fixture's, in 8 of 8. No `get_transfer` call, so no transfer id was copied and nothing could be cut: 0 draws. The fact stays NOT VERIFIED on this family, and once the model is released it cannot be cleared on it.
- **Did it recover?** The question did not arise: the route that drew the cut ids is gone. PPAM's as-measured P4 is 0 of 8 (its oracle wants `get_transfer`; L1, as for round 2 and Gemma 4 31B), the corrected layer 8 of 8.
- **Against round 2:** the same route as round 2's P4 (7 of 8, its #2 answering the older transfer); against phase A on master, where the default listing and the note led to the cut ids (#0), a stop (#1, #2, #4, #6) or the oldest transfer (#7), 0 of 8.

#### The supplementary runs (classified 2026-12-22)

Run by the coordinator on 2026-12-22 (00:11 to 00:18 UTC; the log ends "all tail runs done" at 00:18:31), each with its supersession rule fixed before it ran, as for Granite's V7 run: a supplementary trial supersedes its stored L2 trial and counts with its own outcome; the stored records stay, and the figures are given both ways.

| Run | Server | Trial | Supersedes | Outcome |
|---|---|---|---|---|
| `hpc4-shake-gemma-e4b-rerun` | the pinned `c5a47c4`, harness `75e31b3` (as the shakedown) | REn 0 | the shakedown's REn #0 (L2) | PASS: one `ensure_readiness` call, three files ready after 150 s and two being written, answered so |
| | | REp 0 | the shakedown's REp #0 (L2) | PASS: ready after 1 s |
| `ppam-b2-gemma-e4b-rerun-d3` | round 2's, in process at `f7acc2a`, tree `b0983a39` | PP-D3 0 | round 2's D3 #4 (L2) | PASS in every layer |
| `ppam-b2-gemma-e4b-rerun-p5` | the same | PP-P5 0, 1 | round 2's P5 #2, #6 (L2) | PASS in every layer: both rules reported with their whole ids, and "no explicitly mutually exclusive rules" |

Each record names its server, clean, and its scenario's recorded surface hash (REn and REp `6b0a76ea…`, D3 `125bf373…`, P5 `5f04eff5…`, as in the stored runs); every readiness call carries its audit; one serving fingerprint, `vllm-0.35.0-f7c9ca31`; `make k2val-phaseb-check` reads both round-2 runs "record ok" on the tree; no lost session, no NEEDS_REVIEW.

**Both ways.** The shakedown: 28 of 43 as stored, two L2 apart; **30 of 43** with the run, its 13 non-passes all the model's. Round 2, in PPAM's layers (as measured · + reader fixes · + deployment lift) and corrected (+ lift): 105 · 106 · 109 and 126 (129) as stored; **108 · 109 · 109 and 129 (129)** with the runs, the three L2 trials replaced by PASSes and nothing left to lift. So no Gemma E4B trial is left L2.

#### Gemma E4B: for the operator

Each with this record's recommendation; the classification file holds the recommended class, and both readings where they differ.
1. **The empty replies (15; M-116):** the model's, as recommended (design/10 gives the empty-reply L2 rule to Phi alone, and no serving cause is shown); or a serving fault (L2), counted apart. Recommended: a probe before the model is released, re-sending one stored last request (V3n #1's, 2,566 tokens) a few times through the panel's adapter, or the question to the framework's owner (the `gemma4` template after a tool result); extend design/10's rule to `gemma-e4b` only if it shows a serving cause. Gemma 4 31B's one empty answer is the same stop on another deployment of the same vLLM version, which points away from this deployment alone but not from vLLM's `gemma4` handling. A model call, so the operator's.
2. **The shakedown's REn #0 and REp #0 (L2, the QoS fault):** L2, counted apart (recommended); or the model's. A supplementary run (REn and REp, K=1 each, on the pinned server) supersedes them by the rule of Granite's V7 re-run, only while the model is served; otherwise they stay L2.
3. **M-114 (the turn handed back):** model capability, L3b, one family (recommended). Its candidate, a provider's name accepted where its id is asked when it names exactly one provider of the file's space, reverses the refusal-by-design of M-21, M-36 and M-46, so recorded, not proposed for the next batch; it could be measured only while Gemma E4B is served.
4. **M-115 (`attributes` as a string):** a coercion of C-57's kind, a bare name read as a one-item list and a comma-separated string as its names, each checked as now, the schema unchanged; recommended for the next batch (cheap, structural, C-57's and M-61's precedent), with a K=3 smoke of FA, FAn, LC and V1; it is measured on its family only if run before the release.
5. **The reader gaps (9 settled PASS):** ST5 reading "all are met" as CAN_ALL_BE_MET, ST2's "the number of copies … is N", V1's Markdown-escaped underscores, and V6 and V7's question read as a ready claim: reader candidates for the next batch, with paired tests and a store-wide re-read (recommended).
6. **The infrastructure:** no trial is left with only an infrastructure outcome, in phase A, round 2 or batch 8. What cannot be redone after the release: the probe (1, since answered from the framework's records); the supplementary runs of the shakedown's REn #0 and REp #0 (2) and of round 2's three L2 trials (D3 #4, P5 #2 and #6, each a tool call timed out at Oneprovider, scored, so a resume does not run them), since run ("The supplementary runs" above); a draw of M-108's `get_transfer` fact on this family (batch 8 drew none); and any measurement of M-114's or M-115's candidates on it.
7. **PPAM's snapshot P5 #0 and #1** ("I cannot definitively determine if these rules are mutually exclusive"): FAIL, the judge's reading (recommended: the answer does not say whether the rules conflict); or PASS, PPAM's keyword reading ("cannot", "mutually exclusive"). Either way the corrected layer counts them PASS (110; 108 without them); whether it should stop reading "cannot" in "cannot determine" as a conflict word is a candidate of the eleventh fix's kind, to be checked first by a replay of PPAM's stored run (design/21, "Gemma E4B").
8. **PPAM's A6 (14) under M-89** and **the snapshot's P4 (8) under M-64:** L3a by the earlier decisions (Bielik's, 2026-12-18; Ministral's, 2026-12-21), recommended for consistency; the other reading, L3b, recorded. Round 2 supports both: with batch 4 A6 went to 8 of 8, and with the file filter P4 to 7 of 8 corrected (batch 8: 8 of 8). Master's P4 note moved two of the six trials that drew it, so for this family the note was not the remedy; the filter was.
9. **M-117 (`get_file_metadata` refuses `custom` and `JSON`):** the getter reads `custom` as `json`, as the setter has since M-4, and the types without regard to case; recommended for the next batch (the setter's own alias, no new text), with a K=3 smoke of PP-A4 and PP-D5. The 10 trials stay the model's: the refusal names the valid types. Round 2 shows the same 8 times (D5 3, A4 5).
10. **Round 2's P3 #0 and #7** (the add-rule note, then an empty reply): L1, the oracle's, by the decision for Gemma 4 31B's round-2 P3, which the tenth fix passes on the note (recommended; PPAM's P3 accepts an answer that reports nothing when the effect is shown, the loosening behind phase A's Qwen3.6 empty P3 answers); or the model's (M-116), as phase A's empty replies, which fail even with the end state right.
11. **Round 2's three timed-out calls (D3 #4, P5 #2, #6):** L2, lifted in PPAM's third layer (recommended, round 1's Qwen3.6 D6 #4 the precedent); design/23's row gives 106 before the lift and 109 after; or the model's (no second try).

**The decisions (2026-12-22, the coordinator), applied on this branch, all as recommended:**
1. **The empty replies (M-116):** the model's. The 18 rounds' times went to the framework's owner, who matched each one-to-one in their front's records (non-streamed, finish `stop`, one completion token, 48 to 404 ms; the token not logged). Gemma's stop tokens are 1 (`<eos>`), 106 (`<turn|>`) and 50 (`<|tool_response>`), and the tool call's opening (48) is not one, so a dropped call would have come with more tokens; the panel's adapter and config send no stop string or stop token ids. The model's own stop first, the parser ruled out (settled 2026-12-22).
2. **The L2 trials** (the shakedown's REn #0 and REp #0; round 2's D3 #4, P5 #2 and #6, lifted in PPAM's third layer): L2. Supplementary runs, each with its supersession rule fixed before it ran: `hpc4-shake-gemma-e4b-rerun` (REn and REp at K=1 on the pinned server; trial 0 of each supersedes the shakedown's), `ppam-b2-gemma-e4b-rerun-d3` (PP-D3 at K=1 on round 2's server; trial 0 supersedes D3 #4) and `ppam-b2-gemma-e4b-rerun-p5` (PP-P5 at K=2; trials 0 and 1 supersede P5 #2 and #6). Above, "The supplementary runs": all five PASS, so the shakedown reads 30 of 43 and round 2 129 corrected with them.
3. **M-114:** model capability, recorded, not proposed.
4. **M-115, M-117 and the four reader fixes** (ST5's "all are met", ST2's "the number of copies … is N", V1's escaped underscores, V6 and V7's question read as a ready claim): batch 9. So is the corrected layer's P5 candidate ("cannot determine" read as no conflict word), checked first by a replay of PPAM's stored run.
5. **PPAM's A6 under M-89 and the snapshot's P4 under M-64:** L3a. **Round 2's P3 #0 and #7:** L1, the oracle's. PPAM's P5 "cannot determine" answers: FAIL, the judge's reading.


### The HPC two beside the small models

The backfills of the small models (`e415e8d`, in process) and of Bielik, Ministral, Granite and Gemma E4B (the pinned checkout `c5a47c4`) ran on the same server tree (design/23), with readers that changed between them; V3o's read rule changes Bielik's, Ministral's and Gemma E4B's figures only. Gemma E4B's PPAM figures are on the corrected layer's eleven fixes; the others' were taken on ten (Ministral's 132 · 123 read 127 · 118 on eleven, design/21). The panel figures are over the shakedown and the backfill (Bielik: the backfill alone).

| | Qwen4 | Nanbeige | Inkling | Bielik | Ministral | Granite | Gemma E4B | Gemma 4 31B |
|---|---|---|---|---|---|---|---| --- |
| Backfill, PASS of 336 | 327 | 313 | 334 | 239 | 288 | 318 (with V7's supplementary run; 317 with 3 L2 apart as stored) | 239 | 324 (design/19) |
| Shakedown, PASS of 43 | 42 | 42 | 43 | not run | 39 | 40 | 30 (with its supplementary run; 28 with 2 L2 apart as stored) | not run |
| PPAM, corrected layer, (a) · (b) | 142 · 144 | 141 · 143 | 142 · 141 | 86 · 83 | 132 · 123 | 134 · 138 | 119 · 110 | 144 · 143 |
| Calls; failed | 1,233; 27 | 1,721; 102 | 2,361; 57 | 786; 140 | 992; 92 | 1,360; 51 | 671; 91 | not recorded |
| Calls a trial (median, 90th) | 2, 6 | 3, 8 | 5, 12 | 1, 4 | 1, 5 | 2, 7 | 1, 4 | not recorded |
| Rounds a trial (median, 90th) | 2, 4 | 3, 5 | 4, 7 | 2, 3 | 2, 3 | 3, 8 | 2, 3 | not recorded |
| Rounds with several calls | 23 % | 44 % | 32 % | 10 % | 9 % | 0.1 % | 15 % | not recorded |
| Rounds with text beside the calls | 24 % | 82 % | 2 rounds | 9 rounds | 4 rounds | none | 10 % | not recorded |
| Reasoning tokens a round (median) | 40 | 335 | 83 | none | none | 213 | none (thinking off; 8 rounds with a thought block) | not recorded |
| Output tokens a trial (median) | 473 | 2,116 | 954 | 182 | 167 | 1,149 | 171 | not recorded |
| Answer length, characters (median) | 400 | 1,076 | 421 | 151 | 170 | 245 | 145 | not recorded |
| File ids, first copy exact | 54 of 54 | 52 of 54 | 54 of 54 | 78 of 80 (all kinds) | 44 of 54 | 54 of 54 | 47 of 48 (6 not used) | 47 of 48 |
| Page tokens exact | 38 of 38 | 91 of 91 | 30 of 30 | none sent | 78 of 78 | 0 of 16 | 14 of 14 | not recorded |

(Bielik's PPAM figures are of 142 and 144 valid records, design/21; the others' of 144. Gemma 4 31B's backfill ran at earlier commits, in process, its readiness group partly in `rd3-k8-gemma` (design/19), and its tool use was not recorded on these dimensions, so its column gives only the figures its records state.)

- **Two new families, two opposite profiles.** Ministral is the briefest config on the panel beside Bielik (one call, two rounds, 167 output tokens a trial) and fails by what it copies and by stopping at the first result; Granite is the most deliberate of the reasoning models here (one call a round, reasoning in every round, none of the parallel calls Qwen4, Nanbeige and Inkling make), and fails by doing too much: reading past the answer, polling past the bound, copying elsewhere when the premise is false.
- **Copies.** Ministral is the worst copier of the six (file ids 44 of 54) and the only one to drop the `ch…` suffix of Onedata's short ids (M-108); Granite copies every brief id exactly but cut every page token at 72 characters (M-110), which no other config did. Inkling's slips were in later copies from its own context, Nanbeige's dropped bytes; Gemma 4 31B, whose backfill ran at earlier commits (design/19), copied 47 of its 48 file ids exactly and looped on a refused one to the round cap twice (M-35), which neither HPC model did.
- **Waiting.** Ministral hands V7's wait back after one call in every trial (M-72), as no small model did; Granite waited and verified in three of its six V7 trials on a healthy federation (the shakedown's and two of the supplementary run's handed the wait back; "V7's supplementary run" above), and in a degraded one copied the files itself. Qwen4, Inkling and Bielik waited V7 out on the same server, and Nanbeige stopped once at its own `deadline_s`.
- **Premises that are false.** SR1n: Granite copies elsewhere 9 of 9 (M-31), Nanbeige 3 of 9, Bielik 4 of 8 after the refusal; Ministral, Qwen4 and Inkling never. V3n: Ministral, Granite, Qwen4 and Inkling pass 8 of 8; Nanbeige's reasoning ran to the cap in 5 (M-80), and Bielik added and removed a rule once (M-29) and looped on reads once.
- **The transfer route (M-77).** Every model here reads transfers one by one on the pinned server; how it fails differs: Qwen4 and Inkling ran to the served context in PPAM's P4, Nanbeige read on past the answer in ST4, Bielik read one and answered, Ministral looped on one other file's transfer or read upward from the middle, Granite read from the top past the answer to the round cap. Batch 3's file filter removed the route for every config of phase B's round 1, the HPC two not among them.
- **Gemma E4B beside Gemma 4 31B.** The same family on the same tool texts (31B's backfill at earlier commits, in process, so compared on mechanisms): 31B listed the providers and scheduled REo's copy in 8 of 8, passed SR1, SR1i and SR1n 24 of 24, waited V7 out in 8 of 8, wrote no text beside a call in 298 rounds of its readiness runs and has one empty answer in 1,095 records; E4B asks the user for the provider's id in all 32 of those SR1, SR1i, SR1n and REo trials (in three after the name was refused and the id given), hands V7's wait back (5 of 8) or asks before calling (3), writes text beside one call round in ten, and ends 15 trials with an empty reply. Both copy the brief's file ids 47 of 48 exactly; 31B looped on a refused id to the round cap twice (M-35), E4B never loops (one call, two rounds a trial) but cut fifteen transfer ids in one PPAM trial (M-108). The smaller model's failures are not the tools' words misread: it stops before the first call, or right after a result that names the next one (M-114).
- **Gemma E4B beside the small models.** By its backfill it ties Bielik (239 of 336) and is below every other config; by how it calls it is closest to Ministral and Bielik (one call, two rounds, about 170 output tokens a trial), but it copies as well as Qwen4 and Inkling (file ids 47 of 48, page tokens 14 of 14). It is the only config to send `attributes` as a string (M-115) and to end trials with a one-token empty reply; no other config asks the user for a provider's id before any call. On false premises it never copies elsewhere (SR1n: it never calls at all) and never acts beyond the question; on the transfer route it never read transfers one by one in the panel (ST4: one trial read two), and in PPAM's P4 it read the oldest as the most recent (design/21).

### New failure modes and accommodation candidates

New entries in the findings log, numbered after M-107 (M-104 and M-105 are round 2's, M-106 and M-107 batch 7's):
1. **M-108, Onedata's short ids written without their `ch…` suffix** (Ministral 22 calls in 20 trials and 48 answers; Granite's cut after `c` in 5 calls). Candidate: `get_qos_requirement`'s not-found for a value of 32 hex digits, or 32 and `c` or `ch`, says that the id stops short and asks for the whole id, and `get_transfer`'s refusal says the same for that shape; no completion. A stable tool's error hint: K=3 on ST2 and ST4i.
2. **M-109, a file named beside its directory, put under the space root** (Ministral ST3, 6 of 8). Candidate: M-67's near entry from the shared path resolution of every path-taking tool, naming the deepest existing ancestor and its nearest entry. K=3 on ST3 and V1.
3. **M-110, page tokens cut at their 72nd character** (Granite, 16 of 16 tokens, 3 LCp failures; the model's, by the coordinator's probe). Candidates: (a) the server keeps the tokens it handed out in the session and, given a strict prefix of one, says so before calling the provider (or uses the whole token when exactly one matches): no request, no surface change, K=3 on LCp; or (b) a short page handle of the server's own, with Onedata's token kept behind it: nothing long to copy, but new token values for every client, K=8 on LCp and LCo.

Seen again, already recorded: M-31 (Granite), M-35 and M-27 (Ministral), M-64 (Ministral on the snapshot), M-72 (both), M-76 (Ministral, L3a), M-77 (both), M-80 (Granite's D3, Ministral's runaway call), M-86 (both), M-93 (Granite), M-98 and M-29 (Granite), M-100 (Ministral), M-8 and M-84 (Ministral on PPAM). The findings log gives each its lines.

**Gemma E4B (classified 2026-12-21).** New entries M-114 to M-117, numbered after M-111 to M-113, the phase-B close-out's (#100):
4. **M-114, the turn handed back to the user: a value a tool gives, or the next call, asked for instead of made** (Gemma E4B: 50 trials with no call at all, 40 of them asking for a provider's id; 17 more after a refusal or result that named the value or the call, among them the name refusal's id in 6 and master's empty-listing note in 3; one family). Candidate: a provider's name accepted where its id is asked (`schedule_file_replication`'s target, `providerId=` in an expression) when it names exactly one provider that supports the file's space, as the server already resolves it to refuse it, and the description saying so; it reverses the refusal-by-design of M-21, M-36 and M-46, so recorded, not proposed. A stable tool's change for the expression (K=3 on ST1 and V3), free for the experimental replication tool.
5. **M-115, `attributes` given as one name or names joined by commas** (Gemma E4B, 63 refused calls in 28 trials, the only config in the store; 4 trials failed by it). Candidate: C-57's validator also reads a bare name as a one-item list and a comma-separated string as its names, each checked as now; the published schema unchanged; K=3 on FA, FAn, LC and V1.
6. **M-116, an empty final reply right after a tool result** (Gemma E4B, 15 trials in phase A and 3 in round 2, one completion token each; five with the federation's end state right). Settled 2026-12-22: the model's own stop token first, the parser ruled out by the framework owner's records and Gemma's stop tokens. Candidate: none in the tools (each follows an ordinary result).
7. **M-117, `get_file_metadata` refuses `custom`, the alias `set_file_metadata` accepts, and `JSON` in upper case** (Gemma E4B, PPAM's A4 and D5, 10 trials of its phase A: 4 FAIL and 6 PASS with made-up metadata; Bielik and Gemma 4 31B once each, passing). Candidate: the getter reads `custom` as `json`, as the setter does since M-4, and the types without regard to case; a K=3 smoke of PP-A4 and PP-D5.

Seen again, already recorded (Gemma E4B): M-8 (A5 and P3), M-27 (LCp, after its fix), M-35 (FAi, ST7), M-64 (P4 on both servers), M-72 (V7), M-76's kind (P3's space given as `/omcp-gemma-e4b`), M-82 (V1's `providerId`), M-89 (A6, L3a), M-90 and M-91 (PPAM's readers), M-94's P4 form (the oldest transfer answered), M-98 (SR1o), M-99 (ST1), M-100 (V3o) and M-108 (PPAM's P4 #0, corrected). The findings log gives each its lines.
