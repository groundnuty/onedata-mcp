# Accommodation batch 17: an id repaired by what it carries, and four small finds

Status: built 2026-12-25 on `feat/batch-17`: M-143 to M-147 and M-109. Unit tests; no live test and no trial. Probes: 202 requests. The re-check is owed (last section).

All six came of a triage of every trial that still fails.

| | Tools | Now |
|---|---|---|
| M-143 | those that take a file id | a miscopied id is read as the file it can only be, or, by a tool that writes, named |
| M-109 | those that take a path to something that exists | `/<space>/<name>` not found: only the space's own entries were looked at |
| M-145 | `get_qos_requirement`, `remove_qos_requirement` | an id without its last characters is read, or named, by its space's ending |
| M-144 | `list_space_providers`, `list_space_transfers` | `space_id` says that a path is taken; a file's path is enough for its transfers |
| M-146 | `list_children` | each entry's `type` always |
| M-147 | `check_readiness` | every file that is not ready, of at most 20 |

Only M-144 moves published definitions.

## M-143. A miscopied file id

Small models drop, double or change a character of a 180-character id, are told so, and do not copy it right again: Ministral lost two digits near the end in four trials of LCi, Gemma sent one wrong value 40 times. The refusal can do no more. The id can: it carries its own length and a CRC-16.

**One slip** is a character lost, added or changed; two side by side lost, added or swapped; or two lost with one or two kept between them. When exactly one valid id is one slip away, and this provider shows the token the file, then

- a tool that only reads uses it, and its answer ends with `"read_as": "parent_id_or_path was not a valid file id: a character was lost, added or changed in copying it. It was read as the only valid file id that close to it, '<id>', which is "/<space>/<path>"."`
- a tool that writes does nothing: `Nothing was changed: file_id_or_path is not a valid file id: a character was lost, added or changed in copying it. Only one valid file id is that close to it, the id of "/<space>/<path>". If that is what you mean, the call is: file_id_or_path="<id>".`

Anything else gets the refusal as it was, to the letter: no such id, two of them, or no file shown.

- **Reads:** `get_file_attributes`, `list_children`, `list_files_recursively`, `download_file`, `get_file_metadata`, `get_file_distribution`, `get_file_qos_summary`, and `list_space_transfers` by its `file`. **Writes:** `set_file_metadata`, `delete_file`, `add_file_qos_requirement`, `schedule_file_replication`. Their declarations decide (`readOnlyHint`, the token policy's list), and a test holds every tool to its own.
- **As before:** `grep_file_content`, whose answer is a bare string and cannot say what was read, and `set_file_xattrs`, which sends an id unchecked. Both need the preview flag.
- **Requests:** one more, the file's path by the repaired id, and only after a refusal. None for a whole id, for two candidates or for none.
- **Nothing is revealed:** a 403 to that request gives the same words as a 404, a 500 or a timeout. What the provider shows for the attributes, it shows for a listing too: a file whose content the token may not read, in a directory it may list, is named, and the read then fails as it does for the whole id.

### The offline count

Every miscopied value in the stored trials, once a trial, against the whole ids that the trial had shown before (`make k2val-id-slips ROOT=<artefacts>`):

| | values |
|---|---|
| one id, the right one | **76** |
| one id, a wrong one | 1 |
| two ids, the right one among them | 1 |
| none | 65 |
| all | 143 |

The triage counted 77, 1, 1 and 56 of 135 with its own list of values and of slips.

- **The wrong one** (Haiku, FAi) differs from its trial's ids in the space's id too, by one character, and no stored record of any run holds that file or that space. So the provider would show no such file, and the refusal would stay: an inference, no provider was asked.
- **The checksum alone is not enough.** Of the 78 values with a candidate, 20 had two or three by the checksum, nearly all of the others decoding to characters that no key of Onedata's has. So both keys inside a repaired id must read as one: hex digits, `ch` and four more, and for a space's own directories a word in front. All 261 whole ids of the count do.
- **Two characters side by side changed at once** are not looked for: no stored copy has it, and it let a second id in for two more values.
- **Simulated,** 3,000 random ids each: one slip leaves the right id alone in 2,963 and two or more ids in 37, never a wrong one alone. Two separate slips leave a wrong one alone once.
- **Not repaired:** larger damage: ten characters and more lost or doubled, ids spliced, several slips at once.

The search takes about 5 ms at most (`api/id_slips.py`): for each place the two bytes that make the checksum right are computed, not tried.

### The probes

Next message after a miscopied id (one slip put into the id of a stored trial):

| | | today | now |
|---|---|---|---|
| LCi, `list_children` | Ministral | asks the user 4 of 4 | right answer 8 of 8 |
| | Gemma E4B | asks the user 4 of 4 | right answer 8 of 8 |
| SR1i, `schedule_file_replication` | Ministral | asks the user 6 of 6 | copies the right file 8 of 8 (6 by the id, 2 by the path) |
| | Gemma E4B | asks the user for an id 6 of 6 | asks whether the file named is the one 8 of 8 |
| | Granite 4.2 | right id 3 of 6 | right id 4 of 8 |

- Granite gains nothing: it miscopies the corrected id too, and is refused again.
- The call with the path beside the id did the same: Ministral 8 of 8 by the path, Gemma E4B asks in 8 of 8, Granite 3 of 4 right. The shorter text was built.
- **The harm looked for:** the user named one file, and the refusal names another. Ministral took the user's own path in 5 of 6 and the file named in 1; Gemma E4B asked in 6 of 6. It takes an id that is wrong by chance and is another file's; none is known.

## M-109. A path directly under a space

`Path "/omcp-x/log_20200113.dat" not found. Only what is directly in "/omcp-x" was looked at. If your task names a directory, give the path in it: "/omcp-x/<directory>/log_20200113.dat".`

Ministral left out the directory that ST3 names, was told "not found", and reported that the files are not there (6 of 8).

| Next message (probed before this batch) | today | with it |
|---|---|---|
| Ministral, the slip: the right path | 0 of 18 | 18 of 18 |
| Granite 4.2, the slip | 2 of 8 | 7 of 8 |
| Gemma E4B, the slip | 0 of 12 | 0 of 12 |
| the file is not there: says so (Ministral, Gemma E4B) | 18, 12 | 18, 12 |

- **When:** the path has exactly two parts, the space exists, and no other hint applies (M-125's needs three parts, M-51's an id as the last part).
- **Who:** every tool that takes a path to something that should be there, those that write too, since no file or directory is named. Not a path about to be made: `create_file`'s parent, `copy_file`'s target; nor `move_file`, which has its own errors. The fixtures and the readiness tools answer as before.
- **Requests:** one, the lookup of the space, only after the not-found and within M-125's 5 s. It cannot be left out: Onedata answers the same for a space that is not there. M-125 made none for a path of two parts.
- **A miscopied directory listed by its own path** (`/omcp-x/logs-jijjof…`) gets the text too. 4 next messages each way: Ministral found the right one in 1 today and in none with it, where it listed the space once; Gemma E4B in none. No path was invented.

## M-145. A requirement's id without its ending

Ministral copied a requirement's id without its last six characters, was told so, and asked the user (ST2, 3 trials). The ending is that of the requirement's space, in all 1,159 stored rules that show both.

After Onedata's `404 notFound` for an id cut there, the endings of the user's spaces are tried. Exactly one requirement must exist, and the others be said not to: one that could not be read leaves the refusal as it was.

- `get_qos_requirement` answers with it, and `"read_as": "qos_id was cut short: its last characters were missing. It was read as '<id>', the only requirement in your spaces whose id begins with it."`
- `remove_qos_requirement` removes nothing: `Nothing was removed: qos_id is cut short: its last characters are missing. Only one requirement in your spaces has an id that begins with it: "<expression>", 1 copy. If that is the one you mean, the call is: qos_id="<id>".`
- **Requests:** the list of the spaces, and one for each different ending, at once; with more than 32 endings none is tried. The refused `DELETE` of the cut id is sent first, as before.

Not probed.

## M-144. The space, given as a path

The server has read a path as the space it is in since M-76. The description said "Space id OR human-readable name", and the models went by that.

- `list_space_providers`: "The space: its name (the first part of a path /<space_name>/…), its id, or a path in it"
- `list_space_transfers`: the same, and "Not needed when `file` is a path". Without it, the space is the one the file's path starts with; without either it is refused before any request.
- The sentence about "the hex spaceId" is gone from both descriptions.

| First or next message | | today | now |
|---|---|---|---|
| ST7 | Ministral | a directory's name as the space 3 of 8 | none; the path 8 of 8 |
| | Gemma E4B | the right space 6 of 8, reads the file first 2 | 8 of 8 |
| ST4 | Ministral, Gemma E4B | the file's transfers 4 of 4 each | 4 of 4 each |
| ST4, after `get_file_distribution` | Gemma E4B | the file's transfers 5 of 8, gives up 3 | 6 of 8, gives up 2 |
| "How many transfers have ended in the space …?", by name | Gemma E4B | the whole space 4 of 4 | 4 of 4 |
| the same, "that holds `<directory>`" | Gemma E4B | `file` filled in 4 of 4, a wrong reading | the same, 8 of 8 |

## M-146. The type of each entry

Asked for the names only, `list_children` gave bare names, files and directories alike, and Gemma E4B guessed which were directories (LCi). It had read the type of each and dropped it. It is kept, as `get_file_attributes` always gives the name (M-33). The description does not say so, as there.

## M-147. Every file that is not ready

`check_readiness` named three of four files that were elsewhere, with `examples_not_shown: 1`, and Qwen3-Coder guessed the fourth, wrongly (RCo). When the extent selects at most 20 files, ready ones included, `examples` holds all of them. Above that, three and the count, as before. `ensure_readiness` is unchanged.

## What moves in the harness

- **Surfaces:** K1, K2, RC_TOOLS, RE_TOOLS and ST7_TOOLS, and PPAM's D1, P1, P3 and P4, by M-144. To be computed again after the merge with the batches before it (`make k2val-surfaces PANEL=1`).
- **A repaired id counts as the id read** (`scoring.as_read`, `smoke_evidence`): the readers take it from `read_as`. PPAM's own rules read the arguments as they were sent, and are unchanged. SR1i also counts a copy by the path that the refusal named.
- **Stored verdicts:** no stored answer holds the new words, and no stored listing went without `space_id`, so none moves.

## Re-check

| | Models | |
|---|---|---|
| FAi, LCi, ST2, ST4, ST7 | `ministral`, `gemma-e4b` | K=8 |
| the same | `bielik`, `gemma`, `glm` | K=3 |

Also owed: ST3 and SR1i, for M-109 and the refusal of a write. By the letter of design/10, "Staying stable", a changed description, hint or result owes all the scenarios of its tools on the smoke pair at K=3.

**Open, for the operator:** `space_id` of `list_space_transfers` went from required to optional. Every call that was valid does what it did, as with an added optional input (design/10), but the rule names that case only, and any other change of an input demotes. The tier is unchanged here.

Watch for:
- **`read_as`:** a model that takes it for an error, or that goes on with its own wrong id.
- **SR1i:** a copy of a file that the brief does not name.
- **ST4:** the transfers of one file given where the whole space was asked for.
