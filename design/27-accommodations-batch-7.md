# Accommodations, batch 7: the same unmeetable rule refused, two transfers of one second, a graceful restart, and a pinned QoS counter

Status: built 2026-12-21 on branch `feat/accommodations-batch-7`, from master `ce8a348` (#95, phase B's round 2 classified), in code, unit tests and records. One live test was run: the gated live QoS test (`make valfed-qos-live`, in `omcp-live`, 5 of 5 in 44 s), extended for change 1. No container was restarted, and no model was called. The external review is recorded below ("External review").

**Phase B of the evaluation design (design/23).** The principle is design/10's "Aim". Structural changes are preferred: the server takes the step, or it states a fact it has checked. Model-facing text stays minimal; no parameter is added, and no result, refusal or description names another tool (M-76, M-79, M-81, M-82). Nothing is remembered between calls: the project stopped cross-call accounting after four failed designs (`research/mcp-design-insights.md`, sections 3.2 and 3.9). Batches 4 to 6 (design/24 to design/26) set the form.

## The changes

| # | Finding | Tool or area, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-105 (C-141) | `add_file_qos_requirement`, stable | a requirement identical to one already set on the file (the same expression after 25.0's normalisation, and the same copies) is refused when that one cannot be met | behaviour (a refusal) | unchanged |
| 2 | M-106 (C-142) | ST4's fixture (harness) | two transfers that ended in the same second are accepted in either order; a second apart stays strict | harness | none |
| 3 | M-106 | `list_space_transfers`' `file`, stable | transfers scheduled in the same second follow in a fixed order (one not finished first, then the later finish, then the id) instead of the order the scan met them in | behaviour (order) | unchanged |
| 4 | Onedata finding 28 (C-143) | the validation federation's tooling | `make valfed-restart`; each provider's QoS traverse slot counter in `make valfed-status`, and a pinned one stops `make valfed-check` | tooling | none |
| 5 | Onedata finding 28 | the Onedata findings log | the entry, and finding 27 extended with 25.0's printing rules | record | none |

Assessed, not built (section 5): whether the server should say anything when a rule it waited on stays `pending` with no transfer (M-107). No tool is renamed, and no description, input schema or annotation changes. Changes 1 and 3 change a stable tool's behaviour, so each owes a K=3 smoke re-run of the tool's scenarios (design/10, "Staying stable"; "Validation plan").

## 1. The same unmeetable rule again (M-105)

**The finding.** In phase B's round 2 two of Bielik-11B-v3.2's eight PP-A5 trials ended at the 40-round cap. After one refused expression, each added rules in a loop: #0 77 calls alternating `geo=EU & providerId=<one provider>` for one copy, #1 75 calls with `geographic_region=EU & providerId=<one provider>`. Every call was answered with M-93's note that the storages cannot meet the rule, and every call created a requirement, leaving some 75 rules on each file that no storage can meet. M-93's loop moved from reading the status to adding the rule, and each repeat now left state behind.

**The change (`onedata_mcp/api/qos.py`, `add_qos_requirement(refuse_unmet_duplicate=True)`, which the MCP tool alone sets; `_same_requirements`, `duplicate_refusal`).** Before the rule is created, after `providerId=` operands are checked as before:

1. **Read the file's requirements.** One read of the file's QoS summary (`GET /data/{id}/qos/summary`). When it lists any, the tool reads the records of at most 20 of them (`GET /qos_requirements/{id}`, at most 8 at once), the summary's `impossible` ones first, then by id. The summary lists inherited requirements too; only a record whose `fileId` is this file (compared without regard to case) counts. The whole look-up is cut off after 5 s.
2. **Find the same requirement.** The same number of copies (`replicasNum`, an integer), and the same expression after Onedata 25.0's normalisation (`qos_expression.same_expression`, below).
3. **Decide whether it can be met.** Only when such a requirement is found, M-93's evaluation of the expression is made (one request, cut off after 5 s, as in batch 6). The count decides when the evaluation gives one: fewer matching storages than copies refuses, and enough adds the rule even when the old one reads `impossible` (its storages may have changed since). Only when the evaluation gives no count does the old requirement's own status decide: `impossible` refuses. A duplicate added a second ago can still read `pending`, as Bielik's did, so the status alone would miss the loop.
4. **Refuse, or add as before.** The refusal is raised before anything is created, as the `providerId=` refusal is:

       Nothing was added: this file already has the same requirement, and it cannot be met: its expression matches 0 storages of the space, and it asks for 1 copy.
       Nothing was added: this file already has the same requirement, and it cannot be met: its status is impossible.

   It names no tool and no requirement id, and holds neither "transfer" nor "fulfilled" (PPAM's P3 reads either word as the rule's effect; a test). Its second half is M-93's fact, worded as in the note.

**25.0's normalisation (`onedata_mcp/api/qos_expression.py`).** 25.0 stores an expression parsed and printed again: `GET /qos_requirements/{id}` answers `qos_expression:to_infix` of the parsed tree (`qos_rest_translator.erl`), so comparing the sent strings finds nothing (Onedata finding 27). The module mirrors op-worker's tag `25.0`: the leex scanner (`qos_expression_scanner.xrl`: the longest match wins and the earlier rule on a tie; quotes and `%` comments skipped; a key or value may hold spaces and hyphens inside), the yecc grammar (`qos_expression_parser.yrl`: the three operators share one precedence and group from the left, so `a & b | c` is `((a&b)|c)`), and `to_infix` (each operator node in parentheses unless both sides are bare words, as `anyStorage|anyStorage`). Readiness's comparison (`_canonical_expression`) strips all whitespace and one bracket level: enough for its own two forms, but it would take `site=New York` for `site=NewYork`, so it is not reused.
- **Errs towards "different".** A number written with a fraction or an exponent (printed by 25.0's JSON encoder, whose float format is not mirrored), or anything the grammar refuses, has no stored form, and such an expression is never "the same", not even as itself. It is then added as before, and Onedata refuses an invalid one as before.
- **Checked live.** The live QoS test (2026-12-21) added `geo=EU & anyStorage | geo=PL` and read back `((geo=EU&anyStorage)|geo=PL)`, the mirror's form. With finding 27's two-operand form, that is the evidence of 25.0's printing; the rest follows the source and is pinned by unit tests.

**What is never refused.** A meetable duplicate (the count shows enough storages), a requirement that differs in copies, provider, operand order or grouping, one inherited from a directory, and any duplicate whose state cannot be told: a summary or record that cannot be read or is not an object, an evaluation that fails with no `impossible` status to fall back on, or a look-up cut at its bound. A missed refusal costs what it cost before (one more dead rule); a wrong refusal would hide a meetable rule.

**Nothing is remembered.** The state read is Onedata's: each call reads the file's requirements again. Bielik's alternating pair would be refused from the third call on, each later call creating nothing.

**Cost.** One summary read on every call. The records are read only when the file has requirements, the count only when an identical one is found, and then it is not made again after the creation (the post-creation note and status read use it). In the live test the refused call answered at once.

**Why it is structural.** The server reads the state the repeat would add to and refuses on a checked fact; no note is reworded.

**The harness readers.** A refused call is a failed `add_file_qos_requirement` after the first, successful one. PPAM's A5 and P3 find their rule-adding call among every call, as before (`find_calls`), and the corrected layer's ninth and tenth fixes read a successful call's status or note. A paired test runs A5 and P3, both layers, with zero, one and two refused repeats after a successful first call, and every verdict is unchanged. No fixture places a rule that a scenario's expected route adds again: PP-P2 pre-places an `impossible` rule, but P2 asks to find it, not to add one.

## 2. Two transfers that ended in the same second (M-106)

**The finding.** 25.0 lists a space's ended transfers newest first, but those that ended in the same second by transfer id: a transfer's link key is the inverted timestamp followed by the first characters of its id (`transfer_links:link_key/2`, op-worker `25.0`). ST4's fixture makes two small copies in turn and waited until the local provider listed them "among the first 10 ended transfers of the space, newest first", in the strict reverse of their making. Two copies ending in one second could be listed in the other order, and the build then timed out (a RESET_FAIL, never a model's failure).

**The change to the fixture (`benchmark/k2val/fixtures.py`, `_wait_transfers_listed`, `_newest_first_but_same_second`).** Both transfers must still be among the first 10 ended ones. A listing in the reverse order of making passes as before, with no time read. Another order passes only when every pair out of that order ended in the same second (`finishTime`, as the local provider gives it); a pair a second apart, or a finishTime that is not a number, keeps the wait going. The order listed is recorded in the fixture (`transfers_listed`).

**The oracle and readers: no order assumed.** ST4's oracle reads the set of ids the answer gives (`read_transfer_ids`) and passes exactly the asked file's transfer. Its required check asks for a successful listing that holds the id and a read of that transfer (`get_transfer`, or the listing given the file). ST4i is given the transfer's id and reads `get_transfer`; its fixture has no listing wait. After a same-second pair the first id listed may be the asked file's. The strict order guaranteed that the first id listed was the wrong answer; that property is gone in such a trial, but the required read stays. A paired test: a model that answers the first id listed after a same-second pair gives the right id and still fails, `required_call_missing`, and one that reads the transfers passes.

**PP-P4 keeps its strict check (`ppam_fixtures._transfers`).** P4's answer is the most recent transfer of the file. Its fixture waits for each transfer to end before making the next, but two can still end in one second, and then there is no most recent one at the provider's resolution. Such a build stays a RESET_FAIL rather than a trial scored on an ambiguous answer (a comment there says so).

**`list_space_transfers`' own "newest first" (`onedata_mcp/api/transfers.py`, `_newest_first`).** The claim appears only for the file filter (M-77): its description ("list only the transfers of this file, newest first") and its note ("The transfers of …, newest first: …"). It does not rest on 25.0's order: the server sorts the file's transfers by schedule time itself (`_when`), so 25.0's same-second id order reaches the answer only between transfers scheduled in the same second, equally new to the second the provider records. The claim holds. Ties used to keep the order the scan met them in (waiting, then ongoing, then ended, each as listed). They now follow a fixed order, one not finished yet (no positive `finishTime`) first, then the later finish, then the id, the order 25.0's own listing gives one second. This is the server-side sort the brief preferred, as the deciding keys. No text changes, so no surface moves: a sentence naming same-second ties would move every set that offers the tool.
- Why not the id alone: for an ended pair of one second, the id order agrees with 25.0's link key, which is what P4's fixture checks.
- Paired tests: a same-second pair in either scan order answers in one order; scheduled in one second, the later finish first; an unfinished one before an ended one. The paired negative: transfers scheduled in different seconds keep the schedule order, even against 25.0's finish order.

## 3. `make valfed-restart`, and the slot counter in `valfed-status` and `valfed-check`

**Why.** The providers' memory grows with uptime. One op_worker was killed by its container's memory limit, and after each provider's first op_worker restart its QoS traverse pool stopped starting tasks (Onedata finding 28). The providers are to be restarted gracefully between long runs, never during one.

**What `valfed-restart` does (`benchmark/valfed/valfed.py`, `restart`).**
- Refused while `$VALFED_HOME/HOLD` exists (the guard stops the whole stack then), and checked again before each provider; it never creates HOLD. Refused above the host's load limit (the driver's `guard`), or when a provider's container is missing. The services must be the layout's.
- Restarts the two providers in the layout's order, one at a time: `docker restart -t 120`, the core's `stop_grace_period`, so op_worker gets 120 s to stop. The Onezone is not restarted. After each start the CPU caps are applied again.
- Waits for each one to report healthy (`wait_restarted`): its `StartedAt` changed, running, and Docker's health `healthy`, within 900 s (the healthcheck's `start_period`). The core's `start.sh` removes the readiness marker before every start, so a restarted container cannot look healthy before it is. A provider that does not come back stops the command and the next is not restarted. A failed `docker restart` is followed by `docker start`, so no provider is left stopped. It never takes the stack down: unlike `wait_healthy`, it calls neither `take_down_for_load` nor `down`.
- Then probes each provider and resets a pinned counter (below).

**The probe (`probe_pool`).** Two `docker exec <container> bash -c <script>` calls (an argv list, no host shell, 90 s each), with the scripts the operator ran on 2026-12-21:

    . /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms datastore_model get "#{model => traverse_tasks_scheduler}. <<\"qos_traverse\">>."
    . /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms traverse_task_list list "<<\"qos_traverse\">>. ongoing."

The first gives the scheduler record, `{traverse_tasks_scheduler, <<"qos_traverse">>, OngoingTasks, #{Node => N}, Limit, NodeLimit, Groups, Nodes}` (cluster-worker's record, at op-worker 25.0's pin). The second gives the pool's ongoing tasks, `{ok,[],#{}}` when there are none (the coordinator read it live on vistula-dc, 2026-12-21). A counter is **at its limit** when the scheduler's own test for starting a task fails (`OngoingTasks < Limit andalso NodeTasks < NodeLimit`, `increment_ongoing_tasks_and_choose_node`). It is **pinned** when it is at its limit and the listing parses as empty. Anything that does not parse is "not read", never "not pinned"; a record that counts another node than `op_worker@node1.<provider>.<domain>` is not read either. A counter at its limit whose listing cannot be read is reported, never reset.

**The reset (`reset_if_pinned`).** A pinned counter is read again 10 s later and reset only if still pinned, with the operator's command for the provider's node, whose name is checked against `op_worker@[A-Za-z0-9.-]+` before it goes into the script:

    . /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms traverse_tasks_scheduler reset_node_ongoing_tasks "<<\"qos_traverse\">>. 'op_worker@node1.<provider>.omcp-val.test'."

Then it probes again and prints the state.

**`valfed-status` and `valfed-check`.** `valfed-status` prints one line per provider: `ok (N of 10 slots taken, …)`, `at its limit (…), K tasks ongoing: busy`, `AT ITS LIMIT (…); its ongoing tasks could not be read`, `PINNED (…, nothing ongoing): new QoS requirements stay pending; make valfed-restart resets it`, or `not read (…)`. A probe that fails never fails the command. `valfed-check` prints the same lines before building any fixture, and stops with an error when a counter is pinned: every fixture that waits for a QoS rule would time out (as on 2026-12-21). Busy or unread, it goes on.

**What is verified, and what is not.** The probe's and the reset's scripts are the operator's verified commands; the tests compare them byte for byte. The ongoing listing is verified live when empty. A non-empty listing (`{ok,[<<"id">>,…],#{…}}`; any task id counts as ongoing) has no live sample, since nothing has been ongoing since the reset, so its parser is tested on fakes only. The restart was not run: it is tested with a fake for `docker exec` and the Docker CLI, and its first real run is the operator's. Documented in `benchmark/valfed/README.md` ("Restarting the providers between long runs") and design/10, "Test environment".

## 4. The Onedata finding (number 28)

`research/empirical-onedata-25.0-findings.md`, entry 28: "QoS requirements stay `pending` forever: the QoS traverse pool's slot counter is pinned at its limit". It records what was observed (pending requirements, no transfer, a 404 audit log, nothing logged, plain replication and dbsync working), the cause (`ongoing_tasks` 10 of 10 with nothing ongoing on both providers, some 135 tasks queued, most for deleted files), the trigger as a hypothesis, the fix (`reset_node_ongoing_tasks`), the same-second listing as related, and what it means for the MCP server. The limit of 10 is the pool's default master-jobs limit (`qos_traverse_master_jobs_limit`, `qos_traverse.erl`). Entry 27 gains 25.0's printing rules from the source and the live nested form.

## 5. Assessed only: a rule still `pending` with no transfer (M-107)

**The question.** Should `add_file_qos_requirement` say anything when the rule it waited on (M-99's bounded wait, at most 30 s) is still `pending` and no transfer was created?

**What the server could check, and what each would establish.**
- **The slot counter:** the cause on 2026-12-21. It lives in the provider's datastore, and no REST call returns it. The server cannot see it.
- **The file's transfers.** "No transfer of this file yet" needs the space's transfers read: M-77's scan reads up to 1,000 transfers within 60 s, too costly inside a call that may already have waited 30 s. Even when read, no transfer within 30 s is also ordinary queueing behind other traverses on a loaded provider, so it does not separate the two states.
- **The requirement's audit log** (`GET /qos_requirements/{id}/audit_log`, one request). It answered 404 at the target provider in the incident, but what it answers for an ordinary pending requirement in its first seconds was not measured, so a 404 is not yet evidence of anything.
- **The file's distribution at the target:** whether the data are already there, which reads `pending` too (finding 16). It is a different case, and saying it would be advice about the next step.

**What a sentence would cost.** Any wording with "transfer" in it is read by PPAM's P3 as the rule's effect, and models echo a tool's words. A sentence on pending-without-transfer is also unvalidated: on this federation's small files the bound's `pending` is not reached (round 2: every one of the 85 status reads `fulfilled`, within 15 s; design/26). Only the pinned state itself would draw it.

**Recommendation: no change.** The wait already states what it read ("Its status, read 29.6 s after it was added, is still pending."), a fact and no more. The cheap reads do not tell the pinned state from queueing, and the true cause is invisible to the server. The detection belongs on the operator's side, where it now is (section 3). If the bound's `pending` is ever drawn in a run: first measure live what the audit log answers for an ordinary pending requirement; only if it reliably separates the two states would one read of it at the bound be a checked fact to state, worded without "transfer". Recorded as M-107 (Not changed) and C-143.

## Tests

Each change's tests were written against the recorded forms and seen failing on master's code, `git archive` of `origin/master` with the new test files copied in; the paired negatives passed on both.

- **M-105** (`test/unit/api/test_qos_same_unmet.py`, 73 cases; the module failed at collection on master's code, which has no `qos_expression`):
  - **The normalisation, 43 cases.** Finding 27's form; single operands; spaces, quotes and comments; left grouping for all three operators; explicit grouping kept; bare-word pairs without parentheses; strings with spaces and hyphens inside; integers; a leading-zero value as a string; a longer string beating the keyword. Printing a printed form gives itself. Fifteen forms with no stored form: empty, `==`, a missing side, a trailing operator, unbalanced brackets, floats, a comparator with a string, `key=anyStorage`, two comparisons with no operator, `!=`, None, a number. Six pairs that are not the same: a space inside a value, another provider, operand order, grouping, case, `anyStorage` against `anyStorage|anyStorage`.
  - **Refused.** Bielik #0's repeat by the count, with the exact requests; its alternating pair, each refused, nothing created; two copies refused; the status decides with no count; the file id's case; one unreadable record does not hide another; the impossible ones read first and at most 20.
  - **Added as before.** A file with no requirement costs one summary read; a meetable duplicate is added and counted once; the count over an old `impossible`; a pending duplicate with no count; seven records that are not the same (copies, a non-integer, inherited, another provider, another order, another expression, none) with the evaluation after the creation as before; five unreadable summaries; an unreadable record; a hung look-up cut; an expression the check does not understand reads nothing first; without the flag nothing is read first.
  - **Text, tool and harness.** The refusal's words (no tool, id or P3 word); through MCP, the refusal and the unchanged input schema and description; A5 and P3 verdicts, both layers, unchanged with refused repeats.
  - **Updated.** Four existing MCP-path tests now answer the new summary read (`test_qos_status_wait.py`, `test_qos_unmet.py`, `test_qos_wrapper.py`, and `test_path_resolver.py`'s expected requests).
- **The order of one second** (`test/unit/api/test_transfers_of_file.py`, 6 cases; 2 failed on master's code, the paired negatives passed).
- **ST4's fixture** (`test/unit/k2val/test_stable_scenarios.py`, 15 cases; 12 failed on master's code). A same-second pair listed by id builds and is recorded. A pair a second apart listed oldest first never reaches a model. Newest first builds and is recorded. Ten cases of the order rule: three transfers, missing finish times, booleans, mixed int and float. A model answering the first id listed fails the required read. A model reading the transfers passes. The fake federation gives `finishTime` only when a test asks (`FakeFed.finish_time`), so the existing tests are unchanged.
- **The restart and the probe** (`test/unit/test_valfed_restart.py`, 37 cases; failed on master's code):
  - **Scripts.** The three scripts equal the operator's commands byte for byte; four unsafe node names are refused; `docker exec` gets an argv list with a timeout and fails loud.
  - **Parsers.** The record is read in both print forms; four outputs that are not the record are errors; the ongoing listing is read, `{ok,[],#{}}` as none.
  - **Probe and reset.** Eight probe states, only the finding's marked pinned. A pinned counter is read again and reset with the operator's command. No reset when the second read is not pinned, and none for a busy or unread counter.
  - **`status` and `check`.** `status` reports, and survives a failed probe. `check` stops before its fixtures on a pinned counter and goes on when busy or unread.
  - **The restart.** The providers go one at a time, the Onezone untouched, with caps after each start and a reset of the pinned one only. Refused while held, never making HOLD. It stops when HOLD appears, and when a provider does not come back. A failed restart is followed by `docker start`. A missing provider is refused. The health wait needs a new start. The make target exists.
- **Live** (`test/live/test_qos_live.py`, one new case; `make valfed-qos-live`, 5 of 5 in 44 s). The unmeetable nested rule is added with M-93's note and stored in the mirror's form. The same rule in another spelling is refused, the summary unchanged. A meetable duplicate (`anyStorage` twice) is added both times.

## Surfaces

Recomputed with the harness's renderer (`make k2val-surfaces PANEL=1`) and `make -s tools-manifest | sha256sum` (no `ONEDATA_MCP_TOOLS`). No description, input schema or annotation changed, and no set moved: K1 `a5dbe4be…`, K2 `8aa9fa19…`, RC_TOOLS `1f5cd733…`, PPAM's A5 `6e296b29…` and P3 `3f66ac2b…`, the default list `bfb1ba23…`, and every other set as batch 6 recorded them (design/26, "Surfaces"). `benchmark/k2val/surfaces.py` is not changed.

## Validation plan

After round 2's resumes (design/23, "For the operator", 4), never beside a run of the same config. The server is this batch's tree; round 2's plan (`round-2.toml`, batch 6's tree) is not changed, so these are new runs, or a round of their own:

    # M-105 on the family and scenario it was recorded on, at K=8 as round 2 ran it: 8 trials.
    id = "b7-bielik-a5"
    configs = ["bielik"]
    scenarios = ["PP-A5"]
    k = 8

    # The stable tools' smoke (design/10, "Staying stable") and ST4's fixture, on the smoke set at
    # K=3: add_file_qos_requirement (ST1, PP-A5, PP-P3); list_space_transfers (ST4, PP-P4); ST4i
    # for the fixture fix. 6 scenarios x 3 configs x 3 = 54 trials.
    id = "b7-smoke-1"
    configs = ["haiku-low", "nanbeige", "inkling"]
    scenarios = ["ST1", "ST4", "ST4i", "PP-A5", "PP-P3", "PP-P4"]
    k = 3

If a later round runs PPAM's 18 scenarios at K=8 on this batch's tree, the PP repeats of `b7-smoke-1` are dropped, as design/23 drops them. Each change is read against round 2 (`ppam-b2-<config>`, `b6-smoke-1`), trial for trial:

| # | Measured on | What to read |
|---|---|---|
| 1 (M-105) | PP-A5 (`b7-bielik-a5`); ST1, PP-A5, PP-P3 (`b7-smoke-1`) | Bielik's repeats refused from the third call, and the rules left on each file (A5's federation reads them) against round 2's ~75; trials ended at the round cap against 2 of 8. The residual: a model that varies the expression (another provider, `geographic_region` for `geo`) adds one new rule per variant, which is not refused. On the smoke set no refusal is expected (no repeat seen there); ST1 and P3 read as before. |
| 2 (M-106) | ST4, ST4i (`b7-smoke-1`) | no ST4 build lost to the listing's order (RESET_FAIL "newest first"); the recorded `transfers_listed` for how often a same-second pair occurred; ST4 answers judged as before |
| 3 (the order) | ST4, PP-P4 (`b7-smoke-1`) | the filtered listing's order of a file's transfers; P4 reads the newest as before |
| 4 (the tooling) | the operator's first `make valfed-restart` | both providers restarted and healthy; each counter's line; a reset only when pinned |

**The coverage to expect, stated plainly.** M-105's refusal is drawn only by a repeat of an unmeetable rule on the same file: Bielik in A5 drew it in 2 of 8 trials, and no smoke config repeated a rule in round 2, so on the smoke set it is likely NOT VERIFIED (the live test shows it works on 25.0). The fixture change is drawn whenever ST4's pair ends in one second; how often that happens is what `transfers_listed` will show. The new order of one second is drawn only when a file has two transfers scheduled in one second, which no fixture makes: unit tests only.

## External review

To be recorded after the review (Gemini 4 Neon XHigh, jailed, gate-only pass first).

## Records

The findings log: M-105 reads "Fixed (batch 7, design/27); pending validation", with a "Fix (batch 7)" paragraph; the new M-106 (ST4's fixture, Fixed, pending validation) and M-107 (a rule left pending with no transfer, Not changed, the assessment above). The catalogue: C-141 Fixed (batch 7), the new C-142 (theme 11) and C-143 (theme 12), and the counts recounted from the Decision fields (143 entries: 98 fixed since PPAM, 15 in the snapshot, 22 not changed, 8 open). The Onedata findings log: entry 28, and entry 27 extended. `research/mcp-design-insights.md`: section 3.2 gains the state-over-note lesson, and section 4.3 the two fixture lessons. design/10's "Test environment" and `benchmark/valfed/README.md` gain the restart.
