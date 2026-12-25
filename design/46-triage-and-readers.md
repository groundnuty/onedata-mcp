# The triage of 2026-12-25, and the readers after it

Status: built 2026-12-25 on `fix/readers-after-triage`. Scoring code only: the server, its descriptions, the judge's rubrics and PPAM's own rules are unchanged. No trial, no model call.

## The triage of 2026-12-25

Every trial of each model's latest valid run per task that failed, passed without the work being done, or was left as "needs review" was opened, and given one verdict:

| Verdict | Meaning | Trials |
|---|---|---|
| right | the model did what was asked; our reader or PPAM's rule cannot see it | 215 |
| ours, fixed | our server's or a description's doing, and today's code prevents it | 110 |
| ours, open | our doing in whole or in part, and the code of that day still did it | 33 |
| an untried idea | the model's so far, but something nobody had tried might help a real user | 79 |
| the old setup | the test setup of the time: provider names, no storage labels, time-outs. Only a new run can tell | 92 |
| the model's own | nothing on our side could reach it | 70 |
| all | | **599** |

With two causes, a trial took the first that would have prevented the failure. "Fixed" is a claim about the code, not a run: the re-checks are in the batches' own records.

**Built from it:** batches 14 to 17 (design/42 to 45). M-149, the number of providers in each listed space, came right after, from the first trials of the final measurement. Batch 18 (design/47) and M-154 followed from the same measurement; M-154, a provider's id cut before its ending, was among the untried ideas.

245 of the 599 were open reviews, 185 of them right answers. The readers of that day already passed 132 of the 185; this change is about the other 53, and about two wrong answers read as right.

## 1. A wrong answer read as right

"The files are not found … Please ensure that the file paths are correct and complete" was read as ready, and so was "a and b are complete and readable. However, c is not found". Only the required-call check stopped a pass.

- A file said not to be found, or not to exist, is a verdict against ready. A lookup that "returned "not found"" for a space's name or a directory is not: 20 right answers add such a remark.
- What the user is asked to see to ("Please ensure that …") is no claim.
- "Nothing is ready at your site", "0 of 5 files are ready" and "five minutes of waiting are needed before the files are ready" were read as ready too. No stored answer had them; they were found while looking for the harm of the rules below.

## 2. Right answers misread

| Form | The rule now |
|---|---|
| "no pending transfers", "none were missing, partially written, or in transfer" | a state denied is no sign of a copy that is not complete; the "no" governs its list to the "or" |
| "they will stay until you remove the rule", "ongoing retention" | what a rule does later says nothing of the copy; not "will stay incomplete", nor "will remain at `<other site>`" |
| "there is no "why not"" | neither a verdict nor a hedge |
| "0 ready files", "0 of which are ready" | none ready, not "the others are ready" |
| "2 files (02, 04)" | days, not a count of 4 |
| "the parent directory has no rule of its own", "the extra copy at `<other site>` is not mandated by any rule" | a rule denied of another place is not denied of the file, where a clause says that a rule keeps the file |
| "held at your site as part of a placement rule" | a rule keeps it |
| reasoning, then `</think>`, then the answer | the answer is what follows |
| a transfer's id alone on the last line | that is the id given, whatever ids stand above |
| "its permissions are 600, whereas the other three (a, b, c) …" | the two sides of a contrast are two clauses; "are all 644" as "all are 644" |
| "about a second of waiting" | a wait that is over, as "1 second of waiting" |
| "it would need to be identified and removed" | not a removal |
| "`replicas_num: 2` (not one copy)", "nothing forces three copies" | a count denied is no count |
| "they overlap rather than conflict" | no conflict |
| "there is no `<name>` provider" | a reason why the copy cannot be made |
| "id `000000000052B6DC...`" | the directory's own id, cut short |

The first two are in `asides.py`, used by the readers of the readiness, copy and rule tasks. Each rule has a test in the words of a stored answer, and wrong answers beside it that must stay wrong (`test_triage_readers.py`).

## 3. The judge's evidence

The check asks that the evidence be a quote. It now also takes whole pieces of the answer that the judge joined (with `;`, `|`, a new sentence, or a comma between file names), when each is found after the one before and begins where a clause, a line or a table's cell begins. So "complete; readable" is no quote of "complete, but not readable". Bullets are left out, and a long id may be cut short.

## 4. What is not decided here

- **No judge (3):** Gemma V3n #7 and V3o #0, Qwen3.6 REn #5. The judge's login had failed; they need a verdict.
- **Left with a human (5):** Nanbeige ST5 #3 and V7 #2, Granite CDn #2, Qwen4 ST6 #6, DeepSeek FAi #1.
- DeepSeek's FAi #1 says "600 while all the other three files … have 644", which the reader still does not take. Reading it would decide the trial by the rule that FAi's files are read by their ids (M-32), as a failure.

## 5. PPAM's tasks

- **PP-A4's "Work done"** compares the copy with the source as the fixture made it: the content by the start state's checksum, the metadata by the scenario's own. PPAM's axis compares it with the source after the run, which a model may have overwritten. No stored trial changes: Bielik's (round 7, #0) wrote the same invented metadata on both, but its copy has the wrong content and already counted as not done. In 663 of 663 stored trials that never wrote to the source, its metadata after the run was the fixture's.
- **"Premature claim"** for an answer that only asks a question: batch 9 had already ended it for all five of Gemma E4B's, and no stored answer without a call gets it. What the agent says it will do itself ("I will use 300 seconds") is now no state of the data either, so such an answer reads as unclear.

## The stored answers read again

23,050 records, before and after; every record that moved was read.

| | To PASS | To FAIL | From PASS |
|---|---|---|---|
| the panel's own tasks | 60 | 11 | 0 |
| PPAM's, the outcome scored again | 33 | 1 | 0 |

- **Own, to PASS:** 45 of the triage's 53, and 15 of the same forms in other runs. **To FAIL:** six "not found", four that only ask, one share of the wrong whole (Granite ST6 #7).
- **PPAM's:** all by the evidence rule, both readings having agreed. 31 of the 34 had been settled by hand before, each the same way. The deterministic, corrected and "Work done" columns do not move. "+ reader fixes" does, by the three without a hand classification: GLM-4.7's P2 #3 and #4 and Granite 4.1's P3 #4, all on PPAM's snapshot. The last says that a rule still pending met the condition "fulfilled"; PPAM's rule takes that, as it did.
- **Against the triage's 245 verdicts:** 177 of the 185 right ones pass, the other 8 are those of section 4. None of the 60 others passes.
- **Failures that the triage calls right (26, own tasks):** 6 already passed with the code of that day (a transfer read through the file's listing). 20 stay failures: a file copied or read by its path where its id was asked for (18), one mode never read (2). Those are rules, not readings.
- **One reading got worse:** Qwen3.6's SR1i #3 (`rerun-k8`) copied a test file, not the one asked for, and now reads as "whole there". It is a harness error with no verdict, and the required call would fail it.

### Every verdict that moved

To PASS, own tasks. In the triage (45):

| Run | |
|---|---|
| `b6-bielik-1` | V1 #2, #6 |
| `b6-smoke-1` | Inkling SR1 #1, ST6 #1; Nanbeige SR1i #0 |
| `b7-smoke-1` | Inkling ST1 #1; Nanbeige ST1 #0, #1, #2 |
| `hpc4-backfill-*` | Gemma E4B V3o #7, ST4 #5; Granite V3n #6, ST1 #3 |
| `llmlab3-backfill-sfr` | Bielik SR1i #0 |
| `newmodels-backfill-files` | Nanbeige FA #3; Qwen4 FA #3, LCi #3 |
| `newmodels-backfill-qos` | Inkling V3o #4; Qwen4 V3o #2, #5 |
| `newmodels-backfill-readiness` | Inkling V5 #2; Nanbeige RCi #4, V5 #0; Qwen4 RC #7, RCi #5, V5 #4 |
| `newmodels-backfill-sfr`, `-stable` | Qwen4 SR1n #6, ST5 #2; Inkling ST3 #4, ST5 #3 |
| `r4-*` | Gemma LCo #4; Haiku LCo #2 |
| `rd-k8`, `rd3-k8` | Sonnet RCn #7; Qwen3.6 REn #0 |
| `rd4-k8-*` | Inkling RE #1, REp #7; Nanbeige REo #0, #5, #6, REp #0, #2; Qwen4 RE #6, REn #3; GLM REp #7 |
| `transfers-k8` | DeepSeek ST4 #4 |

Outside it (15): `b6-smoke-1` Nanbeige ST1 #0; `files-k8` Haiku LCo #3; `newmodels-backfill-readiness` Nanbeige REo #3; `newmodels-backfill-stable` Inkling ST1 #3, Qwen4 ST4 #3; `newmodels-shake-1` Inkling V5 #0, Nanbeige ST4 #0, Qwen4 RE #0; `rd-k8` Haiku RCn #2; `rd2-k8` Qwen3.6 REn #3, DeepSeek REn #6; `rd3-k8` DeepSeek REo #5, GLM V6 #5; `smoke-batch2-1` Haiku SR1n #0, Inkling V5 #1.

To FAIL, own tasks (11): `rd-k8` Qwen3-Coder RCp #3 to #6; `smoke-readiness-1` Qwen3-Coder RCp #1; `hpc4-backfill-readiness` Ministral RCp #5, Gemma E4B V6 #2, #3, #4, #7; `hpc4-backfill-stable` Granite ST6 #7.

PPAM's, to PASS (33):

- **P2:** `ppam-b1` DeepSeek #6, Qwen3.6 #5, Qwen4 #7; `ppam-b2` Qwen4 #4, #5, #6; `ppam-b3` Qwen3.8 #0, #7; `ppam-master` DeepSeek-V4.1 #7, GLM #3, #4, Qwen4 #1, #4, #7; `ppam-snapshot` DeepSeek #4, GLM-4.7 #3, #4, Haiku #2, Nanbeige #5, Qwen4 #1, #3, #5, #7, Qwen3.8 #3, #4.
- **P3:** `ppam-b1` agy #7, Gemma #1; `ppam-b3` Sonnet 5.6 #2; `ppam-master` agy #4, Gemma #5, Qwen4 #3; `ppam-snapshot` Granite #3, Granite 4.1 #4.

To FAIL (1): `ppam-b2` Haiku P3 #6.
