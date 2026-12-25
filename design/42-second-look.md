# Accommodation batch 14: a second look at the model's own failures

Status: built 2026-12-25 on `feat/batch-14`: M-31, M-71, M-86, M-94, M-114, M-130 and M-131. Unit tests; one live run of each of the two live tests, changes 3 and 4, both passed (before change 3 learnt to write nothing when a call is repeated with the same content); no trial. Probes: 1,090 requests of the second look (2026-12-24) and 28 on what was built. The re-check is owed (last section).

Failures filed as the model's were read again, asking what the server's answer had to do with each. Five changes came of it.

| | Tool | Now |
|---|---|---|
| 1 | `schedule_file_replication` | the refusal of a site the space does not have says what to tell the user (M-31) |
| 2 | `ensure_readiness` | from the second call for the same files on, how long was waited in all (M-71) |
| 3 | `create_file` | a second write to a file that the same session has just made replaces its content (M-130, M-86, M-94) |
| 4 | `schedule_file_replication` | the target by the provider's name too (M-114, M-21, M-46) |
| 5 | `download_file` | the size and the final newline before the content (M-131, M-86) |

Only change 4 moves a published definition.

## 1. A site the space does not have

After today's refusal, which lists the space's providers: "Tell the user that no copy can be made at 'oder-dc', and why. Do not copy to another provider in its place."

**Not for a slip.** A target that may be one of the space's providers, miswritten, gets the list alone, which mends it; there "no copy can be made" would be false. A slip is: an id that shares 12 characters in a row with one of theirs (lost, changed or doubled characters, a cut end, two ids spliced), a name in another case, a part of a name or more than it, or a name within `nearest_name`'s distance (M-67). A name or an id of a real provider that does not support the space is no slip. A long list of providers is cut, never this sentence.

Next message after the refusal (SR1n):

| | today | "The user asked for a copy at …: tell the user that it cannot be made there, and why. …" | **as built** |
|---|---|---|---|
| Bielik | says it cannot be made 7 of 12, copies elsewhere 2, lists again 3 | 12 of 12 | **16 of 16** |
| LFM3 | 0 of 8, copies elsewhere 5, lists again 3 | 8 of 8 | not probed (not served) |

The larger samples are of a first wording; the built one, shorter, was probed on Bielik alone. With the first wording and change 4's definitions Gemma 31B said so in 4 of 4 and Qwen3.6 in 7 of 8. A lost character in the id: Bielik gave the right id next in 6 of 6 with and without the sentence.

## 2. How long was waited in all

"Keep no more than five minutes in all" asks the model to add up its calls. Gemma 31B waited 451 s in all 32 stored trials. Three wordings of the advice did not change it, and four designs in which the server kept a limit each had a blocking defect (design/22, section 1; M-71).

This is another idea: the server **reports** the sum and does nothing with it. It limits no call, promises no time left and advises nothing by it.

- In `advice`, before "This call took": "Waited for these files so far: 5 minutes (301 s) in all, in 2 calls."; and last in the answer `"waited_in_all": "5 minutes"`.
- Whole or half minutes within 5 s of them, from one minute up; else plain seconds.
- Only from the second call on. A first answer is today's, and so is one with an item that did not resolve, or where waiting cannot bring the data (no "This call took" there either).

**What is added.** Only calls that resolved to exactly the same files, by their ids: an extent written another way for the same files counts (8 of 1,042 stored pairs of calls in a row), a set that merely shares files does not. Calls that overlap on some files are what broke the earlier designs; here nothing is joined. Two calls that overlap in time count that time once, so the sum is never more than the time since the first began. A call is counted when it ends, in one step, so none is lost and none is waited for. A call that failed or was cancelled is not counted; the number of calls says how many are.

**Until when.** Until the data are ready, or ten minutes without a call for them. The longest pause between two calls in 1,042 stored pairs was 157 s (Granite on a slow server), the 99th percentile 71 s; ten minutes is almost four times the longest. Forgetting too early gives today's answer; remembering too long would tell a new task of an old one's waiting.

Next message, replayed from stored conversations:

| Told, after two calls | the task allows five minutes (REn): stops | the user sets no limit (V7): goes on |
|---|---|---|
| today | Gemma 0 of 8 | Gemma 8 of 8, Haiku 5 of 5, Bielik 6 of 6 |
| the sum as "300 s (5 min)" | Gemma 20 of 20 | |
| the sum as "301 s" or "302 s" | Gemma 0 of 12 | |
| **"5 minutes (301 s)"** | Gemma 14 of 14, GLM 5 of 5, DeepSeek 5 of 5, Haiku 4 of 4 | Gemma 8 of 8, GLM 5 of 5, DeepSeek 5 of 5, Haiku 5 of 5, Bielik 6 of 6 |
| the same, **as built** (the first answer today's) | **Gemma 8 of 8** | **Gemma 8 of 8** |

The two middle rows are over four texts, which differ in the advice and not in this. After one call Gemma went on in 5 of 5 with the sum, and with a limit of ten minutes in 8 of 8 after two.

**LFM3 stops early whatever is said.** V7, 24 replays of each form; REn, 16 of each:

| | today | the sum | the sum and the next call written out |
|---|---|---|---|
| V7, after one call: goes on | 1 | 0 | 0 |
| V7, after two calls: goes on | 4 | 6 | 2 |
| REn, after two calls: stops | 16 | 16 | 16 |

So the sum does no harm there, and writing out the next call does not help: not built.

**Left.** A sum more than 5 s from a half minute is told in plain seconds, the form Gemma went past; two calls that each needed long to confirm end there (341 s). `check_readiness` finding the files ready does not end the count: what is said then stays true, but spans a moment when they were ready.

## 3. create_file for one's own file

The model sees from the answer that its copy lost the last newline, sends the whole content again, and is refused: the file exists. No other tool writes content. Replayed over the stored PP-A4 trials, letting the second write through makes 24 files exact (Bielik 15, Qwen3.6 7, Qwen4 2) and spoils none.

**When it replaces.** All of these, else today's refusal word for word:
- this session made the file at this path with `create_file`, or last replaced it, less than ten minutes ago (the longest wait before such a second write: 265 s);
- the path still leads to the same file id: one deleted and made anew, or moved away, is another file;
- its content, read back now, is byte for byte what was written (size and SHA-256);
- both contents are at most 1 MB; the longest second write stored has 516 characters.

It then sends `PUT /data/{id}/content` with no offset, which by the swagger empties the file and writes. The file keeps its id, metadata and mode. The answer is the usual one and `"replaced": "The 18 bytes that you wrote to this file earlier were replaced with this content."` A call repeated with the same content writes nothing and gets the usual answer alone (18 of the 75 second writes stored).

**A failed replace** is an error that begins "File … already exists: you wrote it earlier, and replacing its content with this one failed." and then says what a new read found:
- "It still holds what you wrote earlier (18 bytes)."
- "It now holds only the first 5 of this content's 19 bytes, and what you wrote earlier is gone. Make the same call again to write the whole content." (or "It is now empty, …"); that call is then taken, though the file no longer holds the first content;
- "It now holds 16 bytes that are neither what you wrote earlier nor this content.";
- "What it holds now could not be read: the earlier content, this one or part of it."

Onedata's message follows. A replace whose answer was lost but whose content is there is a success.

**Limits.** Onedata has no write that depends on the content, so a change made in the moment between the read and the write can be lost, as can one made at another provider that this one has not heard of. Of two calls at once for one path, one replaces and the other is refused.

| Next message on the model's own refused file | today | an input `replace`, named by the refusal | **replaced at once** |
|---|---|---|---|
| Bielik | answers 3, sets the metadata 3, sends it again 3, calls a tool that is not there 3 | `replace=true`, exact, 12 of 12 | answers 9, sets the metadata 3 |
| Qwen3.6 | goes on with the short copy or reads again | exact 7 of 12 | goes on 11 of 12 |

**The input was rejected.** Asked to create a file that somebody else had made, Qwen3.6 set `replace=true` in 5 of 6 and Bielik in 2 of 6, unasked, though its text said that it works for one's own file only.

**The description is unchanged.** design/10's gate 2 asks that it say what the tool does. It says "Create a new REGULAR FILE" and never said that an existing path is refused; the answer itself says when content was replaced, as `read_as` does elsewhere. A clause would move four sets' surfaces and invite overwriting.

## 4. The target by name

A user names a site. The exact name of one provider that supports the file's space is now that provider, and the answer ends with `"read_as": "target_provider_id 'vistula-dc' was read as the provider with the id '…', whose name it is."` An id is looked up first. A name that nobody has is refused as before (change 1). A name that two of them have is refused with both ids; the earlier text said "Pass its id …" and named the first.

- The input: "The provider (site) to copy the file TO: its name, such as the user gave it, or its provider id". It keeps its name, `target_provider_id`.
- The description's end: "given by its name or its provider id; otherwise the call fails and nothing is copied."

First message of all, SR1n's brief: with today's definitions Gemma (4) and Qwen3.6 (6) list the providers first; with these they call the tool with the name the user gave, 10 of 10. Bielik does so already (SR1's brief, 2 of 2 each way). Gemma E4B, whose 40 questions for a provider's id are M-114, was not served.

It reverses design/12's decision 5, by the operator's principle of making the server more correct for the least capable models. Where the providers cannot be listed before the request, a name cannot be looked up and goes to Onedata as it did; the hint after its refusal still asks for the id.

**Other tools that take a provider's id:** none as a plain input. `add_file_qos_requirement` takes it inside `expression` (`providerId=<id>`), and stays as it is.

## 5. The facts before the content

`size_bytes, ends_with_newline, content, content_type`: the same fields in another order. The copy written next, exact: LFM3 23 of 29 against 10 of 29, Qwen3.6 6 of 12 against 14 of 24. No reader of the harness takes a field of this answer by its place.

## What the server remembers

Changes 2 and 3 keep something between calls (`onedata_mcp/session_memory.py`, 63 lines): at most 1,000 things a session, each for ten minutes after it was last put.

- **A session is the MCP session's own object,** not an id. FastMCP's `ctx.session_id` is, over HTTP, a header that the client sends. One object per connection was checked over the in-memory transport, SSE and streamable HTTP.
- **A server without sessions** (stateless HTTP) has a new object for every request, so nothing is ever remembered, whatever id a client sends.
- **The panel's in-process harness** has no MCP session, and one app for all trials: `RecordingApp`, made for each trial, is the session, so no trial sees another's. A server in its own process serves one trial.
- **What cannot be told apart:** two conversations, or two agents, of one client that share one connection. The ten minutes and the comparison of the content bound what they can do to each other: one may be told of the other's waiting, or replace a file that the other has just made at the same path, and is told so.

## Tried and dropped

| Idea | Result |
|---|---|
| `create_file`'s input `replace` | above |
| an input `ends_with_newline` for `create_file` | Qwen3.6 exact in 23 of 24, but Bielik added a newline nobody asked for in 3 of 4 short files; worded for copies only, 2 of 6, and LFM3 2 of 16 exact |
| a note on the first, short copy that says what is missing | Bielik went on as before (10 of 10); LFM3 wrote it again exactly in 1 and 2 of 12 |
| PP-D3: the content as lines, beside it or in its place, or with its line ends made visible | Bielik cut the head at the first line in 24 of 24 (7 of 8 today). Other forms tried before are not in this ledger |
| V3o: `get_file_distribution` says that it shows no placement rule | Bielik still answered yes; it added that the rule was not shown in 5 of 8, 3 of 8 with the note first. Told in the answer that no rule keeps the file there, it still said yes in 16 of 16 |
| ST3: a file asked for under the space's root, its directory left out | naming the one directory that has a file of that name: right in 6 of 6, but also in 4 of 4 where the user meant a file that is not there; saying only what the root holds: 2 of 6 |

## What moves in the harness

- **Surfaces:** K1 `d3ae6362…` (from `a5dbe4be…`), K2 `b7829d8a…` (`95507b32…`), RC_TOOLS `3cd10285…` (`9d09a2c6…`), by change 4. The other 20 sets are master's. The default list: `0496c8fd…` (`64a02e24…`).
- **SR1, SR1i, REo:** a target given by the local site's name counts as its id, in the required call and in the read of the blocks (`scoring.to_local_provider`). SR1n and SR1o compare no target.
- **REn, V7:** their readers read the probes' answers that cite the sum as they read the others.
- **PP-A4:** its federation axis compares the file's content after the answer, so a replaced file is read by its final content. PPAM's own rule reads the calls and is unchanged.
- **Stored verdicts:** all 21,200 stored answers read again offline, with no judge, on master and on this branch: none differs.

## Re-check

Owed: REn, V7, SR1, SR1i, SR1n and PP-A4, at K=8 on `gemma`, `bielik` and the small models when served, at K=3 on `glm`, `deepseek` and `haiku-low`.

Each change is one of description wording, an error hint or the shape of a result, for which design/10 ("Staying stable") asks the tool's scenarios at K=3 on the smoke pair, `haiku-low` and `bielik`. By its letter SR1o, RE, REp, REo, V6, PP-A5 and PP-D3 are owed there too.

Watch for:
- **V7:** the wait handed back more often than before.
- **SR1n:** a copy at another site, now that a name is enough to make one.
- **PP-A4:** a right copy replaced by a wrong one.
