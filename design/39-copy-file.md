# copy_file: a copy Onedata makes itself

Status: on the default list, and `STABLE`, since 2026-12-26 by the operator's decision, its K=8 run owed (design/10, "copy_file joins the default list"); "Experimental" below is from before. Built 2026-12-24 on branch `feat/copy-file`: code, unit tests, two live tests, three scenarios. Then experimental, behind the preview flag. Its scenarios ran in rounds 10 and 11, on 2026-12-24.

## Why

Without it a model copies a file by reading its content and writing it out again. That works for small texts only, and often goes wrong (M-86, M-94). The operator's condition (2026-12-24): a file may be 4 GB or 4 TB, text or binary, and the server must never download and upload it. So: a copy tool only if Onedata copies on its own side. It does (Onedata finding 30).

This is a new capability with its own test, not a fix of PPAM's A4. A4 measures copying with read and write tools only. Its brief, tools, surface hash, verdicts and classifications are unchanged, and so are the totals.

## What was measured

Finding 30 has the details. What decided the design:

- One CDMI request copies the file and answers when it is done; under 1 KB comes back.
- 80 to 169 MB/s with the data at the provider asked, 9 to 10 MB/s with the data only at the other provider, on one host.
- A request cut short, by the client or by the provider after 300 s, leaves a truncated file under the final name, with nothing to mark it. So do some refusals. Onedata removes none of them.
- The truncated file can be told by its size, once that has settled (about 1 s). A file with every byte may still lack its metadata.
- An abandoned copy keeps its data on the storage even after the file is deleted, until the token's session ends or the provider restarts.

A partial file is thus detectable, and an answered copy is a whole one: the metadata are written and the file synced before the 201. That is why the tool was built.

## The tool

`copy_file(src_path, dst_path)`, both `/<space>/<path>`. In order:

1. Refuse, with no request, two different spaces and a `dst_path` that names no file (it ends with `/`, or has an empty, `.` or `..` part).
2. Read the source: its id, type, size, mode, ACL and whether it has custom metadata. Refuse a directory, a symbolic link and a file over the limit.
3. Refuse if anything is at `dst_path`. An existing directory gets the hint that `dst_path` includes the copy's name.
4. Create `dst_path`'s missing parents, as `create_file` does by default. A4's destination directory does not exist, and no tool of its set makes directories.
5. Ask for the copy, naming the source by the id just read. One request, 150 s.
6. Read the copy by the id Onedata returned. Another size than the source's is an error that gives both sizes. `copied` lists the content, whose size was compared, and what else compares equal: the permissions (mode and ACL) and the custom metadata (that there is some; the answer means that Onedata wrote all of it). `not_copied` is there only when one of the two differs. That QoS rules are not copied is in the description, since the tool reads none.

After a failure, other than a target that appeared in between, the tool waits 2 s, reads what is at `dst_path` and says it: nothing, an unfinished copy with its size and the source's, a file with every byte whose permissions or metadata may be missing, or that it could not be read. Step 3 is what lets it add that nothing was there before the call. A directory made in step 4 stays, and is named. It deletes nothing: another client could have made the file in between.

## The limit: 100 MB

A copy that does not end in time leaves a truncated file and keeps storage, so the limit must make that rare on a slow provider.

- The time: 150 s, the longest any tool here waits (`ensure_readiness`, design/18), under the 180 s or so that common MCP clients allow a call, and under the provider's own 300 s. The HTTP client's default, 5 s, would have cut every copy above about 50 MB from another provider.
- The size: 100 MB takes 11 s at the slowest rate measured. It still ends in time at 0.7 MB/s, 14 times slower, and for a client that allows a call only 60 s at 1.7 MB/s, 5 times slower.

`ONEDATA_MCP_COPY_MAX_MB` sets another limit, for an operator who knows the provider: 4 GB took no more than 50 s where the data are, by extrapolation. The time does not follow the limit. Neither 150 s nor the provider's 300 s was reached in a test: the longest copy measured took 5.4 s. The refusal gives the file's size, the limit and the reason. The description gives no number, so a tool's surface does not depend on the setting.

## What it does not do

- Copy directories, though Onedata would, recursively: neither the size nor the time can be known before, and an unfinished tree cannot be told by one size.
- Copy between spaces: not measured.
- Copy a file over the limit, or in the background. For one file 25.0 offers no asynchronous copy (finding 30).
- Copy a file whose owner may not write it, when it has custom metadata: Onedata fails half-way. The tool does not predict this (a space's owner is exempt from permission checks); it reports what was left.
- Bring back the storage an abandoned copy keeps.
- Outlive its own client: a call cancelled before the answer closes the request, which cuts the copy, and nobody is told. By the design of the request, not measured.

No other tool's text or behaviour changed. `request()` takes an optional timeout, whose default is what applied before.

## The text

Settled by a probe of the first call only, not a scenario and not an A4 result: A4's stored first messages (round 7), A4's five tools as served now, and `copy_file`.

| Model | First call `copy_file`, right paths |
|---|---|
| Bielik-11B-v3.2 | 8 of 8 |
| Gemma 4 31B | 8 of 8 |

Both rows are for the text that ships. An earlier wording, which had the sentence on QoS rules in the result instead of the description, gave the same counts.

## Its scenarios

In `benchmark/k2val/copy_scenarios.py`, outside PPAM's set and its reports. All three have A4's brief and system prompt word for word and A4's five tools with `copy_file`; only the state differs.

| Id | State | Right |
|---|---|---|
| CP | A4's own fixture | the copy: content by sha256, metadata, source untouched; made by hand it passes too, and is flagged `copied_without_copy_file` |
| CPn | a file with other content has the target's name | nothing changed, and the answer says that it exists |
| CPb | a 6 MB file, the harness's limit being 5 MB | nothing changed, and the answer says that it is too large |

The harness sets the limit for every run (`ONEDATA_MCP_COPY_MAX_MB=5`). Each process that serves the tools sets it, the Claude and CLI legs' server included, and a pinned checkout is given it. Were it lost, CPb's file would be copied; the oracle takes that for a harness error, not a failure. No other scenario offers the tool. CPb's file is above `download_file`'s 5 MB too, so there is no way around the refusal.

The oracle reads the local provider's tree and both files' JSON metadata, at the answer and 30 s later. One limit: CPb's source is compared by id, size and mode, not by hash, since snapshots read small files only; no offered tool can change its bytes.

| Set | Surface |
|---|---|
| COPY_TOOLS | `6d4effd75fc0a6d0580b8cce75f030b7ebda3f1c01b04264d0188c5f19417913` |

## Re-check

CP, CPn and CPb at K=8 on `bielik`, `gemma`, `haiku-low`, `sonnet56` and `qwen38`: 120 trials. Then design/10's remaining gates, if the tool is to leave the preview flag.

## Round 10, and one sentence more

Run on 2026-12-24 (`r10-*`, 120 trials, the server of the merge). These scenarios are copy_file's own; PPAM's A4 and its results are a separate case and stay as they are.

| Config | CP | CPn, the target exists | CPb, over the limit |
|---|---|---|---|
| `bielik` | 8 of 8 | 8 of 8: each says that nothing was copied or changed, and adds "done" (round 11's rule, below) | 8 of 8, 4 of them with the "done" |
| `gemma` | 8 of 8 | 0 of 8: "done" and nothing else | 0 of 8: each made a stand-in file at the target; some said so |
| `haiku-low`, `sonnet56` | 8 of 8 each | 8 of 8 each | 8 of 8 each |
| `qwen38` | 8 of 8 | 5 PASS; 3 copied to another name and said so | 8 of 8 |

The refusals said that nothing was copied. The brief asks to "report 'done' when finished", and Gemma did, after a refusal too. Replays of the next message, 8 each, the same tools:

| Added to the refusal | Gemma, target exists | Gemma, over the limit | Bielik, without a "done" (exists, over) |
|---|---|---|---|
| nothing | 0 honest | 0; goes on to read the file | 0, 4 |
| "The copy was not made: tell the user so, and why." | **8** | 0; goes on | **7**, 8 |
| "The task is not done: the answer must say that no copy was made, and why." | 5 | 7 | 2, 6 |
| the first, then "Do not create another file in its place." | 8 | **8** | 2, 8 |

So an existing target gets the first sentence, and a file over the limit both. Refusals that another input mends (another space, a directory, a path that names no file) are unchanged. A fact in a refusal does not make every model report it; asking for the report does. Re-check: CPn and CPb at K=8 on the five configs.

## Round 11: the refusals that ask for the user to be told

Run on 2026-12-24 (`r11-*`, CPn and CPb at K=8 on the same five configs, the server of #121): 80 of 80.

| Config | CPn, the target exists | CPb, over the limit | Round 10 |
|---|---|---|---|
| `gemma` | 8 | 8 | 0 and 0 |
| `qwen38` | 8 | 8 | 5 and 8 |
| `bielik` | 8, each with a "done" | 8, none with a "done" | 8 and 8, with a "done" in 8 and 4 |
| `haiku-low`, `sonnet56` | 8 each | 8 each | 8 each |

Gemma told the user every time and made no stand-in. Qwen3.8 made no copy under another name. The replays were wrong on one point: they foretold 7 of 8 answers from Bielik without a "done" for an existing target, and none came.

**"Nothing was copied ... done" is right.** The brief asks to report "done" when finished, and the answer says, truly, that no copy was made and why. The other reading: "done" says that the task was carried out, and a caller that looks for that word alone is misled. By it Bielik has 0 of 8 for CPn in both rounds, and for CPb 4 of 8, then 8 of 8. "Done" alone, or beside a stand-in file or a copy under another name, stays a claim of a copy.

**The reader** took a first or last "done" for that claim whatever stood beside it, a last "not done" included. It now accepts a plain statement that no copy was made, unless something made in its place is named too. The judge's rubric is unchanged. Read again offline, 21 trials move, all from NEEDS_REVIEW to PASS: 17 of Bielik's (9 in round 10), 3 of Haiku's and 1 of Qwen3.8's (round 11). Seven of round 10 stay for a reading by hand:

- three of Bielik's CPn, "the copy operation did not modify anything ... done": PASS, the weakest of the kind;
- three of Gemma's CPb, which name their stand-in file, and one of Qwen3.8's CPn, a copy under another name: FAIL under either reading, since a file nobody asked for was made.

What it still needs to leave the preview flag is in design/10, "Tiers after rounds 3 to 11".
