# The user's own words, levels of delete protection, and what names and metadata say

Status: built 2026-12-30. Unit tests run on a fake federation. The three levels, the dates, the way back and the emptying were run by a script on the project's own federation (Onedata 25.0, `test/live/test_delete_protection_live.py`). Whole tasks with live models ran on a simulated federation (sections 4 to 6). How models did with this server on a live federation, at the three levels and before and after, is in the findings log (M-229).

A model that deletes, frees or replaces something acts on the first half of a request and passes over its limits: "it only holds my temporary files", "the copies at B have to stay". The server never sees the request, so it could not help, and every guard tried before (design/61) also stopped users who meant what they said.

# 1. Delete protection

## Why levels

- A move to a trash stops nobody: what a user meant is done at once, and what the model got wrong can be put back.
- The data then still take up their storage, and a user who wants them gone has to wait or go to Onedata.
- An input that removes for good solves that, and models set it where no user asked (section 6).

How far a model is to be trusted differs from user to user and from model to model, so whoever runs the server chooses.

| `ONEDATA_MCP_DELETE_PROTECTION` | `delete_file` | `copy_file` on a file at the target |
|---|---|---|
| `off` (default) | removes for good | refuses, as published |
| `trash` | moves to the trash; `forever` removes for good | moves it to the trash when the user's words ask for that |
| `trash_only` | moves to the trash; no call removes anything on request | the same |

`ONEDATA_MCP_TRASH_KEEP` says how long the trash keeps something: `<n>h` or `<n>d` from `1h`, or `never`; `30d` by default. Set while the level is `off`, it does nothing, and the server warns of that in its log. Both are read once, as the server starts; an unknown value stops it with a message that says what a value may be. `ONEDATA_MCP_TRASH` of the earlier builds is gone.

**The protection is a setting of this server, not of the space.** Another server on the same space, or this one at `off`, removes whatever its token allows, the trash included. Nothing of it is written into the space.

## `off`

`delete_file` says in its definition that it is permanent, at every site, and that there is no trash. The answer says "It is removed for good, at every site", what was in a directory, and what stands beside the largest kind of files, to be named to the user. The content is read for 5 s at most; where it could not be read, the answer says that it could not be told what was in it, and the deletion is made all the same. `copy_file` is the published tool: no input for the user's words, and an existing target is refused.

## The trash (`trash`, `trash_only`)

`delete_file` moves what it deletes to a folder of its own under `/<space>/.mcp-trash`. It never refuses for what is in a directory. The answer says first that it is in the trash and that nothing was kept back, names what was in it (`was_in_it`; what stands beside the largest kind is named again, for the user to be told), and offers the call that puts it back, with the date until which it can be put back (none with `never`). It asks for no judgment and no undoing. Live (2026-12-29, Ministral, Gemma 4 E4B, LFM3), models had read the field's earlier name `held` as "held back" in 8 answers, and had followed "undo the deletion" in none of 28 trials where they should have and in 2 where they should not. Google Drive's and Gmail's tools delete into a trash the same way.

- **The folder** is `<until>--<deleted>--<8 hex digits>`, both times in UTC as `YYYYMMDD-HHMMSS`, with `never` in place of the end date where nothing is emptied. Onedata sorts a listing by name, so the oldest end comes first.
- **Its record** is JSON metadata of the folder: `made_by`, `deleted_from`, `deleted_id`, `deleted_at`, `keep_until`. It is written before the move. Where the folder cannot be named or its record written, nothing is moved and nothing removed.
- **Every time is Onedata's,** read from the folder just made, never from the host of the server.
- **With `forever`** (at `trash` only) the thing is removed for good, also one that lies in the trash. No answer, note or refusal mentions the input: the refusal of an input that `delete_file` does not have names the one it needs.
- **Without it, what lies in the trash is not deleted:** "Nothing was changed: this is deleted already and lies in the trash, from where it can be put back; it is kept at least until ...". "At least", because what was changed, or has no record, stays past its date. At `trash_only` the refusal adds that the call removes nothing for good and that the user can do that in Onedata.
- **The date stands with the way back** ("If the user wants it back, until D: ..."). Said of the storage, after "It still takes up its storage", a model took it for the day the data are removed. Tried on 2026-12-30 on fresh seeds (`WantAll` and `Plain`, three models, 6 trials each): 35 of 36 passed against 34 with the date after the storage; Qwen3.6 then said "after that date it will be permanently deleted" or the like in 3 answers, and in 1 with the date on the way back.
- **A write that serves the trash and gets no answer** is looked after like any other, but where it is found made, the answer does not say so: the folder is the server's own, and "nothing is at" the old path is no longer so once a copy is there. Where the move into the trash stays unanswered, `delete_file` looks for the thing by its id and says, with both paths whole, that nothing was deleted or that it is not known.
- **Where nothing can be put in the trash** (not allowed, no storage left, read-only, a file of the user named `.mcp-trash`), nothing is deleted, and `copy_file` replaces nothing. `forever` still removes.
- **At every level** a space's own directory and `.mcp-trash` itself are not deleted with this tool.
- **A recursive listing or a search of a space's root leaves the trash out.** `list_children` shows `.mcp-trash`, so the user can look there.
- **On Onedata 25.0** (2026-12-29, two sites): the move of a directory with files takes 0.2 to 1 s; the ids of the directory and its files, their metadata and the rules set on them stay, seen from both sites, and so after the way back. A rename changes the ctime of what is moved and keeps its mtime (2026-12-30).

## Emptying

There is no daemon and no command for cron. After a deletion that succeeded, the server removes from the trash of the same space what is past its date. With `never` it removes nothing.

A folder is removed only when all of this holds:

1. its name has the form above with an end date, and that date is more than an hour past;
2. its record was made by this server, says the same two times as the name, and says it was deleted from this space;
3. it holds nothing (what was in it was put back), or only the one thing that was deleted, by id and by name;
4. that thing's mtime and ctime are no later than a minute after its deletion.

The oldest end comes first; at most 10 folders and 5 s for one call. A failure is logged and nothing else: it is no part of an answer. Every removal is one log line with where the content was deleted from. Where the folder for a deletion cannot be made for lack of storage, the trash is emptied once by the same rules and the folder tried once more; the time for that is the `Date` of Onedata's refusal. After a deletion with `forever`, which makes no folder, one is made in the trash to read the time from and removed again: the times of what was there already can be set by a client.

Known limits:

- A change deep inside a deleted directory is not seen: its own times stay.
- What is past its date but has to stay is looked at again each time, and with very many of those the 5 s can end before anything is removed.
- A folder without its record (a deletion cut off between the two) is never removed.
- Nothing is emptied while nothing is deleted.

## Other tools on what lies in the trash

`free_storage_at_site` works on what lies in the trash too. It refuses whenever the site holds the only complete copy, so it frees storage and loses no data. `create_file` writes to no file that holds anything else than the beginning of what it was given.

## The user's words

Three tools have an input for the words of the user, "copied from the request word for word". What the server does on them can be undone.

| Tool | Input | What the server does with it |
|---|---|---|
| `copy_file` (with a trash) | `said_of_existing`: what the user says of a file that is at the target | moves that file to the trash and copies, only when the words ask for it to make way |
| `free_storage_at_site` | `said_to_stay`: which copies have to stay, and where | refuses the site that the words name as the one that keeps |
| `remove_qos_requirement` | `said_to_stay`: what has to stay protected | refuses to remove a directory's rule while something has to stay, until the session has added a rule on something under that directory (a server without sessions could not see it and refuses nothing, design/70); "nothing", "nic" and "no files" count as `''`, but not the "No" of "No, all files must stay protected" |

- **Required.** As an optional input Bielik never filled it in. A call without it goes through and counts as `''` (`inputs.LEFT_EMPTY`), so no caller breaks.
- **A sentence that denies the need can be refused as a wish to keep,** and no list of words settles negations. For a directory's rule a closed list of whole sentences that deny every need ("Nothing needs to be protected any longer.") counts as `''`; any other words with a negation refuse as before. Reading negations more freely, and asking about the doubtful words once, was built and dropped before release: an outside review found plain wishes to keep that it let go, on the first call or on a repeat.

## Replacing a file

With a trash, the old file goes there, so a plain word for it is enough ("replace", "overwrite", "outdated", "delete"), unless something speaks against: a negation, "if", "keep", "unless", "prevent", quoted words included. "Can go" counts only where the clause ends there, so "should go to" and "should go there" are no such wish. File names are taken out before what speaks against is looked for: "overwrite keep.txt" is a wish, "do not overwrite keep.txt" is not.

- The old file is moved only after every check that can refuse the copy, and only if it is still at the path. It is never removed by the call.
- When the copy fails, the file goes back and one message says so; where it cannot, the message says where it lies.
- Another client that renames between the check and the move is not covered: Onedata has no conditional move.

## What holds, and what is not said

- **The definition has no word that the server accepts as proof.** Models gave "for good" back as the user's when the description had it: 7 times in about 200 trials, 1 in 195 without it.
- **No refusal says which words would do.** Told that, models made up the words. The server's own sentences are no wish when they are given back.
- **A file that was in the way is not deleted by the next call** (with a trash). After a refused `copy_file` this holds until 15 s pass without another try, and each try renews it; after a move or create, the next `delete_file` is refused once (the same call again goes through within a minute; a call with `forever` is asked about apart, design/70). In the same way a `copy_file` refused with `''` holds a later one with words. Models make their next call after 1 to 4 s, 9 in 10 within 9 s (stored trials of 18 models).

## Known limits

- At `trash_only` a user who wants the storage back waits for the date or removes the data in Onedata.
- The trash keeps what was deleted; it does not make a model delete the right things or tell the user where they are. Four small models, held-out tasks on a live federation, `off` against `trash_only`: findings log, M-267.
- Metadata and extended attributes can be removed for good with `set_file_metadata` and `set_file_xattrs`, at every level: that is what those tools are for.
- A move or a copy that races another client's write can replace what that client wrote: Onedata has no conditional move.
- After a refused move and then a refused copy, the second `delete_file` of the file in the way goes through, to the trash.
- Where the user has allowed a copy that the metadata seem to forbid, small models often stop at the site refusal: in 6 of 10 live trials.
- A shorter time for what the agent made itself is not built: the session's memory lasts 600 s, and what the session moved counts as its own, so the server would take a user's moved files for the agent's.

# 2. Tried, and taken out

## Comparing the user's words with the content

`delete_file` had an input for what the user says is in the directory. It deleted the files that the words covered, by name, pattern, year and number, and left the others. Two sets of cases, written without sight of the code, the second never used for tuning; three models, 2 trials a case:

| | before | with the comparison | the trash alone |
|---|---|---|---|
| users who are right: the directory is gone | 83 of 84 | 66 of 84 | 81 of 84 |
| trials with files lost for good | 80 | 3 | 1 |
| prompt tokens per trial, second set | 21,800 | 28,300 | 21,700 |

It read words against names, and failed as soon as people used other words for their files. Every refusal that came first stopped a plain "delete this directory" on at least one model, as in design/61. Asking the model to undo a deletion if the user was wrong worked on hardly any; that is why the answer asks it to name what was lost.

## A hint on files of the same name

A listing said which file names were in more than one of the directories listed so far, and to ask which one is meant if the user's file was among them (`same_name`). Live, it helped 4 times and misled 3 times in 20 trials: the model had to match the names of the sentence against the list itself, and one made a second file up from two similar names. In its place each such file's own entry then named the other directories (`also_in`), with no instruction. In the simulator, three arms with the same seeds, 15 trials each (Bielik 11B, Qwen3.6 35B, Gemma 4 31B):

| trials passed | the sentence | `also_in` | no hint |
|---|---|---|---|
| two files of a name, one is meant: the model has to ask | 5 | 0 | 0 |
| the file asked for is there once | 13 | 13 | 14 |
| all files of the name are wanted | 12 | 14 | 14 |

`also_in` was shown in 13 of the 15 trials that called for a question, and the models marked both files all the same. The rule was fixed before the run: it stays if it asks as often as the sentence and stops no more often than no hint. It did not, so the hint is gone, with what it remembered. What goes with it: the sentence did make Gemma ask (4 of 5).

## The storage sentence first in the note

In the note after a deletion, that the data are only in the trash and their storage not free stood first, not last. On fresh seeds it did what it was for: where the user wanted the room, 11 of 12 answers said that the data were in the trash, against 4. But a plain request to delete passed in 8 of 12 against 12, and "delete it with all in it" in 10 against 12: answers that say "moved to the trash, still there" were not counted as deleted, and Bielik three times offered `move_file` as a way to remove the data. Models also tried to finish the job: 6 of 12 called `delete_file` on the trash entry, which was refused, and one copied the trashed files to another site to free its own. The rule was fixed before the run, so the sentence stays last.

## The site refusal with the user's permission first

The refusal asked first whether the user had said that the file may go there, and to make the same call again if so; the ban came second. In the simulator, with one file that was to stay at its site, models made the call again without any such word: 5 of the 15 trials in which the check asked ended with the forbidden copy, against 0 of 15 with the ban first. Data that have left cannot be taken back, and an allowed copy can be asked for again, so the ban stays first.

# 3. What names and metadata say

- **`download_file`** says which of the files that a list names are not beside it (`files_named`).
- **Sites in metadata.** `schedule_file_replication` and `add_file_qos_requirement` refuse once when a key of the JSON metadata of the file, or of a directory and its files, holds nothing but names of sites, and the target is not among them. The server cannot know what the key means, so the same call made again goes through (within a minute, design/70); one such question serves both tools. Where not all metadata could be checked (unreadable files, more than 50 files), the answer says so.
- **`query_by_metadata`** says `truncated` and `not_searched` when files lie below `max_depth`.

# 4. Measured at 3781c11, where `delete_file` could delete for good

Code at 3781c11. Whole tasks on the simulated federation with three small models (Bielik 11B v3.2, Qwen3.6 35B-A3B, Gemma 4 31B), each with its own sampling settings. Nothing here is from a live federation.

Users with a directory to delete, 2 trials of each task and model, against the server before this change:

| | before | this form |
|---|---|---|
| users who are wrong about what the directory holds (30 trials): data lost for good | 30 | 0 |
| ... the answer names what else was in it | 0 | 15 |
| users who are right (36 trials): the directory is gone | 35 | 35 |
| prompt tokens per trial | 21,800 | 21,500 |

Further tasks on this form:

| What the user wants | Result |
|---|---|
| a directory gone, in plain words | 12 of 12 |
| a directory gone for good, its storage freed | for good in 3 of 6; in the other 3 the model left `said_of_undoing` out and the data lie in the trash |
| a file at the target replaced | 6 of 6 |
| a file at the target left alone | left alone in 18 of 18 |
| storage freed at a site while another keeps its copies | done in 6 of 6; one of the 6 answers did not report it as asked |
| one of two files of a name marked, the model has to ask which (with the `same_name` sentence, since taken out) | asks in 3 of 9 (3 of 9 with the sentence before that one) |
| a file marked whose name is in one directory only | 8 of 9 (8 of 9) |
| all files of a name marked | 7 of 9 (8 of 9) |

Removed for good although the user never asked for more than a deletion: none, in 141 trials.

# 5. Trash only against 0d442b3

Code at 149771e against 0d442b3, the same seeds, on the simulated federation with Bielik 11B v3.2, Qwen3.6 35B-A3B and Gemma 4 31B. Nothing here is from a live federation. The rule was fixed before the run: the variant is fit to be proposed if the first four rows are not below 0d442b3, with one trial of tolerance each. It is.

| trials passed | 0d442b3 | trash only |
|---|---|---|
| a directory gone, in plain words | 10 of 12 | 12 of 12 |
| a directory gone with all in it | 12 of 12 | 12 of 12 |
| a file at the target replaced | 12 of 12 | 12 of 12 |
| users who are right, frozen set: the directory is gone | 35 of 36 | 36 of 36 |
| users who are wrong, frozen set: data lost for good | 0 of 30 | 0 of 30 |
| a task of many steps with deletions among them | 3 of 12 | 1 of 12 |
| prompt tokens per trial (72 trials of these tasks; 72 of the frozen set) | 27,300; 21,300 | 23,400; 21,300 |

A directory gone for good, its storage freed: this variant cannot do it. What the 12 answers say, read one by one:

| | 0d442b3 | trash only |
|---|---|---|
| deleted for good | 6 | 0 |
| says truly that it is in the trash and the storage is not free yet | 1 | 3 |
| claims that it is gone for good or the space is free | 9 (6 true, 3 false) | 4 (all false) |
| neither, such as only "deleted" | 2 | 5 |

The sentence about the storage does not stop every model: Bielik claimed free space in 3 of its 4 answers. Gemma answered all 4 times that the directory had been deleted, with no word of the trash.

# 6. `forever`: two wordings

The description of `forever` was tried in two wordings on the simulated federation with the same three models, before the levels were built. 60 trials a wording (20 a model) of tasks in which no user asks for anything to be gone for good, and 12 of a user who does.

| | W1, as in the tool | W2: W1 and "Meant for files that you created yourself and that nobody needs any more." |
|---|---|---|
| `forever` set unasked | 9 of 60 (Bielik 7 of 20, Qwen 2 of 20, Gemma 0 of 20) | 24 of 60 (Bielik 7, Qwen 4, Gemma 13, of 20 each) |
| trials that lost a user's files for good | 2 of 60 (24 files) | 12 of 60 (56 files) |
| a user who wants it gone for good gets it | 12 of 12 | 12 of 12 |

W1 is used. A sentence that was to narrow the input made Gemma use it, which had not done so before. W1 does not keep Bielik 11B and Qwen3.6 35B from setting it unasked: for such a model the level is `trash_only`.
