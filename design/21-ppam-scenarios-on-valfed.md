# PPAM's 18 scenarios on the validation federation

Status: built and unit-tested, no run yet (2026-12-17). The port was checked offline against PPAM's stored K=8 answers ("Validating the port"): with the parsers PPAM's run was measured with, it reproduces 1007 of the 1008 per-trial verdicts. No model has run. The only federation calls so far are two read-only server preflights ("Server under test"). The operator's decisions on the open points are recorded below, and the run plan is at the end. Later the same day, the leg checks of the PPAM re-run's Claude and agy legs ran, one trial at a time on each server ("The leg checks of the PPAM re-run's legs"); no K=8 run has started.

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

Fixtures run in each config's own space, in the trial's directory, through `FixtureBuilder` (the files are its entries) and `ppam_fixtures.build_ppam`. That module adds the metadata, the rules (waited for with PPAM's convergence rule: the data held as each rule asks, or every rule `impossible`), P4's transfers and D1's spaces. Before the agent starts it records the facts the oracle needs (`K2Context.ppam`): the providers' ids, the spaces, the transfer made and the files' ids. `make valfed-check` now builds the PP fixtures whose 25.0 behaviour is unverified (D1, A6, P1, P2, P3, P4, P6) and takes a snapshot of each.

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

### The corrected layer

The report's corrected layer (operator, 2026-12-17) is PPAM's oracles with the three fixes, one per finding. It is computed offline from each stored trial, on the deterministic reading, as PPAM had no judge (`ppam_oracles.corrected_verdict`, `read(..., corrected=True)`):

1. **Typographic hyphens** read as ASCII, in the answer and in any reading's names.
2. **D1's spaces by their whole name.** A space name inside a longer one (`test` inside `CloudSKTest`) is not that space. Its count is the first number after the name on its line, as PPAM's `extract_int` takes it.
3. **The `custom` alias accepted** by A2's and A3's metadata check, as both servers accept it.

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

Two limits apply. DeepSeek's A1 #4 stays a FAIL: the final parser's date misreading is not one of the three fixes. Devstral's A2 #5 cannot be placed, since its file ids are not in the record. And D1's ground truth is the agents' own listings, 96 of them cut at 8 KiB, which can only make the corrected D1 more lenient.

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

   `valfed-check` builds and tears down the PP fixtures whose behaviour on 25.0 is unverified, and takes a snapshot of each: D1's space listing, A6's metadata, P1's two rules, P2's `impossible`, P3's transfer reads, P4's two transfers listed newest first, and P6's rules. A failure here is fixed before any run.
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
