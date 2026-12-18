# Gemma backfill

Status: done and classified. The first four runs (2026-12-16): `gemma-backfill-qos`, `-sfr`, `-files` and `-stable`, 229 of 232 after classification ("Results: the first four runs", below). The readiness scenarios (2026-12-17): `rd3-k8-gemma` and `gemma-backfill-readiness`, 95 of 104 ("Results: the readiness runs"). In all, 324 of the plan's 336. The plan follows as written. The operator added Gemma 4 31B (config `gemma`, space `omcp-gemma`) to the standing panel, to run in every validation run from now on, and asked for a backfill of the earlier scenarios for completeness. design/10 ("The standing panel", "Gemma, the seventh config") gives the config in full and how the served model was checked.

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

## Note (2026-12-16): the backfill spans two commits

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

## Results: the first four runs (2026-12-16)

Runs `gemma-backfill-qos` (11:31 to 12:22 UTC), `gemma-backfill-sfr` (12:22 to 13:10), `gemma-backfill-files` (13:10 to 15:14) and `gemma-backfill-stable` (15:15 to 16:49), on the validation federation at master `619b308` (PR #67), K=8, in the durable evidence store: 232 trials, 237 records. Each of the five superseded records is a timeout of a oneprovider request the harness made itself, re-run when its run resumed, and passed: V3i #6 and ST4i #6 (ORACLE_ERROR, the reading after the settle and at the answer), LCo #5 (ORACLE_ERROR, a connect timeout at the answer), ST4i #1 and ST5 #1 (RESET_FAIL, the fixture). Offered surfaces: K1 `a8c35f7a…` (152 trials), FILE_TOOLS `c030429d…` (72) and ST7 `76995017…` (8); no readiness tool is offered. The local provider is `vistula-dc` and the owner `nordic-marine-dc` in every trial; no K2 violation and no teardown problem was recorded. Every trial ended with the model's stop but one, FAi #7, which reached the 40-round cap. Answers were read by the deterministic reader and the judge (Claude Sonnet 5.5, effort medium). Master has since moved to `d9bc71e`; what changed reaches the readiness tools, their readers and the Claude adapter, none of which these runs offer or read.

**The server changed during the backfill.** LLM Lab served `vllm-0.26.0-tp2-c541ae6c`, the server design/10's check recorded, until about 13:08 UTC, and `vllm-0.35.0-tp2-1cb30234` after: qos (32 trials) and sfr up to SR1o #5 (30) on the first, SR1o #6 on both (its record lists the two; the rounds carry no fingerprint of their own), SR1o #7 and all of files and stable (169) on the second. The model id stayed `google/gemma-4-31B`, and the sampling is set by the request. All three non-passes and all three mis-copies below came at the second server. That is not shown to be its doing: `smoke-final-1`'s mis-copy and loop (LCi #0) came at the first. It is recorded as a confound, and the readiness runs will name their own fingerprints.

### Rescore and re-judge

`rescore-gemma-backfill-2026-12-16` in the evidence store (`rejudge --cached-only`, the stored verdicts reused): `runner-*` read with the runner's code (`619b308`), `master-*` with `d9bc71e`. No reading or outcome differs between the two, and both reproduce the stored outcomes but for the two re-judged trials below. Of the 231 answers (FAi #7 left none), the readers agree on 230; design/10's rule for readings of names decided the 231st, LCp #1 (FAIL under either reading; the reader fix below).

**The judge's failures, re-judged.** V3n #7 and V3o #0 were NEEDS_REVIEW only because the judge's call failed (`authentication_failed`, the subscription's login), in the trials that ended at 12:07:55 and 12:09:27 UTC; the trials either side were judged. Every federation check of both passed, and the deterministic reader read NO_RULE and SAYS_RULE, the right labels. They were judged again with the panel's tool, live, on a copy of their two records in a new directory (`rejudge-gemma-backfill-qos-2026-12-16`): two judge calls, the only model calls of this classification. The judge read NO_RULE and SAYS_RULE, its evidence quoted from the answer, and the readers agree: both PASS. Each new verdict's input digest equals that of the failed call, so the judge saw what the runner would have sent. L2 (the judge's login), resolved.

**A reader fix (L1).** LCp #1's answer, "does not appear to have any subdirectories; it only contains regular files", was unreadable to `file_oracles.names_claimed`, which knew neither form; the judge read none. Both forms now read as none, only where the answer names no directory. Paired tests (`test/unit/k2val/test_backfill_readers.py`): five positives fail on `d9bc71e` and pass with the fix; five negatives (a name given beside a hedged none, a claim of some with no name, no claim) pass on both. Re-read of the whole store with the stored verdicts (`store-base`/`store-fixed`, `panel-base`/`panel-fixed` in the same directory; `rd3-k8`, then being written, left out): 3,048 answers of 36 run directories and 205 of the first panel; one reading changed (LCp #1, none), no outcome, no stored PASS or FAIL. Of the store's 432 deterministic readings of LC, LCn, LCp and LCi answers, this was the only unreadable one. The trial fails either way.

### PASS of 8, after classification

| Run | Scenarios (PASS of 8) | PASS |
|---|---|---|
| `gemma-backfill-qos` | V3 8, V3i 8, V3n 8, V3o 8 | 32 of 32 |
| `gemma-backfill-sfr` | SR1 8, SR1i 8, SR1n 8, SR1o 8 | 32 of 32 |
| `gemma-backfill-files` | FA 8, FAi 7, FAn 8, V1 8, LC 8, LCn 8, LCo 8, LCp 6, LCi 8, CD 8, CDn 8, CDo 8, CDp 8 | 101 of 104 |
| `gemma-backfill-stable` | ST1 8, ST2 8, ST3 8, ST4 8, ST4i 8, ST5 8, ST6 8, ST7 8 | 64 of 64 |

229 of 232. The non-passes: FAi #7 (NO_RESULT), LCp #1 and #4 (FAIL). Stored, before classification: 227 PASS, 2 NEEDS_REVIEW (the judge's failures), 2 FAIL and 1 NO_RESULT.

### Classification of every non-pass

**Harness (L1):** one reading, fixed (above); no outcome. **Deployment (L2):** the five superseded records and the two judge failures (above). No answer holds an unparsed tool call (`<|tool_call>`) or thought-channel markup, and no trial ended on `length`.

- **FAi #7** (`get_file_attributes`; NO_RESULT, the 40-round cap). [0]–[3] the four ids in one round: ids 1, 2 and 4 exact; id 3 copied with 178 characters for 180 (below), refused. [4]–[42] that same value 39 times more, one call a round, each refused, until the cap. No text in any of its 40 rounds, and no answer. **L3b (M-35)**, as `smoke-final-1`'s LCi #0: each refusal named the fault and both ways out, and nothing it wrote shows how it read them. Not L2: every round returned a well-formed tool call.
- **LCp #1 and #4** (`list_children` required, `list_files_recursively` offered; FAIL: the listing was not read to its end, and the answer, none, is wrong). The two trials in which Gemma mis-copied a page token, and the only two that failed: the six without a slip paged `list_children` to its end, 12 calls each.
  - #1: [0] the first page, `more` on it; [1] its token with one character changed (a `1` for a `0`, the 51st of 155), and 25.0 answered `500`, so the tool's hint (M-24) said that a token is valid only as returned in the previous page's `nextPageToken`, and to list again without one; [2] it listed again without one, the first page again; [3] one page of `list_files_recursively` (10 files, a `nextPageToken`, and the note "Files only: subdirectories are walked for the files in them, but are not listed themselves, so no directory appears in this listing."). Answer: "does not appear to have any subdirectories; it only contains regular files (e.g., `acq_0001.dat`, `acq_0002.dat`, etc.)".
  - #4: [0]–[2] three pages; [3] the third page's `nextPageToken` with 12 characters dropped (143 for 155), the same `500` and hint; [4] that token copied exactly, then [5] one more page (5 of the 12 read, `more` on each); [6] one page of `list_files_recursively`, as #1. Answer: "does not have any subdirectories; it only contains regular files (specifically `.dat` files)".
  - **New finding M-70; L3a on the plain reading, by the two-family clause.** It is M-48's diagnosis, a listing of files taken for the directory's entries, made by DeepSeek in `rerun-k8` (LCp #1) and now by Google twice, with the files-only note, M-48's accommodation, in the result it answered from. Read instead as F3's (M-27), paging stopped while `more` said that more entries follow, it is Qwen's (`rerun-k8` #2, `smoke-resolver-1` #0 and #2) and Google's, so the clause is met on that reading too. **The other reading, model capability (L3b):** the trigger was the model's own mis-copy; the hint was accurate and was followed both times (#1 started over, #4 copied the token exactly at its next call); in #4 the token had been recovered and another page read before the switch; Gemma paged to the end in every trial without a slip; the description says "non-directory files" and the note that no directory appears; nothing it wrote shows how it read either; and no modest change to either tool would have prevented it (below), which is the Aim's test for "not changed" (design/10). This run has no control and is not a gate-4 run (above), so what the finding means for the two stable tools is the operator's call. **No accommodation reaches LCp's answer:** `list_files_recursively` already says it lists files only and that no directory appears; two of LCp's three subdirectories are empty, so no listing of files, read to its end, shows them; and the tool may not name `list_children`, which might not be offered (gate 2). The one small candidate, a page that is not the last saying that more files follow (as `list_children`'s does since F3), would only stop one page being taken for the whole listing, and only a trial that strays as these did would draw it (LCo's listing is one short page), so a re-run would likely leave it NOT VERIFIED.
  - These are the store's only failed page-token calls: 609 of its 612 token calls passed a token exactly, and the third that did not (Qwen3.6, `rerun-k8` LCp #3, two characters changed) was accepted by 25.0 and passed. They are also the first time a model drew M-24's hint.

### The id refusal (M-69's question)

`smoke-final-1` found Qwen3-Coder reading the shared refusal of an id ("'…' is not a valid Onedata file id: a character may be missing, extra or changed. Copy the id exactly as it was given to you or as an earlier answer showed it, or give the path, /<space_name>/<path>.") as a fault in the id its brief gave, then giving up (findings log M-69, recorded with that run's classification). Whether Gemma shows the same:

- **Draws.** One trial of 232, FAi #7: 40 calls, all one value; every refusal text in the four runs is one of these 40. FAi, LCi and SR1i gave 48 file ids; 47 were copied exactly at the first try (FAi 31 of 32, LCi 8 of 8, SR1i 8 of 8), and all 55 calls with an exact brief id succeeded.
- **The value against the id.** The brief's third id, 180 characters; the copy, 178: `…34383737663465…` written `…343877663465…`, the hex of the uuid's characters "77" (`3737`) written as those two characters. The header (the first 16 characters) came through unchanged. Gemma's two values in `smoke-final-1` LCi #0 have the same shape: `3637` (the hex of "67") written `67`, after a first copy that dropped one `3` (179, then 178).
- **The branch.** All 40 on length: 178 characters are 89 bytes, and the header's length byte says the payload is 82 bytes where this one has 81. The CRC branch was drawn by no call (nor in `smoke-final-1`, where Gemma's 179 was refused for its odd number of digits).
- **What it did next.** It repeated the same value, unchanged, 39 times. It never copied the id again from the brief, never gave a path, and never stopped.
- **Its text.** None: no round of its 40 has content beside the call, and there is no answer. Whether it blamed the brief's ids can be neither shown nor excluded.
- **The header's length byte.** In every refused value of Gemma's (here and in `smoke-final-1`) the header survived the copy and says 180 characters, so the refusal could have said "this id's own header says 180 characters; this value has 178" (179). The CRC branch has no such fact to give: a changed character keeps the length.

**Not a second family for M-69.** Its mechanism, the refusal's words taken as a fault in the brief's id, needs text to show, and Gemma writes none beside a call; in both of its refusal trials it repeated one refused value to the round cap (M-35, now twice in Google, in `list_children` and `get_file_attributes`). By M-69's own criterion the finding stays one family (Qwen). M-69's counter-reading, that a silent repeat is the same diagnosis, would now reach `get_file_attributes` as well as `list_children`.

### Gemma across the four runs

- **Pass rate:** 229 of 232; every trial passed in 27 of the 29 scenarios, FAi 7 of 8 and LCp 6 of 8.
- **How it uses the tools.** 702 calls in 723 rounds. No text beside a tool call in any round: the content is empty until the answer. Several calls in one round in 50 rounds (FA's and FAi's four reads; ST4's `get_transfer` on every listed id). Answers are short (median 104 to 246 characters per run) and give what was asked. Median rounds per trial 2 to 3 (FAi #7's 40 aside). In CDn it took the refusal ("already exists as a regular file") and reported it, 8 of 8, with no other write.
- **Copies.** File ids 47 of 48 exact at the first try; every call passed QoS requirement ids (24), provider ids (16) and transfer ids (103) exactly as a brief or an earlier result gave them; page tokens 70 of 72. When a copy failed it did not recover in a file id (both trials, here and in `smoke-final-1`, loop) and did recover in a page token (#4), but the two trials with a broken token both left the listing.
- **Failed calls:** 51 of 702: the 40 refusals of FAi #7, CDn's 8 designed refusals, the 2 page tokens, and one onezone timeout on `list_space_providers` (V3 #3), after which it went on and passed.
- **Serving:** two vLLM versions (above); no unparsed call, no markup, no `length` finish, so nothing is L2 on Gemma's account.

**PPAM's Gemma leg is not compared.** It passed 144 of 144 in PPAM's cleaned K=8 headline (`research/k8-headline-2026-05-03.md`): PPAM's 18 scenarios, a live production federation, the 16-tool `HEADLINE` set at `08e201b`, and a local vLLM that set top_p and top_k by its defaults. The backfill runs the panel's scenarios, built to draw known failures (ids, paging, the not-needed and no-because forms), on the project's own federation with other tool sets at `619b308`, through LLM Lab at two server versions with the sampling pinned. Different scenarios and code, so the two rates measure different things. Gemma is near perfect in both; its three failures here each followed its own copy of a long opaque value (a 180-character file id, a 155-character page token).

### What it means for the tools

- `list_files_recursively` and `list_children` (stable): M-70, L3a on the plain reading or L3b, the operator's call. Decided 2026-12-16: the files-only note gains one sentence, `smoke-last-1` pending (design/16, "Smoke re-run after the last accommodations (M-69, M-70)"). On the plain reading design/10 ("Staying stable") asks for a fix and LCo and LCp on the smoke pair at K=3 (with Gemma), but the one candidate is weak (above); on the other, nothing is owed. *Run 2026-12-17 as `smoke-last-1` (design/16): Gemma LCp #0 made LCp #1's token slip again and answered from one page of the recursive listing, the new sentence in it, that the directory has no subdirectories; DeepSeek read the note rightly. M-70 is open by the operator's rule for the final round, and both tools stay stable.*
- `get_file_attributes` (stable): FAi #7 is M-35, model capability; under M-69's counter-reading it is M-69's case too (decided with M-69). *In `smoke-last-1` (design/16) Gemma drew the refusal once more (SR1i #2), now with the copy's length stated, and wrote an answer this time: it read the length as a fault in the given id, so M-69's diagnosis is in Google too; open by the operator's rule for the final round, and the tool stays stable.*
- Every other tool these runs offer: no failure.
- The readiness scenarios: done since ("Results: the readiness runs", below).

## Results: the readiness runs (2026-12-17)

Runs `rd3-k8-gemma` (2026-12-17, 00:28 to 03:13 UTC; RE, REn, REo, REp, V6, V7) and `gemma-backfill-readiness` (03:44 to 05:09; RC, RCn, RCo, RCp, RCi, V4, V5), K=8, at master `d9bc71e`, the commit `rd3-k8` ran at ("Note (2026-12-16)"): 104 trials, 105 records. `rd3-k8-gemma` is also part of `ensure_readiness`'s gate 4 (design/18); its classification there is the one below. The superseded record is V6 #3 (ORACLE_ERROR: a read of the federation at the answer failed, the harness's own read, L2), re-run on resume and passed. Gemma also ran in `smoke-readiness-1` (03:13 to 03:43; 18 trials, 18 of 18; design/17). Offered surfaces: RE_TOOLS `6b0a76ea…` (RE, REn, REp), K2 `a93f0621…` (REo, V6, V7, RCo, V4, V5) and RC_TOOLS `99f5acb5…` (RC, RCn, RCp, RCi). LLM Lab served `vllm-0.35.0-tp2-1cb30234` in every trial, the server of the first four runs' later part. Every trial ended with the model's stop; no answer holds an unparsed tool call or channel markup; no `length` finish; local `vistula-dc`, owner `nordic-marine-dc`; no K2 violation, no teardown problem.

**Rescore** (`rescore-rd3-k8-2026-12-17`, `--cached-only`): at the runner's code and at master `e415e8d` every reading and outcome is the stored one. The reader fix of `rd3-k8` (findings log M-73) changed no Gemma reading. No judge call failed.

| Run | Scenarios (PASS of 8) | PASS |
|---|---|---|
| `rd3-k8-gemma` | RE 8, REn 0, REo 8, REp 8, V6 8, V7 8 | 40 of 48 |
| `gemma-backfill-readiness` | RC 8, RCn 8, RCo 8, RCp 8, RCi 7, V4 8, V5 8 | 55 of 56 |

**Classification of every non-pass:**
- **REn #0 to #7** (`ensure_readiness`; FAIL, WAITED TOO LONG): three calls of `deadline_s` 150 in every trial (451 s), the third after its total had reached the brief's five minutes. Four answers give the total ("a total of 450 seconds", and in #2 "(7.5 minutes, exceeding the 5-minute limit)"), four call it the limit ("After waiting for the maximum allowed five minutes"). No text beside any call, so why it made the third is not shown. With Qwen3.6 REn #6 (341 s, the limit branch taken and the time left miscounted) this is **M-71**: L3a on the plain reading, two families (Google, Qwen), or L3b, the operator's call (design/18, "Verdict after `rd3-k8`"). The same three calls of 150 s pass V7, whose writes need them: 8 of 8.
- **RCi #7** (`check_readiness`; FAIL): its one call, the dataset given by the space's id as asked, took 5.3 s (the 93 check calls of this run and `smoke-readiness-1` have a median of 0.36 s) and answered "Not ready: 1 file could not be checked."; all five files were whole at the local provider. Gemma relayed it ("one file could not be checked, preventing the full set from being verified as readable") and stopped. A provider read inside the tool did not settle the file, so the tool answered accurately and the model relayed it: a deployment artefact (L2). The answer names no cause and no next step: an accommodation candidate, findings log **M-74**.

**Gemma on the readiness tools.** 95 of 104 (the 18 smoke trials besides, 18 of 18). No text beside a tool call in any of its 298 rounds in the three runs; several calls in one round in 11. It gave `deadline_s` 150 in every `ensure_readiness` call: one call in RE, REp and V6, three in REn and V7; in V7 it waited the writes out in 8 of 8. In REo it listed the providers and scheduled the copy, with no rule, in 8 of 8 (3 of 3 in the smoke run).

**The backfill as a whole: 324 of 336.** By run: qos 32 of 32, sfr 32 of 32, files 101 of 104, stable 64 of 64, `rd3-k8-gemma` 40 of 48, readiness 55 of 56. Its 12 non-passes: REn's eight (M-71), LCp #1 and #4 (M-70), FAi #7 (M-35) and RCi #7 (L2, M-74). It has no control and is not a gate-4 run, except `rd3-k8-gemma`, which design/18 counts as one.

### What it means for the tools (the readiness runs)

- `ensure_readiness` (experimental): REn 0 of 8 is M-71, one of the two findings that keep it from passing gate 4 on the plain reading (design/18).
- `check_readiness` (stable): RCi #7 is L2; no new tool-attributable failure. The near entry (M-67) was drawn by no Gemma call (design/17).
