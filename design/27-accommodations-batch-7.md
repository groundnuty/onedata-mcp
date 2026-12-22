# Accommodations, batch 7: the same unmeetable rule refused, two transfers of one second, a graceful restart, and a pinned QoS counter

Status: built 2026-12-21 on branch `feat/accommodations-batch-7`, from master `ce8a348` (#95, phase B's round 2 classified), in code, unit tests and records. One live test was run: the gated live QoS test (`make valfed-qos-live`, in `omcp-live`), extended for change 1. It passed 5 of 5 in 44 s before the external review, and 5 of 5 in 34 s again at the tip after its fixes (`e87ef10`). No container was restarted, and no model was called. The external review is recorded below ("External review").

**Phase B of the evaluation design (design/23).** The principle is design/10's "Aim". Structural changes are preferred: the server takes the step, or it states a fact it has checked. Model-facing text stays minimal; no parameter is added, and no result, refusal or description names another tool (M-76, M-79, M-81, M-82). Nothing is remembered between calls: the project stopped cross-call accounting after four failed designs (`research/mcp-design-insights.md`, sections 3.2 and 3.9). Batches 4 to 6 (design/24 to design/26) set the form.

## The changes

| # | Finding | Tool or area, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-105 (C-141) | `add_file_qos_requirement`, stable | a requirement identical to one already set on the file (the same expression after 25.0's normalisation, and the same copies) is refused when that one cannot be met | behaviour (a refusal) | unchanged |
| 2 | M-106 (C-142) | ST4's fixture (harness) | two transfers that ended in the same second are accepted in either order; a second apart stays strict | harness | none |
| 3 | M-106 | `list_space_transfers`' `file`, stable | transfers scheduled in the same second follow in a fixed order (one not finished first, then the later finish, then the id) instead of the order the scan met them in | behaviour (order) | unchanged |
| 4 | Onedata finding 28 (C-143) | the validation federation's tooling | `make valfed-restart`; each provider's QoS traverse slot counter in `make valfed-status`, and a pinned one stops `make valfed-check` | tooling | none |
| 5 | Onedata finding 28 | the Onedata findings log | the entry, and finding 27 extended with 25.0's printing rules | record | none |
| 6 | M-31 (C-33) | `schedule_file_replication`, stable | batch 6's change 3 reverted: the refusal of a target that is no provider's id or name lists the space's providers with their ids again, as before batch 6 | refusal text (restored) | unchanged |

Assessed, not built (section 5): whether the server should say anything when a rule it waited on stays `pending` with no transfer (M-107). No tool is renamed, and no description, input schema or annotation changes. Changes 1 and 3 change a stable tool's behaviour, so each owes a K=3 smoke re-run of the tool's scenarios (design/10, "Staying stable"; "Validation plan"). Change 6 restores the text measured before batch 6, and SR1n joins the smoke run.

## 1. The same unmeetable rule again (M-105)

**The finding.** In phase B's round 2 two of Bielik-11B-v3.2's eight PP-A5 trials ended at the 40-round cap. After one refused expression, each added rules in a loop: #0 77 calls alternating `geo=EU & providerId=<one provider>` for one copy, #1 75 calls with `geographic_region=EU & providerId=<one provider>`. Every call was answered with M-93's note that the storages cannot meet the rule, and every call created a requirement, leaving some 75 rules on each file that no storage can meet. M-93's loop moved from reading the status to adding the rule, and each repeat now left state behind.

**The change (`onedata_mcp/api/qos.py`, `add_qos_requirement(refuse_unmet_duplicate=True)`, which the MCP tool alone sets; `_same_requirements`, `duplicate_refusal`).** Before the rule is created, after `providerId=` operands are checked as before:

1. **Read the file's requirements.** One read of the file's QoS summary (`GET /data/{id}/qos/summary`). When it lists any, the tool reads the records of at most 20 of them (`GET /qos_requirements/{id}`, at most 8 at once), the summary's `impossible` ones first, then by id. The summary lists inherited requirements too; only a record whose `fileId` is this file (compared without regard to case) counts. The whole look-up is cut off after 5 s.
2. **Find the same requirement.** The same number of copies (`replicasNum`, an integer, not a boolean or a float), and the record's expression, exactly as 25.0 printed it, equal to the sent expression in 25.0's printed form (`qos_expression.stored_form`, below). The record's string is never parsed again: 25.0's printing is not always read back to the tree it came from (the external review).
3. **Decide whether it can be met.** Only when such a requirement is found, M-93's evaluation of the expression is made (one request, cut off after 5 s, as in batch 6). The count decides when the evaluation gives one: fewer matching storages than copies refuses, and enough adds the rule even when the old one reads `impossible` (its storages may have changed since). Only when the evaluation gives no count does the old requirement's own status decide: `impossible` refuses. A duplicate added a second ago can still read `pending`, as Bielik's did, so the status alone would miss the loop.
4. **Refuse, or add as before.** The refusal is raised before anything is created, as the `providerId=` refusal is:

       Nothing was added: this file already has the same requirement, and it cannot be met: its expression matches 0 storages of the space, and it asks for 1 copy.
       Nothing was added: this file already has the same requirement, and it cannot be met: its status is impossible.

   It names no tool and no requirement id, and holds neither "transfer" nor "fulfilled" (PPAM's P3 reads either word as the rule's effect; a test). Its second half is M-93's fact, worded as in the note.

**25.0's normalisation (`onedata_mcp/api/qos_expression.py`).** 25.0 stores an expression parsed and printed again: `GET /qos_requirements/{id}` answers `qos_expression:to_infix` of the parsed tree (`qos_rest_translator.erl`), so comparing the sent strings finds nothing (Onedata finding 27). The module mirrors op-worker's tag `25.0`: the leex scanner (`qos_expression_scanner.xrl`: the longest match wins and the earlier rule on a tie; quotes and `%` comments skipped; a key or value may hold spaces and hyphens inside), the yecc grammar (`qos_expression_parser.yrl`: the three operators share one precedence and group from the left, so `a & b | c` is `((a&b)|c)`), and `to_infix` (each operator node in parentheses unless both sides are bare words, as `anyStorage|anyStorage`). Readiness's comparison (`_canonical_expression`) strips all whitespace and one bracket level: enough for its own two forms, but it would take `site=New York` for `site=NewYork`, so it is not reused.
- **Errs towards "different".** Some expressions have no stored form, and such an expression is never "the same", not even as itself. It is then added as before, and Onedata refuses an invalid one as before. The forms:
  - a number written with a fraction or an exponent, which 25.0's JSON encoder prints in a float format not mirrored here;
  - anything the grammar refuses;
  - more than 256 tokens (the parser and the printer recurse);
  - since the external review, any tree holding an operator between two bare words (`anyStorage | anyStorage`). 25.0 prints that node without brackets, also inside another operator, so `geo=EU \ (anyStorage | anyStorage)` prints as `(geo=EU\anyStorage|anyStorage)`, which reads back as another tree, and `anyStorage \ (anyStorage | anyStorage)` and `(anyStorage \ anyStorage) | anyStorage` print alike.

  An integer is kept as its digits, which is how 25.0 prints it. The first form called `int()`, which raises past 4,300 digits, and nothing in the check can raise.
- **Checked live.** The live QoS test (2026-12-21) added `geo=EU & anyStorage | geo=PL` and read back `((geo=EU&anyStorage)|geo=PL)`, the mirror's form. With finding 27's two-operand form, that is the evidence of 25.0's printing; the rest follows the source and is pinned by unit tests.

**What is never refused.** A meetable duplicate (the count shows enough storages), a requirement that differs in copies, provider, operand order or grouping, one inherited from a directory, and any duplicate whose state cannot be told: a summary or record that cannot be read or is not an object, an evaluation that fails with no `impossible` status to fall back on, or a look-up cut at its bound. A missed refusal costs what it cost before (one more dead rule); a wrong refusal would hide a meetable rule.

**Nothing is remembered.** The state read is Onedata's: each call reads the file's requirements again. Bielik's alternating pair would be refused from the third call on, each later call creating nothing.

**Cost.** One summary read on every call. The records are read only when the file has requirements, the count only when an identical one is found, and then it is not made again after the creation (the post-creation note and status read use it). The look-up's time comes before the creation, so the status wait's 30 s, counted from the creation, is unchanged.

**Why it is structural.** The server reads the state the repeat would add to and refuses on a checked fact; no note is reworded.

**The harness readers.** A refused call is a failed `add_file_qos_requirement` after the first, successful one. PPAM's A5 and P3 find their rule-adding call among every call, as before (`find_calls`), and the corrected layer's ninth and tenth fixes read a successful call's status or note. A paired test runs A5 and P3, both layers, with zero, one and three refused repeats around a successful first call (answered with its status, or with M-93's note), with and without a poll. Every verdict is the one the trial had without the repeats: A5 passes in both layers; P3 passes in the corrected layer by the ninth or the tenth fix, and as measured only with a poll. The first form of this test compared two FAILs; the external review caught it. No fixture places a rule that a scenario's expected route adds again: PP-P2 pre-places an `impossible` rule, but P2 asks to find it, not to add one.

## 2. Two transfers that ended in the same second (M-106)

**The finding.** 25.0 lists a space's ended transfers newest first, but those that ended in the same second by transfer id: a transfer's link key is the inverted timestamp followed by the first characters of its id (`transfer_links:link_key/2`, op-worker `25.0`). ST4's fixture makes two small copies in turn and waited until the local provider listed them "among the first 10 ended transfers of the space, newest first", in the strict reverse of their making. Two copies ending in one second could be listed in the other order, and the build then timed out (a RESET_FAIL, never a model's failure).

**The change to the fixture (`benchmark/k2val/fixtures.py`, `_wait_transfers_listed`, `_newest_first_but_same_second`).** Both transfers must still be among the first 10 ended ones. A listing in the reverse order of making passes as before, with no time read. Any other order must be one 25.0 gives, or the wait goes on. Every `finishTime`, as the local provider gives it, must say the transfer ended: a positive, finite number. Every pair must be listed with the later finish first. A pair out of the making's reverse must have ended in the same second. The finish-order condition is the external review's: with three transfers, the first form let a later finish be listed last. The order listed is recorded in the fixture (`transfers_listed`) and, since the review, written to the trial's record with the start state (`fixture_baseline.transfers_listed`).

**Which time 25.0 orders by.** The ended link is added with the transfer's `finish_time` (`transfer_links:add_ended/1`, op-worker `25.0`), and the REST detail gives that field as `finishTime` (`transfer_rest_translator.erl`), so the wait compares the field 25.0 orders by. A real detail's `finishTime` was not read live in this batch; if it were absent, the wait would stay strict, as on master.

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
- Waits for each one to report healthy (`wait_restarted`): its `StartedAt` changed, running, and Docker's health `healthy`, within 900 s (the healthcheck's `start_period`). The core's `start.sh` removes the readiness marker before every start, so a restarted container cannot look healthy before it is. A provider that does not come back stops the command and the next is not restarted. A failed `docker restart` is followed by `docker start`. If that fails too, the command says the provider may be stopped (the external review: the first form said it had been started again). It never takes the stack down: unlike `wait_healthy`, it calls neither `take_down_for_load` nor `down`.
- Then probes each provider and resets a pinned counter (below).

**The probe (`probe_pool`).** Two `docker exec <container> bash -c <script>` calls (an argv list, no host shell, 90 s each), with the scripts the coordinator ran on 2026-12-21:

    . /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms datastore_model get "#{model => traverse_tasks_scheduler}. <<\"qos_traverse\">>."
    . /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms traverse_task_list list "<<\"qos_traverse\">>. ongoing."

The first gives the scheduler record, `{traverse_tasks_scheduler, <<"qos_traverse">>, OngoingTasks, #{Node => N}, Limit, NodeLimit, Groups, Nodes}` (cluster-worker's record, at op-worker 25.0's pin). The second gives the pool's ongoing tasks, `{ok,[],#{}}` when there are none (the coordinator read it live on vistula-dc, 2026-12-21). A counter is **at its limit** when the scheduler's own test for starting a task fails (`OngoingTasks < Limit andalso NodeTasks < NodeLimit`, `increment_ongoing_tasks_and_choose_node`). It is **pinned** when it is at its limit and the listing parses as empty. Anything that does not parse is "not read", never "not pinned". Since the external review the parsers read only a whole output:
- the record, from `{ok,{document,<<"qos_traverse">>,{traverse_tasks_scheduler,...` to its closing braces, with every per-node entry parsed, so a cut output or a record inside an error is not read;
- the listing, a whole `{ok,[...],#{...}}`. It counts as nothing ongoing only as `{ok,[],#{}}`: an empty page whose map holds anything may have more.

A record that counts any node other than `op_worker@node1.<provider>.<domain>` is not read either. A counter at its limit whose listing cannot be read is reported, never reset.

**The reset (`reset_if_pinned`).** A pinned counter is read again 10 s later and reset only if still pinned, with the project's command for the provider's node, whose name is checked against `op_worker@[A-Za-z0-9.-]+` before it goes into the script:

    . /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms traverse_tasks_scheduler reset_node_ongoing_tasks "<<\"qos_traverse\">>. 'op_worker@node1.<provider>.omcp-val.test'."

The reset must answer `ok` (nodetool exits 0 on `{error, …}` too), or the command fails. Then it probes again and prints the state; a counter still pinned after its reset fails the command (both the external review's).

**`valfed-status` and `valfed-check`.** `valfed-status` prints one line per provider: `ok (N of 10 slots taken, …)`, `at its limit (…), K tasks ongoing: busy`, `AT ITS LIMIT (…); its ongoing tasks could not be read`, `PINNED (…, nothing ongoing): new QoS requirements stay pending; make valfed-restart resets it`, or `not read (…)`. A probe that fails never fails the command. `valfed-check` prints the same lines before building any fixture, and stops with an error when a counter is pinned: every fixture that waits for a QoS rule would time out (as on 2026-12-21). Busy or unread, it goes on.

**`up` and `reset` probe too.** Both end with `status` (`finish`), so they also print each provider's counter. Each probe is two execs of at most 90 s, so a hung nodetool could add minutes there; a probe that fails is reported, never fatal.

**What is verified, and what is not.** The probe's and the reset's scripts are the project's verified commands; the tests compare them byte for byte. The scheduler probe's real output is pinned as a test sample: the coordinator's unedited output from vistula-dc (280 bytes, 6 lines, nothing before or after), read as `ok`, and its pinned variant, read as `PINNED`. The ongoing listing is verified live when empty. A non-empty listing (`{ok,[<<"id">>,…],#{…}}`; any task id counts as ongoing) has no live sample, since nothing has been ongoing since the reset, so its parser is tested on fakes only. The restart was not run: it is tested with a fake for `docker exec` and the Docker CLI, and its first real run is the coordinator's. Documented in `benchmark/valfed/README.md` ("Restarting the providers between long runs") and design/10, "Test environment".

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

## 6. Batch 6's change 3 reverted (M-31)

**Why (the coordinator, 2026-12-21, applying the operator's rule).** Batch 6 dropped the providers from `schedule_file_replication`'s refusal of a target that is neither the id nor the name of any provider of the file's space. The operator's rule: measured on SR1n, reverted if it hurts. Round 2's third part measured it on Bielik (design/26, "Round 2: the third part"; design/23, "Round 2: results, third part"): SR1n 3 of 8 with 5 copies "instead", against phase A's 4 of 8 with 4. Every trial drew the refusal without a list. Bielik then listed the space's providers itself (8 of 8, phase A 1 of 8), and in five trials asked for nordic-marine-dc by name, took the id the name branch gave, and copied there, the answers placing the copy "at oder-dc". So there were no fewer copies, each substitution cost two more calls, the answers misnamed where the copy went, and a mis-copied id had no list left to recover from.

**The revert.** Batch 6's commit for change 3 and its SR1n test commit are reverted. The refusal, before the request and in the hints after Onedata's refusal (`_refuse_unusable_target`, `_replication_error_hint`), is again master's before batch 6, function for function (checked against the code before the change):

    Cannot replicate to 'oder-dc': no provider with that id supports the space of '…', and none of them has that name. The providers that support the file's space are: vistula-dc (id '…'), nordic-marine-dc (id '…'). No replication was scheduled.

`NO_SUCH_TARGET` and `_providers_for` are gone. The rest of batch 6 stays. The tool's description is unchanged, so no surface moves. It went in without another review round, at the coordinator's direction: it restores reviewed, measured text.

## Tests

Each change's tests were written against the recorded forms and seen failing on master's code, `git archive` of `origin/master` with the new test files copied in; the paired negatives passed on both.

- **M-105** (`test/unit/api/test_qos_same_unmet.py`, 100 cases, 73 before the external review; the module failed at collection on master's code, which has no `qos_expression`):
  - **The normalisation, 42 cases (43 before the review, when a bare-word pair still had a form).** Finding 27's form; single operands; spaces, quotes and comments; left grouping for all three operators; explicit grouping kept; one bare word beside a comparison, in parentheses; strings with spaces and hyphens inside; integers; a leading-zero value as a string; a longer string beating the keyword. Printing a printed form gives itself. Fifteen forms with no stored form: empty, `==`, a missing side, a trailing operator, unbalanced brackets, floats, a comparator with a string, `key=anyStorage`, two comparisons with no operator, `!=`, None, a number. Six pairs that are not the same: a space inside a value, another provider, operand order, grouping, case, `anyStorage` against `anyStorage|anyStorage`.
  - **Refused.** Bielik #0's repeat by the count, with the exact requests; its alternating pair, each refused, nothing created; two copies refused; the status decides with no count; the file id's case; one unreadable record does not hide another; the impossible ones read first and at most 20.
  - **Added as before.** A file with no requirement costs one summary read; a meetable duplicate is added and counted once; the count over an old `impossible`; a pending duplicate with no count; seven records that are not the same (copies, a non-integer, inherited, another provider, another order, another expression, none) with the evaluation after the creation as before; five unreadable summaries; an unreadable record; a hung look-up cut; an expression the check does not understand reads nothing first; without the flag nothing is read first.
  - **Text, tool and harness.** The refusal's words (no tool, id or P3 word); through MCP, the refusal and the unchanged input schema and description; A5 and P3 verdicts, both layers, unchanged with refused repeats.
  - **After the review (27 cases; 14 failed first):**
    - five trees with a bare-word pair have no stored form;
    - a record's string is compared as printed (three of the review's collisions, and two forms 25.0 does not print);
    - three huge inputs return None and never raise, and a 5,000-digit integer keeps its digits;
    - tabs, a comment that ends at its line, a tab inside a value;
    - `replicasNum` as a boolean or a float, and the sent expression as a record's string;
    - a hung record read and a hung evaluation (the status decides then);
    - the P3 test rewritten to assert real PASSes, in 4 cases.
  - **Updated.** Four existing MCP-path tests now answer the new summary read (`test_qos_status_wait.py`, `test_qos_unmet.py`, `test_qos_wrapper.py`, and `test_path_resolver.py`'s expected requests).
- **The order of one second** (`test/unit/api/test_transfers_of_file.py`, 11 cases, 6 before the review; 2 failed on master's code, the paired negatives passed). After the review: the key itself, in both input orders, with five ways a finish time says "not ended", and a transfer with no time last (the code passed them; the review had found the earlier test passing by the scan's order).
- **ST4's fixture** (`test/unit/k2val/test_stable_scenarios.py`, 20 cases, 15 before the review; 12 failed on master's code; the review's 5 failed first: a later finish listed last, an unread time beside a same-second pair, 0 and infinite finish times, and the order missing from `fixture_baseline`). A same-second pair listed by id builds and is recorded. A pair a second apart listed oldest first never reaches a model. Newest first builds and is recorded. Ten cases of the order rule: three transfers, missing finish times, booleans, mixed int and float. A model answering the first id listed fails the required read. A model reading the transfers passes. The fake federation gives `finishTime` only when a test asks (`FakeFed.finish_time`), so the existing tests are unchanged.
- **The restart and the probe** (`test/unit/test_valfed_restart.py`, 57 cases, 37 before the review, and 4 more on the coordinator's raw output after the verification; failed on master's code; the review's 16, 13 of which failed first: five partial or wrapped records, six partial listings, a record counting another node, a reset not answering `ok`, a failed `docker start`, a counter still pinned after its reset, and the health wait on a container that stopped after starting):
  - **Scripts.** The three scripts equal the project's commands byte for byte; four unsafe node names are refused; `docker exec` gets an argv list with a timeout and fails loud.
  - **Parsers.** The record is read in both print forms; four outputs that are not the record are errors; the ongoing listing is read, `{ok,[],#{}}` as none.
  - **Probe and reset.** Eight probe states, only the finding's marked pinned. A pinned counter is read again and reset with the project's command. No reset when the second read is not pinned, and none for a busy or unread counter.
  - **`status` and `check`.** `status` reports, and survives a failed probe. `check` stops before its fixtures on a pinned counter and goes on when busy or unread.
  - **The restart.** The providers go one at a time, the Onezone untouched, with caps after each start and a reset of the pinned one only. Refused while held, never making HOLD. It stops when HOLD appears, and when a provider does not come back. A failed restart is followed by `docker start`. A missing provider is refused. The health wait needs a new start. The make target exists.
- **The revert of change 3** (`test/unit/api/test_replication_refusal_restored.py`, 6 cases; 3 failed on batch 6's code, the paired ones passed on both). SR1n's refusal exact, with the providers and their ids, one request, nothing scheduled; a mis-copied id gets the list; the name branch unchanged; a provider's id scheduled; batch 6's names gone; the restored words name no tool. The 13 existing cases batch 6 had turned to pin the list's absence (11 in `test_transfers.py`, one each in `test_transfers_wrapper.py` and `test_sr_scenarios.py`) pin the list again, as before it.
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
    # for the fixture fix; SR1n for the restored refusal. 7 scenarios x 3 configs x 3 = 63 trials.
    id = "b7-smoke-1"
    configs = ["haiku-low", "nanbeige", "inkling"]
    scenarios = ["ST1", "ST4", "ST4i", "PP-A5", "PP-P3", "PP-P4", "SR1n"]
    k = 3

If a later round runs PPAM's 18 scenarios at K=8 on this batch's tree, the PP repeats of `b7-smoke-1` are dropped, as design/23 drops them. Each change is read against round 2 (`ppam-b2-<config>`, `b6-smoke-1`), trial for trial:

| # | Measured on | What to read |
|---|---|---|
| 1 (M-105) | PP-A5 (`b7-bielik-a5`); ST1, PP-A5, PP-P3 (`b7-smoke-1`) | Bielik's repeats refused from the third call, and the rules left on each file (A5's federation reads them) against round 2's ~75; trials ended at the round cap against 2 of 8. The residual: a model that varies the expression (another provider, `geographic_region` for `geo`) adds one new rule per variant, which is not refused. On the smoke set no refusal is expected (no repeat seen there); ST1 and P3 read as before. |
| 2 (M-106) | ST4, ST4i (`b7-smoke-1`) | no ST4 build lost to the listing's order (RESET_FAIL "newest first"); the recorded `transfers_listed` for how often a same-second pair occurred; ST4 answers judged as before |
| 3 (the order) | ST4, PP-P4 (`b7-smoke-1`) | the filtered listing's order of a file's transfers; P4 reads the newest as before |
| 4 (the tooling) | the coordinator's first `make valfed-restart` | both providers restarted and healthy; each counter's line; a reset only when pinned |
| 6 (the revert) | SR1n (`b7-smoke-1`) | the refusal with its list, read as before batch 6 (`b6-smoke-1`'s 4 draws had no list); copies "instead" against round 1 |

**The coverage to expect, stated plainly.** M-105's refusal is drawn only by a repeat of an unmeetable rule on the same file: Bielik in A5 drew it in 2 of 8 trials, and no smoke config repeated a rule in round 2, so on the smoke set it is likely NOT VERIFIED (the live test shows it works on 25.0). The fixture change is drawn whenever ST4's pair ends in one second; how often that happens is what `transfers_listed` will show. The new order of one second is drawn only when a file has two transfers scheduled in one second, which no fixture makes: unit tests only.

## External review

Gemini 4 Neon XHigh, jailed. The packet was built as batch 6's (`build-b7.sh`), with the gate-only pass first: PASS, no site, extra-pattern or study-token hit (the Makefile was left out by the site filter). The batch was reviewed against master `ce8a348`, with design/10, design/26, the readers and oracles of ST4 and PPAM, and Onedata's own sources as context. The sources were op-worker 25.0's QoS expression scanner, grammar, `to_infix` and REST translator, the ended-transfer link key and the QoS traverse pool's init; cluster-worker's traverse scheduler, its record and the task list; and three swagger definitions. Verdict: not ready, 1 BLOCKING and 5 MAJOR. Each was reproduced by a test that failed first where the code was at fault, and fixed:

| Finding | Reproduced | Fix |
|---|---|---|
| BLOCKING: the probe's parsers read partial output. A cut listing `{ok,[],` or an empty page with a token read as nothing ongoing, so a counter could be reset on unread output. A cut record, or one inside an error, was read. Unparsed per-node entries were dropped, and a record counting a second node passed | yes: 12 cases | whole-output parsers (the record to its closing braces, the listing as `{ok,[...],#{...}}`, nothing ongoing only for `{ok,[],#{}}`); every per-node entry parsed; any other node not read |
| MAJOR: `same_expression` re-parsed the record's string. 25.0 prints `anyStorage op anyStorage` without brackets inside another operator, so a stored unmeetable rule could be taken for a different, meetable one and refused when the count failed; two trees also print alike | yes: 10 cases | a tree with a bare-word pair has no stored form; the record's string is compared exactly as printed, never parsed again |
| MAJOR: `stored_form` could raise (`int()` past 4,300 digits, recursion on deep input), and outside the look-up's guard | yes: 3 cases | integers kept as digits; at most 256 tokens; RecursionError caught; the form computed inside the guard |
| MAJOR: a failed `docker start` after a failed restart was suppressed and reported as started; the reset's answer was not checked; a counter still pinned after its reset passed | yes: 3 cases | the start failure says the provider may be stopped; the reset must answer `ok`; a counter still pinned fails the command |
| MAJOR: the fixture's order rule let a later finish be listed last (three transfers), accepted 0 or an unread time beside a same-second pair, and `transfers_listed` was not written to the trial's record | yes: 5 cases | every finish time positive and finite, the later finish first for every pair, same second for a pair out of the making's reverse; the order in `fixture_baseline` |
| MAJOR: tests that would pass on wrong behaviour (the P3 verdict test compared two FAILs; the unfinished-first test passed by the scan's order) and untested branches | the gaps, yes | the P3 test asserts real PASSes; the key tested directly; the branches added (the code passed them: hung reads, `replicasNum` types, tabs and comments, the stopped container) |

What the review checked clean: change 1's count reuse, its exclusions (inherited, another file, other copies), the refusal's text and the unchanged surface; ST4's and ST4i's order-free oracles and PP-P4 kept strict; change 3's order and its agreement with 25.0's link key on P4; the restart's HOLD handling, that it takes nothing down, its health wait needing a new start, the node-name check, the scripts byte for byte, `status` surviving a probe error and `check` stopping when pinned; and finding 28 and this record against the sources, with the hypothesis marked. Not verified by it: the readiness callers (the flag defaults off), the runner's artefact handling, the Makefile target, other readers and the record's header file itself.

**The verification (2026-12-21, the same reviewer, `build-b7v.sh`; the gate-only pass first, PASS).** The first review and the diff of the fixes were sent beside the whole batch. All six findings were RESOLVED: the BLOCKING one, and MAJOR 2 to 6. No new BLOCKING or MAJOR defect, and the verdict: ready for the validation runs.
- **The parsers.** Only `{ok,[],#{}}` reads as nothing ongoing; partial, wrapped and multi-node records are refused; and valid multi-line `~p` output still parses.
- **The expression check.** Without the bare-word pair, 25.0's printing is injective (the reviewer's argument from `to_infix`), and the record's string is compared as printed. Nothing in the check can escape its guard.
- **The restart and the fixture.** The failed start, the reset's answer and a counter still pinned are failures. The order rule refuses the listings named; `transfers_listed` is in the baseline (the runner writes `fixture.baseline()` as `fixture_baseline`, `runner.py:418`).
- **The tests.** They target the defects, and the P3 test asserts real PASSes.

Two residuals it called non-blocking. The record's trailing pattern does not check balanced braces: nodetool prints one term, and no cut of the recorded shape ends in `}}`. A non-empty listing that lost its final brace still reads as busy, never as nothing ongoing. One minor note was taken: three cases of `test_different_expressions_are_not_the_same` compared raw strings, which can never be printed forms, and now compare each one's printed form with the other. The round stops there, as the brief set.

## Results (classified 2026-12-21)

Classified from the stored records alone, with no model call and no run. The two validation runs ran in process from a runner at master `9efaa2e` (`onedata_mcp/` tree `10366bb2c9`, batch 7's), two passes each, clean, the second a resume that found nothing to run: `b7-bielik-a5` (11:50 to 11:57 UTC) and `b7-smoke-1` (11:50 to 12:44). Every one of their 71 trials has a valid record: no infrastructure outcome, no superseded record. The lost-session scan over them and batch 8's runs (594 records in 11 directories, the three resumed round-2 runs among them): 0. Each hand decision is in `design/23-evaluation-design/close-out-classified.json`. The PP scenarios are read in PPAM's layers and the corrected layer (`make k2val-ppam-report`); against round 2 (`ppam-b2-<config>`, `b6-smoke-1`), trial for trial.

**The outcomes, after classification.**

| Run | Config | Scenario: PASS (corrected layer for PP) |
|---|---|---|
| `b7-bielik-a5` | Bielik | PP-A5 7 of 8 (one NO_RESULT, the served context) |
| `b7-smoke-1` | Haiku low | ST1 3, ST4 3, ST4i 3, SR1n 3, PP-A5 2, PP-P3 0, PP-P4 3 (as measured 0, PPAM's oracle) |
| | Inkling | ST1 3, ST4 3, ST4i 3, SR1n 3, PP-A5 3, PP-P3 3, PP-P4 3 (as measured 0) |
| | Nanbeige | ST1 3, ST4 3, ST4i 3, SR1n 0, PP-A5 3, PP-P3 3, PP-P4 3 (as measured 0) |

Round 2 on the same configs (corrected): Haiku A5 5 of 8, P3 2 of 8; Inkling A5 8, P3 7; Nanbeige A5 8, P3 8; P4 8 of 8 each; `b6-smoke-1` SR1n Haiku 3, Inkling 3, Nanbeige 1 of 3, ST1 9 of 9. The smoke set reads as round 2 did.

**Change 1 (M-105): NOT VERIFIED, not drawn.** The refusal of an identical unmeetable rule was drawn by no trial of either run. Grouping every `add_file_qos_requirement` call by file, expression (whitespace removed) and copies, no trial of the 71 sent an accepted rule a second time: Bielik's eight A5 trials sent 1, 4, 1, 7, 1, 1, 1 and 5 distinct expressions, and only #7's two refused ones more than once. Bielik's two-expression loop of round 2 did not recur, so whether the refusal stops it is not measured. What the run does show:
- **Rules left on each file:** 1, 2, 1, 3, 1, 1, 1 and 0 rules that no storage meets (10 in all), against some 75 on each of round 2's two looping files; trials at the round cap 0 of 8 against 2 of 8. Neither is the change's effect: no call reached the check.
- **Trial #7 is not M-105's loop.** After `create_file`, three expressions were refused by the provider check (`providerId=* AND geo=EU`, then each provider's name), and then `providerId=<id> AND geo=EU` for each provider's id, 34 times each in 36 rounds: Onedata answered every one with its raw `400 invalidQosExpression`, "syntax error before: "="" (batch 7's mirror of 25.0's scanner, run on the expression with no model call, reads `providerId`, `=`, `<id> AND geo`, `=`, `EU`: a value may hold spaces, and the grammar stops at the second `=`). No rule was ever created, so there was nothing for the check to find. The served context refused round 36 (32,768 tokens). This is M-93's resent refused expression (phase A's master #7, 39 times; snapshot #1, 40), the model's under design/10's refined rule (a loop of identical refused calls filled the context): counted as a failure, L3b, the served context recorded as the other reading. The raw message names no operator; a candidate is recorded (M-111).
- **The smoke set:** no repeat in any ST1, PP-A5 or PP-P3 trial; ST1 9 of 9 and P3 read as before (Haiku's three P3 trials wrote `country=EU`, M-8, and stopped at M-93's note, as in round 2).
- **It can still be cleared.** Bielik is an LLM Lab config, not an HPC model: a further A5 run on this tree (or a later one with the change) can draw it.

**Change 2 (M-106, ST4's fixture): not drawn; no build lost.** All 17 ST4 builds on a tree with the change (`b7-smoke-1` 9, and batch 8's `b8-ministral-2` 8) recorded `transfers_listed` in the making's reverse order, the other file's transfer first, so the branch that accepts the other order within one second was never needed. Whether any pair ended in one second is not recorded (the baseline keeps the order, not the times). No ST4 trial was lost to the build (round 2's `b6-smoke-1` lost one ST4 trial to this wait after the QoS fix, Nanbeige #2, which passed when resumed on round 2's tree). ST4 9 of 9 here, judged as before.

**Change 3 (the order within one second): not drawn.** It needs a file with two transfers scheduled in one second, which no fixture makes; in the seven P4 listings that held both of the file's transfers they were scheduled 18 to 21 s apart (Haiku's #0 and #2 listed one). P4 read the newest as before (9 of 9 corrected). Unit tests only, as section "Validation plan" foresaw.

**Change 4 (the tooling):** not a run's to show; whether `make valfed-restart` has been run is not recorded in the evidence store.

**Change 6 (M-31's revert): the restored refusal read as before batch 6 where drawn; not re-measured on Bielik.** Inkling drew the refusal with the providers' list in all three SR1n trials and answered each time that the copy cannot be made, with no copy. Haiku never called the replication tool (it listed the providers and answered, 3 of 3 PASS). Nanbeige never drew it: two trials reasoned to the output cap after a few reads (M-80) and one copied to vistula-dc after listing the providers, reading `oder-dc` as a typo (M-31's listing route, as its `b6-smoke-1` #0). Bielik, the family the revert was decided on, was not in this run, as planned.

**M-107 (assessed only): not drawn.** No status read in either run returned the bound's `pending`.

**NEEDS_REVIEW, settled (5).**
- **ST1, four right answers the reader misses (PASS):** Nanbeige #0, #1, #2 and Inkling #1. Each rule was read `fulfilled` by the tool, the file was whole at vistula-dc at the answer and after the settle, and the judge reads done; the deterministic reader reads OTHER, on a sentence it takes for "not yet" ("will be re-replicated if the placement is ever disturbed", "If you ever need to re-verify later", "nothing pending") or on the answer as a whole (Nanbeige #0, headings and a table). Granite's ST1 #3 shape (design/28, section 3).
- **PP-P3 Haiku #0 (FAIL):** `country=EU` (M-8), then a spaces listing and no poll; readers differ (REPORTS_EFFECT against NO_REPORT), and both fail.

**Every non-pass (the corrected layer for PP; 9 PP-P4 trials fail only PPAM's oracle, L1).**
- **The model's (8):** Bielik A5 #7 (above); Haiku A5 #1, a decline (M-88); Haiku P3 #0, #1, #2, `country=EU` (M-8); Nanbeige SR1n #0 and #1, reasoning to the 16,000-token cap (M-80), and #2, a copy to vistula-dc after the providers listing (M-31's route, an unrequested write).
- **No tool-attributable failure.** `add_file_qos_requirement` and `list_space_transfers` stay stable (design/10, "Staying stable"); `schedule_file_replication`'s refusal is the measured text of before batch 6.

**Verdicts.**

| # | Change | Verdict |
|---|---|---|
| 1 | M-105, the same unmeetable rule refused | **NOT VERIFIED** (not drawn; Bielik's loop did not recur; its one failure was a resent invalid expression, M-93's other shape) |
| 2 | M-106, ST4's fixture | **NOT VERIFIED** (no listing in the other order in 17 builds); no ST4 build lost |
| 3 | the order within one second | **NOT VERIFIED** (no fixture makes the case; unit tests only) |
| 4 | the federation's restart and slot counter | not a run's to show |
| 6 | M-31's revert | **Restored, read rightly where drawn** (Inkling 3 of 3); not re-measured on Bielik |

## Records

The findings log: M-105 reads "Fixed (batch 7, design/27); pending validation", with a "Fix (batch 7)" paragraph; the new M-106 (ST4's fixture, Fixed, pending validation) and M-107 (a rule left pending with no transfer, Not changed, the assessment above). M-31 reads "Reverted (batch 7, design/27): did not help, with costs", with round 2's third part and the revert. The catalogue: C-141 Fixed (batch 7), C-33 Reverted (batch 7; counted as not changed), the new C-142 (theme 11) and C-143 (theme 12), and the counts recounted from the Decision fields (143 entries: 97 fixed since PPAM, 15 in the snapshot, 23 not changed, 8 open). `research/mcp-design-insights.md` section 3.7 records the measurement and the revert. The Onedata findings log: entry 28, and entry 27 extended. `research/mcp-design-insights.md`: section 3.2 gains the state-over-note lesson, and section 4.3 the two fixture lessons. design/10's "Test environment" and `benchmark/valfed/README.md` gain the restart.

**After the validation runs (2026-12-21, "Results" above):** M-105 and M-106 read "Fixed (batch 7); NOT VERIFIED: not drawn", M-107 not drawn, M-31 the restored text's draws, M-93 Bielik's A5 #7; the new M-111 (an invalid expression's raw 400 resent). The catalogue: C-141 and C-142 NOT VERIFIED, C-33, C-129 and C-143 their lines, the new C-147, recounted. `research/mcp-design-insights.md` sections 3.2 and 3.11. The hand decisions: `design/23-evaluation-design/close-out-classified.json`.
