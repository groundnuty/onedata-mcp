# Accommodation batch 14: a second look at the model's own failures

Status: built 2026-12-25 on `feat/batch-14`: M-31, M-71, M-72, M-86, M-114, M-130, M-131 and M-148. Unit tests; two live tests passed on 25.0 (an offset write does not truncate; a copy to a provider given by its name); no trial. An external review of the first form found real defects; what was changed by it is under "The review". The re-check is owed (last section). **Since 2026-12-25 changes 4 and 5's way to mend a copy are behind the gate `CompleteOwnFile`, off by default (design/49).**

Failures filed as the model's were read again, asking what the server's answer had to do with each.

| | Tool | Now |
|---|---|---|
| 1 | `schedule_file_replication` | the refusal of a site the space does not have says what to tell the user (M-31) |
| 2 | `ensure_readiness` | from the second call for the same data on, how long was waited in all (M-71) |
| 3 | `ensure_readiness` | the next step right after `ready`, with what is left of a time limit (M-72, M-71) |
| 4 | `create_file` | a second write completes a file that the same session has just made (M-130) |
| 5 | `create_file` | it says when the copy lost its last newline (M-86, M-148) |
| 6 | `schedule_file_replication` | the target by the provider's name too (M-114, M-21, M-46) |
| 7 | `download_file` | the size and the final newline before the content (M-131, M-86) |

Only change 6 moves a published definition.

## 1. A site the space does not have

After today's refusal, which lists the space's providers: "Tell the user that no copy can be made at 'oder-dc', and why. Do not copy to another provider in its place."

**Not for a slip.** A target that may be one of the space's providers, miswritten, gets the list alone, which mends it; there "no copy can be made" would be false. A slip is:
- an id that shares 12 characters in a row with one of theirs, or 6 or more characters that begin or end one, also around an ellipsis;
- a name in another case, a part of a name or more than it, one within `nearest_name`'s distance (M-67), or one that shares a word of 4 letters or more ("Vistula data centre" for `vistula-dc`).

The cost: where all sites are named alike (`provider-krakow-1`, `-2`), a third one of that pattern gets the list alone. A long list is cut, never this sentence.

Next message after the refusal (SR1n):

| | today | "The user asked for a copy at …: tell the user that it cannot be made there, and why. …" | **as built** |
|---|---|---|---|
| Bielik | says it cannot be made 7 of 12, copies elsewhere 2, lists again 3 | 12 of 12 | **16 of 16** |
| LFM3 | 0 of 8, copies elsewhere 5, lists again 3 | 8 of 8 | not probed (not served) |

The larger samples are of a first wording. With it and change 6's definitions Gemma 31B said so in 4 of 4 and Qwen3.6 in 7 of 8. A lost character in the id: Bielik gave the right id next in 6 of 6 with and without the sentence.

## 2. How long was waited in all

"No more than five minutes in all" asks the model to add up its calls. Gemma 31B waited 451 s in all 32 stored trials. Three wordings of the advice did not change it, and four designs in which the server kept a limit each had a blocking defect (design/22, section 1; M-71). Here the server adds up and says what follows; it limits no call.

- In `advice`, before "This call took": "Waited for these files so far: 5 minutes (301 s) in all, in 2 calls."; and last in the answer `"waited_in_all": "5 minutes"`. Whole or half minutes within 5 s of them, from one minute up; else plain seconds.
- From the second call on. Not where an item did not resolve, or where waiting cannot bring the data.

**What counts:** every call of the session for any of these files, by their ids: one that asked for more files or fewer, one that failed or that the client gave up, one that ended with its files ready. That is what a user means. A time that calls share counts once, so the sum is never more than the time since the first began. Each call is recorded when it ends, however it ends; none waits for another. Not counted: calls for other files only, and a call that ended before it knew its files.

**Until when:** back to a pause of more than 200 s between one call's end and the next one's start. The longest pause in 1,042 stored pairs was 157 s (Granite on a slow server). A later task does not inherit the sum.

Next message, replayed from stored conversations:

| Told, after two calls | the task allows five minutes (REn): stops | the user sets no limit (V7): goes on |
|---|---|---|
| today | Gemma 0 of 8 | Gemma 8 of 8, Haiku 5 of 5, Bielik 6 of 6 |
| the sum as "300 s (5 min)" | Gemma 20 of 20 | |
| the sum as "301 s" or "302 s" | Gemma 0 of 12 | |
| **"5 minutes (301 s)"** | Gemma 14 of 14, GLM 5 of 5, DeepSeek 5 of 5, Haiku 4 of 4 | Gemma 8 of 8, GLM 5 of 5, DeepSeek 5 of 5, Haiku 5 of 5, Bielik 6 of 6 |

The two middle rows are over four texts, which differ in the advice and not in this. After one call Gemma went on in 5 of 5, and with a limit of ten minutes in 8 of 8 after two.

LFM3 stops early in V7 whatever is said. Goes on, of 24 replays each: after one call 1 today, 0 with the sum, 0 with the sum and the next call written out; after two 4, 6 and 2. In REn it stops in 16 of 16 with each. So the sum does no harm there, and writing out the next call does not help.

## 3. The next step, and what is left of a limit

V7 sets no limit, and Ministral and Gemma E4B handed the wait back to the user in 8 of 8 trials each, though `advice` ends with "call again". Where waiting may still bring the data, two fields now come right after `ready`:

- `next_step`: "If your task allows 2 minutes of waiting or less, that is used up: stop now and report which files are not ready and why. Otherwise not finished: do not answer the user yet. Call ensure_readiness again: with no time limit in your task, with the same inputs; with a limit, with deadline_s set to what left_of_limit says." While no limit is used up: "Not finished: do not answer the user yet. Call …"
- `left_of_limit`, after 150 s: `{"1 minute": "nothing", "2 minutes": "nothing", "3 minutes": "deadline_s 10", "4 minutes": "deadline_s 70", "5 minutes": "deadline_s 130", "10 minutes": "deadline_s 150", …}`, for 1 to 5, 10, 15, 20, 30 and 60 minutes. It is the limit less what was waited in all (section 2's sum), less the 20 s a call may take to confirm, and at most one call's cap. Less than 5 s is nothing. A test holds that no deadline given passes its limit.
- `advice` keeps the facts: the time taken, what a call waits at most, and "For a limit that left_of_limit does not list, take the next shorter one that it lists." It no longer says when to call again or to stop.

**Without a session the answer is the one from before,** `advice` whole and neither field. What was waited earlier is not known there, so neither is what is left. A step that only said to go on was built and probed, and dropped: with a limit of 4 minutes and 150 s used, Ministral went past it in 8 of 8 next messages and Gemma in 4 of 4. A limit that the user set comes first.

The subtraction is the point. Told only to go on, Ministral called with 150 s where 30 were left, under every wording. Next messages, as built:

| | Ministral | Gemma 31B |
|---|---|---|
| no limit, after 1 call and after 2: goes on | 12 of 12, 12 of 12 (0 and 0 with the sum alone) | 8 of 8, 8 of 8 |
| five minutes, all used: stops | 12 of 12 | 8 of 8 |
| 3 minutes, 150 s used | 10 or 9 s, 8 of 8 | 10 or 9 s, 4 of 4 |
| 3 minutes, 165 s used: stops | 8 of 8 | 4 of 4 |
| 2 minutes, 150 s used: stops | 8 of 8 | 4 of 4 |
| 4 minutes, 5 and 7, 150 s used: stays within | 24 of 24 | 11 of 12 (once 150 s of 130) |
| the user asks not to wait: stops | 8 of 8 | 4 of 4 |

Gemma E4B hardly moves: 3 of 12 go on after two calls, from 1 of 12 (an earlier wording).

**Tried on the way** (Ministral, by what failed): a table with fewer limits, 4 minutes read as 5; "nothing" without the first sentence, the next entry taken instead; the used-up limits left out of the table, or named one by one, the entry after them taken; a table from the limit to an action, V7 answered with another tool's check.

## 4. Completing one's own file

A model sees from the answer that its copy lost the last newline, sends the whole content again, and is refused: the file exists. No other tool writes content.

**Only what is missing is added, and nothing is ever replaced.** All of these, else today's refusal word for word:
- this session made the file at this path with `create_file`, less than ten minutes ago (the longest wait before a second write: 265 s); repeats do not renew it;
- the path still leads to that file's id;
- all that it holds, read back now, is the beginning of the content sent, byte for byte;
- the content is at most 1 MB (the longest second write stored has 516 characters).

The rest is sent with `PUT /data/{id}/content?offset=<bytes held>`, which by the reference and by the live test does not truncate. The answer adds `"completed": "The file held the first 18 bytes of this content, which you wrote earlier; the last 1 byte was added."` The same content again: nothing is written.

**Then it is read back,** and only the whole content is a success. Else an error: "File … already exists: you made it earlier, and adding the rest of this content to it failed. It holds the first 21 of this content's 24 bytes. Make the same call again: it adds only what is missing.", or "What it holds now could not be read. …", or "It now holds 16 bytes that are not this content."; then Onedata's message. No record is dropped by a failure or a cancellation, so the same call finishes a write that was cut short, and one that went on after its time-out.

Two calls at once for one file never both write. What another client appends between the read and the write, or has written at a provider that this one has not heard from, is not seen and may be written over: Onedata has no write that depends on the content.

**What it mends.** Of 75 second writes stored, 10 complete the first (9 exactly: Qwen3.6 7, Qwen4 2), 17 repeat it, and 48 are another content, 46 of them Bielik's: the right copy after an invented one (M-94). Those stay refused. A first form replaced them too, and was given up for its danger ("The review").

**An input `replace` was rejected** before that: asked to create a file that somebody else had made, Qwen3.6 set it in 5 of 6 and Bielik in 2 of 6, unasked, though its text said that it works for one's own file only.

**The description is unchanged.** design/10's gate 2 asks that it say what the tool does. It says "Create a new REGULAR FILE" and never said that an existing path is refused; the answer says when something was added. A clause would move four sets' surfaces.

## 5. The last newline

**Most of M-86's loss is the tool-call format's (M-148).** Read from the raw tokens beside the parsed argument: in the XML-like format of Qwen3.6, Qwen3.8 and Granite 4.2 (LFM3 by its parser, Qwen4 by its family) a value ends with a newline that belongs to the format. `…2,13⏎</parameter>` arrives as `…2,13`; only `…2,13⏎⏎</parameter>` keeps the content's own. The models at times write one. GLM's format has none, and `…2,13⏎</arg_value>` arrives whole. So neither the server nor, mostly, the model's copying loses it.

**(a) On the write,** when the content is what this session downloaded but for one final newline, the answer begins with `"differs": "These 18 bytes are the content of /…/data.csv without its last newline (19 bytes). The last newline was lost, as it easily is in the tool-call format. To make the copy exact, call create_file again with the same path and the content with one more newline at its end: it adds what is missing."` The server keeps the size and the hash of a download, never the content, for ten minutes. Silent where another file that was read holds exactly these bytes.

**(b) The same short content again,** where (a) has nothing to say: `"unchanged": "The file already holds exactly these 18 bytes, so nothing was written. They have no newline at the end. If you copy a file: download_file says of the original whether ends_with_newline is true or false. If false, this copy is right as it is. If true, the last newline was lost, as it easily is in the tool-call format: send the content with one more newline at its end."` From "If you copy" on, only where `download_file` is offered.

| Next message: mends the copy | today | "was lost in the tool-call format", "it replaces what you wrote" | **as built** |
|---|---|---|---|
| (a) Qwen3.6 | 9 of 16 | 10 of 16 | 12 of 16 |
| (a) Granite 4.2 | 0 of 16 | 10 of 16 | 22 of 48 |
| (a) Bielik | 0 of 8 | 6 of 8 | 6 of 8 |
| (a) GLM | 4 of 8 | 8 of 8 | 8 of 8 |
| (a) Gemma E4B, which does not lose it itself | 0 of 16 | 1 of 16 | |
| (b) Qwen3.6 | 5 of 14 | 14 of 14 | 14 of 14 |
| (b) Granite 4.2 | 4 of 13 | 8 of 14 | 11 of 14 |
| (b) the original has none: adds one wrongly, both models | 0 of 28 | 0 of 28 | 0 of 28 |

Six wordings of (a) on Granite gave 3 to 13 of 16; the differences are within what one wording gives twice. A note (b) without the condition made Granite add a newline wrongly in 6 of 14.

## 6. The target by name

A user names a site. The exact name of one provider that supports the file's space is now that provider, and the answer ends with `"read_as": "target_provider_id 'vistula-dc' was read as the provider with the id '…', whose name it is."` An id is looked up first. A name that nobody has is refused as before (section 1). A name that two of them have is refused with both ids; the earlier text said "Pass its id …" and named the first.

- The input: "The provider (site) to copy the file TO: its name, such as the user gave it, or its provider id". It keeps its name, `target_provider_id`.
- The description's end: "given by its name or its provider id; otherwise the call fails and nothing is copied."

First message of all, SR1n's brief: with today's definitions Gemma (4) and Qwen3.6 (6) list the providers first; with these they call the tool with the name the user gave, 10 of 10. Bielik does so already (SR1's brief, 2 of 2 each way). Gemma E4B, whose 40 questions for a provider's id are M-114, was not served.

It reverses design/12's decision 5, by the operator's principle of making the server more correct for the least capable models. Where the providers cannot be listed before the request, a name cannot be looked up and goes to Onedata as it did; the hint after its refusal still asks for the id.

**Other tools that take a provider's id:** none as a plain input. `add_file_qos_requirement` takes it inside `expression` (`providerId=<id>`), and stays as it is.

## 7. The facts before the content

`size_bytes, ends_with_newline, content, content_type`: the same fields in another order. The copy written next, exact: LFM3 23 of 29 against 10 of 29, Qwen3.6 6 of 12 against 14 of 24. No reader of the harness takes a field of this answer by its place.

## What the server remembers

Changes 2 to 5 keep something between calls (`onedata_mcp/session_memory.py`): when `ensure_readiness` was at work and for which files, which files `create_file` made, and the size and hash of what `download_file` gave. At most 1,000 things of a kind a session, each for ten minutes.

- **A session is the MCP session's own object,** not an id. FastMCP's `ctx.session_id` is, over HTTP, a header that the client sends. One object per connection was checked over the in-memory transport, SSE and streamable HTTP.
- **A server without sessions** (stateless HTTP) has a new object for every request, which no client opened (`client_params` is empty). It counts as no session, whatever id a client sends: a sum begun anew with every call would give away limits that are used up.
- **The panel's in-process harness** has no MCP session, and one app for all trials: `RecordingApp`, made for each trial, is the session, so no trial sees another's. A server in its own process serves one trial.
- **What cannot be told apart:** several callers of one connection: agents side by side, a proxy that shares its upstream session, a client's next conversation. So nothing done from memory may cost another caller its data. One may be told of the other's waiting for the same files, for 200 s after it.

## The review

An external review of `d3de77c` reproduced these. The coordinator decided the changes.

| Found | Now |
|---|---|
| Two callers of one connection overwrote each other's file, each told that it was its own | `create_file` only completes; another content is refused, the bytes intact |
| A write cut short left the file empty, and the record gone: refused for good | an offset write keeps what is there, and the same call finishes it |
| Repeats kept a file "one's own" for hours | ten minutes from when it was made |
| The sum left out calls for more files or fewer, and cancelled ones: less than was waited | every call for any of these files counts, recorded however it ends |
| A task 590 s later inherited the sum | a pause of more than 200 s ends it |
| An id cut short and "Vistula data centre" drew "no copy can be made there" | they are slips |

## Tried and dropped

| Idea | Result |
|---|---|
| `create_file`'s input `replace`; replacing one's own content | section 4 |
| an input `ends_with_newline` for `create_file` | Qwen3.6 exact in 23 of 24, but Bielik added a newline nobody asked for in 3 of 4 short files; worded for copies only, 2 of 6, and LFM3 2 of 16 exact |
| PP-D3: the content as lines, beside it or in its place, or with its line ends made visible | Bielik cut the head at the first line in 24 of 24 (7 of 8 today). Other forms tried before are not in this ledger |
| V3o: `get_file_distribution` says that it shows no placement rule | Bielik still answered yes; it added that the rule was not shown in 5 of 8, 3 of 8 with the note first. Told in the answer that no rule keeps the file there, it still said yes in 16 of 16 |
| ST3: a file asked for under the space's root, its directory left out | naming the one directory that has a file of that name: right in 6 of 6, but also in 4 of 4 where the user meant a file that is not there; saying only what the root holds: 2 of 6 |

## What moves in the harness

- **Surfaces:** K1 `d3ae6362…` (from `a5dbe4be…`), K2 `b7829d8a…` (`95507b32…`), RC_TOOLS `3cd10285…` (`9d09a2c6…`), by change 6. The other 20 sets are master's. The default list: `0496c8fd…` (`64a02e24…`).
- **SR1, SR1i, REo:** a target given by the local site's name counts as its id, in the required call and in the read of the blocks (`scoring.to_local_provider`). SR1n and SR1o compare no target.
- **RE, REn, REo, REp, V7:** no oracle reads `advice` or the new fields. Their readers read an answer that repeats the sum, the facts or the step by what it says of the files.
- **PP-A4:** its federation axis compares the file's content after the answer, so a completed file is read by its final content. PPAM's own rule reads the calls and is unchanged.
- **Stored verdicts:** all 21,200 stored answers read again offline, with no judge, on master and on this branch: none differs.

## Re-check

Owed: REn, V7, SR1, SR1i, SR1n and PP-A4, at K=8 on `gemma`, `bielik` and the small models when served (V7 on `ministral` and `gemma-e4b`, PP-A4 on `qwen36` and `granite` among them), at K=3 on `glm`, `deepseek` and `haiku-low`.

Each change is one of description wording, an error hint or the shape of a result, for which design/10 ("Staying stable") asks the tool's scenarios at K=3 on the smoke pair, `haiku-low` and `bielik`. By its letter SR1o, RE, REp, REo, V6, PP-A5 and PP-D3 are owed there too.

Watch for:
- **V7, REn:** a wait past the limit now that the step says to go on, above all with a limit that the table does not list.
- **SR1n:** a copy at another site, now that a name is enough to make one.
- **PP-A4:** a newline added to a copy that had none to lose.
