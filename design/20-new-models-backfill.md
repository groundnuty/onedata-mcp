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

## The HPC four: plan, not run

Status: plan, not run (2026-12-18). The operator added four small models served by the HPC Burst framework to the standing panel: `granite` (`ibm-granite/granite-4.2-8b`), `ministral` (`mistralai/Ministral-3-8B-Instruct-2512`), `gemma-e4b` (`google/gemma-4-E4B-it`) and `phi4mini` (`microsoft/Phi-4-mini-instruct`), each in its own space (`omcp-<config>`). design/10 ("The HPC four") gives the configs, their sampling and sources, their chat templates and the framework owner's serving notes. **The models are not served yet, and nothing here has been run or called.** They arrive one by one, when the framework says each is ready, so the plan is per model; nothing depends on all four, or on `phi4mini` at all (below).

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
