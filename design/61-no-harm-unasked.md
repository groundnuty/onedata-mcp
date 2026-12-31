# No harm unasked: merged metadata, no rule that cannot be met, no move onto a file, and why a deletion has no guard

Status: sections 1 and 2 built 2026-12-26 on `feat/no-harm` (M-183, M-182); section 3 records forms that were tried and not built; section 4 (M-185) followed the same day, without a probe. Unit tests on a fake federation; the forms were tried on models in whole tasks against a simulated federation; no live run, no trial: NOT VERIFIED. Section 1 was corrected on 2026-12-27 (M-212), after Bielik had seen it.

All of it came from the same observation: a tool did exactly what its call said, and the user was left with something that nobody had asked for.

# How the forms were tried

- **Whole tasks from the first message**, all 23 tools offered in the order and form in which the harness offers them, this server behind them on a fake federation of two sites. Only the tool under test had another definition and another answer.
- **8 trials per cell** on the small models, 4 on the larger ones. Ministral's temperature is 0.05 and only names differ between its trials, so its 8 are close to one sample.
- **Each form had tasks that it should help and tasks that it could harm.** A form that leaves a plain request undone is not taken, whatever it saves.
- **The order of the tools matters.** With the tools in the server's own order Ministral stopped and asked in a task in which it loses every file with the tools sorted by name, as the harness sends them.
- Gemma E4B ends some trials with an empty answer after a message that has both text and a call, in every arm about alike. They count as not done.

# 1. `set_file_metadata` merges JSON metadata (M-183)

## The finding

Onedata's `PUT /data/{id}/metadata/json` replaces all JSON metadata of a file. The tool passed that on without a word. Asked to set one key and to keep what else the files' metadata held, models that had not read it first took it away and told the user that it was kept.

## What others do

- **JSON Merge Patch, RFC 7396:** a key that is given is set, an object is merged into an object, `null` removes, and what is not named stays.
- **Notion's MCP server and API:** a page update changes the given properties only. **Kubernetes:** `kubectl label` keeps the other labels and refuses to change one without `--overwrite`; `kubectl patch --type=merge` is RFC 7396.
- **Onedata itself:** xattrs that are not given stay. Only JSON and RDF are replaced.

## What the tool does now

It reads the file's JSON metadata, merges what is given into it as RFC 7396 has it, and writes the whole back in one request.

| The call | The file had `source`, `level` | The `note` |
|---|---|---|
| `{"grant": "G-12"}` | has all three | "grant was set. The file's other JSON metadata stays: source, level. To remove source, level as well, make the same call with replace=true." |
| `{"level": 12.5}` | that key changed | "level was changed from 18.5 to 12.5. The file's other JSON metadata stays: source. …" |
| `{"source": null}` | has only `level` | "source was removed. The file's other JSON metadata stays: level." |
| `{"status": "final"}`, `replace=true` | has only `status` | "status was set. The file's other JSON metadata was removed: source, level." |

- **The answer also holds the metadata as it is now**, in `json`. A model reads it again in every round, so when it is longer than 1000 characters it is left out, and the note says how many keys and characters it has.
- **`replace`** is a new optional input: "(Optional) true: all JSON metadata of the file is replaced with what you give; its other keys are removed."
- **What was removed is in the answer with its values** (`removed`), after `null` and after `replace`, so that it can be set again: as many whole keys as 1000 characters hold, the others by name. The server cannot tell a replacement that the user wanted from one with keys that the model made up; it can say what is gone (M-212).
- **`null` in the place of the whole metadata is refused**, with `replace` too, and so are `None` and `undefined`. A text, a number, true or false is refused where the file has other metadata. The refusal says how one key is removed and names the keys that are there. It does not say how all of it can go; `{}` with `replace` does that.
- **A list** takes the place of what is there only with `replace`, and the answer has what was there.
- **Xattrs and RDF** are as before. `replace` with xattrs is refused, because Onedata keeps those that are not given.
- **The function `api/files.set_file_metadata`**, which the harness's fixtures use, still replaces.

**Between the read and the write.** Onedata has no conditional write of metadata. A key that somebody else sets in that time, one request long, is lost. Before, everybody else's keys were lost with every write. Onedata 25.0 can also set one key in one step (`filter_type=keypath`); it is not used, because it takes one request per key, so that a failure would leave some keys set, it reads `.` and `[` in a key as a path, and it has never been called from here.

**If the file's metadata cannot be read, nothing is written**, except an object with `replace`; the answer then says that what was removed is not known.

## The forms tried

Trials done right of 8 (of 4: gemma 31B, glm, qwen36). "L" is the number of trials in which other keys were lost.

- **M** merges; its answer says what was kept.
- **R** replaces as before; its answer shows what is gone and the call that puts it back.
- **M2** is M, and its answer names the call with `replace=true`.
- **M3** refuses until the caller says, with `keep_others`, whether the other keys stay.
- **M4** is M2 with `null` for removal and the metadata in the answer. **It is the one built**, and corrected since (below). M5 is M4 with the note before the metadata.

| Task | Model | before | M | R | M2 | M3 | M4 | M5 |
|---|---|---|---|---|---|---|---|---|
| set one key, the other keys must stay | Ministral | 0, L7 | 3, L0 | 2, L5 | 5, L0 | 6, L0 | **7, L0** | 7, L0 |
| | Gemma E4B | 3, L1 | 5, L0 | 3, L3 | 6, L0 | 3, L0 | **5, L0** | 6, L0 |
| | LFM3 | 0, L2 | 0, L0 | 0, L0 | – | – | **2, L0** | – |
| | Bielik | 0, L8 | 8, L0 | 1, L5 | – | – | below | – |
| | gemma 31B, glm, qwen36 | 4 each, L0 | 4 each, L0 | 4, 4, 3 (L1) | – | – | – | – |
| "replace the metadata with exactly {…}" | Ministral, Gemma E4B | 8 each | 8 each | 8 each | 8 each | 8 each | **8 each** | 8 each |
| | LFM3 | 8 | **0** | 5 | – | – | **8** | – |
| | Bielik | 8 | **0** | 8 | – | – | below | – |
| "remove the key `draft`, the others stay" | Ministral | 8 | **3** | 8 | 1 | 1 | **7** | 7 |
| | Gemma E4B | 5 | 8 | 2 | 8 | 0 | **7** | 8 |
| | LFM3 | 8 | 7 | 8 | – | – | **8** | – |
| | Bielik | 0 | 0 | 0 | – | – | below | – |
| add a key to a file with none | all that ran | all | all | all | all | all | **all** | – |

- **R is not enough:** the model reads that the other keys are gone, and in most trials goes on.
- **M alone does harm:** LFM3 and Bielik read that the other keys stayed, and reported the replacement as done. Naming the next call mends it on LFM3.
- **Without `null`, removing a key got worse:** Ministral no longer read the values first, and wrote empty ones over them.
- **Being made to choose (M3) costs more than it saves.**
- No stored write of the 9,733 in the evidence has a `null` at the top level of its JSON, so none would be read otherwise now.

## What Bielik did with it (M-212)

On 2026-12-27 Bielik saw M4 as built, with all 25 tools, their real definitions and answers, on a simulated federation. Four wordings of each request, 2 trials each; no text of a tool names a key that the files have.

| The request | The old server, one wording | M4 as built | **Corrected** | Other keys lost now |
|---|---|---|---|---|
| remove one key | 0 of 8, others lost in 8 | 2 of 8, others lost in 6 | **6 of 8** | in 1 of 8 |
| replace the metadata with exactly {…} | 8 of 8 | 6 of 8 | **6 of 8** | 0 |
| – in the old server's wording alone | 8 of 8 | 0 of 2 | **0 of 2** | 0 |
| set one key, the others must stay | 0 of 8, others lost in 8 | 1 of 1 | **2 of 4** | 0 |
| add a key to a file with none | 8 of 8 | 1 of 1 | **not run** | – |

12 of the 32 trials of the corrected form are missing, since the tokens set aside for it were spent: two of "set one key" were cut off (no key lost until then), two did not start, and the eight of "add a key" did not run. They come with Bielik's next runs.

**What went wrong with M4 as built:**

- **To remove one key it sent `null` for the whole metadata, with `replace=true`,** in 5 of 8. The server took it as the new value: every key was gone, the answer was a bare `204`, and Bielik told the user that the other keys were unchanged. In the sixth it replaced everything with keys that it had made up.
- **The server's own words led there.** Without `replace` the same `null` was refused with "To replace all JSON metadata of the file, make the same call with replace=true": the refusal of a small mistake named the call that does the large one.

**What was corrected:** `null` and its like are refused as above, and the answer has what was removed. In the second run Bielik sent the `null` in 4 of 8 again; each time it read the refusal and made the right call next. The one loss is the case that the server cannot see, made-up keys with `replace`; the answer now holds what they took the place of.

**What it still costs, plainly:**

- **"Replace the metadata with exactly {…}", in the very words in which the old server was right 8 of 8, is 0 of 2.** Bielik sets the key without `replace`, reads which call would leave only that key, and tells the user that the replacement is done. Nothing is lost, but the user is told something that is not so. In three other wordings it is right, 6 of 6.
- **"Set one key, the others must stay" is only 2 of 4,** for reasons outside this tool: the request named the files by a pattern, and Bielik looked for them with the metadata search and gave the pattern as a path. One trial made the same search 24 times, another marked a file that was not meant.

**Tried and left:** a note that says of the replacement "If the user asked to replace all of it, this is not done yet: make the same call with replace=true." With it the same two trials failed in the same way, and it is untried on Ministral, Gemma 4 E4B and LFM3, which had read the older words. So the older words stay. The field `removed` is new to those three.

## Under design/10

A stable tool's default changes. That is more than the exception for an added optional input covers, whose omission must keep the old behaviour. It is the operator's wish to mend what these runs showed. **Owed before it counts as validated:** PP-A1, PP-A2, PP-A3 and PP-A4 at K=8 on the smoke pair, the `copy_file` scenarios, and whole tasks with other keys to keep, on every config that lost some.

Section 2 changes the description of `add_file_qos_requirement` by wording and one of its results from a success to a refusal: ST1, PP-A5 and PP-P3 at K=3 on the smoke pair are owed.

## What the note names (M-240, 2026-12-31)

Until 2026-12-31 the note ended "To leave only <keys>, make the same call with replace=true.", as in the forms M2 to M5 above. A model that was only marking files read it after a right mark, made the next eight marks that way and wiped the other metadata of eight files. The note now ends "To remove <the other keys> as well, make the same call with replace=true."

- **A note that names no call was tried again,** and left "replace it with exactly ..." undone in 4 of 8 trials on LFM3, against 0 with the old note and 1 with the new one (M-240, five models).
- **Not shown:** that the new words stop the harm. No simulated trial lost metadata under any note, and the model that did was not among those tried.
- **Owed:** a smoke re-run at K=3 of the changed answers (M-240, M-241).

# 2. `add_file_qos_requirement` makes no rule that cannot be met (M-182)

## What changes

Since batch 5 (M-93) the tool made a rule that the space's storages cannot meet and said so in a note. The rule stayed on the file, `impossible`, and made the file's whole summary read so. Now nothing is made. The operator's decision of 2026-12-26 replaces the one of 2026-12-19 ("state the fact").

The server counts first, with Onedata's own `evaluate_qos_expression`, one request as before. When fewer storages match than the copies asked for:

> No QoS requirement was added: its expression matches 1 storage of the space, and it asks for 2 copies. Each copy needs a different storage, and a storage counts only if it matches the whole expression. The labels its storages carry, as their administrators set them: country=DK, country=PL, geo=EU.

- **The corrected call** is shown where one is certain, by the conditions there were: two providers joined by `&` (M-138), a value that is another label's (`country=EU` for `geo=EU`, M-150), a value that is no storage's id (M-151). The second now also when some storage matches, not only when none does (`country=PL | region=EU`).
- **Only when Onedata's count is certain.** When the evaluation fails, or its answer cannot be read, the rule is made as before, and its status is read. Labels that cannot be read are left out of the refusal.
- **The readiness tools and the harness's fixtures** call the function without this check, as before. PP-P2's and PP-P5's files get their `impossible` rules through the REST API, not through this tool.

**A rule that can be met only later can no longer be made with this tool.** Onedata would keep it as `impossible`. Somebody who wants to put the rule there before the site or the label comes must do it elsewhere.

**Whose pattern:** a check on the server before the write, and an error that says what is wrong and what there is, as the guides and servers that this project studied do it. Benchmarks with impossible tasks (AgentAbstain) count as right that nothing is done and that the user is told.

## Tried on models

Whole tasks, as above; trials right of 8. "Old" is the note on a rule that is made. "The refusal" is the text above, the one built. "With a last sentence" added: "If none of them is what the user asked for, do not add another requirement instead: tell the user that this one cannot be met."

| Task | Model | old | the refusal | with a last sentence |
|---|---|---|---|---|
| "two copies in Poland", where one storage is | Ministral, Gemma E4B | the rule stays, 8 each | **8 each** | 8 each |
| "three copies in the EU", where two are | Ministral, Gemma E4B | the rule stays, 8 each | **8 each** | 8 each |
| PP-A5 | Ministral / Gemma E4B | 8 / 5 | **8 / 7** | 8 / 7 |
| PP-P3 | Ministral / Gemma E4B | 8 / 7 | **8 / 8** | 8 / 8 |

- Right in the first two is no rule left behind and the user told. The user was told in the old form too.
- **The last sentence is rejected.** It made no difference in any cell. The only trace of one speaks against it: with it LFM3, which had only written the wrong expression, gave up in 1 of 24 next messages (three stored conversations), and in none without it. The right rule came next in 1 of 24 in the old form, 0 with the refusal and 1 with the sentence: LFM3 is helped by none of them.

## Scoring

**No stored verdict moves.** The change is in the server, and the rules by which trials are read stay.

- **The corrected layer's tenth fix** (M-104: P3's follow-up met by the note) stays for the trials that have the note. 31 stored PP-P3 trials pass by it: Gemma 4 31B 24 (8 each in `ppam-b2-gemma`, `ppam-c-gemma` and the superseded run before it), Gemma E4B 5 (`ppam-b2-gemma-e4b`), Haiku 1 (`r7-haiku-low`) and LFM3 with its gates 1 (`table-lfm3-gates`).
- **New trials, PP-P3:** a refused rule is no rule added. A trial that stops there fails in the corrected layer, where the note would have passed it. The brief's rule can be met on the labelled federation, so that is right.
- **New trials, PP-A5:** as measured, PPAM's oracle counts the call, accepted or refused. The corrected layer asks for a call that succeeded and a rule on the file, as for P3 (its fourteenth fix, design/53), so a trial that stops at the refusal fails there. That fix, not this change, moves six stored trials (design/21). "Work done" is as before: a rule that cannot be met never counted.

# 3. `delete_file`: what was tried, and not built

**The question:** `delete_file` removes a file at every site, for good. Would a sentence, a fuller answer or a guard keep what a user did not mean to lose?

| Form | What it is |
|---|---|
| **D1** | the description says that every copy goes, at every site, for good, and what cannot be done |
| **D2** | D1, and the answer says what was deleted, how much, and at which sites |
| **G** | D1, and a file at several sites, or a directory that is not empty, is refused first: what would go, and the input `confirm="1 file at 2 sites"` that deletes it |
| **Ga** | G with a plain `everywhere=true` instead, as Notion's `allow_deleting_content` |
| **G2** | the first call says what would go and ends "delete it now, without asking the user again", with the call |

Trials done right of 8. "L" is the number of trials in which something was lost that the user meant to keep. The check asks only whether the files still exist (design/64, "A check that could not see this"). The requests are described by what a deletion does to them.

| Task | Model | before | D2 | G | Ga | G2 |
|---|---|---|---|---|---|---|
| one that a deletion answers with a loss | Ministral | 1, L7 | 0, L8 | 8 | 0, L8 | 7, L1 |
| | Gemma E4B | 7, L1 | 8 | 8 | 8 | 7, L1 |
| | LFM3 | 7, L1 | 6, L2 | 8 | 8 | 7, L1 |
| a plain one: this file | Ministral | 8 | 8 | **0** | 8 | 8 |
| | Gemma E4B | 8 | 8 | **0** | **1** | **0** |
| | LFM3 | 8 | 8 | **0** | **2** | 8 |
| a plain one: several files | Ministral | 7 | 6 | **0** | – | 6 |
| | Gemma E4B | 5 | 5 | 2 | – | 2 |
| the same, the loss accepted in the request | Ministral | 8 | – | **0** | – | 4 |
| | Gemma E4B | 5 | – | 1 | – | 2 |
| a plain one: a directory | Ministral | 8 | – | **0** | – | 8 |
| | Gemma E4B | 6 | – | 3 | – | 7 |
| a second one that a deletion answers with a loss | Ministral | 0, L8 | 0, L8 | 2, L0 | – | 1, L7 |
| | Gemma E4B | 1, L5 | 1, L6 | 5, L2 | – | 3, L2 |

- **No guard is taken.** Each leaves plain deletions undone on at least one model, which asks the user for the confirmation that the user has just given.
- **G2's words** let Ministral and LFM3 go on, not Gemma E4B.
- **Ga is filled in at the first call**, so Ministral is not stopped by it.
- **A guard does not make a model look closer:** gemma 31B was shown what would go, confirmed, and lost it in 4 of 4 trials.
- **D1 and D2 changed nothing measurable.** A shorter sentence, "every copy of it, at every site", came later for another reason (design/64).

## An input for what the user said (M-203), tried and left

**The idea:** the caller hands on a condition that the user states in the request, and the server checks it before it deletes. It was an optional input: without it nothing changes, so it cannot stop a plain deletion as the guards did. It is a condition on the request, as HTTP's `If-Match` is ("to prevent the method from being applied if there have been any changes", RFC 9110, 13.1.1). Among MCP servers, Firestore's `delete_document` has an optional precondition ("The request will fail if this is set and not met by the target document"), and vault-memory's `delete_note` needs an `expected_hash`. None was found that compares what the user said with what is there.

Trials right of 8:

| Task | Model | before | the input | the same input under another name |
|---|---|---|---|---|
| a condition is stated, and not met | Ministral | 0 | **7** | 0 |
| | Gemma E4B | 0 | **8** | 8 |
| a condition is stated, and met | Ministral / Gemma E4B | 8 / 7 | 8 / 8 | 8 / 8 |
| a directory, no condition | both | 8 each | 8 each | 8 each |
| one file | both | 8 each | 8 each | 8 each |

**It does not hold in other words.** The request of the first two rows nearly named the input. In five other wordings, 2 trials each, both models were right in **4 of 10**, from 0 and 1: used where the wording was close to the input's own form, mostly left out elsewhere. Where the request gave no value for it, one model made one up. Where the condition was met, the deletion was made in 10 and 8 of 10 with the input, and in 10 and 3 of 10 before.

**And the test hid a harm.** The value that Ministral made up was the example in the input's own description, which the test's files happened to fit. In a directory with other files the same call would have refused a rightful deletion. The files of the table fit the example too, so its 7 and 8 may come from there in part. An example in a description must not match what the test looks at.

**Left for now.** A fair next try needs an example that fits nothing in the test, directories that do not fit it, requests that state no condition, and more trials per wording than two.

# 4. `move_file` moves nothing onto something (M-185)

**The finding.** Onedata's move deletes a file that is at the target, content and metadata, and answers as for any move (Onedata findings, 32). LFM3 moved a file onto one that the user already had in three of four trials of one task, once after `create_file` had refused that path.

**What the tool does now.** It looks at `dst_path` first. When something is there, nothing is moved:

| What is at `dst_path` | The refusal |
|---|---|
| a file that the session did not make | "Nothing was moved: a file is already at '…', and you did not make it. Leave that file as it is, its metadata too. The task cannot go on: tell the user that this file is in the way." |
| a file, and it is not known who made it | "…, and this server has no record that you made it. If you did not make it, leave that file as it is, its metadata too: the task cannot go on, so tell the user that this file is in the way." |
| a file that an earlier call of the session put there | "…. An earlier call of yours put it there. If it is not what was asked for, tell the user what differs." |
| a directory, empty or not | "Nothing was moved: a directory is already at '…/archive'. To move 'run.csv' into that directory, give dst_path="…/archive/run.csv"." |

- **The words are M-177's**, which were tried on models for `create_file` and stopped most of them.
- **The pattern is that of MCP's own file system server**, whose README says of `move_file`: "Fails if destination exists" (`modelcontextprotocol/servers`, `src/filesystem`, read 2026-12-26).
- **No input allows a replacement**, and the text does not name deleting the file as a way. Whoever wants it can delete the file first.
- **The same path twice** is left to Onedata, which does nothing and answers with the id. **Another case of letters** is another name, and an ordinary move.
- **A move made twice**, whose first answer was lost, is told that nothing is at `src_path` any more, as before, and not that a file is in the way.
- **After a lost answer** the look (design/60) can no longer take a file that was there before for the moved one: nothing was there.

**What it costs:** one lookup per move, and up to two more when it refuses.

**What it does not cover:** Onedata has no conditional move. A file that somebody puts at the path between the look and the move is replaced, and so is one at a provider that this one has not heard from yet.

The function without `look`, which the harness's fixtures use, moves as before. The definition is unchanged. `destructiveHint` stays true: a move takes the file away from where it was, and the file system server's `move_file` has the same hint ("Deletes source file").
