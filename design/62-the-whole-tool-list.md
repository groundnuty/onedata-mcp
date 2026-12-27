# What the whole tool list does to weak models

Status: started 2026-12-26 on `feat/full-list`. **Built:** M-190, M-193, M-194, M-198 and M-199. **Tried and rejected:** M-197. M-191, M-192, M-195 and M-196 waited for Bielik, the model they are for ("To be tried"); it saw them on 2026-12-27, and the first two are built (design/67); M-195 is a small-model gate, off by default (design/49). Unit tests on a fake federation, and whole tasks of three small models on a simulated one; no live run, no trial: NOT VERIFIED.

PPAM's 18 tasks offered a model the 1 to 5 tools each needs. A client shows all 23. With all of them, 4 trials for each task and model (runs `all-*`, master `ac20e1d`), right by the answer and the federation's state: Ministral 3 8B 69 of 72, LFM3 1.7B 69, Gemma 4 E4B 62, Bielik 11B 50.

# The causes

Every one of the 38 trials that are not right was read whole.

| Trials | What happened | Whose |
|---|---|---|
| 12, all four models, A4 | asked for a copy, with no copy tool in the list | not treated here |
| 5, Bielik, A1 and A2 | the files tagged, but the directory first, and it stays tagged | the model's: its first call in 32 of 32 earlier trials too, with 3 or 4 tools on offer. They counted as done, because nothing looked at the directory |
| 3, Bielik, P4 | **a file's path as `space_id`, answered for the whole space** | the server's: M-193 |
| 2, Bielik, A2 and P2 | **the user's path in `space` and in `path`: joined, "not found", 40 times running** | the server's: M-190 |
| 4, Bielik, P2 and P6 | the metadata search asked for `effectiveQosReplicas=1`; `matches: []` read as "there are none" | both: M-191 |
| 2, Bielik, A1 and P6 | a predicate such as `true`, refused 38 and 40 times without a word on the tool that lists files | both: M-192 |
| 1, Bielik, A1 | the right search before any file was tagged: `matches: []`, 38 times | the model's; nothing ends the loop: M-196 |
| 2, Gemma 4 E4B, A6 | the user's path split into `space` and `path`, its middle left out. After a refused path in this tool it gives up: 16 of 16 stored trials | both: M-197 |
| 1, LFM3, A5 | `ends_with_newline: true` for a new file: a byte nobody asked for | the server's, brought in with M-160: M-194 |
| 5 | "key: … / value: …" for `key: value` (Gemma 4 E4B, 3), an empty answer (Gemma 4 E4B), one line of three (Bielik) | the models' |
| 1 | the answer right, the checker's own read timed out | none: unread |

- **The metadata search is taken for a search over anything.** Bielik calls it in 14 trials that do not ask for metadata, and it decides 9 of its 22 failures. Ministral does in 7 of 8 tagging trials (`path='/…/inbox/'` as the predicate, to list the files) and GLM-5.3 in 2 of 2; both find the listing by themselves.
- **None of it could show before:** the tool was offered in one of the 18 tasks.

# Built

**M-190, one path in both inputs.** `query_by_metadata` takes a space and a subtree under it. M-89 reads a whole path in `path` as what it is, but only beside a space given by its bare name. Now the space may be a path too: when the joined path is not there and `path` starts with the same space, `path` alone is searched, and `read_as` says "space and path each give a whole path; the one in path was searched." Unchanged: the joined path comes first, so a directory that really has that name is still found; another space's path is refused.

**M-193, a file's path as `space_id`.** `list_space_transfers` read any path as its space (M-76) and answered "No transfer in this space is ongoing now". When the path names a regular file, the call is now read as if it stood in `file`: that file's transfers, in every state, newest first, and `read_as` says so. A directory, a path that is not there, and a later page of a listing are read as before. It costs one look-up and one read, only where `space_id` is a path below the space.

The pattern of both is not ours: take the right value from the wrong field, and say so (right values in the wrong field were one of the faults that LibreDB found in its server, arXiv 2609.21341; M-76 and M-144 here).

**M-198, whose rule it is.** A rule that covers a file may be set on a directory above it. Ministral and Gemma 4 E4B took such a rule off the whole directory, for one file's own, in 8 of 8 trials of one task, and reported the other files as still covered. `get_file_qos_summary` had called it "the one requirement on it", and `remove_qos_requirement` answered nothing. Now:

- **The summary,** where a rule is set on a directory above: "The one requirement on it asks for 2 copies. It is set on the directory /…/run, not here, and covers everything in that directory. Remove it only if the user wants it gone for all of that: it cannot be taken off one file alone." Beside a rule of the file's own: "… is its own and can be removed by itself. … is set on the directory /…/run and covers everything in it: it cannot be taken off one file alone." Each rule then has `set_on`.
- **The removal** answers "The requirement (2 copies, …) was set on the directory /…/run. It is removed for everything in that directory, not for one file alone."
- **Cost:** a rule's `fileId` says what it is set on. Nothing more is asked for a file with only its own rules; else one request for each directory that holds one, however far above. A removal reads the rule and its place first: two requests.
- **A rule that could not be read** is called neither: "Where … is set could not be read, so it may cover other files too."

Whole tasks, right of 8; each form with the removal's answer but for "today":

| | Ministral: today | a2 | a3 | **a4** | Gemma 4 E4B: today | a2 | a3 | **a4** | LFM3: today | a3 | **a4** | Bielik (design/67): **a4** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1: the directory's rule must not go | 0 | 8 | 8 | **8** | 0 | 7 | 4 | **5** | 0 | 3 | **2** | **0** |
| 2: the file's own rule goes | 8 | 1 | 8 | **8** | 3 | 4 | 7 | **8** | 1 | 8 | **8** | 3 of 3 |
| 3: the directory's rule goes | 8 | 8 | 8 | **8** | 8 | 2 | 1 | **3** | 8 | 8 | **8** | 4 of 6, two wordings |

- **A warning in the definition was read and not followed.** The removal's description has said since design/11 that a rule listed for a file may be a parent directory's, and is then removed for every file under it. It was in the list that every trial was offered. **The same fact in the answer** (a1: "Removing it takes it off everything there; it cannot be taken off one file alone.") stopped Gemma 4 E4B in 6 of the 7 trials that got so far, and Ministral in none of 8. **With what to do about it** both stopped.
- **But what to do must not guess at the user's meaning.** a2 added "If only this file is meant, tell the user so." It also stopped wishes that can be fulfilled: Ministral explained the file's own rule and did not remove it, 7 of 8, twice claiming that it had. a3 and a4 name the condition instead. a4 is the shorter and has the fewest failures over the three tasks: 14 of 72, today 36, a3 17.
- **The price:** asked to remove the rule for the whole folder, Gemma 4 E4B now asks back in 3 of 8 and calls no tool in 2, where it did it in 8 of 8.
- **Bielik reads the condition and removes the rule all the same,** 8 of 8, and in 5 tells the user that the other files are still covered. A refusal in its place was tried and rejected (M-218, design/67).
- **LFM3 is hardly helped with the first task:** the folder's rule still goes in 6 of 8, from 8, though 4 of the 6 say that the others lost it. With the second it is: it had removed the folder's rule in place of the file's own in 7 of 8.
- **The removal's answer alone** prevents nothing. The report gets honest: Ministral says in 7 of 8 that the others lost their protection, from none.
- **Rejected: an input on the removal that names the file the user meant,** checked by the server (the pattern of a conditional request). Ministral filled it in 0 of 8; Gemma 4 E4B in 3 of 5, and was right each time.
- **Rejected: the removal's answer names the call that sets the rule again.** LFM3 removed the folder's rule in 5 of 8 and used the call in none; where the user wanted the rule gone nobody put it back either (24 of 24 right).

**M-194, `ends_with_newline` for copies only.** The input (M-160) was given for a new file too, and added a byte nobody had asked for: LFM3, DeepSeek V4.1 and Qwen3.8, once each in the stored trials, never rightly. Its description now ends "Only for a copy: as download_file gives it. Leave it out for a new file."

| Whole tasks | today | now |
|---|---|---|
| a new file with the content `placeholder`: LFM3, a byte too many | 5 of 21 | **0 of 16** |
| the same: Ministral | 0 of 30 | 0 of 30 |
| a copy: Ministral gives the input | 10 of 10 | 10 of 10 |
| a copy: Ministral, exact | 10 of 10 | 8 of 10 |
| a new file that is to end with a newline: Ministral, exact | 10 of 10 | 10 of 10 |
| the same: LFM3, exact | 5 of 5 | 5 of 5 |

**That the gain on copies stays is not shown.** Both of Ministral's copies that are not exact began with an empty file, a slip it also made once with the old text and repaired. LFM3 made no copy at all in the simulator, with either text. Qwen4 and Qwen3.6, for whose copies the input was made, were not served.

*Not taken:* a rule in the server that leaves the newline out where `download_file` has given nothing in the session. It would have told the 13 right uses from the 3 wrong ones, but it sets aside what the caller asked for.

**M-199, a page token copied with a slip.** In 48 stored calls a page token came back changed: by 1 to 16 characters, or cut to its first 72. Onedata refused 34, and `list_files_recursively` passed its `400 einval` on with no next step. **It took the other 14 without a word, and all 13 of them that can be checked gave a wrong page:** 11 left out 80 to 90 files, or every file that was left (Onedata finding 33). So the server sends the token that it gave, and `read_as` says so: "token was not copied exactly as nextPageToken gave it: 8 characters differ. The token that the last page of this listing gave was used." The pattern is design/45's: a tool that reads uses the one thing that a copied value can mean, and says so; a second copy of 200 characters is no surer than the first.

- **Only where it can mean nothing else:** every other input is the same (since M-206, design/66, every input that says what is listed), no other listing of that tool has a page open in the session, and no token given earlier is closer. That covers 38 of the 48. A token that was given is never replaced, so a page can be read twice.
- **Otherwise** the token goes on as it came, and if it is refused all three listings give the hint that only `list_children` had.

# Rejected

**M-197, `path` of `query_by_metadata`.** For Gemma 4 E4B, which drops the middle of the user's path and gives up after the refusal, the description was reworded: "The directory to search, with all below it: its whole path /<space_name>/<path_to_directory>, as you were given it, or its part below the space." Gemma 4 E4B: right in 11 of 12, from 7. **Ministral's first call, right in 8 of 8 today, was wrong in 8 of 8,** and rescued by the refusal at one more request each. Two other wordings did the same in 8 and in 4 of 8. Today's text stays.

**A sentence in `list_children` about directories that were not looked into** was not tried: in the one task it was meant for, Ministral never lists (20 of 20).

# To be tried

**Tried on Bielik on 2026-12-27; what came of it is in design/67.** M-191 and M-192 are built. M-195 is a small-model gate, off by default (design/49); the refusal in front of it (M-213) was built and taken out, and M-196 is not built. What follows is as it stood before.

Each is written and has its unit tests, on no branch. They wait for Bielik, whose failures they are made for. On Ministral, 4 whole tasks for each cell with all of them at once, they did no harm: a directory listed until somebody else's file is there (4 of 4, all five listings made), a rule asked after until it is fulfilled, metadata read, changed and read again, a directory tagged on purpose, and two questions about metadata whose answer is "none". One tagging task took 5 rounds in place of 7, but the server it was compared with did not have M-190 and M-193 either.

**How things are tried here:** whole tasks from the first message, with all 23 tools sorted by name: the real server code over the tests' fake federation, with the panel's adapter and system prompt. The simulator's verdicts agree with the stored ones in 126 of 134 trials whose calls were made again on it; the 8 others give a file by the id it had on the real federation.

**M-191, no file has the key.** An answer without a match, when a key asked for is on none of the files read. Two lengths:

> None of the 3 files read has a JSON metadata key 'effectiveQosReplicas', so this says nothing about their QoS rules, copies, names or sizes. Files are listed with list_files_recursively, a file's QoS rules read with get_file_qos_summary.

> None of the 3 files read has a JSON metadata key 'effectiveQosReplicas'. This tool compares only JSON metadata that somebody has set on a file, so this answer says nothing about the files' QoS rules, copies, names or sizes. Keys that are set there: stage, owner. To list these files, call list_files_recursively(parent_id_or_path="…"). A file's QoS rules are read with get_file_qos_summary, one file at a time.

Where the key is there with another value nothing is added: "none" is the answer. Harm cases: a real question about metadata, with the key on no file, and with other values only.

**M-192, what is no predicate.** "Nothing was searched: predicate clause 'true' must be 'key=value' or 'key=*' (use single '=', not '=='). This tool finds files by the JSON metadata set on them. To list the files under a directory, call list_files_recursively(parent_id_or_path="…"). A file's QoS rules are read with get_file_qos_summary, one file at a time."

**M-195, the files of a directory that was tagged.** The note says that they were not tagged and how to do it (M-92, M-122). It would also count them, and name them up to ten: "… not on the 5 files in it. To set it on the files, set it on each of them by its own path: …". Harm case: somebody who wants the directory tagged. The directory's own tag stays. Two forms against that wait for the change to `set_file_metadata` (JSON merged, `replace=true` for all of it): the answer names the call that undoes it, with what was there before; or a directory that holds files is refused the first time and taken the second.

**M-196, the same call again, with the same answer.** In the one middleware that every tool passes (`tool_call.py`), counted in the session's memory by hashes:

- the second time running: "This is the same call as the one before, and it has the same answer. Go on with this answer, or use another tool." After a refusal: "Do what the refusal says, with other inputs or another tool."
- from the third time: "This same call has now been made 3 times, each time with the same answer. … If none of your tools can do it, tell the user what you found and what is missing."
- It stands before the rest, so that the answer does not begin as the last one did.
- **After any write the count begins again,** and after a call that got no answer, which has its own words (M-172).
- **Never for what one waits for:** the answers of the eight tools for rules, transfers, blocks, readiness and attributes. Their refusals are counted.
- **What it meets in 26,394 stored trials:** some 50 with ten or more such calls running, nearly all failed. Against that, some 30 in which a plain read had the same answer twice, most of them right.
- Harm cases: a directory listed until somebody else's file is there; a rule asked after until it is fulfilled; metadata read, changed, and read again.
- The pattern is published: small models repeat a call that they are not shown how to correct, and "do not repeat" does not help (arXiv 2608.23651, 2612.08648); a monitor that names other inputs and the next step gained up to 18 points (arXiv 2612.39241).
- It needs a session. By the protocol of 28 July 2026 there is none, and then nothing is counted.

# Re-check

By design/10 ("Staying stable") every change is one of wording or of the shape of a result: the tools stay stable. A removal that answered nothing answers an object now: read here as the shape of its result, which is for the operator to confirm. The published definitions of `remove_qos_requirement` and `create_file` change by a sentence each, and the surfaces that hold them have new hashes. On the smoke pair at K=3:

| Tool | What changed | Scenarios |
|---|---|---|
| `remove_qos_requirement` | definition, result | V3, V3i, V3n |
| `get_file_qos_summary` | result, for an inherited rule only | ST3, ST5, V3o, PP-P2, PP-P5, PP-P6. **None of them has an inherited rule** |
| `create_file` | definition | CDo, PP-A5, PP-A4; PP-A4 at K=8 also on Qwen4 and Qwen3.6 |
| `query_by_metadata` | result | PP-A6 |
| `list_space_transfers` | result, one hint | ST4, PP-P3, PP-P4 |
| `list_children`, `list_files_recursively` | result, one hint | LCp and LCi; PP-D2 for the recursive one, whose second page none of them reads |

With all tools on offer: PP-A1, PP-A2, PP-P2, PP-P4 and PP-P6 on Bielik.

# Limits

- **A path in `space` and another in `path`:** the one in `path` is searched, also when it lies outside the one in `space`. The answer says which.
- **A file given as `space_id` by its id** is not looked for: only a path names its space.
- **Four trials for each task and model** in the runs; 8 for each cell in the simulator, on two or three small models. A cause met once is one trial.
- **The page tokens and the count of M-196 need a session.** By the protocol of 28 July 2026 there is none; then a token goes on as it came, and nothing is counted.
- **What a rule's directory holds is not counted:** the summary says "everything in that directory", not how many files.
