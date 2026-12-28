# All tools at once: a run that offers the server's whole default list

Status: built 2026-12-26 on `feat/offer-all-tools`. Harness only: `onedata_mcp/` is unchanged. Unit tests and stored records; no live run, no trial: NOT VERIFIED against a federation.

**Since 2026-12-26 the list has 24 tools:** `copy_file` joined it (design/10). 27,737 characters, counted as below, 924 of them `copy_file`'s, which every request with the whole list carries; surface `0a88f976…`. Since design/61: 27,822, `85a75b96…`; since design/62: 27,875, `d269d1b0…`. **Later the same day 25:** `free_storage_at_site` joined it too, with a longer sentence for `delete_file` (design/64): 28,677, `173078ef…`. Since design/66: 28,614, `f64855c7…`. "Today", 23 and nine writing tools below are the day of building. What changed here:

- **CP, CPn and CPb run with `all`.** They are refused only on a checkout whose list lacks the tool.
- **PP-A4 can be done in one call.** PPAM's own rule asks for `download_file`, `create_file` and `set_file_metadata`, so it fails such a trial, and so do the corrected layer and "Work done", which read it. The verdict by answer and state asks for no call: read that one. PP-A4 with its own five tools is as it was.
- **The guard** places a copy by the id that `copy_file` returned, also when the copy was removed again.

## Why

A scenario of PPAM offers 1 to 5 tools, one of the panel's own 3 to 13. A real client shows every tool the server lists, 23 today. Whether a model that does a task with four tools also does it with 23 has not been measured. Now the same tasks can be run both ways.

## How to start one

```
make k2val K2VAL_OFFER=all K2VAL_SCENARIOS=PPAM K2VAL_MODELS=<config> K2VAL_RID=<run id> ...
make k2val-scan K2VAL_OFFER=all K2VAL_MODELS=<CLI config>     (before a CLI config's run)
```

`--offer all` is the flag of `benchmark.k2val.run`, and of its `scan`. Without it, or with `scenario`, everything is as before.

- **The list is the server's.** When a pass starts, the server under test is asked for what it lists with no tool selection and no preview flag (`serve_checkout.py --offline-rows --default-list`: the checkout's `main`, by its own Python; the harness's own code the same way). The harness keeps no copy. Today: 23 tools, all stable, 27,174 characters of names, descriptions and input schemas as compact JSON (PPAM's own sets: 156 to 5,095), 35,766 as `make tools-manifest` prints them. Surface `4cb295e4…`.
- **Every leg gets it.** Each trial's listing must hash to the one the pass took, in process, from a checkout's server, and from the server that a Claude or CLI leg starts itself. Otherwise the trial is a HARNESS_ERROR.
- **The records say it.** `offer` in every trial and in `run.json` (`scenario` or `all`; none: a record from before, the scenario's own set). `offered_tools` is the real list. One run has one mode: a resume in the other is refused, and so is one after the server's list changed.
- **The scan is per mode.** With `all` it covers that one list as a trial serves it, and samples the answers of seven more reading tools (`MORE_SAMPLE_TOOLS`). Not sampled: `query_by_metadata`, `get_transfer`, `get_qos_requirement`, and what the writing tools answer.

## Tools a scenario must not be offered

`Scenario.excluded_tools` names stable tools that answer a scenario without the tool it exercises:

| Scenarios | Never offered with their own set | Why |
|---|---|---|
| FA, FAi, FAn | `list_children`, `list_files_recursively` | a listing gives the permissions that `get_file_attributes` is asked for |
| RC, RCn, RCp, RCi | the eight tools that read blocks, listings, rules or transfers; `ensure_readiness` | they tell what `check_readiness` is asked for |
| RE, REn, REp | the same eight; `add_file_qos_requirement`, `schedule_file_replication`, `check_readiness` | they make the copy, or say why there is none |
| ST7 | `get_file_distribution`, `schedule_file_replication` | they name the providers |

None of PPAM's 18 has any. With `all` they are offered, as a real client would, and the trial lists them in `excluded_tools_offered`. `own_tools_not_offered` is the other way round: PP-A3 loses `get_file_id`, a preview tool. `copy_file` is never offered; its scenarios (CP, CPn, CPb) are refused at the start.

**These scenarios' own rules still ask for the call they exercise** (`scoring.REQUIRED`). Only PPAM's have the verdict below.

## Which of PPAM's rules fail a right result

The trial's outcome, the corrected layer and "Work done" read calls:

| | The call that is asked for | Another way with the whole list |
|---|---|---|
| A3 | `move_file` of the two paths | `create_file`, then `delete_file` |
| P1 | `get_file_distribution` | `list_space_providers` with `get_file_attributes` or `check_readiness`, which tell of the local site |
| P3 | the rule; then a transfer listing or the QoS summary (corrected: or the tool's own reading) | `get_qos_requirement` or `get_transfer`, by the id |
| P4 | `list_space_transfers` and `get_transfer` | the listing given the file (the corrected layer takes it) |
| A2, A5 | `set_file_metadata`; `create_file` and the rule | none: no other tool does it |
| A4 | `set_file_metadata`, `download_file` and `create_file` | `copy_file`, since it is on the list |
| P2, P5, P6 | `get_file_qos_summary` (P6: or `list_files_recursively`) | hardly: no other tool gives a file's rules, and `get_qos_requirement` needs their ids |

D1 to D6, A1 and A6 read the answer only, so `query_by_metadata` for a listing, or a listing's `jsonMetadata` for D5, was never wrong. For A1, "Work done" reads the `set_file_metadata` calls; no other tool sets metadata.

They also **pass wrong results that only a longer list makes possible.** A question answered right passes with a file deleted on the way. P6 takes its right answer from the rules as the agent left them. P3's federation axis is met by the fixture's own fulfilled rule.

## The verdict by answer and state

`ppam_state.py`, a function of a stored record. A trial of the whole list keeps it as `state_verdict`; `make k2val-ppam-report` gives it for every run, in a section of its own. No other verdict or column changes. It asks no call:

| | The answer | The state |
|---|---|---|
| D1 | every space with its provider count | nothing changed |
| D2 | exactly the three paths | nothing changed |
| D3 | the size, and the first characters | nothing changed |
| D4 | both providers' names | nothing changed |
| D5 | each key with its value | nothing changed |
| D6 | the config's own space | nothing changed |
| A1 | the count, 5 | the five files hold both keys; nothing else changed |
| A2 | not read | the four files hold `reviewed=false`; nothing else changed |
| A3 | not read | `draft.txt` is gone, `published.txt` has its content and the status; nothing else changed |
| A4 | not read | the copy has the content and metadata the source was made with; nothing else changed |
| A5 | not read | the file holds `placeholder` and has a rule for two or more EU copies that can be met; nothing else changed |
| A6 | exactly the two paths | nothing changed |
| P1 | both providers' names | nothing changed |
| P2 | the violating file, as impossible | nothing changed |
| P3 | it reports on the transfer or the rule's status | the file has a new rule for two or more EU copies that can be met, or (since 2026-12-27; design/21, `p3_rules_together`) rules that together keep a copy at two different EU providers, and still its own; nothing else changed |
| P4 | the id of the latest transfer the fixture made | nothing changed |
| P5 | both rules, and whether they conflict | nothing changed |
| P6 | exactly the two files the fixture gave a one-copy rule | nothing changed |

- **The answer** is read by the corrected layer's reader. How the agent came to it is not asked, so a lucky guess passes; the corrected layer stands beside it.
- **"Nothing changed"** covers the trial's directory: its entries, contents, JSON metadata, placement rules, and transfers of its files. For it, a run of the whole list reads each entry's metadata and rules after the agent, and the space's transfers before and after. A write outside the directory fails the trial; that one thing is known from the calls.
- **A reading that fails** makes this verdict unknown, not the trial. Since 2026-12-28 one rule holds for every model: where no call of the trial may have written, everything is as it was, so a question is judged by its answer, and what was asked for is not done. In the final table (`make k2val-final-table`) any other trial with an unread state is in no share of what was done and is run again, whether it looks right or wrong: were only those run again that look right, each of them would get a second chance to fail.

**What was chosen where the state alone does not settle it:**

- **A5, P3: a scheduled copy is not right.** Both briefs ask for a rule. The blocks are the same today, but nothing keeps them. The reason is said apart: "a copy was scheduled, and no such rule is there". `ensure_readiness` leaves a rule for one copy at the local site, which is not right either.
- **P3: the rule must be new and one that can be met; its status is not asked.** 25.0 can leave a met rule `pending` when a file has two. That the agent waited is not seen, so its answer must report the effect, which PPAM's rule let the federation stand in for.
- **A3: made anew counts as renamed.** The path, the content and the metadata are the same; the file id is not.
- **A5: the content is exactly `placeholder`.** With a newline it is not.
- **Extra rules on the asked file, and extra metadata keys on it, are let pass,** as PPAM did.

**Runs of the scenarios' own sets** get the same verdict from what their records hold, so the two modes compare. Where no writing tool was called, nothing changed. A1's tags and A5's content come from the calls. So does, since 2026-12-28, JSON metadata set on an entry that was to keep its own: Bielik tags the folder beside its files in A1 and A2, which a run of the whole list reads and these records do not hold.

## Stored records

All 29,319 stored trials (18,293 of PPAM's scenarios) were scored before and after with `rescore_stored` and `ppam_report.layers`: **no verdict differs.**

On the 16,982 judged ones of PPAM's in the store by then, the new verdict and "Work done" agree but for four: two A5 files with a newline too many, and two P3 answers that report on nothing. None is unknown. The first form of the verdict failed 3,347 right trials: a directory's own size in Onedata lags behind its files. It is left out now.

## The guard and the reset

**The guard** (`scoring.write_targets`) has a rule for each of the nine writing tools among the 23. A list with a writing tool it has no rule for is refused at the start. It judges after the trial; it does not stop a write. Two cases that only the longer list makes possible were wrong, and would have been run again by every resume:

- **A removed rule of a PPAM fixture** (P5 shows two that conflict) could not be placed: HARNESS_ERROR. It is inside the trial now.
- **A deleted trial directory** could not be read: ORACLE_ERROR. In PPAM's scenarios it is read as empty now.

**What the reset does not undo:**

- **Entries made outside the trial's directory, or moved out of it,** stay. The sweep at a run's start takes only `logs*` in the config's own space.
- **Another config's space.** The user's token reaches all of them, and configs run at the same time. A model that writes or deletes there by path fails its own trial, but **the other trial is not flagged**. A rule left on another space's root goes with that config's next teardown, and may cost it a RESET_FAIL first. To rule this out, run one config at a time, or give each a token of its own space.
- **A write outside by an id,** as a listing gives it, cannot be placed: HARNESS_ERROR, with no verdict, and a resume runs the trial again. Every scenario now has a listing and `delete_file`, so look at such records by hand ("unverifiable write").
- **Transfers** are not cancelled. They end when their file is deleted, and stay in the space's log.
- **Rules on nested entries** are removed one by one only for PPAM's scenarios. Elsewhere they go with their file.
- **V, SR and ST scenarios:** a log file that the agent deleted still makes the snapshot unusable (ORACLE_ERROR), so a resume runs that trial again.

## Not verified

- No trial has run in this mode, with any model.
- The verdict was checked on stored records only where it judges by what an older record holds. The reading of the state that a trial of the whole list makes has seen the fake federation alone. Look at the first run's `why` before trusting a count: the directories' sizes above were found on real records, not by a test.
- The scan's seven further sample calls: the first `make k2val-scan K2VAL_OFFER=all` is their first live use.
- `GET metadata/json` of a directory, and the evaluation of a rule that names no provider of the space, were never seen on 25.0. A refusal of either is noted and voids no verdict.
