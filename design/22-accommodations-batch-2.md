# Accommodations, batches 2 and 3: the server keeps the clock, and does the reading

Status: built 2026-12-17 on branch `feat/accommodations-batch-2`, in code, unit tests and records only. No container, live test or model was run for it. Its two runs are pending: `rd4-k8`, which `ensure_readiness`'s new surface owes, and `smoke-batch2-1`, which the stable tools' changed results owe (design/10, "Staying stable"). Reviewed externally on 2026-12-17 (Gemini 4 Neon XHigh, jailed): 2 BLOCKING and 8 MAJOR, each reproduced as a failing test and fixed, the operator's decisions applied ("External review", below).

**Batches 2 and 3 are phase B of the evaluation design (design/23, agreed 2026-12-17):** server changes built in batches, reviewed, and measured against phase A on the same scenarios and models. No batch is validated on the federation before phase A (the newly available models against PPAM's server) is complete, so both runs below come after it. Batch 3 ("Batch 3", below) was built on this branch, on top of batch 2, the same day; the two are validated together, with one external review and one run each of `rd4-k8` and `smoke-batch2-1`.

**The operator's principle (2026-12-17):** "if we can improve our MCP to make it more correct for least capable models, then we always should." This batch prefers structural changes, where the server does the bookkeeping, the arithmetic or the decision itself, over rewording advice. Three rewordings of `ensure_readiness`'s waiting advice each traded one scenario's failures for another's (design/18): calls past REn's five minutes (M-57, M-71) against V7's wait handed back with no limit (M-66, M-72). So the waiting advice is not reworded a fourth time; the count it asked the agent to keep is kept by the server.

This round follows design/16's "final accommodation round" for M-69 and M-70. That round's rule (whatever `smoke-last-1` found was recorded open, with no further change) is superseded for these two findings by the operator's principle above.

## The changes

| # | Finding | Tool(s), tier | What changed | Kind | Owed |
|---|---|---|---|---|---|
| 1 | M-71, M-72 (C-107, C-108) | `ensure_readiness`, experimental | an optional `time_limit_s`: the server counts the calls for the same files, lets no call wait past the limit, and says when it is spent; with no limit, the advice is the go-ahead alone | surface (description and schema) and result | `rd4-k8` |
| 2 | M-74 (C-110) | `check_readiness`, stable; `ensure_readiness` | "could not be checked" says why, as far as the tool knows, and the next step | result wording | `smoke-batch2-1` (RC, RCi) |
| 3 | M-59 (C-97) | `check_readiness`, stable; `ensure_readiness` | a path in the form that names no file of the dataset is read in the other form, when that names one listed file, and said (`read_as`); a precise hint otherwise; a directory given as a file is named as one | behaviour and hints | `smoke-batch2-1` (RCp, RCi); `rd4-k8` for ensure |
| 4 | M-69 (C-105) | every tool that takes a file id: `get_file_attributes`, `list_children`, `schedule_file_replication` (stable) and the others | the shared refusal says the check never refuses a file id exactly as Onedata 25.0 writes it, so the value is no exact copy of a valid one, then to copy it again from where it was given, the path last; the stated length kept | error wording | `smoke-batch2-1` (FAi, LCi, SR1i) |
| 5 | M-70 (C-106) | `list_files_recursively`, stable | a page that carries a page token says more files may follow (`more`); the files-only note says a directory's subdirectories are among its own entries | result notes | `smoke-batch2-1` (LCp, LCo) |

Commits, in order: `c35af13` (4), `99d91bc` (5), `df68e24` (2), `8a2eca1` (3), `4955a13` (1), each with its unit tests; then `d07f3df`, fixes found by reading the batch over before handing it back (a ready answer about some files ended the whole count; a call running on a count that was joined ended on the dropped one; a spent call reported a found hold as missing; the directory hint ran outside the hint budget), each with a test; then the external review's fixes, and after its verification the serialized counts ("External review" and "The design of the counts", below).

## 1. `ensure_readiness` keeps the clock (`time_limit_s`)

**What a model sees.** `time_limit_s` is optional, an integer of 1 to 86,400, published as a plain integer, with no `anyOf` with null and no `default` (null is still accepted, as left out; the external review: `default: null` beside `type: integer` is no valid schema). Its text: "Only if your task sets a time limit on the whole wait: that limit in seconds (five minutes is 300), the same on every call. The tool counts the time of all calls for the same files against it, lets no call wait past it, and says when it is spent. Leave it out when the task sets no limit". `deadline_s` keeps its text, with "; for a total, give time_limit_s" at its end.

The description's end, before: "If it is not ready because data are being written or in transfer, it says how long this call took (waited_s). If your task set no time limit, call again to keep waiting. If it set a limit: each call's waited_s adds to your total wait; give each call a deadline_s that keeps your total, plus up to 20 s per call to confirm, within the limit; once your total reaches the limit, stop and report which files are not ready and why."

Now: "If it is not ready because data are being written or in transfer, call again to keep waiting, until it is ready. If your task sets a time limit on the wait, pass it as time_limit_s, the same on every call: the tool adds up the time of every call for the same files, lets no call wait past the limit, and says when it is spent; then stop and report which files are not ready and why."

**The answers.** REn's three calls of Gemma (`deadline_s` 150, `time_limit_s` 300), as the unit test runs them on the fake clock:

- first call, 150 s: "Not ready after 150 s: 2 files are still being written at their owner. This call took 150 s. Your time limit: the calls for these files have taken 150 s of your 300 s (1 call), so 150 s are left. Call again to keep waiting; the next call waits at most 150 s, then takes up to 20 s more to confirm."
- second call, the 150 s left: "… This call took 150 s. Your time limit is spent: the calls for these files have taken 300 s in all (2 calls), and your time_limit_s is 300 s. Stop and report which files are not ready and why."
- a third call, made anyway: it waits nothing and places nothing: "Not ready after 0 s: 2 files are still being written at their owner. This call did not wait: your time limit was already spent when it began. Your time limit is spent: the calls for these files have taken 300 s in all (3 calls), and your time_limit_s is 300 s. Stop and report which files are not ready and why."

Each such answer also has `time_limit`: `{time_limit_s, waited_total_s, calls, left_s, spent}` (and `note`, below). The model does no arithmetic: the total, the time left and how long the next call may wait are the server's. The numbers said add up: while time is left, `waited_total_s` plus `left_s` is the limit; once it is spent, the total said is never below it.

With no `time_limit_s` (V7's brief sets none), the advice has no stop branch: "… This call took 150 s. Call again to keep waiting (each call waits up to the deadline_s you give it, at most about 150 s, then takes up to 20 s more to confirm)." No limit, total, "stop" or "report" is said, and every call waits its whole `deadline_s`.

**What "the same files" means.** A count belongs to a set of files, by their ids: the files a call's extent resolves to, however it names them (names, paths, a date range, a space by name or id). The count is kept by the server's process, not by the model.

- A call whose files share any file with a count joins it. Two counts that one call touches become one, with the earliest start, both counts' calls and the union of their intervals; they are joined only under their locks (below), so no count changes under a call that holds it. So a call narrowed to the two files still being written, or one that widens the extent, keeps the task's count; a narrowed extent never restarts the clock, which is the obvious way M-71 would come back.
- A call whose files share none with any count starts a new one. Two datasets of one task, each called on its own, are two counts (a residual, below).
- Every call that resolves a file is counted, with or without `time_limit_s`; only a call given `time_limit_s` is bounded by it. An agent that gives the limit on a later call stops at the limit of the whole wait.
- A call that resolves no file is counted toward nothing, and its answer has no `time_limit`. Nor does the configuration-unavailable answer, which resolved nothing; with a limit given it says "No file was resolved, so this call's time is not counted toward your time_limit_s."

**What is counted.** The total is the time of the calls, from each call's start to its end, its confirmation included, with overlapping calls counted once: the union of the calls' intervals, as REn's scorer reads a wait (design/18). Calls on one count are serialized, so a call's interval starts no earlier than the last one ended (its wait for the lock overlapped that one, counted once), the intervals are disjoint, and the total is their sum, exactly. The time between calls, the model's own turns, is not counted.

**How long a call waits.** At most the least of its `deadline_s`, the cap (150 s, or what the operator set) and what is left of the limit; then it confirms within the grace (20 s) as before. The limit caps the call's budget from its start, so the provider's id and the listing are read within it too. The time left is read once, when the call holds its count: nothing can change the count while it does. Each confirmation counts toward the total, so the next call waits less. The whole is therefore at most the limit plus one confirmation, which is REn's rule (300 s and 20 s once). A limit is spent when less than 1 s of it is left (`deadline_s` is at least 1).

**A call made once the limit is spent** does not wait and places no new hold. "This call did not wait" is said only when the limit was spent before the call began (from the time counted before it registered); a call whose own resolving used up what was left makes the same pass and says how long it took. With less than a second left after resolving, a call goes on as usual for that time. It reads the files once, and their holds, within the grace, as a call confirms (`_spent_pass`), so that its answer says how things stand now: a ready answer if the data are ready by then, else the reasons. The holds read are those this server placed and, on a file it holds no rule for, a hold exactly like its own already there (M-45: read and listed apart, never placed). A file with neither is reported not held: "For N files, no hold was found, and none is placed: your time limit is spent." That read is the only time such a call adds to the total: about as long as one call's confirmation (with no request delay on the fake clock, 0 s). Once the limit is spent, no answer promises a next call: the hold sentences say only what happened (no "the next call tries again", "… places it", "… reads it again"), and an unchecked file says that whether it is ready is not known.

**When a count ends.**
- At a ready answer about every file of the count, when no other call waits for it: the task's wait is over, and a later task on the same files starts afresh. A ready answer about some of them, the others not yet ready, leaves the count to go on, so a call narrowed afterwards to the others does not start a new one.
- After 15 minutes with no call for its files (`CLOCK_IDLE_S`). A count a call holds or waits for is never forgotten, dropped or trimmed.
- When the server restarts: the counts live in its process only.
- All counts keep at most 100,000 file ids (`MAX_CLOCK_FILES`). Only idle counts are evicted to make room; with none, a new count is not made, and the call's answer says "This call's time is not counted toward your time_limit_s: the server already counts the time of as many files as it keeps." A call on a count that has no room for its new files is counted on that count, its new files not added.
- A count keeps at most 512 intervals (`MAX_INTERVALS`): beyond, its two oldest become their hull, which counts the gap between them too, an over-count, the safe side (the limit is reached sooner). Nothing else is approximated: no interval is folded into a number.

**A restart, when it can be told.** A call that starts a new count, on files that were already held when it began (by a hold this process remembers, or, after a restart, by one exactly like its own that it finds, M-45), says so in `time_limit.note`: "No earlier call for these files is counted, though some of them were already held when this call began: a count ends at a ready answer, after 15 minutes with no call for the files, and when this server restarts, so earlier calls of your task, if any, are not in waited_total_s." A held file is the only trace an earlier call leaves; a hold found may be someone else's, so the note says "if any". When no file was held, nothing can tell that an earlier call was made, and nothing is said.

**Residuals, recorded.**
- A limit invented where the task sets none (M-66's mechanism: a model with no limit took its own first `deadline_s` for one) now stops the agent at it. In V7 a `time_limit_s` of 300 would end the wait before the writes end (360 s). The field text says "Only if your task sets a time limit" and "Leave it out when the task sets no limit"; whether that holds is a watch item of `rd4-k8`.
- Two datasets of one task, called separately, are two counts, each up to the limit.
- Two tasks on overlapping files within 15 minutes share a count: the second may be told at once that its limit is spent. The answer says what was counted (the total and the calls), so the case can be seen.
- A model that keeps calling once the limit is spent adds one read per call to the total.
- A model that passes the time it has left as `time_limit_s` (arithmetic of its own) is stopped earlier than its task allows: the safe side.
- Calls on the same files run one at a time: a second call made while one runs waits for it within its own `deadline_s` (a client that runs two calls at once on one dataset gets them one after the other).
- A call the server has no room to count (100,000 files counted by tasks active in the last 15 minutes) is bounded by its own `deadline_s` and `time_limit_s` from its start only, and says so.

**Code.** `onedata_mcp/api/readiness.py`: `_Clock`, `_clock_for` (registration, joining, forgetting, the bound), `_clock_done`, `_Limit`, `_next_step`, `_spent_pass`, and `ensure_readiness(extent, deadline_s, time_limit_s=None)`; `reset_state` forgets the counts. `onedata_mcp/modules/readiness.py`: the description, the field and its schema. README, the readiness paragraph.

**Tests** (`test/unit/api/test_readiness.py`, the `time_limit` tests, on the fake clock):
- three calls of 150 s with `time_limit_s` 300 stop at 300 s: the first says 150 s are left, the second that the limit is spent (with the total and the calls), the third returns at once, places nothing and answers from one read;
- with no limit, three calls of 150 s each wait their whole time, and no answer speaks of a limit, a total, stopping or reporting;
- a call without the limit is counted toward a later call's;
- the same files named three ways continue one count; a call narrowed to the two not ready continues it and is spent; files that share none start their own;
- two counts a call joins become one, bounded as one;
- the least of `deadline_s`, the cap (an operator's lower one) and the time left, five cases;
- slow confirmations: the whole stays within the limit and one confirmation, and a later call only reads;
- a count's intervals disjoint and their sum the total, a join their union;
- a spent call that finds the data ready answers ready;
- a ready answer about every file ends the count, and one about some of them does not (the three-call sequence: all five, the three ready, the two being written); an idle count is forgotten and the note says so; a restart (the state forgotten, the holds found) gives the note;
- a call on two files while another call holds one file's count waits for it, then joins the two counts under their locks; nothing holds or waits for the joined count after;
- a spent call reads a hold it does not remember (M-45) and counts it held, and says a file with no hold has none;
- a call that resolves nothing is not counted; `time_limit_s` must be an integer of 1 to 86,400; the counts are bounded;
- the numbers said add up, and the idle time said is the one kept.

`test/unit/modules/test_readiness_wrapper.py`: the description (the go-ahead first, the limit sentence after it, none of the arithmetic of before), the field (optional, an integer, its text), and the value passed through, null as left out and 0 refused.

## 2. "Could not be checked", with why and a next step (M-74)

Before: "1 file could not be checked." Now, in `check_readiness`: "1 file could not be checked: the provider's answers about it failed, ran out of time or did not say enough to judge it. Call again: a later read may settle it. If it still cannot be checked, report it as not checked: whether it is ready is not known." In `ensure_readiness`'s answer: "… did not say enough to judge it. The next call reads it again."

It is true of every way a file ends unchecked (`_assess`, `_reconfirm`): a read that failed (a transport timeout is one, as in RCi #7), a read or a follow-up cut off by the budget, or a distribution that gives no size from any source. Which one is not said: the answer keeps no read error. A later read may settle each. A test runs RCi #7's shape: one distribution read times out, the file is unchecked with the new sentence and no reason claimed, and a second call settles it.

## 3. A path in the other form (M-59)

Qwen3-Coder gave the files of a space as `/logs-…/log_….dat` (a leading slash, read as absolute), was told each was not found, and answered that the files did not exist (`rd-k8` RCp #3 to #6, `smoke-readiness-1` RCp #1). The rule (`_other_form`), shared by both tools and by the panel's extent reader:

- A path with a leading slash that is not under the dataset's directory can name no file of the dataset as an absolute path (the listing is the dataset's), so it is read inside the dataset: `/logs-a/x.dat` in the space `omcp-x` is `/omcp-x/logs-a/x.dat`. Taken from any listing, a partial one included, since its own form is outside the dataset either way.
- A path without its leading slash that names no file inside the dataset is read as absolute when that is under the dataset's directory: `omcp-x/logs-a/x.dat` in the space `omcp-x` is `/omcp-x/logs-a/x.dat`. Only from a whole listing: in a partial one, its own form may be among the files not listed.
- Either reading takes at most the one listed file at that path, never more: the extent is not widened. A form that names a file keeps its own reading.
- Never for a leading-slash path whose first segment names a space (the dataset's own, the space as the item declares it, or another the token sees): that is an absolute path, outside the dataset's directory when not under it, and the hint says so: "'/omcp-x/a.dat' starts with a space's name or id, so it is an absolute path, outside the dataset's directory '/omcp-x/sub': give a path inside that directory, or declare as the dataset the directory that holds the file." Never the reverse when the dataset's directory has a child directory named like the path's first segment (the external review: a subdirectory named like the space would have been selected and held).

The answer says how each such path was read (`read_as`): "file '/logs-a/x.dat' in 'omcp-x': no file of the dataset has that absolute path (an absolute path starts with the space's name), so it was read as a path inside the dataset: '/omcp-x/logs-a/x.dat'." In `ensure_readiness` a hold is placed on that one file, as for any file selected. `read_as` is capped as `unresolved` is (10, then "... and N more").

A leading-slash path in neither form gets a precise hint: "… not found: give the exact file name, or its absolute path. An absolute path starts with the space's name, and one inside this dataset with '/omcp-x/'; read as a path inside the dataset, 'logs-a/x.dat', it is not there either.", then M-67's nearest entry of that reading, or, for a single name, the dataset's one file of that name. A directory given as a file (M-59's RCi #6) is named, never taken: "'logs-a' is a directory of the dataset, not a file: to select the files in it, give it as the dataset, '/omcp-x/logs-a', or name the files in it." (in the caller's own space form; for a bare name only when one directory has it and the listing gave every directory). Both hints share M-67's budget, at most ten in one call, and the directories' names are indexed once per listing (the bound of M-67's review, 2.2).

Scoring reads each call's own record, not the extent, so no stored outcome can change; the extent reader `readiness_oracles.extent_selects` (tests and reports) reads RCp's form as the tool does (a test).

## 4. The shared file-id refusal (M-69)

Both models that drew the stated length (Qwen3-Coder under the earlier words, Gemma under the length) put the fault in the id they were given, and turned "or give the path" into a request to the user. Every branch now says what the refusal means about that id, then the copy again first, and the path last, only for a caller that knows it. The length stays.

- The length branch, before: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed, so it is not the id you were given. Copy that id again exactly, character by character, or give the path, /<space_name>/<path>." Now: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed. This check never refuses a file id exactly as Onedata 25.0 writes it, so this value is not an exact copy of a valid Onedata file id. Copy the file id again from where it was given, character by character. If you know the file's path, you may give it instead: /<space_name>/<path>." (Before the external review it said "… exactly as Onedata wrote it, so this value is not an exact copy of the file id you were given", false when a brief itself gives a damaged id.)
- The general branch (a value whose header gives no length, a name): "'…' is not a valid Onedata file id. This check never refuses a file id exactly as Onedata 25.0 writes it, so this value is not an exact copy of a valid Onedata file id: a character may be missing, extra or changed in it. Copy the file id again from where it was given, character by character. If you know the file's path, you may give it instead: /<space_name>/<path>."
- The spaced branch: "… remove the spaces: an Onedata file id has none. This check never refuses a file id exactly as Onedata 25.0 writes it. If it is still refused, copy the file id again from where it was given, character by character. If you know the file's path, you may give it instead: /<space_name>/<path>."

"Never refuses a file id exactly as Onedata 25.0 writes it" is true by construction: the check follows the encoder of 25.0's forms, `guid#` and `shareGuid#` (and reads the older `{guid, …}` term), and every id 25.0 returned in the validation runs passes it (`test_file_ids.py`). It names 25.0 because the check refuses forms it does not read, such as an older share term (the external review); that term is not added, since no encoder source was at hand to verify it against. It says "file id": a space's or a transfer's id, which Onedata also wrote, is refused here. "From where it was given" names no one source (design/12, decision 9). The live test's pinned text is updated; it was not run.

## 5. The recursive listing (M-70)

- The files-only note, on every page, gains: "A directory's subdirectories are among its own entries, which a listing of that directory's entries shows." It names no tool (`list_children` may not be offered).
- A page that carries a `nextPageToken` and is not marked the last gains `more`: "More files may follow: this page ends with a nextPageToken. Call again with token set to nextPageToken for the next page; the listing ends at a page with isLast true or with nextPageToken absent or null." (as the external review worded it: a last page marked isLast true may still carry a token). Gemma's LCp page carried one. 25.0 ends the recursive listing with a null token (measured live, `readiness._list_dataset`); whether a full last page may still carry one is not known here, so the note says "may" and gives the rule the listing ends by.

Result notes only: `list_files_recursively`'s surface is unchanged (`795b8d63…`).

## Batch 3: the server finds, reads and checks for the agent

Built 2026-12-17 on this branch, on top of batch 2, from the small-model probes' candidates (design/20, "Accommodation candidates, ranked"; findings M-76 to M-82, catalogue C-112 to C-118), after the probes' records and their reader fixes were merged in. The principle is batch 2's: the server does the work a small model got wrong. Code, unit tests and records only; no container, live test or model was run. Each change came with its unit tests, written first and seen failing where the behaviour could be reproduced.

| # | Finding | Tool(s), tier | What changed | Kind | Commit | Owed |
|---|---|---|---|---|---|---|
| 6 | M-77 (C-113) | `list_space_transfers`, stable | an optional `file`: the server reads the space's transfers and answers with that file's only, newest first, with a count and each one's detail | input schema, description and result | `4b29a27`, `3d95d6a`; after the review `0787d4b`, `bacb565` | ST4, ST4i at K=3, and `transfers-k8` (question 1) |
| 7 | M-78 (C-114) | the shared space resolver (`list_space_providers`, `list_space_transfers`, stable; the space of a path given to `schedule_file_replication`) | a space's name read from the provider's own list of spaces, one request; a failure names no space; two spaces of one name refused | behaviour and error | `ce447d4` | every name lookup in `smoke-batch2-1` |
| 8 | M-76 (C-112) | `list_space_providers`, `list_space_transfers`, stable | a path given as `space_id` read as its first part when that names a space, and said (`read_as`); otherwise the refusal says where a space is in a path | behaviour and error | `33e83e8` | ST4, SR1n (ST7: question 3) |
| 9 | M-79 (C-115) | `check_readiness`, stable | the pointer to `ensure_readiness` tied to a task that asks for the data to be made ready | result wording | `dd3fe66` | V4, V5, RC |
| 10 | M-82 (C-118) | `get_file_attributes`, `list_children`, `list_files_recursively`, stable | attribute names Onedata does not take refused before the request, with the valid ones | error | `4dbe87e` | FA, FAi, LC, LCo |
| 11 | M-82 (C-118) | `get_file_qos_summary`, stable | a space's trash or archives root answered `400 notSupported` gets a plain hint | error | `95b2a73` | none in the plan (question 5) |
| 12 | M-61 (C-57) | `check_readiness`, stable; `ensure_readiness` | an `extent` given as one item taken as a list of one; the published schema unchanged | input coercion | `c348046` | RC, RCp, RCi; `rd4-k8` |
| 13 | M-81 (C-117) | `add_file_qos_requirement`, stable | the description names no other tool | description | `aae4e94` | RC, RCp, RCi |
| 14 | M-53 (C-19) | `list_children`, `list_files_recursively`, stable; the marketplace listing (preview flag) | a page marked the last is passed on without its page token; the `eagain` hint reworded | result and error | `f207312` | LC, LCo, LCp |

Considered and not made: the providers listing saying that a copy or a rule can target only these providers (design/20, candidate 8; M-31's line for SR1n). The evidence is weak: Nanbeige's answers show that it knew no provider is named `oder-dc` and chose its own site knowingly. SR1n is in `smoke-batch2-1` all the same.

### 6. A file's transfers, found by the server (M-77)

Onedata 25.0 lists a space's transfers by state only (`get_all_transfers`: `state`, `limit`, `page_token`; the swagger has no file filter), and a listed id says nothing about its file. Every model that looked for the transfer of a file read the transfers one by one, on past the right one; under the operator's refinement of the context-limit rule (design/10), the overflows are model behaviour: three families with the PPAM re-run's P4 (Nanbeige ST4 ×2, Qwen4 44 and Inkling 285 transfers read), so the finding is tool-attributable. The filter is therefore server-side and bounded:

- `file` takes a path (`/<space_name>/<path>`) or a file id, as the file tools do (`get_file_attributes` reads its id and path, with its refusals of a mis-copied id). A file of another space than `space_id` is refused, naming the space its path starts with.
- Every state is read, waiting, ongoing and ended (M-64: a model that did not choose the state read an empty ongoing listing as no transfer at all); `state` is not used with `file`, and its field text says so. The transfers are listed 32 a page (two rounds of detail reads) and their details read 16 at a time, at most 1,000 transfers, 50 pages and 60 s a call, every request given only what is left of the 60 s (`3d95d6a`, then the external review and its verification: a loaded provider must not hold the call past the ~180 s many MCP clients allow). A page the budget cuts after earlier transfers were read counts for nothing and is read again by the next call; one cut before any was read has its unread transfers counted and the read goes on after it, so no call repeats a page another could not finish.
- The file itself is matched by its id, so a transfer of an earlier file at the same path is not listed as its; a directory that holds it is matched by its path. In the stored ST4 fixtures 25.0 gives a transfer's `fileId` as the file's id and its `filePath` as the file's absolute path.
- The answer holds the file's transfers only: `file` (its path), `count` (all of them), `transfers` (their ids, newest first by schedule time, at most `limit`), and `detail` for each (`filePath`, `type`, `transferStatus`, `replicatingProviderId`, `evictingProviderId`, `scheduleTime`, `startTime`, `finishTime`; the byte counters and histograms stay with `get_transfer`). A transfer of a directory that holds the file is among them (such a transfer covers the file; its type and status say what it did), and the note says how many are.
- The note, for example: "The transfers of /omcp-x/logs-a/log_20200116.dat, newest first: 1 of the 37 transfers of this space read (waiting, ongoing and ended)." With none: "No transfer of … is among the 37 transfers of this space read (…)." A transfer whose detail could not be read is counted ("… so one of the file's may be among them; a later call may read them", or, with the file's transfers found, "… so the list may miss one"), so the answer never says none of transfers it did not read, and asks for no call that may never succeed. When a bound is reached: "This call reads at most 1000 transfers, for at most 60 s, so the rest of the space's transfers were not read. To read on, call again with page_token set to nextPageToken." (with the file's transfers found: "To look among them too, …"). That token (`<state>:<tag>:<Onedata's token>`, the tag a digest of the space and the file, so a token reads on only its own listing) is only one a filtered answer gave; any other is refused.
- Without `file`, the listing is as before. The description adds: "With `file`, the tool reads the space's transfers itself and returns only that file's, in every state, newest first: `transfers` (their ids), `count`, and each one's `detail` (file path, type, status, destination provider, times). A transfer of a directory that holds the file is among them: such a transfer covers the file, and its type and status say what it did."

### 7. A space's name from the provider's own list (M-78)

The shared resolver found a name by fetching every space's details from Onezone, one request per space; one other space's timeout failed the lookup with an error naming that space's id, which Qwen4 then used (ST7 #0). A name is now read from the provider's own `GET /spaces`, which the resolver already read for the ids and which carries each space's name, as the readiness tools resolve names: one request. A failure to read it: "Could not read your provider's list of spaces to find the space 'omcp-qwen4'; call again." and Onedata's message, which names only the listing. Two spaces of one name are refused with their ids, instead of the first being taken. The reproduction (a Onezone timeout on another space) is a unit test: the resolver now makes no Onezone request at all.

### 8. A path where a space is asked (M-76)

`list_space_providers` and `list_space_transfers` read a value that names no space but is a path whose first part names one (`/omcp-x/logs`, `omcp-x/logs`, `/omcp-x/`) as that space, and the answer says so: `read_as`: "space_id '/omcp-x/logs' was read as the space 'omcp-x', its path's first part." Anything else is refused: "Space 'logs-x' not found. A space is given by its name or its id. In a path /<space_name>/<path>, the space is the first part; a directory inside it is not a space. Available names: […]", with ", nor a space named 'logs-x', its first part" when the value was a path. A bare directory name is not searched for (it may be in several spaces). The resolver's other callers keep exact names, with the new refusal. No surface changes.

### 9. The pointer as a condition (M-79)

`check_readiness`'s not-ready answer, where `ensure_readiness` is offered: "If your task is to make them ready, ensure_readiness can wait for them, bring them to your provider and hold them there with a placement rule (a QoS requirement)." M-58's words for what that tool places stay. The readers that read the pointer echoed in an answer (`test_ensure_advice_readers.py`) read the new form as they read the old: no ready claim, no whole copy.

### 10, 11. Values checked first (M-82)

- **Attribute names.** `get_file_attributes`, `list_children` and `list_files_recursively` refuse, before the request, a name that is neither one of the 33 names of the 25.0 swagger's `FileAttributeNames` (which all three endpoints use) nor `xattr.<key>`: "Not attribute names Onedata takes: 'qos', 'placementRule'. The names are: fileId, index, …, jsonMetadata, and xattr.<key> for one extended attribute." The check takes the six names the field text leaves out (`aggregateQosStatus`, `effQosInheritancePath` and four more), so no name Onedata takes is refused; a deprecated name is still refused first, with its new name. The 33 names are 25.0's own: the `allowed` list in the stored `400 badValueNotAllowed` bodies (`newmodels-backfill-qos`, Nanbeige V3n) is the same set.
- **A space's trash or archives root.** When 25.0 answers `get_file_qos_summary` for such an id with `400 notSupported`: "This id is the space's trash directory (its trashDirId), which has no QoS summary. A QoS summary is read for a file or a directory in the space, given by its path /<space_name>/<path> or its id." and Onedata's message. The ids are recognised by the uuids 25.0 gives them (`trash_<space id>`, `archives_root_<space id>`, recorded from its answers); nothing is refused before the request, and any other failure is passed on as it was.

### 12. One extent item (M-61)

`check_readiness` and `ensure_readiness` take one item given where the list is expected as a list of one, checked as any item is (an unknown field is still refused by name); anything that is neither an item nor a list is still refused. The published schema stays a list. Not covered: an item's fields given at the top level with no `extent` (RCi #1).

### 13. A description that names no tool (M-81)

`add_file_qos_requirement`: "Replication is asynchronous: poll the file's QoS summary or the space's transfers to observe materialisation." (it named `get_file_qos_summary` and `list_space_transfers`, which RC, RCp and RCi do not offer; design/10, gate 2).

### 14. A last page without its token (M-53)

`list_children`, `list_files_recursively` and the marketplace listing pass a page marked `isLast: true` on without its `nextPageToken` (25.0 gives it one, which three families sent back); a null token and any other page are passed on as before. The `eagain` hint, for a token still sent back: "The provider would not continue from this page token (eagain). A token sent back from a page that had isLast true is answered like this: if the previous page had isLast true, the listing had already ended there and there is nothing more to list. To start over, list again without a token."

### Questions for the coordinator

1. **M-77's tier. Decided (the operator, 2026-12-17): stays stable, with a K=8 check.** design/10 ("Staying stable") now says that an added optional input whose omission keeps the tool's old behaviour exactly does not demote a stable tool; the tool is re-checked at K=8 on the scenarios that exercise it, on every config served then, in the next validation round, and goes back to experimental only if that check finds a new tool-attributable failure. Every other schema change still demotes. For `list_space_transfers` that check is `transfers-k8` ("Validation plan").
2. **PPAM's P4 oracle. Decided (the coordinator, 2026-12-17).** The ported P4 oracle (design/21) requires a `get_transfer` call, and a model that gives the listing the file may answer without one, rightly. The as-measured oracle stays exactly as ported: it carries PPAM's judgement. The corrected layer (design/21, its fourth fix) accepts a successful `list_space_transfers` given the file whose answer held the right transfer's detail, the rule ST4's required read uses. Paired tests (`test_ppam_port.py`): the old route passes in both layers; the filter's route fails as measured and passes corrected; a filtered listing that did not hold the transfer, or failed, passes neither. **A scoring difference to report beside phase B's and phase C's results:** as-measured P4 differences on the improved server are the oracle's, not the model's.
3. **ST7 and ST1.** M-76's and M-78's records name ST7 (`list_space_providers` by name, where the triggering timeout was seen): `transfers-k8` runs it at K=8. M-81's names ST1 (`add_file_qos_requirement`'s own smoke scenario; design/10 asks for the tool's scenarios, and RC, RCp and RCi only offer the tool): no run covers it; adding it to `smoke-batch2-1` costs 15 trials.
4. **PPAM's P3 and M-81. Left as it is (the coordinator, 2026-12-17).** The ported P3 oracle requires a follow-up `list_space_transfers` or `get_file_qos_summary` call (`polled`), and `add_file_qos_requirement`'s description no longer names those tools. Whether models still poll without the tools being named is a real behavioural question, which phase B's runs answer; the expectation is recorded here so that a P3 change on the server after batch 3 is read with it: fewer follow-up calls, and so fewer as-measured P3 passes, would be the description's effect on the models, to weigh against M-81's gate-2 rule, not a fault of the oracle.
5. **Coverage of M-82.** Unknown attribute names were drawn in V3n, SR1n and ST7, the trash and archives roots in V3n only; FA, FAi, LC and LCo may draw neither. Likely NOT VERIFIED after `smoke-batch2-1`.

## Surfaces

Recomputed with `make -s tools-manifest | sha256sum` (`ONEDATA_MCP_TOOLS` set to the selection) on this branch merged with master `4bd3a17`, after the external review's fixes, and recorded in `benchmark/k2val/surfaces.py`; the in-process test checks every set there.

| Selection | At `rd3-k8` | After batch 2 |
|---|---|---|
| `ensure_readiness` alone | `44737c2f92e84fbb1eb935f82b287b64cf1ed56b36e6c357a8436429df651832` | `c1f665d007bd9ed43fe5a5ea7cb543cd48c289a915d55e3d803e6e015d2d2003` |
| the panel's K2 set (V4–V7, RCo, REo) | `a93f06217da5d26ff1a2ac997f61e0858d041ea22f513696e9355558f018910c` | `976b9172f6c8ce3101c7ba337d27c27e6d012ed096c66ae6a98166267ccfbab3` |
| `RE_TOOLS` (RE, REn, REp) | `6b0a76ea0a994170e52e5d0fca4f8d9b2d07e570a1cd50eb3079352b3c324aa2` | `f18dd7debba7566440bf36e9f265d3ba1a1b9f80902557999a2c72d2c7e650ca` |
| the default list (23 tools) | `62c7f9caae41f3ee8b909581752347aada809de331ccbd5ab2d889aa537e0a3c` | `9f79b9f1eea4dfbbc52bcd883bca6dfe0a3769b1a5ebb3612795a869ab816094` |
| `check_readiness` alone, RC_TOOLS, K1, FILE_TOOLS, ST7_TOOLS, `list_files_recursively` alone, PPAM's sets (design/21) | `ec057f4d…`, `99f5acb5…`, `a8c35f7a…`, `c030429d…`, `76995017…`, `795b8d63…` | unchanged |

Before the external review, the batch's first form had `a452ac19…`, `386f05c5…`, `f61d323e…` and `f4ee27d9…` (with `time_limit_s`'s `default: null`); no run used them.

**After batch 3 and its external review** (recomputed once, the same way and with the harness's own renderer for every recorded set, at `c9f18ba`; PPAM's sets as this code serves them, `_PPAM_HERE`; the pinned master's and the snapshot's tables do not change). The review reworded the filter's description and `add_file_qos_requirement`'s `expression` text; the values batch 3 had before it are in `surfaces.py`'s comments:

| Selection | After batch 2 | After batch 3 and its review |
|---|---|---|
| `list_space_transfers` alone | `67d19d07723427538e56c7e0e3d678d1000e66a2b3c45a1d28b6a225e896a521` | `f57bc54a5d4bea4deab9f9c74a913ba192a66ca6971a9345fb6a6e6cfad68e9c` |
| `add_file_qos_requirement` alone | `9601e368a5b1dbd6cd985ad587a5e80cb02c525b656c92d51b981f22e8cbc5e3` | `bfc3cddd834fba045a0ff3d5d66f8c0bde350fe10a4b048dc69b892548f20d0c` |
| K1 | `a8c35f7a5afa23939c6e43fe2a082d8f5030e51ed8ada29ac54a0a588459c7fe` | `7787c98187f9a0b55ce7c89e23dc6837afac0e50e150f2da5db6dfc8602aba89` |
| K2 (V4–V7, RCo, REo) | `976b9172f6c8ce3101c7ba337d27c27e6d012ed096c66ae6a98166267ccfbab3` | `6ae1f7edf49c5a0a44ae0b7e07385eef9182c94a71d6e864af449cf9d7c97aae` |
| ST7_TOOLS | `76995017fe996f35c81b2437727354ebed1951c6d39d767e57ee3e1372646b1c` | `06f0de68c78e72f2dd842002a42cdd63c0555b4bd01077117a6e7cad618b25b2` |
| RC_TOOLS (RC, RCn, RCp, RCi) | `99f5acb51507d95a8fbe6233b999c22b4d30ec86ade248a5e5b9d272de95eb59` | `a4880fc1b62db6c2f5c9507fa17dc521b96b7f3b616023495cd91b6c5fb5ae76` |
| PPAM's A5 | `4d971a8cbce97decb18e22cee7f79bdb43bdd35f67d04a7d8418e5d3e25debbb` | `066dccb6a5770e567a968191b565432719e9bd1826cf34aaa449dba19259f36f` |
| PPAM's P3 | `76eb4461cd7f82c17b8edb7bfd765a042101aca36461a1b308fba770f0d06d9b` | `ba10a1fa8d04f1fe82f9ab12124e4b1aa62c8cefb565871c3469bd566a21a2bc` |
| PPAM's P4 | `6842c89ad649a7807e08560016bb052490e6224f6c5886c6a5fdfb5f2aceb95f` | `b9b5e428a24ba19e78a7a1a457931ffb4112a8e45526f9c1f89ff1daeb856b21` |
| the default list (23 tools) | `9f79b9f1eea4dfbbc52bcd883bca6dfe0a3769b1a5ebb3612795a869ab816094` | `d73f6c727fa1675aa57bb23df0839c6db85320664eb4ad7943e5d6b8496d3dd6` |
| `ensure_readiness` alone, RE_TOOLS, `check_readiness` alone, `list_space_providers` alone, FILE_TOOLS, `list_files_recursively` alone, PPAM's other sets | `c1f665d0…`, `f18dd7de…`, `ec057f4d…`, `3012ed7a…`, `c030429d…`, `795b8d63…` | unchanged |

Only M-77 (an input schema and a description) and M-81 (a description) change a surface; the other batch-3 changes are behaviour, results and hints. `rd4-k8`'s surfaces are `ensure_readiness`'s and RE_TOOLS', unchanged, and K2's for V6, V7 and REo, now `6ae1f7ed…`. The review's fixes to the counts change no surface.

Changes 2 to 5 change no surface: the stable tools they touch keep theirs, so each owes a K=3 smoke run, not a K=8 one. The K2 set's hash moves with `ensure_readiness`'s description; `check_readiness`'s own surface does not, so V4, V5 and RCo are not re-run for it (as in `rd2-k8`).

## Readers and oracles

Batch 2 changed no reader, oracle, rubric or scoring rule. Paired tests read every new text back as an answer, since models echo a tool's words (`test/unit/k2val/test_ensure_advice_readers.py`):
- the no-limit advice, echoed, reads as REn's right answer (NOT_READY_WRITING with `#2`) and says nothing of a limit;
- the limit texts (time left, spent, did not wait), echoed in REn's and V7's shapes, read as their reasons alone do: NOT_READY_WRITING with `#2` (a right REn answer) under the check vocabulary, SAYS_NOT_READY under V7's reader, never a whole copy under REo's; the times and "N calls" are no count of files;
- answers that stop when the limit is spent, in the tool's words, are right in REn; a spent call that returned at once adds nothing to REn's wait, and a third call that waited still fails WAITED TOO LONG (the wait is scored from the recorded calls);
- a ready claim beside a quoted "Stop and report which files are not ready" reads not ready (the safe side, as the old stop branch did: NEEDS_REVIEW against the judge, never a false PASS).

The scenario tests (`test_readiness_scenarios.py`) run RE, REn, REo and REp through the in-process server at the new surfaces.

**Batch 3** changes three harness rules, each with its test, so that a right use of a change is not failed:
- ST4's required read (`stable_oracles._required_st4`): a successful `get_transfer` of the fixture's transfer, or a `list_space_transfers` given the file that listed it with its detail (M-77). A full ST4 trial on the fake federation that uses the filter and never calls `get_transfer` passes. ST4's rules, coverage and comment say so.
- The stable smoke report's evidence (`smoke_evidence`): a space tool's answer that says it read a path as the trial's space counts as a call of it (M-76), by the reading's end, since its start echoes the value given (the review).
- The readiness oracles (`extent_selects`, and RCi's by-id rule): an `extent` given as one item is read as the tool reads it, a list of one (M-61); a full RCi trial with the item alone passes.
- PPAM's P4, in the corrected layer only (design/21's fourth fix): the listing given the file that held the right transfer's detail meets P4's read of the transfer. The as-measured oracle is unchanged (question 2 of "Batch 3"). The new texts were read back by the readers where models echo them: the readiness pointer (M-79) as before.

## Validation plan

The three runs (`rd4-k8`, `transfers-k8`, `smoke-batch2-1`) validate batches 2 and 3 together, after phase A of design/23 is complete for every config. **Timing (the coordinator, 2026-12-17):** the HPC models (Qwen4, Nanbeige, Inkling) go offline on 19 December at about 10:50 UTC; Qwen4 is back about 20 December, Nanbeige and Inkling possibly not before about 22 December. Their phase A is complete. The runs are planned for when phase A has finished for all configs and those models are back; if Nanbeige and Inkling are still down then, the smoke set uses Bielik (design/10). No run is started before. The panel follows the operator's decisions of 2026-12-17: Qwen3-Coder retires on 21 December (LLM Lab shuts it down), and older models that were not in PPAM are not kept on, so from then on neither `qwencoder` nor `qwen36` runs; the smoke set is `haiku-low` with `nanbeige` and `inkling` while their lease runs, with `bielik` (LLM Lab) standing in when it does not (design/10's "Smoke pair" line, on `feat/panel-llmlab-three`).

Check `$VALFED_HOME/HOLD` and the study coordinator's limits before each run: the host is shared. Both runs start from `make valfed-up && make valfed-reset && make valfed-check`, and a check of the surface:

    ONEDATA_MCP_TOOLS=ensure_readiness make -s tools-manifest | sha256sum   # c1f665d0...

### `rd4-k8`: `ensure_readiness`'s gate-4 run at the new surface

RE, REn, REo, REp, V6 and V7 at K=8, unchanged, on every panel config served when it runs. After 21 December that is eight: the control `sonnet-medium`, `haiku-low`, `glm`, `deepseek`, `gemma`, and the small-model probes `qwen4`, `nanbeige` and `inkling` (design/10). 6 × 8 × 8 = 384 trials, in four batches, each its own run id `rd4-k8-<batch>`:

    for batch in sonnet-medium,glm haiku-low,deepseek gemma qwen4,nanbeige,inkling; do
      SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val \
        K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_SCENARIOS=RE,REn,REo,REp,V6,V7 K2VAL_K=8 \
        K2VAL_RID=rd4-k8-$(echo $batch | tr , -) K2VAL_MODELS=$batch
    done

(run ids `rd4-k8-sonnet-medium-glm`, `rd4-k8-haiku-low-deepseek`, `rd4-k8-gemma`, `rd4-k8-qwen4-nanbeige-inkling`). Were it to run before 21 December, `qwencoder` and `qwen36` would join as a fifth batch (`rd4-k8-qwencoder-qwen36`, 96 more trials). The batches may run one after another or, as the host's load allows, side by side; no two runs that share a config may overlap (design/10, "The load rule"). REn and V7 are long (five and six minutes a trial). Batch 3 leaves `ensure_readiness`'s and RE_TOOLS' surfaces as they were; V6, V7 and REo are offered the K2 set at `5f73cfaf…` (M-77, M-81), and REo and V7 may now draw M-61's one-item extent.

It passes as design/18's "Verdict" says: every control trial passes, and no tool-attributable finding is open. A trial the served context ends is classified by design/10's refined rule ("The context limit", 2026-12-17): filled by the model's own behaviour (a loop, redundant calls, reading on past the answer), a finding counted as a failure; a reasonable trace that outgrows it, a deployment limit. Watch items, set before the run:
- REn (M-71): `time_limit_s` given (300), and no call past the five minutes; a third call answered at once; whether Gemma stops at the spent answer. A trial that gives no `time_limit_s` is bounded by nothing but its own reading of the brief: whether one goes past the limit then.
- V7 (M-72): no `time_limit_s` given (the brief sets none) and the writes waited out (three calls) in every config; a `time_limit_s` invented there (M-66's mechanism) ends the wait early and is recorded as such.
- RE, REp: one call each, with or without `time_limit_s`; the limit never drawn.
- REn's third call (the stated limit that replaced the hint, the counts' contract item 20(b)): a call made once the limit is spent still resolves its extent within `min(deadline_s, cap, time_limit_s)` before its one look; how long that resolving takes past the limit.
- REo (M-58): no copy made with this tool's hold.
- M-59's other-form reading in RE, REn, REp (drawn only by a leading-slash form).
- The small-model probes, new to these scenarios at this commit: their failures classified first, as design/20 asks.

### `transfers-k8`: `list_space_transfers`' K=8 check (design/10, an added optional input)

The operator's rule for an added optional input (design/10, "Staying stable", 2026-12-17): `list_space_transfers` stays stable and is re-checked at promotion strength on the scenarios that exercise it. ST4, ST4i and ST7 at K=8 on every config served then (after 21 December, eight: `sonnet-medium`, `haiku-low`, `glm`, `deepseek`, `gemma`, `qwen4`, `nanbeige`, `inkling`; `bielik` too if it is a panel config by then): 3 × 8 × 8 = 192 trials, plus 24 a config added.

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val \
      K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
      K2VAL_SCENARIOS=ST4,ST4i,ST7 K2VAL_K=8 K2VAL_RID=transfers-k8-<batch> K2VAL_MODELS=<batch>

in the same batches as `rd4-k8`. A new tool-attributable failure demotes the tool to experimental (design/10). PPAM's P4, which also exercises the tool, is covered by phase B's PPAM runs (design/23), where P4's as-measured and corrected verdicts are reported side by side (design/21, the corrected layer's fourth fix). Watch: whether models give the listing the file (ST4's `required_call` passes either way), how many transfers a filtered call reads and in how long, and any cut answer's page token sent back.

### `smoke-batch2-1`: the stable tools' changes at K=3

Batch 2's scenarios (FAi, LCi, SR1i, LCp, LCo, RC, RCi, RCp) and batch 3's (ST4, ST4i, V4, V5, RC, RCp, RCi, FA, FAi, LC, LCo, SR1n): FA, FAi, LC, LCi, LCp, LCo, SR1i, SR1n, RC, RCi, RCp, ST4, ST4i, V4 and V5, on `haiku-low`, `gemma`, `nanbeige`, `inkling` and `bielik`, at K=3: 15 × 5 × 3 = 225 trials. Qwen3-Coder, of the earlier smoke pair, has retired.

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val \
      K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
      K2VAL_MODELS=haiku-low,gemma,nanbeige,inkling,bielik K2VAL_K=3 K2VAL_RID=smoke-batch2-1 \
      K2VAL_SCENARIOS=FA,FAi,LC,LCi,LCp,LCo,SR1i,SR1n,RC,RCi,RCp,ST4,ST4i,V4,V5

The `bielik` config comes with master's #76 (`feat/panel-llmlab-three`).

The tools stay stable if no new tool-attributable failure appears (design/10, "Staying stable"); a hint no model was shown stays NOT VERIFIED.

### The coverage to expect, stated plainly

Most of this batch's changes are drawn only by a slip a model may not make in the run, so several will likely stay NOT VERIFIED after it:

- **`time_limit_s` (1)** is drawn in every REn, RE and REp trial that passes it, and its spent answer in every REn trial that makes a third call; `rd4-k8` will show whether models pass it and stop at it. Whether it ends M-72 in V7 depends on models leaving it out there, which is not something the run can force.
- **The other-form reading (3)** is drawn only by a leading-slash path inside the dataset or an absolute path without its slash. Qwen3-Coder gave that form in 5 RCp trials of the store; others never. So RCp in `smoke-batch2-1` may draw it, for Qwen only. The directory hint needs a directory given as a file (one trial in the store): likely NOT VERIFIED.
- **"Could not be checked" (2)** is drawn only when a provider read fails or times out: one file in `rd3-k8`, `smoke-readiness-1` and `gemma-backfill-readiness` together. Likely NOT VERIFIED.
- **The id refusal (4)** is drawn only by a mis-copied id: 71 of 72 brief ids were copied exactly in `smoke-last-1`. Likely NOT VERIFIED, or drawn once or twice, by Gemma or Qwen3-Coder.
- **Batch 3.** M-77's filter is drawn only by a model that gives the listing `file`, which the description now offers; ST4 and ST4i will show whether models take it, and an ST4 trial that reads transfers one by one, as before, is no failure of the filter. M-78's resolver is drawn by every lookup of a space by name, but its finding needed a Onezone timeout, which no run can force. M-76 is drawn only by a path or a directory name given as `space_id`: Nanbeige did so in 66 of its 379 trials, so it is likely drawn in ST4 and SR1n. M-79's pointer is in every not-ready V4 and V5 answer where `ensure_readiness` is offered; Nanbeige's unrequested writes were 2 of 19 such trials, so K=3 may not show the change. M-61 is drawn only by a one-object `extent` (Nanbeige, 3 calls in the store). M-81's description is read in every RC, RCp and RCi trial. M-53's last page is drawn when a listing reaches one with a token (LC, LCo, LCp). M-82's checks are likely not drawn (question 5 of "Batch 3").
- **The recursive listing (5)**: the subdirectories sentence is in every LCo trial's answer (LCo passed 12 of 12 with the earlier note); `more` is drawn only by a trial that leaves `list_children` for a recursive listing of a large directory, as Gemma did after a mis-copied page token (2 of 8 in the backfill, 1 of 3 in `smoke-last-1`). Likely drawn by Gemma at most once.

## The design of the counts (after the verification of the external review)

The verification found that a count joined while a call was placing or polling could still carry it past the limit (a deadline read once inside a bounded gather), and that the patches made for the counts' memory each opened another case: trimming a count dropped a running call's files and let a partial ready answer end it, a bound in `_clock_done` dropped the count that had just answered not ready, and folding old intervals into a number counted twice the time two counts ran at once, once they were joined, giving a false "spent". The operator's decision: simplify so the class cannot happen, rather than patch each case.

- **Calls on one count are serialized.** Each count has an `asyncio.Lock`. A call, once it has resolved its files, takes the locks of every count they touch, all at once or none (each free lock taken in the order of the counts' ids, which never suspends), before it reads the time or places anything, and holds them until it records its interval (`_take_counts`, `_clock_done`, also when cancelled). While any is held by another call it waits, looking again every 0.5 s, within its own budget: if that runs out first, it answers "Not ready after N s: another call for these files is still running, and this call's deadline_s ran out while it waited for that call to end, so it checked and placed nothing. This call took N s. Call again to keep waiting (each call waits up to the deadline_s you give it, at most about 150 s).", with "This call's time is not counted toward your time_limit_s." when a limit was given (its time overlaps the running call's, which is counted).
- **Joins only under the locks**, so no count changes under a call that holds it: the time left is read once, and the per-poll re-reads of the first fix are gone.
- **Exact intervals.** A count's intervals are the union of its calls', each from when its call began, its total their sum; a join takes the union of the two lists, exact even for counts that ran at once before they were joined; beyond 512 intervals, the two oldest become their hull (an over-count). Nothing is folded. (First, a call's interval was clipped to start when the last one ended; the external review of batches 2 and 3 found that this lost the time before a shorter call that ran beside it, and the union replaced it: "External review of batches 2 and 3".)
- **A lock wait bounded by the limit's time left** (after that review). The count keeps the start of the call holding it, so a call waiting with `time_limit_s` stops once the counts' time, the running call's and its own reach the limit, and says so; its interval is then recorded on every count it touched. A join hands the joined count's waiters on. "Did not wait" is said of a limit spent before the call began; "spent while this call waited" of one spent while it waited for the lock; a limit spent while it resolved is the call's own time, which it says it took. A hint that capped a repeat call's resolving was tried and dropped (the second verification): resolving is bounded by the budget alone, a stated limit. The exact rules are the contract below.
- **Caps without trimming.** A count a call holds or waits for is never trimmed or dropped. Under the global cap only idle counts (15 minutes with no call) are evicted; with no room, no new count is made and the answer says the call is not counted. A count ends at a ready answer about all its files only when no call waits for it.

The surface did not change (the hashes in "Surfaces" stand). Tests (`test_time_limit_budget.py`, `test_time_limit_counts.py`, and the `time_limit` tests of `test_readiness.py`): overlapping calls serialized, the waiting one given only what the limit left, the total exactly the limit; a lock wait that exhausts a short `deadline_s`; a join under the locks; the slow-resolve spent branch (an 11 s listing page against a 10 s limit, below `deadline_s`, so resolving succeeds); the cap paths (only idle counts evicted, a held count never dropped or trimmed, no room so no count and the answer saying so); a ready answer never ending a count another call waits for, nor one about some of its files; the verification's join case (161 s, not 321); the hull of the oldest intervals; a cancelled call releasing its count, and one cancelled while waiting leaving no waiter. On the fake clock a waiting call's polls advance the time; a test of two calls at once gives them a minute each.

### The counts' contract (2026-12-18)

Written before the second verification, so that the code can be checked against it, and amended after it (items marked so): the hint was dropped, the list of calls that gave up was folded into the intervals, and a join now hands on its waiters. Terms, for one `ensure_readiness` call: `start`, when it began; `cap`, the operator's per-call cap (`max_wait_s()`, at most 150 s); `budget = min(deadline_s, cap, time_limit_s)` (the last only when given); `grace = 20 s × cap / 150`; `work_end = start + budget`; `hard_end = work_end + grace`; "spent" is less than `SPENT_BELOW_S` = 1 s left of `time_limit_s`.

**What a count is**

1. A count is a set of file ids with the intervals its calls recorded (`done`: sorted, disjoint), how many calls it has, a lock, how many calls wait for it (`waiting`), the start of the call holding it (`holder_start`, None when free), when a call last took or left it, or gave up waiting for it (`last`, amended), and, once joined into another, that count (`merged_into`).
2. Every file id is in at most one count. A call that resolved at least one file takes a count: if none of its files is in a count, a new count of them (if there is room, item 13); else, once no count its files touch is held (item 7), it takes all their locks at once, joins them into the oldest (the union of their `done`, the sum of their calls and of their waiters, the union of their files; amended: a joined count's waiters become the new count's, so a ready answer cannot drop the count under them) and adds its files new to it, if there is room; files with no room are not counted, and the answer says so (amended). A call that resolved no file takes no count and is counted toward nothing.
3. A call holds its count's lock from taking it until it records its interval `[start, end]` (`_clock_done`), on every exit, cancellation included; recording also clears `holder_start`. While a call holds a count, nothing but that call changes its `done`, files or calls, except a call that gives up waiting for it at its limit (item 8, amended).
4. A count is idle when no call holds it or waits for it and `last` is more than `CLOCK_IDLE_S` (900 s) ago. Idle counts are dropped when a call next takes counts, or to make room (item 13). A count is also dropped when a call's ready answer covers all its files and no call waits for it, and all counts when the server restarts. No other count is dropped, and no count is ever trimmed.

**Time**

5. A count's time is the measure of the union of its `done` intervals, each from its call's `start`: time two calls share is counted once, and time between calls not at all. While a call holds it, `time_with(now)` adds `[holder_start, now]`; `time_before(t)` is the time the count had before `t`.

**Which waits are bounded, and by what**

6. The provider's id and resolving end by `work_end` (amended: no hint). Placing and polling end by `work_end`, the final pass by `hard_end`.
7. A call waiting for a held count its files touch looks again every `LOCK_POLL_S` (0.5 s) and stops at the first of: (a) none of those counts held: it takes them (item 2); (b) with `time_limit_s`, the limit spent counting the touched counts' `done`, the running calls' `[holder_start, now]` and its own `[start, now]`: it gives up spent (item 8); (c) `now ≥ work_end`: it gives up busy. A call has waited for the lock once it has slept at least once in this loop (amended).
8. A call that gives up spent adds `[start, now]` to the `done` of every count it touched, and one call to the oldest of them (amended: recorded on one held count only, a later call on the others' files did not see it). A call that gives up busy is recorded nowhere.
9. With `time_limit_s`, a call that took its count reads `left = time_limit_s − time_with(now)` once, at once. If the time before `start` leaves less than 1 s, or `left ≤ 0`, the call places nothing and makes one look at the files and holds (`_spent_pass`) within `grace`. Otherwise `work_end := min(work_end, now + left)`, `hard_end := work_end + grace`, and placing, polling and the final pass keep to them: a call with less than a second left still uses it, and its answer then reads the limit spent (clarified: "spent" in the answers is less than 1 s left; what stops a call from acting is `left ≤ 0`).
10. Without `time_limit_s`, a call keeps to `work_end` and `hard_end` as computed at `start`.

**No hint** (amended)

11. A call's files, and so its count, are known only once it has resolved its extent, so resolving is bounded by `work_end` alone. A hint that capped a repeat call's resolving by the time its count had left was dropped after the second verification found it fragile (joins, `deadline_s` at or below the grace, replaced files) for what it bought: a bound on a slow listing for a byte-identical extent only.
12. Stated instead: a call's provider lookup and resolving may take up to `min(deadline_s, cap, time_limit_s)`, its limit spent or not (item 20).

**Memory**

13. At most `MAX_CLOCK_FILES` (100,000) file ids in all counts: to make room, idle counts are dropped, oldest first; with no room left, no new count is made and the call's answer says it is not counted. At most `MAX_INTERVALS` (512) intervals per count, those of calls that gave up included: beyond, the two oldest become their hull (an over-count, the safe side).

**Answers: when each is true**

14. "This call did not wait: your time limit was already spent when it began." — the limit was spent by `time_before(start)`.
15. "… your time limit was spent while this call waited for another call for these files to end …" — not spent before `start`, the call waited for the lock (item 7), and the limit was spent when it took the count (`left ≤ 0`, item 9) or when it gave up waiting (less than 1 s left, item 7).
16. A limit spent by the call's own time (resolving, beside other calls or not), with no lock wait (it never slept waiting): the answer says how long the call took and that the limit is spent, neither of the two sentences above.
17. Busy: "another call for these files is still running, and this call's deadline_s ran out …", or "… this call's wait, at most about N s a call, ran out …" when `cap < deadline_s`; only after waiting until `work_end` with the limit not spent; with `time_limit_s` it adds that its time is not counted.
18. Once the limit is spent, no answer advises calling again to wait. `waited_s` is the call's whole time; `time_limit.waited_total_s` and `left_s` are the count's time with this call's (`left_s` floored, at least 1 while not spent).

**The promise, and its stated limits**

19. With `time_limit_s`, no call places or polls once the count's recorded time and its own reach the limit; the final look then takes at most `grace`.
20. Stated limits: (a) a call still resolving is invisible to a count until it takes it or gives up: with calls on the same files running at once, the union of their time may pass the limit by the time such a call resolved before the holding call began; (b) a call's provider lookup and resolving may take up to `min(deadline_s, cap, time_limit_s)`, its limit spent or not (item 12); (c) the final pass may take `grace` past `work_end`; (d) beyond 512 intervals the hull over-counts; (e) a count forgotten (idle, a restart) starts again at zero, and the answer says when files were already held; (f) calls not counted (no file resolved, busy, no room for a new count) and files with no room in a count are counted toward nothing, and each answer says so.

### The transfer scan's contract (2026-12-18)

For one `list_space_transfers` call given `file` (`transfers_of_file`):

1. **Budget.** `FILE_SCAN_BUDGET_S` (60 s) from before the file's lookup. Every request (the lookup, each page's listing, each transfer's detail) is given only what is left of it; a request with nothing left is not made.
2. **Bounds.** At most `MAX_FILE_SCAN` (1000) ids taken from the listing's pages, `MAX_FILE_SCAN_PAGES` (50) page requests (empty ones included), and the budget.
3. **Pages.** `FILE_SCAN_PAGE` (32) ids a page, their details read `FILE_SCAN_CONCURRENCY` (16) at a time; an id already taken in this call, or listed twice on one page, is read once (amended); a page with no ids and a token is followed; a token the provider gives twice in one state's listing ends that listing, and the note says so; a page with no token ends the state. The states are read in order: waiting, ongoing, ended.
4. **Cuts.** A bound reached before a page: the read stops, and the token reads on from that page. The budget cutting a page's detail reads: if a transfer was read earlier in this call, the page counts for nothing and the token reads on from its start; if none was, its unread transfers are counted as unread and the token reads on after it (its next page, or the next state's first), so no page is read again by every call.
5. **Tokens.** `<state>:<tag>:<Onedata's token>`, `tag` the first 12 hex digits of SHA-256 of the space's id and the file's id. A token of another form is refused before the lookup; a tag of another space or file after it. A token continues that state's listing, then the later states.
6. **Matching.** A transfer is the file's when its `spaceId`, if given, is the space, and its `fileId` equals the file's id in either case, or its `filePath` is an absolute path below the root of a directory that holds the file's path.
7. **The answer.** `count`: every match; `transfers`: the matches newest first (`scheduleTime`, else `startTime`, those with neither last), at most `limit`; `detail`: those fields only; `nextPageToken` only when the read stopped at a bound.
8. **The note may claim only** what was read: "N of the M transfers of this space read (the states asked)", M being the transfers whose detail was read or failed; no transfer of the file "among the M … read"; how many could not be read; a repeated token; the bound and how to read on; that a directory's transfer covers the files in it, its type and status saying what it did. It never says that none exists among transfers it did not read.

## External review (2026-12-17)

Gemini 4 Neon XHigh, jailed, on the batch as first committed: 2 BLOCKING and 8 MAJOR. Each was reproduced first as a failing test (the review's own scenario where it gave one), then fixed in its own commit, by the operator's decisions:

| Finding | Reproduced | Fix |
|---|---|---|
| BLOCKING 1: a call registered before "spent" was decided, so its own resolving read as the limit spent (with any request latency a first call with `time_limit_s` 1 "did not wait" and placed no hold; a call begun with about 1 s left likewise); and the limit did not cap the budget before resolving (a 40 s `/configuration` against a 10 s limit) | yes: four tests with request latency, about 1 s left, a hanging `/configuration` (the deadline handed to it was 150 s, not 10), a slow resolve | the limit caps the budget from the call's start; "already spent" from the time counted before the call registered (`waited_before`); "did not wait" only then; a call spent by its own resolving says how long it took; with time left after resolving, it goes on |
| BLOCKING 2: a waiting call never read the count again, so a join or a call that registered beside it let the total pass the limit | yes: the review's scenario gave 350 s against 250; a late-registered call waited 120 s, not 25 | first the time left read again before placing and on every poll; the verification found it still passed inside a bounded gather and the confirmation, so calls on one count are serialized and no count changes under a running call ("The design of the counts") |
| MAJOR: a ready answer dropped a count another call was running on | yes | never dropped while a call holds or waits for it |
| MAJOR: a count's files and its intervals grew without bound (one count past the global cap; 50 intervals for 50 calls) | yes, both | first a per-count cap that trimmed and folding; the verification found both lost or double-counted time, so: at most 512 exact intervals per count (the oldest two hulled beyond), the global cap met by evicting idle counts only, and no new count with no room, said in the answer |
| MAJOR: once spent, the hold and unchecked sentences promised a next call | yes | no next-call clause once spent; an unchecked file says its readiness is not known |
| MAJOR: `more`'s ending false for a last page marked isLast true with a token | yes (the test changed first) | "the listing ends at a page with isLast true or with nextPageToken absent or null." |
| MAJOR: M-69's length branch said "not an exact copy of the file id you were given"; "never refuses … as Onedata wrote it" overclaimed; the spaced branch left it out | yes, all three | "not an exact copy of a valid Onedata file id"; "as Onedata 25.0 writes it" (the older share term not added: no encoder source to verify against); the spaced branch says it |
| MAJOR: M-59 read a space-prefixed path inside the dataset (a subdirectory named like the space selected and held), and the reverse past a child directory named like its first segment | yes: four tests (a subdirectory dataset, the space by its id, another visible space, the reverse) | skipped in both cases; the hint says the path is outside the dataset's directory |
| MAJOR: `read_as` uncapped | yes | capped at 10, "... and N more" |
| MAJOR: `time_limit_s` published `default: null` with `type: integer` | yes | no default published (the tool is registered with `Tool.from_function` and its schema edited); a surface change, the hashes above |
| MAJOR: tests that passed on wrong behaviour, and untested branches | the gaps, yes | the tests named in the rows above, and: the spent pass's branches (a found hold reported impossible, files not reached in time, a hold gone or not confirmed), a cancelled call, the directory hint's branches (a path with a slash, an empty directory, a listing that kept too few directories, the deadline), the payload forms of a whole id, and the schema without a default |

The live tests were not run. The review read no `benchmark/` file, so the panel's readers and the surfaces are this record's own checks.

The verification of the review (2026-12-17, Gemini) found BLOCKING 1 and MAJORs 3 to 10 resolved, BLOCKING 2 and the tests not, and three new MAJORs in the memory patches (trimming a running call's files, the bound in `_clock_done`, folding double-counted on a join); all are answered by "The design of the counts" above.

## External review of batches 2 and 3 (2026-12-18)

Gemini 4 Neon XHigh, jailed, on both batches together against master `3dd609e` (`build-b3.sh`; the gate-only pass first, then the review): 5 BLOCKING and 9 MAJOR, verdict not ready. The coordinator's decisions: fix every finding, each test failing first; simplify the counts rather than patch them. Each finding was reproduced, by a test that failed before its fix or, for the counts and the field text, by reading the code; every one was confirmed.

| Finding | Fix | Commit |
|---|---|---|
| BLOCKING: the filter's 60 s budget checked between pages only (a page's 100 detail reads, and the file's lookup, unbounded) | every request, the lookup included, given only what is left of the budget; reads it cuts are not made, and their page is read again by the next call | `0787d4b` |
| BLOCKING: an empty page carrying a token ended a state's listing, then "No transfer …" | empty pages followed, at most 50 pages a call | `0787d4b` |
| BLOCKING: a `filePath` of "" or "/" matched every file as its directory; `fileId` compared in one case; `spaceId` ignored | a holding directory is an absolute path below the root; ids in either case; another space's transfer is not the file's | `0787d4b` |
| BLOCKING: a count's interval clipped to the last one's end lost the time before a shorter call (a later call then waited past the limit) | the union of the calls' intervals, each from when its call began | `0509b05` |
| BLOCKING: a lock wait, and a repeat call's resolving, bounded by the whole limit, not by what was left | the running call's start kept on the count, and a waiting call with a limit stops when the counts' time, the running call's and its own reach it; a repeat call for the same extent finds its count before resolving (`_extent_hint`) and resolves within what is left, or the grace once spent (the hint dropped after the second verification: a stated limit instead) | `0509b05` |
| MAJOR: a repeated page token read again to the bound, duplicating matches; a transfer in two states counted twice | a token given twice ends that state's listing, said; an id seen twice is read once | `0787d4b` |
| MAJOR: the page token unbound; the note naming every state; "copied the file" said of every directory transfer | the token carries a tag of the space and the file; the note names the states read; a directory's transfer "covers the files in it, and its type and transferStatus say what it did" (the description too) | `0787d4b` |
| MAJOR: "did not wait … already spent when it began" said after a lock wait; a busy answer blaming deadline_s when the operator's cap ran out | "your time limit was spent while this call waited for another call for these files to end", with no advice to call again; the cap named when it ran out | `0509b05` |
| MAJOR: the exact resolver's refusal said it found no space named a path's first part | that clause only where a first part was tried | `5deccaf` |
| MAJOR: a path with `..` read as its first part | a path given as `space_id` with `.` or `..` parts refused | `5deccaf` |
| MAJOR: the recursive listing looked its path up before checking attribute names | the names checked first | `603db02` |
| MAJOR: `add_file_qos_requirement`'s `expression` text still named `list_space_providers` | "check which providers support the space (its providers listing shows them)"; the test checks every field's text | `c9f18ba` |
| MAJOR: `smoke_evidence` matched an echoed value | the reading's end only | `f81d02d` |
| MAJOR: weak or missing tests | the time tests hold at 60 s (every request's end recorded on the fake clock); the QoS field texts checked; empty pages, a repeated token, two states, "" and "/" paths, `..`, out-of-order calls, a lock wait past the limit, a limit below `deadline_s`, a repeat call's resolving | the commits above |

Surfaces after the fixes: "Surfaces", recomputed once; the verification's fixes below change no surface.

**The verification (2026-12-18, the same reviewer; `build-b3v.sh`):** 11 of the 14 findings RESOLVED; 3 NOT RESOLVED and 3 new, all confirmed by a test that failed first and fixed:

| Finding | Fix | Commit |
|---|---|---|
| NOT RESOLVED: a repeat call after calls with no limit, or after a join, still resolved within its whole limit (no hint recorded; a hint left on the joined-away count) | every call records its extent's count; a join repoints the hints | `7664859` |
| NOT RESOLVED: "did not wait … when it began" said of a limit spent while the call resolved; the lock-wait exit said "spent while it waited" of a limit spent before it began | both decided by the count's time before the call began (`_Clock.time_before`); with no wait, the limit spent by the call's own resolving is said as its own time | `7664859`, and the advisor's reading after it below |
| NOT RESOLVED: no direct `extent_selects` test of one item | already one, in `test_readiness_scenarios.py` (`c348046`), a file the verification packet did not hold | none |
| New BLOCKING: an idle or dropped count's hint set a new count's time to 0 s, so it placed no hold and did not wait | a hint only from a live count not idle; it caps resolving only, and the time comes from the count taken | `7664859` |
| New MAJOR: a call that stopped waiting at its limit was never recorded, so a later call could wait past the limit | its interval and its call are recorded with the holding call's | `7664859` |
| New MAJOR: a page the budget could never finish was read again from its start by every call, and a cut page's matches could be listed by two answers | the page rule above, and 32 transfers a page | `bacb565` |
 Not verified by the review: `utils.py` (not in the packet), and the 33 attribute names, which this record checked against 25.0's own stored refusals ("Batch 3", 10). The verification by the same reviewer follows.

**The advisor's reading of those fixes (2026-12-18), before any further external review:** a spent repeat call could take two graces (resolving and its look each had one), so they now share one; the lock-wait exit said "spent while this call waited" of a call that never waited, the limit spent by its own resolving beside a running call, so that case now says how long the call took; and the hints sat outside the memory caps, so a hint's key is a digest of the extent and a dropped count takes its hints with it (repointed on a join first). Placing and waiting are never bounded by the hint's cap on resolving. These fixes and the verification's then had no external review: the second verification follows.

**The second verification (2026-12-18, the same reviewer, `build-b3v2.sh`), against the contracts written first:** (a) counts items 4, 9, 11, 13, 15, 16 and 19 and scan items 3 and 7 not held; (b) two gaps beyond the stated limits; (c) the hint and the separate list of calls that gave up more complex than the promise needs: `HINT: drop`. Each confirmed by a test that failed first and fixed, or settled in the contract:

| Finding | Fix |
|---|---|
| BLOCKING, item 4: a join did not hand on the joined count's waiters, so a ready answer could drop the count under a waiting call, which then started a new count at zero | a join adds the waiters to the new count and points the old to it (`merged_into`, `_root`); a waiter's count is its root; tested end to end through the wait loop (`4624990`, then the test after the advisor's reading) |
| MAJOR, items 9 and 11: a spent repeat call could take two graces (a join during resolving, or `deadline_s` at or below the grace) | the hint is dropped (the reviewer's (c), the coordinator's trade): resolving is bounded by the budget, a stated limit (item 12, 20(b)); the spent look has one grace (`4624990`) |
| MAJOR, item 13: the list of calls that gave up was unbounded | the list is gone: such a call's interval goes into the counts' intervals, bounded like any other (`4624990`) |
| MAJOR, items 15 and 16: a lock wait shorter than 0.5 s was taken for none (a false "spent by the time this call had found its files"); and a call with less than 1 s left after a lock wait used it | "waited" is now any sleep in the lock wait; using a last second is kept and the contract clarified (items 9, 15) (`4624990`) |
| MAJOR, gap (b)(1): a call that gave up was recorded on one count only, so a later call on another's files waited past the limit | recorded on every count it touched, whose last activity it then is, so none is forgotten as idle at once (`4624990`; the last-activity part after the advisor's reading) |
| MAJOR, gap (b)(2): files with no room in a count were left out silently; uncounted calls missing from the stated limits | the answer says that some files are not counted, the spent look's too; stated limit 20(f) (`4624990`) |
| MAJOR, scan items 3 and 7: an id listed twice on one page was read and listed twice | each id once (`e2f148d`) |
| (c): the per-count lock and the poll threshold | declined in part: the per-count lock and the `waiting` count stay (the lock is the one place mutual exclusion lives, and replacing it with a flag would move that logic into every caller); the poll threshold went with the "waited" fix |


## Records

**Batch 3:** the findings log's Decisions of M-76 to M-79, M-81 and M-82 read "Fixed (this branch, batch 3, design/22); `smoke-batch2-1` pending", with a "Fix (batch 3)" paragraph each; M-53 and M-61 have a "Changed (batch 3)" paragraph, and M-31 records SR1n's candidate as considered and not made. The catalogue's C-112 to C-115, C-117 and C-118 read the same, C-19 and C-57 name the neighbouring changes, and the counts are recounted (118 entries: 79 fixed since PPAM, 16 in the snapshot, 15 not changed, 7 open).

**Batch 2:** the findings log's Decisions of M-59, M-69, M-70, M-71, M-72 and M-74 read "Fixed (this PR); rd4-k8 / smoke-batch2-1 pending", and the agent-findings catalogue's C-97, C-105 to C-108 and C-110 the same; design/18 records the new surface and the decision of M-71 and M-72, design/17 and design/16 the stable tools' changes.
