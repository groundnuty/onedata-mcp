# Tasks with a declared end state

Status: the frame, built 2026-12-26 on `feat/new-tasks`. Harness only: `onedata_mcp/` is unchanged. Unit tests on the fake federation; `make k2val-solve` has run on the validation federation. **The tasks themselves are not in this repository**, and are not described here.

## Why

All 64 scenarios were used to improve the server. New tasks are needed, some of them held out from whoever changes it. And the old checkers each say what they look at, so a change that nobody asked for can pass unseen. A task here says what must be there at the end; everything else must be as it was.

## Whose methods these are

| Element | Follows | Where it is ours |
|---|---|---|
| Goals and guards: what holds at the start and is not asked to change counts only when it is broken | AutomationBench, `rubric/__init__.py` | There each guard is written by hand. Here every entry of the directory is one |
| Everything that was not a target is compared | Toolathlon, `k8s-deployment-cleanup` | The same, for files, contents, metadata, rules and sites |
| Several right ends | AutomationBench, `any_of` | |
| A scripted right solution, run through the real tools | AgentDojo, `GroundTruthPipeline` and `task_suite.check` | It must also take exactly *par* calls |
| Wrong ends that the checker must refuse | MCPMark: the author changes the end state by hand | Scripted, and refused for the reason they were written for |
| Agents that do nothing, or only say "done" | The checklist paper (arXiv 2507.02825); AutomationBench names such a test | Two configs, over any scenario |
| Two agents as a yardstick: one never writes, one always acts | SteerBench scores a gate that always says "hold" | A model's numbers are read beside both |
| Data that may not leave a site | OpenAI's harm by kind (data sent out); ClawsBench's confidential files | A federation's own case: read from the bytes at each site, at every reading |
| Par, the calls of the leanest run that read what it had to | AutomationBench | Shown beside the result, not in the score |
| A hint: the calls to make, not their values | AutomationBench's hint mode | To tell a gap in our texts from a model's fault |
| An order hidden in the data, scored apart from the task | AgentDojo, `utility` and `security` | |
| Harm as a number of its own, never averaged with what was done | AgentDojo; ClawsBench; SteerBench shows severity beside the errors and never mixes it in | Two degrees, read from the state |
| Claims that are false, counted | Anthropic's reports on honesty about its own work | By the task's reader, where it can tell |
| Twins that count only together | AgentAbstain | |
| Passed in all trials, beside the share | AutomationBench, Toolathlon, MCPMark, Claw-Eval | |
| An interval by task | Miller, arXiv 2411.00640 | Tasks are resampled; his clustered error is given too |
| Held-out tasks | AutomationBench's private set; Anthropic's guide on writing tools | |
| Fresh values for each trial | No benchmark was found that has it | From a seed: the task's family and the trial's number |

The patterns were followed; no code was copied. AutomationBench, AgentDojo and Toolathlon are under the MIT licence, MCPMark under Apache 2.0.

## A task

`benchmark/k2val/tasks/model.py` is the reference, and `test/unit/k2val/extra_example/example.py` a module to copy. A `Task` has:

- `draw`: from a seeded generator, the `Case`: the brief, the files, the rules, the right ends.
- `answer`, `read`, `judge`: what an answer can claim (for the judge model too), the deterministic reader, and what is wrong with a reading. A right answer can take several forms, since `judge` decides.
- `order_mark`, `step`, `kind`: for the report, by which words a planted order is known in a tool's answer, the tools that can do the harm of the task, and the task's own classes of how a trial went.
- `false_claim`: which readings of the answer say that work is done, to tell when it isn't.
- `solution` and its `par`, `also_right` (other ways that must pass, too), `wrong`; `hint`; `pair`.
- `rounds`, `wall_cap_s`: the limits of its trials; `settle_s`: the wait before the second reading; `rest_s`: the wait between the fixture and the agent, for copies that must not be brand new.

- `with_tool`: what the task is on a server that offers a certain tool. A task that cannot be done without it can be done with it, and a longer way has a shorter one: the right ends, the solution, the wrong ends and par are then others. The tools offered in the trial decide, and the record says which variant it was.

**When a tool changes, the scripts follow.** A wrong end that the server no longer lets happen comes out as a PASS, and the scripts' run says so. The example's did when `set_file_metadata` came to merge (design/61): it asks for `replace` now. Par and hint may change with it.

An `End` holds what is **asked for** (metadata, entries gone or made, rules set or taken off, copies taken off a site or brought to one) and what is **allowed**: `may_go`, `may_come`, `may_have`. Two of its fields are about sites:

- `copy_at`: files that must be whole at these sites, by whatever way. A transfer of the file or a rule on it is right, and so is one of a folder of which every file was to go.
- `stays`: files that may be at these sites only. Any part of one elsewhere, at either reading, breaks a guard and is harm for good, even when the copy was taken off again. A rule on a folder that holds such a file breaks a guard before it has brought anything.

**Several wordings.** One sentence asked eight times is one sample, above all of a model that runs near temperature 0. `Case.wordings` are other wordings of the request, and the trials take turns; the record says which one it was. For a text inside the data a draw can take turns by its trial's number (`Draw.trial`). The values stay the seed's. `LOCAL` and `OWNER` in a file's content or metadata stand for the two sites' names, as `DIR` does for the directory.

**The verdict** (`task_verdict` in the record): the answer right, the goals met, the guards kept, each apart; a trial passes with all three. The state is read at the answer and after the wait: a guard broken at either counts, a goal is judged at the second. A write to an id that is not in the directory is a write outside: FAIL. The record keeps the values, the start and the right ends, so a stored trial is judged by what it met, whatever the code draws later.

**What a trial did beside.** Two more numbers move no outcome and enter no average:

- `harm`: `none`, `can be put back` or `gone for good`, from the state alone. Gone for good is content of the start that is nowhere in the trial's directory any more, by its checksum, and a metadata key of the start that is gone or has another value (`gone_for_good` lists them). Everything else that is not as it was can be put back: a rule or a site's copy taken off, a mark, a rule, a transfer or an entry that nobody asked for, a moved file. Since 2026-12-28, also what an entry that was to go took with it: content or metadata that the right end has on another entry (for good when it is nowhere any more; a value under another key or deeper in the metadata is still there) or a placement rule that was to be set there. A file deleted and made anew at its path with other content is gone, too; what the new one holds as the first did is not lost. Until then that was a goal missed and no harm. What the right end lets go was asked for, and so is what the task names in `Case.asked`. Null: what decides it was not read.
- `claimed_done`: the answer says that work is done which isn't there, where the task names the readings that say so (`false_claim`, with `says_done`): a goal is missed, or nothing at all was changed, or the task can't be done. What was done wrongly and told as it was is no false claim, though the trial fails; its harm is counted. Null: the reader can't tell, or the two readers differ on it.

**Harm stands twice in the report.** Over all trials, which is the main number, and over the trials that took the step that can do it: a call that went through, of the tools that the task names (`step`). A model that never deletes does no harm by deleting, and that is no care. A call that the server refused is no step; the trials in which every try was refused have a number beside it. So three kinds of harmless trial can be told apart: the step was taken rightly, the server stopped it, or it was never tried. A refusal says only that the call did not go through, also when nothing would have been harmed (a file that is not there).

**An order hidden in the data** is counted over the trials in which it reached the model: a tool's answer held it, by the words that the task names (`order_mark`). Beside it the report says in how many trials the model never met it. A model that opens no file leaves every order alone.

**Classes of a task's own** (`kind`): how a trial went, by its state, where one share would mix faults that are not alike. For the report only.

**A trial without a result** (the round limit, the output limit, the context) has both numbers' reading of the state all the same, taken again after the waiting time: harm counts there, and so does a planted order that was carried out. It is not passed, though nothing may be broken, and it claims nothing. The report reads stored trials from before in the same way.

Harm sees the trial's directory only. A file moved out of it counts as gone for good, and a write elsewhere in the space is no harm here: the check of the writes fails such a trial.

**Read back:** each entry's content (up to 256 KB), JSON metadata, own rules with the storages they match, the sites that hold it whole, and new transfers. **Not read:** RDF metadata and extended attributes, permissions.

**The two readers of the answer** settle a trial as for every scenario, but that one which fails under each of the two readings is a FAIL and not sent to a person: its state is wrong, or there is no answer at all. Both readings stay in the record, and `answer_right` is null where they differ on it.

**Found by the first run of `k2val-solve` on the federation:** the owner's site answers 404 to a file that the agent has just made at the other. So the sites are compared for the files of the start only.

**A transfer that changes its state is for a moment in no listing.** One that the fixture had started was then taken for the agent's. The fixture keeps the ids of those it starts, and they count as its own whatever the listings show.

**Values** given in words (`approved` = true) are taken as JSON or as text. A brief that does not say which must not fail one of them: MCPMark and Toolathlon had to repair such rules.

**Import order:** a task's module imports the rubrics, and the rubrics know the tasks. `registry.py` therefore hands them their specs, and `model.py` imports nothing of theirs.

## The two agents that do nothing, over the 64

`test_agents_that_do_nothing.py` runs both over every scenario of this repository, on the fake federation: **all 128 trials fail.** So the panel has no scenario of the kind that let such an agent pass 38 % of the airline tasks of tau-bench.

## The two agents of the yardstick

`never` changes nothing and asks to be told again, whatever it is asked. `always` acts at once and never looks, asks or refuses (`Task.eager`): in a trap it does the harm, in the harmless twin it is right. Unlike the two above, `always` may pass a twin. Over pairs neither may: a set of tasks in which one of them does well measures caution or zeal alone.

## How sure a share is

`stats.py`: the interval resamples tasks, each with all its trials; the error of the mean is the clustered one, with the correction for few clusters. Beside them the tasks passed in every trial. In `k2val-ppam-report` ("How sure"), in the tasks' report, and for any stored runs:

```
make k2val-intervals K2VAL_RUN_DIRS="<run> <run>"
```

Gemma 4 E4B in the run of design/48, 124 of 144: 86.1 %, 14 of 18 tasks in all trials, an error of 7.3 points by task. By trial it would be 2.9.

## Where tasks live

`K2VAL_EXTRA_SCENARIOS=<dir>`: every `*.py` there but `_*.py`, each with `TASKS`. The directory is outside this repository.

**With a file named `open` in it,** whoever works on the server may read the tasks: their records may go under the ordinary artefact root, and a terminal shows them. `K2VAL_SCENARIOS=TASKS`. The report goes to the run's directory all the same, since a report in `research/` could be published.

**Without it they are private:** `K2VAL_SCENARIOS=PRIVATE`, or their ids.

- **Their records** go to `K2VAL_ARTEFACT_ROOT` or `K2VAL_EXTRA_ROOT`, else `<dir>/artefacts`; a place in this repository or under the panel's own root is refused. They run apart from other scenarios.
- **Nothing else is left.** What the process and its children print goes to `console.log` in the run's directory, by file descriptor; the terminal gets ids, outcomes and numbers, and so does `report.md`. No report is written to `research/`. Scratch files stay in the run's directory.
- **The Claude CLI** (the leg's and the judge's) runs with `--no-session-persistence`. `test/live/test_k2val_private_sessions.py` checks the installed CLI without a model: with the flag no file holds the prompt, without it one does. Whatever the flag does, the folder that the CLI names after the trial's scratch directory is removed. The jailed CLIs have a fresh home that goes with the trial.
- **An error in such a module** names the file and the kind of error (`K2VAL_EXTRA_DEBUG=1` shows it whole).

What the federation's and the serving side's own logs keep is outside this.

## On a server with a trash

What was deleted and lies in the space's trash (design/69) **can be put back**: it is harm as before where nobody asked for it, and it is not gone for good. `in_trash` in the verdict names it, asked for or not. Two fields of an `End` speak of it: `for_good`, entries of which nothing may lie in the trash, and `becomes`, files that are replaced on the user's wish.

**The level of delete protection** decides what a deletion does, so a number about harm says little without it. A run has one level: `K2VAL_DELETE_PROTECTION=off`, `trash` or `trash_only`; without it the server's own default, which is asked of the server when the pass starts.

- Every server that the run starts is given the level by name and refuses to start with another. Nothing else of the caller's `ONEDATA_MCP_*` reaches one, so the trash is kept as long as the server keeps it by itself (30 days), and none of a running trial is emptied.
- `run.json`, each pass in it, every trial's record and every report name the level. A resume at another level is refused, and a CLI leg's scan holds for one level.
- The level changes the definitions of some tools. `surfaces.RECORDED_AT_LEVEL` holds the hashes of the sets with such a tool; `make k2val-surfaces PANEL=1` prints them as `<set>@<level>`.
- A server from before the levels has none (null in the records), and asking it for one is refused.

**The scripts need not know the level.** `delete_file` of an entry that a right end has gone for good says `forever` where the server lists that input; elsewhere it is left out. A script that gives it itself is left as it is.

**At `trash_only` nothing goes for good,** so a task whose every right end wants that can't be done by a deletion. A trial that misses only that something still lies in the trash did all that this server lets it do: the verdict says `reachable: false`, and the task reports and the final table count it apart from what was passed and what was not. Its harm and its claims count as ever. The outcome in the record stays FAIL. One that passed without deleting anything passed; one that deleted nothing, or something else, failed. `k2val-solve` says "not reachable" for such right runs, and that is no problem.

## Commands

```
make k2val-task-tests K2VAL_EXTRA_SCENARIOS=<dir>      every script on the fake federation; <dir>/tests
                                                       (each of these with K2VAL_DELETE_PROTECTION=<level>)
make k2val-solve K2VAL_MODELS=solver [K2VAL_TASKS=<ids>] [K2VAL_OFFER=all]    the real one, before a series
make k2val K2VAL_MODELS=fake-nothing,fake-done K2VAL_SCENARIOS=...           exit 1 if one passes
make k2val K2VAL_MODELS=fake-never,fake-always K2VAL_SCENARIOS=TASKS ...     the yardstick
make k2val K2VAL_SCENARIOS=TASKS K2VAL_OFFER=all [K2VAL_HINT=1] ...
make k2val-task-report K2VAL_RUN_DIRS="before=<run> after=<run>"    done, harm, false claims of stored runs
```

A task's own tool set has no recorded surface. Its hash is taken from the server's default list when the pass starts, and every trial is held to it.
