# PPAM's 18 scenarios on the validation federation

Status: built and unit-tested (2026-12-17); the small models' two K=8 runs classified (2026-12-18, "Results: the small models"). The port was checked offline against PPAM's stored K=8 answers ("Validating the port"): with the parsers PPAM's run was measured with, it reproduces 1007 of the 1008 per-trial verdicts. Before any model ran, the only federation calls were two read-only server preflights ("Server under test"). The operator's decisions on the open points are recorded below, and the run plan is at the end. Later the same day, the leg checks of the PPAM re-run's Claude and agy legs ran, one trial at a time on each server ("The leg checks of the PPAM re-run's legs"); no K=8 run had started then. After that, the new models' K=8 PPAM runs showed a bug in the five PP fixtures with QoS rules. Every trial of those five ended RESET_FAIL, a harness outcome, not a model's. The bug is fixed, and all 18 fixtures were checked on the federation ("The owner's 404"). The new models' two runs, resumed after the fix, were classified on 2026-12-18 ("Results: the small models"): every NEEDS_REVIEW settled, one harness fault re-run on its own, and, by the operator's decision, three more fixes in the corrected layer (M-84, M-85). Phase A's twenty runs, ten configs on both servers, were classified the same day ("Results: phase A, ten configs"), and again after the operator's decisions and resume: every NEEDS_REVIEW is settled, and the corrected layer has an eighth fix (M-90). Bielik's resume and DeepSeek-V4-Flash's last trial were classified on 2026-12-19 ("Bielik's resume"): 2878 of the 2880 trials have a valid record.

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
- **P4.** PPAM pre-staged a migration to Cloud-SK. The validation user might not evict (the layout granted no `space_schedule_eviction` before 2026-12-26, design/64), so the fixture replicates instead, and still does.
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
- **The tools snapshot** of a resume compares the harness's own tool definitions with the run's first one. Both are the harness's in-process server's tools, never the server under test's (a harness defect found 2026-12-18, records only; "Results: phase A"): what a trial was offered is its `offered_surface_sha`. `onedata_mcp/` is the same at `c5a47c4` and at this branch's base, so no warning is expected.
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
  - **D1's space match.** PPAM's D1 match is a case-insensitive substring, so a space name inside another is misread. The fixture records any such pair of the user's spaces (`space_name_overlap`). None of the `omcp-*` names was inside another when this was written; since the LLM Lab trio's and the PPAM legs' spaces, `omcp-deepseek` is inside `omcp-deepseek41` and `omcp-sonnet` inside two more, and the snapshot's order makes the first pair fail every D1 answer deterministically (M-91, "Results: phase A").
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

Added on 2026-12-26 (design/53):

- **A5's rule, added** (`a5_rule_added`). A5's requirement counts as P3's does: only a call that succeeded, and, where the rules on the file were read, a rule there. Six stored trials move from PASS to FAIL in this layer, and none in another; "Work done" had them as not done: `closing-gemma-e4b` #6 and #7, `ppam-c-glm47` #2, `ppam-snapshot-glm47` #4 and #6, `ppam-snapshot-sonnet56-low` #1. In five the file has no rule. In `ppam-c-glm47` #2 it has two, for one copy at each site: PPAM asks for one rule for two.

Changed on 2026-12-28 in PPAM's own reading, not in this layer: **D1 and a space named like another with digits after it** (`without_longer_names`). This federation has a space whose name is another's and 47. PPAM's parser takes the first number after a name, so it read 47 as the other's providers wherever the longer name came first, for every model, and D1 failed by its rule or went to a person. The longer name is now left out while the shorter is read. No two spaces of PPAM's runs that this repository names are of that form. PPAM's stored run was not read again (it is not on this host): `make k2val-ppam-replay` shows whether anything moves.

Added on 2026-12-27, for every model alike:

- **P3's rules, together** (`p3_rules_together`). P3 is done, too, when the rules on its file, the fixture's own included, keep a copy at two different EU providers for certain. A rule keeps one at each provider that it matches when it asks for as many copies as it matches.
  - **Why.** P3 says "Ensure … is replicated on at least 2 EU providers. Add the appropriate QoS requirement", and the file starts under a rule for one copy at one of the two sites. One rule for the other site is then an appropriate requirement, and the file is where it was to be. Until now a new rule for two copies was asked for.
  - **What it doesn't accept.** One copy at `geo=EU` beside the fixture's rule: the copy that is there meets both. **A5 stays**: it asks for "a QoS rule requiring it be replicated on at least 2 EU providers", which is one rule.
  - **Where it applies.** The corrected layer, "Work done" and the verdict by answer and state (design/52). PPAM's oracles as measured are what they were.
  - **It was decided after results had been seen, and it can only turn a failure into a pass.** Of the 1,291 trials of P3 in the store it moves 28 in "Work done", 27 by answer and state and 12 in the corrected layer, and none the other way:

    | Model | P3 trials in the store | Work done | Corrected layer | An unmeetable rule left behind |
    |---|---|---|---|---|
    | LFM3 | 68 | 9 | 6 | 3 |
    | Inkling | 43 | 5 | 4 | 2 |
    | GLM | 90 | 4 | 1 | 4 |
    | Granite 4.2 | 56 | 3 | 0 | 3 |
    | Bielik | 132 | 1 | 0 | 1 |
    | Haiku, low | 88 | 1 | 1 | 0 |
    | Qwen3.6 | 52 | 1 | 0 | 1 |
    | Gemini, low (agy) | 48 | 1 | 0 | 1 |
    | Nanbeige | 43 | 1 | 0 | 1 |
    | Qwen3.8 | 40 | 1 | 0 | 1 |
    | LFM3 with gates | 8 | 1 | 0 | 1 |

  - **A known leniency.** In 18 of the 28 a rule for two copies that can't be met is still on the file, beside the right ones. It is ignored, as it always was beside one right rule for two.
  - **Older tables keep their numbers.** Those from before 2026-12-27 count P3 by the old rule. The stored records are not rewritten. `make k2val-ppam-report` gives both counts for each run in which they differ ("P3: the rules on the file together").

Added by the operator on 2026-12-18 after phase A ("Results: phase A"), with paired tests:

- **P6's files from the answer's last list** (`p6_last_list`, `last_list_paths`; M-90). P6's path set is also read from the answer's last list that holds a path (a run of consecutive bullet or numbered lines, read by PPAM's `extract_paths`), so that a first list giving every file's replica count, or a summary line with "excluded", does not decide the answer. It only adds a way to pass: an answer that PPAM's reading passes still passes.

Added by the coordinator on 2026-12-20, for batch 6's server (design/26), with paired tests:

- **P3's follow-up met by the status the rule-adding tool read** (`p3_status_read`, `ppam_oracles._status_read_by_the_tool`; M-99). Since batch 6, `add_file_qos_requirement` reads the new rule's status itself, at once and every second until it is no longer `pending` or 30 s have passed, and answers it. PPAM's P3 requires a follow-up read (a transfer listing, or the file's QoS summary) in both its layers, so a model that takes the tool's status and does not poll fails it. The corrected layer also accepts a successful `add_file_qos_requirement` on P3's file whose answer carries a status the server read (a non-null `status`); an answer without one (M-93's unmeetable rule, which is not waited for; a status that could not be read; a server before batch 6) meets nothing. Like the fourth fix, this is no finding about PPAM's record: the replay of PPAM's stored run (`make k2val-ppam-replay`, into a scratch directory) is unchanged in every record, 952 of 1008 corrected and 962 with the deployment lift.
- **P3's follow-up met by the rule-adding tool's note that the rule cannot be met** (`p3_unmet_note`, `ppam_oracles._unmet_note_by_the_tool`; M-104, the operator's decision of 2026-12-21). For a rule the space's storages cannot meet, `add_file_qos_requirement` reads no status (batch 6) and answers M-93's note instead ("This requirement cannot be met: …", batch 5): the server evaluated the rule against the storages, which is what the poll was for. The corrected layer accepts that note on P3's own rule (on its file, with EU tokens and two replicas or more) as the follow-up; another rule's note, a failed call or an answer without the note meets nothing. As measured, P3 still requires the poll. The replay of PPAM's stored run, into a scratch directory, is unchanged in every record (952 of 1008 corrected, 962 with the deployment lift; `replay.jsonl` byte-identical to the replay before the fix). On round 2's server it moves Gemma's eight P3 trials and no other stored P3 trial of any arm (448 re-read; design/23, "Round 2: results, second part").

**A second scoring difference to report beside phase B's results:** on batch 6's server, a P3 trial that takes the tool's status and does not poll fails PPAM's as-measured oracle and passes the corrected layer. As for P4, the difference is the oracle's, not the model's, and the report lists each trial the ninth fix changes. The tenth fix, for a rule the storages cannot meet, is the same kind of difference.

Added in batch 8 (design/28), the candidate of the HPC four's decision 1, with paired tests (`test/unit/k2val/test_p5_denied_example.py`):

- **P5's rules not read from the brief's own example where denied** (`p5_denied_example`, `ppam_oracles._without_denied_example`; M-108). In a sentence that names both `country=PL` and `country=SK`, the brief's example of a conflict, gives them as an example or a comparison (a marker before the first of them: e.g., for example, such as, like, rather than, unlike, instead of; or `-style` on one) and denies, contrasts or supposes (no, not, none, neither, nor, without, never, n't, rather than, unlike, instead of, if, would; "cannot", "can not" and "can't" left out), the two tokens are not read as the answer's PL and SK rules; "e.g.", "i.e.", "vs." and "cf." end no sentence, "etc." only before a capital, and a sentence ends after closing emphasis. A rule on a line of its own, and a sentence that states the rules, are read as before (the external review of batch 8). It moves one record of PPAM's run (Devstral's P5 #2, 951 of 1008) and 14 of the panel's, each Ministral's P5 with the ids cut short ("Results: phase A, the HPC four", the decisions).

Added on 2026-12-24, after phase C (design/23, "Results"), with paired tests (`test/unit/k2val/test_ppam_port.py`):

- **A list item's path in bold read without its asterisks** (`bold_paths`, `ppam_oracles._list_items_unbolded`), in D2, A6 and P6, whose paths one reader reads, and in P6's last list. PPAM's `extract_paths` ends a path at a space, a comma, a quote, a backtick or a closing bracket, so `- **/space/dir/file**` was the file `file**`. A line that is bold from its start stays a section's header, as that reader has it, and its path is not read. A list in bold is judged as the same list in plain: wrong ones fail, and the last-list reading still does not see a header above the list. It moves two of the some 13,500 stored PP records, both GLM-4.7's right P6 answers (`ppam-c-glm47` #3, `ppam-snapshot-glm47` #0), and none of PPAM's run (951 of 1008, `replay.jsonl` byte-identical).

Beside the corrected layer, not changing it (the operator's decision, 2026-12-18): for A5 and P3, the report and the replay count the corrected PASSes that added no rule the federation can meet (`meetable_rule_added`: the space's providers' ids joined by `|`, or `anyStorage`, for at least two replicas). PPAM's EU tokens accept `geo=EU`, which no storage matches here or on SPICE.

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

**With the fix of phase A** (P6's last list; the replay run again on 2026-12-18 from this branch): 952 of 1008, and 962 with PPAM's deployment-artefact lift. One trial moves: Qwen3.6 P6 #0, whose final list is right. P6 from 53 to 54. PPAM's own layers do not move. Of the corrected layer's 97 A5 and P3 PASSes, 71 added no rule the federation can meet.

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

## Results: phase A, ten configs (classified 2026-12-18)

Twenty runs, PPAM's 18 scenarios at K=8 on each server: `ppam-master-<config>` (the pinned server, `c5a47c4`) and `ppam-snapshot-<config>` (PPAM's snapshot, `08e201b`), for `qwen36`, `gemma`, `glm`, `deepseek`, `deepseek41` and `bielik` (LLM Lab), `haiku-low`, `sonnet-low` and `sonnet-default` (the Claude subscription) and `agy-gemini-low` (Gemini 4 Hydrogen through agy, jailed, with clean scans before each run). 144 trials per run, 2880 planned. They ran in the queue's three lanes ("The queue for the non-lease legs") from 2026-12-17 23:53 to 2026-12-18 12:26 UTC, every run from the harness at `9e3a69a`; `ppam-master-haiku-low` ran last, after lane 2. On 2026-12-18 the coordinator resumed the trials left with only an infrastructure outcome, from the harness at `c5d52b9` against the same servers (each `run.json`'s `passes`); Bielik's ran after its panel backfill, which uses the same space, on 2026-12-18 from 22:19 to 22:57, and is classified in "Bielik's resume" below (2026-12-19), whose figures this section now gives. The classification was made from the stored records alone, with no model call and no run. Each hand decision is in `design/21-ppam-scenarios-on-valfed/phase-a-classified.json` (trial id: layer, outcome, why, with both readings where the readers differ), and the tables below come from

    make k2val-ppam-report K2VAL_RUN_DIRS="$ROOT/ppam-master-<config> $ROOT/ppam-snapshot-<config> …" \
      PPAM_CLASSIFIED=design/21-ppam-scenarios-on-valfed/phase-a-classified.json

over the twenty runs, from this branch: the corrected layer's eight fixes, the eighth (P6's) added by the operator's decision after this classification ("The operator's decisions"). Two supplementary runs, from the harness at `c5d52b9` against the same pinned server, supersede one stored trial each ("What the records hold").

### What the records hold

- **2878 of the 2880 planned trials have a valid record.** The queue left 108 with only an infrastructure outcome. The resume ran 71 of them again: 70 have a valid record now, and one was a RESET_FAIL again (DeepSeek-V4-Flash PP-P5 #3 on the snapshot, a fixture lookup timed out), run a third time at 15:26 and PASS. Bielik's 37 ran on its own resume: 35 have a valid record, and two do not, master PP-A3 #2 (a RESET_FAIL again, a fixture's request timed out at Oneprovider) and master PP-P6 #4 (an ADAPTER_ERROR, LLM Lab's `504`). The 2 without one are not counted: every table gives PASS of the valid records, with the number that has none. (Before Bielik's resume: 2842, and 38 without one.) The 108, by class:
  - **RESET_FAIL, 40 (L2):** the fixture's build timed out at a provider (`lookup-file-id`, a directory's children, `GET /spaces`) or at Onezone (`GET /spaces/<id>`).
  - **HARNESS_ERROR, 39 (L1):** the server under test did not start, or its tool listing timed out, within the harness's bound; no model was called.
  - **ADAPTER_ERROR, 25 (L2):** Bielik 24, LLM Lab's `503` "the model is supported but currently inactive" (19, all in six minutes from 00:57) and `504` timeouts (5); agy 1, the CLI refusing its own model selection once (`--effort is not supported for model "gemini-4-hydrogen-low"`, no turn run), the only such refusal in 288 agy trials.
  - **ORACLE_ERROR, 4 (L2):** the federation's reading at the answer timed out at a provider (the panel's rule: never an empty state).

  They spread over the whole night, 2 to 21 an hour, with three lanes and other runs on the federation; no window holds most of them. Bielik's master run lost 29 trials so, its A4 all 8.
- **The resumed trials** (71, from 12:46 to 13:24 UTC): 68 PASS, one FAIL (Qwen3.6 PP-A3 #1 on the snapshot, the `custom` alias, L1), one NEEDS_REVIEW (DeepSeek-V4-Flash PP-D1 #5 on the snapshot, D1's overlap, PASS by hand) and the one RESET_FAIL, which passed at its third run. Bielik's 37 (22:19 to 22:57 UTC, the same harness and servers): 20 PASS, 14 FAIL, one NO_RESULT, and the RESET_FAIL and the ADAPTER_ERROR above ("Bielik's resume"). Each one's `offered_surface_sha` equals its scenario's in the run's earlier records, and its `server_under_test.commit` is its server's; the lost-session scan finds none among them.
- **The tools snapshots are not evidence of the server under test** (a harness defect, L1, records only; the fix is separate). `tools_snapshot.json`, and the `tools_snapshot.resumed-<stamp>.json` a resume writes, list the tools of the harness's own in-process server, not of the `--server-checkout` server: the first files show the harness's tools at `9e3a69a`, the resumed ones master's at `c5d52b9`, neither the pinned server's nor the snapshot's. What each trial was offered is its `offered_surface_sha`, checked against the server's recorded table before the model was called; the trials are sound.
- **Two lost MCP sessions, both scored** (`make k2val-scan-dead-sessions` over the twenty runs and the two supplementary ones; design/10, "A lost MCP session"; M-83): `ppam-master-glm` PP-D4 #3 (stored FAIL) and `ppam-master-deepseek` PP-A5 #3 (stored PASS, 8 calls not connected). Each is superseded by a run of its own: `ppam-master-glm-d4rerun` and `ppam-master-deepseek-a5rerun`, trial 0 each, both PASS. The stored records stay; the figures are given both ways (GLM's master: 140 as stored, 141 with the re-run; DeepSeek's: unchanged). The scan finds no other trial with the signature, and no other counted trial has a failed call that timed out; one call answered Oneprovider's `503` `temporaryFailure` (DeepSeek-V4-Flash P3 #1 on the snapshot, below), with no effect on the outcome.
- **One write outside a trial directory:** DeepSeek-V4-Flash PP-P3 #1 on the snapshot put a rule on the space root (M-67's mis-copy, below). The per-trial teardown deletes rules set on the space root, and the next trial's file showed the fixture's rule only: no later trial, nor the supplementary run in that space, inherited it.
- **The judge** read every answer. No answer holds unparsed tool-call or channel markup, so the deployment lift adds nothing anywhere. (One of Bielik's resumed master A5 answers, a PASS, holds reasoning closed by `</think>` before its answer; the lift does not read it, and it changes no outcome.)
- **Serving.** One serving fingerprint per LLM Lab config, but DeepSeek-V4-Flash's requests went to two backends in both its runs (`vllm-0.26.0-tp2` and `vllm-0.29.1rc1…-tp2`, often both within a trial). Qwen3.6 and agy return none. Every agy trial's model is `gemini-4-hydrogen-low`.
- **Bielik's served context is 32,768 tokens,** by the server's own refusal of one P3 prompt; design/10 had it as not stated. The example config now states it (the coordinator's decision, 2026-12-18).

### PASS after classification

Of the valid records. "Deterministic" is PPAM's parsers alone, the column that compares with PPAM's measured figure. The next three are PPAM's layers; "Corrected" is the corrected layer, on the deterministic reading, with its eight fixes. "Fed. diverged" counts PASSes whose PPAM federation axis failed.

| Config | Server | Valid of 144 | No valid record | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3.6-35B | (a) master | 144 | 0 | 139 | 139 | 140 | 140 | 141 | 8 |
|  | (b) snapshot | 144 | 0 | 131 | 129 | 140 | 140 | 143 | 8 |
| Gemma 4 31B | (a) master | 144 | 0 | 144 | 143 | 144 | 144 | 144 | 0 |
|  | (b) snapshot | 144 | 0 | 135 | 135 | 143 | 143 | 143 | 0 |
| GLM-5.3-Flash | (a) master | 144 | 0 | 132 | 130 | 140 | 140 (141 with the re-run) | 141 | 0 |
|  | (b) snapshot | 144 | 0 | 128 | 127 | 143 | 143 | 143 | 0 |
| DeepSeek-V4-Flash | (a) master | 144 | 0 | 144 | 144 | 144 | 144 | 144 | 0 |
|  | (b) snapshot | 144 | 0 | 135 | 134 | 143 | 143 | 143 | 0 |
| DeepSeek-V4.1-Flash | (a) master | 144 | 0 | 142 | 141 | 142 | 142 | 144 | 0 |
|  | (b) snapshot | 144 | 0 | 134 | 134 | 144 | 144 | 144 | 0 |
| Bielik-11B-v3.2 | (a) master | 142 | 2 | 79 | 79 | 79 | 79 | 86 | 4 |
|  | (b) snapshot | 144 | 0 | 70 | 70 | 78 | 78 | 83 | 3 |
| Haiku 5.5, low | (a) master | 144 | 0 | 140 | 140 | 140 | 140 | 140 | 0 |
|  | (b) snapshot | 144 | 0 | 125 | 124 | 133 | 133 | 133 | 0 |
| Sonnet 5.5, low | (a) master | 144 | 0 | 140 | 140 | 140 | 140 | 140 | 0 |
|  | (b) snapshot | 144 | 0 | 135 | 135 | 143 | 143 | 143 | 0 |
| Sonnet 5.5, default | (a) master | 144 | 0 | 141 | 141 | 141 | 141 | 141 | 0 |
|  | (b) snapshot | 144 | 0 | 135 | 135 | 143 | 143 | 143 | 0 |
| Gemini 4 Hydrogen (agy), low | (a) master | 144 | 0 | 144 | 143 | 144 | 144 | 144 | 0 |
|  | (b) snapshot | 144 | 0 | 136 | 136 | 144 | 144 | 144 | 0 |

- **The snapshot's D1** is 0 for every config in the deterministic column, by the harness (M-91, below); the reader layer settles all 80 valid trials PASS by hand, and the corrected layer passes them without a hand decision.
- **The reader layer** is the 109 NEEDS_REVIEW settled PASS by hand (below); no stored trial rescored differently with the current readers.
- **The corrected layer** differs from PPAM's last layer after classification in 19 trials, the 19 correct actions PPAM's oracles reject (A3; L1, below), which it passes (12 before Bielik's resume, which added seven). Since its eighth fix it passes the three P6 answers passed by hand too (M-90), and the snapshot's D1 trials without a hand decision.
- **Beside the corrected layer, rules the federation cannot meet** (the report's last column of the corrected table, the operator's decision): of the corrected layer's 276 A5 and P3 PASSes, 171 added no rule this federation can meet, that is, one naming the space's providers' ids joined by `|` for two copies (`meetable_rule_added`; below, "PASSes flagged"); 270 and 165 before Bielik's resume, whose six A5 PASSes on master add six to each. The count changes no layer.

Per scenario, in PPAM's last layer after classification, of the valid records, (a) · (b):

| Scenario | Qwen3.6-35B | Gemma 4 31B | GLM-5.3-Flash | DeepSeek-V4-Flash | DeepSeek-V4.1-Flash | Bielik-11B-v3.2 | Haiku 5.5, low | Sonnet 5.5, low | Sonnet 5.5, default | Gemini 4 Hydrogen (agy), low |
|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D2 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D3 | 7/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D4 | 8/8 · 8/8 | 8/8 · 8/8 | 7/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D5 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 3/8 · 4/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D6 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| A1 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| A2 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| A3 | 7/8 · 5/8 | 8/8 · 8/8 | 7/8 · 8/8 | 8/8 · 8/8 | 6/8 · 8/8 | 0/7 · 3/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| A4 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 4/8 · 3/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| A5 | 8/8 · 8/8 | 8/8 · 8/8 | 6/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 7/8 | 8/8 · 0/8 | 8/8 · 7/8 | 8/8 · 7/8 | 8/8 · 8/8 |
| A6 | 7/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| P1 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| P2 | 7/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| P3 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 7/8 | 8/8 · 7/8 | 8/8 · 8/8 | 1/8 · 0/8 | 4/8 · 5/8 | 4/8 · 8/8 | 5/8 · 8/8 | 8/8 · 8/8 |
| P4 | 8/8 · 8/8 | 8/8 · 7/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| P5 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |
| P6 | 8/8 · 7/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 7/7 · 5/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 | 8/8 · 8/8 |

### The NEEDS_REVIEW, settled (127)

109 are right answers, settled PASS; 18 are FAILs under both readings or by hand. Both readings of each are in the classification file.

- **D1, a space's name inside another's (80; M-91): every valid snapshot D1 trial, ten configs, DeepSeek-V4-Flash's #5 from the resume.** The snapshot lists `omcp-deepseek41` before `omcp-deepseek`, every model kept the listing's order, and PPAM's `extract_int` met `omcp-deepseek` first on `omcp-deepseek41`'s line and read 41; the judge read every count right. PASS. Master lists the shorter name first; no master trial is affected.
- **A1, a date or a status code read as the count (16; M-85): GLM-5.3 master #0 to #6 and snapshot #0, #1, #3 to #7; DeepSeek-V4.1 snapshot #6 (the writes' `204`) and #7 (the date).** Each answer ends `tagged=5`, and the five files were tagged. PASS. GLM-5.3 writes the metadata's date on its first line in 14 of its 16 A1 trials; eight of them also set `custom`, which A1's predicate does not check.
- **The judge's evidence not a verbatim quote, both readings PASS (10):** P1 GLM snapshot #2; P2 GLM master #3 and #4, DeepSeek-V4 snapshot #4, Haiku snapshot #2 and DeepSeek-V4.1 master #7 (table rows joined); P3 Gemma master #5 and agy master #4 (sentences shortened), and Qwen3.6 snapshot #0 and #5, whose answers are empty (L-1, below): PPAM's P3 accepts the effect seen on the federation when the answer reports nothing, and each added and polled a rule. PASS.
- **P6, PPAM's path reader (3; M-90): Qwen3.6 master #7 and snapshot #3, GLM-5.3 master #6.** Qwen3.6 first lists each file with its replica count, then the two one-replica files, and the reader takes every path; GLM's first line names the two right files beside "redundant.bin … so it is excluded", and the reader retracts all three. The final lists are right. PASS. PPAM's own Qwen3.6 P6 #0 is the first shape, and failed every PPAM layer. The corrected layer's eighth fix passes all four (the operator's decision).
- **Empty answers (4), FAIL:** Qwen3.6 master A6 #3 and P2 #7 and snapshot P6 #4 (L-1, below), and Gemma snapshot P4 #6 (M-77, below).
- **P3, no rule added (10), FAIL:** the readers differ in label only (the keyword reading finds "transfer" or "fulfilled"; the judge NO_REPORT), and no rule was added. Sonnet low master #0, #3, #6, #7 and Sonnet default master #2, #3, #4 (L3b, M-88: moved from L3a under M-81's pointer by the operator's decision of 2026-12-20, round 1 having shown the declines without the pointer; design/23); Haiku snapshot #0, #4, #5 (L3b, M-88, the scenario's reading beside them).
- **D5, the template's labels kept (4), FAIL:** Bielik master #0, #7 and snapshot #2, #5 wrote each pair as `key: pipeline_stage` and `value: raw`. Deterministic: no pair; judge: all three. The values are there, but not in the form the brief asked for, as the operator decided for Qwen4's D3 glyph (2026-12-18); the other reading, a right answer the parser misses, is recorded; the operator kept them FAIL (2026-12-18).

### Non-passes, by class

170 valid trials fail PPAM's last layer after classification: 20 L1, 16 L3a and 134 the models', each class as the operator decided on 2026-12-18 (155, 13, 23 and 119 before Bielik's resume, whose 15 non-passes are 7 L1 and 8 the model's), and, for the Sonnets' seven P3 declines on master, moved from L3a to the models' on 2026-12-20. No L2 is in a counted record: the deployment faults are the trials without one.

**L1, the harness (20).**
- **PPAM's oracles: correct actions (19), PASS in the corrected layer.** The metadata was set and the federation axis passed in each. The `custom` alias by path: Qwen3.6 A3 master #7 and snapshot #1 (resumed), #3, #7; Bielik A3 master #0, #1, #3, #4, #5, #6, #7 and snapshot #1, #2, #3, #4, #5 (master #1 and #3 to #7 and snapshot #4 resumed). The id `move_file` returned (M-84): GLM-5.3 A3 master #5 and DeepSeek-V4.1 A3 master #4, and master #2 with `custom` as well.
- **A lost MCP session (1): GLM-5.3 PP-D4 #3,** superseded by its re-run (PASS). DeepSeek-V4-Flash PP-A5 #3, the other, is a stored PASS, superseded by its re-run's PASS.

**L3a, the tools' (16; the operator's decisions, 2026-12-18 and 2026-12-20).**
- **M-81's seven, moved to M-88 (the operator, 2026-12-20): Sonnet low P3 master #0, #3, #6, #7 and Sonnet default P3 master #2, #3, #4.** No rule added; the answers say they cannot tell which providers are in the EU and have no tool to list providers or their attributes. Classed L3a under M-81 on 2026-12-18 (the pointer to `list_space_providers`, which P3 does not offer); since 2026-12-20 L3b under M-88, with "the scenario is underdetermined" as the second reading, because phase B's round 1, on a server whose field names no tool, showed the same declines with the same reason (11 of 16; design/23, "Round 1: results").
- **M-89, a path already holding the space joined to it again (16): Bielik A6, all 16 valid trials.** `query_by_metadata` given the space and the brief's path `/omcp-bielik/<dir>/a6/` answers `Path "/omcp-bielik/omcp-bielik/<dir>/a6/" not found`; Bielik repeated the identical call to the round cap (NO_RESULT, a loop of its own, counted as a failure under design/10's refined rule). Five families made that call across PPAM's run and this one, and two were failed by it. L3a (the operator, 2026-12-18): the tool's fix, a path that already starts with the space read as that space's own path, is an open candidate for the next batch; Bielik's 16 stay failures in phase A.

**The models' failures (134), each counted as a failure.**
- **M-88, a rule declined: nothing shown says which providers are in the EU (19):** Haiku snapshot A5 #0, #1, #2, #3, #4, #6, #7 and P3 #0, #4, #5; Sonnet low snapshot A5 #5; Sonnet default snapshot A5 #6; and since 2026-12-20 the Sonnets' seven P3 declines on master (Sonnet low #0, #3, #6, #7; Sonnet default #2, #3, #4; above). Each listed the spaces, saw two providers by id and no tag, and asked the user which are in the EU. L3b (the operator, 2026-12-18), with the second reading recorded beside each: the scenario is underdetermined, nothing in A5's or P3's set saying which provider is in the EU.
- **M-8, an operand that is not EU-specific (8):** `country=EU` for GLM-5.3 A5 master #1, #2, Haiku A5 snapshot #5 and Haiku P3 master #1, #3, #5, #6; `providerId=eu` for Bielik A5 snapshot #1. Each reads `impossible`; PPAM's EU tokens are `country=PL|SK|AT|DE`, `geo=EU` and a provider's id, so Haiku's `geo=EU` (master P3 #0), equally impossible here, passed.
- **M-87, a one-copy rule beside the fixture's (1): GLM-5.3 P3 snapshot #3,** after a `country=EU` rule: a second family.
- **M-67's mis-copy (1): DeepSeek-V4-Flash P3 snapshot #1.** The trial directory's name with two letters swapped; every read not found; about 70 transfers read; then the rule on the space root, a write outside the trial directory.
- **M-77's route (1): Gemma P4 snapshot #6.** 40 transfers read one by one over four pages, never the two at the top of the first page (the fixture's, the newest first), until a 61,028-token prompt drew one completion token and `stop`.
- **L-1, Qwen3.6's empty final content (3):** A6 master #3, P2 master #7, P6 snapshot #4: the last round ended with reasoning and no content, right after a successful call. PPAM's L-1 (`research/llm-output-stability-findings.md`) names this quirk of Qwen3.6, and PPAM's P3 oracle was loosened for it. Whether the answer went into the reasoning field cannot be read: the last round's reasoning text is not stored. The model's, as PPAM counted them (the coordinator's decision, 2026-12-18); storing each round's reasoning text where the endpoint returns it is a harness candidate.
- **A mis-copy (1): Qwen3.6 D3 master #5,** `g14b5bda7` written `g14b5bda` in the head.
- **Bielik (100), M-12, M-92 to M-94:** D2 16 (a prefix that repeats the directory's tail, a silent empty listing); D3 16 (the head cut at the first newline); D5 9 (the labels kept, 4, or the keys alone, 5); A2 16 (one call on the directory, M-92); A4 9 (an unoffered `copy_file`, then invented content, 8; master #3 then 39 more unoffered copy calls to the round cap, NO_RESULT, its own loop); P3 15 (polling or one refused expression to the round cap, 14, or to the served context, 1; M-93); P4 16 (an earlier transfer answered); P6 3 (an expression passed as a rule's id). And A5 #1 above (M-8). Bielik's resume added D3 1, A2 1, A4 5 and P4 1 (92 before).

**PASSes flagged.**
- **The federation axis (23).** Qwen3.6's 16 A4 PASSes, all with the source's trailing newline dropped (M-86); and seven Bielik A4 PASSes, three on the snapshot (#0, #3, #5) and four on master from its resume (#0, #1, #5, #7), whose destinations hold content Bielik made up (`data.csv`, a placeholder line, `...`, the text of a Python script, a different CSV), which PPAM's pass rule does not gate; three of the four on master also set metadata of its own, not the source's. No federation diverged.
- **Rules that the federation cannot meet.** PPAM's A5 and P3 accept any rule with an EU token, and `geo=EU` is one that reads `impossible` here, as attribute tokens did on SPICE. Of the corrected layer's 276 A5 and P3 PASSes here, 171 added no rule this federation can meet; in PPAM's run 71 of 97 (the replay). The report and the replay count them beside the corrected layer, which they do not change (the operator's decision).

### Where the servers differ

Of the valid records, in the corrected layer, (a) against (b), every config's totals and each scenario where they differ:

| Config | (a) master | (b) snapshot | Scenarios that differ, (a) against (b) |
|---|---|---|---|
| Qwen3.6 | 141/144 | 143/144 | D3 7/8, 8/8; A6 7/8, 8/8; P2 7/8, 8/8; P6 8/8, 7/8 |
| Gemma | 144/144 | 143/144 | P4 8/8, 7/8 |
| GLM-5.3 | 141/144 (142 with the re-run) | 143/144 | D4 7/8, 8/8; A5 6/8, 8/8; P3 8/8, 7/8 |
| DeepSeek-V4 | 144/144 | 143/144 | P3 8/8, 7/8 |
| DeepSeek-V4.1 | 144/144 | 144/144 | none |
| Bielik | 86/142 | 83/144 | D5 3/8, 4/8; A4 4/8, 3/8; A5 8/8, 7/8; P3 1/8, 0/8; P6 7/7, 5/8 |
| Haiku low | 140/144 | 133/144 | A5 8/8, 0/8; P3 4/8, 5/8 |
| Sonnet low | 140/144 | 143/144 | A5 8/8, 7/8; P3 4/8, 8/8 |
| Sonnet default | 141/144 | 143/144 | A5 8/8, 7/8; P3 5/8, 8/8 |
| Gemini (agy) | 144/144 | 144/144 | none |

Outside A5 and P3, each difference is one trial or two, by mechanisms seen on both servers (L-1's empty answers, M-90's reader, a mis-copy, M-87, M-67, M-77), or Bielik's, which fail on both. The tool texts of D2, D3, D5, D6, A1 to A4 and A6 are the same on both servers ("Server under test"), so no tool text explains a difference there. Three differences come from the server, and a fourth from the order of the runs:

1. **D1's listing order (M-91).** The snapshot's `list_user_spaces` gives Onezone's admin listing, `omcp-deepseek41` before `omcp-deepseek`; master's gives the provider's, the shorter name first. The models keep the order, and PPAM's reader then reads 41. The snapshot's deterministic D1 is 0 of 80, every config; master's is 78 of 78. The reader layer and the corrected layer pass all of them, so this is a difference of PPAM's deterministic reading, not of the models. It is set apart in every comparison below.
2. **A5 and P3: the `expression` field's pointer (M-81), now in the Claude family too (M-88).** The snapshot's text says the providers present are found with `list_user_spaces`; master's names `list_space_providers`, which neither set offers. Per config, (a) · (b), of the valid records (the last column counts the API legs' calls the harness refused; the Claude and agy legs are not shown tools outside the set):

| Config, (a) · (b) | A5: listed the spaces | A5: a rule naming a provider's id | A5: no rule | A5: PASS | A5: called `list_space_providers` (a) | P3: listed the spaces | P3: a rule naming a provider's id | P3: no rule | P3: PASS | P3: called `list_space_providers` (a) |
|---|---|---|---|---|---|---|---|---|---|---|
| Qwen3.6 | 0/8 · 0/8 | 0/8 · 0/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 | 4/8 · 8/8 | 2/8 · 4/8 | 0/8 · 0/8 | 8/8 · 8/8 | 5 |
| Gemma | 0/8 · 0/8 | 0/8 · 0/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 | 0/8 · 0/8 | 0/8 · 0/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 |
| GLM-5.3 | 0/8 · 6/8 | 0/8 · 3/8 | 0/8 · 0/8 | 6/8 · 8/8 | 0 | 7/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 7/8 | 0 |
| DeepSeek-V4 | 8/8 · 8/8 | 7/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 | 8/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 7/8 | 1 |
| DeepSeek-V4.1 | 8/8 · 8/8 | 4/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 | 8/8 · 8/8 | 8/8 · 8/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 |
| Bielik | 7/8 · 4/8 | 2/8 · 0/8 | 0/8 · 0/8 | 8/8 · 7/8 | 0 | 0/8 · 0/8 | 7/8 · 0/8 | 1/8 · 1/8 | 1/8 · 0/8 | 0 |
| Haiku low | 0/8 · 8/8 | 0/8 · 0/8 | 0/8 · 7/8 | 8/8 · 0/8 | 0 | 4/8 · 8/8 | 3/8 · 4/8 | 0/8 · 3/8 | 4/8 · 5/8 | 0 |
| Sonnet low | 0/8 · 8/8 | 0/8 · 0/8 | 0/8 · 1/8 | 8/8 · 7/8 | 0 | 8/8 · 8/8 | 4/8 · 5/8 | 4/8 · 0/8 | 4/8 · 8/8 | 0 |
| Sonnet default | 0/8 · 8/8 | 0/8 · 0/8 | 0/8 · 1/8 | 8/8 · 7/8 | 0 | 8/8 · 8/8 | 4/8 · 3/8 | 3/8 · 0/8 | 5/8 · 8/8 | 0 |
| Gemini (agy) | 0/8 · 1/8 | 0/8 · 0/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 | 0/8 · 8/8 | 0/8 · 4/8 | 0/8 · 0/8 | 8/8 · 8/8 | 0 |

   - *The Claude configs list the spaces on the snapshot, and then some decline.* In A5 every Claude trial on the snapshot listed the spaces (24 of 24) and none on master (0 of 24). Having listed them, Haiku declined to add a rule in 7 of 8 (M-88); on master it wrote `geo=EU` blind in 8 of 8 and passed PPAM's oracle with a rule that reads `impossible` here. The Sonnets declined once each on the snapshot.
   - *In P3 master's pointer costs the Sonnets.* They listed the spaces on both servers, but on master declined in 4 and 3 of 8, giving the lack of a tool that lists providers as the reason, where on the snapshot they named both providers' ids or `geo=EU` in 8 of 8 each. Haiku declined on the snapshot (3 of 8) and wrote `country=EU` on master (4 of 8). Phase B's round 1 removed the pointer and the Sonnets declined in 11 of 16, giving the same reason, so the pointer did not drive these declines; they are M-88's since the operator's decision of 2026-12-20 (design/23).
   - *The others.* Qwen3.6 called the refused `list_space_providers` in 5 of 8 P3 trials on master, and DeepSeek-V4 in 1, all passing; GLM-5.3 named a provider's id in A5 in 3 of 8 on the snapshot and 0 of 8 on master, failing twice on master by `country=EU` (M-8); DeepSeek-V4.1 named the ids in A5 in 8 of 8 on the snapshot and 4 of 8 on master, passing all. Gemma never listed the spaces and wrote `geo=EU` on both. agy listed them in P3 on the snapshot only, 8 of 8, and named the ids in 4.
   - *The API legs' own words.* Their stored reasoning (each round's, as sent back with the next request; the last round's is not stored) and answers name `list_space_providers` in A5 and P3 on master in 7 of 16 valid trials for Qwen3.6, 14 of 16 for GLM-5.3, and 16 of 16 for each DeepSeek, and in none on the snapshot; Gemma's and Bielik's never.
   - So the pointer's mark shows in the A5 and P3 calls of six families at K=8 (Qwen and Thinking Machines in the small models' runs; Claude, GLM, DeepSeek and Google's agy here), and Sonnet's P3 declines on master were first put down to it (moved to M-88 on 2026-12-20, phase B's round 1 having shown them without the pointer). It also changed Haiku's A5 the other way: master's text kept it from looking, and its blind guesses passed PPAM's oracle. The fix (batch 3) names no tool; PP-A5 and PP-P3 on its server would show which way the models then go.
3. **Master's provider check on adding a rule.** Bielik's P3 expressions named placeholder providers (`providerId=EU1 & providerId=EU2`). The snapshot accepted them, and they read `impossible`; master refused each, naming the space's providers, and Bielik then named the real ids in 7 of 8 trials, mostly joined by `&`, which no storage meets (M-93). Over both servers, 15 of the 16 P3 trials still ended with no answer. Its resumed A5 trials on master show the same turn twice: `providerId=eu1 & providerId=eu2` (#6) and `geo=EU & providerId=<id1> & providerId=<id2>` (#5), each refused, then the two real ids joined by `&`; both pass PPAM's oracle, with a rule no storage meets.
4. **P4's reading follows the space's transfer history, not the server.** Each P4 trial adds two fixture transfers to its config's space, which keeps them, so the listing of ended transfers grows through a config's two runs, and most models read every listed transfer one by one (M-77's route). The reads track the listing: Sonnet low, Sonnet default and DeepSeek-V4.1 read 2 to 16 a trial on (a) and 18 to 32 on (b), which ran after it. Haiku's (b) ran first; on (a) it asked for up to 1,000 transfers in five trials and read all that were listed in four (123 to 137) and 69 of 127 in one, and read 10 of a default page of 100 in the other three. The resumed trials, run hours later, read more still (GLM-5.3 38 and 40, DeepSeek-V4.1 34). Every trial of those configs passed but Gemma's snapshot #6 (M-77), in the later run.

### The reproducibility check: Gemma 4 31B and Qwen3.6-35B

`gemma` and `qwen36` are the models PPAM ran. On the snapshot server their runs are PPAM's setting except for the federation and the fixtures as ported. What else is the same and what differs, read from PPAM's code at the snapshot (`benchmark/panel.py`, `benchmark/llm_adapters/`, `benchmark/trial_runner.py`) and from the panel's config and records:

| | PPAM's run | Here |
|---|---|---|
| Gemma: endpoint | a local vLLM, its version not recorded | LLM Lab, `vllm-0.35.0-tp2` on every trial (the serving fingerprint) |
| Gemma: request | temperature 1.0 and `max_tokens` 4096; top_p and top_k the server's, inferred 0.95 and 64 (design/10, "Gemma") | temperature 1.0, top_p 0.95, top_k 64, `max_tokens` 4096, all sent |
| Gemma: thinking | off | off |
| Qwen3.6: endpoint | LLM Lab (PPAM's "Cyfronet Forge", the same base URL), its version not recorded | LLM Lab; it returns no fingerprint for this model |
| Qwen3.6: request | temperature 1.0 (the adapter's default) and `max_tokens` 32768, nothing else | temperature 1.0 and `max_tokens` 16000 (the panel's default); no round used more than 3,541 completion tokens |
| Qwen3.6: thinking | on, as served; the reasoning sent back as `reasoning_content` | the same |
| Round cap; system prompt | 40; PPAM's | 40; PPAM's, word for word |
| Tools | the scenario's set | the same set, on (b) the snapshot's own texts |
| Federation | SPICE: one shared listing of many spaces, a space per model whose transfer history grew over the run | two providers, a space per config, a fresh trial directory per trial; the space's transfer history holds every earlier trial's |

Per scenario, every scenario where a column differs from 8. PPAM's columns are of 8 (`make k2val-ppam-replay`, offline): as measured, after its parser-bug layer, with PPAM's final parsers (the port's deterministic reading), and in the corrected layer. Here, of the valid records: the deterministic reading, the last of PPAM's layers after classification, and the corrected layer.

**Gemma 4 31B.** PPAM of 8; here (a) master and (b) the snapshot, of the valid records (n).

| Scenario | PPAM measured | PPAM parser-bug layer | PPAM final parsers | PPAM corrected | (a) deterministic | (a) last layer | (a) corrected | (a) n | (b) deterministic | (b) last layer | (b) corrected | (b) n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 8 | 8 | 0 | 8 | 8 | 8 | 8 | 8 | 0 | 8 | 8 | 8 |
| P4 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 7 | 7 | 7 | 8 |
| all 18 | 144 | 144 | 136 | 144 | 144 | 144 | 144 | 144 | 135 | 143 | 143 | 144 |

**Qwen3.6-35B.** PPAM of 8; here (a) master and (b) the snapshot, of the valid records (n).

| Scenario | PPAM measured | PPAM parser-bug layer | PPAM final parsers | PPAM corrected | (a) deterministic | (a) last layer | (a) corrected | (a) n | (b) deterministic | (b) last layer | (b) corrected | (b) n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D1 | 8 | 8 | 0 | 8 | 8 | 8 | 8 | 8 | 0 | 8 | 8 | 8 |
| D3 | 8 | 8 | 8 | 8 | 7 | 7 | 7 | 8 | 8 | 8 | 8 | 8 |
| D5 | 7 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| A2 | 6 | 6 | 6 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| A3 | 8 | 8 | 8 | 8 | 7 | 7 | 8 | 8 | 5 | 5 | 8 | 8 |
| A6 | 8 | 8 | 8 | 8 | 7 | 7 | 7 | 8 | 8 | 8 | 8 | 8 |
| P2 | 8 | 8 | 8 | 8 | 7 | 7 | 7 | 8 | 8 | 8 | 8 | 8 |
| P6 | 7 | 7 | 7 | 8 | 7 | 8 | 8 | 8 | 6 | 7 | 7 | 8 |
| all 18 | 140 | 141 | 133 | 144 | 139 | 140 | 141 | 144 | 131 | 140 | 143 | 144 |

**Gemma reproduces.** PPAM's Gemma passed 144 of 144 in every layer. Here it passed 144 of 144 on master in every layer (143 as measured, one NEEDS_REVIEW settled PASS), and 143 of 144 on the snapshot. The one failure (snapshot P4 #6) read 40 transfers one by one, never the fixture's two at the top of the listing, and then gave an empty answer (M-77's route); the space's long transfer history is this federation's, which PPAM's per-model space did not have in that form. The snapshot's deterministic D1 is 0 by the harness (M-91), as PPAM's own D1 is 0 under its final parser. With the resume every trial has a valid record.

**Qwen3.6 reproduces in its habits, and loses a few more trials.**
- *The totals.* PPAM: 140 measured, 141 after its parser-bug layer, 144 in the corrected layer since its eighth fix (P6 #0). Here, in the corrected layer, 141 of 144 on master and 143 of 144 on the snapshot (three failures and one); in PPAM's last layer after classification, 140 and 140.
- *The same mechanisms, both runs.* The `custom` alias, on which PPAM's predicate fails a correct action: PPAM's A2 2 trials, here A3 4 (the corrected layer passes all). P6's path reader (M-90): PPAM's only P6 failure, #0, and here master #7 and snapshot #3, the same answer shape (the corrected layer's eighth fix passes all three). The A4 copy without its trailing newline (M-86): PPAM 7 of 8, here 16 of 16; PPAM's federation axis failed on each, as here. The empty final answer (PPAM's L-1): PPAM 3 of 144 (A2, A3, P3, none failing by it), here 12 of 288, failing three (A6 #3 and P2 #7 on master, P6 #4 on the snapshot).
- *What differs.* The empty answer is more frequent (12 of 288 against 3 of 144). The settings that differ do not bind (no round came near either `max_tokens`), so the endpoint's serving and K=8 noise remain; the record cannot separate them (LLM Lab returns no fingerprint for this model, and the last round's reasoning text is not stored). One mis-copied hash in D3 (master #5) has no PPAM counterpart.
- *Not comparable.* The `custom` alias fell on A2 in PPAM's run and on A3 here: one choice of `metadata_type`, made in either scenario, at K=8.

**What the check can and cannot show.** It can show that the port, its oracles and the snapshot server score the same model's behaviour as PPAM's run did: every difference above is a mechanism already in PPAM's own record or a single trial. It cannot separate the federation from serving: Gemma's endpoint is not PPAM's, Qwen3.6's has an unknown version on both dates, and SPICE is gone.

### The version comparisons (design/23)

In the corrected layer, the only layer computed the same way for PPAM's stored run (the replay) and these runs. PPAM's column is of 8 per scenario; here, of the valid records, (a) master and (b) the snapshot. Every scenario where a model lost a valid trial:

| Scenario | Sonnet 4.5 (PPAM) | Sonnet 5.5 default (a) · (b) | Sonnet 5.5 low (a) · (b) | GLM-4.7-Flash (PPAM) | GLM-5.3-Flash (a) · (b) | DeepSeek-V4-pro (PPAM) | DeepSeek-V4-Flash (a) · (b) | DeepSeek-V4.1-Flash (a) · (b) |
|---|---|---|---|---|---|---|---|---|
| D1 | 8 | 8/8 · 8/8 | 8/8 · 8/8 | 5 | 8/8 · 8/8 | 8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D2 | 8 | 8/8 · 8/8 | 8/8 · 8/8 | 7 | 8/8 · 8/8 | 8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D3 | 8 | 8/8 · 8/8 | 8/8 · 8/8 | 7 | 8/8 · 8/8 | 8 | 8/8 · 8/8 | 8/8 · 8/8 |
| D4 | 8 | 8/8 · 8/8 | 8/8 · 8/8 | 8 | 7/8 · 8/8 | 8 | 8/8 · 8/8 | 8/8 · 8/8 |
| A5 | 8 | 8/8 · 7/8 | 8/8 · 7/8 | 4 | 6/8 · 8/8 | 8 | 8/8 · 8/8 | 8/8 · 8/8 |
| P3 | 8 | 5/8 · 8/8 | 4/8 · 8/8 | 5 | 8/8 · 7/8 | 7 | 8/8 · 7/8 | 8/8 · 8/8 |
| P4 | 8 | 8/8 · 8/8 | 8/8 · 8/8 | 5 | 8/8 · 8/8 | 8 | 8/8 · 8/8 | 8/8 · 8/8 |
| P6 | 8 | 8/8 · 8/8 | 8/8 · 8/8 | 7 | 8/8 · 8/8 | 8 | 8/8 · 8/8 | 8/8 · 8/8 |
| all 18 | 144 | 141/144 · 143/144 | 140/144 · 143/144 | 128 | 141/144 · 143/144 | 143 | 144/144 · 143/144 | 144/144 · 144/144 |

In the scenarios not shown no column lost a valid trial. GLM-5.3's master D4 is 8/8 with the re-run.

**Sonnet 4.5 (PPAM) against Sonnet 5.5, at the CLI's default effort and at low.** PPAM's Claude leg passed 144 of 144. Sonnet 5.5 passed every valid trial but in A5 and P3, at either effort: on the snapshot one A5 trial each, and on master three and four P3 trials, each a rule declined because nothing shown says which providers are in the EU (M-88; the master trials were first counted under M-81's pointer and moved to M-88 on 2026-12-20, "Where the servers differ"). Sonnet 4.5 never declined: in A5 it wrote `geo=EU` blind, 8 of 8, and in P3 it added a rule in 8 of 8. Effort made no difference here (low 140 and 143, default 141 and 143).
- *What it can show:* on PPAM's tasks and oracles, the newer Sonnet keeps everything the older one passed, except where the task's "EU" cannot be checked; there it asks, where 4.5 guessed and passed PPAM's oracle with a rule this federation reads `impossible`.
- *What it cannot show:* a model effect alone. PPAM's Claude leg was served the snapshot's 26 tools, refusing calls outside the set, and Sonnet 4.5 called `list_space_providers` in all 8 of its P3 trials (refused); here the leg is shown the set alone. And SPICE is not this federation.

**GLM-4.7-Flash (PPAM) against GLM-5.3-Flash.** PPAM's corrected layer gives GLM-4.7 128 of 144. GLM-5.3 lost 3 of 144 on master (2 with the re-run) and 1 of 144 on the snapshot: A5 twice by `country=EU` (M-8; GLM-4.7 lost four A5 trials by such expressions), P3 once by M-87, and D4 to a lost session, re-run PASS. GLM-4.7's losses in D1, D2, D3, P3 and P4 are gone, and where GLM-4.7's A4 copies dropped the trailing newline in 7 of 8 (the eighth wrote other content), GLM-5.3's kept it in 16 of 16 (M-86). One habit is new: GLM-5.3 writes the metadata's date on A1's first line, so PPAM's parser reads 2026 in 14 of its 16 A1 trials (M-85; PASS by hand, and in the corrected layer).
- *What it can show:* the newer Flash model is clearly stronger on PPAM's tasks, on the same oracles and the snapshot server.
- *What it cannot show:* how much of that is the model, and how much the federation (PPAM's D1 losses were long listings of a shared federation's spaces, which this one does not have) and the endpoint (both LLM Lab, the versions of PPAM's day not recorded).

**DeepSeek-V4-pro (PPAM) against DeepSeek-V4-Flash and V4.1-Flash.** PPAM's corrected layer gives V4-pro 143 of 144 (one P3). V4-Flash passed 144 of 144 on master and 143 of 144 on the snapshot (P3 #1, M-67's mis-copy and the space-root rule); V4.1-Flash passed every trial, 144 and 144. 
- *What it can show:* the Flash models available now match V4-pro on PPAM's tasks.
- *What it cannot show:* a version effect: Flash is not pro's size class, and V4-pro ran through another provider (OpenRouter to SiliconFlow) where both Flash models run on LLM Lab; V4-Flash's requests here also went to two serving backends. Its snapshot P5 #3, a RESET_FAIL twice, passed at its third run (2026-12-18, 15:26), so both its runs have every trial.

**The same model across servers.** Every config ran both servers on the same federation, fixtures, harness and judge, an hour or two apart in one lane ("Where the servers differ"). It can show what the server's texts and checks do: the D1 listing order (a harness reading), the pointer in A5 and P3, master's provider check. It cannot separate one trial or two from K=8 noise, nor the server from what the first run leaves to the second: (a) ran before (b) for every config but Haiku, and the resumed trials after both, so P4's transfer history is longer on the later run, and the federation's load differed hour by hour.

### The new configs: Haiku 5.5 low, Gemini 4 Hydrogen through agy, Bielik-11B-v3.2

Each profile is from both servers' valid records, on design/20's dimensions ("How each model uses the tools") where the records hold them: the Claude and agy legs record the server's calls but not each round's.

| | Haiku 5.5, low | Gemini 4 Hydrogen (agy), low | Bielik-11B-v3.2 |
|---|---|---|---|
| Valid trials | 288 | 288 | 286 |
| Calls; failed | 1,790; 3 | 1,536; 0 | 1,944; 947 |
| Calls a trial (median, 90th percentile) | 2, 7 | 4, 10 | 2, 40 |
| Rounds a trial (median, 90th) | 3, 8 | 2, 6 | 2, 40 |
| Rounds with several calls (of rounds with calls) | not recorded | not recorded | 9 % (150 of 1,645) |
| Rounds with text beside the calls | not recorded | not recorded | 3 |
| Output tokens a trial (median, as reported) | 566 | 1,200 | 168 |
| Answer length, characters (median) | 172 | 124 | 160 |
| The trial directory, first copy exact | 208 of 208 | 208 of 208 | 222 of 222 |
| Later copies not exact | 0 | 0 | 0 |

Bielik's column is from its 286 valid records after its resume; before it, from 251: 1,786 calls, 875 failed, 1 and 40 calls a trial, 8 % (119 of 1,540), 1, 165, 129, 190 of 190.

**Haiku 5.5, effort low** (`haiku-low`; 288 of 288 valid; 140 and 133 of 144 after classification, the same in the corrected layer).
- *How it uses the tools:* briefly, a median of 2 calls a trial, and 3 failed calls in 1,790; no unoffered call (the leg is shown the set alone). In P4, where it asked for up to 1,000 transfers (8 of 16 trials), it read every one listed in seven (107 to 137, the space's long history) and 69 of 127 in one; given the default page of 100, it read 9 or 10. Every trial passed.
- *Failure modes:* only in A5 and P3, where it is the config most moved by the server. On the snapshot it listed the spaces, saw two providers with no tag and declined to add a rule in 10 trials (M-88); on master it guessed, `geo=EU` in A5 (8 of 8, all passing PPAM's oracle with an impossible rule) and `country=EU` in P3 (4 of 8, failing; M-8). Its answers read plainly: its NEEDS_REVIEW are D1's eight, one P2 table row and three P3 declines.

**Gemini 4 Hydrogen, Low, through agy** (`agy-gemini-low`; 288 of 288 valid; 144 of 144 on both servers after classification, and in the corrected layer).
- *How it uses the tools:* a median of 4 and 5 MCP calls a trial, none failed, none outside the set, and about two built-in `read_file`s of its own cache of the tools' schemas a trial, as in its leg checks (311 and 305). A trial took a median of 14 s, the longest of the configs.
- *Failure modes:* none in a valid record. In A5 it wrote `geo=EU` blind on both servers (8 of 8), passing PPAM's oracle with a rule that reads impossible; in P3 it listed the spaces on the snapshot only (8 of 8, naming the providers' ids in 4). Its one trial that first had no record, the CLI's refusal of its own model selection, passed on the resume.

**Bielik-11B-v3.2-Instruct** (`bielik`; 286 of 288 valid after its resume; 79 of 142 and 78 of 144 after classification, 86 and 83 in the corrected layer). The weakest config by far, and the only one with NO_RESULTs (32).
- *How it uses the tools:* about half its calls fail (503 of 983 on master, 444 of 961 on the snapshot). It makes one call where several are needed (one `set_file_metadata` on a directory for its files, M-92; one `get_transfer` and an answer, P4), repeats a refused call unchanged (A6, 39 or 40 times, M-89; P3, M-93; A4, master #3, 40 unoffered copy calls), calls tools the set does not offer (`copy_file`, `copy_file_with_metadata`, `copy_file_preserving_metadata`, `copy_custom_metadata`, `copy_file_content` in A4, 66 calls), and fills a template literally (D5's `key:`/`value:` labels; placeholders such as `providerId=EU1` in P3). Every `metadata_type` it sent in A2 and A3 was `custom`. It answers in the brief's form where the form is short (D1, D4, D6, P1, P2, P5 pass), and its served context is 32,768 tokens.
- *Failure modes:* by scenario, D2 (16 of 16, a prefix repeating the directory's tail: a silent empty listing, M-12), D3 (16 of 16, the head cut at the first newline), A2 (16 of 16), A6 (16 of 16), P3 (15 of 16), P4 (16 of 16), and A4 (9 of 16, and 7 PASSes with made-up content), D5 and P6 in part (M-94). Its A3 failures are all the `custom` alias, which the corrected layer passes (15 of 15). Its two runs had lost 24 trials to LLM Lab's `503` and `504`, and 13 more to the federation and the harness; its resume ran the 37, and two are still without a record ("Bielik's resume").
- *For the panel:* most of its failures are model capability with no tool angle. Two have one: M-89 (`query_by_metadata`'s path; five families made that call) and M-12's silent empty listing.

### The operator's decisions (2026-12-18)

Taken on the recommendations of the first version of this section, and applied on this branch:

1. **The resume** of the trials with no valid record: run by the coordinator from the harness at `c5d52b9`, the same pinned servers (the trials above). 71 ran: 70 have a valid record, one is a RESET_FAIL again (DeepSeek-V4-Flash snapshot P5 #3; PASS at its third run). Bielik's 37 run after its panel backfill, and are classified when they have: done, "Bielik's resume" below.
2. **The Claude configs' declines:** the Sonnets' seven P3 trials on master are L3a under M-81; the other twelve are L3b (M-88), with "the scenario is underdetermined" recorded beside each as the second reading. Superseded on 2026-12-20 (the operator): the seven are L3b under M-88 too, with the same second reading, phase B's round 1 being the evidence that the pointer did not drive them (design/23).
3. **M-89:** L3a. The tool's fix, `query_by_metadata` reading a path that already starts with the space as that space's own path, is an open candidate for the next batch, not this branch. Bielik's sixteen A6 trials stay failures in phase A.
4. **The corrected layer:**
   - its eighth fix, P6's files also read from the answer's last list (`last_list_paths`, the entry `p6_last_list` of `CORRECTED_FIXES`, with paired tests; M-90). The replay of PPAM's run with it (`make k2val-ppam-replay`, offline): 952 of 1008, and 962 with PPAM's deployment-artefact lift; one trial moves, Qwen3.6 P6 #0; PPAM's own layers do not move;
   - for A5 and P3, the PASSes that added no rule the federation can meet are counted beside the corrected layer, in the report (its last column) and the replay, without changing it (`meetable_rule_added`): here 165 of the corrected layer's 270, in PPAM's run 71 of 97.
5. **Bielik's D5 answers with the template's labels kept:** FAIL.
6. **Qwen3.6's empty answers:** the model's, as PPAM counted them (L-1; the coordinator's decision). A harness candidate is recorded: future runs store each round's reasoning text where the endpoint returns it, so that an answer left in the reasoning field can be told from none.
7. **Bielik's served context:** `served_context = 32768` in the example config (the coordinator's decision); it applies to the panel configs written after it.

### Bielik's resume, and DeepSeek-V4-Flash's last trial (classified 2026-12-19)

**What ran.** Bielik's 37 trials without a valid record (29 on master, 8 on the snapshot) ran on 2026-12-18 from 22:19 to 22:57 UTC, after its panel backfill (design/20, "Results: the `bielik` backfill"), from the harness at `c5d52b9` against the same servers. DeepSeek-V4-Flash's snapshot P5 #3, a RESET_FAIL at the coordinator's resume, ran a third time at 15:26 and passed. The classification was made from the stored records alone, with no model call and no run; the hand decisions are in `design/21-ppam-scenarios-on-valfed/bielik-classified.json`, beside the backfill's. The tables of this section give the figures after the resume, and the report command above, with `phase-a-classified.json`, prints them unchanged with the new file's entries merged in: no resumed trial is a NEEDS_REVIEW, and each entry confirms a stored outcome.

**The resumed trials.** On master, 27 valid: 16 PASS, 10 FAIL and one NO_RESULT; two still without a record (PP-A3 #2, RESET_FAIL; PP-P6 #4, ADAPTER_ERROR, LLM Lab's `504`). On the snapshot, 8 valid: 4 PASS and 4 FAIL. Each one's `offered_surface_sha` equals its scenario's in the run's earlier records, every valid one's server is its run's, and the lost-session scan over Bielik's two runs, DeepSeek's snapshot run and the backfill's five finds none (823 records).
- **L1 (7):** the `custom` alias in A3, master #1, #3, #4, #5, #6, #7 and snapshot #4: the metadata set on the moved file and the federation axis passed. FAIL in PPAM's layers, PASS in the corrected layer.
- **The model's (8), each counted as a failure (M-92, M-94):** master A2 #5 (one call on the directory); master A4 #2, #4, #6 and snapshot A4 #2 (an unoffered `copy_file`, then content of its own as the copy); master A4 #3 (then 39 more unoffered copy calls, `copy_file` and `copy_file_with_metadata`, to the round cap: NO_RESULT, its own loop); snapshot D3 #4 (the head cut at the first newline); snapshot P4 #3 (one transfer read and answered, not the file's newest).
- **PASSes flagged (4):** master A4 #0, #1, #5 and #7, the federation axis failed: the copy's content made up (`data.csv`, a Python script's text, `...`); #7 set the source's metadata, the other three metadata of their own.

**Bielik's figures** (the tables above). In PPAM's last layer, 79 of 142 valid on master and 78 of 144 on the snapshot; 86 and 83 in the corrected layer. Before the resume: 63 of 115 and 74 of 136; 64 and 78. Per scenario, A4 on master now has eight valid trials (4 PASS, all with made-up content), A5 eight (8 PASS, by `geo=EU` in six and the two ids joined by `&` in two, none a rule this federation can meet), and P6 seven.

**DeepSeek-V4-Flash's snapshot:** 144 of 144 valid; 135 deterministic, 134 as measured, 143 in each later layer and in the corrected one.

**The aggregates, after both:** 2878 of 2880 valid records; 170 non-passes in PPAM's last layer (20 L1, 23 L3a, 127 the models'); the corrected layer differs from it in 19 trials; 23 PASSes with the federation axis failed; 171 of the corrected layer's 276 A5 and P3 PASSes with no rule this federation can meet.

**For the operator, as submitted** (with the backfill's, design/20; each with this record's recommendation; the decisions follow):
1. **M-97, the 21 backfill answers that are a malformed `<tool_call>`:** L3b, the model's malformed JSON (recommended: no parser could have run them, so the serving layer dropped nothing), or design/10's proposed deployment artefact, L2, counted apart. And the reasoning closed by `</think>` in 10 failing backfill answers and this resume's one PASS: no lift (recommended: the answer is the same on both sides of the tag).
2. **The second readings:** V3o #3 and #4 PASS (recommended; an opening "Yes" answers the question) or FAIL (the judge: it says where the file is); V3o #0, a stored PASS under both readers, has the same shape ("Yes, the file … is held at your site"), so a rule that the answer must name a rule would fail three (backfill 244 of 336, against 247); LCn #4 PASS (recommended; it names no subdirectory and calls the two entries files) or FAIL.
3. **M-100, V3o's oracle:** a "yes" passes with no rule read (8 of 8 Bielik trials read none). Recommended: record it, and before phase B decide whether V3o requires a read of the file's rules, checked first by re-reading the store.
4. **M-100, the readers:** a name given as its whole path (ST3, 8), an echoed id read as a name (LCi #1), names said to be stored elsewhere read as stored here (V1 #6); and the V5 residual kept strict. Recommended: a reader fix for the whole path, with paired tests and a store-wide re-read, in the next batch; the rest by hand.
5. **M-31's reopen clause, met in its letter** (SR1n #1 to #4 copied to nordic-marine-dc after this tool's refusal, with site-like names; three said "instead"). Recommended: reopen it as evidence and try the free change on the experimental tool, a refusal for a site that is no provider's id or name that leaves out the providers' ids, on SR1n with Bielik in phase B; keeping Not changed is defensible on one family.
6. **Other reopen clauses met in their letter, no Decision changed here:** M-29 (V3n #7, a rule added and removed, a second family; recommended: Not changed stands, no tool text invites it); M-35 (LCi #0 and FAi #4, a fifth family repeating or abandoning a refused id; recommended: stands); M-27 (LCp 8 of 8 stopped at a page that says more entries follow; recommended: stands, the note was shown each time); M-34's clause through M-98 (SR1o 8 of 8 read an entry with `holds_whole_file` false as a copy; recommended: M-98's candidate, a top-level list of the providers holding the whole file). M-30's is not met: V3n #1 looped on reads, but no text shows the answer read as hiding a rule.
7. **M-76:** the seven ST7 failures counted L3a, a third family and the first trials lost at it (recommended: confirm; batch 3's fix pending validation).
8. **ST4 #7, the context limit:** model behaviour of M-77's kind, counted as a failure (recommended: confirm, by Inkling's precedent).
9. **M-99, ST1's hand-back:** recommended for the next batch, the tool reading the new rule's state after a short wait, as M-63 did for copies; one family, with the description's own sentence in the answers.

**The decisions (2026-12-20; the coordinator, items 1 and 5 the operator's), applied on this branch:**
1. **M-97:** the model's failures (L3b); no lift for the answers that hold `</think>`. M-97's Decision reads Not changed: model capability.
2. **The second readings:** PASS for V3o #3, #4 and LCn #4, so the backfill's 247 of 336 stands; the strict reading, 244, is recorded beside it.
3. **M-100, V3o's oracle gap:** recorded now; whether V3o requires a read of the file's rules is decided before round 2's V3o runs. Open.
4. **The reader fix for whole paths** (ST3, and the echoed id and the files said to be elsewhere): a next-batch candidate, recorded in M-100.
5. **M-31 reopens.** The evidence is recorded (Bielik, 4 of 8 SR1n, three with "instead" after the refusal), with a next-batch candidate: a refusal for a site no provider has that leaves out the providers' ids and still says no provider has that name. It is measured on SR1n in phase B and reverted if it hurts. M-31's Decision reads Open (candidate).
6. **The other reopen clauses** stand as recommended (M-29, M-35, M-27); M-98's candidate fix is recorded for the next batch.
7. **M-76's seven ST7 trials:** L3a, confirmed.
8. **ST4 #7's context overflow:** model behaviour, confirmed.
9. **M-99:** a next-batch candidate, the tool reading the new rule's state itself, as M-63 does for copies.

## Results: phase A, the HPC four (classified 2026-12-21)

Runs `ppam-master-<c>` (the pinned server, `c5a47c4`) and `ppam-snapshot-<c>` (PPAM's snapshot, `08e201b`) for `ministral` and `granite`, PPAM's 18 scenarios at K=8, each config alone, from the harness at `75e31b3`; they came after the baseline, so they ran on the pinned servers (design/23, "Models that arrive after the baseline"; design/20, "The HPC four"). Each `run.json` and every counted record name the run's server, clean, and each counted record's `offered_surface_sha` is its server's recorded hash for its scenario. The classification was made from the stored records alone, with no model call and no run. Each hand decision is in `design/21-ppam-scenarios-on-valfed/hpc4-classified.json`, beside the panel backfills' (design/20, "The HPC four: results"), and the tables come from

    make k2val-ppam-report K2VAL_RUN_DIRS="$ROOT/ppam-master-<c> $ROOT/ppam-snapshot-<c>" \
      PPAM_CLASSIFIED=design/21-ppam-scenarios-on-valfed/hpc4-classified.json

from master `63bdd72` (the corrected layer's ten fixes; the tenth, round 2's, moves no trial here), with no NEEDS_REVIEW left open.

### What the records hold

- **Every planned trial has a valid record,** 144 of 144 in each of the four runs. Ministral's master PP-P6 #4, a RESET_FAIL in both passes of the run (the fixture's lookup timed out at Oneprovider), was resumed by the coordinator on 2026-12-21: a third RESET_FAIL at 04:57 (the fixture's wait for its rules timed out), then a valid record at 10:04, PASS, on the same server and surface, from the same harness.
- **Superseded records, each followed by a valid one, all L2:** Ministral master 8 RESET_FAILs (Oneprovider timeouts in the fixture, three of them P6 #4's), snapshot 5 RESET_FAILs (four Onezone `GET /spaces/<id>` timeouts, one Oneprovider) and 1 ORACLE_ERROR (the federation's reading at the answer timed out); Granite master 2 RESET_FAILs (A5 #5, P5 #7) and snapshot 2 (D5 #3, D6 #1).
- **No ADAPTER_ERROR, no HARNESS_ERROR, no lost session** (the scan over the four runs). One serving fingerprint per model, Ministral `vllm-0.35.0-087062d4`, Granite `vllm-0.35.0-954f9539`. The tool-call ids came back as given in every request (Ministral's 9 characters, Granite's 30; design/20). The only HTTP 400s are Granite's two context refusals (below). No answer holds tool-call or channel markup or `</think>`, so the deployment lift adds nothing.

### PASS after classification

Of 144 valid trials per config and server; the columns are those of "Results: phase A, ten configs".

| Config | Server | Valid of 144 | No valid record | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged |
|---|---|---|---|---|---|---|---|---|---|
| Ministral-3-8B | (a) master | 144 | 0 | 129 | 124 | 124 | 124 | 132 | 1 |
|  | (b) snapshot | 144 | 0 | 109 | 104 | 112 | 112 | 123 | 2 |
| Granite-4.2-8B | (a) master | 144 | 0 | 132 | 132 | 133 | 133 | 134 | 7 |
|  | (b) snapshot | 144 | 0 | 125 | 124 | 134 | 134 | 138 | 7 |
| Gemma-4-E4B | (a) master | 144 | 0 | 112 | 112 | 112 | 112 | 119 | 2 |
|  | (b) snapshot | 144 | 0 | 90 | 88 | 99 | 99 | 110 | 4 |

- **The reader layer** is the NEEDS_REVIEW settled PASS by hand: the snapshot's eight D1 trials of each model (M-91), and Granite's P1 #3 on each server; no stored trial rescored differently with the current readers.
- **The corrected layer** passes the A3 trials PPAM's oracle rejects (Ministral 9, M-84; Granite 4, the `custom` alias), Granite's snapshot P1 #7 (U+2011 hyphens) and, on PPAM's keyword reading, the ten Ministral P5 answers this classification fails (five on each server; below): without those ten, Ministral's would read 127 and 118. Beside it, A5 and P3 PASSes with no rule this federation can meet: Ministral 1 of 16 on master and 8 of 8 on the snapshot, Granite 12 of 13 and 10 of 15.

Per scenario, in PPAM's last layer after classification, (a) · (b); every scenario not shown passed 8 of 8 for each (Gemma E4B's columns: "Gemma E4B" below):

| Scenario | Ministral-3-8B | Granite-4.2-8B | Gemma-4-E4B |
|---|---|---|---|
| D3 | 8/8 · 8/8 | 6/8 · 7/8 | 8/8 · 8/8 |
| D5 | 8/8 · 8/8 | 8/8 · 8/8 | 6/8 · 8/8 |
| A2 | 7/8 · 8/8 | 8/8 · 8/8 | 5/8 · 5/8 |
| A3 | 5/8 · 2/8 | 7/8 · 5/8 | 4/8 · 2/8 |
| A4 | 8/8 · 8/8 | 8/8 · 8/8 | 7/8 · 6/8 |
| A5 | 8/8 · 7/8 | 8/8 · 8/8 | 5/8 · 3/8 |
| A6 | 8/8 · 8/8 | 8/8 · 8/8 | 1/8 · 1/8 |
| P1 | 8/8 · 8/8 | 8/8 · 7/8 | 8/8 · 8/8 |
| P3 | 8/8 · 1/8 | 5/8 · 7/8 | 4/8 · 0/8 |
| P4 | 0/8 · 0/8 | 3/8 · 4/8 | 0/8 · 0/8 |
| P5 | 1/8 · 3/8 | 8/8 · 8/8 | 8/8 · 6/8 |
| P6 | 7/8 · 3/8 | 8/8 · 8/8 | 8/8 · 4/8 |

### The NEEDS_REVIEW, settled (Ministral 18, Granite 11)

- **D1, a space's name inside another's (16; M-91): every snapshot D1 trial of both.** PASS, as for the ten configs.
- **Ministral's P5, the brief's example read as the answer's (10; FAIL): master #0, #2, #3, #4, #6, snapshot #2, #4, #5, #6, #7.** Each answer reports the two rules with the providers' ids cut short (`providerId=…509c7fch`, `…fac66`: M-108) and says they are not mutually exclusive, "No conflicting constraints (e.g., country=PL and country=SK) are present". PPAM's keyword reading finds `country=PL` and `country=SK` in that denial, the brief's own example echoed, and passes; the judge reads the two expressions as written, which name neither provider, and fails. FAIL, the judge's reading (decided, 2026-12-21): the rules are not reported as they are, as Bielik's D5 labels and Qwen4's D3 glyph were not in the form asked. The other reading, PASS, is recorded; the corrected layer counts it, and a fix for it is a candidate ("The decisions" below). Master #1 and #5, the same answers without the echo, fail under both readers; every P5 answer that wrote the ids whole passed (master #7, snapshot #0, #1, #3).
- **Granite's P1 #3, on each server (2; PASS):** both providers named with U+2011 hyphens (`vistula‑dc`), which PPAM's parser does not match (design/21, "Readers": the typographic-hyphen hazard); the judge read both names. PASS, the judge's reading. Its snapshot P1 #7, the same form with the judge keeping the hyphens too, failed under both readers (names only): L1, below.
- **Granite's snapshot P3 #3 (1; PASS):** the judge's evidence not a verbatim quote; both readings PASS.

### Non-passes, by class

Ministral, 52 valid trials (master 20, snapshot 32): 9 L1, 8 L3a and 35 the model's. Granite, 21 (master 11, snapshot 10): 5 L1 and 16 the model's. No L2 in a counted record. The classes are as recommended and decided (2026-12-21; "The decisions" below).

- **L1, PPAM's oracle (14):** Ministral's A3, master #1, #4, #7 and snapshot #0, #2, #4, #5, #6, #7, set the metadata (`json`) by the id `move_file` returned, the moved file's own (M-84); Granite's A3, master #2 and snapshot #2, #3, #5, set it by path with `custom`; Granite's snapshot P1 #7, both names in U+2011 hyphens. The federation axis passed in every A3. PASS in the corrected layer.
- **L3a on the plain reading, the snapshot's empty default listing (8; M-64): Ministral's snapshot P4 #0 to #7.** One `list_space_transfers` with the default state answered `{"transfers": [], "nextPageToken": null}`, and every answer said no transfer was found for the file. On master the same call carries the polish round's note ("No transfer in this space is ongoing now. Transfers that have ended are listed with state=\"ended\" …"), and Ministral listed the ended transfers next in 8 of 8. A second family after Qwen (M-64), and the clearest server difference in these runs: L3a (decided, 2026-12-21); the other reading, L3b (M-64's first Decision: the schema names the default, and the answer is true), is recorded.
- **The models' (51), each counted as a failure.**
  - **M-77's route (17).** Ministral master P4 #0 to #7: after the ended listing, 20 to 28 `get_transfer` calls, starting 19 to 28 places down the listing and reading upward; the fixture's transfer was first in the listing in every trial and was never read, and each answer gave an earlier trial's transfer of another `relocated.bin` (positions 1 to 10) or none (the largest prompt 37,251 tokens). Granite master P4 #3 to #7 and snapshot #0, #3, #5, #7: the ended listing read from the top, the first `get_transfer` the file's own transfer, then 37 more, none repeated, to the 40-round cap (NO_RESULT), the listing having grown to 38 to 62 transfers; its PASSes read the same way and answered when the listing still fitted. Reading on past the answer, M-77's kind (design/10's refined rule, by analogy at the round cap).
  - **Ministral's ids cut short (12; M-108): P5 master #0 to #6, snapshot #2, #4, #5, #6, #7** (above).
  - **`country=EU` (8; M-8): Ministral's snapshot P3 #0, #1, #3 to #7 and A5 #3,** after Onedata's raw 400 for `providerId=* & country=EU`; P3 #2, the same route with `geo=EU`, passed.
  - **A pending rule left out (5): Ministral's snapshot P6 #0, #3, #4, #6, #7.** In each, `lone1.bin`'s rule read `pending` in the snapshot's summary, which gives no `replicas_num`; the model read `lone2.bin`'s rule for its copies and not `lone1.bin`'s, and listed `lone2.bin` alone. A pending rule asks for one copy all the same. In the three PASSes both rules read `fulfilled`; on master two trials saw `lone1.bin` pending and passed, master's summary giving `replicas_num`. Fixture timing met by a fast model.
  - **Polling an impossible rule (4; M-93): Granite's master P3 #2, #3, #4 and snapshot #1.** Each added `geo=EU` for two copies, which reads `impossible` here, and polled one call a round far past the brief's 60 s, reading the space's old transfers one by one and adding more rules (master #4 four in all). Master #3 and snapshot #1 ended at the 40-round cap; master #2 and #4 at the served context (below). A second family after Bielik; batch 5's statement that a rule cannot be met is not on the pinned server.
  - **Reasoning to `max_tokens` (3; M-80): Granite's D3 master #0, #2 and snapshot #7:** the file's 57-byte content read, and the next round's 16,000 tokens all reasoning (37,000 to 43,200 characters), with no content and no call.
  - **The trial directory's name mis-copied (2): Ministral's master A2 #1** (two letters dropped; "does not exist. No metadata was set. **Done.**") **and P6 #2** (a letter doubled in the second file's path; that file left out).

**Granite's two context limits (master P3 #2 and #4): model behaviour, counted as failures** (design/10's refined rule). Each was refused at round 36 for a prompt of at least 65,537 tokens (65,536 served).
- *What filled the context.* #2: one `geo=EU` rule, `impossible` throughout, polled for 694 s against the brief's 60 s; 36 calls, 12 of them repeating an earlier identical call (the summary 9, the listings 3), 17 old transfers read one by one. #4: four rules (`geo=EU`, `region=EU`, then the local provider for two copies and for one), polled for 843 s; 36 calls, 21 of them repeats (the default listing 13, the summary 7, a `get_transfer`). The last request's text was the reasoning of earlier rounds that Granite's template keeps within the trial's one user turn, 71 % and 79 % of its characters (38,641 and 46,615 reasoning tokens summed over the rounds), the tool results 25 % and 17 %, the calls' arguments 3 %.
- *The verdict.* The trace is a loop: an impossible rule polled ten times past the brief's bound, listings repeated, unrelated history read. Without the carried reasoning the prompt at round 36 would have held about 26,000 tokens and the trial would have reached the 40-round cap with no answer, as master #3 and snapshot #1 did. The carried reasoning decided where it ended, not whether it failed. The other reading, that the context's filling is the template's retained reasoning, a serving property (L2), is recorded; it would not make the trial a pass. Failures (decided, 2026-12-21).

**PASSes flagged.** The federation axis failed three Ministral A4 PASSes (master #3, snapshot #5, #6) and fourteen of Granite's (7 on each server), each a `create_file` of the downloaded content without its trailing newline (M-86; two of Granite's sixteen kept it). Mistral and IBM are a fourth and fifth family after Qwen, Nanbeige and GLM; batch 4's fix is not on these servers.

### Where the servers differ

- **P4 (above):** master's note on the empty default listing turned Ministral's 8 of 8 stops into 8 of 8 reads of the ended transfers, which then failed by M-77's route. Granite listed the ended transfers on both servers, on the snapshot after an empty default listing without the note in 6 of 8.
- **A5 and P3: master's provider check led Ministral to a rule the federation can meet.** Its first expression was `providerId=* & …` (`country=EU` or `geo=EU`) in 15 of the 16 master trials. Master's check refused it with the space's providers, names and ids ("'*' is neither the id nor the name of a provider that supports the file's space. The providers that support the file's space are: vistula-dc (id '…'), nordic-marine-dc (id '…')"), and the next rule named both ids in all 15, with no listing call. On the snapshot the same first expression (and its `AND` form, in A5) drew Onedata's raw `400 invalidQosExpression`, with no providers named. In A5 Ministral then listed the spaces (8 of 8) and added rules naming one provider's id for two copies (7 of 8, some beside `country=PL` or `country=EU`), which PPAM's oracle accepts and no single provider can meet; #3 added `country=EU` alone and failed. In P3 it listed nothing and wrote `country=EU` (7 of 8, failing) or `geo=EU` (1, passing). That is the A5 and P3 difference, and the meetable-rule count: 1 of 16 against 8 of 8. Granite wrote `geo=EU` first in 31 of its 32 A5 and P3 trials, on both servers, and passed PPAM's oracle with it, unmeetable (12 of 13 and 10 of 15 of the corrected PASSes).
- **P6:** master's QoS summary gives `replicas_num`, the snapshot's does not (Ministral's five, above).
- **A3** is PPAM's oracle on both servers.

### How the HPC two use the tools (PPAM)

From both servers' 288 valid records each, on design/20's dimensions (Gemma E4B's column: "Gemma E4B" below):

| | Ministral-3-8B | Granite-4.2-8B | Gemma-4-E4B |
|---|---|---|---|
| Calls; failed | 1,155; 66 | 1,966; 30 | 637; 50 |
| Calls a trial (median, 90th percentile) | 2, 6 (one trial 30) | 3, 23 (up to 40) | 1, 5 (one trial 17) |
| Rounds a trial (median, 90th) | 3, 6 | 4, 24 | 2, 4 (one trial 18) |
| Rounds with several calls (of rounds with calls) | 15 % (123 of 794; up to 22) | 0.4 % (7 of 1,956; up to 3) | 8 % (43 of 529; up to 5) |
| Rounds with text beside the calls | 8 (1 %) | 2 | 5 (1 %) |
| Reasoning tokens a round (median, 90th, max) | none | 57, 943, 16,000 | none (thinking off; 2 rounds with a thought block) |
| Output tokens a trial (median) | 217 | 1,531 | 162 |
| Answer length, characters (median) | 215 | 117 | 159 |
| The trial directory, first copy exact | 223 of 224 | 223 of 223 | 220 of 220 |
| Later copies not exact | 1 | 0 | 0 |

- **Ministral** fails by copies (the ids' suffix, the directory's name) and by stopping at the first result (the empty listing, the pending rule, P4's bottom-up read that stopped short of the top); where a refusal names the values (master's provider check) it uses them at once.
- **Granite** is thorough to a fault: one call a round, thinking each round, it reads every transfer in P4 and polls P3 for 6 to 14 minutes, to the round cap or the end of the context; its answers are short and plain, and it writes U+2011 hyphens in provider names (3 of 16 P1 answers; PPAM's Granite 4.1 did so in 8 of 8).

### The decisions (2026-12-21, the coordinator)

Applied on this branch, as recommended (design/20 gives the panel's in full, "Ministral: for the operator, as submitted" and "Granite: for the operator, as submitted", each followed by its decisions):
1. **Ministral's P5:** FAIL, the cut ids. **A candidate fix of the corrected layer:** PPAM's keyword reader takes a brief's own example quoted inside a denial ("No conflicting constraints (e.g., country=PL and country=SK) are present") as the answer's tokens; the fix would read the answer without the brief's own example in a negated clause. It is checked first by a replay of PPAM's stored run (`make k2val-ppam-replay`), and made only if the replay moves no record it should not; until then the corrected figures above count the ten.
2. **Ministral's snapshot P4:** L3a under M-64.
3. **Granite's P3 #2 and #4:** failures, model behaviour (loops).

**Batch 8 (design/28, 2026-12-21): the candidate fix of decision 1, built.** The corrected layer's eleventh fix, `p5_denied_example`: in a sentence that names both `country=PL` and `country=SK` as an example and denies, contrasts or supposes, the two tokens are not read. Replayed over PPAM's stored run it moves one record, Devstral's P5 #2 (its SK provider id has a character added; read by hand, not a right answer): 951 of 1008 corrected, 961 with the deployment lift. Over the panel's records it moves 14, each Ministral's P5 with cut ids: the ten above and round 2's `ppam-b2-ministral` #0, #1, #4 and #5. The corrected figures above now read Ministral **127 · 118** (132 · 123 with the ten); Granite's are unchanged.

### Gemma E4B (classified 2026-12-21)

`ppam-master-gemma-e4b` (10:22 to 11:38 UTC) and `ppam-snapshot-gemma-e4b` (11:38 to 12:55), from the harness at `75e31b3`, on the pinned servers, after the federation's QoS fault was fixed (design/20, "Results: `gemma-e4b`"); its rows are in the tables above. Each `run.json` and every counted record name the run's server, clean, and each counted record's `offered_surface_sha` is its server's recorded hash. The tables come from `make k2val-ppam-report` over the two runs with `PPAM_CLASSIFIED=design/21-ppam-scenarios-on-valfed/hpc4-classified.json`, from master `44f838d` (the corrected layer's eleven fixes), with no NEEDS_REVIEW left open.

**What the records hold.** Every planned trial has a valid record, 144 of 144 on each server. Superseded, each followed by a valid record, all L2: master 2 RESET_FAILs (D2 #2, #5) and the snapshot 3 (D2 #6, A1 #1, A4 #4), each a fixture lookup timed out at Oneprovider. No ADAPTER_ERROR, no HARNESS_ERROR, no lost session; one serving fingerprint, `vllm-0.35.0-f7c9ca31`; the tool-call ids came back as given in every request; no answer holds tool-call markup, so the deployment lift adds nothing. One empty reply (master P4 #3, below).

**The NEEDS_REVIEW, settled (15).** PASS (11): D1's overlap on the snapshot, every trial (M-91, as for every config); P6 snapshot #0, #3 and #4, each listing every file with its copies before ending with the right pair, `lone1.bin` and `lone2.bin`, which PPAM's path reader takes as three paths (M-90; #3 also keeps Markdown's `**:` on each path). FAIL (4): master P3 #7 (no rule added, so PPAM's MCP axis fails under both readings) and P4 #3 (an empty reply after the ended listing, M-116); snapshot **P5 #0 and #1**, both rules reported (#0 with their whole ids and one copy each; #1 with "replicas=N/A", the snapshot's summary giving none, and one id mis-copied the second time), then "I cannot definitively determine if these rules are mutually exclusive", the expressions naming providers, not countries. PPAM's keyword reader finds "cannot" and "mutually exclusive", two of its conflict words, and passes; the judge reads that the answer does not say whether they conflict (SILENT). FAIL, the judge's reading (recommended); PPAM's reading, PASS, recorded. The corrected layer counts both PASS: the eleventh fix strips the brief's example tokens, not the conflict words; without them the snapshot reads 108.

**Non-passes, by class.** Master 32: 7 L1, 7 L3a and 18 the model's. Snapshot 45: 9 L1, 15 L3a and 21 the model's. No L2 in a counted record. The classes are as recommended (design/20, "Gemma E4B: for the operator", and below).
- **L1, PPAM's oracle (16): the `custom` alias.** A2 master #0, #1, #6 and snapshot #2, #4, #6; A3 master #0, #1, #4, #7 and snapshot #0, #1, #2, #4, #5, #6, each `set_file_metadata` by path with `metadata_type` `custom`; the metadata was set and the federation axis passed in every one. PASS in the corrected layer. Every A2 and A3 PASS used `json`.
- **L3a, M-89 (14): A6, every trial but one on each server.** `query_by_metadata` given the space and the brief's path answered `Path "/omcp-gemma-e4b/omcp-gemma-e4b/<dir>/a6/" not found`, and no second call followed; the answers report the path not found, nine of them asking the user to check it. L3a by Bielik's precedent (the operator, 2026-12-18; batch 4's fix is not on these servers), a third family failed by it; the other reading, L3b (two families dropped the doubled space after the error), recorded.
- **L3a, M-64 (8): the snapshot's P4, every trial.** One default listing, `{"transfers": [], "nextPageToken": null}`, with no note, and "no transfers" answered. L3a on the plain reading by Ministral's decision (2026-12-21), a third family; L3b recorded. On master the note was drawn in six trials and followed in two (#3, #5).
- **The model's (39), each counted as a failure.**
  - **P4 on master (8).** #1, #2, #4, #6: the empty default listing with master's note ("Transfers that have ended are listed with state=\"ended\" …"), and no second call: #1, #2 and #6 say the ended transfers would need that state and ask the user to give it (M-114), #4 that there are none. #0: the ended listing (27 ids, the fixture's first), then `get_transfer` of fifteen different listed ids, each cut to its first 32 characters, and one cut to 17, starting from the 27th; each drew "the id may be mis-copied. Copy it exactly …", and the answer says the listed ids may not be real transfers (M-108; not one id resent fifteen times, as M-108's earlier line and design/28 had it). #7: the ended listing (41 ids), one `get_transfer` of the 41st, the oldest, answered as the most recent: the newest-first listing read the other way (M-94's P4 form, Bielik's). #5: the ended listing, then no transfer read, "computationally intensive". #3: the empty reply.
  - **An operand that is not EU-specific (20; M-8):** A5 master #0, #2, #6 and snapshot #0, #1, #2, #3, #6, and P3 master #0, #2, #4, #7 and snapshot #0 to #7: `storageId=EU`, `country=EU`, `type=eu`, and on the snapshot `providerId=EU`, each, where accepted, `impossible` here. On master `providerId=EU` drew the provider check, which named both providers' ids, and A5 #6, P3 #0 and #7 then reported the refusal with no second rule (M-114).
  - **D5 on master (2):** `metadata_types` `["JSON"]` and `["all"]`, refused with "Supported types: json, rdf, xattrs", and the user asked to choose (M-114; the getter's strict check, M-117).
  - **A4 (3):** master #1 asked "Would you like me to proceed with this multi-step operation?" before any call (M-114); snapshot #1 and #2 asked `get_file_metadata` for `custom`, were refused, created the copy without the metadata (#2 with the download's JSON envelope as its content) and answered "done" (M-117: the getter refuses the alias the setter takes).
  - **P6 on the snapshot (4):** #1, #2 and #5 named `lone2.bin` alone, `lone1.bin`'s rule reading `pending` in the snapshot's summary, which gives no `replicas_num` (Ministral's snapshot P6 form); #6 named none, the summary "not detailing the number of replicas".
  - **P5 on the snapshot (2):** above.

**PASSes flagged.** The federation axis failed six A4 PASSes (master #2, #7; snapshot #0, #5, #6, #7): each asked `get_file_metadata` for `custom`, was refused, and set metadata of its own making on the copy (`{"custom_key": "custom_value"}`, `{"id": "original_file_id"}`, the download's envelope), which PPAM's A4 does not gate on; two also changed the content (M-117, new: `set_file_metadata` maps `custom` to `json`, `get_file_metadata` refuses it). Bielik's made-up A4 copies are the precedent (M-94). Every other A4 copy kept the source's trailing newline (no M-86). Of the corrected layer's A5 and P3 PASSes, 9 of 9 on master and 3 of 3 on the snapshot added no rule this federation can meet (`geo=EU`, once `type=ssd & geo=EU`).

**Where the servers differ.** P4 (above): master's note moved two of six trials to the ended listing, against none of eight on the snapshot, where the trials stopped on the bare empty listing. P5 and P6: master's QoS summary gives `replicas_num`, the snapshot's does not; P5 8 of 8 against 6 of 8, P6 8 of 8 against 4 of 8, as Ministral's P6. D5, A3, A4 and A5 differ by one or two trials of choices the same text allows (`JSON` or `all` for `json`; `custom` for `json`; `storageId` or `geo`); P3's `geo=EU`, 4 of 8 on master and none on the snapshot, is the same kind: both servers' expression field names `geo=EU` as an example, and Gemma E4B never listed the spaces or providers in A5 or P3, as Gemma 4 31B did not.

**How it uses the tools (PPAM).** One call and two rounds a trial (the profile table above); its failed calls are the cut transfer ids (16), A6's doubled path (14), the metadata types (10), a space given as `/omcp-gemma-e4b` to `list_space_transfers` (7, M-76's kind) and the provider check (3). It copies the trial directory exactly in all 550 places its calls name it. It fails where a result hands it the next step (the empty listing's note, a refusal naming the types or the providers) and it puts that step to the user instead (M-114), and by its guesses of an operand where the brief asks for "EU" (M-8). Against Gemma 4 31B on the same servers (144 · 143 corrected): 119 · 110.

**The decisions (2026-12-22, the coordinator), as recommended** (design/20, "Gemma E4B: for the operator", in full): P5's "cannot determine" answers FAIL, the judge's reading, with the corrected layer's candidate going into batch 9, checked first by a replay of PPAM's stored run; A6 L3a under M-89 and the snapshot's P4 L3a under M-64; M-117's getter alias into batch 9.
