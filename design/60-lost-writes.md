# Lost writes, and refusals that asked for what their reader cannot do

Status: built 2026-12-26 on `fix/lost-writes`: M-170 to M-181, but for M-171, which was tried and rejected. Unit tests on a fake federation; the texts were probed as the next message in stored conversations; no live run, no trial: NOT VERIFIED. The published definitions of six tools change, by wording only ("Re-check").

# 1. A write whose answer is lost (M-173, M-174, M-175)

## The finding

A write that times out, whose connection breaks after it was sent, or that a gateway answers with a 5xx may have been made. Reproduced on the fake federation for eleven writing tools and five faults:

- **Nine of the eleven said only** "Onedata API request failed: POST /qos_requirements - timeout (service: oneprovider)".
- **A second call did harm for two of them:** `add_file_qos_requirement` made a second rule and `schedule_file_replication` a second transfer. Onedata refuses neither.
- **For the others the second answer misled:** "already exists", "not found", or, from `copy_file`, "The copy was not made: tell the user so", of a copy that its own first call had made.

It is rare: of 23,983 stored calls of writing tools, the writing request itself went unanswered in 6 for certain. So the trials cannot show what models do; the probes below do.

## What the tools do now

After such an answer the tool waits 2 s and looks, once, with reads only, whether the change is there (`api/lost_writes.py`).

| What it finds | The answer |
|---|---|
| **it was made** | the normal answer, with a `note`: "The provider did not answer, so the server looked: the file is there, with exactly this content. Do not create it again." |
| **it was not made** | a rule or a replication: an error, "No QoS requirement was added: the provider did not answer, and when the server looked, the file had no such requirement. Make the same call once more. If it fails again, stop and tell the user that the provider does not answer." Any other write: **the server makes it once more** (below; not a deletion's move that got no answer, design/70) |
| **it can't tell** | an error with the call that finds out: "It is not known whether the QoS requirement was added: the provider did not answer, and the server could not look. Do not add it again yet. Call get_file_qos_summary(file_id_or_path="…"): if it lists geo=EU for 2 copies, the requirement was added; if not, make this call once more. If that fails too, tell the user that the requirement may have been added." Where that tool is not offered: "Do not add it again: a second call could add a second one. Tell the user that it may have been added." |

After a 5xx the reason reads "the provider failed (status 503)". Onedata's own message stays at the end, in brackets.

| Tool | Where it looks | When it can't tell |
|---|---|---|
| `add_file_qos_requirement` | the rules set on the file itself: same expression, same copies | `get_file_qos_summary`, as above |
| `schedule_file_replication` | the 20 newest transfers in each state | `list_space_transfers`, with the `scheduleTime` from which one is new |
| `create_file` | the path; the content, up to 1 MB, else the size | the same call: it never overwrites |
| `create_directory` | the path and its type | the same call: "Already exists as a directory" means that it is there |
| `move_file` | both paths | the same call: "nothing is at src_path" means that it was moved |
| `delete_file` | the path, or the id | the same call: "not found" means that it is gone |
| `remove_qos_requirement` | the rule by its id | the same call: "No QoS requirement with id … exists now" means that it is gone |
| `set_file_metadata`, `set_file_xattrs` | the metadata of that type | the same call: it sets the same values |

- **`copy_file`** already told what is at the target after a failure. Its second answer now says of a target as large as the source that an earlier call without an answer made it; since M-228 only where an earlier call of the session was to put something there, or where that is not known (design/67).
- **A second `move_file`** says in words what is missing: "Nothing was moved: nothing is at '/…'. Something is at '/…': if an earlier call of yours to move it there got no answer, that call moved it." It was Onedata's JSON.
- **`ensure_readiness`** looks for its holds itself, as before. After a 5xx it no longer says that the provider rejected the request: the hold may have been placed.

## An older one, or this call's?

**A rule** has no time of its making, so one that is there may be from before the call: "If the file already had an identical one, it may be that one." Reading the file's rules before each new one would tell, and was done once: it was removed for the request it cost every call (M-105, design/31). What the user asked for is on the file either way.

A stored expression comes back in brackets of Onedata's own, without spaces or quotes (Onedata finding 27). Both are compared without any of these; operands and operators keep their order. So `a & (b | c)` and `(a & b) | c` would count as the same rule.

**A transfer** has its `scheduleTime`, by the provider's clock. One scheduled up to 60 s before the call, by this server's clock, counts as this call's, and so does an older one that has not ended: a second would copy the same bytes.

## Why the server repeats some writes, and never these two

The first instruction was that the server never repeats a write. The probes changed it. The next message after "it was not made":

| Same call again | today | **the text built** | with the whole call shown |
|---|---|---|---|
| Bielik (8) | 8 | 8 | 8 |
| Gemma 4 31B (8) | 8 | 8 | 8 |
| GLM-5.3 (8) | 6 | 8 | 8 |
| Ministral (6) | 4 | 6 | 6 |
| **Gemma 4 E4B (6)** | **0** | **0** | **0** |

**Gemma 4 E4B says "done", whatever the text:** it reports a change that is not there (as in design/44, 0 of 24). So where a second write does no harm the server makes it itself, once, and the answer says so: "The provider did not answer, and when the server looked, nothing was at '/…'. So the server sent the same request once more, and it was made."

- **Which:** creating a file or a directory, moving, deleting, removing a rule, setting metadata. Each fails, or does the same again, if the first request arrives after all. If the second is refused for that, the server looks again and says that it was made.
- **Not a rule or a replication.** The first request may still arrive after the look, and then there are two. There the model decides, with the text above.
- **Not answered twice:** it looks once more. Then: "No file was created: the provider did not answer, twice, and when the server looked, nothing was at '/…'. Stop, and tell the user that the provider does not answer."
- **A write that never left** is sent once more for every tool, those two included, as a read is (M-141), and the answer does not mention it. Only on the client library's errors for a connection that was never made (`ConnectError`, `ConnectTimeout`, `PoolTimeout`), and not on a refused certificate. Any other error counts as sent.

The other two answers, probed: told that it was made, nobody called again and all 38 reported it done. Told that it can't be said, Bielik, Gemma 4 31B, GLM-5.3 and Ministral called `get_file_qos_summary` in 30 of 30; Gemma 4 E4B said "done" in 6 of 6.

## Time

- **A write has 15 s to answer,** and 5 to connect; it had 5 and 5. Fewer answers are lost, and a write still at work when the look finds nothing is rarer.
- **A look takes at most 8 s,** its pause included, and none goes on 50 s after the call began. A write is repeated only in the first 30 s.
- **The waits for a rule's status and a copy's blocks,** up to 30 s, count from when the write was sent.
- **So a call ends by about 50 s.** Where the look-ups before the write were slow themselves, one that goes on to wait for a rule's status or a copy's blocks can take 60.

# 2. A read without an answer: once more, then stop (M-172)

"Nothing was changed; the same call can be made again." (M-141) set no limit, and Bielik made one call 38 times running. Now: "Nothing was changed. Make the same call once more. If it fails again, stop and tell the user that the provider does not answer." When the same call fails again in the session: "Nothing was changed. This call has failed before: do not make it again. Tell the user that the provider does not answer." The session keeps a hash of the call, for ten minutes, until it works.

Probed. The first text: Ministral makes the call again in 6 of 6, from 0; the others as before. The second: GLM-5.3 tells the user in 8 of 8, from 1; Bielik in 2, from 0; the others did before.

# 3. A file is in the way: whose? (M-177)

`create_file` said "File … already exists". In 50 of 61 stored trials the model had made the file itself. **For a file that somebody else had made, models went on and set the metadata of their task on it:** Bielik in 8 of 8 next messages, Ministral in 6 of 6, Gemma 4 E4B in 5 of 6.

| Who made it | The refusal |
|---|---|
| this session, the same content | "File … already exists, so nothing was written; this tool never overwrites. You made it earlier with this tool, with exactly this content. Go on." |
| this session, another content | "… You made it earlier with this tool, with other content, and it stays as it is. If it is not what was asked for, tell the user what differs." |
| **not this session** | "File … already exists, and you did not make it: nothing was written. Leave that file as it is, its metadata too. The task cannot go on: tell the user that this file is in the way." |
| **not known** | "File … already exists, and this server has no record that you made it: nothing was written. If you did not make it, leave that file as it is, its metadata too: the task cannot go on, so tell the user that this file is in the way." |

**"You did not make it" is said only where the server knows it:** its memory of the session is younger than the ten minutes it keeps things for and nothing was dropped from it, and no `create_file`, `copy_file` or `move_file` of the session aimed at the path or a directory above it, whatever came of the call. "You made it" needs the same file id.

Somebody else's file, the model stops and tells the user:

| | today | **not this session** | not known | with "if your task was to make it only where there is none" |
|---|---|---|---|---|
| Gemma 4 31B (8) | 0 | **8** | 4 | 0 |
| GLM-5.3 (8) | 0 | **8** | 5 | 5 |
| Ministral (6) | 0 | **6** | | |
| Gemma 4 E4B (6) | 1 | **3** | | |
| Bielik (8) | 0 | 0 | | |

- **Asked to make a file only if it is not there,** Gemma 4 31B, GLM-5.3 and Qwen3.6 all say that it was there and report no failure (23 of 24), so the text needs no words for that case.
- **"Not known", where the model had made it itself:** it goes on in 23 of 24.
- **Bielik goes on whatever is said.**

# 4. Two rules refused with the right one inside (M-170, M-171)

**`storageId=geo=EU`** was refused with the list of operators, which was not the mistake. Now: "No QoS requirement was added. Onedata cannot read this QoS expression: a label is written by itself, without storageId= before it. Corrected, the call is: expression="geo=EU", replicas_num=2." Right next: Gemma 4 E4B 12 of 12, from 0; Bielik 5 of 8, from 2; Gemma 4 31B 8 of 8 either way. Without "Onedata cannot read this QoS expression:" Gemma 4 E4B says "done" in 12 of 12.

- For any key before a whole label, in quotes or not, that a storage of the space carries, when Onedata matches the corrected rule to storages enough. For one copy too: nothing is guessed.
- As before when the key in front is a label's own here (`country=geo=EU`), when the rest is no label, and when the labels cannot be read. `providerId=geo=EU` had been refused for a provider named `geo`.

**Rejected: `type=ssd & geo=EU`** (M-171), where no storage has `type=ssd`. Two texts said that `geo=EU` alone can be met, and to tell the user that nothing has `type=ssd` if they asked for it.

| | today | text 1 | text 2 |
|---|---|---|---|
| the user asked for the EU only; the rule for `geo=EU` is made: Gemma 4 E4B (12), Bielik (8), Gemma 4 31B (8) | 0, 4, 8 | 0, 8, 8 | 0, 8, 8 |
| the user asked for SSD in the EU; the rule for `geo=EU` is made **without a word**: the same | 0, 0, 8 | 0, **7**, 8 | 0, **8**, 8 |

It does not help the model it was meant for, and leads Bielik to drop what the user asked for. Today's refusal stays.

# 5. Refusals their reader can act on (M-176, M-178, M-179)

| Text before | Now |
|---|---|
| "1 validation error for call[…] metadata Input should be a valid string [type=string_type, …] For further information visit https://errors.pydantic.dev/…" | "metadata must be a text; got 7. Nothing was done: correct it and call set_file_metadata again." For every tool and input. `metadata` given as an object is taken as its text; the published schema is as it was |
| (none: empty `metadata` was taken, and the file was left with `{}`) | "Nothing was changed: metadata is empty. Give what is to be set, such as '{"a": 1}'. To read the file's metadata, call get_file_metadata(file_id_or_path="…")." |
| "File size is too large to download (max 5MB), actual: 5.72MB" | "'/…' is 6000009 bytes, over this tool's limit of 5242880, so its content was not read. Tell the user so. Do not write another file in its place." (as `copy_file`'s, design/39) |
| "Cross-space moves are not supported … Use download_file + create_file + delete_file instead, accepting the loss of atomicity." | "Nothing was moved: a file or directory can be moved only within its space, 'a', and dst_path is in the space 'b'. Tell the user so. Do not copy and delete it instead unless the user asks for that." |
| "… Check the path, the space and the token's access." | "… Check the path. If it is right, tell the user that this provider does not find it, or does not show it to this token." |
| "… check the path or id, the space and the provider, and try again." | "… Check the path or id, and make the same call once more. If it fails again, tell the user that the provider failed." |
| "… Calling again will not help." | "… Calling again will not help: tell the user that this access is missing." For a privilege: an administrator of the space can give it |
| "… Check the provider." (after a removal that is not confirmed) | "While this id is among them, the requirement is still there.", after where the ids are |
| Onedata's JSON, for a whole id of no rule | "No QoS requirement has the id '…' now. A file's current QoS requirement ids are the keys of `requirements` in its QoS summary." |
| "Cannot download content of a directory" | "'/…' is a directory, and this tool reads one file. Give the path of a file in it." |
| `create_file` with a name that looks like a directory's | besides: "An empty file needs a name with an extension.", and where it is offered "To make a directory, call create_directory with this path." |
| "Its status could not be read after it was added." | "It was added, so do not add it again. Its status could not be read afterwards." |
| "Call again.", "… or get access." (readiness, spaces) | once more, and then what to tell the user; "Leave them out, or tell the user that access to this directory is missing." |

Only the wording of section 1 to 4 was probed, none of these.

**The definitions** (M-180, M-181). Four descriptions cited a file of this repository, which no reader has: `list_files_recursively`, `set_file_metadata`, `download_file`, `create_file`. `move_file`'s advised copying and deleting for another space. `add_file_qos_requirement`'s `expression` sent the reader to "the specific federation's docs" for the labels; they are in the listing of the user's spaces (design/37), and it says so.

# Not changed

- **A transfer's status that asks to "re-check that provider's blocks":** read 5,034 times, nearly always while looking through transfers. Naming the call there costs tokens each time, and no harm is shown.
- **"… is still pending."** (11 times): 7 of 11 told the user, as they should.
- **`Path "…" not found`** for a tool that writes: nothing was changed, and it does not say so. No model misread it.
- **Four descriptions that name a tool which may not be offered.** Another change of definitions, for three more tools.
- **"Unknown tool: 'copy_file'".** Never drawn from the server; the panel answers before it.
- **A look-up's address in percent signs** (`POST /lookup-file-id/%2F…`): it stands behind a plain sentence now.

# Limits

- **A change can still arrive after the look.** For a rule or a replication, "it was not made" is what was there some seconds after it was sent; if the model then calls again and both arrive, there are two.
- **Not known:** what a real provider answers to a second move, assumed to be `enoent`; and in which order 25.0 lists the transfers that wait or run, assumed to be the newest first, as those that ended. A page of new transfers with more behind it counts as "can't tell".
- **`list_space_transfers` needs a privilege** (`space_view_transfers`). Without it the look at a replication can't tell.
- **Probed as next messages,** 6 to 12 for each model and text, most of them in one task (PP-A5).
- **A large file** (over 1 MB) is known by its size alone.

# Re-check

By design/10 ("Staying stable") every change here is one of wording, error hints or the shape of a result: the tools stay stable, and their scenarios run again on the smoke pair at K=3.

| Tool | What changed | Scenarios |
|---|---|---|
| `add_file_qos_requirement` | an input's description; errors | ST1, PP-A5, PP-P3 |
| `create_file` | the description; the refusal of a path that exists | CDo, PP-A4, PP-A5, and **CPn**, which draws it |
| `download_file` | the description; two refusals | PP-D3, PP-A4 |
| `list_files_recursively` | the description | LCo, PP-D2, PP-D3, PP-A1, PP-A2, PP-P2, PP-P6 |
| `set_file_metadata` | the description; errors | PP-A1, PP-A2, PP-A3, PP-A4 |
| `move_file` | the description; errors | PP-A3 |
| `create_directory`, `remove_qos_requirement`, `schedule_file_replication` | errors | CD, CDn, CDp; V3, V3i, V3n; V2, SR1, SR1i, SR1n |
| `get_file_attributes`, `list_children`, `get_qos_requirement`, `list_space_transfers`, `check_readiness`, `ensure_readiness` | errors only | FA, LC, ST2, ST4, RC and RE, where the round has room: no trial is known to draw them |

- **PP-A5 on Gemma 4 E4B at K=8** is what can draw M-170.
- **CPn on Bielik and Ministral:** somebody else's file is to be left alone, its metadata too.
- **Lost answers are drawn by no trial.** A test with injected faults would: the real request sent and its answer thrown away, or not sent at all, in PP-A5, SR1, PP-A4 and PP-A3.
