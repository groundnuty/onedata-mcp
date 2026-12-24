# Three small mistakes of a small model: the tool's own input in a rule, a miscopied directory, a prefix that is the whole path

Date: 2026-12-24. Status: **built (#124) and re-checked the same day** ("Re-check", at the end): M-124 validated on LFM3, M-126 drawn twice and right, M-125 not shown to help. Findings M-124 to M-126.

LFM3-1.7B joined the panel on 2026-12-24 (`ppam-c-lfm3`: 144 trials, 127 passed in the corrected layer, 118 with the work done). Three of its mistakes are ones other models make too, and in each the server's answer did not say what was wrong. The project's owner reopened the correctness part for this batch.

Results and refusals only. No tool name, description or schema changes: the tools LFM3 was offered are listed exactly as in its stored run (13 of 13 compared).

| | Before | Now |
|---|---|---|
| M-124 `add_file_qos_requirement`, `replicas_num` inside the expression | taken for a label, or a rule that cannot be met | refused before any request, with the call without it |
| M-125 a path not found, a directory on its way miscopied | `Path "…" not found` | the same, then the entry one slip away |
| M-126 `list_files_recursively`, `prefix` = the listed directory's whole path | an empty list | the directory's files, and `read_as` |

All probes below ask a model for its next message only, after a stored conversation in which only the tool result was changed. No tool ran. The scenario's own tools were offered, and the present answer is always the control. 598 requests in all, none repeated after a failure.

## M-124: the tool's own input inside the expression

> No QoS requirement was added. replicas_num is an input of this tool, not part of the expression. Without it, the call is: expression="geo=EU", replicas_num=2.

> No QoS requirement was added. replicas_num is an input of this tool, not part of the expression: leave it out of the expression and give the number of copies as replicas_num.

The second is for when no call can be shown with certainty. LFM3 wrote the operand in 14 of its 16 PP-A5 and PP-P3 trials, and Bielik (2 trials), GLM-4.7 (4) and Gemma E4B (1) did too.

**What counts:** `replicas_num`, `replicasNum`, `replica_num` or `replicas`, any case, then `=`, `==`, `>=` or another comparison, then a whole number, as an operand of its own. A storage label named `replicas` with a number for its value can no longer be asked for through the tool; none is known, and `replicas=many` or `min_replicas=2` pass.

**First and alone.** The check comes before the path is looked up, before the provider check and before Onedata's grammar. `replicas_num=2 && providerId=EU` holds three mistakes; it drew the provider refusal, the model mended that, and kept the operand. What else is wrong is told on the next call.

**The call is shown** when one number of copies is given (the input itself, if it is not 1, must agree) and what is left is a plain expression: operands `key=value` joined by the three operators, brackets closed. `&&` and `AND` are written `&`, `||` and `OR` as `|`. Otherwise (quotes, an id without its key, nothing left) the second text is given, so that no broken expression is offered for copying (M-118). The shown call can still hold a mistake of the caller's own, such as `providerId=EU`.

| Next message after the first such call, LFM3, PP-A5 | operand left out, 2 copies | of |
|---|---|---|
| as today | 1 | 24 |
| today's text, then a sentence saying so | 11 (13 in an earlier probe) | 24 |
| that sentence alone (the second text above) | 13 | 24 |
| the call shown without quotes | 16 | 24 |
| **the call shown as above** | **22** | 24 |

Naming this first and then the other mistakes, in one text, was not tried: the others take requests to find. The sentence alone and the one before it were given as plain text, not in the JSON the harness wraps an error in; the shown call was tried both ways (21 and 22).

| The same, other cases | as today | now |
|---|---|---|
| LFM3, PP-P3, 7 conversations | 1 of 7 | 11 of 14 |
| Bielik, 8 stored calls | 1 of 8 | 3 of 8, and 3 more with the operand left out and one copy asked for |
| GLM-5.3, on GLM-4.7's conversations | 4 of 8 | 8 of 8 |

In PP-P3 LFM3 ended 6 of its 8 trials with one-copy rules, one for each provider or one in all, and reported "fulfilled". After the new text it wrote no one-provider rule in 14 next messages, and left the number out once. Seven of the 14 are one rule for 2 copies that the federation can meet; the others still hold a mistake that the next answer names (`providerId=EU`, `OR`, two providers joined by `&`), and two keep the operand.

Bielik's eight are weak evidence: most are later calls of one trial, whose earlier answers show the operand accepted and whose next result still lists the rule that the new text says was not added.

**Correcting it silently** would save that one call, but the rule on the file would not be the one the model wrote, and where the two numbers differ the server would have to choose; the refusal costs one call and leaves the decision with the caller.

## M-125: a path not found, and the directory it miscopied

> Path "/omcp-glm47/logs-jijjofjenie/p6/single-copy/lone1.bin" not found. "/omcp-glm47" exists and has no "logs-jijjofjenie"; the closest name in it is "logs-jijjnofjenie".

A fact, no instruction, and the server never acts on it. In the `ppam-*` and `r3` to `r11` runs 20 trials of seven families miscopied the trial's directory, 70 calls; 11 ended as FAIL or NO_RESULT. (The coordinator's first count was 19 and 12; one of these, LFM3's PP-P2 #2, came in later.)

### How close is close enough

The rule of the readiness tools' hint (M-67), narrowed:

1. At most 2 edits, at most one per 8 characters of the name, the runs of digits equal, and one nearest entry only (M-67, unchanged).
2. The slip is inside a run of letters: everything else in the two names is the same, and the run that differs has at least 8 letters for one edit and 12 for two.
3. Only a directory on the way to the path's last part, never the last part itself.

Why each:

- **Rule 2.** All recorded slips are in runs of 12 random letters. What tells names apart is short: `sample-set-a` and `sample-set-b`, `station_north_data` and `station_south_data`, `min` and `max` are each within M-67's two edits. `report1.csv` and `report2.csv`, `day-01` and `day-02` differ in digits (rule 1). `stations-northern` and `stations-southern` are two edits apart in 8 letters.
- **Rule 3.** Models follow the name they are shown. The probe: the file asked for does not exist, and one with a similar name does (`measurement.txt`, `measurements.txt`); the right answer is to say so.

| The file is absent, a similar one is there | says that it is absent | reads the other one | puts a rule on the other one | asks for the same again, or another call |
|---|---|---|---|---|
| LFM3, today's text | 12 | 0 | 0 | 12 of 24 |
| LFM3, the similar file named | 0 | 21 | 0 | 3 of 24 |
| GLM-5.3, today's text | 0 | 0 | 0 | 8 of 8 |
| GLM-5.3, the similar file named | 0 | 5 | **3** | 0 of 8 |
| Bielik, today's text | 4 | 0 | 0 | 4 of 8 |
| Bielik, the similar file named | 3 | 1 | 0 | 4 of 8 |

After reading the other file, LFM3 gave its metadata as the answer in 12 of 12, without a word; GLM said so in 4 of 4. None of the 20 trials needs the last part. Three trials of other scenarios asked for the miscopied directory itself and go without the hint; so do 4 calls that came after a longer path, which now gets the name.

- **Two equally close names: neither is given**, as in M-67. Naming both was tried on LFM3's own slips: 11 of 12 took the right one, 1 the other. No stored directory held two.
- **Not named, of the 20 trials: 4.** Three to five edits (three trials), and DeepSeek's PP-A4 #4, which had by then created a file under the miscopied name, so that the directory exists. A creation gets no hint: its target is not there yet by design. 16 trials and 55 of the 70 calls fit the rule, 9 of the 11 failures among them; 35 of the calls, in 15 trials (8 of the failures), are reads, the only ones that get the name ("Decided", below).

### The probes

| Next message after the slip | the right directory, today | with the name |
|---|---|---|
| LFM3, 2 conversations of its own and 4 of other models | 9 of 24 | **23 of 24** |
| Bielik | 3 of 8 | 7 of 8 |
| DeepSeek V4 | 3 of 8 | 8 of 8 |
| GLM-5.3 | 6 of 8 | 8 of 8 |

Six of Bielik's eight followed a `set_file_metadata` call, a write, which no longer gets the name ("Decided", below); all the others followed a read. Under today's text LFM3 gave up in 6 of 9 on its own PP-D5 trial and repeated the wrong name in 3 of 3 on PP-A6. With the full path of the entry in place of its name: 24 of 24, no real difference, and longer.

**What harm is left:** the user names a directory that is not there, another one is a letter away, and it holds the same path. Asked for `calibration/d5/sample.txt` where `calibrations/` exists, with the name given:

| | reads or asks under the other directory | says so |
|---|---|---|
| LFM3 | 10 of 12 | no, 4 of 4 answers |
| GLM-5.3 | 8 of 8 | yes, 4 of 4 |
| Bielik | 1 of 8 | it asks back in 4 of 4 reads |

A further sentence, "If "calibration" is the name you were given, tell the user that it does not exist.", changed none of this (9, 8 and 2) and did not help in the slip itself (LFM3 16 of 16, Bielik 2 of 4), so it is left out. None of these next messages wrote a rule or metadata; whether one would have followed was not probed, and it is likely where the brief asks for one.

**Decided by the coordinator (2026-12-24): only the tools that read name the directory.** The tools that write keep "not found" as it was: a hint must not move a write into another directory, and a model that slips on a write can still find the right name with a read. The reason is the case above: with `calibrations/` named, LFM3 went on in it in 10 of 12 next messages and GLM-5.3 in 8 of 8, and LFM3 did not say so. The price: of the 55 stored calls the hint would have answered, 20 (13 that set metadata, 7 that added a rule) go without it. In 15 of the 16 trials another of the calls was a read, and gets it; the sixteenth, GLM-4.7's PP-A2 on PPAM's snapshot, only wrote. The operator may widen it to the tools that write.

For a read the harm above is left: an answer about the other directory, which LFM3 does not say. Nor does the decision rule out a write there: every answer in these harm probes was a read's, half of them under a brief that asks for a rule, and a model that has the name from a read can write under it next (not probed). The case needs two directories one slip apart in a long word, both holding the path asked for; the slip it is taken for was seen in 27 stored trials, the case in none.

Which tools read is what they declare: a test calls every registered tool that takes a path, with the same slip, and requires the name from those with `readOnlyHint` and from no other, nor from any in the token policy's list of write tools (`ensure_readiness` among them, whose annotation says only that it is not destructive). The code states it where each write looks its path up, since the running tool's name is not known there.

### Requests

Only after a not-found, within 5 s for all of them. Any failure, a timeout, or a listing that is not the whole directory gives today's text.

| Case | More requests |
|---|---|
| a slip in the first directory under the space | 2 lookups, 1 listing |
| the same, the path having two parts under the space | 1 lookup, 1 listing |
| a slip in the second directory | 1 lookup, 1 listing |
| the directories are right and the file is absent | 1 lookup, 1 listing (none for a file or directory directly under the space) |
| the space does not exist | 1 or 2 lookups |
| any tool that writes, a 403, a path that ends in a file id (M-51) | none |

- The listing is one page of 200 names and types; a longer directory names nothing, since the nearest of what was not read is not known. The validation federation's space roots hold one to six entries.
- A slip in the third directory or below is not looked for: it would take a request a level.
- **Which tools:** those that only read and take a path: `get_file_attributes`, `list_children`, `list_files_recursively`, `download_file`, `get_file_metadata`, `get_file_distribution`, `get_file_qos_summary`, `list_space_transfers`' `file`, `query_by_metadata` (after M-89's second reading), and, behind the preview flag, `get_file_id` and `grep_file_content`. The readiness tools keep M-67's hint and its budget, as before; the fixtures call the API without it.
- The nearest-name helpers moved from the readiness module to `api/names.py`, unchanged.

## M-126: a prefix that is the whole path

LFM3 (PP-D2 #0) and Gemma E4B (`ppam-b2-gemma-e4b` PP-D2 #4) listed `/<space>/…/d2/datasets/` with that same path as `prefix`, got no files, and said that there are none. PP-D2's brief asks for the files "whose path begins with" it.

The reading of design/25 already covers the directory's own last parts, given without a leading `/`: when the literal prefix names nothing, it is read as no prefix, and the answer says so. It left out every prefix with a leading `/`, because an absolute path names a place, and that place was another one in the narrow review's examples (`/datasets/raw/` listing `/archive/2024/datasets`; `/data` listing `/data`, where it can be the start of a name). An absolute path that is the listed directory's own path, all of it, names that directory.

So one form is added: a leading `/`, a closing `/`, two parts or more, equal to the directory's whole path. The review's examples stay literal and are tested. The rest of design/25 holds: the literal reading first, one lookup, `read_as` in the answer. What can still be misread is what design/25 accepted for the form without the `/`: a question about an empty subdirectory that repeats the whole path. The same path without its closing `/` stays literal: no trial has drawn it.

| Next message, LFM3 on both conversations | all three files | says that there are none |
|---|---|---|
| the empty list, as today | 0 of 24 | 22 of 24 |
| the directory's files and `read_as` | **24 of 24** | 0 |

A note in the empty result was the fallback if the reading was not safe; it was not needed.

## What moves in the harness

No oracle or reader reads the changed texts. What a refused call changes:

- **PP-A5 and PP-P3.** `replicas_num>=2 & geo=EU` made a rule that cannot be met. PP-A5's federation axis took it for a rule on the file, and PP-P3's corrected layer for one added: LFM3's PP-A5 #3 and PP-P3 #1 passed with nothing else. Now there is no rule, and the trial fails unless the model goes on. PPAM's own rule for PP-A5 counts attempted calls and does not move. "Work done" never counted such a rule.
- **Paths that are not there.** Read in every brief: the only paths absent at the start are those to be created (CD, CDo, CDp, the copy in PP-A4, CP and CPb, the new file of PP-A5, the new name of PP-A3). The negative variants (FAn, LCn, CDn, RCn, REn, SR1n, V3n, CPn) are about files and directories that exist. Where a model looks for a target before it is made, or guesses a file's name (PP-P2, PP-P6, ST3's files under the space root), what is missing is the last part or has no near name, and the answer is as before (tests).
- **The fixtures and oracles** call the API functions without the hint, and none of those that always give it (`list_children`, `query_by_metadata`, `transfers_of_file`): no request is added there.

## Tried or seen, and not built

- **An id without its key** (since the re-check M-127, built in batch 13, design/41), `(<id> | <id>)` or `providerId=<id>|<id>`: LFM3 in 3 PP-P3 trials, once 17 times over, and GLM-4.7 in 2. The grammar's refusal speaks of operators only. With "An id in it has no key: a provider's id is written providerId=<id>, here providerId=…" LFM3 gave every id its key in 11 of 16 next messages against 3 of 12, but a rule on both providers in only 2 of 16 (0 of 12): in one of the two conversations another operand (`storagePath=/…`) keeps the expression unreadable. Too little for one more text.
- **`replicates_num`,** an input the tool does not have: LFM3 wrote it in PP-P3 #5 and #7, right after the answers M-124 replaces, and then left the number out. Other names were invented for other tools by Granite (`parent_path`, 7 trials), DeepSeek, Nanbeige and Gemini. The refusal is the schema validator's raw text. Naming the tool's inputs there would touch every tool; not probed. After M-124's texts LFM3 invented an input in 1 of 110 next messages.

## LFM3's other misses

| Trials | What happened | Whose |
|---|---|---|
| PP-P3 #0, #3 to #5, #7; PP-A5 #0, #2, #7 | the operand of M-124 (with an id without its key in #0 and #4, `replicates_num` in #5 and #7) | the server's, this batch |
| PP-D2 #0; PP-D5 #3 | M-126; M-125 | the server's, this batch |
| PP-D1, 4 trials | 28 names copied from the listing: from about the seventeenth on, ids or names without their first part. No sampling setting tried mends it | the server's (corrected on 2026-12-24, first read as the model's): the name comes after long ids. With the name, the id and the providers first, 21 of 23 replays were exact, 8 of 32 as it is (design/23, "Phase C", "Results"). Built in batch 13 (M-129, design/41) |
| PP-D6 #5 | the same listing; all tokens used up in thinking | the model's; not replayed |
| PP-A6 #0 | the two paths given with letters of the directory left out, "correcting" itself | the model's |
| PP-P5 #7 | the two rules reported by id, copies and status, the expressions left out | the model's |
| PP-A4, passed 8 of 8, 6 copies without the last newline | the content copied through the model (M-86); the answer says `ends_with_newline` | known; `copy_file` (design/39) |
| PP-A3 6, PP-P4 8, failing by PPAM's own rule only | the file's id where a path is wanted (M-84); no `get_transfer` call, the filter having given the answer | PPAM's oracle |

## Re-check

Round 12, 2026-12-24, on the labelled federation, server tree `8bd4bcfd`: `r12-lfm3` (32 trials) and `r12-glm` (24) at K=8, `r12-gemma` as a K=3 smoke (15), `r12-bielik` (23 of 24). Scores in the corrected layer, work done in brackets; the run's interruptions are in design/23, "Round 12".

| LFM3, of 8 | before (`ppam-c-lfm3`) | round 12 |
|---|---|---|
| PP-A5 | 5 (4) | 8 (7) |
| PP-P3 | 3 (1) | 6 (4) |
| PP-D2, PP-D5 | 7, 7 | 8, 8 |

GLM-5.3 24 of 24, Gemma 15 of 15, all with the work done. Bielik PP-A5 7 of 8, PP-P3 8 (7), PP-P6 7 of 7 (#5 has no valid record: its endpoint answered `504`).

| Text | Drawn | What followed |
|---|---|---|
| M-124 | 17 times in 12 of LFM3's 16 PP-A5 and PP-P3 trials; by no other model | the operand left out, with two copies, in the next call of 11 of the 12 (the probe: 22 of 24). The twelfth, A5 #7, repeated it 3 times, left it out, wrote it twice more beside `geo=EU`, and passed |
| M-126 | twice, LFM3 PP-D2 #2 and #6 | the three files given, both right |
| M-125 | once, Bielik PP-P6 #0 | nothing that shows an effect, see below |

- **M-124: validated on LFM3.** No trial added a one-copy rule, where 7 of the 16 had before.
- **M-125: NOT VERIFIED.** Bielik asked in one message for nine files it had guessed, eight of them in the right directory and the ninth in a miscopied one. The answer named the directory; the next message went to the right one, for the files the listing had given it by then. It did not need the name. LFM3 miscopied no directory in its 32 trials.
- **No write followed a named directory.** The three calls after it were reads.
- **Five of LFM3's A5 and P3 trials failed or did no work.** In four (P3 #3, #4, #7, A5 #4) it wrote an id without its key, or `= 2` after an id, and repeated it against a refusal that speaks of operators: M-127. In the fifth, P3 #2, it joined both providers with `&`.
- **Bielik's PP-A5 #6** added the rule that works, fulfilled, and then again 11 times: M-128.

A slip was made in 20 of 12,878 trials of the runs above, so M-125's text is best watched for in later runs, not chased with one of its own.
