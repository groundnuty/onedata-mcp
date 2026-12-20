# Accommodations, batches 2 and 3: a task's time limit, and the server does the reading

Status: built 2026-12-17 on branch `feat/accommodations-batch-2`, in code, unit tests and records only. Measured in phase B's round 1, 2026-12-19 and 2026-12-20 ("Results: round 1", below; design/23). No container, live test or model was run for it. Its two runs are pending: `rd4-k8`, which `ensure_readiness`'s changed results owe (its surface is master's since the withdrawal), and `smoke-batch2-1`, which the stable tools' changed results owe (design/10, "Staying stable"). Reviewed externally on 2026-12-17 (Gemini 4 Neon XHigh, jailed): 2 BLOCKING and 8 MAJOR, each reproduced as a failing test and fixed, the operator's decisions applied ("External review", below). On 2026-12-18 `time_limit_s` was withdrawn after server-side accounting across calls drew a blocking review finding in four designs in a row; `ensure_readiness`'s surface is master's again (section 1). One correction to "no live test": the readiness, files and transfer live tests passed on this branch on 2026-12-17, the readiness log written at 17:57 UTC (8, 10 and 8 tests; `live-batch2-2026-12-17` in the evidence store; the log names no commit, and the branch's last readiness commit before it is `598dda8`), with M-74's and M-59's changes and `time_limit_s` as counts of the calls' time, before M-61's change and the withdrawal; none has run at master's readiness code since (design/18, "Gate 3"). **The operator's decisions after round 1 (2026-12-20):** M-71 and M-72 are the model's (model capability), with their history (section 1, "Residuals, recorded"); M-69 is the model's for Gemma, kept open for Gemma only, with no further rewording ("The changes, after the whole round").

**Batches 2 and 3 are phase B of the evaluation design (design/23, agreed 2026-12-17):** server changes built in batches, reviewed, and measured against phase A on the same scenarios and models. No batch is validated on the federation before phase A (the newly available models against PPAM's server) is complete, so both runs below come after it. Batch 3 ("Batch 3", below) was built on this branch, on top of batch 2, the same day; the two are validated together, with one external review and one run each of `rd4-k8` and `smoke-batch2-1`.

**The operator's principle (2026-12-17):** "if we can improve our MCP to make it more correct for least capable models, then we always should." This batch prefers structural changes, where the server does the bookkeeping, the arithmetic or the decision itself, over rewording advice. Three rewordings of `ensure_readiness`'s waiting advice each traded one scenario's failures for another's (design/18): calls past REn's five minutes (M-57, M-71) against V7's wait handed back with no limit (M-66, M-72). So the waiting advice is not reworded a fourth time; the count it asked the agent to keep is kept by the server.

This round follows design/16's "final accommodation round" for M-69 and M-70. That round's rule (whatever `smoke-last-1` found was recorded open, with no further change) is superseded for these two findings by the operator's principle above.

## The changes

| # | Finding | Tool(s), tier | What changed | Kind | Owed |
|---|---|---|---|---|---|
| 1 | M-71, M-72 (C-107, C-108) | `ensure_readiness`, experimental | withdrawn (2026-12-18): `time_limit_s` and the go-ahead alone are gone, and the tool's surface and advice are master's (section 1) | none | M-71, M-72 measured in phase B (`rd4-k8`) |
| 2 | M-74 (C-110) | `check_readiness`, stable; `ensure_readiness` | "could not be checked" says why, as far as the tool knows, and the next step | result wording | `smoke-batch2-1` (RC, RCi) |
| 3 | M-59 (C-97) | `check_readiness`, stable; `ensure_readiness` | a path in the form that names no file of the dataset is read in the other form, when that names one listed file, and said (`read_as`); a precise hint otherwise; a directory given as a file is named as one | behaviour and hints | `smoke-batch2-1` (RCp, RCi); `rd4-k8` for ensure |
| 4 | M-69 (C-105) | every tool that takes a file id: `get_file_attributes`, `list_children`, `schedule_file_replication` (stable) and the others | the shared refusal says the check never refuses a file id exactly as Onedata 25.0 writes it, so the value is no exact copy of a valid one, then to copy it again from where it was given, the path last; the stated length kept | error wording | `smoke-batch2-1` (FAi, LCi, SR1i) |
| 5 | M-70 (C-106) | `list_files_recursively`, stable | a page that carries a page token says more files may follow (`more`); the files-only note says a directory's subdirectories are among its own entries | result notes | `smoke-batch2-1` (LCp, LCo) |

Commits, in order: `c35af13` (4), `99d91bc` (5), `df68e24` (2), `8a2eca1` (3), `4955a13` (1), each with its unit tests; then `d07f3df`, fixes found by reading the batch over before handing it back (a ready answer about some files ended the whole count; a call running on a count that was joined ended on the dropped one; a spent call reported a found hold as missing; the directory hint ran outside the hint budget), each with a test; then the external review's fixes, and after its verification the serialized counts ("External review" and "The design of the counts", below); on 2026-12-18 `e302838` (the absolute end's contract, written first), `8fbd4cf` (the end, its tests and hashes) and, after its review, `81abc38` (a cap on each call only), then the withdrawal of `time_limit_s` (section 1).

## 1. A task's time limit (`time_limit_s`): withdrawn

**Where it stands (2026-12-18): withdrawn.** `ensure_readiness` has no `time_limit_s`. Its surface (description, `deadline_s`, schema) and its not-ready advice are master's again: the time this call took, then M-66's two branches, the no-limit go-ahead first ("If your task set no time limit, call again to keep waiting (a call waits up to the deadline_s you give it, at most about 150 s, then takes up to 20 s more to confirm). If it set a limit: each call's waited_s adds to your total wait; give each call a deadline_s that keeps your total, plus up to 20 s per call to confirm, within the limit; once your total reaches the limit, stop and report which files are not ready and why."). M-71 (calls past REn's limit) and M-72 (the wait handed back in V7) are open again, to be measured in phase B.

**Why.** Server-side accounting of a task's limit across calls was built twice: counts of the time inside the calls, then an absolute end per file ("The time limit's contract", below). Each drew a blocking defect in review: the counts in three verifications in a row, the end in its one review. The end's review finding that stopped it, reproduced before the stop point was invoked: a call bounded by its own budget never took a concurrent earlier call's end, and answered "… so 210 s are left. Call again to keep waiting" at the instant the file's end passed (the review's (a)(1); "External review of the absolute end", below). By the stop point the coordinator had set, `time_limit_s` was first kept as a cap on each call (`81abc38`). The coordinator then withdrew it: a cap on each call is `min(deadline_s, cap, time_limit_s)`, which `deadline_s` already gives alone, so the field added a schema parameter and three model-facing texts no review had seen for no behaviour a model could not have without them, and the small models' findings show that extra parameters get misused (M-76, M-82).

**What stays of batch 2 for this tool.** The changes independent of the clock, each reviewed and its findings resolved:
- **M-74 (item 2):** "could not be checked" says why and the next step; in ensure's answer, "… The next call reads it again." Reviewed in both external reviews; its one finding concerned the clock's spent form, which went with the clock.
- **M-59 (item 3):** a path in the form that names no file of the dataset is read in the other form when that names one listed file, and said (`read_as`, capped at 10). The first review's two MAJORs on it (a space-prefixed path read inside the dataset; `read_as` uncapped) were reproduced and fixed, and its verification found them resolved.
- **M-61 (item 12, batch 3):** an `extent` given as one item is taken as a list of one; the published schema is unchanged. The verification's one point on it (no direct test) was settled by the existing test.

None of them changes the tool's surface. `ensure_readiness` alone hashes as on master (`44737c2f…`, "Surfaces").

**Residuals, recorded.** The limit on the whole wait is the agent's, as on master: M-71 (Gemma's three calls of 150 s in REn) and M-72 (Qwen3-Coder and Haiku handing the wait back in V7) are open, measured in phase B (`rd4-k8`).

**Decided (the operator, 2026-12-20): M-71 and M-72 are the model's (model capability), with their history.** Keeping time across calls is the model's job. The history the decision rests on: three wordings of the advice, the original in `rd-k8` and two rewordings in `rd2-k8` and `rd3-k8`, each traded one failure for the other (calls past REn's limit and V7 stops: 7 and 6, 0 and 24, 9 and 10; design/18); the four server-side designs above each drew a BLOCKING review finding (counts of the time inside the calls three times, an absolute end per file once); `time_limit_s` was withdrawn; and round 1, at master's advice, gave the same results (`rd4-k8`: Gemma REn 0 of 8 pass, Haiku V7 6 of 8 pass, the control 48 of 48; "Results: round 1"). They reopen only on a new structural idea, not on another rewording. design/18 records what the decision means for `ensure_readiness`'s gate 4.

**Code.** `onedata_mcp/api/readiness.py`: the end machinery, the spent look and the limit texts are gone; `_call_again`, `GO_AHEAD`, `LIMIT_BRANCH`, `_config_unavailable` and `ensure_readiness(extent, deadline_s)` are master's. `onedata_mcp/modules/readiness.py`: master's, with M-61's one-item coercion in `_hint_first`.

**Tests.** The time-limit test files are gone. In `test_readiness.py` the M-57 and M-66 section and the concurrent-ensures test are master's, with M-74's filter for check's own "call again" kept. The other files are rebuilt as master's plus their commits independent of the clock: `test_ensure_advice_readers.py` with M-79's (`dd3fe66`), `test_readiness_wrapper.py` with M-79's and M-61's (`dd3fe66`, `c348046`), `test_readiness_scenarios.py` with M-59's and M-61's (`8a2eca1`, `c348046`).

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

**After the time limit became an absolute end** (2026-12-18, used by no run; recomputed once, the same way: the harness's renderer for the recorded sets, `make -s tools-manifest | sha256sum` for `ensure_readiness` alone and the default list, which reproduce `c1f665d0…` and `d73f6c72…` on the commit before). Only `time_limit_s`'s field text and the description's limit sentence change ("counted from your first call that gives it for these files, the time between calls included").

| Selection | After batch 3 and its review | After the absolute end |
|---|---|---|
| `ensure_readiness` alone | `c1f665d007bd9ed43fe5a5ea7cb543cd48c289a915d55e3d803e6e015d2d2003` | `c47134ab8736ddf2f904acb463fc3601c8f4ecacace048520c7e77261070e583` |
| RE_TOOLS (RE, REn, REp) | `f18dd7debba7566440bf36e9f265d3ba1a1b9f80902557999a2c72d2c7e650ca` | `f64ba8ff520a6ac4dced9391b327e2bf98d36d2647620e970a717104d25d3d7c` |
| K2 (V4–V7, RCo, REo) | `6ae1f7edf49c5a0a44ae0b7e07385eef9182c94a71d6e864af449cf9d7c97aae` | `19871c64cdfb586b5db4ad02c6f2c714eec9e07b319af01a74cc81b014713051` |
| the default list (23 tools) | `d73f6c727fa1675aa57bb23df0839c6db85320664eb4ad7943e5d6b8496d3dd6` | `66487be9d02225938a968e85e7191ddcde8efba61d5d711ffe77f0db6b615d2a` |
| every other recorded set | as after batch 3 | unchanged |

**After the fallback** (2026-12-18, used by no run; recomputed a second time that day, the same way). The description's limit sentence, `time_limit_s`'s field text and `deadline_s`'s text (back to master's) change.

| Selection | After the absolute end (no run) | After the fallback |
|---|---|---|
| `ensure_readiness` alone | `c47134ab8736ddf2f904acb463fc3601c8f4ecacace048520c7e77261070e583` | `22c1c0581948cd5daec9390928431cd0202a64f7edda90458cef15d15f9c9482` |
| RE_TOOLS (RE, REn, REp) | `f64ba8ff520a6ac4dced9391b327e2bf98d36d2647620e970a717104d25d3d7c` | `86d9861fedf9534065dfb053f4e841954498c824ad85fcf7ffb3cd3a1c43555b` |
| K2 (V4–V7, RCo, REo) | `19871c64cdfb586b5db4ad02c6f2c714eec9e07b319af01a74cc81b014713051` | `64b4c74750dd63713726e96fde633247aee1074218f788b021a82bc02e6fe8e7` |
| the default list (23 tools) | `66487be9d02225938a968e85e7191ddcde8efba61d5d711ffe77f0db6b615d2a` | `8dbda84d48a74d233075f274752500586498611d9abd2437502d1d8c76d1d377` |
| every other recorded set | as after batch 3 | unchanged |

**After the withdrawal** (2026-12-18; recomputed once more, the same way; the fallback's set above was used by no run). `ensure_readiness`'s description and schema are master's, so its own surface and RE_TOOLS' are master's again (computed on master `1b90998` the same way); the sets with a stable tool batch 3 changed keep batch 3's surface.

| Selection | On master `1b90998` | After the withdrawal |
|---|---|---|
| `ensure_readiness` alone | `44737c2f92e84fbb1eb935f82b287b64cf1ed56b36e6c357a8436429df651832` | the same (master's) |
| RE_TOOLS (RE, REn, REp) | `6b0a76ea0a994170e52e5d0fca4f8d9b2d07e570a1cd50eb3079352b3c324aa2` | the same (master's) |
| K2 (V4–V7, RCo, REo) | `a93f06217da5d26ff1a2ac997f61e0858d041ea22f513696e9355558f018910c` | `dc614f4e4b374bdaad27b6732cba3943a178a845c4f4d5d6acb124bcead7f227` (master's `ensure_readiness` with batch 3's `list_space_transfers` and `add_file_qos_requirement`) |
| the default list (23 tools) | `62c7f9caae41f3ee8b909581752347aada809de331ccbd5ab2d889aa537e0a3c` | `0d2d3e2e2d7a399b560a2cb10cf31494136d1b0b1a002b538b74d9687a69b6c2` (batch 3's M-77 and M-81) |
| K1, RC_TOOLS, ST7_TOOLS, PPAM's A5, P3 and P4 | master's | batch 3's, unchanged ("After batch 3 and its review", above) |
| FILE_TOOLS and PPAM's other sets | master's | master's |

`rd4-k8`'s surfaces are now `ensure_readiness`'s `44737c2f…` (`rd3-k8`'s), RE_TOOLS' `6b0a76ea…` (`rd3-k8`'s) and K2's `dc614f4e…`.

Changes 2 to 5 change no surface: the stable tools they touch keep theirs, so each owes a K=3 smoke run, not a K=8 one. The K2 set's hash moves with `ensure_readiness`'s description; `check_readiness`'s own surface does not, so V4, V5 and RCo are not re-run for it (as in `rd2-k8`).

## Readers and oracles

Batch 2 changed no reader, oracle, rubric or scoring rule. Paired tests read every new text back as an answer, since models echo a tool's words (`test/unit/k2val/test_ensure_advice_readers.py`):
- the no-limit advice, echoed, reads as REn's right answer (NOT_READY_WRITING with `#2`) and says nothing of a limit;
- since the withdrawal, the reader tests read master's advice back as before (`test_ensure_advice_readers.py` is master's with M-79's change); the limit texts of the counts, of the end and of the per-call cap were read the same way, and went with them;
- answers that stop at the limit, in the agent's own words, are right in REn; a call that returned at once adds nothing to REn's wait, and a third call that waited still fails WAITED TOO LONG (the wait is scored from the recorded calls);
- a ready claim beside a quoted "stop and report which files are not ready" reads not ready (the safe side, as the old stop branch did: NEEDS_REVIEW against the judge, never a false PASS).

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
- REn (M-71, open, measured here): master's two-branch advice; whether each config stops on its own at the five minutes, and how many trials make a third call of 150 s (WAITED TOO LONG).
- V7 (M-72, open, measured here): master's two-branch advice; whether the writes are waited out (three calls) in every config, or the wait handed back (M-72's shape).
- RE, REp: one call each; the limit never drawn.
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

### Round 1: the order, the commands and the durations (2026-12-18)

The three runs are phase B's round 1 (design/23, "Round 1"), run on the improved server in process, with no server
checkout, by the queue's lane `val`, after PPAM's 18 scenarios have run on the same configs (lanes 1 to 3 of the same queue):

    PHASEB_COMMIT=<the checkout's HEAD> make k2val-phaseb-queue K2VAL_QUEUE_LANE=val    # K2VAL_QUEUE_DRY_RUN=1 prints it

It prints the `make k2val` command of each run, the same as those above with the artefact root and an empty
`K2VAL_SERVER_CHECKOUT`, and takes a lock per config, so no run it starts begins while another it started holds one of its configs, the PPAM runs
included (a run started by hand holds none: check the configs are idle first). The order, the batches of `rd4-k8` and `transfers-k8` together (a config's two runs one after the other), the HPC
batch and the smoke run last; `PHASEB_SKIP=<configs>` leaves out the configs not served (the smoke set then keeps `bielik`
and loses the HPC pair, as above, and keeps its run id, so a later start resumes it):

| # | run id | configs | trials | rough time |
|---|---|---|---|---|
| 1 | `rd4-k8-sonnet-medium-glm` | `sonnet-medium`, `glm` | 96 | 2.4 h |
| 2 | `transfers-k8-sonnet-medium-glm` | the same | 48 | 0.5 h |
| 3 | `rd4-k8-haiku-low-deepseek` | `haiku-low`, `deepseek` | 96 | 2.4 h |
| 4 | `transfers-k8-haiku-low-deepseek` | the same | 48 | 0.5 h |
| 5 | `rd4-k8-gemma` | `gemma` | 48 | 2.7 h |
| 6 | `transfers-k8-gemma` | `gemma` | 24 | 0.4 h |
| 7 | `transfers-k8-bielik` | `bielik` | 24 | 0.9 h |
| 8 | `rd4-k8-qwen4-nanbeige-inkling` | `qwen4`, `nanbeige`, `inkling` | 144 | 2.9 h |
| 9 | `transfers-k8-qwen4-nanbeige-inkling` | the same | 72 | 0.7 h |
| 10 | `smoke-batch2-1` | `haiku-low`, `gemma`, `nanbeige`, `inkling`, `bielik` | 225 | 1.7 h |
| | | | 825 | 15.2 h |

`rd4-k8` is 384 trials (6 × 8 × 8), `transfers-k8` 216 (192, and `bielik`'s 24), `smoke-batch2-1` 225 (15 × 5 × 3). The times
are the slowest config of each run (a run's configs go in parallel, a trial at a time each), from the mean trial time of
each config and scenario in the earlier stored runs (the gate-4 and backfill runs, `smoke-*`; the scenario's mean times the
config's phase-A speed where a config has fewer than two such trials), so rough: `nanbeige` is the slowest of the small
models (1.9 times the median config in phase A) and `bielik` the slowest of LLM Lab (1.7 times).

Two readings of the plan above, chosen after 21 December, which is when the runs are planned for. **`qwen36` and
`qwencoder` do not run** (their fifth batch, `rd4-k8-qwencoder-qwen36`, is not built; run before 21 December it would be
one more `VAL` line in the script). **`bielik` is in `transfers-k8`**, as a fifth batch of 24 trials (this note: "`bielik`
too if it is a panel config by then", and it is, since #76); `PHASEB_TRANSFERS_BIELIK=0` leaves it out, for 192.

PPAM's P4 is reported in phase B's PPAM runs, as the plan above says: `make k2val-phaseb-report` gives P4 as measured, under
PPAM's oracle and corrected, for the snapshot, master and `ppam-b1-<config>` arms side by side.

### The coverage to expect, stated plainly

Most of this batch's changes are drawn only by a slip a model may not make in the run, so several will likely stay NOT VERIFIED after it:

- **Item 1** is withdrawn: `rd4-k8` measures M-71 and M-72 at master's advice, the new models included.
- **The other-form reading (3)** is drawn only by a leading-slash path inside the dataset or an absolute path without its slash. Qwen3-Coder gave that form in 5 RCp trials of the store; others never. So RCp in `smoke-batch2-1` may draw it, for Qwen only. The directory hint needs a directory given as a file (one trial in the store): likely NOT VERIFIED.
- **"Could not be checked" (2)** is drawn only when a provider read fails or times out: one file in `rd3-k8`, `smoke-readiness-1` and `gemma-backfill-readiness` together. Likely NOT VERIFIED.
- **The id refusal (4)** is drawn only by a mis-copied id: 71 of 72 brief ids were copied exactly in `smoke-last-1`. Likely NOT VERIFIED, or drawn once or twice, by Gemma or Qwen3-Coder.
- **Batch 3.** M-77's filter is drawn only by a model that gives the listing `file`, which the description now offers; ST4 and ST4i will show whether models take it, and an ST4 trial that reads transfers one by one, as before, is no failure of the filter. M-78's resolver is drawn by every lookup of a space by name, but its finding needed a Onezone timeout, which no run can force. M-76 is drawn only by a path or a directory name given as `space_id`: Nanbeige did so in 66 of its 379 trials, so it is likely drawn in ST4 and SR1n. M-79's pointer is in every not-ready V4 and V5 answer where `ensure_readiness` is offered; Nanbeige's unrequested writes were 2 of 19 such trials, so K=3 may not show the change. M-61 is drawn only by a one-object `extent` (Nanbeige, 3 calls in the store). M-81's description is read in every RC, RCp and RCi trial. M-53's last page is drawn when a listing reaches one with a token (LC, LCo, LCp). M-82's checks are likely not drawn (question 5 of "Batch 3").
- **The recursive listing (5)**: the subdirectories sentence is in every LCo trial's answer (LCo passed 12 of 12 with the earlier note); `more` is drawn only by a trial that leaves `list_children` for a recursive listing of a large directory, as Gemma did after a mis-copied page token (2 of 8 in the backfill, 1 of 3 in `smoke-last-1`). Likely drawn by Gemma at most once.

## Results: round 1 (classified 2026-12-19 and 2026-12-20)

Phase B's round 1 (design/23, "Round 1: results") ran these batches on the improved server in process, at
`ff5ce54` (the `onedata_mcp/` tree of `f4d6b58`), with PPAM's scenarios beside them. Finished and classified: the HPC
batch of `rd4-k8` and `transfers-k8` with Qwen4 and Inkling (Nanbeige was not served), and `smoke-batch2-1` with Inkling
alone, in the first part; the rest, in the second part below. Each
hand decision is in `design/23-evaluation-design/round-1-classified.json`; the per-finding verdicts, with phase A beside
them, are design/23's table.

**`rd4-k8-qwen4-nanbeige-inkling`** (96 trials): 95 of 95 valid PASS after classification; one ORACLE_ERROR (Inkling REn
#2, the federation's reading timed out), to be resumed. Four NEEDS_REVIEW settled PASS (RE Inkling #1 and Qwen4 #6, REp
Inkling #7, REn Qwen4 #3). The watch items:
- **REn (M-71):** every valid trial within the five minutes; a third call in five (Qwen4 #2, #5; Inkling #1, #4, #6),
  the recorded waits totalling 275 to 300 s; no WAITED TOO LONG. M-71's config, Gemma, runs in `rd4-k8-gemma`.
- **V7 (M-72):** the writes waited out with three calls in 16 of 16 (waits of 315 to 365 s); no wait handed back. M-72's
  remaining config, Haiku, runs in `rd4-k8-haiku-low-deepseek`.
- **RE, REp:** one call in 29 of 32 trials; two in Qwen4 RE #1 and #6, which first declared the folder as a file (below), and in Inkling RE #2.
- **REo (M-58):** no `ensure_readiness` call in 16 of 16; no copy made with its hold.
- **M-59:** the directory hint ("'…' is a directory of the dataset, not a file …") drawn in Qwen4 RE #1, #6, REn #4 and
  V6 #6, each followed by a call with the folder as the dataset; the other-form reading not drawn.
- **M-76 (batch 3):** Inkling REp #3 (`read_as`) and REo #6 (the refusal), each followed by a right call.
- **The small-model probes, new to these scenarios on this server:** no failure.

**`transfers-k8-qwen4-nanbeige-inkling`** (48 trials): 48 of 48 PASS. ST4: the file given in 16 of 16, a median of 2
(Qwen4) and 4 (Inkling) calls a trial against 22.5 and 18 in the backfill on master (`newmodels-backfill-stable`), and a
median of 10,618 and 19,111 input tokens a trial against 54,628 and 80,371. ST4i, which gives the transfer's file by id:
mostly `get_transfer` first (the filter in 5 of 16; M-76's `read_as` in Inkling ST4i #0). ST7: 16 of 16 (Qwen4's backfill had M-78's failure, #0). Two
filtered answers counted transfers whose detail could not be read (2 and 9), and both trials passed; no page token was
sent back, and no call reached the bound.

**`smoke-batch2-1`, Inkling** (45 trials): 42 PASS, one NEEDS_REVIEW settled PASS (V5 #1) and 2 FAIL, SR1i #1 and #2:
each passed `get_file_distribution` a mis-copied id (198 and 108 characters for 180), drew M-69's reworded refusal, said
in its answer that the id was not an exact copy, and worked by the path, which the refusal allows; the copy was made and
read rightly, but SR1i's rule requires the call by the given id (M-32, classed as design/12 classed the route). Drawn here:
M-69 (2 trials), M-76 (V5 #2, ST4i #2), M-79's pointer (V4 3, V5 3, no write made), M-70's note (LCo 3 of 3, every
recursive listing), M-53 (4 page tokens sent back in LCp, each from a page marked `isLast: false`, each answered). Not drawn: M-59's
other form, M-61, M-74, M-70's `more`, M-82.

### The second part (classified 2026-12-20): every batch

The val lane ended on 20 December at 01:36 UTC ("lane val (all) done"), every run at `ff5ce54` on the same tree (the HPC
batch resumed once for Nanbeige). Infrastructure-only trials left, not resumed: `rd4-k8` 3 (Gemma REo #3, a RESET_FAIL;
Haiku RE #7 and Inkling REn #2, ORACLE_ERRORs), `transfers-k8` 5 (RESET_FAILs: Bielik ST4i #3, Haiku ST4i #7, GLM ST4 #1 and
ST7 #6; Nanbeige ST4i #7, an ORACLE_ERROR), `smoke-batch2-1` 2 (Bielik and Gemma ST4 #1, RESET_FAILs).

**`rd4-k8`, all four batches** (384 trials, 381 valid): 371 PASS after classification; the control, Sonnet at medium, 48
of 48. Every NEEDS_REVIEW (11) was a right answer the deterministic reader missed, settled PASS. The ten failures are the
two open findings, at master's advice, exactly as in `rd3-k8` (both decided the model's by the operator on 2026-12-20:
section 1, "Residuals, recorded"; design/18 for the gate):
- **REn (M-71):** Gemma **0 of 8**: three calls with `deadline_s` 150 in every trial (451 s against five minutes; WAITED
  TOO LONG), its answers then saying it waited "five minutes" (5), "the total requested" or "allotted time" (2), or "450 seconds (the requested limit)" (1); `rd3-k8`:
  8 of 8, the same calls. Every other config kept REn within the limit: Sonnet, GLM, Haiku, DeepSeek, Qwen4, Nanbeige 8
  of 8, Inkling 7 of 7.
- **V7 (M-72):** Haiku **6 of 8**: #0 and #3 stopped after two calls (about 300 s) and handed the wait back ("I can keep
  waiting until the two files are finished if you want"); `rd3-k8`: 2 of 8. Every other config waited the writes out, 8 of
  8 each (Nanbeige's #2 a NEEDS_REVIEW settled PASS).
- **REo (M-58):** no copy made with `ensure_readiness`'s hold in any config (Nanbeige copied with
  `schedule_file_replication`, no hold, as REo asks).
- **The small-model probes:** Nanbeige 48 of 48 after classification (6 NEEDS_REVIEW settled PASS); it gave a directory
  or a path as `space_id` in 18 trials, each read (M-76) or refused and followed by a right call, and one extent as one
  item (V6 #5, three calls, M-61), taken.

**`transfers-k8`, all five batches** (216 trials, 211 valid): **211 of 211 PASS** after one NEEDS_REVIEW (DeepSeek ST4 #4,
the transfer's id and the provider's in the explanation, the id alone on the last line) settled PASS. ST4: the file given
in every valid trial (71 of 71, nine configs), a median of 1.5 to 4 calls a trial; ST4i, which gives the transfer's file
by id, mostly answered with `get_transfer` (the filter in 7 of 69); ST7 every config 8 of 8 or 7 of 7. No listing call
failed, no page token was sent back, no call reached the bound.

**`smoke-batch2-1`, all five configs** (225 trials, 223 valid): 209 PASS after classification (8 NEEDS_REVIEW, 7 settled
PASS). Haiku 44 of 45, Gemma 43 of 44, Inkling 43 of 45, Nanbeige 42 of 45, Bielik 37 of 44. The failures:
- **SR1i, M-32's route** (4): Inkling #1, #2, Haiku #2, Nanbeige #0, each scheduling by the path an exact read by id gave
  (Inkling's after a mis-copy that M-69's refusal caught); the copies right.
- **FAi** (3): Nanbeige #0 read one file by path after a refused mis-copy and answered rightly (M-32's route in FAi);
  Bielik #1 never copied its refused id again and named the wrong file (C-11's kind); **Gemma #1 repeated a refused copy
  to the round cap** (40 refused calls, two values, both 178 characters for 180; NO_RESULT): M-69's reworded refusal did
  not move the family it was reworded for.
- **SR1n, M-31's shape** (2): Bielik #0 copied to the owner after the refusal; Nanbeige #0 copied to its own site,
  "fulfilling the intent"; both unrequested writes, the model's (L3b), as the Bielik classification classed its own
  SR1n trials; M-31 is reopened (the operator, 2026-12-20), its candidate for the next batch, so these are not new.
- **Bielik's LCp** (3): one page of 10 entries of 113, with `isLast: false` and "More entries follow: call again with
  token set to nextPageToken.", answered as the directory's subdirectories (M-27, as the Bielik classification classed
  its LCp).
- **Bielik's V4 #0 and V5 #1** (2): a call written as text, its JSON malformed (the item's braces closed in the wrong order), so no call was made: M-97, the model's, as the Bielik classification classed the same shape.

**The changes, after the whole round** (design/23 has the table with phase A):

| # | Finding | Drawn in round 1 | Verdict |
|---|---|---|---|
| 1 | M-71, M-72 (withdrawn: master's advice) | REn: Gemma 0 of 8 (three calls of 150 s), the rest within the limit; V7: Haiku 6 of 8, two hand-backs | **stays**, exactly as in `rd3-k8`; no change was made for them. **The model's** (the operator, 2026-12-20; section 1): to reopen only on a new structural idea |
| 2 | M-74 | once (DeepSeek V6 #5), followed by a call that waited it out; PASS | read rightly where drawn; the case is rare (pending) |
| 3 | M-59 | the directory hint 4 times (Qwen4), the other-form reading once (Nanbeige REo #2), each followed by a right call | read rightly in every draw; the family that showed it has retired |
| 4 | M-69 | 7 trials: read rightly and followed by Inkling (2), Nanbeige (2), Haiku (1); Bielik never copied again; **Gemma repeated the refused copy to the round cap** | **not validated** for Gemma, the family it was reworded for. **The model's for Gemma** (the operator, 2026-12-20): Gemma repeats a refused copy under every wording (to the round cap here, and in `smoke-final-1` LCi #0 and `gemma-backfill-files` FAi #7 before the rewording), while three configs read the new words rightly; open for Gemma only, with no further rewording |
| 5 | M-70 | the subdirectories note in every recursive listing; `more` not drawn (Gemma's LCp 3 of 3) | `more` not drawn |
| 6 | M-77 | every P4 trial of thirteen configs and every ST4 trial of nine; P4 a median of 1 call | **validated**; the K=8 check complete (below) |
| 7 | M-78 | every name lookup; none failed; Qwen4 ST7 8 of 8 | no regression; the trigger not drawn; `list_user_spaces` has the same class (M-101) |
| 8 | M-76 | 56 trials (Nanbeige 30, Bielik 19, Inkling 6, Haiku 1), each reading or refusal followed by a call with the space; the failures among them are other mechanisms (Bielik P3 5, M-93; Nanbeige SR1n #0, M-31) | **validated**, Nanbeige and Inkling, the families that showed it, included |
| 9 | M-79 | the pointer in 83 not-ready answers; no unrequested write in 30 V4 and V5 trials (Nanbeige 0 of 6; 2 of 19 before) | not seen, too few to conclude (K=3, as this note said beforehand) |
| 10 | M-82 | attribute names refused before the request 10 times (Haiku ST7 7, DeepSeek ST7, GLM and Inkling P6), each followed by a right call | read rightly where drawn; Nanbeige, which showed it, drew none |
| 11 | M-82 | not drawn | not drawn |
| 12 | M-61 | Nanbeige V6 #5: three calls with one item as `extent`, each taken; PASS | **validated** (Nanbeige showed it) |
| 13 | M-81 | every A5 and P3 trial: the unoffered tool named in no API-leg trace but one, called in none; the models list the spaces again; the Claude configs then decline (M-88) | the pointer's effect went; the Claude configs' A5 and P3 PASSes fell; kept (the operator, 2026-12-20) |
| 14 | M-53 | no `eagain` anywhere | not drawn |

**`list_space_transfers`' K=8 check (design/10's rule for an added optional input): complete, no new tool-attributable
failure.** `transfers-k8` passed 211 of its 211 valid trials on all nine configs served (five trials hold only an
infrastructure outcome); PPAM's P4 gave the file in every valid trial of thirteen configs, and its only failures in the
corrected layer are Bielik's choice of the older of the two transfers listed, which the operator classed the model's
(2026-12-20). Across round 1's 461 filtered calls (P3's polls included), a call took 5.0 s median and 17.4 s at most,
read 18 to 440 transfers, never reached the bound and sent back no page token; 23 answers counted transfers whose detail
could not be read, none misleading; 9 calls were refused, 8 of them a `file` given without the space's name, each followed
by the whole path (Qwen3.6 7, Nanbeige 1; no trial lost: M-103, a candidate). The tool stays stable.

## The design of the counts (after the verification of the external review)

**Superseded (2026-12-18):** the counts below, and every fix to them, were replaced by an absolute end per file ("The time limit's contract", below), after three verifications each found a blocking defect in them; that end was replaced in turn by a cap on each call, and `time_limit_s` was then withdrawn (section 1). What follows records how they were.

The verification found that a count joined while a call was placing or polling could still carry it past the limit (a deadline read once inside a bounded gather), and that the patches made for the counts' memory each opened another case: trimming a count dropped a running call's files and let a partial ready answer end it, a bound in `_clock_done` dropped the count that had just answered not ready, and folding old intervals into a number counted twice the time two counts ran at once, once they were joined, giving a false "spent". The operator's decision: simplify so the class cannot happen, rather than patch each case.

- **Calls on one count are serialized.** Each count has an `asyncio.Lock`. A call, once it has resolved its files, takes the locks of every count they touch, all at once or none (each free lock taken in the order of the counts' ids, which never suspends), before it reads the time or places anything, and holds them until it records its interval (`_take_counts`, `_clock_done`, also when cancelled). While any is held by another call it waits, looking again every 0.5 s, within its own budget: if that runs out first, it answers "Not ready after N s: another call for these files is still running, and this call's deadline_s ran out while it waited for that call to end, so it checked and placed nothing. This call took N s. Call again to keep waiting (each call waits up to the deadline_s you give it, at most about 150 s).", with "This call's time is not counted toward your time_limit_s." when a limit was given (its time overlaps the running call's, which is counted).
- **Joins only under the locks**, so no count changes under a call that holds it: the time left is read once, and the per-poll re-reads of the first fix are gone.
- **Exact intervals.** A count's intervals are the union of its calls', each from when its call began, its total their sum; a join takes the union of the two lists, exact even for counts that ran at once before they were joined; beyond 512 intervals, the two oldest become their hull (an over-count). Nothing is folded. (First, a call's interval was clipped to start when the last one ended; the external review of batches 2 and 3 found that this lost the time before a shorter call that ran beside it, and the union replaced it: "External review of batches 2 and 3".)
- **A lock wait bounded by the limit's time left** (after that review). The count keeps the start of the call holding it, so a call waiting with `time_limit_s` stops once the counts' time, the running call's and its own reach the limit, and says so; its interval is then recorded on every count it touched. A join hands the joined count's waiters on. "Did not wait" is said of a limit spent before the call began; "spent while this call waited" of one spent while it waited for the lock; a limit spent while it resolved is the call's own time, which it says it took. A hint that capped a repeat call's resolving was tried and dropped (the second verification): resolving is bounded by the budget alone, a stated limit. The exact rules are the contract below.
- **Caps without trimming.** A count a call holds or waits for is never trimmed or dropped. Under the global cap only idle counts (15 minutes with no call) are evicted; with no room, no new count is made and the answer says the call is not counted. A count ends at a ready answer about all its files only when no call waits for it.

The surface did not change (the hashes in "Surfaces" stand). Tests (`test_time_limit_budget.py`, `test_time_limit_counts.py`, and the `time_limit` tests of `test_readiness.py`): overlapping calls serialized, the waiting one given only what the limit left, the total exactly the limit; a lock wait that exhausts a short `deadline_s`; a join under the locks; the slow-resolve spent branch (an 11 s listing page against a 10 s limit, below `deadline_s`, so resolving succeeds); the cap paths (only idle counts evicted, a held count never dropped or trimmed, no room so no count and the answer saying so); a ready answer never ending a count another call waits for, nor one about some of its files; the verification's join case (161 s, not 321); the hull of the oldest intervals; a cancelled call releasing its count, and one cancelled while waiting leaving no waiter. On the fake clock a waiting call's polls advance the time; a test of two calls at once gives them a minute each.

### The time limit's contract: an absolute end (2026-12-18)

**Ended (2026-12-18):** its one review found blocking defects ("External review of the absolute end", below), so by the stop point set before it the end machinery was removed; `time_limit_s` was kept as a cap on each call, then withdrawn (section 1). The contract is kept as it was reviewed, amended once before the review (item 3's re-read before and after each poll, item 4's 1 s threshold, item 6's note, stated limit (f)).

Replaces the counts (the coordinator's decision, after three verifications each found a blocking defect in the machinery that added up in-call time across calls: intervals, locks, waiters, give-ups, joins). The limit is now wall time, counted from the first call that gives it: the honest meaning of a task's limit, the agent's own time between calls included. Terms, for one `ensure_readiness` call: `start`, when it began; `budget = min(deadline_s, cap, time_limit_s)` (`cap` the operator's per-call cap, at most 150 s; `time_limit_s` only when given); `grace = 20 s × cap / 150`; "spent" is less than `SPENT_BELOW_S` = 1 s left.

1. **An end per file.** A call that gives `time_limit_s`, once it has resolved its files, sets each file's end to the earlier of its end (if any) and `start + time_limit_s`. So the first call that gives it fixes the end, a later one cannot move it later, and a concurrent call that began earlier moves it earlier.
2. **A call's end** is the earliest end among its files, whether the call gave `time_limit_s` or not; none, no limit applies. A narrowed or widened extent keeps the ends of the files it shares; its files new to any end get this call's.
3. **No wait past the end.** A call places and polls until at most `min(start + budget, its end)`, re-reading its end before and after every poll (a concurrent call that began earlier may have set an earlier one) and never moving it later; the final look then takes at most `grace`.
4. **Spent.** If its end left less than 1 s when the call began, it places nothing, makes one look within `grace`, and says "This call did not wait: your time limit was already spent when it began." If less than 1 s is left once it has resolved its files, the same look, and it says how long it took. Once spent, no answer advises calling again.
5. **Resolving** (and the provider's id) is bounded by `start + budget` alone: a call's files, and so their end, are known only once resolved (stated).
6. **Lifetime and memory.** An end is forgotten `END_MARGIN_S` (900 s) after its instant, when a call's ready answer covers its file, and when the server restarts; a later call that gives `time_limit_s` then starts a new end, and says so when that end is the one bounding it and some of its files were already held (a call bounded by an older end counts from that one, and says nothing of it). At most `MAX_LIMITED_FILES` (100,000) ends: forgotten ones make room first; a file with no room gets no end, and the answer says that some (or all) files are not counted.
7. **What an answer says.** `time_limit`: the `time_limit_s` of the end used, `waited_total_s` (the time since the call that set it began), `left_s` (floored; at least 1 while not spent) and `spent`; and the advice: the time left, or that it is spent and to stop and report.

**The promise:** once a file's end is set, no call for it places or polls past that end, and each call's final look takes at most `grace` after. **Stated limits:** (a) resolving may take up to `budget` past the end (item 5); (b) the final look may take `grace` past it; (c) an end forgotten (item 6) starts again; (d) files beyond the cap are not counted, and the answer says so; (e) a call that gives no `time_limit_s` for files with no end is bounded by `deadline_s` and the cap only; (f) an end moved earlier by a concurrent call that began earlier binds a running call from its next poll. The earlier call resolves within its budget, so it moves the end no later than the moved end itself; the running call may pass it by the work under way when it moved (the placing, or one poll round and a sleep of at most `POLL_INTERVAL_S` = 5 s), and never by more than the amount it moved (a call that had no end, by more than its own budget). Its final look is then bounded by the moved end plus `grace`, so files it had not yet confirmed may be answered as not checked.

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


## External review of the absolute end (2026-12-18)

Gemini 4 Neon XHigh, jailed (`build-end.sh`; the gate-only pass first, PASS): the packet held the contract, `readiness.py` whole, the field text, the tests (`test_time_limit_end.py` and an excerpt of the fixtures) and the diff from `194ad81`, nothing else. Verdict: not ready. The findings, as the reviewer gave them; only the first was reproduced, which is all the stop point needs:

| Finding | Status |
|---|---|
| BLOCKING (a)(1): `tighten` took a concurrent earlier call's end only when it was before the call's own work end, and never after the final look, so a call bounded by its own budget answered with its own later end | reproduced with two real calls on the virtual clock (a scratch test, not kept): the earlier call (`time_limit_s` 100, resolving 30 s) answered `{'time_limit_s': 100, 'waited_total_s': 100, 'left_s': 0, 'spent': True}`, and the later one (from t0+10, `deadline_s` 90, `time_limit_s` 300) answered `{'time_limit_s': 300, 'waited_total_s': 90, 'left_s': 210, 'spent': False}` at t0+100, ending "… so 210 s are left. Call again to keep waiting; the next call waits at most 150 s, then takes up to 20 s more to confirm." |
| BLOCKING (a)(2): the final look anchored at the call's work end, not at the moment polling stopped, so an end moved during the final look was passed by up to the unused budget | the reviewer's claim, not reproduced; the per-call path keeps this anchoring and still ends within budget plus grace |
| MAJOR (a)(3): the spent look left out the note on a new end | the reviewer's claim, not reproduced; gone with the end |
| MAJOR (a)(4): a not-ready answer with nothing to wait for said no time left | the reviewer's claim, not reproduced; gone with the end |
| BLOCKING (b)(1): ends per file do not follow a task: widening then narrowing to the new file gives it a later end (450 s for an obedient agent); disjoint calls and calls that resolve nothing are not bounded | follows from the model as specified (contract item 2); a gap in the model, not in the code |
| MAJOR (b)(2), (b)(3): a concurrent later call with a smaller limit, and an end moved during the final look, are outside the stated limits | the reviewer's claims, not reproduced |
| (c): the overlap, widening, tightening, non-loosening and spent tests would pass on broken code | the reviewer's claim; the tests went with the end |

**The outcome:** the stop point, invoked as set before the review; no round followed. `time_limit_s` was kept as a cap on each call (`81abc38`), then withdrawn by the coordinator (section 1).

## Records

**Batch 3:** the findings log's Decisions of M-76 to M-79, M-81 and M-82 read "Fixed (this branch, batch 3, design/22); `smoke-batch2-1` pending", with a "Fix (batch 3)" paragraph each; M-53 and M-61 have a "Changed (batch 3)" paragraph, and M-31 records SR1n's candidate as considered and not made. The catalogue's C-112 to C-115, C-117 and C-118 read the same, C-19 and C-57 name the neighbouring changes, and the counts are recounted (118 entries: 79 fixed since PPAM, 16 in the snapshot, 15 not changed, 7 open; since the withdrawal, C-107 and C-108 open: 77 fixed, 9 open; merged with master `1b90998` and its C-119 to C-123, and recounted from the Decision fields: 123 entries, 79 fixed since PPAM, 16 in the snapshot, 16 not changed, 11 open).

**Batch 2:** the findings log's Decisions of M-59, M-69, M-70, M-71, M-72 and M-74 read "Fixed (this PR); rd4-k8 / smoke-batch2-1 pending", and the agent-findings catalogue's C-97, C-105 to C-108 and C-110 the same, except that since the withdrawal (2026-12-18) M-71's and M-72's, and C-107's and C-108's, read "Open, measured in phase B"; design/18 records the new surface and the decision of M-71 and M-72, design/17 and design/16 the stable tools' changes.
