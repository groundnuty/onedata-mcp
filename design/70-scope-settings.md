# Scope: what a user may set, and what a long job meets

The question: does the server still help when an agent works for hours on thousands of small files?
What it remembers was kept for fixed times and numbers, and several calls take on a fixed number of
files. This says which of those are now settings, which stay fixed and why, and what a long job
still meets.

## What differs with nothing set

- The answer to a question of the server's own (the site question, a file that was in the way) lasts
  a minute. Before, the site question's lasted ten minutes, and `delete_file` of a file that was in
  the way went through ever after once it had been refused.
- A rule added elsewhere no longer extends an earlier leave to remove a directory's rule.
- A permit that had to make room no longer ends what the session can say that it did not do.
- A deletion's move that got no answer is not sent a second time.
- The leave to delete a file that was in the way is for the call that was refused: a call with
  `forever` is asked about apart.
- A server without sessions no longer refuses to remove a directory's rule because of what the user
  says has to stay: the rules added first could not be seen by the call that follows, so the call
  could never go through. It asks nothing there, as with its other questions.
- The search by metadata reads 8 files at once and ends after 45 s. Before, one after another and
  without a time limit.

Every other setting, unset, is the value from before.

## Session memory

| Setting | Values | Unset |
|---|---|---|
| `ONEDATA_MCP_MEMORY` | `<n>m`, `<n>h`, `session` (as long as the connection), `off` (nothing that only informs; the server's own questions are still asked and can be answered) | `10m` |
| `ONEDATA_MCP_MEMORY_ITEMS` | 1 to 100,000 things of one kind | 1000 |
| `ONEDATA_MCP_COUNT_MARKED` | `on`, `off` (the files given the same metadata are not counted) | `on` |

A value that cannot be read stops the server at the start. A server without sessions (stateless
HTTP) has no memory whatever is set.

### Informs, guards, permits

The server remembers three sorts of things, and the settings move them differently.

| Sort | What it does | Longer time | Shorter time | `off` |
|---|---|---|---|---|
| informs | says something: whose file it is, a count, a page token read as another | follows it | follows it | not kept |
| guards | what a refusal rests on | follows it | stays at ten minutes and 1000 | as unset |
| permits | the answer to a question of the server's own, which lets the refused call through | stays at one minute | follows it (a minute is the shortest); their number stays 1000 | as unset |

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
| the question of sites that a file's metadata name | permit, 1 min | the same call again goes through |
| a file in the way, once `delete_file` has refused it | permit, 1 min | the same call again goes through; a new refusal for the file takes it away |
| rules added, which let a directory's rule go although something has to stay | permit, 10 min | from the last rule added under the directory; one added elsewhere renews nothing |

**How long a permit lasts.** A model makes the same call again within seconds (9 in 10 within 9 s
in stored trials), so the leave that follows a question is kept for one minute. A longer one was
harmful: in a scripted long run the question of sites was asked once, and 173 s later another
conversation on the same connection made the same call and went through unasked. A user who answers
later than a minute is asked once more, which costs one call. Rules added are not such an answer but
the step that the refusal asked for, and they keep ten minutes, counted from the last one under the
directory: an agent may add rules to many files, and then wait for the new copies before it removes
the directory's rule. With one minute such a job would be refused and told to add rules again.

A hold after a copy (a file in the way of `copy_file`, an empty `said_of_existing`) ends 15 s after
the last refusal, whatever is set.

**`off` means: no notes on what was done.** The server no longer says whose a created file is,
completes none, counts nothing, repairs no page token, and does not notice that a call failed before,
so it does not tell the agent to stop at the second failure. It still asks its own questions, and
takes the answer as unset: without that a user who had allowed a call could never get it made. That
holds for the question of sites that metadata name, for `delete_file` of a file that stood in the
way, and for a directory's rule after rules were added under it. What those rest on is kept too, and
the server still says what follows from it: that an earlier call of yours put a file there, and how
long calls have waited. A server without sessions is different: it asks nothing.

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
together, and their waiting adds up against one limit. The permits stay short because a leave given
to one conversation must not reach another later. Raise the memory where one connection is one job.

**The count of files marked alike** is one of those: `set_file_metadata` says, from the second file
on, that this is the nth file in this session with the same value. The number is of the whole
session. In a long job over one connection, the first file of a second batch is "the 20th file in
this session", and a small model may take that for the count of its batch. Turn it off with
`ONEDATA_MCP_COUNT_MARKED=off` where one connection carries several batches. One connection for
each conversation makes the number right as well.

**From long runs** (`design/71-one-long-job.md`): where nothing is ordered twice, nothing that was
remembered helped a later conversation. What the server remembers of a session's own files is of use
where the agent is started again and goes on over the same connection. There, one run each way, it
made the difference whether a model took its own results for somebody else's.

### What does not depend on it

That `create_file`, `copy_file` and `move_file` never write over what is there, and that
`delete_file` moves to the trash where delete protection says so, use no memory. No setting of the
memory changes them.

## Limits on a call

"Past it": *refused* (nothing is done, the answer says why), *said* (part is done or read, and the
answer says so), *silent*. The column "Sort": `informs`, `guards` and `permits` are the sorts above;
`bounds` only limits what one call takes on or how long it takes. Of the fixed numbers only
`PERMIT_S` has to do with what lets a call through.

### Settings

"New" settings came with this note; "had" ones were there before it.

| What | Constant (module) | Unset | Past it | Sort | Setting |
|---|---|---|---|---|---|
| how long the memory keeps | `KEPT_S` (`session_memory`) | 10 min | forgotten, see above | all three | `ONEDATA_MCP_MEMORY`, new |
| things of one kind remembered | `MAX_KEPT` (`session_memory`) | 1000 | silent: oldest dropped | all three | `ONEDATA_MCP_MEMORY_ITEMS`, new |
| files counted with the same metadata | `MOST_KEPT` (`same_metadata`) | 10,000 | silent: nothing more is counted | informs | follows `ONEDATA_MCP_MEMORY_ITEMS` above 10,000, new |
| files whose metadata a search reads | `MAX_FILES_VISITED` (`api/metadata`) | 1000 | said (`truncated`); no page to go on from | bounds | `ONEDATA_MCP_SEARCH_MAX_FILES` (to 10,000), new |
| time a search goes on reading | `MAX_S` (`api/metadata`) | 45 s | said (`truncated`, `not_searched`); no page to go on from | bounds | `ONEDATA_MCP_SEARCH_MAX_S` (to 3600), new |
| files of a directory checked for names of sites | `MOST_FILES` (`api/named_sites`) | 50 | said; the rest is brought over unasked | guards | `ONEDATA_MCP_SITE_CHECK_FILES` (to 1000), new |
| whether the site question is asked at all | `asked` (`api/named_sites`) | on | off: data go unasked, and nothing is said | guards | `ONEDATA_MCP_SITE_QUESTION` (`on`, `off`), new (M-249) |
| files that one `free_storage_at_site` takes on | `MAX_FILES` (`api/site_storage`) | 200 | refused | bounds | `ONEDATA_MCP_FREE_MAX_FILES` (to 10,000), new |
| size that `copy_file` copies | `COPY_MAX_MB` (`api/files`) | 100 MB | refused | bounds | `ONEDATA_MCP_COPY_MAX_MB`, had |
| longest wait of `ensure_readiness` | `MAX_WAIT_DEFAULT_S` (`api/readiness`) | 150 s | returns; said | bounds | `ONEDATA_MCP_ENSURE_MAX_WAIT_S` (lowers only), had |
| wait for a new rule's status; for a copy's report | `STATUS_WAIT_DEFAULT_S` (`api/qos`), `REPORT_WAIT_DEFAULT_S` (`api/transfers`) | 30 s | returns; said | bounds | `ONEDATA_MCP_QOS_WAIT_S`, `ONEDATA_MCP_REPLICATION_WAIT_S` (lower only), had |
| how long the trash keeps | `DEFAULT_KEEP`, at most `MOST_KEEP` (`api/trash`) | 30 days, at most 36,500 | emptied by a later deletion | bounds | `ONEDATA_MCP_TRASH_KEEP`, had |

A raised value costs requests and time, and none above its unset value has been run against a live
federation. The site check lists a directory 200 entries at a time and reads 8 files at once. The
check before storage is freed still has to end within 15 s: a larger number than can be checked in that time is refused all the same.

### The search by metadata

`find_files_by_metadata` reads the metadata of 8 files at once, never has more than 8 requests at
work, and answers as if it read one file after another: the same matches in the same order, the same
count of files, and a file that cannot be read fails it as before. After 45 s it ends with what it
has read: `truncated`, the number in `files_visited`, and `not_searched`, which says that the files
after those were not reached. The call that is cancelled leaves no read at work. There is no page to
go on from: a narrower path reaches the rest.

Before, it read one file after another and had no time limit: one search of 1000 files took 60.1 s
here (2026-12-30, 5-minute load 10), which is what some clients give a call in all. With 8 at once
the same search took 30 s (the same day, 5-minute load 9).

A larger `ONEDATA_MCP_SEARCH_MAX_FILES` needs a larger `ONEDATA_MCP_SEARCH_MAX_S` too, and both only
where the MCP client waits that long.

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
| entries of a directory listed at once for the check of site names | `LIST_PAGE` (`api/named_sites`) | 200 | the next page | bounds | a longer listing may not be answered in time |
| time to find, among the rules added, one under a directory | `ADDED_LOOK_S` (`api/qos`) | 20 s | refused | bounds | so that the call is answered in time; the rules added last are looked at first |
| files whose metadata a search reads at once | `READS_AT_ONCE` (`api/metadata`) | 8 | the next when one is read | bounds | the requests one search holds at most |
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
| the hold after a refused copy | `HOLD_S` (`api/files`) | 15 s | guards | a hold while the calls go on, not a memory of a choice |
| how long the answer to a question of the server's lasts | `PERMIT_S` (`session_memory`) | 60 s | permits | above; rules added before a directory's rule goes count for ten minutes |

Lists in answers are cut (examples 3, names 5 to 10, holds 100, error texts 2000 characters) and say
how many more there are or end in an ellipsis; none of that bounds what is done.

## The site question over many files

Before data go to a site, the server asks when the files' own metadata name other sites, and the
same call made again goes through (design/69). The leave is for one file or directory and one set of
sites. So a job that moves files one by one pays a refused call more for each such file; a call for a
directory asks once, looks at its first `ONEDATA_MCP_SITE_CHECK_FILES` files and brings the rest over
with a note.

**Chosen: the question stays as it is.** Where a job moves a whole directory, it makes one call for it, and
whoever runs the server raises the number of files checked. What goes through unasked: the files past
that number, files added between the question and the repeat, and the same call of another
conversation of the connection within the minute.

**The next step, if somebody needs it, not built:** a setting of the server's,
`ONEDATA_MCP_SITE_QUESTION` = `file` (as now, unset) or `directory`. With `directory`, an answered
question holds for the files of the same directory whose metadata say the same under the same key,
for the same sites, until a minute passes without one of them. What would go through: such files
that the user did not mean, such files added later, and another conversation of the connection inside
that time. Whoever runs the server takes that on knowingly; unset, nothing changes.

**Built since (M-249): turning the question off.** `ONEDATA_MCP_SITE_QUESTION` = `on` (unset) or
`off`, for a server whose data may go to any site, or whose metadata name sites for another reason.
With `off` no file's metadata are read for it and no answer speaks of them. What it gives up: data
go to a site that their metadata leave out, without a question, and data that have left cannot be
called back.

**Considered:**

- The server learns the leave: after the question has been answered for a few files of a directory,
  it says once that the answer holds for the rest. The same things would go through, and what it
  would learn from is the agent repeating a call, not the user speaking: a model that repeats a
  refused call out of habit would open the directory.
- The user's words as an input of the two tools, as `said_to_stay` is one. It needs no memory, works
  with `off` and without sessions, and costs one call for a file once the agent knows. What goes
  through is whatever the model writes there, for that call. It changes two tools' input schemas and
  the refusal's text, so it would need a gate and a measurement of its own.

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
- A directory goes to the trash by one move: 3.6 to 4.9 s for 500 files in either direction, and
  once more than 5 s. Listing what is in it takes another 2 to 5 s.

### Large directories

Level `trash`, one run of each size on 2026-12-30, 5-minute load 9 to 12, files of one byte. "Move"
is the one request that moves the directory.

| Files | `delete_file` | its move | put back with `move_file` | its move | Answer | In the trash, then back |
|---|---|---|---|---|---|---|
| 2000 | 9.7 s | 4.3 s | 6.0 s | 5.8 s | as for any | 2000, 2000 |
| 5000 | 22.9 s | none within 15 s | 17.5 s | none within 15 s | true, after a look | 5000, 5000 |

Two more moves aside and back, without the server's wait: 5.0 and 3.4 s for 2000 files, 6.5 and
26.3 s for 5000. So the time does not grow steadily with the number of files, and at 5000 it can pass
the 15 s that the server waits for the answer to a write. The new path showed 2 s after the request
began, long before its answer, in each of the four moves that were watched. So the server, which then
looks at both paths, found both 5000-file moves made and said so. Right after each, one lookup or
listing was not answered within 5 s.

A deletion's move is sent once. Where no answer comes and the look still finds the directory at its
path, `delete_file` does not send the move again, and does not say that nothing was deleted: it says
that this is not known, that the provider may still be at work, not to delete again, and where the
directory will be. Before, the server sent the same move a second time, and if that was not seen
either, said that nothing was deleted and to make the same call once more. This was not met live; a
test over the fake federation makes it.

**Known limits.**

- A 5xx answer counts as an answer, so after one the move is still sent again, and a gateway's 504
  can come while the work goes on. `move_file`, which puts a thing back from the trash, still sends
  an unanswered move again, and so does `copy_file` when it moves the file it replaces into the
  trash.
- A search holds 8 requests at most; several searches at once hold 8 each.
- A rule that another agent of the same connection added under a directory counts for ten minutes,
  as one's own does.
- A file whose metadata cannot be read is passed over by the check of site names, and the answer says
  that not all were checked.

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

- A long job by more than one model: one has done 1,200 files, once, over one connection and with
  the memory set to the whole session (`design/71-one-long-job.md`). The other recorded evaluation
  trials are short (a median of 3 tool calls, at most 152).
- Limits raised above their unset values against a live federation; the settings themselves have
  unit tests over a fake one.
- Directories of more than 5000 files, and directories with directories in them.
- A move that the provider has not begun when the server looks.
- A search that runs out of its time against a live federation; tests over the fake one do.
- Several agents behind one connection with a long memory.
