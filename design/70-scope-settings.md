# Scope: what a user may set, and what a long job meets

The question: does the server still help when an agent works for hours on thousands of small files?
What it remembers was kept for fixed times and numbers, and several calls take on a fixed number of
files. This says which of those are now settings, which stay fixed and why, and what a long job
still meets. Unset, every setting is the value from before.

## Session memory

| Setting | Values | Unset |
|---|---|---|
| `ONEDATA_MCP_MEMORY` | `<n>m`, `<n>h`, `session` (as long as the connection), `off` | `10m` |
| `ONEDATA_MCP_MEMORY_ITEMS` | 1 to 100,000 things of one kind | 1000 |

A value that cannot be read stops the server at the start. A server without sessions (stateless
HTTP) has no memory whatever is set.

### Informs, guards, permits

The server remembers three sorts of things, and the settings move them differently.

| Sort | What it does | Longer setting | Shorter setting or `off` |
|---|---|---|---|
| informs | says something: whose file it is, a count, a page token read as another, how long calls have waited | follows it | follows it |
| guards | what a refusal rests on | follows it | stays at ten minutes and 1000 |
| permits | lets a call through after it was refused | stays at ten minutes | follows it |

So no value of the setting makes the server give up a refusal sooner, or let a call through later,
than by default.

| Remembered | Sort | Note |
|---|---|---|
| files that `create_file` made, and their content's hash | informs | completing an own file (gate `CompleteOwnFile`) writes, so it never takes a file made more than ten minutes ago |
| content that `download_file` gave, for the lost-newline note | informs | |
| files counted with the same metadata | informs | up to 10,000 files, or `ITEMS` if that is more |
| page tokens given | informs | |
| a call that failed for want of an answer | informs | |
| calls of `ensure_readiness`, summed against a user's limit on waiting | guard | counting less would let an agent wait past the limit |
| paths that a call was to make, copy or move to | guard | without them the server would call the session's own file another's |
| a file that stood in the way of a call | guard | `delete_file` refuses it first (delete protection on) |
| an empty `said_of_existing` of `copy_file` | guard | holds 15 s after the last refusal |
| the question of sites that a file's metadata name | permit | the same call again goes through |
| a file in the way, once `delete_file` has refused it | permit | the same call again goes through; a new refusal for the file takes it away |
| rules added, which let a directory's rule go although something has to stay | permit | by file: a rule added elsewhere renews nothing |

A hold after a copy (a file in the way of `copy_file`, an empty `said_of_existing`) ends 15 s after
the last refusal, whatever is set.

With `off` a permit cannot be remembered, so the three refusals say that no second call will do and
what to tell the user. `off` is not a server with no memory at all: what only informs is not kept
(whose a created file is, counts, repaired page tokens), while the guards are still kept for ten
minutes, and with them what the server says from them, such as that an earlier call of yours put a
file there, and how long calls have waited. The server also no longer notices that a call failed
before, and so does not tell the agent to stop at the second failure.

So with `off`: a copy to a site that a file's metadata do not name cannot be made through the server
at all; a directory's rule cannot be removed while the user's words say that something has to stay;
and a file that stood in the way of a call cannot be deleted for ten minutes, after which it can,
unasked. A server without sessions, by contrast, asks nothing.

### What "nothing was forgotten" means

The server says firmly "you did not make it", and marks such a file for `delete_file`, only while
nothing of the session can have been forgotten (`SessionMemory.whole`). Both of these end it:

- time: ten minutes, or the setting where that is longer, counted from the session's first call, not
  from the last use. By default, ten minutes into a job these two stop for good; the milder "this
  server has no record that you made it" is said instead. With `4h` they go on for four hours, with
  `session` for the whole connection;
- room: once more than `ITEMS` things of one kind (never fewer than 1000 for this) had to be
  remembered, for the rest of the session. A job that makes 3000 files passes this at the 1001st.

So for a job of hours on thousands of files both settings have to be raised.

### The risk of a long memory

The memory belongs to one connection, and one connection can serve several agents (a proxy,
agents side by side, streamable HTTP through a gateway). What informs then mixes them: one is told
that it made a file that another made, the count of files with the same metadata adds theirs
together, and their waiting adds up against one limit. The permits stay at ten minutes because a
leave given to one conversation must not reach another an hour later. Raise the memory where one
connection is one job.

### What does not depend on it

That `create_file`, `copy_file` and `move_file` never write over what is there, and that
`delete_file` moves to the trash where delete protection says so, use no memory. No setting of the
memory changes them.

## Limits on a call

"Past it": *refused* (nothing is done, the answer says why), *said* (part is done or read, and the
answer says so), *silent*. The column "Sort": `informs`, `guards` and `permits` are the sorts above;
`bounds` only limits what one call takes on or how long it takes. None of the fixed numbers permits
anything.

### Settings

"New" settings came with this note; "had" ones were there before it.

| What | Constant (module) | Unset | Past it | Sort | Setting |
|---|---|---|---|---|---|
| how long the memory keeps | `KEPT_S` (`session_memory`) | 10 min | forgotten, see above | all three | `ONEDATA_MCP_MEMORY`, new |
| things of one kind remembered | `MAX_KEPT` (`session_memory`) | 1000 | silent: oldest dropped | all three | `ONEDATA_MCP_MEMORY_ITEMS`, new |
| files counted with the same metadata | `MOST_KEPT` (`same_metadata`) | 10,000 | silent: nothing more is counted | informs | follows `ONEDATA_MCP_MEMORY_ITEMS` above 10,000, new |
| files whose metadata a search reads | `MAX_FILES_VISITED` (`api/metadata`) | 1000 | said (`truncated`); no page to go on from | bounds | `ONEDATA_MCP_SEARCH_MAX_FILES` (to 10,000), new |
| files of a directory checked for names of sites | `MOST_FILES` (`api/named_sites`) | 50 | said; the rest is brought over unasked | guards | `ONEDATA_MCP_SITE_CHECK_FILES` (to 1000), new |
| files that one `free_storage_at_site` takes on | `MAX_FILES` (`api/site_storage`) | 200 | refused | bounds | `ONEDATA_MCP_FREE_MAX_FILES` (to 10,000), new |
| size that `copy_file` copies | `COPY_MAX_MB` (`api/files`) | 100 MB | refused | bounds | `ONEDATA_MCP_COPY_MAX_MB`, had |
| longest wait of `ensure_readiness` | `MAX_WAIT_DEFAULT_S` (`api/readiness`) | 150 s | returns; said | bounds | `ONEDATA_MCP_ENSURE_MAX_WAIT_S` (lowers only), had |
| wait for a new rule's status; for a copy's report | `STATUS_WAIT_DEFAULT_S` (`api/qos`), `REPORT_WAIT_DEFAULT_S` (`api/transfers`) | 30 s | returns; said | bounds | `ONEDATA_MCP_QOS_WAIT_S`, `ONEDATA_MCP_REPLICATION_WAIT_S` (lower only), had |
| how long the trash keeps | `DEFAULT_KEEP`, at most `MOST_KEEP` (`api/trash`) | 30 days, at most 36,500 | emptied by a later deletion | bounds | `ONEDATA_MCP_TRASH_KEEP`, had |

A raised value costs requests and time, and none above its unset value has been run against a live
federation. A search reads the metadata of one file after another and has no time limit of its own:
here one such read took 0.05 to 0.1 s on a loaded host, so by that estimate the unset 1000 files
already take about a minute and 10,000 about ten. Raise it only where the MCP client waits that long.
The site check reads 8 files at once. The check before storage is freed still has to end within 15 s:
a larger number than can be checked in that time is refused all the same.

### Fixed: what one call takes on

| What | Constant (module) | Value | Past it | Sort | Why not a setting |
|---|---|---|---|---|---|
| files an extent of the readiness tools resolves to; names in one item | `MAX_FILES`, `MAX_FILES_PER_ITEM` (`api/readiness`) | 20,000 | refused | bounds | an extent can be split; every file is read within one call |
| items of an extent; date ranges in one item, in all | `MAX_EXTENT_ITEMS`, `MAX_DATE_RANGES_PER_ITEM`, `MAX_DATE_RANGES` (`api/readiness`) | 20; 400; 400 | refused | bounds | the call can be split; part of the tool's input schema |
| longest deadline `ensure_readiness` takes | `MAX_DEADLINE_S` (`api/readiness`) | 86,400 s | refused | bounds | a day; an input of the call |
| entries `list_children` reads for `only`; time | `ONLY_MAX_ENTRIES`, `ONLY_BUDGET_S` (`api/files`) | 10,000; 30 s | said | bounds | the time is bounded by the client's; without `only` the pages go on |
| transfers read for one file; pages; time | `MAX_FILE_SCAN`, `MAX_FILE_SCAN_PAGES`, `FILE_SCAN_BUDGET_S` (`api/transfers`) | 1000; 50; 60 s | said | informs | bounded by the call's time; the newest are read first |
| entries of one page of a file listing; of a transfer listing | `LISTING_MOST` (`api/files`), `LISTED_MOST` (`api/transfers`) | 100; 1000 | the next page | bounds | a page, not a limit |
| spaces of one page; marketplace spaces of one page | inline (`modules/spaces`) | 100, at most 1000; 20, at most 50 | the next page | bounds | a page, not a limit |
| depth and matches of a search (inputs of the call) | `DEFAULT_MAX_DEPTH`, `DEFAULT_MAX_RESULTS` (`api/metadata`) | 5, at most 20; 50, at most 500 | said | bounds | the agent sets them in the call |
| bytes `download_file` gives | `DOWNLOAD_MAX_BYTES` (`api/files`) | 5 MiB | refused | bounds | more than a model's context holds |
| folders of the trash that one deletion empties; time | `MOST_EMPTIED`, `EMPTY_S` (`api/trash`) | 10; 5 s | silent: the next deletion goes on | bounds | a longer time would hold up the deletion that was asked for; see below |
| entries read to say what a deleted directory held; time | `MOST_LISTED`, `LISTING_S`, `LISTING_OFF_S` (`api/trash`) | 1000; 10 s, 5 s | said | informs | only the note depends on it |
| files looked at after a write, to say how to set metadata; files named | `FILES_COUNTED`, `FILES_NAMED` (`modules/files`) | 100; 10 | said ("more than") | informs | only a note depends on it |
| entries of a directory read to check a list of names | `MOST_LISTED`, `LONGEST` (`api/names_there`) | 1000; 64 KiB of text | silent | informs | only a note depends on it |
| ongoing transfers that `check_readiness` looks at | `MAX_TRANSFERS` (`api/readiness`) | 50 | silent: a further one is not seen as moving the file | informs | only the report depends on it |
| rules read for a hold; to explain a failed removal; requirements asked for at once to repair an id | `MAX_RULES_READ` (`api/readiness`), `MAX_RULED` (`api/site_storage`), `MAX_ENDINGS` (`copied_ids`) | 20; 20; 32 | silent | informs | only the answer's detail |
| time for the check of every file before storage is freed | `CHECK_S` (`api/site_storage`) | 15 s | refused | bounds | part of the 50 s of one call; it is what limits `ONEDATA_MCP_FREE_MAX_FILES` |
| time within which `check_readiness` ends | `CHECK_BUDGET_S` (`api/readiness`) | 60 s | said | informs | bounded by the client's |
| pause after which a wait counts as another task's | `WAIT_KEPT_S` (`api/readiness`) | 200 s | silent: earlier calls are not added | guards | the longest pause stored between two calls of one task was 157 s |
| transfers of each state read after a lost answer | `LOOK_TRANSFERS` (`api/transfers`) | 20 | said: not known | informs | the newest come first |
| largest value of `ONEDATA_MCP_MEMORY_ITEMS` | `MOST_ITEMS` (`session_memory`) | 100,000 | the server does not start | bounds | a kind is gone through whenever a thing is put into it |
| attributes asked for at once | `MAX_ATTRIBUTES` (`modules/files`) | 64 | refused | bounds | Onedata has 34 |
| size of an own file that is completed | `OWN_FILE_MAX_BYTES` (`api/files`) | 1 MB | silent: refused as existing | bounds | what a model writes in one call is far less |
| calls of `ensure_readiness` remembered; page tokens per listing | `MAX_CALLS` (`api/readiness`), `MOST_KEPT` (`page_tokens`) | 1000; 50 | silent: oldest dropped | guards; informs | only sums and token repair depend on them |

### Fixed: times that keep the server or the data safe

| What | Constant (module) | Value | Sort | Why |
|---|---|---|---|---|
| a request that reads: answer awaited, once more | httpx's default (`utils`) | 5 s | bounds | a provider that says nothing is given up on |
| a read is made once more only this soon after its call began | `REPEAT_WITHIN_S` (`tool_call`) | 15 s | bounds | no call takes much longer for it |
| a write: answer awaited; a repeat of a lost write; a whole call | `WRITE_TIMEOUT`, `REPEAT_WITHIN_S`, `CALL_S` (`api/lost_writes`) | 15 s; 30 s; 50 s | bounds | clients give a call 60 s |
| a copy made by Onedata | `COPY_TIMEOUT_S` (`api/files`) | 150 s | bounds | the longest wait of any call here |
| an entry of the trash past its date before it goes; a change after deletion that keeps it | `GRACE_S`, `CHANGED_S` (`api/trash`) | 1 h; 60 s | guards | clocks apart, and what was changed is not removed |
| the hold after a refused copy | `HOLD_S` (`api/trash`) | 15 s | guards | a hold while the calls go on, not a memory of a choice |

Lists in answers are cut (examples 3, names 5 to 10, holds 100, error texts 2000 characters) and say
how many more there are or end in an ellipsis; none of that bounds what is done.

## What a deletion costs

One `delete_file` call against a two-site 25.0 federation, at its own site, on a host that other
work was loading (5-minute load 9 to 12.5). Seconds are medians; the range is the slowest and fastest.
The directory rows have only 3 to 4 calls: the run was stopped when the load passed its limit.

| Deleted | Level | Seconds (range) | Requests to Onedata | Calls |
|---|---|---|---|---|
| one file | `off` | 0.31 (0.1 to 0.9) | 3 | 20 |
| one file | `trash` | 1.21 (0.4 to 2.9) | 14 | 20 |
| one file | `trash_only` | 1.18 (0.4 to 3.4) | 14 | 20 |
| a directory of 500 files | `off` | 1.7 (0.4 to 1.8) | 6 | 4 |
| a directory of 500 files | `trash` | 10.2 (8.8 to 10.6) | 17 | 4 |
| a directory of 500 files | `trash_only` | 9.7 (9.4 to 10.8) | 17 | 3 |

- One file into the trash takes 14 requests: seven look a path up, two move something (the new
  folder to its dated name, then the file), one makes the folder, one writes its record, two read
  attributes and one lists the trash for emptying. The extra cost is the number of round trips. Two
  of the seven lookups give an id that the trash does not use; leaving them out was not done, since
  it changes the path of every move for one request in seven.
- A directory goes to the trash by one move, which Onedata 25.0 takes longer over the more files it
  holds: 3.6 to 4.9 s for 500, in either direction, and once more than 5 s (a move back that the
  measuring script, waiting 5 s, gave up on). The server waits 15 s for the answer to a write, so if
  the time grows with the number of files in a straight line, a directory of 1500 files or fewer
  would pass it. The server then looks where the directory is and says so. Neither the size nor that
  answer was tried. Listing what is in it takes another 2 s.

Emptying, at level `trash`, one file deleted:

| In the trash | Seconds (range) | Calls |
|---|---|---|
| nothing due, 1 folder | 0.6 (0.4 to 0.8) | 10 |
| nothing due, 10 folders | 2.0 (1.1 to 4.3) | 10 |
| nothing due, 200 folders | 2.7 (1.0 to 4.2) | 10 |
| 10 folders due, more left from the call before | 6.2 (5.9 to 8.9) | 5 |
| 200 folders due | 7.0 (6.6 to 7.7) | 5 |

Folders that are not due cost one listing of the trash, 0.2 s at 10 folders and 0.6 s at 200; the
rest of the difference in those rows is that every request was slower then, and its cause is not
known. Folders that are due take about four requests each, and a call removed 3 to 9 of the ten it
may before its 5 s ran out. So after a long job, the first deletions past the keep time are slower by
5 to 7 s each, until what is due is gone.

## Not tested

- A long job. The recorded evaluation trials are short (a median of 3 tool calls, at most 152).
  No agent has been run for hours, or over thousands of files, with any of these settings.
- Limits raised above their unset values against a live federation; the settings themselves have
  unit tests over a fake one.
- Several agents behind one connection with a long memory.
