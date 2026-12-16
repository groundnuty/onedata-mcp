# Gemma backfill

Status: plan, not run (2026-12-16). The operator added Gemma 4 31B (config `gemma`, space `omcp-gemma`) to the standing panel, to run in every validation run from now on, and asked for a backfill of the earlier scenarios for completeness. design/10 ("The standing panel", "Gemma, the seventh config") gives the config in full and how the served model was checked.

## What the backfill is, and is not

- It runs Gemma alone on every scenario that a gate-4 run or a smoke run has used, at **K=8 for every scenario**, the smoke-only ones included (operator, 2026-12-16). This matches the PPAM benchmark's K=8 for the same model.
- **It is evidence on the code as it is at the backfill's commit.** Every earlier run had six configs and ran at earlier commits. Since then the tools' descriptions, results and hints, and the panel's readers, have changed, and other branches are changing them now. So Gemma's results are not a seventh column of the earlier records, and no pass rate is compared across them. Each run's record names its commit and the offered surface hashes it saw. The runner refuses a trial whose offered set does not hash to the value `surfaces.py` records at that commit.
- **It has no control trial,** so on its own it is not a gate-4 run of any tool. Every non-pass is classified as in gate 4 (design/10, "Gates for promotion", 4). A tool-attributable diagnosis goes to `research/empirical-mcp-server-findings.md` as usual. What such a finding means for a stable tool, or for one under review, is the operator's call.

## The model and its sampling

This is PPAM's Gemma leg with only the server changed (design/10, "Gemma, the seventh config"):

- **What `gemma` sends:** `google/gemma-4-31B` on LLM Lab, temperature 1.0, top_p 0.95, top_k 64 (in `extra_body`) and `max_tokens` 4096. Thinking is off, as in PPAM.
- **What PPAM's request carried:** temperature 1.0 and `max_tokens` 4096, nothing else (`benchmark/panel.py`, the local vLLM leg). The request side matches it exactly.
- **What PPAM's server supplied:** top_p and top_k, inferred, not recorded. No `vllm serve` line of PPAM's was kept; vLLM's default (`--generation-config auto`) takes them from the model's `generation_config.json`, top_p 0.95 and top_k 64. Pinning them, rather than leaving them to LLM Lab's server, was this change's choice; they are also Google's recommended values.
- **The model:** by its behaviour, the instruction-tuned one, as PPAM's `gemma-4-31b-it`. LLM Lab's metadata does not name the checkpoint.

## Inventory

Every scenario id the panel defines (`benchmark/k2val/scenarios.py`'s `SCENARIOS`, 43 ids), against the scenarios of every run in the evidence store (`$VALFED_HOME/evidence/k2val/*/run.json`, read 2026-12-16; the `superseded-*` directories left out). `rmqos-k8` is not in the store; design/11 records its command and scenarios.

| Group | Scenarios | Gate-4 runs (K=8) | Smoke runs |
|---|---|---|---|
| `remove_qos_requirement` (design/11) | V3, V3i, V3n, V3o | `rmqos-k8-*` (design/11) | V3, V3n, V3o: `smoke-stable-1`, `-2`, `smoke-resolver-1` |
| `schedule_file_replication` (design/12) | SR1, SR1i, SR1n, SR1o | `sfr-k8-*`; SR1, SR1i also `rerun-k8-*`, `rerun2-k8-*`, `sfr3-k8-*` | SR1, SR1i, SR1n: `smoke-stable-1`, `-2`, `smoke-sitenames-1`, and others |
| The file tools (design/13–15) | FA, FAi, FAn, V1, LC, LCn, LCo, LCp, LCi, CD, CDn, CDo, CDp | `files-k8-*`; FAi and LCi also `rerun-k8-*` and `rerun2-k8-*`, LCp also `rerun-k8-*` | `smoke-resolver-1`, `smoke-deferred-1`, `smoke-polish-1` |
| The readiness tools (design/17–18) | RC, RCn, RCo, RCp, RCi, V4, V5, RE, REn, REo, REp, V6, V7 | `rd-k8-*`; RE, REn, REo, REp, V6, V7 also `rd2-k8-*` | RE, REn: `smoke-deferred-1` |
| The stable tools' smoke (design/16), smoke only | ST1, ST2, ST3, ST4, ST4i, ST5, ST6, ST7 | none | `smoke-stable-1`, `smoke-control-1`, and others |

- **Used: 42 scenarios,** 34 by gate-4 runs and 8 by smoke runs only.
- **Not used: V2** (V2 replicate). No gate-4 or smoke run in the store used it (it is in the panel's default range, `V1..V7`), so it is left out. Adding it costs 8 trials: append `V2` to the second batch below.

## K and trial count

K=8 for every scenario: 42 × 8 = **336 trials**, all Gemma.

| Run id | Scenarios | Trials |
|---|---|---|
| `gemma-backfill-qos` | V3, V3i, V3n, V3o | 32 |
| `gemma-backfill-sfr` | SR1, SR1i, SR1n, SR1o | 32 |
| `gemma-backfill-files` | FA, FAi, FAn, V1, LC, LCn, LCo, LCp, LCi, CD, CDn, CDo, CDp | 104 |
| `gemma-backfill-readiness` | RC, RCn, RCo, RCp, RCi, V4, V5, RE, REn, REo, REp, V6, V7 | 104 |
| `gemma-backfill-stable` | ST1, ST2, ST3, ST4, ST4i, ST5, ST6, ST7 | 64 |

One run per tool record, so each report sits beside the record it extends.

## Before starting

- `omcp-gemma` exists and the panel config holds `gemma`: `benchmark/valfed/README.md`, "Adding a space", including its one-trial check `smoke-gemma-1`.
- `$VALFED_HOME/HOLD` does not exist, and the study coordinator's limits allow the run. REn and V7 are long.
- **The five runs go one after another, never two at once.** They all use `omcp-gemma`, and the runner keeps one config's trials apart only within one run. Beside them, runs of other configs may go on, each in its own space, as the host's load allows.
- No `make valfed-reset` is needed: `omcp-gemma` starts empty and each trial tears down its own directory. If one is run, it empties every space, so it must not run while any other run is in progress.

## Commands

From a checkout at the backfill's commit, with the panel config `make valfed-up` wrote there:

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=gemma K2VAL_K=8 \
      K2VAL_RID=gemma-backfill-qos K2VAL_SCENARIOS=V3,V3i,V3n,V3o
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=gemma K2VAL_K=8 \
      K2VAL_RID=gemma-backfill-sfr K2VAL_SCENARIOS=SR1,SR1i,SR1n,SR1o
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=gemma K2VAL_K=8 \
      K2VAL_RID=gemma-backfill-files K2VAL_SCENARIOS=FA,FAi,FAn,V1,LC,LCn,LCo,LCp,LCi,CD,CDn,CDo,CDp
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=gemma K2VAL_K=8 \
      K2VAL_RID=gemma-backfill-readiness K2VAL_SCENARIOS=RC,RCn,RCo,RCp,RCi,V4,V5,RE,REn,REo,REp,V6,V7
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_MODELS=gemma K2VAL_K=8 \
      K2VAL_RID=gemma-backfill-stable K2VAL_SCENARIOS=ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7

A run that stops is continued with the same line plus `K2VAL_RESUME=1`. Each run writes its report to `research/k2val-<run id>.md`.

## Note (2026-12-17): the backfill spans two commits

The backfill does not run at one commit, as "What the backfill is, and is not" and "Commands" assume. The record of each run names its commit.

- `smoke-final-1` and `gemma-backfill-{qos,sfr,files,stable}` run at `619b308`.
- `rd3-k8-gemma`, `smoke-readiness-1` and `gemma-backfill-readiness` run at the commit `rd3-k8` runs from.
- `619b308` to `8d5e28c` changed the tools' behaviour only in `ensure_readiness`'s advice and description and in the readiness hints (#68); the same change made the panel's readers of the readiness answers stricter, never more lenient.

The six scenarios RE, REn, REo, REp, V6 and V7 come from `rd3-k8-gemma` (design/18), not from `gemma-backfill-readiness`. That run now covers RC, RCn, RCo, RCp, RCi, V4 and V5 only (56 trials), so its row in the table above and its `K2VAL_SCENARIOS` in "Commands" are to be read without those six. The 336 trials of the plan are unchanged: the other 48 are `rd3-k8-gemma`'s.

## Reading the results

- Every non-pass is classified as in gate 4. Two Gemma-specific cases to look for first (design/10, "Gemma, the seventh config"; how to classify them is a proposal for the operator):
  - an answer that is a tool call the server did not parse (`<|tool_call>…<tool_call|>`);
  - thought-channel markup (`<|channel>`) left in an answer.
- `max_tokens` is 4096, PPAM's. A finish `length` is NO_RESULT. If it shows on a scenario where the other configs ran at the panel's default 16000, the record says so; the cap is the operator's to change.
- The record names the backfill's commit, each run's surface hashes, and LLM Lab's serving fingerprint (`serving_fingerprint` in each trial).
