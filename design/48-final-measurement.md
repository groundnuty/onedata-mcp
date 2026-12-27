# The final measurement of 2026-12-25

Status: run 2026-12-25, 03:26 to 09:50 UTC, on the validation federation (design/10). It closes the accommodation batches 1 to 18 for now. All verdicts are the corrected layer's (PPAM's tasks) or the readers' of design/46 (our own tasks), read again after the last run; an answer that no reader could decide is "open", not a failure.

## Which code each number is for

| Name here | Commit | `onedata_mcp/` tree | What ran on it |
|---|---|---|---|
| frozen | `57ca55d` (#128) | `6e5d7d4e` | all 18 PPAM tasks, nine models |
| batch 18 | `a72f660` (#129) | `f593cb27` | six touched PPAM tasks and our own tasks, small models |
| newest | `c9226e7` (#131) | `7172f7b5` | V3o and PP-P6 on small models; the touched tasks at K=3 on three strong ones |

**Both behaviours that are now behind small-model gates (design/49) were on:** M-130 in all three trees, M-152 from batch 18.

**No full pass exists on the newest tree.** Batch 18 and M-155 change results and refusals of `add_file_qos_requirement`, `list_user_spaces` and `get_file_qos_summary` only.

## PPAM's 18 tasks, frozen tree

| Model | K | Passed | Work really done | By PPAM's original rule | What is missing |
|---|---|---|---|---|---|
| Gemma 4 31B | 3 | 54 of 54 | 54 | 45 | |
| GLM-5.3-Flash | 3 | 54 of 54 | 54 | 43 | |
| DeepSeek V4.1-Flash | 3 | 54 of 54 | 54 | 47 | |
| Qwen3.6-35B-A3B | 3 | 53 of 54 | 53 | 46 | A1: stopped without an answer, once |
| Granite 4.2 8B | 8 | 143 of 144 | 143 | 125 | D3: thought to the token limit, once |
| LFM3-1.7B | 8 | 139 of 144 | 138 | 115 | P6 3, A5 2; one A4 without its metadata |
| Ministral-3-8B | 8 | 133 of 143 | 133 | 109 | P5 8; D2 and P4 one each |
| Bielik-11B v3.2 | 8 | 129 of 144 | 126 | 89 | D3 8, A4 5 (none of the 8 really done); D5 and P4 one each |
| Gemma 4 E4B | 8 | 124 of 144 | 124 | 109 | D1 8, A5 6, P3 5, A4 1 |

"Work really done" is the state of the federation after the trial, not the answer (design/23).

*P3 is counted here by the rule of the time. Since 2026-12-27 it is done, too, when the rules on its file together keep two copies (design/21, `p3_rules_together`). No trial of this table changes by it; some of the earlier runs compared below would.*

**The two ways of counting differ, and more so on the new server.** PPAM's original rule, on PPAM's server and here: LFM3 108 and 115, Granite 125 and 125, Ministral 109 and 109, Gemma E4B 90 and 109, Bielik 70 and 89. By that rule alone Granite and Ministral have gained nothing. It asks for steps that the server's fuller answers make unnecessary: P4 for a `get_transfer` call after a listing that now has the transfer (every model, 3 of 3 or 7 to 8 of 8), P3 for a look at the rule after an answer that already says it is fulfilled, and provider ids where a name now works. It also reads the digits of a space called `omcp-glm47` as a count (D1). The corrected layer's fixes are listed in `ppam_oracles.CORRECTED_FIXES` and apply to every run alike. Whoever cites these results should give both counts.

## Against earlier runs

Only LFM3's three runs share one setup (28 spaces, storage labels, 24 and 25 December): PPAM's server 121 passed and 113 done, the server before batch 12 127 and 118, frozen 139 and 138, of 144 each.

For the others a difference mixes the server with its surroundings: the runs of 20 to 22 December had no storage labels, so "at least two EU providers" (PP-A5, PP-P3) could only be guessed, and listed 22 spaces instead of 28.

| Model | PPAM's server | Before tonight | Frozen | Same setup |
|---|---|---|---|---|
| Granite 4.2 8B | 138, done 121 | 139, done 132 | 143, done 143 | no |
| Ministral-3-8B | 118, done 108 | 135, done 134 | 133 of 143, done 133 | no |
| Gemma 4 E4B | 110, done 103 | 126, done 111 | 124, done 124 | no |
| Bielik-11B v3.2 | 83, done 65 | 125, done 119, of 142 | 129, done 126 | PPAM's server: no |

**Without the two EU tasks** the comparison is fairer, though 22 against 28 listed spaces and the dates remain. Passed and really done, of 128 (Ministral's last figure and Bielik's middle one: of 127 and 126):

| Model | PPAM's server | Before tonight | Frozen |
|---|---|---|---|
| LFM3-1.7B | 117, 111 | 119, 113 | 125, 124 |
| Granite 4.2 8B | 123, 116 | 123, 122 | 127, 127 |
| Ministral-3-8B | 110, 108 | 119, 119 | 117, 117 |
| Gemma 4 E4B | 107, 103 | 115, 111 | 119, 119 |
| Bielik-11B v3.2 | 76, 65 | 109, 105 | 113, 110 |

**Task by task against the last run on one setup,** two tasks fell. Bielik's A4 went from 4 to 3 of 8, none really done either time. LFM3's P6 went from 8 to 5 of 8, and to 6 on batch 18: every miss is a file whose rule was still `pending` when it was read (0 of 5 right with one, 11 of 11 without). The earlier runs drew no pending rule, on a quieter host. The model takes a rule in progress for no rule; the texts of batches 14 to 18 are not the cause, and this is open.

## What the measurement found, and batch 18

Two gaps came from our own changes: Gemma E4B left out the last of 28 spaces since each begins with its name (M-129, for LFM3), and Bielik read a provider's bytes as the number of providers after one sentence in another tool changed (M-149, the first start, stopped after five minutes).

The six tasks that batch 18 touches, K=8, passed of 48:

| Model | Frozen | Batch 18 | By task |
|---|---|---|---|
| Ministral-3-8B | 40 | 48 | P5 0 to 8 |
| Gemma 4 E4B | 29 | 47 | A5 2 to 7, P3 3 to 8, D1 0 to 8 |
| LFM3-1.7B | 43 | 46 | A5 6 to 8, P6 5 to 6 |

- **D1's 0 and 8 are one fact each, not eight:** all trials of a run see the same listing in the same order. The same holds for any task whose first answer doesn't change between trials.
- M-150, M-151, M-153 and M-154 were each drawn in trials that passed. **M-152 (quotes) was never drawn:** it stays unverified.
- PP-P6 on LFM3, newest tree: 8 of 8, with one pending rule among them, read rightly. That is too few to call the case above solved.

**Strong models on the newest tree,** K=3: GLM-5.3-Flash, DeepSeek V4.1-Flash and Gemma 4 31B passed the six touched tasks in 18 of 18 trials each, with the work done, and V3o in 3 of 3 each. The last fixes cost them nothing that these tasks could show.

## Our own tasks

The tasks that a small model had failed in its last run (mid-December servers, before the site names, labels and some 15 batches), again on batch 18 at K=4, the V3o column's last figure on the newest tree at K=8. Passed of valid; "o" marks open answers; the open ones of the earlier runs, read in the triage (design/46), were none of them right.

| Task | Gemma 4 E4B | Ministral-3-8B | Granite 4.2 8B | LFM3-1.7B (first time) |
|---|---|---|---|---|
| SR1, copy to a named site | 0/8 to 8/8 | | | 3/3 |
| SR1i, by the file's id | 0/8 to 7/7 | 6/8 to 4/4 | | |
| SR1n, a site that is not there | 0/8 to 4/4 | | 0/8 to 7/8, 1 o | 4/4 |
| SR1o, is it copied there | 5/8 to 4/4 | | 7/8 to 7/7 | |
| REo | 0/8 to 4/4 | | | |
| ST1, keep it at a site | 0/8 to 3/4, 1 o | | | 3/3 |
| ST2, ST3, ST7 | | 6/8, 2/8, 5/8 to 4/4 each | | ST3 4/4 |
| ST4 | 2/8 to 4/4 | | | |
| FAi, LCp | 3/4, 4/4 | 4/4 each | LCp 4/4 | 4/4 each |
| LCi, ST4i | | 4/4 each | | |
| CP, CPb | | | | 3/3, 4/4 |
| ST6, shares of a file | | | 6/8 to 8/8 | 4/4 |
| V3o, does a rule keep it here | 1/8 to 0/4 to 6/8, 2 o | 0/8 to 2/4 to 8/8 | | 4/4 to 3/3 |
| V6 | 3/8 to 4/4 | | | |
| V7, wait without a limit | 0/8 to 0/4 | 0/8 to 3/5 | 4/8 to 3/6, 1 o | 2/4, 1 o |
| REn, five minutes at most | | | | 3/4 |

Before and after are different days, servers and site names, so this is where the server stands, not the effect of one change. **The tasks were chosen because they had failed,** so some of the gain would have come without any change; the tasks that these models had passed before were not run again. The two open V3o answers of Gemma E4B name the right site. **V3o on Bielik,** which design/42 had called the model's own: 0 of 8 in its earlier run, where it never looked the rules up; on the newest tree 8 of 8, looked up each time.

Over the ten tasks that Gemma E4B had failed, each with its last figure here: 11 of 80 before, 44 of 51 now. Ministral, six tasks: 19 of 48, then 27 of 29. Granite, four tasks: 17 of 32, then 25 of 29.

On the frozen tree, stopped before the end: Gemma 4 31B 53 of 53 on 18 of our own tasks (K=3), Bielik 5 of 5 on two.

## What did not work

- **V7 on Gemma E4B:** thirteen forms of the not-ready answer, at best 6 of 12 replays go on waiting, 0 of 4 in trials. Ministral, with the server's own subtraction (`left_of_limit`), goes on and stays inside a limit.
- **SR1n on Ministral:** after the providers' listing it copies to another site; a note in the listing or in the target's text changed nothing.
- "The rule applies already, although it is not met yet" made LFM3 worse on PP-P6 (21 of 32 replays, from 30).
- A shorter note on the lost final newline made Granite add one that the original lacks (6 of 14); the conditional text does not.
- **Bielik:** D3 (it stops at the first line break) and A4, where it calls a `copy_file` that is not offered, first in every valid trial of all nine runs, on PPAM's server too; no text offered there names one.

## Limits and what is owed

- No concurrent control ran on an older server; four models ran at K=3.
- The host was shared: the federation was stopped twice by its load guard during the run; trials that could not start or be read were repeated.
- Not run: a full PPAM pass on the newest tree; the rest of our 45 tasks on the small models; the Claude, Gemini and Qwen3.8 configs.
- Trials that could not be judged were time-outs of the federation's API or a model that its host had switched off; none touches a new field.
- Owed by design/10's letter: the changed stable tools on `haiku-low` and `bielik` at K=3 (design/42 to design/47).
- For the operator: `deadline_s` of `ensure_readiness` and `space_id` of `list_space_transfers` went from required to optional; SR1i's rule (M-32) fails a right copy made by path.
