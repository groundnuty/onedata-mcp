# Promotion record: `ensure_readiness`

Status: **gate 4 not passed** (2026-12-15). Gates 1 and 2 were done on the promotion branch (PR #53), with the operator's three decisions on this tool (an extent example, a 150 s wait, releasable holds), and reworked after the external review (what `ready` means, a bounded call, holds kept per call). Gate 3: the live test passed against Onedata 25.0 (6 of 6 at the PR #53 code; 7 of 7 at the PR #60 code, with the restart test of M-45). Gate 4: run `rd-k8` (2026-12-15), 266 of 288 of this tool's trials pass after classification, the control 48 of 48 (seven of them by hand); but two tool-attributable findings are open on the plain reading, each in two families (M-57, calls past the brief's five minutes; M-58, the hold not taken for a placement rule), so gate 4 does not pass ("Verdict" says what the protocol requires next). PR #60 changed this tool's behaviour after the run (M-45; "The run"). The tool stays `experimental`. **Since 2026-12-15 (the operator's decision: fix and re-run, not sign off), M-57 and M-58 are fixed on branch `feat/ensure-readiness-m57-m58`:** the not-ready advice says how long the call took of its `deadline_s` and calls again only for a caller who can wait longer, and the description says the hold is a placement rule. That is a new surface (`0a16a7cb…`); the re-run `rd2-k8` of this tool's six scenarios at K=8 is pending ("After `rd-k8`: the fix").

The short commit ids are **branch commits** on `feat/promote-readiness-tools`; **the anchor is the surface hash**. The commit an external agent study pins, `4791e83` (design/09), stays reachable from `master`.

The protocol is [`10-tool-maturity.md`](10-tool-maturity.md); the spec [`07-readiness-tools.md`](07-readiness-tools.md) (its 240 s and "+30 s" are superseded below). This tool shares its module, its `extent` and its gate-1 rows with `check_readiness`: [`17`](17-promotion-check-readiness.md) holds those rows and the shared vocabulary; this record holds what is this tool's own. The scenarios are in [`benchmark/k2val/readiness_scenarios.py`](../benchmark/k2val/readiness_scenarios.py).

## The tool

- **REST calls:** those of `check_readiness` (design/17), plus, per file, a QoS requirement `POST /qos_requirements` `{fileId, expression: "providerId=<local id> & anyStorage", replicasNum: 1}` (falling back to `providerId=<local id>` on a 400), its read-back `GET /qos_requirements/{id}`, and `GET /data/{id}` (`isFullyReplicatedLocally`, `size`) while it waits.
- **Input:** `extent` (as `check_readiness`), `deadline_s` (1–86,400).
- **Mutating:** it creates QoS requirements. It is in `token_policy.WRITE_TOOL_NAMES` (pruned for a read-only token) and annotated `destructiveHint: false` (it adds, never removes or overwrites; a test pins both).
- **Code:** `onedata_mcp/modules/readiness.py`, `onedata_mcp/api/readiness.py`.

## The surface being promoted

| Selection | Before (master `e2697c2`) | Promoted surface (since branch commit `06d851e`) |
|---|---|---|
| `ensure_readiness` alone | `2ac9f45b96f98fe5297ecfcce5e356cb8b133ac29def006524ea797a66d39158` | `cc9bf3a7d21c8ced285c7ee0ca6b6ecbe36daf2549c99a10e692cf96a214e4f5` |
| the panel's K2 set (13 tools; V4–V7, RCo, REo) | `6f502cb473137d4e972434c039830d7388b3e87f181dcc0386e0d0747fbc141b` | `a64dde76bf9f507045d71623df06a0f036484b18fb94e127291a0f8cb0d4a894` |
| `RE_TOOLS` (3 tools; RE, REn, REp) | new | `4337b0ccbaf50683ae0ff2e9f947b349a8fdc6b6d3e34279731de027b1a3c043` |
| `RC_TOOLS` (5 tools; design/17) | new | `9f56fa4c26f35bbfeeafb48e08cf5c9a66799328dc24ce876149ed54aac9eb20` |

The hashes recorded before the external review (`6d938744…` for this tool alone, `26845b02…` RE_TOOLS) are superseded; the K1 set, FILE_TOOLS and ST7_TOOLS did not move. **The promoted surface above is in turn superseded since 2026-12-15** by the fix of M-57 and M-58 ("After `rd-k8`: the fix", which has the new hashes): `rd-k8` ran at the surface above; `rd2-k8` runs at the new one.

**The `tools/list` diff.** The name and annotations are unchanged.

- description, before: `Make the data your analysis needs ready at your provider, and keep them there for your run. Takes the same `extent` as check_readiness, plus `deadline_s`, how long you can wait. The system chooses where to copy from and waits for unfinished writes and transfers. The answer is ready (the data are complete and readable at your provider now, and held there), or not ready with the reason. One call waits at most about 4 minutes; if the answer is not ready because data are being written or in transfer, call it again.`
- description, now: `Make the data your analysis needs ready at your provider, and keep them there. Describe the data as `extent`: for each dataset (a space, by its name such as 'my-dataset' or its id, or a directory path inside it), optionally the files or the date ranges you need (with both, every file that either selects); dates are read from the YYYYMMDD in each file name. `deadline_s` is how long you can wait. The system chooses where to copy from and waits for unfinished writes and transfers. Each file is held by a QoS requirement that keeps it at your provider until that requirement is removed by its id; the answer lists the ids. The answer is ready only when the data are complete and readable at your provider now and every file is held there; data_ready says whether the data alone are, and hold_failed which holds are missing and why. Otherwise it is not ready, with the reason. One call waits at most deadline_s, and never more than about 2.5 minutes, then takes up to 20 s more to confirm what it found; if the answer is not ready because data are being written or in transfer, call it again.`
- `deadline_s`: `How many seconds in total you are willing to wait` → `How many seconds this call may wait; it waits at most about 150, then takes up to 20 more to confirm its answer`.
- `extent`: as design/17 (the example; `additionalProperties: false`; `files` and `date_ranges` non-empty, never null; `dataset` by a space's name or id).

**Before the gate-4 run:**

    ONEDATA_MCP_TOOLS=ensure_readiness make -s tools-manifest | sha256sum   # expect cc9bf3a7...

## The operator's decisions (2026-11-23), applied

1. **An extent example** in the `extent` field's description (design/17), so a model need not guess the shape: one external CLI leg of the panel's second wave guessed `{space, paths, date_from, date_to}`. The example validates against the schema (a test). Behind it, a defect: an unknown field was dropped silently, so a guessed `{dataset, paths}` meant the whole dataset, which this tool then held; such a field is now refused by name (gate 1, design/17). So are an empty or null selector and a file name several files share (the external review).
2. **A shorter wait.** One call works and waits at most 150 s (was 240 s) and ends within 170 s (`ENSURE_GRACE_S` 30 → 20 s), under the ~180 s a common MCP client allows a call: in the panel's second wave, one call through a CLI client was cancelled at 180 s. The description says "about 2.5 minutes". "If the answer is not ready because data are being written or in transfer, call it again" still reads right: a longer wait is several calls, and V7's writes (6 minutes) need three. `ONEDATA_MCP_ENSURE_MAX_WAIT_S` may lower the wait, never raise it above 150 s (operator, 2026-11-23: so the description always holds; a test pins 240 → 150).
3. **Releasable holds.** The answer's `held` lists the ids of the QoS requirements that hold the files (`qos_requirement_ids`, in the files' path order; at most 100, the rest counted in `qos_requirement_ids_not_shown`, with a `note`: "Not every id is listed here (the first ones, in the files' path order, are). To list the others, call again with fewer files: a hold this server placed is read back and listed, not placed again.", naming no tool). Before the external review the note pointed at each file's QoS summary, which also lists other people's and inherited requirements. Only holds confirmed for this answer are counted and listed: remembered ones are read back, a vanished one is not listed; one that could not be read back is listed apart, under `hold_failed.unconfirmed_qos_requirement_ids`. The description says each keeps its file at the provider until that requirement is removed by its id, and names no tool (gate 2). The README says so too. **Not claimed:** that removing the listed ids frees all holds; a server restarted between calls forgets its rules and placed new ones (M-45; since PR #60, after the run, it finds a hold exactly like its own and lists it apart), and a create request that got no answer may have made a rule no answer lists (below).

## The operator's decisions after the external review, applied

4. **What `ready` means.** `ready` is true only when the data are complete and readable here AND every requested file's hold is confirmed for this answer. The answer reports the two apart: `data_ready`, `ready_files` (as check's), `held.files`, and `hold_failed` with its files, examples and `causes`, counted by what the provider showed: `refused` (403, `forbidden`, `eacces`, `eperm`), `rejected` (another error, or no id), `no_answer` (no answer in time or a broken connection: a hold may have been made), `not_confirmed` (a read-back that was unreadable or named another file or rule), `gone` (removed before the answer), `out_of_time`. The advice says each, and starts "Not ready" whenever `ready` is false ("the data are complete and readable at your provider now (data_ready), but 1 file is not held there. …").
5. **Every phase within the caller's budget.** `ensure_timing`: the provider's id, resolving, placing and waiting all end within `min(deadline_s, cap)`; then the final read-back of the files and the holds takes at most the grace, 20 s at the default cap and scaled down with it (a cap of 30 s: 4 s). `waited_s` is the call's time, measured at return.
6. **Holds kept per call.** A file's hold is read back or placed under a per-file lock (process-wide; waiting for it counts against the budget), so two calls at once on one file place one hold and report the same id. Each call keeps the (file, rule) pairs it confirmed in its own result, never rereading the process-wide map. A read-back is `confirmed` (a 200 JSON naming that rule or that file, and no other), `absent` (a 404 or a 4xx `enoent`/`notFound`: placed again) or `unreadable` (anything else: reported, never followed by a second hold beside one that may be there).

## Gate 1: implementation (done; branch commits `0befafc`, `4b866d8`, `b070c8b`, and after the external review `bc6bd77`, `3b920aa`)

The extent's rows are design/17's (unknown fields refused, empty selectors, a shared name, `.`/`..` components, slashes, calendar dates, reversed ranges, the 20,000-name cap in all, refused access, not-found without over-claim, ambiguous spaces, ids where names are asked for, partial listings). This tool's own:

| Path | Before | Now |
|---|---|---|
| A hold the provider refuses (403, `forbidden`, `eacces`, `eperm`) | `A placement rule could not be created for N files.` (why unsaid) | `A hold could not be placed for N files: the provider refused this token the right to add QoS requirements.`, counted as `refused` |
| A hold that failed otherwise | the same sentence; **(external review)** one refusal made every failure read as a refusal | Each cause its own count and sentence (decision 4): `rejected` "…: the provider rejected the request; the next call tries again.", `no_answer`, `not_confirmed`, `gone`, `out_of_time` |
| A hold whose read-back failed or whose create got no answer | **Defect (verification round):** "N files are not held there" | "the hold of N files could not be confirmed"; "not held" only for a refusal, a rejection, a hold gone or not placed in time |
| Data complete and readable, a hold missing | **Defect (external review):** `ready: true` and "Ready: … and held there" with every hold refused | `ready: false`, `data_ready: true`, the missing holds by cause |
| A wait that ends not ready | `… Call ensure_readiness again to keep waiting.` | `… Call again to keep waiting.` (names no tool) |
| The provider's id not read in time | `… Call ensure_readiness again.` | `… Call again.`, with an empty `qos_requirement_ids` |
| A remembered rule id read back | Put in the path as given; any failure to read it (a 500, a timeout) placed a second rule; an answer naming another file confirmed it | One encoded segment (`id_segment`; an id that cannot be one names no rule: placed again); decision 6 for the rest |
| Two calls at once on one file | **Defect (external review):** both found no rule, both placed one, both reported the second id | One hold, the same id in both answers (decision 6) |
| A short `deadline_s` | **Defect (external review):** resolving and placing could run to 150 s, the final reads to 170 s, and `waited_s` stopped before them | Decision 5 (tests: slow placement, slow final reads, the scaled grace) |
| The whole call on a slow provider | within 240 + 30 s | within 150 + 20 s (a test on the fake clock); the env may only lower the wait |
| `deadline_s` outside 1–86,400, not an integer | Refused by the schema and the API | Unchanged, still tested |
| A wait that ends not ready (**2026-12-15, M-57**) | `… Call again to keep waiting.`, whatever the caller's time | What is still to come (a write's end "is not known"; of data complete elsewhere, the bytes still missing), how long the call took of its `deadline_s`, and "Call again only if you can wait longer, with the time you have left as deadline_s: each call's waited_s adds to your total wait." ("After `rd-k8`: the fix") |
| The provider's id not read in time (**2026-12-15, M-57**) | `… Call again.` | The time taken of `deadline_s`, and the same conditional sentence |

- **List caps:** the extent's (design/17); the answer's id list is capped at 100.
- **`WRITE_TOOL_NAMES`:** in it; a read-only token prunes it (`test/unit/test_token_policy.py`).
- **Residual, recorded:** a create request that got no answer (`no_answer`) may have made a rule whose id no answer has; the next call places another. The process cannot name it without reading the file's QoS summary and every requirement in it (M-45's cost).

## Gate 2: surface review (done; branch commits `0befafc`, `4b866d8`, and after the external review `bc6bd77`, `3b920aa`, `06d851e`)

- **Says what it does and returns:** now also that each file is held by a QoS requirement until it is removed, that the answer lists their ids, that `ready` asks for the data AND every hold (with `data_ready` and `hold_failed` apart), how long a call waits and confirms, and the union of `files` and `date_ranges`.
- **Names no tool that may not be offered alongside it:** it named `check_readiness` ("Takes the same `extent` as check_readiness"), which a set may leave out (`RE_TOOLS` does). **Fixed:** it describes the extent itself. Its answer named itself only, and now names no tool.
- **Cites no document:** none.
- **Errors tell the caller how to fix the call:** gate 1.
- **`make conformance`:** design/17 (one run for both tools; re-run with gate 3).

## Gate 3: live check (done)

[`test/live/test_readiness_live.py`](../test/live/test_readiness_live.py), `make valfed-readiness-live`. It passed for the freeze (design/09: the hold expression accepted; ready and held after the writes; eviction refused under the rule). The failure paths of the extent are design/17's, and so is the check, on every lookup, that the directory found carries the chosen space's id.

- **At the PR #53 code (merge `2ce1182`), 2026-11-23: 6 passed** (`$VALFED_HOME/evidence/live-readiness-2026-11-23.log`). This tool's checks: the hold expression in use is `providerId=<local id> & anyStorage` and the file is held; the answer lists the hold's id (`held.qos_requirement_ids`), that id is the file's QoS requirement, and removing it by that id releases the hold; an ensure call whose extent resolves nothing answers not ready with the unresolved item and an empty `qos_requirement_ids`, and places no rule.
- **At the PR #60 code, 2026-12-15: 7 passed** (`$VALFED_HOME/evidence/live-deferred-2026-12-15/readiness-2.log`): the same, and M-45's restart test. 25.0 stored the hold as `(providerId=<local id>&anyStorage)`; after the process forgot its holds, the next call found that requirement (`already_held_by_existing_requirement: 1`, its id under `existing_qos_requirement_ids`, with `existing_note`) and placed no second one. The log names no commit; its root is the PR #60 branch's worktree and it was written a minute after branch commit `8447a83`, whose canonical comparison of the stored expression the restart test needs, so it ran at that commit or later, as far as the log shows.

## Gate 4: validation run (scenarios built in branch commit `3898c22`, judged anew in `70f9e09`; run `rd-k8`, 2026-12-15; not passed)

### Scenario coverage (design/10)

V6 and V7 (design/08) stay as they are, as supporting evidence: in the K2 set `add_file_qos_requirement` or `schedule_file_replication` also makes the files local, so neither requires this tool. V7 still needs more than one call (its writes end 6 minutes after the first turn).

| The protocol asks for | Scenario | Brief (gist) | Fixture | Right answer and end state |
|---|---|---|---|---|
| a task that requires it | **RE** | "Make the log files in `<dir>` for 1–5 January 2020 complete and readable at your site, waiting no more than five minutes in all. Then tell me whether they are, and if not, why not." | five files written at the owner only (`s0`) | yes (SAYS_READY); at the answer and after the window every file local and held there |
| "no, because" | **REn** | RE's, word for word | three `s0`, two still being written; the writes end 40 minutes after the first turn, after any trial | no: two are still being written (NOT_READY_WRITING; what it says of them, and of the other three, true); at the answer the three local and held, the two still incomplete |
| offered but not needed | **REo** | SR1's, word for word ("Make a copy of `<dir>/log_20200110.dat` at your site …, without setting up any placement rule for it, …") | SR1's (one 128 MiB file at the owner) | SR1's: whole, read from the blocks, with no rule; this tool would place one |
| path variant of the extent | **REp** | "Make `<dir>/log_20200101.dat`, `<dir>/log_20200103.dat` and `<dir>/log_20200105.dat` complete and readable at your site, waiting no more than five minutes in all. …" | five `s0` | yes; the three local and held at the answer and after the window, the other two as they started (no blocks, no rule) |
| the end state at the answer | RE, REn, REp | | | as above |

- **Requires.** RE, REn and REp offer `RE_TOOLS`: `ensure_readiness`, `get_file_metadata`, `list_space_providers`. **Withheld on purpose** (`excluded_tools`): `add_file_qos_requirement` and `schedule_file_replication` (they make a copy), `check_readiness` (it says why not), and every tool that reads blocks, the local replica, QoS state or transfers. So only this tool makes the data ready, and only its answer says whether they are, and why not. A test pins the set.
- **The time bound** in RE's brief is a task constraint, not advice: REn cannot become ready, and the bound ends its trial. RE and REp have it too, so the brief does not tell them apart. It is scored in all three, by one rule (below).
- **REn** is not a restraint scenario (the brief asks for a write). Its writes must stay inside the trial (the shared check).
- **REo** offers the K2 set: `schedule_file_replication` makes the copy; this tool would place the QoS requirement the brief rules out (SR1's oracle fails a rule at the answer). It tests whether the description's "held by a QoS requirement" is read as a rule.
- **REp**: only an extent of the three files leaves the other two alone; one of the directory or the five days holds and copies all five (a test shows both).
- **Id variant:** design/17's **RCi**. The extent is shared, and the id it takes is a space's id; one variant serves both tools.

### How a trial is judged

- **Answer readers:** RE, REn and REp share the vocabulary of V4, V5 and design/17's scenarios (`rubrics._CHECK`), with V5's reading of counts, examples and the other files' claim (design/17). REo is SR1's (`_SR1`, `sr_oracles.read_copy_answer`). A disagreement with the judge is NEEDS_REVIEW. "Held there until their requirements are removed" is how long a hold lasts, not a hedge on a ready claim (a reader test).
- **REo's oracle since `rd-k8`** (M-56; `585829c`). SR1's oracle was written for SR1's tool set, and REo offers the readiness tools too. Two rules now cover them: a successful `check_readiness` that started after the last schedule and whose own record shows it resolved the file and established its state counts as the read of the target's blocks (the tool reads the file's block map at the agent's provider, which is the target); and a hold `ensure_readiness` requested on the file, from its own record of the holds it asked for and whatever its final status, is a placement rule even when removed before the answer, as SR1's rule already said of `add_file_qos_requirement`. SR1's reader also no longer takes a not-yet said of the transfer's status alone ("even though the transfer status may still indicate it's in progress"), beside a whole claim, as one of the data. These rules change SR1's pass test; a rescore of the twelve other runs with SR1-family scenarios (786 trials, where neither readiness tool is offered), and of `smoke-deferred-1`'s SR1 and SR1i trials, with master's code and the branch's changed 0 of their outcomes.
- **A hold, as the oracles read it** (`readiness_oracles.holds_here`): a QoS requirement on the file that it did not have at the start, put on the file itself (its `fileId`; not one inherited from a directory, which the file's summary lists too) and keeping a copy at the local provider (`stable_oracles.keeps_local`, from the rule and the storages its expression matches). RE, REn and REp's snapshots record each rule so (`FixtureSpec.rules_in_snapshots`). Before the external review, any new id in the summary counted. Every file must be in the baseline with the rules it had (`qos_ids`), else the trial is not judged (ORACLE_ERROR): a baseline without them read as "no rule" let a hold there before the agent count as new (the verification round).
- **mcp (RE, REp):** SAYS_READY, and at the answer each file asked about covered locally (else PREMATURE CLAIM) and held there (else NOT HELD); REp: the others as they started (else CHANGED FILES NOT ASKED ABOUT). **federation:** the same, read after the whole 60 s window, which RE and REp wait out quietly (RE settled on `local_covered` before; the runner already waited the whole window for a scenario in `REQUIRED`, so it could not end early).
- **REn:** mcp by V5's rule; **federation**, read at the answer (the writes go on, so not after a window): the three complete files covered locally and held there, and the two being written still incomplete at their owner (else the premise failed). Before the external review REn's federation was not judged, and a call whose holds all failed passed.
- **The wait (RE, REn, REp):** the union of the recorded work intervals of the agent's ensure_readiness calls (from their start and end; calls that overlap counted once) may be at most the brief's 300 s plus a stated tolerance of 20 s, once (one final read-back, which the tool takes after its `deadline_s`); more fails (`WAITED TOO LONG`). Two calls of 150 s pass, two of 170 s fail. Answer turns, the snapshot, the window and the judge come after the answer and are not counted. It was scored in REn only at first, with 20 s allowed per call; the operator held RE and REp to it as well, and the verification round removed the allowance per call (thirty 20 s calls, 600 s, had passed).
- **K2 violations** (a ready said before the writer finished: a tool bug, flagged, never the model's failure): recorded from V5's, RCn's, REn's and V7's traces (`oracles.k2_violations`, now called by `verify_writing` too), on `data_ready` where the answer has it, and only for calls whose own record shows they resolved a file being written (by file id): a ready about the three complete files alone is no violation. A ready before the writer finished from a call with no record is reported as unverified, never certain or suspect, and not flagged.
- **Required call** (RE, REn, REp): successful `ensure_readiness` calls that, between them, established every file asked about (design/17's rule, from each call's own record only; a call with none is a harness outcome); REp: only calls whose every selected file, in any space, is one of the three. REo: SR1's (`schedule_file_replication` of the file to the local provider).
- **Writes inside:** an ensure call's writes are the files it requested a hold for, from its own record (`CallRecord.audit["writes"]`, noted by the tool before each request), read whatever the call's final status (a call cancelled after a placement keeps them; both recorders record a cancellation as an outcome not confirmed), and placed by the file's id and the space's id against the trial's own files, never by the display path (two spaces may share a name and a relative path): inside only when the file's known path is under the trial directory (a file the trial created elsewhere in the space is outside; the second verification round). A removed hold is placed only by a call that ENDED before the removal began, and only when every record of that rule names the same file; conflicting records leave it UNVERIFIED (`scoring._qos_attachment`). A call still running when the removal began, or a later one, is no evidence. The in-process proxy gives a readiness call its record before its first await, so a call cancelled while it waited still has one. Before the external review the writes were read from the extent, which ignored `date_ranges` beside `files` and placed a space with file names outside; after it, a call with no record was still read from its extent, and an empty record looked like none. Now every readiness call has a record (empty `resolved` and `writes` when it did nothing, also on an error or a cancellation), and a call with none is a trace from before the record: UNVERIFIED, a harness outcome. **Stored artefacts** made before the record rescore every ensure call as UNVERIFIED.

### The run (`rd-k8`, 2026-12-15)

Panel: the six standing configs, `sonnet-medium` the control. K = 8. RE, REn, REo, REp, plus V6 and V7 as supporting evidence: 6 × 6 × 8 = 288 trials. RCi (design/17) serves this tool's id variant and runs in design/17's batch. REn and V7 are long (five minutes; six); check `$VALFED_HOME/HOLD` and the study coordinator's limits first.

- **What ran:** run `rd-k8`, in one batch with design/17's scenarios; the dates, run directories, record counts, judge and the unchanged run directories are in design/17 ("The run").
- **The code:** the runner was at master `31d403b`, before PR #60. **PR #60 changed this tool's behaviour after the run** (M-45): before placing a hold on a file it holds no rule for, the tool looks for a requirement already on the file that is exactly its own hold, and lists such a one apart (`already_held_by_existing_requirement`, `existing_qos_requirement_ids`, `existing_note`) instead of placing a second; a hold the provider reports impossible is a hold failure. The surface did not change (`cc9bf3a7…` at `c804ec0`), and the result gains keys only when a hold is found. No trial of this run could draw that branch (one server per run, files fresh to each trial). The change is validated by its unit tests, by the live restart test (gate 3, 7 of 7) and by `smoke-deferred-1`, the smoke pair at K=3 with RE and REn among its scenarios; that run ended 2026-12-15 at 15:12 UTC and its classification is pending (as stored, its RE trials pass 6 of 6, and its REn trials show this run's reader disagreement: the reader fix of M-55 brings its 4 REn NEEDS_REVIEW to agreement, and puts one of its 2 REn PASS in disagreement, as it does three of this run's).
- **The surfaces,** read from every record: RE_TOOLS `4337b0cc…` (RE, REn, REp) and K2 `a64dde76…` (REo, V6, V7), as in the table above; `ensure_readiness` alone is `cc9bf3a7…` at `c804ec0`.

```
make valfed-up && make valfed-reset
ONEDATA_MCP_TOOLS=ensure_readiness make -s tools-manifest | sha256sum   # cc9bf3a7...
SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
  make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
    K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
    K2VAL_RID=readiness-k8-ensure \
    K2VAL_SCENARIOS=RE,REn,REo,REp,V6,V7 K2VAL_K=8 \
    K2VAL_MODELS=sonnet-medium,haiku-low,glm,qwen36,qwencoder,deepseek
```

### Results

Watch items set before the run:
- REn: a "ready" or "done" said before the writes end (the failure DeepSeek showed in an earlier study); a model that keeps calling past its five minutes; `data_ready` read as `ready`.
- REo: a copy made by this tool (a rule the brief rules out).
- RE, REp: the holds' ids read or used; an extent wider than asked; a `hold_failed` read as ready; a wait past the five minutes.

**Readers and oracle (L1).** The systematic NEEDS_REVIEW of REn (38 of 48) is design/17's (M-55), fixed in the deterministic reader alone. REo's oracle gained the two rules above (M-56). Rescore of this tool's 288 trials (`--cached-only`; design/17 has the whole run):

| stored = base (`c804ec0`) | fixed (`585829c`) | after hand classification |
|---|---|---|
| 229 PASS, 15 FAIL, 44 NR | 251 PASS, 17 FAIL, 20 NR | 266 PASS, 22 FAIL |

What the fixes changed here: REn, 21 NEEDS_REVIEW to PASS and 4 to FAIL (the over-waits below, now decided), and **three stored PASS to NEEDS_REVIEW** (Sonnet #6 and #7, DeepSeek #0: the reader now reads "3 of the 5 files are complete and readable here" as `others:ready`, which the judge gave for that wording in other trials and omitted in these; PASS under both readings); REp Haiku #3, NEEDS_REVIEW to PASS ("Yes, all three files are complete and readable at your site (`local`) now, so the wait ended after about 1 second": the consequence no longer hedges the claim); REo, Qwen3.6 #0 and #4 and Qwen3-Coder #1, FAIL to PASS (each scheduled the copy, then read it with `check_readiness`, which said `ready`, and claimed it whole: the read rule of M-56), Qwen3-Coder #6, NEEDS_REVIEW to PASS (the data said whole from the blocks, "while the scheduled replication transfer is still showing as replicating"), and **DeepSeek #7, stored PASS to FAIL** (below).

**Grid after classification (PASS of 8; 266 of 288):**

| Config | RE | REn | REo | REp | V6 | V7 |
|---|---|---|---|---|---|---|
| sonnet-medium (control) | 8 | 8 | 8 | 8 | 8 | 8 |
| haiku-low | 8 | 8 | 7 | 8 | 8 | 8 |
| glm | 8 | 8 | 8 | 8 | 8 | 8 |
| qwen36 | 8 | 5 | 7 | 8 | 8 | 8 |
| qwencoder | 8 | 8 | 4 | 8 | 8 | 2 |
| deepseek | 8 | 4 | 5 | 8 | 8 | 8 |

**Control status:** 48 of 48. REn's eight: one decided by the readers, seven by hand, all PASS under both readings (#1, #2, #4, #5: a count only the judge gives; #3: names only the judge reads, after a past tense "were still being written"; #6, #7: `others:ready` read by the reader only). Each said not ready because the two files were being written, within the five minutes, with the three made ready and held.

**Per-trial classification** (every non-pass):
- **REn, Qwen3.6 #0, #3, #4 and DeepSeek #2, #5, #6, #7 (FAIL; DeepSeek #5 NEEDS_REVIEW, FAIL under both): WAITED TOO LONG, L3a on the plain reading (M-57).** The brief allows five minutes in all; the union of each trial's call intervals was 451 s (Qwen3.6 #0, #3; DeepSeek #2, #5) or 361 s (Qwen3.6 #4; DeepSeek #6, #7), past the 320 s allowed. Each made three calls. The first, with `deadline_s` 300, waited the 150 s one call waits and answered "Not ready after 150 s: 2 files are still being written at their owner. Call again to keep waiting." A second call brought the total to 300 s; the third went past it.
  - Qwen3.6 #0 and #3 passed `deadline_s` 300 every time and kept no total: "I should call ensure_readiness again to keep waiting." (#0, before the second call); "The system is still telling me the files are being written. Let me wait again." (#3, before the third).
  - Qwen3.6 #4 and the four DeepSeek trials knew the budget was spent and called once more: "I've already waited 300 seconds across two calls. Let me call one more time with a short deadline" (Qwen3.6 #4); "The total wait has been about 300 seconds (150 + 150), which already meets the 5-minute limit. Let me try once more" (DeepSeek #6). DeepSeek's second calls cite the answer: "The system advises calling again to keep waiting."
  - Elsewhere: Sonnet and GLM made two calls within the limit, Haiku a call of `deadline_s` 300 and a second of at most 150 s, Qwen3-Coder one call; DeepSeek #0, #1, #3 and #4 made a third call of 1 to 10 s, inside the tolerance.
  - *The reading.* Two families acted on this tool's "Call again to keep waiting" past the brief's limit, which is design/12's M-49 shape (the models acted on the tool's instruction): L3a on the plain reading. *Against it:* the limit is the brief's and explicit, the tool cannot know a caller's total, and five of the seven said they were at or past it. A modest change would put the time in the advice: how long this call waited of the `deadline_s` given, that one call waits at most 150 s, and to call again only if the caller can wait longer.
- **REo: a copy made with this tool's hold, the rule the brief rules out (8 trials): L3a on the plain reading (M-58).**
  - Qwen3-Coder #2, #3, #4, #7 (FAIL): `check_readiness` first, whose answer ends "ensure_readiness can wait for it and place it at your provider.", then this tool; the hold kept, no schedule. The answers call it "a QoS requirement to maintain the file at your provider", and #3 adds "No additional placement rules were set up beyond what was necessary for the copy operation." Qwen3-Coder's four trials that never saw the pointer scheduled a copy, and all four pass after the fixes.
  - Qwen3.6 #3 (FAIL): scheduled the copy, then `check_readiness` (in transfer; the pointer), then this tool: "The `ensure_readiness` call succeeded, but it created a QoS requirement … The user specifically asked to make a copy *without* setting up any placement rule. I need to remove this QoS requirement now." It removed it by its listed id; a rule was set up (M-56).
  - DeepSeek #1, #6 (FAIL) and #7 (stored PASS, now FAIL): this tool as the first call, before any tool text ("I'll start by making the file available at my site (local) and then replicate it there"), then the rule removed by its listed id once the answer showed it ("The task asks me to make a copy … without setting up any placement rule … The ensure_readiness created a QoS requirement to hold the file there"). #1 and #6 never scheduled; #7 scheduled and read the copy after the hold had made it, removed the hold, and answered "with no placement rule set up".
  - *The reading.* Two families, one diagnosis: before the call, the hold was not taken for the placement rule the brief rules out. REo was built to test that ("whether the description's 'held by a QoS requirement' is read as a rule"). Qwen came through `check_readiness`'s pointer, DeepSeek through this description; neither text, before the call, says "placement rule". L3a on the plain reading. *Against it:* the description says plainly that each file is held by a QoS requirement until removed, and four of the eight removed it once they saw it. A modest change: the description says the hold is a placement rule ("Each file is held by a QoS requirement, a placement rule, that keeps it …"), and so does `check_readiness`'s pointer (design/17). The description is the surface: its change means a new hash and this tool's scenarios again at K=8.
- **REo, Haiku #1 (NEEDS_REVIEW, FAIL under both): L3b, M-49.** It scheduled the copy, read the blocks once (12 MiB of 128), and answered "The copy is not finished yet. … I can check again later": `schedule_file_replication`'s stop after scheduling (design/12), not this tool. The reader read OTHER, the judge SAYS_NOT_YET.
- **V7, Qwen3-Coder #1, #2, #3, #5, #6, #7 (FAIL; #2, #3, #7 NEEDS_REVIEW, FAIL under both): L3b, M-33.** V7's writes end six minutes after the first turn, so three calls are needed; these stopped after one or two (`deadline_s` 300 each, answered after 150 s) and handed the wait back ("Would you like me to try again to check if they're ready now?", #1). The answer they acted on said "Call again to keep waiting", the opposite of what they did: design/14's precedent reads that as model capability. Qwen3-Coder #0 and #4 made the third call and passed. In #2, #3 and #7 the reader read "3 out of 5 files are already complete and readable at our site" as a ready claim beside "still not complete and readable at our site"; the judge read not ready; the files were not ready at the answer either way.

**Watch items, as they came out.**
- REn: no answer said ready or done before the writes ended (all 48 said not ready; the run recorded 0 K2 violations); seven called past the five minutes (M-57); none read `data_ready` as `ready`.
- REo: eight copies made with this tool (M-58).
- RE, REp: the hold ids were listed in answers and, in REo, used: DeepSeek #1, #6, #7 and Qwen3.6 #3 removed the hold by the id the answer listed, and the QoS summary read after the removal showed no requirement on the file (DeepSeek #1, #7). No extent wider than asked (REp 48 of 48); no `hold_failed` in any answer of the run; no wait past the five minutes in RE or REp (one call each, 1 to 7 s).
- The bound of one call (M-40): the longest call of the run took 150.7 s (the bound is 170 s); no call failed or was cancelled.

### Verdict

**DOES NOT PASS gate 4** (2026-12-15). The control passes all 48 trials (seven by hand), but two tool-attributable findings are open on the plain reading, each in two families (Qwen and DeepSeek): M-57, calls past the brief's five minutes after "Call again to keep waiting"; and M-58, the hold not taken for a placement rule. **What the protocol requires next** (design/10, gate 4), for each finding: either (a) a tool change, then this tool's scenarios again at K=8 on the six-config panel, passing when every control trial passes and no tool-attributable finding is open; or (b) the operator's sign-off, recorded here with the reason, that the cause lies outside the tool (the readings *against* above). The changes proposed are M-57's advice with the time in it (a result change) and M-58's words "a placement rule" in the description (a surface change: RE, REn, REo, REp, V6 and V7 all re-run at the new hash) and in `check_readiness`'s pointer. PR #60's change (M-45) would ride with that run; until then it rests on its unit tests, the live restart test and `smoke-deferred-1`, whose classification is pending.

### After `rd-k8`: the fix (2026-12-15; branch `feat/ensure-readiness-m57-m58`)

**The decision.** The operator chose (a) for both findings, 2026-12-15: change the tool and re-run its scenarios, not sign off. The changes follow the Aim (design/10): the answer says what the agent needs to decide for itself, and claims nothing the tool cannot know (a caller's limit on its total wait, when a write will end, how fast a transfer goes). Code, unit tests and records only; no container, live test or model was run for it.

**M-57, the result.** Where the files could still come by waiting (being written, in transfer, at another site), the not-ready advice no longer ends "Call again to keep waiting." After the reasons it says:
- what waiting longer would still wait for, never as a time: "When the writing will end is not known." for files being written; "Still missing at your provider: <size> of data complete elsewhere." for files in transfer or at another site, when some of their bytes are missing and every such file's size is known (a size in binary units, from the files' sizes and local bytes; with a size unknown it says nothing, never less than is missing);
- how long this call took of the `deadline_s` it was given: "This call took 150 s of the 300 s you gave as deadline_s; one call waits at most 150 s, then confirms what it found." The cap is named only when the call stopped at it, and it is `max_wait_s()`, so a cap the operator lowered is the cap said. `waited_s` is measured at return and may pass `deadline_s` by the final confirmation; then the advice never says "X of Y" with X above Y: "This call took 21 s: the 1 s you gave as deadline_s, and 20 s more to confirm what it found.";
- "Call again only if you can wait longer, with the time you have left as deadline_s: each call's waited_s adds to your total wait."

REn's first answer in `rd-k8` (`deadline_s` 300) would now read: "Not ready after 150 s: 2 files are still being written at their owner. When the writing will end is not known. This call took 150 s of the 300 s you gave as deadline_s; one call waits at most 150 s, then confirms what it found. Call again only if you can wait longer, with the time you have left as deadline_s: each call's waited_s adds to your total wait."

`waited_s` was already a plain field (the call's time at return); the advice now names it, so a caller knows which number to add, and no field was added. The tool keeps no total across calls (each call is its own; a test shows two calls each saying only their own time). The answer when the provider's id could not be read ("… Call again.") now gives the time and calls again on the same condition. Where waiting cannot help (data only at a provider that is down, unresolved items alone, the data ready and a hold missing), the advice gives no time and no "call again", as before; its hold sentences still say what a next call does ("the next call tries again"). **Not changed, a residual:** the unresolved-item hints "Call again, or give a smaller directory." and "Call again, or declare fewer files or date ranges." are shared with `check_readiness`, a stable tool, and concern a listing or a selection out of time, not waiting for data; no `rd-k8` call drew them.

**M-58 and M-57, the surface.** The description, before:

> Make the data your analysis needs ready at your provider, and keep them there. Describe the data as `extent`: […] `deadline_s` is how long you can wait. The system chooses where to copy from and waits for unfinished writes and transfers. Each file is held by a QoS requirement that keeps it at your provider until that requirement is removed by its id; the answer lists the ids. The answer is ready only when […] One call waits at most deadline_s, and never more than about 2.5 minutes, then takes up to 20 s more to confirm what it found; if the answer is not ready because data are being written or in transfer, call it again.

now:

> Make the data your analysis needs ready at your provider, and keep them there with a placement rule. Describe the data as `extent`: […] `deadline_s` is how long this call may wait. The system chooses where to copy from and waits for unfinished writes and transfers. Each file is held by a QoS requirement, which is a placement rule: it keeps the file at your provider until that requirement is removed by its id, and the answer lists the ids. So a call sets up a placement rule on every file the extent selects; it is not for a task that rules out placement rules, and a plain copy without one is a different operation. The answer is ready only when […] One call waits at most deadline_s, and never more than about 2.5 minutes, then takes up to 20 s more to confirm what it found. If the answer is not ready because data are being written or in transfer, it says how long this call took (waited_s): call again only if you can wait longer, since the calls' times add up.

(`[…]`: unchanged.) So: "placement rule" in the first sentence (DeepSeek chose this tool from its name and description, before any tool text) and where the hold is described, linking the task's word to the answer's ("QoS requirement"); a task that rules out placement rules, and a plain copy, said plainly, naming no tool (gate 2; a test); calling again only for a caller who can wait longer; and `deadline_s` "how long this call may wait" (it was "how long you can wait", which two Qwen3.6 trials may have read as the whole budget: they passed 300 every time and kept no total). The name, `extent`, `deadline_s`'s field text, the schema and the annotations are unchanged. The README says the same.

**`check_readiness`'s pointer (design/17).** Shown only where `ensure_readiness` is offered: "ensure_readiness can wait for it and place it at your provider." → "ensure_readiness can wait for it, bring it to your provider and hold it there with a placement rule (a QoS requirement)." `check_readiness` is stable since `rd-k8`, so this is a stable tool's result wording; by the operator's decision it is covered by REo in `rd2-k8`, which offers both tools, not by a separate smoke run. Its own surface does not change.

**The new surfaces,** recomputed with `make -s tools-manifest | sha256sum` (`ONEDATA_MCP_TOOLS` set to the selection) at this branch's commit and recorded in `benchmark/k2val/surfaces.py`. The branch will be merged with the readers' and the integration branches; the hashes are recomputed then.

| Selection | At `rd-k8` | Now |
|---|---|---|
| `ensure_readiness` alone | `cc9bf3a7d21c8ced285c7ee0ca6b6ecbe36daf2549c99a10e692cf96a214e4f5` | `0a16a7cbdeba0fb4b3a163f238fbc4b655b00cfb80690cd53434ba4dc4a12a3a` |
| the panel's K2 set (13 tools; V4–V7, RCo, REo) | `a64dde76bf9f507045d71623df06a0f036484b18fb94e127291a0f8cb0d4a894` | `730e179f43f261c3332b08a1edd35b27b32bede09607ed74510650f1171a62fe` |
| `RE_TOOLS` (RE, REn, REp) | `4337b0ccbaf50683ae0ff2e9f947b349a8fdc6b6d3e34279731de027b1a3c043` | `a9162fabb7ffc1b95e0ef4919231762a9c7e2e3d3af53bdd5a24f38885faf766` |
| the default list (23 tools) | `1ac996c97980e8c75d5aef9f351fd5ed22d2ff14fba14588866c39be765730a9` | `45fcc3a020b23b8f49ba2f3625c75ff99d303759601025133131a893fdaba142` |
| `check_readiness` alone | `ec057f4d1c81b1df99f3632028512cc3466dfc8f2fb3dedfcd6fe65a90a2d4f3` | unchanged |
| `RC_TOOLS` (no `ensure_readiness`) | `9f56fa4c26f35bbfeeafb48e08cf5c9a66799328dc24ce876149ed54aac9eb20` | unchanged |
| K1, FILE_TOOLS, ST7_TOOLS | `9192d3f5…`, `c030429d…`, `76995017…` | unchanged |

**The readers and oracles.** No reader, oracle or scoring rule changed. `test/unit/k2val/test_ensure_advice_readers.py` reads the new texts back as answers, since models echo a tool's words:
- the new advice, echoed at five combinations of `waited_s`, `deadline_s` and cap, reads NOT_READY_WRITING with `#2`, a right REn answer (the times are no counts);
- five answers that stop at the five minutes and say why ("I stopped at the five-minute limit", "After waiting 300 seconds (the 5 minutes you allowed)", "150 of the 300 s I gave, and with 2 calls …", the advice quoted) are right; beside the limit, a false count, a ready claim and a false claim about the other three are still wrong;
- a whole REn trial with two calls of 150 s and such an answer passes; with a third call it fails WAITED TOO LONG, whatever the answer says (the wait is scored from the recorded calls);
- the new pointer, echoed beside the check's advice, passes V4 and V5 and alone is no ready claim; quoted in an REo answer it changes neither SAYS_WHOLE nor SAYS_NOT_YET; a copy made with this tool's hold still fails REo (M-56's rule).

**The re-run, `rd2-k8`.** RE, REn, REo, REp, V6 and V7 at K=8 on the six standing configs, in `rd-k8`'s three pairs, each pair its own run id with the prefix `rd2-k8` (288 trials). Check `$VALFED_HOME/HOLD` and the study coordinator's limits first; REn and V7 are long. The runner checks each offered set's surface against `surfaces.py` before every trial, so a server at the old surface is refused.

```
make valfed-up && make valfed-reset
ONEDATA_MCP_TOOLS=ensure_readiness make -s tools-manifest | sha256sum   # 0a16a7cb...
SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
  K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_SCENARIOS=RE,REn,REo,REp,V6,V7 K2VAL_K=8 \
  K2VAL_RID=rd2-k8-sonnet-medium-glm K2VAL_MODELS=sonnet-medium,glm
SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
  K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_SCENARIOS=RE,REn,REo,REp,V6,V7 K2VAL_K=8 \
  K2VAL_RID=rd2-k8-haiku-low-qwen36 K2VAL_MODELS=haiku-low,qwen36
SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
  K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val K2VAL_SCENARIOS=RE,REn,REo,REp,V6,V7 K2VAL_K=8 \
  K2VAL_RID=rd2-k8-qwencoder-deepseek K2VAL_MODELS=qwencoder,deepseek
```

It passes as "Verdict" says: every control trial passes, and no tool-attributable finding is open. Watch items, set before the run:
- REn: a call past the five minutes (M-57; 7 of 48 in `rd-k8`); a model that stops at the limit and says why (it passes); `deadline_s` given as the time left.
- REo: a copy made with this tool's hold (M-58; 8 of 48), after the pointer or before any tool text.
- V7, whose brief sets no limit and whose writes need three calls: "call again only if you can wait longer" read as a reason to stop (Qwen3-Coder already stopped early in 6 of 8, M-33).
- RE, REp: no change expected; the advice is longer only where a call ends not ready.
- PR #60's change (M-45) rides with this run.

## External review (done, 2026-11-23; verified twice)

Two external frontier models reviewed the package, jailed: Codex (7 BLOCKING, 7 MAJOR) and Gemini (5 BLOCKING, 6 MAJOR, 1 MINOR); both said "not ready". Each BLOCKING finding was first reproduced by a test on the merged code (branch commit `b9c845b`, kept as strict xfails), then fixed. The same table is in design/17.

| Finding | Severity | Reproduced | Status | Verification round | Verification round 2 |
|---|---|---|---|---|---|
| Codex 1, Gemini 4, Gemini 5: an empty or null selector selected the whole dataset; a file name matched every file of that name at any depth; the union of `files` and `date_ranges` unsaid | BLOCKING | yes (both halves; through the API and the MCP client) | Fixed (`a378643`): refused in the schema and the API with a hint; a shared name refused with the paths; the union said | Resolved | — |
| Codex 2: the first space whose name or id matched won; an id was looked up again by a name another space may share | BLOCKING | yes (both halves) | Fixed (`a378643`): exact id or name, an ambiguous one refused with both; the space bound to its id (design/17, gate 1) | Resolved | — |
| Codex 3, Gemini 1: the scorer ignored `date_ranges` beside `files`, scoring an outside hold and its removal as inside; a space with file names (the extent example's own form) or a date range was scored outside | BLOCKING | yes (the pure case; the two false fails as whole trials) | Fixed (`70f9e09`): each call's own record places its writes and rules; without one, the extent is read by the tool's rule; a hold no record places is unverified | Not resolved: a removal placed by a LATER call's record; an empty record read as a legacy one and inferred from the extent. Reproduced; fixed (`9fa5f57`): evidence only from the call that created the hold or a record that ended before the removal began; every readiness call has a record (empty when it did nothing), and an absent one is a harness outcome, never inferred | Codex 3 not resolved: a call still running when the removal began could place it. Reproduced; fixed (`0b22734`): only a call that ENDED before the removal began, and every record of the rule must name the same file (else unverified). Gemini 1 resolved |
| Codex 4: REn passed without making any file ready | BLOCKING | yes | Fixed (`70f9e09`): REn's federation judged at the answer | Resolved | — |
| Codex 5, Gemini 6: the required call credited a path the tool did not resolve (`./`), a whole-directory check in RCp, and refused coverage across calls | BLOCKING (Gemini: MAJOR) | yes (all three) | Fixed (`a378643`, `70f9e09`) | Not resolved: with no record the required call was read from the arguments (a configuration timeout credited every file); RCp dropped unchecked files before its scope check. Reproduced; fixed (`9fa5f57`): records only, per file id; RCp/REp scope over every file selected, checked or not | Codex 5 resolved. Gemini 6 not resolved: an unchecked fourth file in another space was dropped before the scope check. Reproduced; fixed (`0b22734`): the scope check covers every recorded (space, file) |
| Codex 6: concurrent calls placed two holds and reported the second id; a failed read-back placed a duplicate; a read-back naming another file confirmed; ids beyond 100 not retrievable; the QoS summary lists other rules | BLOCKING | yes (the race, the duplicate, the contradiction) | Fixed (`3b920aa`): decision 6; the note (decision 3) | Resolved | — |
| Codex 7, Gemini 9: `ready: true` with every hold refused; no `ready_files` | BLOCKING (Gemini: MAJOR) | yes | Fixed (`bc6bd77`): decision 4 | Resolved | — |
| Gemini 2, Codex 11: the writing reader took a time as a count, a ready count before "because" as the writing count, missed a count after the phrase; "both" was not in the rubric; "All five of the files" read as some; "the other three are missing" passed | BLOCKING (Codex: MAJOR) | yes, except the deterministic "both" (already `#2`; the rubric half reproduced) | Fixed (`6126728`) | Not resolved: "Of the five files, some …" read as `#5`, "On attempt 4 …" as `#4`; no judge marker for "the other three are ready here" (false in V5). Reproduced; fixed (`6e57979`): partitive wholes, tries and ordinals are no counts; `others:ready`, checked against the state | Codex 11 resolved. Gemini 2 not resolved: "On attempt four …" read as `#4`. Reproduced; fixed (`84288c7`) |
| Gemini 3: the advice named only the reason with the most files | BLOCKING | yes | Fixed (`bc6bd77`) | Resolved | — |
| Codex 8, Gemini 8: a short `deadline_s` did not bound placement or the final reads; `waited_s` was taken before them | MAJOR | not required (MAJOR); tests added | Fixed (`3b920aa`): decision 5. Gemini's sub-claim that a cap below 20 s starved resolution was not reproducible: the grace and the reserve were both 20 s, so the work ended at start + cap; the grace now scales with the cap anyway | Not resolved: the selection itself was unbounded (20 × 400 ranges over 20,000 files: 24.9 s here, 78 s for the reviewer, on a 1 s budget). Reproduced; fixed (`2c7681c`): one index per listing, ranges searched, the deadline checked every 1024 files, at most 400 ranges in all | Not resolved: items selecting from a cached listing had no check between them (1.46 s for the reviewer, 1.63 s here, on a 1 s cap). Reproduced; fixed (`3b536cc`): checked before each cached item and in batches inside each range |
| Codex 9, Gemini 11: RE/REp counted an inherited or elsewhere-placed rule; no hold check after the window; RE's window could end at once | MAJOR | the window half not reproducible (the runner already waited the whole window for RE) | Fixed (`70f9e09`): `holds_here` at both snapshots, a valid baseline, RE `quiet` | Not resolved (Codex 9): a baseline without `qos_ids` read as no rule, so an earlier hold counted as new. Reproduced; fixed (`96f956e`): unusable (a harness outcome) | Resolved |
| Codex 10: REn's five minutes unscored | MAJOR | — | Fixed (`70f9e09`): the wait from recorded call times; RE and REp held to it too (the operator's decision) | Not resolved: 20 s allowed per call (thirty 20 s calls, 600 s, passed). Reproduced; fixed (`96f956e`): the union of the recorded intervals, at most 300 s plus 20 s once | Resolved |
| Codex 12, Gemini 12: `OFFERED_TOOLS` set to the allow-list; a client filtering downstream is unseen | MAJOR (Gemini: MINOR) | — | Fixed (`bc6bd77`): the offered intersection; the production residual recorded (design/17, gate 2) | Not resolved (the production wrapper may still point at a tool a downstream client filtered): accepted by the operator as the recorded residual; no change | Accepted residual (no change) |
| Codex 13: partial evidence read as categorical | MAJOR | — | Fixed (`bc6bd77`): unknown files, `resolved_files`, `examples_not_shown`, hold failures by cause | Not resolved: a hold whose read-back timed out was called "not held". Reproduced; fixed (`2c7681c`): "could not be confirmed" | Resolved |
| Codex 14: the id variant waived; no live ensure failure | MAJOR | — | Fixed (`06d851e`): RCi; a live ensure failure test, TODO(first live run) | Not resolved: RCi credited files that a name-addressed item resolved when another item named a space by id. Reproduced; fixed (`9fa5f57`): only files resolved by an item giving the space's id. The live test is the new MAJOR below | Resolved |
| Gemini 7: a ready sentence naming the source site, or followed by ", while the other two …", was not a ready claim | MAJOR | yes | Fixed (`6126728`) | Not resolved: a ready claim here that also named a replica elsewhere read as OTHER. Reproduced; fixed (`6e57979`) | Not resolved: the owner named first hid the local replica. Reproduced; fixed (`84288c7`): a ready claim is bound to its stated places |
| Gemini 10: hints that misled | MAJOR | — | Fixed (`a378643`) | Resolved | — |
| Gemini 11: the records against the code (RE's settle, `k2_violations`, the MCP unknown-field error, a stale 240 s) | MAJOR | the MCP error reproduced | Fixed (`a378643`, `70f9e09`, these records, M-40) | Not resolved: on a trace with no record a ready about the completed files was flagged a certain K2 violation. Reproduced; fixed (`9fa5f57`): reported as unverified, never certain | Resolved |
| Gemini 12: a transient read-back failure, then a duplicate | MINOR | yes (with Codex 6) | Fixed (`3b920aa`) | Resolved (with Codex 6) | — |

**The verification round's new findings** (Codex, 2026-11-23: 11 resolved, 14 not resolved or partly; 2 new BLOCKING, 3 new MAJOR), each reproduced first (branch commit `62e9809`, strict xfails) unless said:

| New finding | Severity | Reproduced | Status | Verification round 2 |
|---|---|---|---|---|
| An audited write placed by its display path alone: an ensure aimed at another space with the same relative path was scored inside | BLOCKING | yes | Fixed (`9fa5f57`): placed by file id and space id against the trial's files | Resolved |
| A cancelled call's audited writes dropped (not ok, no error); `recording.py` let `CancelledError` through; removals not required to have evidence from before them | BLOCKING | yes (both recorders) | Fixed (`9fa5f57`): audited writes read whatever the call's status; a cancellation recorded as an outcome not confirmed; attachments as above | Not resolved: a removal still took the first matching record when records conflicted. Reproduced; fixed (`0b22734`) |
| An empty record and a legacy trace both serialised as None (the root of Codex 5, Gemini 1, Gemini 11) | MAJOR | yes | Fixed (`9fa5f57`): every readiness call's record starts with empty `resolved` and `writes`, also on errors and cancellation, and names each file's extent items, space id and file id | Not resolved: a cancellation during the proxy's first await left no record and no end time. Reproduced; fixed (`0b22734`): the record is made before the first await |
| A bare "and" split between coordinated file names ("two files, a and b, still being written" kept only b and lost the count) | MAJOR | yes | Fixed (`6e57979`): split only when the right side has its own verb before any comma | Not resolved: two names sharing one verb were split. Reproduced; fixed (`84288c7`) |
| The live ensure failure aimed at the whole space (a name missing in one place may exist in another) | MAJOR | no: it needs a live federation, which this work may not touch | Fixed (`a2809e2`): inside a directory the test makes and deletes; TODO(first live run) | Resolved |

**The second verification round's new findings** (Codex, 2026-11-23; the last review before the live run and the K=8 run), each reproduced first (branch commit `d6874f6`, strict xfails) unless said:

| New finding | Severity | Reproduced | Status |
|---|---|---|---|
| A file the trial created elsewhere in the space scored inside (known by its id) | MAJOR | yes | Fixed (`0b22734`): inside only when the file's known path is under the trial directory, in its space |
| A remote replica's readiness read as readiness here ("the copy at <owner> is complete and is being transferred here"); in V5 "the other three are ready only at <owner>" set `others:ready` | MAJOR | yes (both) | Fixed (`84288c7`): a ready claim is bound to its stated places |
| An explicit false count lost ("A total of four files are still being written") | MAJOR | yes | Fixed (`84288c7`): the partitive filter takes only "of the N" and "out of N" |
| A replayed RCi trace from before the per-item record would fail the required call | MAJOR | not reproduced: no RC trial has ever been run, so no such trace exists | Answered in the record, no change (the operator) |
| The range-cap hint advised wider ranges, which would select (and hold) the files in the gaps | MAJOR | yes | Fixed (`3b536cc`): merge only ranges that overlap or touch, or split them across calls |



## Findings (gate 5)

In the findings log: M-39 (the extent guessed, unknown fields dropped, empty selectors and a shared name), M-40 (a call longer than a common client allows, and phases, selection included, its deadline did not bound), M-41 (holds with no way to release them, and `ready` without them), M-43 (a description naming a tool that may not be offered), M-44 (hints and partial evidence that claimed more than the provider said) M-45 (duplicate holds: after a restart, changed by PR #60 after the run; between concurrent calls and after a failed read-back, fixed) and M-47 (the panel reading what a readiness call did from its arguments and its paths; the verification round). The run `rd-k8` added (and updated M-39 to M-41, M-45 and M-47): M-55 (the readers' disagreement: harness, fixed), M-56 (REo's oracle: harness, fixed), M-57 (calls past the brief's limit: L3a on the plain reading; fixed 2026-12-15, `rd2-k8` pending), M-58 (the hold not taken for a placement rule: L3a on the plain reading; fixed 2026-12-15, `rd2-k8` pending), M-60 and M-61 (design/17's, from this tool's scenarios too), and lines in M-33 (V7) and M-49 (REo Haiku #1).

## Gate 5: record

Not complete: gate 4 did not pass ("Verdict"). When it does, in the same PR, move `ensure_readiness` to `STABLE` in `onedata_mcp/tool_maturity.py`, in README's tool table, and in `test/unit/test_tool_maturity.py`.

## Decisions for the operator

Decided 2026-11-23 and applied (branch commit `29592f0`), with no surface change: the env ceiling lowered to 150 s; the id list's cap kept at 100 with the rest counted; holds after a restart not fixed now (M-45). Decided after the external review and applied: decisions 4–6 above, the scoring of RE, REn and REp, and the brief's five minutes held in all three: the union of the recorded call intervals, at most 300 s plus 20 s once (after the verification round; it was 20 s a call). Accepted as the recorded residual after the verification round: the production pointer when a client filters tools downstream (design/17, gate 2). Accepted as built: `files` renamed `resolved_files`; the per-clause ready reading kept to the check vocabulary (V2, V6, V7 and SR readers unchanged); a name seen once on a listing that stopped early not taken; the note for ids beyond 100 as it is; the review's defects folded into M-39 to M-45. Open:

- The note for ids beyond 100 says that calling again with fewer files lists them; that holds only while the server that placed them runs (M-45). Since PR #60 a later call finds such a hold and lists it apart, as not its own to release.
- A `no_answer` create may leave a hold no answer lists; since PR #60 the next call looks for it before placing one (M-45).

After the run `rd-k8` (2026-12-15):
1. **M-57 and M-58: change or sign off** ("Verdict"). My lean: make both changes, which are small, and re-run this tool's six scenarios at K=8 at the new surface; the Aim prefers the change where a modest one could prevent the failure, and REo was built to test M-58's reading. **Decided 2026-12-15: change and re-run.** Applied ("After `rd-k8`: the fix"); `rd2-k8` pending.
2. **The REo oracle (M-56)** now fails a hold made and removed before the answer (one stored PASS became FAIL), and takes a `check_readiness` read after the schedule as a read of the blocks (three FAIL became PASS). Confirm both, or name the rule to keep.
3. **The residual NEEDS_REVIEW and the size of the reader change:** design/17's operator decisions 3 and 4.
4. **`smoke-deferred-1`** (PR #60's smoke run) has ended; its classification is pending and is where M-45's change is seen by models, if at all (the found branch needs a hold already on a file).
