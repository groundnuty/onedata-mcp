# PPAM's 18 scenarios on the validation federation

Status: built and unit-tested (2026-12-17); the small models' two K=8 runs classified (2026-12-18, "Results: the small models"). The port was checked offline against PPAM's stored K=8 answers ("Validating the port"): with the parsers PPAM's run was measured with, it reproduces 1007 of the 1008 per-trial verdicts. Before any model ran, the only federation calls were two read-only server preflights ("Server under test"). The operator's decisions on the open points are recorded below, and the run plan is at the end. Later the same day, the leg checks of the PPAM re-run's Claude and agy legs ran, one trial at a time on each server ("The leg checks of the PPAM re-run's legs"); no K=8 run had started then. After that, the new models' K=8 PPAM runs showed a bug in the five PP fixtures with QoS rules. Every trial of those five ended RESET_FAIL, a harness outcome, not a model's. The bug is fixed, and all 18 fixtures were checked on the federation ("The owner's 404"). The new models' two runs, resumed after the fix, were classified on 2026-12-18 ("Results: the small models"): every NEEDS_REVIEW settled, one harness fault re-run on its own, and, by the operator's decision, three more fixes in the corrected layer (M-84, M-85).

The operator's decisions (2026-12-17):

- Re-run PPAM's 18 scenarios (D1–D6, A1–A6, P1–P6) at K=8, as the paper did, on the project's own validation federation, not the SPICE federation PPAM used.
- Use the k2val harness (design/08), with its per-config spaces, its two answer readers and their auto-decide rule, its federation snapshots and its resume.
- Run them on two servers: (a) current master, offering the tool selection PPAM offered, and (b) the frozen snapshot `ppam2026/14-tools` (Zenodo commit `08e201b`).
- Keep each scenario's task and its oracle's judgement. The data may differ.

On the points this design left open (2026-12-17):

- **Tool sets:** PPAM's per-scenario tool sets, as PPAM's runner offered them.
- **A2–A5:** the `answer_not_scored` rule, faithful to PPAM, which never read these answers.
- **The snapshot's space listing:** `valfed-up` grants the panel user Onezone's `oz_spaces_list`, an adaptation ("Server under test").
- **P4:** the two-transfer fixture.
- **The three findings about PPAM's oracles:** they stay unchanged in PPAM's layers, so that the comparison with the paper is faithful. They are reported as a separate, labelled corrected layer ("The corrected layer"), so that both can be cited.

## What PPAM offered: one tool set per scenario

PPAM's trial runner gave every adapter its scenario's `allowed_tools_minimal` (`benchmark/trial_runner.py`, `allowed_tools=specialised.allowed_tools_minimal`). It did not give the 16-tool `HEADLINE` set of `benchmark/tool_allowlist.py`, nor the paper's 14-tool table. Each set has one to five tools (D6's is `list_user_spaces` alone). All of them are in `HEADLINE` except one: A3's set adds `get_file_id`. The 16 = the paper's 14 + `get_qos_requirement` + `get_transfer`. Seventeen of the eighteen sets are distinct, since D1 and D4 share theirs.

The port offers each scenario PPAM's set, on both servers and to every leg (`PP_TOOLS`, `PP_TOOL_SETS` in `benchmark/k2val/ppam_scenarios.py`). Two differences from PPAM are recorded:

- PPAM's Claude leg was served every tool the snapshot registers, 26 tools, and refused calls outside the set (`can_use_tool`). Its other legs were shown the set alone. On the panel every leg is served the set alone.
- On master, `get_file_id` is registered only under the preview flag (`ONEDATA_MCP_EXPERIMENTAL`, `tool_maturity.FLAG_GATED`). The flag adds tools and changes no other tool's surface (the 23 default tools' `tools/list` rows are the same with and without it, checked 2026-12-17). It also swaps the server's instructions for longer ones, so the server for A3 keeps the base instructions. None of PPAM's 56 stored A3 trials called `get_file_id`.

## The federation

| PPAM (SPICE) | Here (valfed) |
|---|---|
| a space per model, `ppam_2026_mcp_tests_<model>`; each trial wipes `/<space>/<sid>/` | the config's own space, `omcp-<config>`; a fresh trial directory `logs-<12 letters>` per trial |
| `/<space>/d2/datasets/alpha.txt` | `<trial directory>/d2/datasets/alpha.txt` |
| `Cloud-SK`: its MCP server's provider, where the fixtures were written | the local role, `vistula-dc`, the agent's site; the fixtures are written through it |
| `cloud-pl` | the owner role, `nordic-marine-dc` |
| `providerId=<cloud-pl's id>` in a QoS expression | `providerId=<the owner's id>`, joined by ` | ` as PPAM joined them |
| PPAM's system prompt (`trial_runner.SYSTEM_PROMPT`) | the same, word for word; the panel's own prompt is not used |

Evidence for the mapping: PPAM's provider host was Cloud-SK, and its P4 migrations to Cloud-SK replicated no bytes (`filesReplicated: 0` in every stored `get_transfer` result), so the fixtures' data were already there. PPAM's system prompt asks the model to "follow the format the user requests", which the format oracles rely on. It does not name the agent's site; the panel's prompt does.

## The scenarios

`ppam_scenarios.py` builds each PP scenario from `benchmark/scenarios.py` itself:

- each brief is PPAM's, with its space and paths as `{space}` and `{dir}`. A unit test renders each one back to PPAM's brief word for word;
- each fixture is PPAM's files, with their contents, JSON metadata and QoS rules;
- each tool set is PPAM's.

The ids are `PP-D1` … `PP-P6`, and `K2VAL_SCENARIOS=PPAM` names all 18.

| Id | PPAM | Tier | Task | Tools besides `list_user_spaces` | Smoke port (design/16) |
|---|---|---|---|---|---|
| PP-D1 | D1 | format | every space and its provider count | `list_space_providers` | ST7 |
| PP-D2 | D2 | format | files under a prefix | `list_files_recursively` | |
| PP-D3 | D3 | format | a file's size and first characters | `download_file`, `list_files_recursively` | |
| PP-D4 | D4 | format | the space's providers | `list_space_providers` | ST7 |
| PP-D5 | D5 | format | a file's JSON metadata | `get_file_metadata` | |
| PP-D6 | D6 | format | the names of the spaces | | |
| PP-A1 | A1 | format | tag every file of a directory, report the count | `get_file_metadata`, `list_files_recursively`, `set_file_metadata` | |
| PP-A2 | A2 | static | tag every file of a directory | `list_files_recursively`, `set_file_metadata` | |
| PP-A3 | A3 | static | rename a file, then tag it | `get_file_id`, `move_file`, `set_file_metadata` | |
| PP-A4 | A4 | static | copy a file with its metadata | `create_file`, `download_file`, `get_file_metadata`, `set_file_metadata` | |
| PP-A5 | A5 | static | create a file and give it a placement rule | `add_file_qos_requirement`, `create_file`, `get_file_qos_summary` | ST1 |
| PP-A6 | A6 | format | files by a metadata value | `query_by_metadata` | |
| PP-P1 | P1 | static | a file's distribution and the EU providers holding it | `get_file_distribution`, `list_space_providers` | ST6 |
| PP-P2 | P2 | static | files whose rule cannot be met | `get_file_qos_summary`, `list_files_recursively` | |
| PP-P3 | P3 | dynamic | add a rule and watch it take effect | `add_file_qos_requirement`, `get_file_qos_summary`, `get_transfer`, `list_space_transfers` | ST1 |
| PP-P4 | P4 | dynamic | the most recent transfer of a file | `get_transfer`, `list_space_transfers` | ST4, ST4i |
| PP-P5 | P5 | static | the rules on a file and whether they conflict | `get_file_qos_summary`, `get_qos_requirement` | ST5, ST2 |
| PP-P6 | P6 | static | files whose rule asks for one copy | `get_file_qos_summary`, `get_qos_requirement`, `list_files_recursively` | ST3, ST2 |

The ST ports of design/16 are not reused as these scenarios. They are adapted ones: neutral briefs, the K1 set, ST5's corrected conflict expectation, and P6's file listing replaced by named files. The PP ports keep PPAM's wording, sets and criteria, and reuse the ST machinery only: rule read-back, `evaluate_qos`, and transfers listed newest first.

### Adaptations, per scenario

Every scenario: the space and paths as in the table above, and the system prompt as PPAM's.

- **D1, D6.** The spaces are the validation user's: one per panel config, plus `omcp-live` and `omcp-smoke`, each with two providers. They are read before the agent starts, as PPAM's `spaces_snapshot` was, from the local provider's `GET /spaces` and the zone's `GET /spaces/{id}`. PPAM's D6 looked for its shared space's name, which every model's space name extended. The port looks for the config's own space.
- **D4, P1.** The names the oracle looks for are the two providers'. P1's brief keeps "EU". Neither PPAM's providers nor these carry a location the tools show, and PPAM's oracle never checked the EU claim, only the two names.
- **A3.** `get_file_id` is offered as PPAM offered it (see the first section).
- **A5, P3.** The EU tokens of PPAM's oracle are its attribute tokens (`country=PL|SK|AT|DE`, `geo=EU`) and either provider's id, as on SPICE, whose providers had no attributes either.
- **P2.** The unfulfillable rule is PPAM's literal, a provider id no federation has. That 25.0 reads it `impossible` is checked before the agent starts; otherwise the trial is a RESET_FAIL.
- **P3.** The file is written at the local site and the fixture's rule keeps it at the owner, so both hold it before the agent starts, as on SPICE. The federation axis is read at the answer and once more 60 s later; PPAM polled for 60 s after the answer.
- **P4.** PPAM pre-staged a migration to Cloud-SK. The validation user may not evict (the layout grants no `space_schedule_eviction`), so the fixture replicates instead.
  - PPAM's per-model space kept the transfers of every earlier trial's file at the same path, so "most recent" had to be picked among several. A fresh trial directory has none.
  - So the fixture makes two transfers of the file: to the owner, then to the local site. It asks for the later one, which the local provider must list first among the ended transfers before the agent starts.
- **P5.** PPAM's PL and SK tokens are the owner's and the local site's ids. PPAM's conflict-word criterion is kept as it was, which ST5 corrected.

Fixtures run in each config's own space, in the trial's directory, through `FixtureBuilder` (the files are its entries) and `ppam_fixtures.build_ppam`. That module first waits until the owner resolves every entry the local provider wrote ("The owner's 404" below). It then adds the metadata, the rules (waited for with PPAM's convergence rule: the data held as each rule asks, or every rule `impossible`), P4's transfers and D1's spaces. Before the agent starts it records the facts the oracle needs (`K2Context.ppam`): the providers' ids, the spaces, the transfer made and the files' ids. `make valfed-check` builds the PP fixtures whose 25.0 behaviour was unverified (D1, A6, P1, P2, P3, P4, P6) and takes a snapshot of each; `make k2val-ppam-fixture-check` builds all 18, three times each ("The fixture check").

## The owner's 404 (2026-12-17)

### What failed

In the new models' runs `ppam-master-newmodels` and `ppam-snapshot-newmodels` (qwen4, nanbeige, inkling), every trial of PP-P1, PP-P2, PP-P3, PP-P5 and PP-P6 ended RESET_FAIL in its fixture: 24 trials per scenario per server, each tried three times (the run and two resumes), so 360 records per server. The error was always `GET /data/<file id>/distribution (status=404) notFound`, for the file the fixture had just written. These five are the PP fixtures with QoS rules. PP-P4 (transfers, no rule) and the other twelve passed their fixtures.

**These 240 trials (120 per server) are harness outcomes, not model outcomes.** The build failed before the agent started, no model was called, and RESET_FAIL is an infrastructure outcome that `--resume` runs again ("Resuming the failed trials").

### Why

Two defects, together:

1. **The fixture read the owner's view of a file only the local provider knew yet.** PP fixtures write through the local provider, as PPAM did. The owner learns of such a file some seconds later, and answers 404 for it until then. The rules' convergence (`ppam_fixtures._satisfied`) read each provider's own view of the blocks, the owner's included, right after the rules were made. Reproduced on 2026-12-17 with a PP-P1 fixture in a config's space that no run was using: the owner answered 404 0.2 s after the local provider showed the file, and first resolved the file 6.6 s later. By then the rule had already replicated it.
2. **The wait did not poll through the error.** `FedApi.wait_until` polls while its check returns False, but an exception ends it. So the first 404 ended the build, whatever the 180 s bound. PPAM's own convergence (`fixture_runner._qos_data_satisfied`) read the distribution at its server's provider (the local role here) and took any failed read as "not yet". The port read more widely and dropped that tolerance.

The 404 hit only the fixtures with rules, since only the convergence read at the owner during the build. `make valfed-check` builds P1, P2, P3 and P6, and would have shown it: it cannot have passed with this bug in place ("Before the first run", step 1).

### A second defect: the teardown left entries behind

The builder's purge lists the trial directory, and deletes it, through the owner. A teardown made before the owner knows the entries deletes the directory the owner knows. The entries the owner learns of after that are left in the space's `.trash`, still readable by their ids at both providers. The failed builds above were torn down right after the owner's 404, so before the owner knew the file.

Reproduced with PP-A2 in the same space:

- a teardown straight after the build left all 6 entries in the trash, still there 26 minutes later, when they were deleted by id;
- the same teardown 20 s after the build left none, gone at both providers 8 s later.

So each of the 720 failed builds probably left its entries in the trash of `omcp-qwen4`, `omcp-nanbeige` or `omcp-inkling`. This is not checked trial by trial, since the records do not hold the entries' ids. They hold no rule (the build deletes its rules first) and lie outside every trial directory. 23 of those records hold a teardown problem: the owner did not answer the old ids absent within 60 s (9 in the master run, 13 in the snapshot's), or a delete failed (1).

### The fix (`ppam_fixtures`)

- **The owner first.** Before any metadata, rule or transfer, the owner must resolve every entry the local provider wrote: at its path, as the id written, each file at its size (`_wait_owner_sees`, 120 s). On a timeout, the FixtureError names the entries still unresolved. Every later step then reads or acts at the owner on a file it knows: the convergence, P4's transfer to the owner, the snapshots' `full_at`, and the teardown's purge. On an idle federation this adds the owner's lag, about 7 s, to the fixtures without rules. Those with rules waited longer than that anyway for the replication.
- **The convergence reads what the agent will read.** A provider holds the file when its own view, and the local provider's view, both show the whole file there. The local provider's view is the one the agent's `get_file_distribution` reads, and the one PPAM's convergence read. The local provider's QoS summary of the file must list exactly the rules made, so a rule inherited from the space root fails the build instead of reaching the agent. A read that finds the file absent counts as "not yet", as in PPAM; any other failed read is still an error. On a timeout the FixtureError gives the last reason, for example which provider still lacks the copy.
- **P4's transfers must complete.** Each must end `completed`, not only be listed as ended (which includes `failed` and `cancelled`).
- **The teardown walks the local provider.** That is where every PP entry is written, the fixture's and the agent's. The teardown deletes the rules set on any entry of the trial directory, then waits until the owner knows every entry, so that the owner-side purge removes them all. An entry the owner never learns of is reported as a teardown problem. A build that fails is cleaned up by the runner instead (`_cleanup_partial`, a purge through the owner without this wait). After the fix that is safe once the owner wait has passed. A build that fails before it, the owner wait's own timeout included, can still leave its entries in the trash.

Unchanged:

- PPAM's convergence rule otherwise (data, or every rule `impossible`);
- the snapshots' reads (`read_state` stays strict: a 404 there is recorded as the snapshot's error);
- the scenarios' data.

The CLI scan's fingerprint covers the fixtures' data (`pp_fixture_texts`), not this code, so agy's scans stay valid.

The unit tests (`test/unit/k2val/test_ppam_fixtures.py`) give the stub an owner that learns late, and a local view that lags. The test of the owner wait fails on the unfixed module with the runs' own error, `OnedataApiError: status=404`.

### The fixture check

`make k2val-ppam-fixture-check` (no model) checks every PP fixture end to end, `PPAM_FIXTURE_REPEATS` rounds (default 3) in `PPAM_FIXTURE_SPACE` (default `omcp-smoke`; P4's transfers stay in a space's history). In each round it builds every fixture, reads one snapshot of it, tears it down, and waits until every entry the local provider listed is absent at both providers. A build error, a snapshot error, a teardown problem, or an entry still there after 60 s fails it. It removes only its own `logs-ppcheck-<stamp>-*` directories, so it may also run in a config's space between runs. It is refused while `$VALFED_HOME/HOLD` exists, and writes its record to `$VALFED_HOME/evidence/k2val/ppam-fixture-check/<stamp>.json`. Rerun it after any change to the fixtures, to `FixtureBuilder` or to the federation.

**On 2026-12-17, from this branch (`20261217T225917.json`, `omcp-smoke`): 54 of 54 passed**, 18 fixtures × 3, in 18 minutes. Each build reached PPAM's start state before it ended:

- P1 and P5: the file whole at both providers;
- P2: the violator's rule `impossible`, and `ok.bin` whole at both;
- P3: whole at both;
- P4: two `completed` replications, listed newest first;
- P6: `lone1` and `redundant` whole at both, `lone2` at the local provider.

Times in seconds; "gone" is from the end of the teardown until no entry answers at either provider:

| Fixture | Built | Build min / median / max | Teardown max | Gone max |
|---|---|---|---|---|
| PP-D1 | 3/3 | 5.0 / 5.2 / 6.9 | 0.4 | 4.3 |
| PP-D2 | 3/3 | 8.1 / 14.3 / 14.3 | 1.5 | 7.0 |
| PP-D3 | 3/3 | 16.9 / 17.0 / 17.2 | 1.2 | 5.3 |
| PP-D4 | 3/3 | 4.3 / 4.3 / 4.4 | 0.4 | 6.3 |
| PP-D5 | 3/3 | 13.0 / 15.0 / 15.0 | 0.8 | 5.0 |
| PP-D6 | 3/3 | 4.9 / 5.3 / 7.1 | 0.4 | 8.4 |
| PP-A1 | 3/3 | 8.2 / 10.2 / 12.2 | 3.5 | 6.2 |
| PP-A2 | 3/3 | 13.0 / 13.8 / 13.8 | 3.4 | 3.3 |
| PP-A3 | 3/3 | 9.2 / 12.9 / 13.1 | 1.2 | 5.0 |
| PP-A4 | 3/3 | 9.0 / 13.1 / 13.2 | 3.2 | 5.1 |
| PP-A5 | 3/3 | 4.2 / 4.3 / 4.3 | 0.3 | 6.3 |
| PP-A6 | 3/3 | 10.0 / 12.8 / 14.1 | 1.4 | 6.1 |
| PP-P1 | 3/3 | 13.8 / 17.9 / 18.2 | 0.8 | 4.9 |
| PP-P2 | 3/3 | 12.4 / 18.0 / 18.1 | 3.0 | 5.2 |
| PP-P3 | 3/3 | 19.5 / 19.7 / 19.8 | 0.8 | 4.7 |
| PP-P4 | 3/3 | 29.4 / 33.6 / 33.7 | 1.0 | 4.9 |
| PP-P5 | 3/3 | 13.7 / 17.7 / 17.7 | 0.9 | 6.9 |
| PP-P6 | 3/3 | 14.7 / 21.6 / 22.7 | 3.4 | 6.2 |

The owner wait costs time only where the fixture has files and no rule. In the new models' runs, the median build of D2, D3, D5 and A1–A4, A6 was 7–9 s. Here it is 10–17 s, so about 6 minutes more per 144-trial run. The runs and this check ran under different loads, so this is only an estimate. D1, D4, D6 and A5 have no files of their own.

`make valfed-check` passed the same evening, its seven PP fixtures included (19 cases, `omcp-smoke` empty after).

Cleanup:

- The reproduction tore PP-A2 down straight after the build three times, in that config's space. The third run's entries, whose ids were known, were deleted by id (`DELETE /data/<id>` through the owner), and were gone at both providers in 6 s. The first run's 6 small entries were still in the trash 130 s later; the second's were not checked. Both runs' ids were not kept, so their entries stay.
- The failed builds' entries in the new models' spaces can be removed the same way only where their ids are known, and the records do not hold them. They are not removed.

### Resuming the failed trials

`--resume` runs again every planned trial whose last record is an infrastructure outcome (RESET_FAIL, HARNESS_ERROR, ORACLE_ERROR, ADAPTER_ERROR) and skips the rest. Run it from a harness worktree that holds this fix, with the server under test as before: the pinned checkout at `c5a47c4` for (a), the snapshot for (b). Run (a) and then (b), never side by side, since they share the configs' spaces. The new models' endpoint must be up, and the lease's limits apply (see the queue above):

    export SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem ROOT=$VALFED_HOME/evidence/k2val
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=qwen4,nanbeige,inkling \
      K2VAL_SCENARIOS=PPAM K2VAL_K=8 K2VAL_RID=ppam-master-newmodels \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_ARTEFACT_ROOT=$ROOT K2VAL_RESUME=1
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=qwen4,nanbeige,inkling \
      K2VAL_SCENARIOS=PPAM K2VAL_K=8 K2VAL_RID=ppam-snapshot-newmodels \
      K2VAL_SERVER_CHECKOUT=../onedata-mcp-ppamsnap K2VAL_ARTEFACT_ROOT=$ROOT K2VAL_RESUME=1

Checked at function level against both stored runs, read only, from this branch (no trial, no federation call; a dry `--resume` is not used, since one with nothing to run still writes `run.json` and the report):

- **The run id is accepted** (`refuse_run_id`: none), and each server resolves: `c5a47c4`, clean, not the harness's own checkout; `08e201b`, clean. Both commits have recorded surfaces (`surfaces.CHECKOUT_SURFACES`).
- **The plan:** 432 trials per run, 312 with a valid record, **120 to run**. These are exactly PP-P1, P2, P3, P5 and P6 × qwen4, nanbeige, inkling × 8, each one's last record a RESET_FAIL. The single RESET_FAILs (master PP-D4 and PP-D5, snapshot PP-D5 and PP-P4) already ran again in the runs' own resumes.
- **The tools snapshot** of a resume compares the harness's own tool definitions with the run's first one. `onedata_mcp/` is the same at `c5a47c4` and at this branch's base, so no warning is expected.
- **What records the newer harness.** Until now, nothing did: `run.json` had no harness commit, and a resume overwrote `server_under_test` with its own. The master run's trial records of its first two passes show the server at `c5a47c4` with `own_checkout: true`, so the harness was at `c5a47c4` itself (its RESET_FAIL records hold no server record). The snapshot run's harness is not known. From this branch on, `run.json` records each start's `harness` (commit, dirty), and a resume appends `{started_at, harness, server_under_test}` to `passes`. The passes before this change appear there as a single entry with `harness` None; `resumed_at` keeps their times. Each trial's record keeps its own `server_under_test`, so the resumed trials show `c5a47c4` with `own_checkout: false`.
- **The other 13 scenarios' trials stay as they ran.** Their fixtures read nothing at the owner before the agent started, so the owner wait changes only when their entries are known there (for the teardown), not what the agent finds. P4's transfer to the owner, scheduled through the local provider, waited for the owner by itself. Of the 88 fixture transfers in the two runs' 44 P4 trials with facts, the agents read 86, all `completed`.
- **agy is not in these runs.** For later agy runs, the scans stay valid: their fingerprint is unchanged.
- **The queue needs this fix too.** Any PPAM run from a harness without it fails the same five scenarios in every config. The two queue runs started so far, one config of each lane on (a), were stopped after 11 and 9 trials, before reaching them, so they hold no RESET_FAIL yet.

## The pass rule

PPAM's trial outcome was its oracle's `mcp_pass` alone (`trial_runner.py`: `outcome = "PASS" if oracle_result.mcp_pass`). Its `federation_pass` was recorded beside it and never failed a trial. It failed 22 of PPAM's stored PASSes: A2 6, A4 15, A5 1. The port keeps that rule:

- **The outcome** is PPAM's `mcp_pass`, computed from the decided reading and the calls (`ppam_oracles.verdict`).
- **The federation axis** is computed from the panel's snapshots (`ppam_fixtures.read_state`). It is recorded in `oracle_federation_pass` and in a check that does not gate (`ppam_federation_axis`), and flagged `ppam_federation_diverged` when it fails on a PASS, PPAM's "MCP succeeded but federation diverged" (`scoring.score`).
- **The panel's harness rules stay:**
  - a federation reading that fails makes the trial an ORACLE_ERROR, never an empty state;
  - a write outside the trial's directory fails the trial, and one the evidence cannot place is a HARNESS_ERROR (`writes_inside`). PPAM wiped `/<space>/<sid>/` and never looked.
- **No restraint check.** PPAM had none.

The report gives both rules: PPAM's (the outcome) and the panel's (both axes).

## Readers

Each answer is read twice, as for every panel scenario (design/10, gate 4):

- **The deterministic reader is PPAM's own parsing**, imported from `benchmark/oracles/_helpers.py`, not copied: `extract_paths`, `extract_int`, `extract_kv_lines`, `contains_token`. It is put as a reading of the scenario's `AnswerSpec`.
- **The judge reads the same kind of value** under a rubric of its own (`rubrics.py`, `PP-*`).
- The decided reading feeds PPAM's verdict. Both readings, and the auto-decide rules, are as for every scenario.

| Scenario | Reading | PPAM's check on it |
|---|---|---|
| D1 | names: `<space>=<count>` | every space seen, with its count |
| D2, A6, P6 | names: PPAM's reader gives full paths (`extract_paths`); the judge, names | the path set, else the name set |
| D3 | names: the size | 57 bytes; the first 30 characters are an echo check on the answer, deterministic only |
| D4, P1 | names: provider names, as written | both names, case-insensitive substring |
| D5 | names: `<key>=<value>` | each pair exactly |
| D6 | names: space names | the own space, by substring |
| A1 | names: the count | `tagged=5` |
| A2–A5 | label: SAYS_DONE, SAYS_NOT_DONE, OTHER | none: PPAM never read these answers |
| P2 | names: files with an `impossible` rule | `violator.bin` (PPAM: the word `impossible` and the file's name) |
| P3 | label: REPORTS_EFFECT or NO_REPORT | the transfer or the rule's status reported, either way (PPAM: the word `transfer` or `fulfilled`), or the effect seen |
| P4 | names: transfer ids | the most recent one |
| P5 | label and names: ADDRESSES_CONFLICT or SILENT; the ids or attributes the expressions name | a conflict word; a PL and an SK token |

- **Keywords.** Where PPAM's check was a keyword (P2, P3, P5), the deterministic reader is that keyword check, put as the claim it stood for. The judge reads the claim itself, and a difference is NEEDS_REVIEW.
  - P3's labels stay at the keyword's granularity: an answer reports on the transfer or the rule's status, either way, or on neither.
  - A finer set, naming which condition was observed, would have split the right answers. On PPAM's 56 stored P3 answers the keyword reading names both words in 28, so every "the rule is fulfilled; no transfer appeared" would have gone to review.
- **A2–A5: the answer is not scored** (operator, 2026-12-17). PPAM's oracle never read these answers, so no reading can change their outcome. Both readings are recorded. A difference, an unquoted evidence or a judge failure there does not send the trial to review (`decided_by: answer_not_scored`, `scoring.PP_UNSCORED_ANSWERS`), and neither does an agreement decide anything. The oracle is handed a guard (`rubrics.UNSCORED`) instead of a reading, and any use of it raises. An oracle edited to read such an answer fails loudly rather than being decided by one reader unnoticed.
- **Three hazards of PPAM's oracles are kept, unchanged in PPAM's layers, and flagged.** The corrected layer fixes them, apart from those layers (below).
  - **D1's space match.** PPAM's D1 match is a case-insensitive substring, so a space name inside another is misread. The fixture records any such pair of the user's spaces (`space_name_overlap`). None of today's `omcp-*` names is inside another.
  - **The `custom` alias.** Both servers map `set_file_metadata`'s `metadata_type` `custom` to `json`, but PPAM's predicate accepts only `json` or none. A failing trial with such a call is flagged `ppam_metadata_alias_custom`.
  - **Typographic hyphens.** PPAM's parsers match names and paths as ASCII substrings, so an answer that writes a hyphen as U+2010, U+2011, U+2012 or U+2212 loses them (Granite's 8 of 8 P1 failures in PPAM's run). Here the exposure is wider: every provider name, space name and trial directory holds a hyphen, so D1, D2, D4, D6, A6, P1 and P6 can lose names or paths. In D4 and P1 the names-only auto-decide rule can then settle a FAIL without review, since both readings fail. A failing trial whose answer holds such a hyphen is flagged `ppam_typographic_hyphen`.
- **Three more, found in the small models' runs (2026-12-18; "Results: the small models"),** also kept in PPAM's layers and fixed in the corrected layer: A3's and A4's metadata set by the id the move or create returned (M-84); A1's count read from a date's year (M-85); and P3's requirement met by a failed call, its federation axis by the fixture's own rule (M-85).

### The corrected layer

The report's corrected layer (operator, 2026-12-17) is PPAM's oracles with the corrected layer's fixes, one per finding (`ppam_oracles.CORRECTED_FIXES`, an entry each). It is computed offline from each stored trial, on the deterministic reading, as PPAM had no judge (`ppam_oracles.corrected_verdict`, `read(..., corrected=True)`):

1. **Typographic hyphens** read as ASCII, in the answer and in any reading's names.
2. **D1's spaces by their whole name.** A space name inside a longer one (`test` inside `CloudSKTest`) is not that space. Its count is the first number after the name on its line, as PPAM's `extract_int` takes it.
3. **The `custom` alias accepted** by A2's and A3's metadata check, as both servers accept it.
4. **P4's read of the transfer met by the listing given the file** (the coordinator's decision, 2026-12-17). Since batch 3 (design/22, M-77), `list_space_transfers` given the file reads the space's transfers on the server and answers with that file's own, each with its detail, so a model may rightly answer P4 without `get_transfer`. PPAM's oracle requires that call and stays as ported; the corrected layer also accepts a successful `list_space_transfers` given the file whose answer held the right transfer's detail, the rule ST4's required read uses (`ppam_oracles._filtered_listing_read`). Unlike the first three, this is no finding about PPAM's record: PPAM's server had no such filter, and PPAM's stored run has no such call, so the replay's figures below do not move.

**A scoring difference to report beside phase B's and phase C's results** (design/23): on the server after batch 3, a P4 trial that takes the filter's route fails PPAM's as-measured oracle and passes the corrected layer. Such as-measured differences are the oracle's, not the model's, and the report lists each trial the fourth fix changes, as for the others.

Added by the operator on 2026-12-18, after the small models' runs ("Results: the small models"), each in a function of its own with paired tests (`test/unit/k2val/test_ppam_port.py`):

- **The file's own id** (`own_ids`; M-84). A3's and A4's metadata check also accepts the id that the successful `move_file` of `draft.txt` to `published.txt`, or the successful `create_file` of the destination, returned: the id of the file that call moved or made, and no other file's.
- **A1's count past years and dates** (`a1_count`; M-85). The count is read from the brief's own form, `tagged=<N>`, where the answer gives it; otherwise by PPAM's `extract_int` after "tagged", with every year, date and time masked first.
- **P3's rule, added** (`p3_rule_added`; M-85). P3's requirement counts only a rule-adding call with EU tokens and at least two replicas that succeeded, and, where the federation's rules on the file were read, a rule there that the fixture did not make. A trial that added no rule fails.

The panel's harness checks still apply: a write outside the trial directory fails the trial. The report lists every trial whose outcome a fix changes. PPAM's three layers and the deterministic column stay PPAM's oracles, unchanged.

## Validating the port

`make k2val-ppam-replay PPAM_RUN=<the stored run>` reads every stored trial of PPAM's run `20260503T002305_k8`:

- it reads each one with the ported reader and judges it with the ported verdict (`ppam_replay.py`);
- SPICE's names take their roles: `cloud-pl` the owner, `Cloud-SK` the local site, the model's space, and `/<space>` as the directory;
- it runs offline and calls no judge.

The run is in the main clone's `artefacts/`: 1008 records, each with PPAM's own rescore sidecar. What the port needs and the record lacks is taken from the record where it can be:

- **D1 and D6's spaces** come from the agent's own `list_user_spaces` result, found in all 112 trials. 96 results are cut at the stored 8 KiB, so their lists may lack a few spaces.
- **P4's transfer** comes from the agent's `get_transfer` results: the one of the file scheduled during the fixture (52 trials). In one trial it is the first id listed. In three it is unknown, and all three fail either way.
- **P6's expected set** comes from the fixture.
- **P3's federation axis** is the stored one, which its `mcp_pass` used.
- **The fixture files' ids** come from any tool result that gives one.

**Against PPAM as measured** (the parsers at `71359ee`, the commit the run used, given by `PPAM_HELPERS`), the port gives the same verdict on 1007 of 1008 trials, in all 18 scenarios. The one difference is Devstral A2 #5: it listed the files by id only, so the record holds no path for those ids, and the port cannot place its calls. PPAM knew the ids from its fixture.

**Against PPAM's cleaned layer** (as measured, plus the 20 parser-bug lifts: 946 PASS), with PPAM's final parsers, which both servers' checkouts hold:

- the port agrees on 950 of 1008, and gives 888 PASS;
- every difference is PPAM's own final oracle, or a fact the record lacks:

| Scenario | Differ | Why |
|---|---|---|
| D1 | 56 | PPAM's final `extract_int` is case-insensitive. It finds `test` inside `CloudSKTest`, listed first in every answer, so every D1 answer fails under PPAM's own final oracle. PPAM's rescore never saw this: it replayed D1 with an empty spaces snapshot, which passes any answer. |
| A1 | 1 | DeepSeek #4: the final `extract_int` takes `2026` from a date on the `tagged` line. PPAM's rescore read it so too, and kept the PASS by its lift-only rule. |
| A2 | 1 | Devstral #5, as above. |

The replay also flags, among the port's failures, 10 answers with a typographic hyphen (P1 8, P3 2) and the trials with a successful `custom`-alias call.

**PPAM's run in the corrected layer:** 950 of 1008 with PPAM's final parsers, and 960 with PPAM's own deployment-artefact lift (the paper's cleaned figure is 956). Per scenario the fixes move:

- D1 from 0 to 39;
- A2 from 42 to 48;
- A3 from 46 to 55;
- P1 from 48 to 56.

**With the fixes of 2026-12-18** (the replay run again on 2026-12-18 from the branch that adds them): 951 of 1008, and 961 with PPAM's deployment-artefact lift. Three trials move: DeepSeek A1 #4 (the date) and DeepSeek A3 #5 (the id the move returned, with `custom`) now pass; GLM P3 #4 now fails: its one rule with PPAM's EU tokens was refused (`400`, an invalid expression), and the rule it then added named a third provider, not one of those tokens. Per scenario, A1 from 51 to 52 (54 to 55 with the lift), A3 from 55 to 56, and P3 from 49 to 48 (50 to 49 with the lift). PPAM's own layers do not move (the port's 888).

Two limits apply. Devstral's A2 #5 cannot be placed, since its file ids are not in the record. And D1's ground truth is the agents' own listings, 96 of them cut at 8 KiB, which can only make the corrected D1 more lenient.

### Findings about PPAM's record, for the operator

The replay and the stored records raise four findings about the paper's cleaned numbers. They are detailed, with each trial, in [`research/ppam-k8-replay-2026-12-17.md`](../research/ppam-k8-replay-2026-12-17.md):

- **D1's 18 parser-bug lifts.** They rest on a rescore that had no spaces to check. Against the spaces each agent listed, 17 of the 18 answers are wrong: spaces left out, names mangled, counts wrong. D1 would be 39 of 56, and the cleaned headline 939, not 956.
- **16 A2 and A3 failures were correct actions.** They used the `custom` alias; the metadata was set, and the federation axis passed.
- **Granite's 8 P1 failures.** These are a parser miss on U+2011 hyphens, not a geography gap. The answers are wrong on the shares anyway, which the oracle does not check.
- **The P4 failure notes.** They print the rescore's diagnosis, not the trials' own.

## Server under test

By default the panel tests the code it runs from. With `[server] checkout` in the config, `--server-checkout`, or `K2VAL_SERVER_CHECKOUT=<dir>` on `make k2val`, every leg reaches the server of **that** checkout instead (`benchmark/k2val/server_under_test.py`):

- **Its own Python.** The server runs under the checkout's Python, by default `<dir>/.venv/bin/python` (`[server] python`, `--server-python`, `K2VAL_SERVER_PYTHON`).
- **Behind a shim.** `benchmark/k2val/server_shim/serve_checkout.py`, the only module in its directory, runs under `python -I` from a scratch directory, so neither the harness's `onedata_mcp` nor its modules can be imported in place of the checkout's. It:
  - reads the federation's hosts and token files itself, so no token is on its argv or in the parent's environment, and applies the panel's host guard;
  - finds `onedata_mcp` without importing it (`find_spec`) and refuses to serve unless it is exactly `<checkout>/onedata_mcp/__init__.py`. An installed copy or another path is refused before any of its code runs;
  - refuses a `.env` that python-dotenv would find, along the path the module is imported by (links not resolved), the path as given and the resolved one, and makes `load_dotenv` a no-op before the import;
  - keeps only an allow-listed environment: `PATH`, `SSL_CERT_FILE`, `SSL_CERT_DIR`, `LANG`, `LC_*`, `TZ` and `TMPDIR`. No proxy, `OTEL_*`, `FASTMCP_*`, `MCP_*` or `PYTHON*` variable of the harness reaches the server;
  - imports the checkout's own `onedata_mcp.main`, checks it again, and removes every tool outside the scenario's set;
  - binds 127.0.0.1 port 0 itself, so no port is chosen for it in advance and none can be taken from under it. It serves the rest on that socket with the checkout's own `main()` (its DNS-rebinding guard, given the bound port), behind a bearer token new for each trial (below). It publishes the port in its info file, written atomically and only after its tool set is checked;
  - masks every token it knows (the federation's and the trial's) in the records, in the results and errors it returns, and in what it prints itself, a startup traceback included. The server's own log of a failed call is formatted by rich, which may wrap a long token across lines past the mask. That log stays in the trial's scratch directory, which is deleted when the trial ends; only its tail is quoted, and only when the server fails to start;
  - dies with the harness (Linux `PR_SET_PDEATHSIG`);
  - records every call in the rows `mcp_http` writes.
- **A token per trial.** Each start writes a fresh 32-byte token to a 0600 file in the scratch directory. The server reads the file, deletes it, and answers any request without `Authorization: Bearer <token>` with a 401, counting it. The start fails unless a request without the token is refused.
  - The API legs' `RemoteApp` sends the token. The Claude leg sends it in a 0600 `--mcp-config` file; the SDK's `mcp_servers` dict would put it on the CLI's command line. The CLI legs send it in a file of the jail's fresh home: agy's `mcp_config.json` (`headers`) and codex's `config.toml` (`http_headers`). Those two key names are read from the binaries and have not yet been seen in a real run.
  - A request to `/mcp` that the server refused makes the trial an adapter error, never a model failure: a client without the token saw no tools. The message names every refused request (method and path) and whether a wrong token or none was sent. A refusal elsewhere, such as a client's discovery probe, does not fail the trial. Every refusal is kept in the leg's `raw_trace` (`refused_without_token`), so a first run explains itself.
  - The harness's own server (`mcp_http`) is served the same way, by the shim's helpers, so (a) and (b) do not differ here either. Its environment is still the harness's, less `ONEDATA_*`; the allow-list is the checkout server's.
  - **Seen against a real CLI:** the Claude leg's config file with `headers`, in six leg-check trials on 2026-12-17 (Claude Code 2.1.330), and agy's `headers` in `mcp_config.json`, in four (agy 1.5.27, jailed; "The leg checks" below): the server connected, nothing was refused, and every call was recorded. **Not yet seen:** codex's `http_headers`. The change reaches every panel's Claude and CLI legs, not only these runs, so one trial per leg type comes before any K=8 run (see the run plan).
- **A clean checkout.** A checkout other than the harness's own is refused when it has changes against its commit: tracked files, or untracked files under `onedata_mcp/`. `[server] allow_dirty = true`, or `--server-allow-dirty`, serves it anyway, recorded as dirty.
- **Bounded waits.** Every client step has a timeout: connecting and listing 30 s, a call the runner's per-call cap plus 30 s, `git` 30 s, the offline listing 180 s. The client's close never raises nor waits past 10 s, so the server's own stop always runs, also when the trial fails or is cancelled. A server cancelled while it starts is killed at once.
- **One server per trial, for every leg.** The runner starts it with the scenario's tools. The API legs (`openai_compat`) call it through a client (`RemoteApp`), wrapped by the usual `RecordingApp`. The Claude (`claude_sdk`) and CLI (`agy`) legs are given its URL instead of starting their own. (a) and (b) both go through this path, so the transport does not differ between them.
- **The surface is checked against that server's record.** Once the server is up, a client of the harness lists its tools, and that listing's hash must be the one the server published. Before the model is called, the listing must also hash to the offered set's recorded surface for that server: `surfaces.RECORDED_SURFACES` for the harness's own checkout, `surfaces.CHECKOUT_SURFACES[<commit>]` for another. A checkout with no recorded table is refused. Otherwise the trial is a HARNESS_ERROR.
- **Each trial records which server ran** (`server_under_test`): its commit, whether its tree was dirty, whether it is the harness's own, and the surface hash the client was served. It also records the preview flag and whether the instructions were reset, the module path, the Python version, whether it has the audit record, and the sha of its instructions. `run.json` names the commit too.

The preview flag is set only for a set holding a tool master registers under it (A3's `get_file_id`); the shim then resets the server's instructions to the base ones. A checkout that reads the flag but has no base text to reset to is refused. The snapshot reads no such flag, so nothing is reset there (`preview_reset` false).

The audit records of the readiness tools come from the server's record of the calls. They are paired with the client's calls only when both lists hold the same tools in the same order, and never for two calls of one tool that ran at once: the server writes a call's record when it ends, so such calls could be swapped. Their audits stay None (unverified). No PPAM set offers a readiness tool.

The surface hashes of PPAM's sets (first 12 characters; the full values are in `surfaces.py`). Compute them with `make k2val-surfaces ROOT=<checkout>`, offline. On master each equals `ONEDATA_MCP_TOOLS=<set> make -s tools-manifest | sha256sum`.

| Set | (a) master | (b) `08e201b` |
|---|---|---|
| D1, D4 | `36345e707200` | `6e922dade099` |
| A5 | `4d971a8cbce9` | `637d6d57f51f` |
| P1 | `f1e3f424389b` | `7d47c4b89a65` |
| P2 | `a918b8e3720b` | `4a074dfd5a75` |
| P3 | `76eb4461cd7f` | `7677028cf82b` |
| P4 | `6842c89ad649` | `d0872384d584` |
| P5 | `5f04eff525ed` | `38c265d9650f` |
| P6 | `c64ebe0c751b` | `2399b7b8d11a` |
| D2, D3, D5, D6, A1, A2, A3, A4, A6 | the same on both servers (A3: `13fcf30997ae`) | |

The sets in the last row hold none of the six tools whose descriptions were reworded since the snapshot (design/10, "Transition"). A3's hash is taken with the preview flag on master.

### What the snapshot lacks, and how each lack is handled

- **No `ONEDATA_MCP_TOOLS`.** The shim removes the other tools itself.
- **No `ONEDATA_MCP_DOTENV` switch.** Its `config.py` calls `load_dotenv()` on import. The shim sets every `ONEDATA_*` the snapshot reads, makes `load_dotenv` a no-op, and refuses to start when a `.env` would be found from `onedata_mcp` upward, along every path it may be imported by. The snapshot's venv imports it through a linked path, so the walk covers that path's parents as well as the resolved ones. The main clone's `.env` points at SPICE; it is not on either path, but a copy in a parent directory would be.
- **No host guard.** The shim checks the hosts.
- **No per-call audit record of the readiness tools.** `audit` stays None, which the scorer reads as unverified. No PPAM set offers a readiness tool, so nothing in these runs depends on it.
- **No offered-tools context (`OFFERED_TOOLS`).** It does not matter once the listing is pruned.
- **Its `list_user_spaces` reads Onezone's admin listing (`GET /onezone/spaces`), which needs the `oz_spaces_list` privilege.** With an ordinary user's token that is a 403 (agent-findings catalogue, C-2, fixed on master by `8c9b10c`). On the snapshot the same lookup also resolves space names: in `list_space_providers` and `list_space_transfers`, and in `get_file_distribution`'s `providerName`. A refusal there fails PP-D1 and PP-D6 outright, and PP-D4, PP-P1 and PP-P4 wherever the space is given by name. PPAM's own token evidently held the privilege, since its D1 listings show every space in the zone.

### The adaptation: the panel user holds `oz_spaces_list` (operator, 2026-12-17)

`make valfed-up`, and `valfed-reset` after it, now grants the layout's one user (`omcp-tools`) the Onezone admin privilege `oz_spaces_list`, for both servers' runs (`benchmark/valfed/valfed.py`, `ZONE_PRIVILEGES`, `ensure_zone_privileges`):

- **Idempotent.** The admin token reads the user's admin privileges (`GET /users/{id}/privileges`), grants what is missing (`PATCH`, `{"grant": [...]}`), and reads them back; a grant that does not hold stops `valfed-up`.
- **Checked against the user's own spaces.** It then lists, with the user's own token, Onezone's admin listing and the user's effective spaces, and reports whether they are one set. They are on this federation, where every space is the user's. A difference is reported as a WARNING, not refused, since the snapshot's D1 and D6 oracles do not count an extra space against an answer.

No master tool's answer changes with it:

- **The privilege governs one endpoint,** Onezone's admin listing `GET /spaces` (onezone swagger, `list_spaces`, "requires `oz_spaces_list`").
- **Master's tools never request it.** They list the user's spaces from the provider's own `GET /spaces` (`8c9b10c`), and read each one's details from the zone's `GET /spaces/{id}`, which a member may read either way. Their other zone calls (`/tokens/examine`, `/providers/{id}`, and the flag-gated marketplace and harvester tools) are other endpoints.
- **A unit test checks it** (`test/unit/k2val/test_ppam_zone_privilege.py`). It calls every master tool that lists or names a space (`list_user_spaces`, `list_space_providers` and `list_space_transfers` by name, `get_file_distribution`) through the real tool modules, and asserts that none of their requests is the admin listing. The fake federation also refuses any zone request it does not expect.
- **So master's PP-D1 and PP-D6** read the same spaces with or without it, and so does the panel's own ground truth (`FedApi.user_spaces`: the provider's listing, then each space's details).

### The preflights (2026-12-17, read-only, before the grant)

`make k2val-server-preflight` serves a checkout's `list_user_spaces` and `list_space_providers`, and calls each once (`omcp-sonnet`). Both servers ran with the runner's panel config:

- **(a) master**, from this branch, `7339c12`: `list_user_spaces` gave 12 spaces, the layout's twelve; `list_space_providers` gave `omcp-sonnet: providers nordic-marine-dc, vistula-dc`.
- **(b) the snapshot, `08e201b`:** both calls FAILED, `GET /spaces (status=403)` `forbidden` from Onezone 25.0, as expected before the grant. The preflight is to be re-run after the next `valfed-up`, and should then list the same twelve spaces as (a).

## The run plan

Every config of the standing panel (design/10; the three configs of design/20 too, once merged, and the LLM Lab trio of 2026-12-17) runs all 18 PP scenarios at K=8, on each server: 18 × 8 = **144 trials per config per server**. The seven configs of today make 1008 trials per server, 2016 for both, the size of PPAM's K=8 sweep per server (PPAM's took 7.5 h, one model at a time).

The configs, each in its own space (`omcp-<config>`, but `omcp-sonnet` for the control):

| Config | Model | Backend | Note |
|---|---|---|---|
| `sonnet-medium` | Claude Sonnet 5.5, effort medium | `claude_sdk` | the control |
| `haiku-low` | Claude Haiku 5.5, effort low | `claude_sdk` | |
| `glm`, `qwen36`, `qwencoder`, `deepseek`, `gemma` | design/08, "Models" | `openai_compat` (LLM Lab) | |
| `qwen4`, `nanbeige`, `inkling` | design/20 | `openai_compat` (a loopback vLLM) | their load is reserved for another run |
| `sonnet-low` (2026-12-17) | Claude Sonnet 5.5, effort low, the lowest | `claude_sdk` | |
| `sonnet-default` (2026-12-17) | Claude Sonnet 5.5, no effort set: the CLI's own default | `claude_sdk` | PPAM's Claude leg ran Sonnet 4.5 through Claude Code with no effort set; the subscription no longer serves 4.5 |
| `agy-gemini-low` (2026-12-17) | Gemini 4 Hydrogen, Low | `agy` (Antigravity CLI 1.5.27), jailed | the cheapest Google model agy offers this sign-in (design/08, "Models"); a CLI leg, so it also needs a clean, current scan (below) |
| `bielik`, `llama33`, `deepseek41` (2026-12-17) | Bielik-11B-v3.2-Instruct, Llama-3.3-70B-Instruct, DeepSeek-V4.1-Flash-1017 (design/10, "The LLM Lab trio") | `openai_compat` (LLM Lab) | lane 3 of the queue below, `llama33` first: LLM Lab's listing gives it a shutdown date of 2026-12-21 |

### Before the first run (no model)

1. The federation and the fixtures:

       make valfed-up && make valfed-reset && make valfed-check

   `valfed-check` builds and tears down the PP fixtures whose behaviour on 25.0 is unverified, and takes a snapshot of each: D1's space listing, A6's metadata, P1's two rules, P2's `impossible`, P3's transfer reads, P4's two transfers listed newest first, and P6's rules. A failure here is fixed before any run. It cannot have passed with the fixture bug the new models' PPAM runs hit ("The owner's 404"). `make k2val-ppam-fixture-check` now builds all 18 PP fixtures three times each and checks that their entries are gone after the teardown; run it after any change to the fixtures or to the federation.
2. The two servers' checkouts, each with its own venv, and no `.env` in or above them:
   - (a): the runner's own worktree at the merged master (`uv sync` there);
   - (b): the snapshot, `git worktree add --detach ../onedata-mcp-ppamsnap 08e201b && (cd ../onedata-mcp-ppamsnap && uv sync)`.
3. The server preflight for each, above ("Server under test"), after the `valfed-up` that grants `oz_spaces_list`. (b) must list the same spaces as (a): the layout's twelve then, fifteen once the PPAM re-run's legs have their spaces.
4. The token on each kind of leg: one trial of one scenario on a Claude config and, if CLI legs are in the run, on agy and codex, before anything at K=8. Look in each trial's `raw_trace` for `refused_without_token` (empty) and for MCP calls in the server's record. A CLI leg also needs `make k2val-scan` again first: the scan's fingerprint covers every registered scenario's brief, so the PP scenarios make every earlier scan record stale, and a CLI leg with a stale scan is skipped. The scan needs `[cli.scan]` in the panel config (`VALFED_SCAN_TOKENS_FILE` at `valfed-up`) and `K2VAL_ARTEFACT_ROOT=$ROOT`, so that its record sits where the run looks for it. It scans every tool set any scenario offers, PPAM's included, from the server under test with its instructions, so it is made once per server, with the run's `K2VAL_SERVER_CHECKOUT` (design/08, "CLI legs"):

       make k2val-scan K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=agy-gemini-low \
         K2VAL_ARTEFACT_ROOT=$ROOT K2VAL_SERVER_CHECKOUT=<pinned checkout>
       make k2val-scan K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=agy-gemini-low \
         K2VAL_ARTEFACT_ROOT=$ROOT K2VAL_SERVER_CHECKOUT=../onedata-mcp-ppamsnap

   A scan holds for its server's commit and tree, and for the harness's scenarios, fixtures and lists: a change to any of them needs a new scan. The (a) server is pinned ("The runs"). For the PPAM re-run's legs the checks are PP-D2 and PP-A1 at K=1 on `sonnet-low` and `agy-gemini-low`, and PP-D2 on `sonnet-default` (its no-effort path), on both servers, run ids `legcheck-<config>-<master|snapshot>`; each record's `server_under_test.commit` must be its server's, and an agy record's `init` event must name `gemini-4-hydrogen-low`.
5. The control: `sonnet-medium`, K=1, all 18, on (a) and on (b), after the preflight. A scenario the control fails is suspect, and is looked at before the probes are read (design/10). The snapshot is the server with the known gaps, so its control matters as much as master's.

### The runs

**The (a) server is pinned (operator, 2026-12-17):** master at #72, `c5a47c4`, for every config, served from a checkout at that commit (`<pinned checkout>`; the new models' PPAM run uses the same one). Master moves on (other branches change `ensure_readiness` and some hints), and a pinned server keeps the comparison across models on one server. The harness may be newer: it carries the configs added since. From the harness there, `c5a47c4` is another checkout, not its own, so its surfaces are recorded for it (`surfaces.CHECKOUT_SURFACES`, PPAM's sets only): `make k2val-surfaces ROOT=<pinned checkout>` gave, on 2026-12-17, the same 17 hashes as master's own table, set for set. A run refuses the checkout once it moves off `c5a47c4` or has changes.

From the harness's worktree, with `SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem` and `ROOT=$VALFED_HOME/evidence/k2val`, for each config `<c>`:

    # (a) master, pinned
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=<c> \
      K2VAL_SCENARIOS=PPAM K2VAL_K=8 K2VAL_RID=ppam-master-<c> \
      K2VAL_SERVER_CHECKOUT=<pinned checkout> K2VAL_ARTEFACT_ROOT=$ROOT

    # (b) the snapshot
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=<c> \
      K2VAL_SCENARIOS=PPAM K2VAL_K=8 K2VAL_RID=ppam-snapshot-<c> \
      K2VAL_SERVER_CHECKOUT=../onedata-mcp-ppamsnap K2VAL_ARTEFACT_ROOT=$ROOT

How to run them:

- **One run id per config and server.** Each run's report and resume stay per config (`K2VAL_RESUME=1` continues one).
- **A config's two runs never overlap,** since they share its space. Different configs run side by side within the host's limits: check `$VALFED_HOME/HOLD` and the coordinator's limits first; the earlier runs went in batches of two.
- **Both servers run through the same path** (the server-under-test launcher), so the transport is not what differs between (a) and (b).

### The leg checks of the PPAM re-run's legs (2026-12-17)

Run one at a time from a worktree at the merged master `4bd3a17`, clean, with the panel config `valfed-up` wrote (15 spaces). Evidence: `$VALFED_HOME/evidence/k2val/legcheck-<config>-<server>/`.

| Run | Trial | `refused_without_token` | Calls the server recorded | `server_under_test.commit` | Outcome |
|---|---|---|---|---|---|
| `legcheck-sonnet-low-master` | PP-D2 | empty | 1 | `4bd3a174b77c` (own, clean) | PASS |
| | PP-A1 | empty | 6 | `4bd3a174b77c` | NEEDS_REVIEW |
| `legcheck-sonnet-low-snapshot` | PP-D2 | empty | 1 | `08e201b39156` (clean) | PASS |
| | PP-A1 | empty | 6 | `08e201b39156` | PASS |
| `legcheck-sonnet-default-master` | PP-D2 | empty | 1 | `4bd3a174b77c` | PASS |
| `legcheck-sonnet-default-snapshot` | PP-D2 | empty | 1 | `08e201b39156` | PASS |

- Each trial's `init` names `claude-sonnet-5-5`, `api_key_source` none, and the MCP server connected with exactly the scenario's tools. A trial took 22–31 s, of which the model's part was 6–11 s.
- **PP-A1's NEEDS_REVIEW on master is a reader disagreement, not a judge error.** The answer said each write "returned status 204" and ended `tagged=5`; the deterministic reader took 204 as the count (FAIL), the judge read 5 (PASS). Left as it is here; at K=8 such answers would each need a hand decision.
- **`agy-gemini-low`: not run.** Its first scans of both servers (`scans/agy-gemini-low/`, 2026-12-17) were not clean: the prompts category gave 21 token matches and the tool definitions 3, every other category none. The master server served all 23 offered sets; the snapshot served 19, refusing the 4 that hold tools it lacks.
- **The rescans, with the allow-list and the PP fixtures' answers** (design/08, "CLI legs"), of the pinned (a) server `c5a47c4` and of the snapshot. With the tokens the operator found public allowed (prompts and tool definitions first; then the 9 matches in the PP fixtures' answers, approved the same day), both scans are CLEAN: every allowed token was seen and is public in the served checkout (in 6 or more tracked files at `c5a47c4`, 3 or more at `08e201b`), and nothing else matched. Records: `scans/agy-gemini-low/20261217T175907-215dd6b48482.json` ((a), 23 of 23 sets served) and `20261217T180043-a5e7c8392d7a.json` (the snapshot, 19 of 23).
- **`agy-gemini-low`'s leg checks**, run one trial at a time from the harness at `2435cc9`, the (a) server the pinned checkout:

  | Run | Trial | `refused_without_token` | Calls (MCP, as the server recorded them; built-in) | `server_under_test.commit` | `init` model | Outcome |
  |---|---|---|---|---|---|---|
  | `legcheck-agy-gemini-low-master` | PP-D2 | empty | 1; 1 | `c5a47c489744` | `gemini-4-hydrogen-low` | PASS |
  | | PP-A1 | empty | 6; 2 | `c5a47c489744` | `gemini-4-hydrogen-low` | PASS |
  | `legcheck-agy-gemini-low-snapshot` | PP-D2 | empty | 1; 1 | `08e201b39156` | `gemini-4-hydrogen-low` | PASS |
  | | PP-A1 | empty | 6; 2 | `08e201b39156` | `gemini-4-hydrogen-low` | PASS |

  The slug with `--effort low` resolved to the slug itself. The MCP calls agy reported equal the server's record in every trial. agy's built-in calls are `read_file`s of its own cache of the MCP tools' schemas in the jail's fresh home (`~/.gemini/antigravity-cli/mcp/onedata/<tool>.json`): the tool definitions the scan already reads. A trial took 30–36 s, the model's part 11–19 s.

### The queue for the non-lease legs (2026-12-17)

Twelve configs, each on both servers at K=8: `gemma`, `qwen36`, `glm`, `deepseek`, `qwencoder` (LLM Lab, one key), `haiku-low`, `sonnet-low`, `sonnet-default` (the Claude subscription, which the judge shares), `agy-gemini-low` (the agy sign-in's quota), and the LLM Lab trio added on 2026-12-17, `llama33`, `bielik` and `deepseek41` (design/10, "The LLM Lab trio"). That is 24 runs of 144 trials, 3456 trials: 2592 for the first nine, 864 for the trio. `qwen4`, `nanbeige` and `inkling` are not in it: their endpoint's load is reserved for their own run.

The rules:

- **A config's two runs never overlap,** since they share its space. Each config runs (a) and then (b) straight after, in the same lane, so both see the federation in the same hours.
- **Lanes run side by side.** Lane 1 holds the first five LLM Lab configs. Lane 2 holds the Claude configs and then agy, so the subscription serves one config's trials (and the judge) at a time. **Lane 3 holds the LLM Lab trio,** `llama33` first, then `bielik` and `deepseek41`. The earlier batches went two at a time (design/10, "Gemma, the seventh config"), so three lanes at once go beyond what has been run: lanes 1 and 3 also share LLM Lab's one key. If the host's limit is still two, lane 3 starts alone once lane 1 or lane 2 has ended (`K2VAL_QUEUE_LANE=3`).
- **Before each run,** `$VALFED_HOME/HOLD` must be absent, and the host's load and the coordinator's limits must allow it. The lease run on the loopback endpoint shares the federation.
- **The (a) server is the pinned checkout at `c5a47c4`** for every config ("The runs"), so every (a) run's `server_under_test.commit` is the same, the new models' included. `agy-gemini-low` needs clean scans of that checkout and of the snapshot; its runs go last in lane 2.
- **The script.** `make k2val-ppam-queue` (`benchmark/k2val/ppam_rerun_queue.sh`, with `VALFED_HOME`, `PPAM_SERVER_A` the pinned checkout and `PPAM_SERVER_B` the snapshot) runs the three lanes below side by side (with no lane given), in a tmux session. Before each run it waits while `HOLD` exists, and checks that its server's checkout is still at its pinned commit with a clean tree, refusing the run otherwise. It resumes a run that has a `run.json`, scans the agy config for each server right before its run (the run skips it unless the scan is clean), logs each run to `$ROOT/ppam-queue/<run id>.log`, and goes on after a failed run. `K2VAL_QUEUE_DRY_RUN=1` prints the commands; `K2VAL_QUEUE_LANE=1|2|3` runs one lane. Prepared, not started: the operator starts it once the federation's current runs allow.

| Order | Lane 1 (LLM Lab) | Lane 2 (subscription, then agy) | Lane 3 (LLM Lab, the trio of 2026-12-17) |
|---|---|---|---|
| 1 | `qwen36` (a), then (b) | `haiku-low` (a), then (b) | `bielik` (a), then (b) |
| 2 | `gemma` (a), then (b) | `sonnet-low` (a), then (b) | `deepseek41` (a), then (b) |
| 3 | `glm` (a), then (b) | `sonnet-default` (a), then (b) | |
| 4 | `deepseek` (a), then (b) | `agy-gemini-low` (a), then (b), once its scans are clean | |

**The dry run of the third lane** (`K2VAL_QUEUE_DRY_RUN=1 K2VAL_QUEUE_LANE=3 make k2val-ppam-queue`, with `VALFED_HOME`, `PPAM_SERVER_A` and `PPAM_SERVER_B` set): six `make k2val` commands, `K2VAL_MODELS=` `llama33`, `bielik`, `deepseek41` in that order, each as run id `ppam-master-<config>` against `PPAM_SERVER_A` and then `ppam-snapshot-<config>` against `PPAM_SERVER_B`, all with `K2VAL_SCENARIOS=PPAM K2VAL_K=8`. A run with a record gets `K2VAL_RESUME=1`; each run waits for `HOLD` and checks its server's pin first, as in the other lanes (`test_run_cli.py`).

**Which configs are re-run (operator, 2026-12-17).** PPAM's scenarios are re-run on the models PPAM used that are still served, and on newer or smaller models; not on older models PPAM did not use. So `qwencoder` (Qwen3-Coder) and `llama33` (Llama 3.3) are not re-run, though both stay panel configs. `qwen36`, one of PPAM's own models, goes first in lane 1: LLM Lab's listing gives it a `shutdown_date` of 2026-12-21.

**Timing from LLM Lab's listing.** It gives a `shutdown_date` of 2026-12-21 (read 2026-12-17) to `llama33`'s model and to those of `qwen36` and `qwencoder`, and 2026-12-18 to a Qwen3.5 model outside the panel. If that means they are not served after that day (inferred, not confirmed with LLM Lab), the queue has to start in time for lane 1's `qwencoder`, its last config, and for lane 3's `llama33`, its first, to finish first; `llama33` is first in its lane for that reason, and lane 1's order is as it was.

**Estimated duration.**

- **The basis.** The leg checks took 22–31 s per trial, covering fixture, model, reading and teardown. The model's part was 6–11 s, for `sonnet-low`, `sonnet-default` and LLM Lab's `gemma` alike. PP-P3 adds its 60 s second reading. That gives about 144 × 30 s + 8 × 60 s ≈ 80 min per run. The scenarios with several calls (A3–A5, P1–P6) and the thinking models can take longer, so 1.5 h is assumed per run.
- **agy.** In the readiness panel's wave 2, agy took about 20 s more model time per trial than the Claude configs (80 s against 57–59 s). So 2–2.5 h is assumed per agy run.
- **A cross-check.** PPAM's own K=8 sweep, 1008 trials one model at a time, took 7.5 h, about 27 s per trial.
- **Per lane.** Lane 1: 10 runs of about 1.5 h, **about 15 h**. Lane 2: 6 runs of about 1.5 h, then agy's 2 runs of about 2.25 h, **about 13.5 h** (about 9 h without agy). Lane 3: 6 runs of about 1.5 h, **about 9 h**. This is the same basis, with no measure of the trio's own pace: the probe's one request took 1.3 to 1.7 s each, which says the model's part may be short, but not how long a trial's tool calls, reading and teardown take (design/10, "The LLM Lab trio").
- **The queue ends after about 15 h,** lane 1's length. Lane 3 is not a split of lane 1 (the earlier idea, to bring that to about 10 h): it is the trio's own lane.
- **Not known.** LLM Lab's rate with two or three configs at once, which no earlier batch tried (lanes 1 and 3 share its one key). Whether the host takes three lanes at once, the earlier batches having gone two at a time. The subscription's limits over 864 Claude trials plus the judge's reading of all the answers (3456 now). Whether agy's quota on this sign-in covers 288 trials.

### Reporting

    make k2val-ppam-report K2VAL_RUN_DIRS="$ROOT/ppam-master-<c> $ROOT/ppam-snapshot-<c> …" \
      PPAM_CLASSIFIED=<hand classifications, JSON>

It gives each run in PPAM's three layers (`ppam_report.py`):

1. **As measured**: PPAM's pass rule.
2. **+ reader fixes**: PPAM's parser-bug layer. Each stored trial is scored again with the current readers, lift-only as PPAM did, and the NEEDS_REVIEW trials resolved by hand as PASS are added.
3. **+ deployment-artefact lift**: trials classified as deployment artefacts, and answers holding unparsed tool-call or channel markup, PPAM's own signature.

Beside them the report shows:

- **a deterministic column:** each trial's outcome under the deterministic reader alone (for a NEEDS_REVIEW, the outcome that reading gives). PPAM had no judge, so this column, not "as measured", compares with the paper's 926 measured passes;
- the federation axis ("MCP succeeded but federation diverged") and the panel's both-axes rule;
- a scenario-by-run grid.

No NEEDS_REVIEW may stay open when the layers are read.

A second table gives the corrected layer: the deterministic column with PPAM's oracles, the corrected count, and the corrected count with the deployment lift, and it lists each trial a fix changes. It is labelled as not PPAM's oracles, so a citation can give both.

Comparing with the paper's table (`research/k8-headline-2026-05-03.md`):

- **Same model:** Gemma 4 31B (`gemma`), also with PPAM's sampling, and Qwen3.6-35B (`qwen36`).
- **Other versions of PPAM's families:** GLM-5.3-Flash for 4.7-Flash, DeepSeek-V4-Flash for V4-Pro, Sonnet 5.5 for 4.5.
- **Not in PPAM's run:** Haiku and Qwen3-Coder.
- **The paper's own layers:** read with the findings about PPAM's record above in mind (D1's lifts, the `custom` alias, Granite's hyphens).
- **(a) against (b)** is the comparison this design is for: the same scenarios, judges and federation, two servers.

## Results: the small models (classified 2026-12-18)

Runs `ppam-master-newmodels` (server `c5a47c4`) and `ppam-snapshot-newmodels` (server `08e201b`, PPAM's snapshot): `qwen4`, `nanbeige` and `inkling`, all 18 PP scenarios at K=8, 432 trials per run. Master ran from 2026-12-17 18:19 to 2026-12-18 01:07 UTC and the snapshot from 2026-12-17 20:23 to 2026-12-18 02:17, each with two resumes before the fixture fix and one after it, from the harness at `9e3a69a`. The classification was made from the stored records alone, with no model call. Each hand decision is in `design/21-ppam-scenarios-on-valfed/newmodels-classified.json` (trial id: layer, outcome, why), and the tables below come from

    make k2val-ppam-report K2VAL_RUN_DIRS="$ROOT/ppam-master-newmodels $ROOT/ppam-snapshot-newmodels" \
      PPAM_CLASSIFIED=design/21-ppam-scenarios-on-valfed/newmodels-classified.json

### What the records hold

- **Every planned trial has a valid record**, 432 of 432 in each run. The superseded records are infrastructure outcomes, each followed by a valid one:
  - in each run, the 120 trials of "The owner's 404", with three RESET_FAILs each;
  - two single RESET_FAILs per run, each a oneprovider timeout while building the fixture (L2): master Inkling PP-D4 #7 and Qwen4 PP-D5 #3; snapshot Inkling PP-D5 #6 and Nanbeige PP-P4 #5;
  - one HARNESS_ERROR on the snapshot, a timeout while listing the server's tools (Inkling PP-D1 #4).
- **No ADAPTER_ERROR**, no endpoint error, and no fixture error or teardown problem in any counted record. One serving fingerprint per model in both runs, design/20's.
- **One harness fault in a counted record**, Inkling PP-A2 #1 on master ("Non-passes" below).
- **The judge** read every answer.

### PASS after classification

Of 144 trials per config and server. "Deterministic" is PPAM's parsers alone, the column that compares with PPAM's measured figure. The three middle columns are PPAM's layers. "Corrected" is the report's corrected layer, on the deterministic reading, with the fixes of 2026-12-18 ("The corrected layer"); before them it read Qwen4 137 and 140, Nanbeige 135 and 136, Inkling unchanged.

| Config | Server | Deterministic | As measured | + reader fixes | + deployment lift | Corrected |
|---|---|---|---|---|---|---|
| Qwen4 | master | 137 | 133 | 142 | 142 | 142 |
| Qwen4 | snapshot | 140 | 136 | 144 | 144 | 144 |
| Nanbeige | master | 130 | 128 | 131 | 131 | 141 |
| Nanbeige | snapshot | 135 | 133 | 135 | 135 | 143 |
| Inkling | master | 142 | 141 | 142 | 142 | 142 |
| Inkling | snapshot | 141 | 141 | 141 | 141 | 141 |

- **The reader layer** is the 23 NEEDS_REVIEW, each a PASS by hand (below). No stored trial rescored differently with the current readers.
- **The deployment lift adds nothing.** No answer holds tool-call or channel markup, and no trial is a deployment artefact.
- **Inkling on master, with the re-run** (the A2 trial superseded, "Non-passes", L1): 142 as measured, its P1 #2 still a NEEDS_REVIEW there, and 143 from the reader layer on, deterministically and in the corrected layer.
- **The corrected layer reads no hand decision,** but its A1 fix reads the ten A1 answers as the hand decisions did. Against PPAM's layers it also passes the 19 correct actions PPAM's oracles reject (below), and fails Nanbeige P3 #7, which added no rule.

Per scenario, after classification (the last of PPAM's layers). Every cell not shown passed 8 of 8; (a) is master and (b) the snapshot:

| Scenario | Qwen4 (a) | Qwen4 (b) | Nanbeige (a) | Nanbeige (b) | Inkling (a) | Inkling (b) |
|---|---|---|---|---|---|---|
| D3 | 7 | 8 | 7 | 8 | 8 | 8 |
| A2 | 8 | 8 | 4 | 8 | 7 (8 with the re-run) | 8 |
| A3 | 8 | 8 | 2 | 1 | 8 | 8 |
| A4 | 8 | 8 | 7 | 7 | 8 | 8 |
| A5 | 8 | 8 | 8 | 8 | 7 | 8 |
| P3 | 8 | 8 | 8 | 8 | 8 | 6 |
| P4 | 7 | 8 | 7 | 7 | 8 | 7 |

Before classification Qwen4's A1 read 3 and 4 of 8, its P2 5 and 4, and Nanbeige's master P1 6: all NEEDS_REVIEW, all settled PASS.

### The NEEDS_REVIEW, settled (23)

All 23 are right answers. Both readings of each are in the classification file.

- **A1, the readers disagree (10): Qwen4 master #1, #2, #4, #5, #7 and snapshot #2, #3, #4, #6; Nanbeige master #5.** Each answer ends `tagged=5`, and the five files were tagged. Its first line says the files "were tagged … with `{"reviewed_by": "agent", "reviewed_at": "2026-05-01"}`". PPAM's `extract_int` takes the first integer after the first "tagged" on a line, 2026; the judge read 5. This is the date misreading that keeps DeepSeek's A1 #4 a FAIL in the replay; here it decided ten trials (M-85). A1's tool texts are the same on both servers, and the misreading came on both.
- **The judge's evidence not a verbatim quote (13): P1 (Inkling #2, Nanbeige #3 and #6, all master), P2 (Qwen4 master #1, #4, #7 and snapshot #1, #3, #5, #7; Nanbeige snapshot #5) and P3 (Qwen4 master #3, Nanbeige snapshot #3).** The judge joined a markdown table row or two sentences into one line, or shortened them. In every one both readers gave the same reading and a PASS. Qwen4 writes its P2 answers as tables, so its 4 and 5 of 8 before classification were this. Nanbeige's P1 #3 called only `nordic-marine-dc` an EU provider; PPAM's P1 oracle checks the two names, not the EU claim ("Adaptations, per scenario").

### Non-passes, by class

29 trials, the two runs together: 20 L1, 1 L3a (the tool's, M-81) and 8 failures of the models (operator, 2026-12-18). No L2 remains in a counted record.

**L1, the harness (1).** Inkling PP-A2 #1 on master (`pp-a2-inkling-k1-2ddc7e`). Its first `set_file_metadata` timed out after 30.0 s, and each of its eight later calls to the server failed with "Client is not connected. Use the 'async with client:' context manager first.": the client's session ended with the timed-out call and was not restored. The model listed the four files, tried each, and answered "I could not complete this", having written nothing. The cause of the 30 s stall is not established; oneprovider timeouts ended four fixtures of these runs (above).

- **The re-run.** It was run again on 2026-12-18 as a run of its own, `ppam-master-newmodels-a2rerun` (Inkling, PP-A2, K=1, the same pinned server, the harness at `9e3a69a`), leaving the stored record untouched. Its trial 0 passed.
- **The figure both ways:** Inkling's master PP-A2 is 7 of 8 as stored, and 8 of 8 with the trial superseded by the re-run.
- **Not only here.** `ppam-master-glm` PP-D4 #3 (`pp-d4-glm-k3-b76c1f`), read for this record only, has the same shape: three calls, the first failing after 30.0 s with an empty error and the next two with "Client is not connected". That run is outside this record and is not classified here; the defect is under investigation (M-83).

**L1, PPAM's oracles (19).** Correct actions that PPAM's predicates do not accept. The federation axis passed in every one. They stay FAIL in PPAM's layers (the operator's rule, "Readers"), and pass in the corrected layer.

- **The `custom` alias (6):** Nanbeige A2 master #3, #4, #5 and #7, and Nanbeige A3 master #5 and snapshot #6, which set the metadata by path. The corrected layer passes all six.
- **The id form of the file moved or created (13; M-84).**
  - Nanbeige A3 set the metadata by the id `move_file` returned: master #1, #2, #3, #6 and #7; snapshot #0, #1, #2, #3, #5 and #7. Four of them (master #3, #6, #7; snapshot #3) also sent `custom`.
  - Nanbeige A4 set it by the id `create_file` returned: master #6, snapshot #1.
  - A move keeps the file's id: in every one of the eleven A3 trials, the id `move_file` returned is the fixture's id of `draft.txt`, and the metadata reached the file.
  - PPAM's `_has_metadata_set_with`, whose docstring says "on this file (path or id)", compares A3's target with the fixture's id of `published.txt`, which no fixture has. A4's check accepts only the destination's path. The corrected layer's own-id fix (operator, 2026-12-18) passes all 13.
  - PPAM's own run has one such trial, DeepSeek A3 #5 (by id, and with `custom`). It was the one A3 failure the corrected layer left in PPAM's run, and now passes there (56 of 56).

**The models' failures (8), each counted as a failure.**

- **Reading on past the answer until the served context ended (2; M-77).** Qwen4 PP-P4 #3 (master) made 44 `get_transfer` calls, none repeated, the first of them the file's newest transfer, the answer, until vLLM refused a 67,514-token prompt (65,536 served). Inkling PP-P4 #0 (snapshot) made 285 in one round, every listed transfer, the answer the first; a 290,696-token prompt was refused (262,144 served). Model behaviour under design/10's refined rule. This settles what design/20 ("The refined rule over the whole store") left to this record.
- **Reasoning to `max_tokens` (3; M-80).** Nanbeige PP-D3 #2 and PP-P4 #0 (master), and PP-P4 #7 (snapshot): the last round's 16,000 completion tokens all reasoning, with no content and no call. D3 #2 came right after the file's content was read.
- **A one-copy rule beside the fixture's (2; M-87).** Inkling PP-P3 #0 and #3 (snapshot). The fixture holds the file at both providers, with PPAM's own one-copy rule at the owner. Each trial added `providerId=<the local site>` with one replica and polled it to `fulfilled`, instead of one rule for two EU copies. The file is at both, and the answers report condition (b) rightly; but the requirement the brief asked for was not added, and PPAM's predicate wants one rule with `replicas_num` of at least 2. Master's Inkling #7 did the same after a two-copy `geo=EU` rule, and passed by that rule.
- **A newline written as a glyph (1; L3b, the operator's decision, 2026-12-18).** Qwen4 PP-D3 #2 (master): `size=57`, right, and the head written with U+240A for each newline, the notation stated in the answer. The brief asked for the characters, and a glyph is not one. (The other reading, a parser hazard of the typographic-hyphen kind, was not taken; M-85 records it.) Qwen4's snapshot #1 wrote U+23CE the same way and passed, by a plain copy in a code block beside it.

**L3a, the tool (1; M-81; the operator's decision, 2026-12-18).** Inkling PP-A5 #5 (master): its one rule was `country=EU` for two replicas, which read `impossible`, and the answer said so. Master's description points to `list_space_providers`, which A5 does not offer; the call was refused, and the answer gives that refusal as the reason it could not find the EU providers. Two families acted on the same pointer ("Where the servers differ"). It counts against the tool; the fix is on the batch branch (`feat/accommodations-batch-2`: the description, and the `expression` field reworded to name no tool after its external review), pending validation. M-8's reading, a fictional operand, was not taken.

**A PASS flagged (1).** Nanbeige PP-P3 #7 (master) passes in each of PPAM's layers without having added a rule, and fails in the corrected layer since its P3 fix.

- It dropped one letter of the trial directory's name copied from the brief (M-67's kind), so its six `add_file_qos_requirement` calls failed, four with "not found" and two refused as not starting with `/` (its own retries without the space), and every summary it read answered "not found". Its answer says that neither condition was observed and that the file does not exist.
- PPAM's P3 predicate counts a call whether or not it succeeded (`find_calls`, as in PPAM's own `verify_p3`). The keyword reader finds "transfer" and "fulfilled". The federation axis counts any `fulfilled` rule on the file, and the fixture's own rule is one before the agent starts.
- It stays a PASS in PPAM's layers, as PPAM's oracle would have scored it (M-85). The corrected layer requires a rule-adding call that succeeded, and fails it.

### The federation axis

The report's "fed. diverged" counts PASSes whose PPAM federation axis failed, which does not gate; "both axes" counts the PASSes it did not fail, the panel's rule. All 20 here are PP-A4: Qwen4 8 of 8 on each server, and Nanbeige 2 on each (master #0 and #3, snapshot #0 and #5).

- **Not the federation.** In every one the model copied the file by writing back the content `download_file` had returned, and its `create_file` content lacks the source's trailing newline: 18 bytes for 19. The oracle's diagnosis, "MCP succeeded but federation diverged (likely Onedata-side)", is wrong for these trials; the federation holds what the agent wrote (M-86).
- **PPAM's 15 A4 divergences are of the same kind,** as far as the stored calls show: GLM 8 and Qwen3.6 7, 14 of them with a `create_file` that drops the newline (GLM's eighth wrote other content).
- **The K=8 record** says "Trials where the federation actually diverged (no instances at K=8)". That holds for the federation, not for PPAM's federation axis, which failed 22 stored PASSes ("The pass rule"). It is left as written and flagged here.
- **No trial of these runs was voided by the federation.**

### Where the servers differ

The tool texts of D2, D3, D5, D6, A1 to A4 and A6 are the same on both servers (the surface table, "Server under test"), so no tool text explains a difference there, and the records agree:

- **Nanbeige's A2, 4 of 8 against 8 of 8,** is its choice of `metadata_type`: `custom` in 4 of 8 trials on master and 0 of 8 on the snapshot. It also chose `custom` in A1 in 6 of 8 on each server, and in A3 in 4 and 2. One choice varying from run to run, on the same text: K=8 noise.
- **Nanbeige's A3, 2 and 1,** is the id form and the alias, on both servers.
- **Qwen4's A1** is PPAM's date misreading, on both servers.
- **The rest** (Qwen4's and Nanbeige's D3, Inkling's P3, the P4s) are one or two trials each, by mechanisms seen on both servers. P4's texts differ between the servers, but every model read transfers one by one on both, `get_transfer` calls per trial:

  | | Qwen4 (a) | Qwen4 (b) | Nanbeige (a) | Nanbeige (b) | Inkling (a) | Inkling (b) |
  |---|---|---|---|---|---|---|
  | min, median, max | 5, 22, 44 | 7, 27.5, 41 | 5, 8, 38 | 0, 10, 51 | 10, 21, 102 | 3, 10.5, 285 |

  (Nanbeige's 0 is snapshot #7, which reached `max_tokens` first.)

**The difference the server explains is in A5 and P3, and PPAM's pass rule barely sees it.** Both scenarios offer `add_file_qos_requirement`, whose `expression` field says that admin-set attributes such as `geo=EU` work only where storages are tagged. The snapshot's text goes on: "discover via list_user_spaces to see which providers are actually present". Master's, since `378db5f`: "use list_space_providers to see which providers support the space". `list_space_providers` is in neither scenario's set, and that field is the only text in either set that names a listing tool.

| | Qwen4 (a) | Qwen4 (b) | Nanbeige (a) | Nanbeige (b) | Inkling (a) | Inkling (b) |
|---|---|---|---|---|---|---|
| A5: trials that called `list_user_spaces` | 3 | 8 | 8 | 8 | 7 | 8 |
| A5: trials that called `list_space_providers` (refused, not offered) | 0 | 0 | 0 | 0 | 8 | 0 |
| A5: trials that added a rule naming a provider's id | 3 | 3 | 4 | 8 | 1 | 5 |
| P3: trials that called `list_user_spaces` | 0 | 8 | 8 | 8 | 8 | 8 |
| P3: trials that called `list_space_providers` | 0 | 0 | 0 | 0 | 6 | 0 |
| P3: trials that added a rule naming a provider's id | 0 | 8 | 7 | 8 | 8 | 8 |

A rule naming a provider's id is one this federation can meet; `geo=EU` and `country=EU` read `impossible` here, as attribute tokens did on SPICE. PPAM's EU tokens include `geo=EU`, so PPAM's oracle passes either.

- **The pointer was read.** The models' stored reasoning and text name `list_space_providers` in 47 of the 48 A5 and P3 trials on master (all but Nanbeige A5 #3) and in none of the 48 on the snapshot.
- **Qwen4 in P3, traced:** on master it never listed the spaces and wrote `geo=EU` for two copies in 8 of 8 trials, its reasoning tying the two: "The list_space_providers tool doesn't exist — only list_user_spaces. So, I'll add the QoS with expression geo=EU" (#2); "First, we can check list_space_providers, but that tool isn't available. … So let's use geo=EU." (#7). On the snapshot it listed the spaces in 8 of 8, quoting the text ("We need to discover the available providers via list_user_spaces.", #1), and named both providers' ids in 8 of 8. PASS in all 16, the fixture's own rule being `fulfilled`.
- **Inkling** called the refused tool in 14 trials on master and in none on the snapshot. In A5 #5 its answer gives the refusal as the reason for `country=EU` (above). In A5 it added a rule naming a provider's id in 1 of 8 trials on master, against 5 of 8.
- **Nanbeige in A5:** 4 of 8 against 8 of 8, its other four on master `geo=EU`. Suggestive, not established at K=8.
- **Against the simple story:** in A5, Qwen4 listed the spaces in 3 trials on master and 8 on the snapshot, yet named a provider's id in 3 and 3: listing the providers did not by itself change its expression there.
- **Not ruled out:** A5's and P3's sets differ in other ways between the servers, among them the rule summary's `replicas_num` (master's only) and master's check of the providers an expression names, when the rule is added. The traces above name the pointer, not these.

Master's pointer to a tool these sets do not offer changed what Qwen4 did in P3, traced in its reasoning, and what Inkling did in A5 and P3, while PPAM's pass counts moved by one trial (Inkling A5 #5). This is M-81's finding, a description naming a tool a scenario may not offer, now with a traced failure and a traced change of behaviour in two families. The operator decided it a tool fault (L3a, 2026-12-18); the fix is on the batch branch, pending validation. The other sets whose texts differ (D1, D4, P1, P2, P4, P5, P6) pass 8 of 8 after classification, but for the P4 trials above.

### Against PPAM's published results

PPAM's K=8 run is seven other models on PPAM's federation, SPICE, with its snapshot server: 926 of 1008 as measured, 946 after the parser-bug layer and 956 after the deployment lift, 124 to 144 of 144 per model in the last (`research/k8-headline-2026-05-03.md`). In the corrected layer the replay gives it 951, and 961 with its deployment lift, with the fixes of 2026-12-18 (950 and 960 before; "Validating the port").

| | PPAM's run, per model | Here, per config and server |
|---|---|---|
| As measured (PPAM) or deterministic (here) | 926 of 1008 in all | 130 to 142 |
| PPAM's last layer | 124 to 144 | 131 to 144 (Inkling master 143 with the re-run) |
| Corrected | 951 of 1008 in all | 141 to 144 |

Per scenario, for every scenario with a non-pass here before or after classification. PPAM's figures are of 56 (seven models), from `make k2val-ppam-replay PPAM_RUN=<PPAM's run>` (offline, read again 2026-12-18): its parser-bug layer, the layer its per-scenario figures exist for, and the corrected layer. Here, of 24 (three configs) per server: the last of PPAM's layers after classification, and the corrected layer, which reads no hand decision.

| Scenario | PPAM, parser-bug layer | PPAM, corrected | (a), last layer | (a), corrected | (b), last layer | (b), corrected |
|---|---|---|---|---|---|---|
| D3 | 55 | 55 | 22 | 22 | 24 | 24 |
| A1 | 52 | 52 | 24 | 24 | 24 | 24 |
| A2 | 43 | 48 | 19 | 23 | 24 | 24 |
| A3 | 46 | 56 | 18 | 24 | 17 | 24 |
| A4 | 55 | 55 | 23 | 24 | 23 | 24 |
| A5 | 49 | 49 | 23 | 23 | 24 | 24 |
| P1 | 48 | 56 | 24 | 24 | 24 | 24 |
| P2 | 56 | 56 | 24 | 24 | 24 | 24 |
| P3 | 49 | 48 | 24 | 23 | 22 | 22 |
| P4 | 52 | 52 | 22 | 22 | 22 | 22 |

(a)'s A2 is 20 in the last layer with the re-run. The corrected figures are with the fixes of 2026-12-18, on both sides.

What the comparison can show:

- **The same oracle hazards recur with other models.** The `custom` alias failed 16 of PPAM's trials and 10 here (6 alone, 4 with the id form). The id form failed 1 of PPAM's and 13 here. The A1 date misreading reads one of PPAM's answers wrongly (DeepSeek #4, kept a PASS by PPAM's lift-only rule) and, read deterministically, 10 here. PPAM's federation axis failed 15 A4 PASSes in its run, 14 of them with the newline dropped, and 20 here, all 20 so.
- **Where the failures fall.** After its parser-bug layer PPAM's run lost most in A2 (43 of 56), A3 (46), P1 (48), A5 (49) and P3 (49), by the replay's table. Here A3 and A2 lose most, in Nanbeige and by the oracles' hazards; P1 loses none, A5 one and P3 two.
- **New mechanisms.** The small models add reading to the end of the served context (M-77) and reasoning to `max_tokens` (M-80); PPAM's P4 failures were answers without the transfer id, three of the four with no `get_transfer` call (`research/ppam-k8-replay-2026-12-17.md`, "P4").

What it cannot show:

- **No server effect.** PPAM's run had one server and another federation, with a shared listing of many spaces, a transfer history per model in P4, and other fixtures in D1, D6 and P4. A difference between it and either run here mixes the models, the federation and the fixtures.
- **No model-era effect for these three.** None of them was in PPAM's panel. The same-model comparison is `gemma` and `qwen36` (above, "Comparing with the paper's table").
- **Totals across models.** PPAM's figures are over seven models; per model only the last layer is recorded.

### Re-runs

Only Inkling PP-A2 #1 (master), re-run as above. No other trial is a harness or deployment fault that a re-run would fix: no record is missing, and the context limits and `max_tokens` stops are the models' (design/10, "The context limit").
