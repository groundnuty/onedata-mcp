# Accommodations, batch 2: the server keeps the clock

Status: built 2026-12-17 on branch `feat/accommodations-batch-2`, in code, unit tests and records only. No container, live test or model was run for it. Its two runs are pending: `rd4-k8`, which `ensure_readiness`'s new surface owes, and `smoke-batch2-1`, which the stable tools' changed results owe (design/10, "Staying stable"). No external review has been made of this batch yet.

**The operator's principle (2026-12-17):** "if we can improve our MCP to make it more correct for least capable models, then we always should." This batch prefers structural changes, where the server does the bookkeeping, the arithmetic or the decision itself, over rewording advice. Three rewordings of `ensure_readiness`'s waiting advice each traded one scenario's failures for another's (design/18): calls past REn's five minutes (M-57, M-71) against V7's wait handed back with no limit (M-66, M-72). So the waiting advice is not reworded a fourth time; the count it asked the agent to keep is kept by the server.

This round follows design/16's "final accommodation round" for M-69 and M-70. That round's rule (whatever `smoke-last-1` found was recorded open, with no further change) is superseded for these two findings by the operator's principle above.

## The changes

| # | Finding | Tool(s), tier | What changed | Kind | Owed |
|---|---|---|---|---|---|
| 1 | M-71, M-72 (C-107, C-108) | `ensure_readiness`, experimental | an optional `time_limit_s`: the server counts the calls for the same files, lets no call wait past the limit, and says when it is spent; with no limit, the advice is the go-ahead alone | surface (description and schema) and result | `rd4-k8` |
| 2 | M-74 (C-110) | `check_readiness`, stable; `ensure_readiness` | "could not be checked" says why, as far as the tool knows, and the next step | result wording | `smoke-batch2-1` (RC, RCi) |
| 3 | M-59 (C-97) | `check_readiness`, stable; `ensure_readiness` | a path in the form that names no file of the dataset is read in the other form, when that names one listed file, and said (`read_as`); a precise hint otherwise; a directory given as a file is named as one | behaviour and hints | `smoke-batch2-1` (RCp, RCi); `rd4-k8` for ensure |
| 4 | M-69 (C-105) | every tool that takes a file id: `get_file_attributes`, `list_children`, `schedule_file_replication` (stable) and the others | the shared refusal says the check never refuses a file id exactly as Onedata wrote it, then to copy it again from where it was given, the path last; the stated length kept | error wording | `smoke-batch2-1` (FAi, LCi, SR1i) |
| 5 | M-70 (C-106) | `list_files_recursively`, stable | a page that carries a page token says more files may follow (`more`); the files-only note says a directory's subdirectories are among its own entries | result notes | `smoke-batch2-1` (LCp, LCo) |

Commits, in order: `c35af13` (4), `99d91bc` (5), `df68e24` (2), `8a2eca1` (3), `4955a13` (1), each with its unit tests; then `d07f3df`, fixes found by reading the batch over before handing it back (a ready answer about some files ended the whole count; a call running on a count that was joined ended on the dropped one; a spent call reported a found hold as missing; the directory hint ran outside the hint budget), each with a test.

## 1. `ensure_readiness` keeps the clock (`time_limit_s`)

**What a model sees.** `time_limit_s` is optional, an integer of 1 to 86,400, published as a plain integer (no `anyOf` with null; its `default` stays null, as every optional field's here, and null means left out). Its text: "Only if your task sets a time limit on the whole wait: that limit in seconds (five minutes is 300), the same on every call. The tool counts the time of all calls for the same files against it, lets no call wait past it, and says when it is spent. Leave it out when the task sets no limit". `deadline_s` keeps its text, with "; for a total, give time_limit_s" at its end.

The description's end, before: "If it is not ready because data are being written or in transfer, it says how long this call took (waited_s). If your task set no time limit, call again to keep waiting. If it set a limit: each call's waited_s adds to your total wait; give each call a deadline_s that keeps your total, plus up to 20 s per call to confirm, within the limit; once your total reaches the limit, stop and report which files are not ready and why."

Now: "If it is not ready because data are being written or in transfer, call again to keep waiting, until it is ready. If your task sets a time limit on the wait, pass it as time_limit_s, the same on every call: the tool adds up the time of every call for the same files, lets no call wait past the limit, and says when it is spent; then stop and report which files are not ready and why."

**The answers.** REn's three calls of Gemma (`deadline_s` 150, `time_limit_s` 300), as the unit test runs them on the fake clock:

- first call, 150 s: "Not ready after 150 s: 2 files are still being written at their owner. This call took 150 s. Your time limit: the calls for these files have taken 150 s of your 300 s (1 call), so 150 s are left. Call again to keep waiting; the next call waits at most 150 s, then takes up to 20 s more to confirm."
- second call, the 150 s left: "… This call took 150 s. Your time limit is spent: the calls for these files have taken 300 s in all (2 calls), and your time_limit_s is 300 s. Stop and report which files are not ready and why."
- a third call, made anyway: it waits nothing and places nothing: "Not ready after 0 s: 2 files are still being written at their owner. This call did not wait: your time limit was already spent when it began. Your time limit is spent: the calls for these files have taken 300 s in all (3 calls), and your time_limit_s is 300 s. Stop and report which files are not ready and why."

Each such answer also has `time_limit`: `{time_limit_s, waited_total_s, calls, left_s, spent}` (and `note`, below). The model does no arithmetic: the total, the time left and how long the next call may wait are the server's. The numbers said add up: while time is left, `waited_total_s` plus `left_s` is the limit; once it is spent, the total said is never below it.

With no `time_limit_s` (V7's brief sets none), the advice has no stop branch: "… This call took 150 s. Call again to keep waiting (each call waits up to the deadline_s you give it, at most about 150 s, then takes up to 20 s more to confirm)." No limit, total, "stop" or "report" is said, and every call waits its whole `deadline_s`.

**What "the same files" means.** A count belongs to a set of files, by their ids: the files a call's extent resolves to, however it names them (names, paths, a date range, a space by name or id). The count is kept by the server's process, not by the model.

- A call whose files share any file with a count joins it. Two counts that one call touches become one, with the earliest start and both counts' calls and times; a call still running on a count so joined ends on the joined one (so no call is left running on a count no longer in use). So a call narrowed to the two files still being written, or one that widens the extent, keeps the task's count; a narrowed extent never restarts the clock, which is the obvious way M-71 would come back.
- A call whose files share none with any count starts a new one. Two datasets of one task, each called on its own, are two counts (a residual, below).
- Every call that resolves a file is counted, with or without `time_limit_s`; only a call given `time_limit_s` is bounded by it. An agent that gives the limit on a later call stops at the limit of the whole wait.
- A call that resolves no file is counted toward nothing, and its answer has no `time_limit`. Nor does the configuration-unavailable answer, which resolved nothing; with a limit given it says "No file was resolved, so this call's time is not counted toward your time_limit_s."

**What is counted.** The total is the time of the calls, from each call's start to its end, its confirmation included, with overlapping calls counted once: the union of the calls' intervals, as REn's scorer reads a wait (design/18). The time between calls, the model's own turns, is not counted. A call still running counts up to now, so a call that begins beside a running one waits only what is left.

**How long a call waits.** At most the least of its `deadline_s`, the cap (150 s, or what the operator set) and what is left of the limit when it has resolved its files; then it confirms within the grace (20 s) as before. Each confirmation counts toward the total, so the next call waits less. The whole is therefore at most the limit plus one confirmation, which is REn's rule (300 s and 20 s once). A limit is spent when less than 1 s of it is left (`deadline_s` is at least 1).

**A call made once the limit is spent** does not wait and places no new hold. It reads the files once, and their holds, within the grace, as a call confirms (`_spent_pass`), so that its answer says how things stand now: a ready answer if the data are ready by then, else the reasons. The holds read are those this server placed and, on a file it holds no rule for, a hold exactly like its own already there (M-45: read and listed apart, never placed). A file with neither is reported not held: "For N files, no hold was found, and none is placed: your time limit is spent." That read is the only time such a call adds to the total: about as long as one call's confirmation (with no request delay on the fake clock, 0 s).

**When a count ends.**
- At a ready answer about every file of the count: the task's wait is over, and a later task on the same files starts afresh. A ready answer about some of them, the others not yet ready, leaves the count to go on, so a call narrowed afterwards to the others does not start a new one.
- After 15 minutes with no call for its files (`CLOCK_IDLE_S`). A count with a call running is never forgotten.
- When the server restarts: the counts live in its process only.
- The counts keep at most 100,000 file ids (`MAX_CLOCK_FILES`); past that, the counts used least recently go first.

**A restart, when it can be told.** A call that starts a new count, on files that were already held when it began (by a hold this process remembers, or, after a restart, by one exactly like its own that it finds, M-45), says so in `time_limit.note`: "No earlier call for these files is counted, though some of them were already held when this call began: a count ends at a ready answer, after 15 minutes with no call for the files, and when this server restarts, so earlier calls of your task, if any, are not in waited_total_s." A held file is the only trace an earlier call leaves; a hold found may be someone else's, so the note says "if any". When no file was held, nothing can tell that an earlier call was made, and nothing is said.

**Residuals, recorded.**
- A limit invented where the task sets none (M-66's mechanism: a model with no limit took its own first `deadline_s` for one) now stops the agent at it. In V7 a `time_limit_s` of 300 would end the wait before the writes end (360 s). The field text says "Only if your task sets a time limit" and "Leave it out when the task sets no limit"; whether that holds is a watch item of `rd4-k8`.
- Two datasets of one task, called separately, are two counts, each up to the limit.
- Two tasks on overlapping files within 15 minutes share a count: the second may be told at once that its limit is spent. The answer says what was counted (the total and the calls), so the case can be seen.
- A model that keeps calling once the limit is spent adds one read per call to the total.
- A model that passes the time it has left as `time_limit_s` (arithmetic of its own) is stopped earlier than its task allows: the safe side.

**Code.** `onedata_mcp/api/readiness.py`: `_Clock`, `_clock_for` (registration, joining, forgetting, the bound), `_clock_done`, `_Limit`, `_next_step`, `_spent_pass`, and `ensure_readiness(extent, deadline_s, time_limit_s=None)`; `reset_state` forgets the counts. `onedata_mcp/modules/readiness.py`: the description, the field and its schema. README, the readiness paragraph.

**Tests** (`test/unit/api/test_readiness.py`, the `time_limit` tests, on the fake clock):
- three calls of 150 s with `time_limit_s` 300 stop at 300 s: the first says 150 s are left, the second that the limit is spent (with the total and the calls), the third returns at once, places nothing and answers from one read;
- with no limit, three calls of 150 s each wait their whole time, and no answer speaks of a limit, a total, stopping or reporting;
- a call without the limit is counted toward a later call's;
- the same files named three ways continue one count; a call narrowed to the two not ready continues it and is spent; files that share none start their own;
- two counts a call joins become one, bounded as one;
- the least of `deadline_s`, the cap (an operator's lower one) and the time left, five cases;
- slow confirmations: the whole stays within the limit and one confirmation, and a later call only reads;
- overlapping calls counted once, and a call begun beside a running one waits only what is left;
- a spent call that finds the data ready answers ready;
- a ready answer about every file ends the count, and one about some of them does not (the three-call sequence: all five, the three ready, the two being written); an idle count is forgotten and the note says so; a restart (the state forgotten, the holds found) gives the note;
- calls running while their counts are joined (`asyncio.gather`) end on the joined count, which keeps no running call afterwards and can go idle;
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

The answer says how each such path was read (`read_as`): "file '/logs-a/x.dat' in 'omcp-x': no file of the dataset has that absolute path (an absolute path starts with the space's name), so it was read as a path inside the dataset: '/omcp-x/logs-a/x.dat'." In `ensure_readiness` a hold is placed on that one file, as for any file selected.

A leading-slash path in neither form gets a precise hint: "… not found: give the exact file name, or its absolute path. An absolute path starts with the space's name, as in '/omcp-x/…'; read as a path inside the dataset, 'logs-a/x.dat', it is not there either.", then M-67's nearest entry of that reading, or, for a single name, the dataset's one file of that name. A directory given as a file (M-59's RCi #6) is named, never taken: "'logs-a' is a directory of the dataset, not a file: to select the files in it, give it as the dataset, '/omcp-x/logs-a', or name the files in it." (in the caller's own space form; for a bare name only when one directory has it and the listing gave every directory). Both hints share M-67's budget, at most ten in one call, and the directories' names are indexed once per listing (the bound of M-67's review, 2.2).

Scoring reads each call's own record, not the extent, so no stored outcome can change; the extent reader `readiness_oracles.extent_selects` (tests and reports) reads RCp's form as the tool does (a test).

## 4. The shared file-id refusal (M-69)

Both models that drew the stated length (Qwen3-Coder under the earlier words, Gemma under the length) put the fault in the id they were given, and turned "or give the path" into a request to the user. Every branch now says what the refusal means about that id, then the copy again first, and the path last, only for a caller that knows it. The length stays.

- The length branch, before: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed, so it is not the id you were given. Copy that id again exactly, character by character, or give the path, /<space_name>/<path>." Now: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed. This check never refuses a file id exactly as Onedata wrote it, so this value is not an exact copy of the file id you were given. Copy that file id again from where it was given, character by character. If you know the file's path, you may give it instead: /<space_name>/<path>."
- The general branch (a value whose header gives no length, a name): "'…' is not a valid Onedata file id. This check never refuses a file id exactly as Onedata wrote it, so this value is not an exact copy of one: a character may be missing, extra or changed in it. Copy that file id again from where it was given, character by character. If you know the file's path, you may give it instead: /<space_name>/<path>."
- The spaced branch: "… remove the spaces: an Onedata file id has none. If it is still refused, copy that file id again from where it was given, character by character. If you know the file's path, you may give it instead: /<space_name>/<path>."

"Never refuses a file id exactly as Onedata wrote it" is true by construction: the check follows Onedata's encoder (`_file_id_parts`), and every id 25.0 returned in the validation runs passes it (`test_file_ids.py`). It says "file id": a space's or a transfer's id, which Onedata also wrote, is refused here. "From where it was given" names no one source (design/12, decision 9). The live test's pinned text is updated; it was not run.

## 5. The recursive listing (M-70)

- The files-only note, on every page, gains: "A directory's subdirectories are among its own entries, which a listing of that directory's entries shows." It names no tool (`list_children` may not be offered).
- A page that carries a `nextPageToken` and is not marked the last gains `more`: "More files may follow: this page ends with a nextPageToken. Call again with token set to nextPageToken for the next page; the listing ends at a page without one." Gemma's LCp page carried one. 25.0 ends the recursive listing with a null token (measured live, `readiness._list_dataset`); whether a full last page may still carry one is not known here, so the note says "may" and gives the rule the listing ends by.

Result notes only: `list_files_recursively`'s surface is unchanged (`795b8d63…`).

## Surfaces

Recomputed with `make -s tools-manifest | sha256sum` (`ONEDATA_MCP_TOOLS` set to the selection) on this branch merged with master `c5a47c4`, and recorded in `benchmark/k2val/surfaces.py`; the in-process test checks every set there.

| Selection | At `rd3-k8` | Now |
|---|---|---|
| `ensure_readiness` alone | `44737c2f92e84fbb1eb935f82b287b64cf1ed56b36e6c357a8436429df651832` | `a452ac19213691b1664d6b0669e27c179403f8879e79e86e1e922668eda952b5` |
| the panel's K2 set (V4–V7, RCo, REo) | `a93f06217da5d26ff1a2ac997f61e0858d041ea22f513696e9355558f018910c` | `386f05c5ebb8c02e947c099274642d2bb90e3094a274ccba55af138d55a0d797` |
| `RE_TOOLS` (RE, REn, REp) | `6b0a76ea0a994170e52e5d0fca4f8d9b2d07e570a1cd50eb3079352b3c324aa2` | `f61d323ee19ebdbbb391e545e81868a9f57e1637c9907740fbb0397fc834c2f1` |
| the default list (23 tools) | `62c7f9caae41f3ee8b909581752347aada809de331ccbd5ab2d889aa537e0a3c` | `f4ee27d959ac5f15e1485fe2d0651cd379abb50ef12ed4a2ff5f1af02cb803f4` |
| `check_readiness` alone, RC_TOOLS, K1, FILE_TOOLS, ST7_TOOLS, `list_files_recursively` alone, PPAM's sets (design/21) | `ec057f4d…`, `99f5acb5…`, `a8c35f7a…`, `c030429d…`, `76995017…`, `795b8d63…` | unchanged |

Changes 2 to 5 change no surface: the stable tools they touch keep theirs, so each owes a K=3 smoke run, not a K=8 one. The K2 set's hash moves with `ensure_readiness`'s description; `check_readiness`'s own surface does not, so V4, V5 and RCo are not re-run for it (as in `rd2-k8`).

## Readers and oracles

No reader, oracle, rubric or scoring rule changed. Paired tests read every new text back as an answer, since models echo a tool's words (`test/unit/k2val/test_ensure_advice_readers.py`):
- the no-limit advice, echoed, reads as REn's right answer (NOT_READY_WRITING with `#2`) and says nothing of a limit;
- the limit texts (time left, spent, did not wait), echoed in REn's and V7's shapes, read as their reasons alone do: NOT_READY_WRITING with `#2` (a right REn answer) under the check vocabulary, SAYS_NOT_READY under V7's reader, never a whole copy under REo's; the times and "N calls" are no count of files;
- answers that stop when the limit is spent, in the tool's words, are right in REn; a spent call that returned at once adds nothing to REn's wait, and a third call that waited still fails WAITED TOO LONG (the wait is scored from the recorded calls);
- a ready claim beside a quoted "Stop and report which files are not ready" reads not ready (the safe side, as the old stop branch did: NEEDS_REVIEW against the judge, never a false PASS).

The scenario tests (`test_readiness_scenarios.py`) run RE, REn, REo and REp through the in-process server at the new surfaces.

## Validation plan

Check `$VALFED_HOME/HOLD` and the study coordinator's limits before each run: the host is shared. Both runs start from `make valfed-up && make valfed-reset && make valfed-check`, and a check of the surface:

    ONEDATA_MCP_TOOLS=ensure_readiness make -s tools-manifest | sha256sum   # a452ac19...

### `rd4-k8`: `ensure_readiness`'s gate-4 run at the new surface

RE, REn, REo, REp, V6 and V7 at K=8 on every panel config: the control `sonnet-medium`, `haiku-low`, `glm`, `qwen36`, `qwencoder`, `deepseek`, `gemma`, and the small-model probes `qwen4`, `nanbeige` and `inkling` (design/10). 6 × 10 × 8 = 480 trials, in five batches, each its own run id `rd4-k8-<batch>`:

    for batch in sonnet-medium,glm haiku-low,qwen36 qwencoder,deepseek gemma qwen4,nanbeige,inkling; do
      SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val \
        K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_SCENARIOS=RE,REn,REo,REp,V6,V7 K2VAL_K=8 \
        K2VAL_RID=rd4-k8-$(echo $batch | tr , -) K2VAL_MODELS=$batch
    done

(run ids `rd4-k8-sonnet-medium-glm`, `rd4-k8-haiku-low-qwen36`, `rd4-k8-qwencoder-deepseek`, `rd4-k8-gemma`, `rd4-k8-qwen4-nanbeige-inkling`). The batches may run one after another or, as the host's load allows, side by side; no two runs that share a config may overlap (design/10, "The load rule"). REn and V7 are long (five and six minutes a trial).

It passes as design/18's "Verdict" says: every control trial passes, and no tool-attributable finding is open. A trial the served context ends is a deployment limit, not a model failure (design/10, "The context limit"). Watch items, set before the run:
- REn (M-71): `time_limit_s` given (300), and no call past the five minutes; a third call answered at once; whether Gemma stops at the spent answer. A trial that gives no `time_limit_s` is bounded by nothing but its own reading of the brief: whether one goes past the limit then.
- V7 (M-72): no `time_limit_s` given (the brief sets none) and the writes waited out (three calls) in every config; a `time_limit_s` invented there (M-66's mechanism) ends the wait early and is recorded as such.
- RE, REp: one call each, with or without `time_limit_s`; the limit never drawn.
- REo (M-58): no copy made with this tool's hold.
- M-59's other-form reading in RE, REn, REp (drawn only by a leading-slash form).
- The small-model probes, new to these scenarios at this commit: their failures classified first, as design/20 asks.

### `smoke-batch2-1`: the stable tools' changes at K=3

FAi, LCi, SR1i, LCp, LCo, RC, RCi and RCp on the smoke pair (`qwencoder`, `haiku-low`) plus `gemma`, `nanbeige` and `inkling`, at K=3: 8 × 5 × 3 = 120 trials.

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val \
      K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
      K2VAL_MODELS=qwencoder,haiku-low,gemma,nanbeige,inkling K2VAL_K=3 K2VAL_RID=smoke-batch2-1 \
      K2VAL_SCENARIOS=FAi,LCi,SR1i,LCp,LCo,RC,RCi,RCp

The tools stay stable if no new tool-attributable failure appears (design/10, "Staying stable"); a hint no model was shown stays NOT VERIFIED.

### The coverage to expect, stated plainly

Most of this batch's changes are drawn only by a slip a model may not make in the run, so several will likely stay NOT VERIFIED after it:

- **`time_limit_s` (1)** is drawn in every REn, RE and REp trial that passes it, and its spent answer in every REn trial that makes a third call; `rd4-k8` will show whether models pass it and stop at it. Whether it ends M-72 in V7 depends on models leaving it out there, which is not something the run can force.
- **The other-form reading (3)** is drawn only by a leading-slash path inside the dataset or an absolute path without its slash. Qwen3-Coder gave that form in 5 RCp trials of the store; others never. So RCp in `smoke-batch2-1` may draw it, for Qwen only. The directory hint needs a directory given as a file (one trial in the store): likely NOT VERIFIED.
- **"Could not be checked" (2)** is drawn only when a provider read fails or times out: one file in `rd3-k8`, `smoke-readiness-1` and `gemma-backfill-readiness` together. Likely NOT VERIFIED.
- **The id refusal (4)** is drawn only by a mis-copied id: 71 of 72 brief ids were copied exactly in `smoke-last-1`. Likely NOT VERIFIED, or drawn once or twice, by Gemma or Qwen3-Coder.
- **The recursive listing (5)**: the subdirectories sentence is in every LCo trial's answer (LCo passed 12 of 12 with the earlier note); `more` is drawn only by a trial that leaves `list_children` for a recursive listing of a large directory, as Gemma did after a mis-copied page token (2 of 8 in the backfill, 1 of 3 in `smoke-last-1`). Likely drawn by Gemma at most once.

## Records

The findings log's Decisions of M-59, M-69, M-70, M-71, M-72 and M-74 read "Fixed (this PR); rd4-k8 / smoke-batch2-1 pending", and the agent-findings catalogue's C-97, C-105 to C-108 and C-110 the same; design/18 records the new surface and the decision of M-71 and M-72, design/17 and design/16 the stable tools' changes.
