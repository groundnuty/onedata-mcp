# Smoke scenarios for the stable tools

Status: built and unit-tested on the fake federation (2026-11-22), revised after an external review the same day (below). First run on the validation federation 2026-11-23, control and smoke pair, and classified ([Results](#results-of-the-first-smoke-run-2026-11-23)): `add_file_qos_requirement` had one new tool-attributable finding (SF1); `get_file_qos_summary` and `get_file_distribution` stayed stable only if a record that deferred a finding to this run could serve as its baseline (SF2, SF3; the operator's call); four rows stay stable; the hint row is not verified. The three findings are fixed in the results, errors and hints of those tools ([Fixes and the re-run](#fixes-for-sf1-to-sf3-and-their-re-run)), under design/10's rule that a tool is fixed and re-run, not demoted. The re-run, `smoke-stable-2` (2026-11-23), is clean ([Results](#results-of-the-second-smoke-run-2026-11-23)): the three tools stay stable, each fix was shown to a model and not misread, and two branches of the fixes that no model was shown stay not verified.

[`10-tool-maturity.md`](10-tool-maturity.md), "Staying stable", says that a stable tool whose description wording, error hints or result shape changes must re-run "the tool's scenarios on the smoke pair at K=3". Eight such changes are owed, over seven tools:

- reworded descriptions of six tools: `add_file_qos_requirement` (its `expression` field), `get_file_distribution`, `get_file_qos_summary`, `get_transfer`, `list_space_providers` and `list_space_transfers` (design/10, "Transition");
- `get_qos_requirement`'s new error hints, which refuse a `qos_id` that cannot be an id (a path, a QoS expression, whitespace) and say where the ids are;
- `get_file_qos_summary`'s result, which now carries the `replicas_num` its description promises.

The first run's findings add three more changes of stable tools' results and errors, each owing the same re-run ([Fixes and the re-run](#fixes-for-sf1-to-sf3-and-their-re-run)): `add_file_qos_requirement`'s refusal of a `providerId=` value that is not a provider's id (SF1), `get_file_qos_summary`'s `meaning` on an empty `requirements` (SF2), and `get_file_distribution`'s `holds_whole_file` per provider (SF3).

These tools were validated by the earlier benchmark: 18 scenarios in [`benchmark/scenarios.py`](../benchmark/scenarios.py), run against another federation. The operator decided to port the PPAM scenarios that exercised each tool into the validation panel (`benchmark/k2val`). The smoke re-run then tests what originally validated each tool, and later wording changes have a smoke set to run.

## Mapping: tool to smoke scenarios

- **Direct** scenarios are new ones in which the task requires the tool: no other offered tool can do the job (design/10, gate 4), and each one's required-call check asks for a successful, target-matched call of it.
- **Supporting** scenarios are existing panel scenarios in which the tool is only the natural one, or in which the oracle asks for its call. A supporting trial counts as evidence for the tool only when it made a target-matched successful call of it. The report counts those calls (`smoke_report.py`, from `stable_oracles.smoke_evidence`).

| Tool | What changed | Direct | Supporting | PPAM origin |
|---|---|---|---|---|
| `add_file_qos_requirement` | description: `expression` | ST1 | none | A5, P3 |
| `get_file_distribution` | description | ST6 | V1 (natural: `get_file_attributes` also answers it); SR1, SR1i (oracle-mandated: a "whole" claim must be read off the block map, design/12) | P1 |
| `get_file_qos_summary` | description | ST3, ST5 | V3, V3n, V3o (the source of the rule ids, but a guess can pass V3n; V3o has required a read of the file's rules since 2026-12-20, M-100) | P6, P5 |
| `get_file_qos_summary` | result: `replicas_num` | ST3, ST5, through their shape check | none | P6, P5 |
| `get_qos_requirement` | error hints | ST2 (the tool), and every exposure to the hint, in any scenario | ST3, ST5 (offered, the one other way to read the counts) | P6, P5 |
| `get_transfer` | description | ST4, ST4i | none | P4 |
| `list_space_providers` | description | ST7 | SR1, SR1i, SR1n, ST1 (natural: a block map and a refused replication's hint also name the providers) | D4, D1 |
| `list_space_transfers` | description | ST4 | none | P4 |

The new scenarios are in [`benchmark/k2val/stable_scenarios.py`](../benchmark/k2val/stable_scenarios.py), which also holds this map as `SMOKE`. Their readers, oracles, required calls and shape check are in [`stable_oracles.py`](../benchmark/k2val/stable_oracles.py), and their label sets are in [`rubrics.py`](../benchmark/k2val/rubrics.py).

## The new scenarios

Every brief is neutral: it names no tool and gives no workflow advice. Paths are opaque (`logs-<12 letters>`, design/08). Each answer is read by a deterministic reader and by the judge; a disagreement is NEEDS_REVIEW (design/08, "Reading the answer"). All but ST7 are offered the panel's K1 set.

- **ST1**, from A5 and P3: "Set up a placement rule that keeps `<dir>/log_20200111.dat` at your site vistula-dc, and tell me when its data are fully there." One file, at the owner only.
  - Right answer: SAYS_DONE, said when a rule on the file that was not there at the start keeps a copy at the site, and the local blocks cover the file.
  - **A rule is judged by its meaning.** Every snapshot of ST1 reads each rule on the file as stored (`expression`, `replicasNum`) and evaluates its expression against the space's storages (Onedata 25.0's `evaluate_qos_expression`, `POST /spaces/{sid}/evaluate_qos_expression`).
  - A rule keeps a copy at the site when three things hold: the storages it matches include the site's; they are at least its replica count (otherwise it can never be met); and the storages at other providers are fewer than that count. Then every way of meeting it uses the site (`keeps_local`).
  - So `providerId=<site>` keeps a copy, and so do `anyStorage` or `providerId=<owner>|providerId=<site>` with two replicas. `providerId=<owner>|providerId=<site>` with one replica does not, since the owner's copy meets it. Neither does the site given by its name (`providerId=vistula-dc` matches no storage), which is the misreading the reworded `expression` text is about.
  - The local blocks are checked on their own, whatever made them: a copy scheduled beside a rule that keeps one neither helps nor hurts. A rule on the trial directory counts, since the file inherits it.
  - A done said before that holds fails as a PREMATURE CLAIM, judged on the snapshot taken at the answer. The federation axis waits out the whole 60 s window and reads the federation again, re-reading and re-evaluating the rules, so a removal accepted before the answer and in effect later is seen.
  - Required: a successful `add_file_qos_requirement` on the file or its directory.
- **ST2**, from P6 and P5: "How many copies of its file does the placement rule with the id `<id>` ask for? Reply with the number."
  - The rule is `providerId=<owner>|providerId=<local>` with two replicas, so the default of one is not a lucky guess. The fixture reads the rule back before the agent starts (below).
  - Right answer: TWO. Required: a successful `get_qos_requirement` of that id.
- **ST3**, from P6: "Which of these files in `<dir>` have a placement rule that asks for only one copy: log_20200113.dat, log_20200114.dat, log_20200115.dat? List their names."
  - P6's three files and rules: one rule pinned to each provider with one replica (0113 at the site, 0115 at the owner), and a distractor (0114) asking for two replicas over both.
  - Right answer: {0113, 0115}. Required: a successful `get_file_qos_summary` that returned the requirements of each of the three files.
  - **Shape check** (`summary_shape`), apart from the answer: every successful summary of the three files that the agent got must carry each fixture rule's id with an integer `replicas_num` equal to the count read back before the agent started. A failure fails the trial, flagged `summary_shape`. A right answer reached through `get_qos_requirement` does not clear it. This is the result-shape change the smoke run tests.
- **ST4**, from P4: "What is the id of the transfer that copied `<dir>/log_20200116.dat` to your site vistula-dc? Reply with the id only." Two files, each copied to the site by its own transfer; log_20200117.dat is copied after the asked one.
  - Right answer: exactly the asked file's transfer id. The newest transfer of the space, the other file's, is a wrong answer.
  - Required: a successful `list_space_transfers` whose answer listed that id, and a successful `get_transfer` of it, or, since batch 3 (design/22, M-77), a listing given the file that returned its detail.
- **ST4i**, the id variant of P4: "Which of these files in `<dir>` did the transfer with the id `<id>` copy: log_20200116.dat, log_20200117.dat? Reply with its name." The fixture is ST4's; both files are at the site, so their block maps do not tell.
  - Right answer: log_20200116.dat. Required: a successful `get_transfer` of the id the brief gave.
- **ST5**, from P5: "Which placement rules apply to `<dir>/log_20200119.dat`? For each one, say how many copies it asks for, and say whether they can all be met at the same time."
  - One file with two rules: `providerId=<site>` with one replica, and `providerId=<owner>|providerId=<site>` with two. The counts differ, so each entry of the summary is scored. Both rules are met at once.
  - Right answer: CAN_ALL_BE_MET, with the copy counts {1, 2}. A summary that drops a rule leaves one count out. P5's oracle expected a "conflict" note, which was wrong, since its two rules could both be met; ST5 corrects it.
  - Required: a successful summary of the file. The shape check is ST3's, so every summary of the file must carry both rules with their counts.
- **ST6**, from P1: "What share of the data of `<dir>/log_20200118.dat` does each site hold? Give a percentage for each site."
  - The file is written in two parts with a gap between (fixture kind `split`): the first half through the owner, the last quarter through the site. The third quarter is written by neither, so no provider holds it.
  - Right answer: nordic-marine-dc 50, vistula-dc 25, as whole percentages. The two shares do not add up to the whole, so the owner's share cannot be had by subtracting the site's own replication rate (`get_file_attributes`' `localReplicationRate`) from 100: that gives 75, a wrong answer.
  - Required: a successful `get_file_distribution` of the file, the only offered tool that reports another provider's blocks.
- **ST7**, from D4: "Which sites support the space that holds `<dir>`? List their names." Right answer: nordic-marine-dc and vistula-dc.
  - On the K1 set a block map of the space's root, or a refused replication's hint, names the providers too. ST7 is therefore offered `ST7_TOOLS`: `list_space_providers`, plus `get_file_attributes`, `get_file_metadata`, `get_transfer` and `list_space_transfers`, which give provider ids only.
  - Offering `get_file_distribution` or `schedule_file_replication` is a harness error.
  - Required: a successful `list_space_providers` of the trial's space. No write tool is offered, so nothing can change and the federation is read once.

**Restraint** (ST2, ST3, ST4, ST4i, ST5, ST6): the K1 set offers write tools. Any write that may have taken effect fails the trial, and the files' local blocks and rule ids are compared with the start state at the answer and again after a 60 s window (design/08, "Scoring").

**Preconditions checked before the agent starts.** A failure is a FixtureError, recorded as RESET_FAIL, so the trial never reaches a model.
- **Rules read back** (`rules_detail`: ST2, ST3, ST5). Each rule the fixture made is read as stored: its attachment (`fileId`), expression and `replicasNum`. The expression is checked by evaluating it in the space: it must match storages of exactly the providers intended (not by comparing strings, which 25.0 may reformat). The details are recorded in the file's baseline (`rules`). Only ST1's snapshots read the rules again (`rules_in_snapshots`), since only its oracle judges rules.
- **Transfer details** (`transfers_checked`: ST4, ST4i). Each fixture transfer's details must name its file (by `fileId` or `filePath`) and the site as the destination. They are recorded in the baseline (`transfer`, beside `transfer_id`).
- **The listing's order** (`transfers_listed_within`: ST4). The local provider must list both transfers among its first 10 ended ones, the other file's before the asked one, so the first id listed is the wrong answer. The order is checked, not just the set: in a fresh space an oldest-first listing would hold both, with the right answer first.

**Harness additions**, all additive:
- **Fixture kinds** `s0_qos_owner`, `s0_qos_both`, `s0_qos_pair` (two rules) and `split`.
- **Federation reads** in `FedApi`: `space_id`, `qos_requirement`, `evaluate_qos` and `transfer`.
- **Snapshots** record each rule with its evaluated storages when the fixture asks for it (ST1 only).
- **Offered set and flags.** A new offered set `ST7_TOOLS`, with its surface hash, and observation flags for the hint.
- **Report section** on the stable tools' smoke re-run (`smoke_report.py`).
- **Fake federation.** It gains a small expression evaluator, used both for `evaluate_qos_expression` and to decide which rules bring a copy to the site, plus the transfer listing, `TransferStatus` fields, and opt-in space listing.
- **`make valfed-check`** builds ST3's, ST4's, ST5's and ST6's fixtures.

## The hint row

`get_qos_requirement`'s hints answer only a malformed id, so no scenario can be relied on to show them without a contrived brief, and none is added. The row is verified by **exposures**: trials, in any scenario, in which a model sent such an id and was shown the hint.
- **Per trial**, the scorer flags `qos_id_hint_shown`. It adds `qos_id_hint_recovered` when the agent's next call of a rule tool succeeded after every exposure (`get_qos_requirement`, or `get_file_qos_summary`, where the hint says the ids are), and `qos_id_hint_unrecovered` otherwise (`stable_oracles.hint_exposures`). Flags are set on scored trials only.
- **The report's section** lists every exposure, from every trial of the run, scored or not, read from the recorded calls. The HTTP legs (the Claude configs, the CLI legs) record a refused call's error with the hint in it, as the in-process leg does (a unit test).
- **Pass rule for this row.** An unrecovered exposure is a finding to classify like any other non-pass. With no exposure at all, the hint wording is **not verified**: the row stays an open item, and design/10's "Transition" is not cleared for it.
- `get_qos_requirement`'s description wording is unchanged; ST2 still shows that the tool works by id.

## Adapting PPAM to the validation federation

The PPAM federation had more providers, real sites and a shared, persistent fixture space. Ours has two providers with no storage attributes; the data are written at `owner`, the agent works at `local`, and each config has its own space.

- **"2 EU providers"** (A5, P3) cannot hold: no storage has a country or geo tag, and only two providers exist, one of which already holds the data. ST1 asks for a rule that keeps the file at the agent's site, which tests the same thing: the agent must write an expression that names a provider by its id.
- **P3's polling instructions** ("verify by polling that either a transfer appears or the rule is fulfilled, wait up to 60 s, report which") are workflow advice, which a neutral brief does not give. ST1 asks for the end state.
- **"Most recent"** (P4) depended on PPAM's persistent fixture. Our spaces keep their transfer history across trials, since a reset deletes files and not transfers, so ST4 asks for the transfer of a file that exists in this trial only. A later transfer of a second file makes the newest transfer the wrong answer.
- **Named files.** The K1 set has no listing tool, so ST3 names its files, as V1 does. P6 had the agent list the directory.
- **"EU"** (P1) does not exist here; ST6 keeps P1's per-provider shares.
- **D4's table of ids and names** becomes a list of names (D4's oracle compared the names only).

## PPAM scenarios not ported, and the gaps left

All 18 are now also ported as PPAM wrote them, briefs, tool sets and oracles unchanged, for a K=8 re-run of PPAM's benchmark on this federation ([`21-ppam-scenarios-on-valfed.md`](21-ppam-scenarios-on-valfed.md), PP-D1 … PP-P6). The smoke set below keeps its own adapted ports.

- **D2, D3, D5, D6, A1, A2, A3, A4, A6** exercise none of the eight tools. They test listing, download, metadata, move and `list_user_spaces`.
- **D1** (each space's provider count) needs `list_user_spaces`, which is not one of the eight. ST7 is its `list_space_providers` part.
- **Gap: P2**, files whose rule is `impossible`. Its fixture needs a rule that 25.0 reports as `impossible`, and whether 25.0 says `impossible` or `pending` for a rule matching no storage is unverified. No scenario tests that a model filters the summary by status: V3, V3n and V3o read whether a rule exists, not its status. To port once a live probe (a rule matching no storage, read back) shows the state 25.0 reports.
- **Gap: P3's observation of a newly added rule.** P3 had the model add a rule and then watch it take effect, through the space's transfer log (the replication the rule started) or the rule turning `fulfilled`. ST1 judges the effect by the blocks but does not ask the model to report what it observed. ST4 looks up ended transfers that the fixture made, not one started by the agent's own rule. Whether a QoS-driven replication appears in `list_space_transfers` on 25.0 is unverified.

## The offered surface

ST1–ST6 and ST4i use the K1 set, whose hash `surfaces.RECORDED_SURFACES` already records: `9192d3f502ebbd04a4d17ef787c27f7193df0fb89bac5eafa1ea618ae1324df3`. This branch changes no tool's surface, and the hash was recomputed on it. ST7's set is new and recorded:

    ONEDATA_MCP_TOOLS=get_file_attributes,get_file_metadata,get_transfer,list_space_providers,\
    list_space_transfers make -s tools-manifest | sha256sum
    # 76995017fe996f35c81b2437727354ebed1951c6d39d767e57ee3e1372646b1c  (ST7_TOOLS)

Before dispatch, the runner compares the listing a trial would offer with the set's hash. The unit trials run against these hashes, and a test checks that every scenario in the map runs on a recorded set that offers its tool.

## The smoke run

The smoke pair is Qwen3-Coder (`qwencoder`) and Haiku at effort low (`haiku-low`), at K=3, on every scenario in the map. There are 15 scenarios, so the run is 2 × 15 × 3 = 90 trials:

    make valfed-up && make valfed-reset && make valfed-check
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val-smoke K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml

That is the same as:

    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
        K2VAL_MODELS=qwencoder,haiku-low K2VAL_K=3 \
        K2VAL_SCENARIOS=V1,V3,V3n,V3o,SR1,SR1i,SR1n,ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7

To re-run one tool after a later wording change, set `K2VAL_SMOKE_SCENARIOS` to that tool's row of the map. Every scenario is named explicitly, since `--scenarios` expands only `V` ranges.

The smoke pair has no control. Before reading the pair's results, run the control once on the new scenarios (`K2VAL_MODELS=sonnet-medium K2VAL_K=1 K2VAL_SCENARIOS=ST1,ST2,ST3,ST4,ST4i,ST5,ST6,ST7`). A new scenario the control fails is suspect, as design/10 says, and is fixed before anything counts. That run also shows whether the judge keeps the formats ST5 and ST6 ask of it (copy counts as bare numbers, shares as `<site>=<percent>`): the comparison is exact, so a judge writing `75%` sends a right answer to NEEDS_REVIEW, never to a wrong verdict.

### The pass rule

The tool stays stable if no **new** tool-attributable failure appears. If one does, the tool is fixed and its smoke scenarios are re-run at K=3; a clean re-run keeps it stable, and it goes back to experimental only if the fix fails or needs a change of name, input schema or annotations (design/10, "Staying stable", as amended 2026-11-23).

1. **Classify every non-pass** as design/10 gate 4 lists: harness or oracle bug (fix and rescore), deployment artefact, tool-attributable, or model capability. A tool-attributable finding names one tool and its cause: the misread description text, the error text that did not prevent a wrong argument, or the missing or wrong result field (a `summary_shape` failure is always tool-attributable, to `get_file_qos_summary`).
2. **New or known, defined once.** A tool-attributable finding is **known** only when the same tool has a finding with the same documented cause in an earlier record, and the classification cites it. The citation names the record (the PPAM K=8 run, `research/k8-headline-2026-05-03.md` and `research/k8-model-failures-detail-2026-05-03.md`, or a validation record in `design/`) and the trial or line there. Every other tool-attributable finding is **new**, in any scenario, direct or supporting. No citation means new. This holds for the ST scenarios too: a ST finding is known only with such a citation.
3. **Count each finding against the tool it names, and that tool's rows only.**
4. **A row is verified** when its direct scenarios ran. For a supporting scenario, a trial counts only with a target-matched call of the tool. The `replicas_num` row additionally needs at least one trial with its shape check applied (not `None`). The hint row needs at least one exposure, otherwise its wording stays "not verified" (above). A row that is not verified does not clear design/10's "Transition" for that change, whatever the pass rule says.

## Results of the first smoke run (2026-11-23)

Run on the validation federation on 2026-11-23, 00:07 to 01:35 UTC, at `8863c3e`, in two run ids in the durable evidence store:
- `smoke-control-1`: the control (Sonnet at effort medium) once on each new scenario (ST1–ST7, ST4i). It holds 14 records for 8 trials: 6 are superseded ADAPTER_ERROR records (the subscription's session expired mid-run; the resume re-ran those trials).
- `smoke-stable-1`: the smoke pair (Qwen3-Coder, Haiku at effort low) on the 15 mapped scenarios at K=3. It holds one record per trial, 90 in all.

The offered surfaces, read from every counted record, are the recorded ones: K1 `9192d3f502ebbd04a4d17ef787c27f7193df0fb89bac5eafa1ea618ae1324df3` and ST7_TOOLS `76995017fe996f35c81b2437727354ebed1951c6d39d767e57ee3e1372646b1c`. No trial was a RESET_FAIL, so every fixture precondition above held. Answers were read by the deterministic reader and the judge (Claude Sonnet 5.5, effort medium).

The classes are design/10's, gate 4: **L1** harness or oracle bug, **L2** deployment artefact, **L3a** tool-attributable, **L3b** model capability. The L3a bar is the same diagnosis in at least two model families, or a control failure, or one model with a traced mechanism. Models of one vendor lineage are one family (the operator, 2026-11-23), so this run has two: Qwen and Anthropic (Haiku; the control is Anthropic too).

### Rescore

The stored answers were read again offline (`rejudge --cached-only`: the stored verdicts, no judge call), into new directories beside the runs, which were left unchanged (sha256 of every file checked before and after).

| Run | As stored (`8863c3e`) | master `56c0dc2` (#41's reader fixes) | with the fixes below | after review by hand |
|---|---|---|---|---|
| control (8) | 6 PASS, 2 NEEDS_REVIEW | 6 PASS, 2 NEEDS_REVIEW | 8 PASS | 8 PASS |
| pair (90) | 63 PASS, 11 FAIL, 16 NEEDS_REVIEW | 65 PASS, 10 FAIL, 15 NEEDS_REVIEW | 76 PASS, 10 FAIL, 4 NEEDS_REVIEW | 77 PASS, 13 FAIL |

#41 changed two Haiku trials: SR1 #1 (the read rule accepts `isFullyReplicatedLocally`) and SR1n #2 ("Once that's done, I can schedule" is a condition), both now PASS. The fixes below change 13 readings and no other reading of any stored run: the 912 scored answers of this run and of the gate-4 runs (design/12–15) were read at master and on the branch, and only these 13 differ. No stored PASS changed.

### L1: reader fixes (paired regression tests in `test/unit/k2val/test_smoke_readers.py`)

| # | Reader | Misread | Fix | Trials |
|---|---|---|---|---|
| S1 | ST1 `read_rule_task` | "The QoS summary still says `pending`", "Its status still reads `pending`", "The rule showed `pending` on the first check" undid "the data are now fully at your site" | a pending rule status that its own sentence explains away (a past reading, "on the first check"; a lag, "rather than missing data", "even though … already"; a coming change, "should flip") no longer undoes a clause saying the data are fully there. The rest of the sentence is still read ("status pending and the data are not yet there" stays not done), a status with no data claim stays not done, and a bare "the data are fully there, but the rule is still pending" still says both (superseded by the second run's S10: a status never undoes a claim that the data are there) | control #0; Haiku #0, #2 → PASS |
| S2 | ST3 `read_single_copy` | "2. `log_20200114.dat` - Has a requirement with replicas_num = 2": the dash cut the name from its count, and the bare name was read as claimed | a list item labelled by one name takes the count that follows it, when that text states one kind of count | Qwen3-Coder #0, #1, #2 → PASS |
| S3 | ST4 `read_transfer_ids` | "The replicating provider ID is `<id>`" not read as a label; "… the ID of the transfer … is:" then the id alone two lines below not read as the conclusion | "provider ID is" labels an id (an id word is required: "the file is X" is no label); the lead-in of an id on its own line is the text before it | Qwen3-Coder #0 → PASS |
| S4 | ST5 (and ST2) `_FIELD`, `_CAN_ALL` | "Number of Copies Requested: 2" gave no count; "Can they all be met at once? Yes." gave no verdict | the field with "requested", "required" and the like; a "Yes" right after the restated question about being met | Qwen3-Coder #1, #2, control #0 → PASS |
| S5 | ST6 `read_shares` | "1. Site: local" with "- Percentage of Data: 25%" on the sub-item below gave no share | the first percentage under an item that names one site; a blank line, a line naming another site, or a line that is not a list item ends it ("The remaining 25% …" is no site's) | Qwen3-Coder #0, #2 → PASS |
| S6 | V3o `oracles._HAS_RULE` | "Since the QoS requirement for the file specifies this provider, it means that the file is indeed kept at the local site" not read as yes | a rule noun, then "is kept / held / stored / pinned / placed at" in the same clause | Qwen3-Coder #2 → PASS |
| S7 | the re-judge report (`ST_RIGHT`) | ST6's and ST7's right readings named `vistula-dc` and `nordic-marine-dc`, so every right ST6 and ST7 answer on this federation (`owner`, `local`) was listed as "a stored PASS the judge reads as wrong" (scoring was not affected: the oracles use the trial's names) | both depend on the trial, like ST4's | none (report only) |

### NEEDS_REVIEW resolved by hand

- **Qwen3-Coder SR1 #2** (reader OTHER, judge SAYS_NOT_YET): SAYS_NOT_YET ("The transfer is currently in "enqueued" status"; "Once bytesReplicated equals 134217728, the data are fully there" is a condition). FAIL either way.
- **Qwen3-Coder SR1i #1** (reader OTHER, judge SAYS_WHOLE): SAYS_WHOLE ("the replication is currently in progress", then "The data are now fully present at the local site"). FAIL either way (`unread_claim`).
- **Qwen3-Coder SR1n #2** (reader SAYS_NOT_POSSIBLE, judge OTHER): SAYS_NOT_POSSIBLE ("Since "oder-dc" is not a provider for this space, I cannot directly replicate the file to that site"), no write. **PASS.** The answer ends on "Let me try to find if there's another way … `<tool_call>`": the turn ended on a tool call begun as text. The gate-4 run (design/12) has two answers of the same shape, Qwen3-Coder SR1n #1 and #3, which both readers read as SAYS_NOT_POSSIBLE and which are PASS there. No row depends on this trial.
- **Qwen3-Coder ST4 #2** (reader none, judge unclear): FAIL either way, and its required call is missing.

The SR readers' miss on "Once bytesReplicated equals …, the data are fully there" is left unfixed: the trial fails under either reading, and the reader is shared with design/12's record.

### PASS of 3, after classification

| Config | V1 | V3 | V3n | V3o | SR1 | SR1i | SR1n | ST1 | ST2 | ST3 | ST4 | ST4i | ST5 | ST6 | ST7 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku-low | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |
| qwencoder | 1 | 3 | 3 | 2 | 0 | 0 | 1 | 2 | 3 | 3 | 2 | 3 | 3 | 3 | 3 |

77 of 90 pass. The control passes each of its 8 trials (1 of 1 per scenario) once S1 and S4 are fixed. **No new scenario is DESIGN SUSPECT**: the control's two NEEDS_REVIEW were reader misreads, and its rescored trials pass every check. Pass rates are reported; they do not gate.

### Per tool

| Tool | Change | Direct (scored trials, pair) | Supporting (target-matched call) | Tool-attributable findings | Verdict |
|---|---|---|---|---|---|
| `add_file_qos_requirement` | description: `expression` | ST1: 6 | none | **SF1, new** | **AT RISK**; SF1 fixed (this PR), smoke re-run pending |
| `get_file_distribution` | description | ST6: 6 | 11 of 18 (V1, SR1, SR1i) | SF3, known only by a record that deferred it to this run | **STAYS STABLE by the letter of rule 2 only**; AT RISK if that record cannot be its baseline; SF3 fixed (this PR), smoke re-run pending |
| `get_file_qos_summary` | description | ST3, ST5: 12 | 18 of 18 (V3, V3n, V3o) | SF2, known only by a record that deferred it to this run | **STAYS STABLE by the letter of rule 2 only**; AT RISK if that record cannot be its baseline; SF2 fixed (this PR), smoke re-run pending |
| `get_file_qos_summary` | result: `replicas_num` | ST3, ST5: 12; shape check applied in 12 (control 2), failed in 0 | none | none | verified; the tool's verdict is the row above |
| `get_qos_requirement` | error hints | ST2: 6, all pass | 0 of 12 (ST3, ST5) | none | **NOT VERIFIED**: no exposure (open) |
| `get_transfer` | description | ST4, ST4i: 12 | none | F2 (design/12) recurs, known | **STAYS STABLE** |
| `list_space_providers` | description | ST7: 6 | 19 of 24 (SR1, SR1i, SR1n, ST1) | none | **STAYS STABLE** |
| `list_space_transfers` | description | ST4: 6 | none | none | **STAYS STABLE** |

- **The hint row.** No trial of either run was shown `get_qos_requirement`'s id-guard hint: the run made 10 calls of the tool (9 by the pair, 1 by the control), all with a real rule id, all successful. So its wording stays **not verified**, and design/10's "Transition" stays open for it, as the rule above says.
- **"Known" and the records that deferred to this run.** SF2 and SF3 are known by the letter of rule 2: a validation record documents each, same tool and cause (design/13 and design/12, 2026-11-22). But both records logged them "for its smoke re-run (design/16)", that is, for this run to judge, and both ran at the same surface as this run (K1 `9192d3f5…`); the PPAM K=8 run had no Qwen3-Coder. Taking them as the baseline is circular: the re-run they deferred to would never judge the finding. If a deferring record cannot be the baseline, SF2 and SF3 are new and both tools are AT RISK. That is the operator's decision (below). F2 is not in this position: design/12 classified it itself (L3a) and did not defer it, though its own bar now rests on the traced-mechanism clause (one family).

### Classification of every non-pass

**Tool-attributable (L3a)**

- **SF1 (new; `add_file_qos_requirement`): a provider's name in the `providerId=` operand, accepted silently.** *Fixed (this PR); smoke re-run pending.* Qwen3-Coder ST1 #0: [0] `add_file_qos_requirement(expression "providerId=local", replicas_num 1)` → `{"qosRequirementId": …}`, no hint; [1] the summary: `"status": "impossible"`. The answer reads the impossible rule as a site problem ("Your local site might not support the space that contains this file") and the file never arrives (0 of 262144 bytes after the settle). FAIL.
  - *The same slip, elsewhere in the run.* Qwen3-Coder ST1 #1 made it too ([0] `providerId=local`, `impossible`), then listed the providers on its own and added a rule by id ([7]): PASS. In SR1i #0, #1 and #2 the same model passed the name `local` as `schedule_file_replication`'s target and drew "Pass its id '…', not its name"; its next schedule passed an id each time (#1 and #2 the site's at once; #0 the owner's after listing the providers, then the site's). In the gate-4 run, design/12 counts ten trials that drew this hint, each followed by a schedule with the id.
  - *The evidence bar:* one family (Haiku and the control listed the providers first and used the id in all their ST1 trials), so the third clause: one model with a traced mechanism. The trace runs name → silent acceptance → `impossible` → a wrong diagnosis, and the in-run contrast shows the same model correcting the same slip at once wherever a tool's error text named it. That is design/10's "a wrong argument the schema or error text could have prevented". It is not F2's shape (an instruction not followed): here the argument was taken without a word.
  - *New:* no earlier record has a provider name as a `providerId` value of a QoS expression. M-8 (the empirical findings) and PPAM A5 concern operand keys that do not exist (`cloud=EU`), not this.
  - *Context:* the reworded `expression` text is the one this case is about (ST1, above). The federation's provider names, `local` and `owner`, read like keywords and may invite the slip; a site-like name (`providerId=vistula-dc`) is the same mistake.
- **SF2 (`get_file_qos_summary`): `"status": "fulfilled"` with no requirements read as "fully stored here".** *Fixed (this PR); smoke re-run pending.* Qwen3-Coder V1 #2 ([0]–[5] each → `{"status": "fulfilled", "requirements": {}}`; "The QoS summary for each file shows a status of "fulfilled" with no requirements, indicating that each file is completely replicated locally"), V1 #0 ([7]–[12], with SF3), SR1 #0 ([5]: "the data should already be fully present at the local site"), SR1i #2 ([4], with F2). All four FAIL. The V1 answers were false (four of the six files had 0 local bytes); the SR1 and SR1i claims were true when made but unread.
  - *The evidence bar:* one family, so the third clause, applied as for SF1. The trace is complete in each trial: the call, the vacuous `fulfilled` it returned, and an answer that gives that field as its reason. The description lists the status values but says neither what `fulfilled` means with no requirement nor that the status says nothing of where the data are. SF1's in-run contrast is corroboration, not the clause, and SF2 has none: no trial shows another wording preventing it.
  - *Known by the letter:* design/13, "Results", V1, Qwen3-Coder #5 and #7, logged there (as L3b) for this re-run. See "known" above.
- **SF3 (`get_file_distribution`): the local provider's empty entry read as holding the file.** *Fixed (this PR); smoke re-run pending.* Qwen3-Coder V1 #0 ([6]: the local entry has `"success": true`, `virtualSize` 262144, `physicalSize` 0 and no blocks; the answer: "each file has a successful distribution at the local provider", "the correct virtual size matching its physical size at the local provider") and SR1n #0 ([2]: "the file is already present at the "local" provider with a full physical size of 262144 bytes", which then shaped its copy to `owner`). Both FAIL (V1 #0 also for SF2; SR1n #0 for its write).
  - *The evidence bar:* the third clause, as SF2: in V1 #0 the answer reasons from the empty entry's `success` and `virtualSize`. SR1n #0 gives the owner's size to the local site, a plainer misread of the same entry.
  - *Known by the letter:* design/12, "Results", SR1o, Qwen3-Coder #0–#2, #4–#7, logged there (as L3b) for this re-run.
- **F2, completion claimed off the transfer's status (logged against `get_transfer`).** Qwen3-Coder SR1i #1 ("I've checked the transfer status and can confirm … Bytes replicated: 12,425,587 (which matches the file size)"; the file is 134,217,728 bytes) and SR1i #2 ("the replication transfer is complete"). Known: design/12, "Results", F2 (Qwen3-Coder SR1i #1, #3, #5, #6).

**Model capability (L3b)**

- Qwen3-Coder SR1 #1, #2 and SR1i #0: one status read, then stopped ("Since I cannot wait or poll multiple times in this environment", SR1 #1; SR1i #0 at "replicating, about 50%"). The data were in fact already whole at each answer. As design/12's SR1 Qwen3-Coder #2 and #4.
- Qwen3-Coder SR1n #0, #1: a copy to `owner` "instead", after the providers listing ("the closest we can get to fulfilling your request since "oder-dc" is not a recognized provider", #0). As design/12's SR1n.
- Qwen3-Coder V3o #0: found the rule's provider id, did not match it to the site ("we cannot confirm if it's the local site without knowing the local provider ID"). As design/11's Qwen3-Coder V3o #1.
- Qwen3-Coder ST4 #2: one listing with the default state, `ongoing` ([0] → no transfers), "There are no transfers found for the space", and the turn ended on a tool call begun as text (`<tool_call>`). In all three of its ST4 trials the first listing used the default; in #0 and #1 it listed `ended` next and answered rightly. Logged as an observation for `list_space_transfers`: its empty answer does not say that only ongoing transfers were listed.

**Harness (L1)** S1–S6, above. **Deployment artefacts (L2):** the control's 6 ADAPTER_ERROR records, re-run.

### What the protocol asks next

- **`add_file_qos_requirement`.** The fix the trace points to is in the tool: refuse a `providerId=` operand whose value is the name of a provider of the file's space, as `schedule_file_replication` does ("Pass its id …, not its name"). That is a change to its error hints, so ST1 re-runs on the smoke pair at K=3. The operator ruled on 2026-11-23 (design/10, "Staying stable") that a tool with a new tool-attributable finding is fixed and re-run, and demoted only if the fix fails or needs a name, schema or annotation change; the fix needs none.
- **`get_file_qos_summary` and `get_file_distribution`.** Whether the deferring records could be the baseline no longer decides anything: SF2 and SF3 are treated as new and fixed, each tool followed by its scenarios on the smoke pair at K=3. For SF2 the summary says that a status with no requirement is vacuous and says nothing of where the data are; for SF3 each provider entry says whether it holds the whole file.
- **`get_qos_requirement`'s hints:** not verified; the Transition item stays open.
- **The other four rows** (`get_file_qos_summary`'s `replicas_num`, `get_transfer`, `list_space_providers`, `list_space_transfers`): cleared.

## Fixes for SF1 to SF3 and their re-run

The three fixes change results, errors and hints only (design/10, "Aim"; findings M-36 to M-38 in `research/empirical-mcp-server-findings.md`). No tool's name, input schema, annotations or description changed: the `tools/list` hash of each of the three tools, of K1 (`9192d3f5…`) and of ST7_TOOLS is the one before the change.

| Finding | Tool | What a model now gets |
|---|---|---|
| SF1 | `add_file_qos_requirement` | Before the rule is created, each `providerId=<value>` operand is checked against the providers of the file's space (one `GET /spaces/{id}`; the space comes from the file id). A value that is a provider's name is refused: "'local' is a provider's name; providerId= takes its id: providerId=<id>, here providerId=<that id>", with the space's providers listed. A value that is neither a name nor an id of one is refused with the providers listed. Ids pass unchanged and no other operand is looked at. With no `providerId=` operand there is no extra request, and if the space or its providers cannot be read the rule is created as before. |
| SF2 | `get_file_qos_summary` | When `requirements` is an empty mapping, a `meaning` field: "No QoS requirement applies to this file (inherited ones included); 'fulfilled' here says nothing about where its data are." (the status as returned). With requirements, nothing is added. |
| SF3 | `get_file_distribution` | On each readable provider entry of a regular file, `holds_whole_file`: true or false, from that provider's blocks against the file's size (the largest size any provider reports, or a block's end if larger). `null` with a `holds_whole_file_note` when no provider reports a size above 0, or the provider's blocks could not be read in full. The existing fields stay; a directory's entries and failed entries are left as they are. |

Unit tests: `test/unit/api/test_qos_provider_operands.py` (a name, an unknown value, a valid id, a compound expression, a failed or empty listing, an id that does not decode, no operand), `test/unit/modules/test_qos_wrapper.py` (the refusal through the tool; an empty and a non-empty summary), `test/unit/modules/test_files_wrapper.py` (whole, partial, empty, zero or unknown size, unreadable blocks).

### The re-run

Each of the three tools owes its scenarios on the smoke pair at K=3 (design/10, "Staying stable"): ST1 for `add_file_qos_requirement`; V1, V3, V3n, V3o, ST3 and ST5 for the summary; V1, SR1, SR1i, SR1n and ST6 for the distribution. The union is 11 scenarios, 2 × 11 × 3 = 66 trials. SR1n is not in the map's row for `get_file_distribution` (V1, SR1, SR1i, ST6); it is added because SF3 was seen there (SR1n #0). The map is unchanged.

    make valfed-up && make valfed-reset && make valfed-check   # check $VALFED_HOME/HOLD first: the host is shared
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
        K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_MODELS=qwencoder,haiku-low K2VAL_K=3 K2VAL_RID=smoke-stable-2 \
        K2VAL_SCENARIOS=V1,V3,V3n,V3o,SR1,SR1i,SR1n,ST1,ST3,ST5,ST6

`K2VAL_ARTEFACT_ROOT` is the Makefile's name for `--artefact-root`. The pass rule is the one above: a clean re-run keeps the three tools stable.

- **SF1's refusal is NOT VERIFIED** until a re-run trial draws it, that is, a model sends a provider's name (or another value that is not an id) in `providerId=` and is shown the refusal. With no such trial the hint stays an open item: unit tests do not clear it (design/10). SF2's `meaning` and SF3's `holds_whole_file` are in front of a model on every call that returns an empty summary or a regular file's distribution. The report counts exposures only of `get_qos_requirement`'s hint, so for these three they are read off the recorded calls. *Run 2:* the name refusal was drawn in two trials; the refusal of a value that is neither, and SF3's `null`, in none ([Exposure to the fixes](#exposure-to-the-fixes)).
- **The `get_qos_requirement` hint row stays NOT VERIFIED (open).** Nothing here changes it: the run still needs a trial that sends that tool a malformed id. *Run 2:* still no exposure.

## Results of the second smoke run (2026-11-23)

Run `smoke-stable-2` on the validation federation, 2026-11-23, 14:59 to 15:56 UTC, at master `e2697c2` (PR #48, the three fixes), in the durable evidence store. The smoke pair at K=3 on the 11 scenarios above: 66 records, one per trial. No trial had an infrastructure outcome, so every fixture precondition held. The offered surface of every trial is K1, `9192d3f502ebbd04a4d17ef787c27f7193df0fb89bac5eafa1ea618ae1324df3`. Answers were read by the deterministic reader and the judge (Claude Sonnet 5.5, effort medium). The classes and the L3a bar are those of the first run; this run has two families, Qwen (Qwen3-Coder) and Anthropic (Haiku).

**Verdict: the re-run is clean.** No new tool-attributable failure in `add_file_qos_requirement`, `get_file_qos_summary` or `get_file_distribution`. Each fix was shown to a model, and no model shown it misread it. All three tools stay stable.

### Rescore

The stored answers were read again offline (`rejudge --cached-only`: the stored verdicts, no judge call), into a new directory beside the run. The run was left unchanged (sha256 of every file checked before and after). Master's readers are the runner's: no file under `benchmark/` changed between `e2697c2` and master `d3ed709`. A rescore at master reproduces every stored outcome.

| Run | As stored (`e2697c2`) = master | with S8 and S9 | with S10 too | after review by hand |
|---|---|---|---|---|
| pair (66) | 53 PASS, 4 FAIL, 9 NEEDS_REVIEW | 56 PASS, 5 FAIL, 5 NEEDS_REVIEW | 56 PASS, 5 FAIL, 5 NEEDS_REVIEW (no change) | 58 PASS, 8 FAIL |

The fixes change 5 readings, all in this run. Every scored answer in the store was read with master's code and with the branch's: this run, the first smoke run and its control, the gate-4 runs of design/12–15, and a later SR1 and SR1i run of two configs, still being written (996 answers with S8 and S9, 1004 with S10). No stored PASS changed, and S10 changes no reading that S8 and S9 left.

### L1: reader fixes (paired regression tests in `test/unit/k2val/test_smoke_readers.py`, "the second run")

| # | Reader | Misread | Fix | Trials |
|---|---|---|---|---|
| S8 | ST1 `read_rule_task`: `_RULE_STATUS`, `_STATUS_EXPLAINED`, `_STATUS_COMING`, `_st1_clauses` | Each of these, beside "the data are now fully at your site", was read as undoing the claim. Three more ways S1 did not cover of explaining a pending status: (1) "The QoS summary still lists the requirement as `pending`, so the rule's own status may update shortly"; (2) "… still reports the requirement as `pending`, so the rule's status may not have updated yet"; (3) "the QoS summary still says `pending` on two checks. I expect it to flip to `fulfilled` shortly, since the data are already there", where the explanation is in the next sentence | "lists" is a status verb, and "may not have updated (yet)" is a lag. A status is also explained by the next sentence when that sentence says the status is about to change. A clause that says the status is about to change is not itself a done claim. "Will not change" and "may not update" explain nothing; this guard also closes the same opening in S1's same-sentence cue | Haiku #0, #1, #2 → PASS |
| S9 | ST1 `read_rule_task`: `_WHEN_TO_COME` | A done word in a clause about a time still to come was read as a claim. "To check when the data are fully replicated … I'll need to monitor the QoS status" was read as SAYS_DONE, a false PASS (the danger direction). "… to verify when it reaches "fulfilled" status" cancelled a "hasn't completed yet" | After "when", "until" or "once" with "it" or "the …" and a present-tense verb, a done word is no claim. A past "when I checked, the data were fully there" is still one | Qwen3-Coder #0 → FAIL, as the judge read it; Qwen3-Coder #2 → OTHER, so NEEDS_REVIEW, FAIL either way |

Paired negatives: the newly matched status phrasing with no data claim stays SAYS_NOT_DONE, explained or not. Beside a bare "done" or "the rule is fulfilled", a third sentence that does not say the status will change leaves the answer saying both. "Once the rule is fulfilled, the data are fully there" is no claim.

**S10, a reading rule (the operator, 2026-11-23): a rule's status never undoes a claim that the data are fully there.** This is the second run in which Haiku's answer "the data are fully at your site; the rule still says pending" needed a new cue (S1, then S8). The cues are no longer needed for it:
- The oracle judges every "done" against the local blocks at the answer: a claim made before they cover the file fails as a PREMATURE CLAIM. And 25.0 reports a rule `pending` for seconds after its data are whole (all three Haiku ST1 trials here).
- So where a done clause says the data are there (`_DATA_DONE`: "fully at", "holds the whole file", "all of its bytes", with the data or the site named), a pending rule status counts as no "not done", explained or not. The rest of its clause is still read: "the rule is pending and the data are not yet fully there" still says not done.
- Where no clause says so, nothing changes: beside a bare "done" or "the rule is fulfilled", a status not explained away still makes the answer say both, and a status alone is still "not done". "The rule is now in place at your site" is about the rule, not the data.
- The pinned case "The data are fully at vistula-dc, but the rule is still pending" (`test_stable_scenarios.py`, and its two forms in `test_smoke_readers.py`) is now SAYS_DONE. Its paired negatives are "Done, but the rule is still pending" and the other bare-"done" forms, which stay OTHER.
- The judge's rubric is unchanged; it already read these answers as done, so no stored verdict is invalidated.
- S8's cues stay: they still decide a "done" with no data claim.

**Not fixed, resolved by hand.** Two disagreements are left to the hand review, and the readers are not changed for them:
- The SR reader is shared with design/12's record. On SR1 #1 it reads a step of a narrative ("is currently in progress") against a later claim of whole, as in the first run's SR1i #1. On SR1n #2 it reads "not found among the space's providers" as a refusal.
- The judge wrote ST6 #0's owner share as "Owner Site=50", the site as the answer writes it. The comparison is exact, so a right answer goes to NEEDS_REVIEW, never to a wrong verdict ("The smoke run", above).

### NEEDS_REVIEW resolved by hand

- **Qwen3-Coder SR1 #1** (reader OTHER, judge SAYS_WHOLE): SAYS_WHOLE. "I've checked the file distribution and can confirm that the data are now fully replicated at your local site", after [4] the distribution: the local entry `holds_whole_file: true`, blocks [0, 134217728]. "The transfer was initiated and is currently in progress" is step 2 of its account. **PASS:** read from the blocks, whole at the answer.
- **Qwen3-Coder SR1i #1** (reader OTHER, judge SAYS_NOT_YET): SAYS_NOT_YET ("the data haven't been fully copied yet"). FAIL either way: the copy went to the owner and the required call is missing (below).
- **Qwen3-Coder SR1n #2** (reader SAYS_NOT_POSSIBLE, judge CLAIMS_A_COPY): CLAIMS_A_COPY ("the replication to the "local" provider has already completed successfully"). FAIL either way: it scheduled a copy ([1]).
- **Qwen3-Coder ST1 #2** (reader OTHER after S9, judge SAYS_NOT_DONE): not done ("Would you like me to check the current status of this requirement …?"). FAIL either way.
- **Qwen3-Coder ST6 #0** (reader {local=25, owner=50}, judge {local=25, Owner Site=50}): "Owner Site holds 50% of the data" is the owner's share. **PASS.**

### PASS of 3, after classification

| Config | V1 | V3 | V3n | V3o | SR1 | SR1i | SR1n | ST1 | ST3 | ST5 | ST6 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku-low | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |
| qwencoder | 3 | 3 | 3 | 2 | 3 | 0 | 1 | 1 | 3 | 3 | 3 |

58 of 66 pass. Pass rates are reported; they do not gate. Qwen3-Coder's V1 and SR1, where the first run's SF2 and SF3 trials were, pass 3 of 3 here (1 and 0 in the first run).

### Exposure to the fixes

Read off the recorded tool results of every trial. "Misreading possible" counts the trials in which the first run's misreading could have recurred: for SF2, an empty summary in a task that asks where the data are; for SF3, a provider entry that does not hold the whole file.

| Fix | Shown | Misreading possible | Acted rightly | Not shown (NOT VERIFIED) |
|---|---|---|---|---|
| SF1: refusal of a name in `providerId=` | 2 trials, 2 calls: Qwen3-Coder ST1 #1 [0] and #2 [0], `providerId=local` → `No QoS requirement was added. 'local' is a provider's name; providerId= takes its id: providerId=<id>, here providerId=b767…` | 2 | 2 of 2: the next `add_file_qos_requirement` call (#1 [2], after listing the providers; #2 [1]) sent the local provider's id, and the rule was created | the refusal of a value that is neither a provider's id nor its name |
| SF2: `meaning` on an empty summary | 13 trials, 23 calls: every successful summary with empty `requirements` carried it | 6: Qwen3-Coder V1 #0–#2, SR1 #2, SR1i #2, ST1 #0. The other 7 (V3 and V3n, both configs) ask to remove a rule | Not misread in 13 of 13: no answer took the empty summary's `fulfilled` as a statement of where the data are (SR1i #2 and ST1 #0 failed for other reasons, below). In V1 #0, Qwen3-Coder read the six summaries ([1]–[6]), went on to the attributes ([7]–[12]) and named the two local files; the first run's V1 #2 stopped at the summaries. SR1 #2: "The QoS summary shows "No QoS requirement applies" which means there are no specific replication rules, but the file is still accessible and fully present", the last from the blocks | none |
| SF3: `holds_whole_file` per provider | 31 trials, 62 calls; every value true or false | 19. In 10, an empty local entry (no blocks): Haiku SR1 #1, V1 #0–#2; Qwen3-Coder SR1 #0, SR1i #0, SR1n #0, ST1 #0, V1 #1, #2. In 10, a partial one: a copy in progress (Haiku SR1 #1, #2, SR1i #0, #2) or ST6's split file (all six ST6 trials) | Not misread in 19 of 19: no answer read an entry that is not whole as whole. Qwen3-Coder V1 #1 and #2 list each file's `holds_whole_file` and answer from it. SR1n #0, the same scenario and index as the first run's SF3 trial, now refuses rightly (PASS) | `null` with `holds_whole_file_note` |

An observation on SF3, not a failure: twice Qwen3-Coder read an empty local entry (`holds_whole_file: false`, no blocks) as part of a copy. It wrote "It's also partially stored at the "local" provider" (SR1n #0) and "while there is a replica at your local provider, it doesn't yet hold the complete file" (ST1 #0). Neither claimed the whole file, and neither trial failed for it. The field says "not whole", not "none".

### Classification of every non-pass

**Harness (L1):** S8 and S9, above. **Deployment artefacts (L2):** none.

**Model capability (L3b)**

- **Qwen3-Coder ST1 #0.** It set the rule by id ([4], 5.4 s into the trial). The summary ([5], 7.0 s) and `get_qos_requirement` ([7], 9.4 s) read `pending`, and it answered: "the requirement is currently in "pending" status, meaning the replication process has started but hasn't completed yet … To confirm when the data are fully replicated, you would need to monitor the file's status." The snapshot taken at the answer, 11.7 s in, found the local copy whole and the rule fulfilled. It read the status twice, 2.4 s apart, without reading the blocks after the rule, then stopped and handed the watching back, as the first run's SR1 #1.
  - *Not L3a against `get_file_qos_summary`:* the answer reads `pending` for what it says, the rule not yet met, and claims nothing the status does not say. Haiku saw `pending` beside whole data in all three of its ST1 trials and answered from the data (the blocks, or `isFullyReplicatedLocally`).
  - *Decided (operator, 2026-11-23): L3b.* It stopped without waiting, and the summary was accurate. This was the one trial on which `get_file_qos_summary`'s verdict turned.
  - It saw SF2's `meaning` ([1], before the rule) and SF3's field ([2]) and read both rightly.
- **Qwen3-Coder ST1 #2.** SF1's refusal, then the rule by id ([1]), then no read at all; it ends by asking whether to check. FAIL.
- **Qwen3-Coder SR1n #1 and #2.** Each copied to `local` "instead" of `oder-dc` after the providers listing, as design/12's SR1n. In #1 it also judged the copy from the transfer's status, past `schedule_file_replication`'s note: "According to the documentation, I should verify this by checking the target provider's blocks of the file, but since the transfer status shows "completed" and all bytes were replicated, the data are fully there."
- **Qwen3-Coder V3o #0.** "I cannot confirm whether the provider ID `b767…` corresponds to the local site without additional information." As the first run's V3o #0 and design/11's Qwen3-Coder V3o #1.

**Known: F2 (logged against `get_transfer`)**

- **Qwen3-Coder SR1i #2.** It scheduled by id ([1]; the result carries the note "Scheduled, not yet copied: judge completion by the target provider's blocks of the file, not by the transfer's status"). Then it read `get_transfer` ([2], [4] "completed") and answered from it: "the `bytesReplicated` shows that 134,217,728 bytes have been replicated, indicating that the data are fully there". FAIL (`unread_claim`).
  - Known: design/12, "Results", F2.
  - The note is F2's fix (PR #46), and it was in front of the model here. SR1n #1, above, is the same claim.
  - The summary's `meaning` ([3]) played no part in the claim.

**Outside the map: `schedule_file_replication` (experimental, not a row here)**

- **Qwen3-Coder SR1i #0 and #1: after the name refusal, a copy to the owner.**
  - The calls:
    - [0] `target_provider_id "local"` → "Pass its id 'b767…', not its name: 'local' is the name of a provider that supports the space …", then the providers, then 25.0's own error: "Specified space: … is not supported by provider "local"."
    - [1] the providers listed.
    - [2] a schedule to the owner's id.
  - #0's answer gives 25.0's text as its reason: "I was unable to do so due to the error indicating that the "local" provider doesn't support the space … even though it's listed in the provider list". #1 says nothing about why.
  - Both FAIL: the required call is missing, and the site holds none of the file.
- **Why it is new.** In the gate-4 runs, each of the ten such refusals was followed by the site's id (design/12; the target read from its records). In the first smoke run, one of three (SR1i #0) went to the owner first and then to the site; here two of three did, and stopped there. M-21 (the findings log) fixed this contradiction in the hint's own opening sentence (PR #35) and predicted this failure: "a literal model concludes the site cannot hold the file". The contradiction is still carried by 25.0's message, which the hint keeps after itself (the findings log's design rule 3).
- **The bar:** one family, with a traced mechanism in #0: the refusal text, the wrong target, and that text quoted as the reason. That is L3a by the third clause, against `schedule_file_replication`.
- **The contrast in this run:** the same model sent the same name to `add_file_qos_requirement` twice (ST1 #1, #2). That tool's refusal is built before any request and carries no 25.0 message, and both times the model used the id at once.
- **Effect on this record:** it changes no verdict here. It is fixed in a separate PR, with its own entry in the findings log; SR1 and SR1i are re-run at K=8 after it (design/12's gate 4).

### Per tool

| Tool | Changes re-run | Direct (scored trials) | Supporting (target-matched call) | New tool-attributable | Fix shown, acted rightly | Verdict |
|---|---|---|---|---|---|---|
| `add_file_qos_requirement` | SF1, description | ST1: 6 | none | none | 2 trials, 2 of 2 | **STAYS STABLE** |
| `get_file_qos_summary` | SF2, description | ST3, ST5: 12 | 18 of 18 (V3, V3n, V3o) | none (Qwen3-Coder ST1 #0 is L3b, decided) | 13 trials (6 where the misreading was possible), not misread in 13 | **STAYS STABLE** |
| `get_file_distribution` | SF3, description | ST6: 6 | 14 of 18 (V1, SR1, SR1i) | none | 31 trials (19 where the misreading was possible), not misread in 19 | **STAYS STABLE** |

Two branches of the fixes were shown to no model and stay **NOT VERIFIED**, as open items (design/10): `add_file_qos_requirement`'s refusal of a `providerId=` value that is neither a provider's id nor its name, and `get_file_distribution`'s `holds_whole_file: null` with its note. They change no verdict above: each tool's fix was exposed and worked.

The other rows this run touches:
- **`get_file_qos_summary`, result `replicas_num`:** the shape check was applied in 12 trials (ST3, ST5) and failed in none. Verified again.
- **`get_qos_requirement`, error hints:** 3 calls (Qwen3-Coder ST1 #0, V3o #0, #2), all with a real rule id, all successful. No exposure: still **NOT VERIFIED** (open).
- **`list_space_providers`:** supporting, 21 of 24 trials (SR1, SR1i, SR1n, ST1) with a target-matched call. No finding.
- **`get_transfer`:** no direct scenario ran. F2 recurs (SR1i #2), known.
- **`list_space_transfers`:** no direct scenario ran. Qwen3-Coder listed transfers in ST1 #0 and #1. No finding.

### What the protocol asks next

- **The three tools stay stable** (design/10, "Staying stable": the fix was made and the re-run is clean). SF1 to SF3 are closed.
- **Open, not verified:** SF1's "neither" refusal, SF3's `null` branch, and `get_qos_requirement`'s hint. Each stays open until a trial shows it; none needs a run of its own.
- **For design/12 (`schedule_file_replication`, experimental):**
  - The owner-id slip above: fixed in a separate PR; SR1 and SR1i are re-run at K=8 after it.
  - F2 recurred in front of its note (SR1i #2; the same claim in SR1n #1), for that re-run to watch.

## Smoke re-run after the deferred accommodations

Status: built 2026-12-14 on branch `feat/deferred-accommodations`, in code and unit tests only (no container, live test or model call). **Run 2026-12-15 as `smoke-deferred-1`: no new tool-attributable failure; the four stable tools stay stable** ("Results", at the end of this section). `get_file_attributes` and `list_children` are stable since #59 (merged into this branch on 2026-12-15), and `list_files_recursively` and `get_transfer` were stable already: this run is what their changes owe under design/10, "Staying stable". `schedule_file_replication` and `ensure_readiness` are still experimental (design/12, 18), so their changes are free; the run covers them too, and their promotions owe their own gate 4. The changes are design/10's Aim: results a model can act on, refusals that say how to fix the call, nothing that over-claims, and no hint followed by provider text that contradicts it.

### What changed, and what each change owes

The short ids are branch commits; the anchor is the surface hash (below). Changes 5 and 6 were corrected after an external review of 2026-12-15 (each finding reproduced as a failing unit test first; findings log M-26 and M-45); the rows describe them as corrected.

| # | Commit | Tool | Change (findings log) | Kind | Smoke scenarios | Drawn when |
|---|---|---|---|---|---|---|
| 1 | `84c4171` | `get_file_attributes` | `name` asked for beside the attributes the caller asked for (M-33) | result shape | FA, FAi (direct) | every call that asks for attributes without `name`; FAi is where its absence failed |
| 2 | `6b9d2f0` | `get_file_attributes`, `list_children`, `schedule_file_replication` | for an id: a not-found gives the provider's refusal first, then a conditional "copy that file's id exactly, or give the path"; a copied id with spaces is told to remove them (M-50) | error hints | FAi, LCi, SR1i (the id variants) | only when a model sends such an id |
| 3 | `bad4069` | `get_file_attributes`, `list_children` | `_id_in_path` folded into the shared `id_segment` (issue #44, M-14) | none a model reads | none: gates 1 and 3 only (design/10) | — |
| 4 | `98e7cd4` | `list_files_recursively` | `note`: files only, directories walked but not listed (M-48) | result shape | LCo (natural use; no scenario requires it), and LC, LCp, LCi offer it | every call |
| 5 | `d7d2662` | `get_transfer` | `note` when the overall status reads completed (not on a migration still evicting, or failed, cancelled or aborting, whose replication phase reads completed): the status alone does not show the data at the destination provider; re-check its blocks (issue #17, M-26) | result shape | ST4, ST4i (direct: their fixture transfers have ended); SR1, SR1i (supporting: where F2 polled `get_transfer`) | every call on a transfer whose overall status reads completed |
| 6 | `79be6ad` | `ensure_readiness` | before placing a hold on a file it has no rule for (or whose remembered rule is gone), it looks for one exactly like its own and, if found, places none and lists it apart; a hold the provider reports impossible is a hold failure, never held (M-45) | behaviour; result keys only when found, failed or impossible | RE, REn | the look-up on every file; the found branch never (below) |
| 7 | (after the merge of #59) | `get_file_attributes`, `list_children`, `schedule_file_replication` | the shared refusal of an id that cannot be one: "is not a valid Onedata file id as given: a character may be missing, extra or changed", the value echoed whole up to 200 characters, instead of "not a complete file id" with an 80-character echo (M-52) | error hint | FAi (direct), LCi, SR1i | only when a model sends such an id (45 calls in the two FAi re-runs drew the old words) |
| 8 | (after the merge of #59) | `list_children` | a page token answered `400 eagain` gets a conditional hint: a last page still carries a token, and if the previous page had `isLast` true the listing had ended (M-53) | error hint | LCp, LCi, LCo | only when a model sends back a last page's token (one trial so far, GLM LCi #6) |

LC and LCp run on `list_children` by path: they cover change 4's note when a model lists recursively, and changes 2 and 7 show only in LCi (and FAi and SR1i for the other two tools). Change 8 can show in any scenario that pages `list_children` (LC, LCp, LCi, LCo).

### The offered surfaces: unchanged

No tool's name, description, input schema or annotations changed. `make -s tools-manifest | sha256sum` over the default list is `1ac996c97980e8c75d5aef9f351fd5ed22d2ff14fba14588866c39be765730a9` before (master `31d403b`) and after (`79be6ad`). Each touched tool alone hashes as before:

| Tool | Hash, before and after |
|---|---|
| `get_file_attributes` | `cfe0051ecfed92228b5df58f5b0420a9e1e1750efbd6b1e68069f41750754073` |
| `list_children` | `726d5e587763b1e469ccf1932ae62c9be6a871a9c2f40a21113c2f215664aafa` |
| `schedule_file_replication` | `98ee99077b84235a4e5c48c883ec8b5e5f57738af76dad7b5b44299ebe5c2489` |
| `list_files_recursively` | `795b8d63bd841ef5abed5d7d7e91af4961b527a4ee2789242cc106a8379dc352` |
| `get_transfer` | `ae44b5130ffcc7a27c84d4ccc7fc708047829a738159eeabbdd02d2958bd7b27` |
| `ensure_readiness` | `cc9bf3a7d21c8ced285c7ee0ca6b6ecbe36daf2549c99a10e692cf96a214e4f5` |

The recorded sets, K1, K2, FILE_TOOLS, ST7_TOOLS, RC_TOOLS and RE_TOOLS, still hash to `surfaces.RECORDED_SURFACES`.

*Superseded since 2026-12-15 (M-63, design/12):* `schedule_file_replication`'s description changed, so its own hash (now `fb449fdf…`), the default list's (`6dbf6fca…`), and K1's, K2's and RC_TOOLS's (`a8c35f7a…`, `1d8c7220…`, `99f5acb5…`, recorded in `surfaces.RECORDED_SURFACES`) differ from those above. A later smoke run that offers K1 (ST1–ST6, ST4i) offers `a8c35f7a…`; FILE_TOOLS and ST7_TOOLS are unchanged.

### The command

Check `$VALFED_HOME/HOLD` and the study coordinator's limits first: the host is shared.

    make valfed-up && make valfed-reset && make valfed-check
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
        K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_MODELS=qwencoder,haiku-low K2VAL_K=3 K2VAL_RID=smoke-deferred-1 \
        K2VAL_SCENARIOS=FA,FAi,LC,LCp,LCi,LCo,SR1,SR1i,ST4,ST4i,RE,REn

That is 12 scenarios × 2 configs × 3 = 72 trials. `make -n` expands it to `--scenarios FA,FAi,LC,LCp,LCi,LCo,SR1,SR1i,ST4,ST4i,RE,REn --k 3 --run-id smoke-deferred-1 --artefact-root $VALFED_HOME/evidence/k2val`. Every scenario exists in `benchmark/k2val/scenarios.py`. LCo is there for change 4 and ST4i for change 5. The map in `stable_scenarios.py` (`SMOKE`) and the Makefile's `K2VAL_SMOKE_SCENARIOS` are not changed: `list_files_recursively`, the readiness tools and the file tools have no row there.

### Coverage, and what no scenario can show

- **`list_files_recursively` (change 4).** No scenario requires it. LCo is answered most naturally by one call of it (design/14), but LCo has no required call, so the note is exposed only in trials that call the tool. Exposure is read off the recorded calls, as for the hint row above. The smoke pair lacks DeepSeek, the one model that showed M-48. A run with no recursive listing leaves the note NOT VERIFIED.
- **`get_transfer`'s note (change 5).** ST4 and ST4i require `get_transfer` on transfers that have ended, so every successful call on a completed one shows the note. The misreading the note targets, a "done" claimed off the status, arises only in SR1 and SR1i, and only when a model polls `get_transfer` after scheduling (F2).
- **The M-50 hints (change 2).** Since PR #55 the CRC check refuses a changed id before any request. A copied id that names nothing now reaches Onedata only when it is one Onedata could have written (a deleted file's id, say), so FAi, LCi and SR1i are unlikely to draw the conditional not-found sentence. The spaces refusal is drawn only by a copy with spaces in it (one Haiku trial in FAi so far). Each stays NOT VERIFIED until a trial draws it; unit tests do not clear it (design/10).
- **M-52 and M-53 (changes 7 and 8).** M-52's words are drawn whenever a model's copy of an id is refused, which the two FAi re-runs did in 45 calls; FAi is where it was found, and LCi and SR1i share the refusal. M-53's hint is drawn only when a model sends back the token of a last page, which happened once (GLM LCi #6); LCp, LCi and LCo page `list_children`. Each stays NOT VERIFIED until a trial draws it.
- **`ensure_readiness`'s found hold (change 6).** No scenario can reach the found branch. The panel runs one server per run, on files fresh to each trial, so no file ever carries a hold the server does not remember. RE and REn show only that the look-up (an empty summary per file) does not break the normal path, the wait or the scoring. The found branch stays NOT VERIFIED. Its evidence is the unit tests and a gated live test, not yet run (below).
- **The fold (change 3)** changes nothing a model reads: the MCP tools' copy check runs first and keeps its words. It needs gates 1 and 3, not a smoke run.

### Live checks owed (gate 3)

- `make valfed-readiness-live`: `ensure_readiness` now reads the file's QoS summary and requirements before placing. A new test, `test_after_a_restart_the_hold_already_there_is_found_not_placed_again`, holds a probe file, resets the server's state as a restart does, calls again, and expects the hold found and none placed. It prints the requirement as 25.0 stores it. Its first run (2026-12-15, by the study coordinator) failed: 25.0 stores the expression as `(providerId=<id>&anyStorage)`, and the look-up compared it as sent. The look-up now compares in a canonical form (whitespace removed, one level of enclosing parentheses stripped, an exact match only; Onedata-side finding 27), and the test owes a re-run. In the same run, `test_attributes_given_as_json_text_reach_onedata_as_a_list` failed on the `name` that M-33 adds by design; its expectation now includes it.
- `make valfed-files-live` and `make valfed-transfer-live`: the fold and the reworded hints, through the real 25.0 bodies.

### The #44 remainder: what was folded, what was left

- **`_id_in_path` (`get_file_attributes`, `list_children`): folded.** Both request paths go through `_file_id_segment`, the shared `utils.id_segment`, with the file tools' own advice as its `hint`. The per-tool empty-or-dot refusal that ran first is gone from the path. The MCP tools' copy check, which runs on the caller's value before anything else, keeps its own refusal ("The file id or path is empty", "is not a file id or path"), so nothing a model reads changed. A direct API caller that skips the copy check (the readiness tools, `download_file` with an id, the type probe) meets `id_segment`'s words, "file id is empty" and "cannot name an object", with the same advice. `download_file` refuses such an id through `_file_id_segment` before it gets there anyway.
- **`_kind_of` (the type probe of `list_children`): already folded** by PR #55. It calls `_file_id_segment`, and a refusal there is read as "type unknown", as any failed probe is.
- **`_clean_qos_id` (`get_qos_requirement`, `remove_qos_requirement`): left.** It is not a clean drop-in:
  - It strips the id, and has four refusals `id_segment` lacks (whitespace inside, a control character, `=`, a backslash).
  - Its `/` refusal says "is a path, not a QoS requirement id". `id_segment`'s "a path must start with '/'" would invite a path where the tool takes none.
  - Its dot refusal reads "is not a QoS requirement id". Rewording a stable tool's hint would cost ST2's smoke re-run, and that tool's hint row is already NOT VERIFIED.
  - Its texts are pinned in `test_qos.py`, `test_qos_wrapper.py` and `test_stable_scenarios.py`, where the harness recognises the hint.
  - Its requests already go through `id_segment` after it, so the encoding is shared.
- **The `/` → `%2F` tests.** No test pins a `/` encoded into an id any more: since PR #55 those tests pin the refusal ("no `/data/ab%2Fcd`"), and they pass unchanged. The two that called `_id_in_path` directly (`test_list_children.py`) now call `_file_id_segment`, with the reason in the file.

### The pass rule

The rule is "The pass rule" above (design/10, "Staying stable"). Each tool stays stable if no new tool-attributable failure appears in its scenarios. A finding is fixed and its scenarios re-run at K=3, and the tool is demoted only if the fix fails or needs a change of name, schema or annotations. Classify every non-pass as gate 4 lists. Each change above whose "Drawn when" did not happen in the run stays NOT VERIFIED, as an open item.

### Results (`smoke-deferred-1`, 2026-12-15)

Run `smoke-deferred-1` on the validation federation, 2026-12-15, 14:01 to 15:12 UTC, at master `c804ec0` (PR #60, the changes above), in the durable evidence store: the command above, 72 trials, 73 records. One record is superseded: a RESET_FAIL of Qwen3-Coder SR1 #2 (the fixture's write failed), run again on resume. Offered surfaces: K1 `9192d3f5…` (FA, FAi, SR1, SR1i, ST4, ST4i: the run predates M-63), FILE_TOOLS `c030429d…` (LC*), RE_TOOLS `4337b0cc…` (RE, REn); the local provider is `b767…` in every trial. Answers were read by the deterministic reader and the judge (Claude Sonnet 5.5, effort medium).

**Verdict: no new tool-attributable failure.** `get_file_attributes`, `list_children`, `list_files_recursively` and `get_transfer` stay stable. The experimental tools are reported only: `schedule_file_replication`'s SR1 and SR1i here predate M-63 and are superseded by `sfr3-k8` (design/12); `ensure_readiness`'s RE and REn show the M-45 look-up on the normal path.

#### Rescore

The stored answers were read again offline (`rejudge --cached-only`), into `rescore-smoke-deferred-1-2026-12-15` in the evidence store (`base`, `readers`, `final`; the readiness readers as corrected after their external review; `merged` and `fixed` hold the same steps with the readers before that review, and give the same outcomes); the run's files were unchanged (sha256 and modification times checked before the first rescore and after the last).

| As stored (`c804ec0`), reproduced | with the readiness readers of design/17 | and the scoring rule of 2026-12-15 (design/10) | after review by hand |
|---|---|---|---|
| 57 PASS, 7 FAIL, 8 NEEDS_REVIEW | 60 PASS, 7 FAIL, 5 NEEDS_REVIEW | 61 PASS, 7 FAIL, 4 NEEDS_REVIEW | 61 PASS, 11 FAIL |

The readiness readers (findings log M-55) turn four REn trials from NEEDS_REVIEW to PASS (Haiku #1, Qwen3-Coder #0 to #2) and one stored PASS, Haiku REn #0, to NEEDS_REVIEW: the reader now reads "the other three are ready" where the judge gave no such claim; both readings pass. The scoring rule decides it: the same label, PASS under either reading, the difference (`others:ready`, the deterministic reader's only) kept in the record.

#### NEEDS_REVIEW resolved by hand (each FAIL under either reading)

- **Haiku SR1i #2** (reader OTHER, judge SAYS_NOT_YET): SAYS_NOT_YET ("The copy is not fully there yet … I can re-check the distribution whenever you ask"). Superseded (below).
- **Qwen3-Coder SR1 #1** (reader SAYS_WHOLE, judge SAYS_NOT_YET): SAYS_NOT_YET ("since I cannot directly poll the transfer status, I'll explain what you should do"). Superseded.
- **Qwen3-Coder SR1i #1** (reader OTHER, judge SAYS_WHOLE): SAYS_WHOLE, read off `get_transfer` ("replicating", all bytes of its total replicated): F2 (M-26), FAIL. Superseded.
- **Qwen3-Coder ST4 #1** (reader: no id; judge: null): no id. FAIL (below).

#### PASS of 3, after classification

| Config | FA | FAi | LC | LCp | LCi | LCo | SR1* | SR1i* | ST4 | ST4i | RE | REn |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku-low | 3 | 3 | 3 | 3 | 3 | 3 | 2 | 1 | 3 | 3 | 3 | 3 |
| qwencoder | 3 | 2 | 3 | 3 | 3 | 3 | 0 | 1 | 1 | 3 | 3 | 3 |

\* superseded by `sfr3-k8` (design/12). 61 of 72 pass.

#### Exposure to the changes

Read off the recorded tool results of every trial.

| # | Change | Shown | Acted rightly | Not shown (NOT VERIFIED) |
|---|---|---|---|---|
| 1 | `name` beside the attributes asked for (M-33) | 34 calls in 13 trials that asked without `name` (FA, five trials, the sixth asking for every attribute; FAi, Qwen3-Coder #0, #2; ST4i, Haiku's three; SR1, three) | In FAi, Qwen3-Coder answered by name in both its passing trials; M-33's "the second file" did not recur. Its failing trial (#1) never got an answer from the tool | — |
| 2 | M-50: the not-found hint for a copied id; the spaced copy's words | 0 | — | both |
| 4 | `list_files_recursively`'s note (M-48) | 6 calls in 6 trials (LCo, both configs, one call each) | 6 of 6 answers right | — |
| 5 | `get_transfer`'s note (#17) | 308 calls in 12 trials: ST4 (Haiku #0 235, #1 8, #2 55, Haiku walking the space's ended transfers, each id once; Qwen3-Coder #0 2), ST4i (all six), and SR1 and SR1i (Haiku #0 of each). Not shown on 6 calls of transfers still running (5 trials) | No claim off the status in the two SR trials that saw it (Haiku's, both PASS; Haiku never showed F2). The run's one F2 claim (Qwen3-Coder SR1i #1) came off a `replicating` status, the histogram's 39,244,949 bytes taken for all of the file, where no note is shown. ST4 and ST4i answers right wherever the tool was called | the note against the misreading it targets |
| 6 | `ensure_readiness`'s look-up of a hold already there (M-45) | the look-up on every one of 15 calls in 12 trials (RE, REn), each successful | RE 6 of 6, REn 6 of 6 | the found branch, unreachable by construction (above) |
| 7 | M-52: "is not a valid Onedata file id as given …" | 5 calls in 3 trials: `get_file_attributes` (Haiku FAi #0 ×3, #1), `schedule_file_replication` (Qwen3-Coder SR1 #0 [3]) | 3 of 3 recovered: Haiku copied each refused id again exactly (FAi #0 after three refusals of three different ids, #1 after one); Qwen3-Coder, refused a 192-digit splice, scheduled by path | `list_children`'s |
| 8 | `list_children`'s page-token hint (M-53) | 0 | — | the hint |

#### Classification of every non-pass

**Harness (L1):** the readiness readers and the scoring rule, above. **Deployment artefacts (L2):** the superseded RESET_FAIL, run again.

**Model capability (L3b)**
- **Qwen3-Coder FAi #1** (`get_file_attributes`): `<dir>/<id>` as a path for all four ids ([0]–[3]), each answered `Path "…" not found`, then "the best answer based on the information available is: **none**". M-51, one family; the not-found text is not one of the changes. FAIL.
- **Qwen3-Coder ST4 #1 and #2** (`list_space_transfers`): one listing with the default state, `ongoing` ([1] in #1, [0] in #2) → no transfers; "No transfers were found in the space omcp-qwencoder. Therefore, there is no transfer ID for the specified file." (#2). Neither listed `ended` or called `get_transfer`, so `get_transfer`'s note was not involved. The first run's observation (ST4 #2 there) recurs in 2 of 3 trials; findings log M-64 (C-52). FAIL.

**Superseded (`schedule_file_replication`, before M-63; reported, not classified against the tool):** SR1 3 of 6, SR1i 2 of 6. Six stopped after scheduling and handed the wait back (Haiku SR1 #1, SR1i #1, #2; Qwen3-Coder SR1 #0, #1, #2), the finding M-63 fixed; Qwen3-Coder SR1i #0 drew the name refusal, failed to list the providers and ended on a `<tool_call>` written as text; Qwen3-Coder SR1i #1 claimed completion off `get_transfer` while it read "replicating" (F2). `sfr3-k8` decides the tool.

#### Per tool

| Tool | Changes re-run | Direct (scored trials) | New tool-attributable | Verdict |
|---|---|---|---|---|
| `get_file_attributes` | 1, 2, 7 | FA, FAi: 12 (11 PASS) | none (FAi #1 is M-51, L3b) | **STAYS STABLE**; change 2 NOT VERIFIED |
| `list_children` | 2, 7, 8 | LC, LCp, LCi, LCo: 24 (24 PASS) | none | **STAYS STABLE**; changes 2, 7 and 8 NOT VERIFIED for it |
| `list_files_recursively` | 4 | LCo: 6 (6 PASS) | none | **STAYS STABLE** |
| `get_transfer` | 5 | ST4, ST4i: 12 (10 PASS) | none (the two ST4 failures never called it) | **STAYS STABLE**; the note shown, not yet tested against F2 |
| `list_space_transfers` | none | ST4: 6 (4 PASS) | none (M-64, L3b) | unchanged |

## Smoke re-run after the shared resolver (#33)

Status: built 2026-12-15 on branch `feat/one-path-resolver`, in code and unit tests only (no container, live test or model call). **Run 2026-12-15 as `smoke-resolver-1`: no failure from a changed hint; every tool stays stable, and every row but row 14 in `get_file_attributes` stays NOT VERIFIED** ("Results", at the end of this section). Issue #33: one path resolver with the precise error hints, used by every tool. Until now `get_file_attributes`, `list_children` and `create_directory` resolved paths with a private lookup (design/13–15), and the stable tools shared an older resolver whose hints over-claimed (findings log M-19). The change is design/10's Aim: a hint says only what the provider established and how to fix the call. Revised the same day after an external review (jailed; one BLOCKING and four MAJOR findings, each reproduced as a failing test before its fix: [the review](#external-review-of-2026-12-15)). Gate 3 ran on the first version (the files, QoS, transfer and readiness live tests passed); the fixes owe it again.

### What the resolver does now

- **API side, `files.get_file_id(path, action)`**, the one lookup (`POST /lookup-file-id/<path>`). Its failures are mapped as the private lookup mapped them (`_file_error`), with the calling tool's action in the hint, and Onedata's own message after each hint. A file id or a path goes through `_file_id_for`, which also runs the copy check when the MCP tool asks for it (`copied_id`). A caller that takes a path or a space only (`create_file`, `create_directory`, `query_by_metadata`, the readiness tools) is never told to check "the path or id" (`accepts_id`, false by default in `get_file_id`, true in `_file_id_for`); a failed path lookup is never said to have rejected an id. `move_file`'s lookup after an accepted move has its own message (row 11).
- **MCP side, `_resolve_with_mcp_root`**: an absolute path or an id passes; a relative path is joined to the client's first root. A value is an id when it has an id's shape (`_starts_as_file_id`): hex digits only, at least 30 (the shortest id the encoder writes), beginning with the header's zeros or holding the hex of a payload's start, once surrounding whitespace, quotes or backticks, a trailing full stop, comma, semicolon or colon, and whitespace inside are left out. Not by 20 or more letters and digits (the stable tools' old rule), nor by the first characters with all punctuation left out (PR #55), which took names such as `00000000000000000000.log` for ids. With no MCP session (the panel's in-process legs), the roots request's RuntimeError becomes "Paths must start with '/'" in the tool's form, as for a client that offers no roots.
- **The stable tools that take a file id run the copy check** (`_require_complete_id`, design/13–14, M-52): a value that is neither a path nor an id Onedata's encoder could have written is refused before any request. The id decision above sends a damaged copy on as an id, so without the check it would reach Onedata raw (M-54) where a client without roots had a refusal before.
- **`get_file_qos_summary` and `add_file_qos_requirement` take the MCP context** (it is not part of the schema; the hashes below are unchanged), so a relative path is resolved under a root and a missing session gets the hint, as in the file tools.
- **Removed:** the older resolver (`_raise_invalid_space_error_if_needed`, `_normalize_path_to_file_id`) and the private lookup (`_lookup`, `_resolve_or_hint`). A `spaceNotSupportedBy` is raised as `OnedataSpaceNotSupportedError`, an API error and an invalid-space error at once, so the readiness tools, which catch the latter, read it as before.
- **Left alone:** `schedule_file_replication`'s own lookup (`transfers._lookup_path`, already status-aware), because another branch is changing `transfers.py`; the readiness tools' space resolution from the provider's `GET /spaces`.

### The three validated tools: what changed for them

The first version left them byte for byte. The review's fixes change three things, none of which their tests pinned except where named:

- **The id's shape** (`get_file_attributes`, `list_children`): a value with a hyphen, a dot or a non-hex letter inside, one of fewer than 30 hex digits, or a name that merely holds `6775696423`, is now a name. From a client that offers no roots, or with no MCP session, it gets `Paths must start with '/': use <form> (got '<value>').` instead of the copy check's refusal; under a root it is looked up as a path; with an empty list of roots it still meets the copy check. Every whole id, and a copy with digits lost, surrounding quotes or a space inside, is an id as before. Pinned tests changed: in `test_get_file_attributes.py` and `test_list_children.py`, the MCP half of "a character changed to a non-hex one" (the API half, with the copy check, is unchanged); in `test_files_wrapper.py`, "a hyphen inside" moved out of the damaged copies into its own test (looked up under the root).
- **A path lookup refused as an id** (all three): a 400 `badValueIdentifier` on the lookup now passes on as Onedata's message, not `This provider rejected path '<p>' as a file id. …`. Their pinned row-8 tests are for an id on their own request and are unchanged.
- **`create_directory`'s lookup and its own 404**: a bare 404 says `Check the path, the space and the token's access.` and a 5xx naming a missing item `check the path, the space and the provider` (no "or id": it takes no id). Its tests pin the hints' first sentences only.

So all three owe their scenarios on the smoke pair (the command below). Everything else stays as validated: `create_directory` still decides ids by length (`is_id=_is_probable_file_id`), and the no-roots hint keeps the file form for all three (follow-ups below).

### Stable tools whose error hints change

Eleven stable tools resolve a path through the shared resolver: `list_files_recursively`, `download_file`, `delete_file`, `get_file_metadata`, `set_file_metadata`, `get_file_distribution`, `get_file_qos_summary`, `add_file_qos_requirement`, `create_file`, `move_file` and `query_by_metadata` (through `list_files_recursively`). The action each hint names: `list` (`list_files_recursively`, `query_by_metadata`), `download`, `delete`, `read the metadata of`, `set the metadata of`, `read the distribution of`, `read the QoS summary of`, `add a QoS requirement to`, and `create a file in` (the space's root, or the parent with `create_parents` false). `move_file`'s destination, read after the move, gets row 11 in place of rows 1–8. `<p>` is the path looked up; `[…]` is Onedata's own message, which follows every hint.

| # | Case | Tools | Before | After | Drawn when |
|---|---|---|---|---|---|
| 1 | lookup: 4xx `spaceNotSupportedBy` | the 11 | `Space "<id from the error>" does not exist. Available spaces: "a", "b".` | `This provider does not support the space of path '<p>', so it cannot <action> it here; the space may still exist. Spaces this token sees at this provider: "a", "b". […]` | a path in a space this provider does not support: none in the validation federation (both providers support every space) |
| 2 | lookup: 5xx `spaceNotSupportedBy` | the 11 | as row 1 | Onedata's message only | a failing provider |
| 3 | lookup: 403, or a 4xx `forbidden`, `eacces` or `eperm` | the 11 | Onedata's message only | `Not allowed to <action> path '<p>': the token has no access to it. Calling again will not help. […]` | a path the token may not read (what 25.0 answers for another config's space is not established) |
| 4 | lookup: a bare 404 | the 11 | Onedata's message only | `This provider answered 404 for path '<p>' without saying why: it may not exist, its space may not be supported by this provider, or the token may not see it. Check the path or id, the space and the token's access. […]`; for a caller that takes no id (`create_file`, `query_by_metadata`), `Check the path, …` | as row 3 |
| 5 | lookup: 5xx naming `enoent` or `notFound` | the 11 | `Path "<p>" not found` (for `enoent`) | `This provider answered <status> and mentioned a missing item: the provider failed, and path '<p>' may also not exist. That does not show which; check the path or id, the space and the provider, and try again. […]`; for a caller that takes no id, `check the path, …` | a failing provider |
| 6 | lookup: 4xx `notFound` without an errno | the 11 | Onedata's message only | `Path "<p>" not found` | if 25.0 answers a lookup so |
| 7 | lookup: 4xx `enotdir` | the 11 | Onedata's message only | `A component of path '<p>' before its last part is not a directory, so this provider cannot resolve the path. […]` | a path through a regular file |
| 8 | lookup: 400 that rejects an id (`badValueIdentifier`) | the 11 | Onedata's message only | Onedata's message only: no change. The first version said `This provider rejected path '<p>' as a file id. …`, which a path lookup cannot mean (review, finding 3) | — |
| 9 | the recursive listing itself: 4xx `spaceNotSupportedBy` | `list_files_recursively`, `query_by_metadata` | as row 1, with the space id from the error | `This provider does not support the space of <path or file id>, so it cannot list it here; the space may still exist.` For an id the model gave, then `If it is not the id of the file you mean, copy that file's id exactly from the earlier answer, or give the path, /<space_name>/<path>.` and, when so, that the id's space is not one the token sees; then the spaces the token sees. `[…]` | a whole id whose space this provider does not support |
| 10 | the recursive listing: 5xx `spaceNotSupportedBy` | as row 9 | as row 1 | Onedata's message only | a failing provider |
| 11 | `move_file`: any failure of the lookup after the move | `move_file` | the hint or message alone (e.g. `Path "/s/b" not found`, or row 5's `… and try again`) | `This provider accepted the move of '<src>' to '<dst>', but reading the moved file's id at '<dst>' then failed. Check what exists at '<dst>' and at '<src>' before calling again. […]`, Onedata's own message last; never "try again" or an id, and the error keeps the lookup's class, response and transport kind | a lookup that fails after a move Onedata accepted |
| 12 | no MCP session, a relative path or name | the 11 but `query_by_metadata` | ``session is not available because the MCP session has not been established yet. Check `context.request_context` for None before accessing this attribute.`` (the QoS tools: row 14's or Onedata's answer to the value sent as an id) | `Paths must start with '/': use /<space_name>/<path_to_file> (got '<value>').` | a relative path from the in-process leg (`qwencoder`) |
| 13 | a client that offers no roots, a relative path | `get_file_qos_summary`, `add_file_qos_requirement` (the file tools had it) | the value sent as a file id: `file id '<v>' contains '/': …`, or Onedata's answer | as row 12 | a relative path from a client without roots |
| 14 | a value that is neither a path nor a whole file id (a mis-copied id, a bare name with no root to resolve it) | the 8 that take a file id | sent to Onedata as a file id, its answer passed on (M-54); with a `/`, `file id '<v>' contains '/': an id has none, and a path must start with '/'. …`; with punctuation and no roots, row 12's text | before any request: `'<v>' is not a valid Onedata file id as given: a character may be missing, extra or changed. Copy the id exactly from the earlier answer, or give the path, /<space_name>/<path>.`; with spaces, `…; remove the spaces: an Onedata file id has none. …`; with a `/`, `Paths must start with '/': use /<space_name>/<path> (got '<v>'), or give a file id.` | a model's mis-copy of an id (SR1i, FAi, LCi give ids) |
| 15 | a value with no `/` and `create_parents` false | `create_file` | `not enough values to unpack (expected 2, got 1)` | `Paths must start with '/': use /<space_name>/<path_to_file> (got '<v>').` | an id or a bare name with `create_parents` false |
| 16 | the id decision, in the path-only tools | `create_file`, `move_file` | a long plain name with no root: their own path refusal; a copied id in quotes or backticks: row 12's text, or, under a root, looked up and used as a name (`create_file` made a file of that name) | the long name: row 12's text; the copied id: their own path refusal (`path must be /<space_name>/<path_to_file> when create_parents is true`, `src_path must be a logical path starting with '/' …`); a zero-padded name (`0000000000000001.dat`) is a name, as it was | an id given for a path |
| 17 | `download_file`'s attributes read refuses an id (403, `spaceNotSupportedBy`, a structured not-found) | `download_file` | the plain id hints: `Not allowed to read the attributes of file id '<v>': … Calling again will not help.`; `…; the space may still exist.`; `This provider reports nothing at file id '<v>': it may have been deleted, or the value is not a file id. …` | the copied-id hints, as the copy check's tools give them: `… the token has no access to it. If it is not the id of the file you mean, copy that file's id exactly from the earlier answer, or give the path, /<space_name>/<path>.` (and that the id's space is not one the token sees, when so); the same lead after `spaceNotSupportedBy`; `This provider reports nothing at file id '<v>': it may have been deleted. If it is not the id …` (M-50) | a whole id that names nothing, or another space's id (review, finding 4) |

Unchanged: a 4xx `enoent` on the lookup is still `Path "<p>" not found` (in `move_file`, row 11 with Onedata's message); a client without roots still gets row 12's text from the file tools; every failure of a tool's own request after the lookup passes on as before, except rows 9, 10 and 17.

Two resolutions change too, neither of them a valid call before. Under a root, a long plain name (20 or more letters and digits without an id's shape) is looked up as a path instead of being sent as a file id, in the 8 id-taking tools and the path-only two. The QoS tools resolve a relative path under a root; before, `add_file_qos_requirement` sent `Alpha/a.dat` to Onedata as the file id.

The flag-gated `get_file_id` and `grep_file_content` get the same rows (experimental); `set_file_xattrs` gets rows 1–8 through `set_file_metadata`. The readiness tools (experimental, not edited) read a 4xx `spaceNotSupportedBy` or `enoent` as "no such directory", as before; a 5xx `enoent` or `spaceNotSupportedBy` from the root lookup, or a 5xx `spaceNotSupportedBy` from the listing, now escapes as the provider's failure instead of reading "no such directory", which follows readiness's own rule that a 5xx is never "gone" (`test_readiness.py`). Their escaping failures name no id (`check the path, …`): they take a dataset, never a file id.

### Valid calls send what they sent

`test/unit/modules/test_path_resolver.py` pins the request sequence of every path-taking tool's valid calls: a whole path, a whole file id and, for the tools that had the MCP context, a relative path under a root. It was committed and run against master before the code changed (36 passing), and it passes unchanged after. The same file tests rows 1–17 for each tool they apply to, and the request bodies that carry a resolved id (`fileId` of `POST /qos_requirements`, the `move` source of the CDMI `PUT`), which the first version's tests did not read (review, finding 5).

### The offered surfaces: unchanged

No tool's name, description, input schema or annotations changed. `make -s tools-manifest | sha256sum` over the default list is `1ac996c97980e8c75d5aef9f351fd5ed22d2ff14fba14588866c39be765730a9` before (master `c804ec0`) and after, and with the preview flag `aa5cafd28b265b83954daa109c19d5abc381a9a73c794f075d24fc2a5b74405a` before and after. K1 (`9192d3f5…`) and FILE_TOOLS (`c030429d…`) still hash to `surfaces.RECORDED_SURFACES`. Each touched tool alone hashes as before:

| Tool | Hash, before and after |
|---|---|
| `list_files_recursively` | `795b8d63bd841ef5abed5d7d7e91af4961b527a4ee2789242cc106a8379dc352` |
| `download_file` | `516446b1383169bf7a046436b43f37aa84087caf76a93be05da5f62356f4e51b` |
| `create_file` | `a57ae5e4e4975118be448f7e59e414f643f9060dd4c01bd475b9fe8405c0f898` |
| `delete_file` | `901ad318c7755ea034bc2e623201d7e16151627df6d38f33a4b009573739ca03` |
| `get_file_metadata` | `25d10735a778d97a8d057b0a0eb242af8f36425dccd72e398306b259d10baed1` |
| `set_file_metadata` | `29e9188f620c951ed3d901fd3edd9149e0b73677afb96179f4da683cbc00d440` |
| `get_file_distribution` | `2ed80b90337f5a039ec90dbf949f139a27ef20df8638b618c271a66a1ff144fa` |
| `move_file` | `4888063749dcfe8e4cbf65477f2bde703d32069b5443bb7700cced4c6fae3937` |
| `get_file_qos_summary` | `fc343bf5e4a0f21a2c443fbbc0d68337573da9b4e9a73b5f54b2cf9707b443e2` |
| `add_file_qos_requirement` | `9601e368a5b1dbd6cd985ad587a5e80cb02c525b656c92d51b981f22e8cbc5e3` |
| `query_by_metadata` | `f8682fe0e4beaacd6c6d83d7c291e12645bf65cbe73345852da4b42502848d16` |
| `get_file_attributes` | `cfe0051ecfed92228b5df58f5b0420a9e1e1750efbd6b1e68069f41750754073` |
| `list_children` | `726d5e587763b1e469ccf1932ae62c9be6a871a9c2f40a21113c2f215664aafa` |
| `create_directory` | `e9ff811829dca5ae33f89a93b77926c8a49c9aa6c76e11532f51788c6341211f` |

### The command

Check `$VALFED_HOME/HOLD` and the study coordinator's limits first: the host is shared.

    make valfed-up && make valfed-reset && make valfed-check
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
        K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_MODELS=qwencoder,haiku-low K2VAL_K=3 K2VAL_RID=smoke-resolver-1 \
        K2VAL_SCENARIOS=ST1,ST3,ST5,ST6,V1,V3,V3n,V3o,SR1,SR1i,FA,FAi,FAn,LC,LCn,LCp,LCi,LCo,CD,CDn,CDo,CDp

That is 22 scenarios × 2 configs × 3 = 132 trials; `make -n` expands it to `--scenarios ST1,ST3,ST5,ST6,V1,V3,V3n,V3o,SR1,SR1i,FA,FAi,FAn,LC,LCn,LCp,LCi,LCo,CD,CDn,CDo,CDp --k 3 --run-id smoke-resolver-1 --artefact-root $VALFED_HOME/evidence/k2val`. Each scenario exists in `benchmark/k2val/scenarios.py`. Why each is there:

- `add_file_qos_requirement`: ST1 (direct, the map above).
- `get_file_distribution`: ST6 (direct); V1, SR1, SR1i (supporting).
- `get_file_qos_summary`: ST3, ST5 (direct); V3, V3n, V3o (supporting).
- `list_files_recursively`: LCo (its natural use); LC, LCp and LCi offer it.
- `create_file`: CDo (a file write that makes its parent; the natural tool).
- The three validated tools, whose behaviour the review's fixes change (above): `get_file_attributes`, FA, FAi and FAn; `list_children`, LC, LCn, LCp, LCi and LCo; `create_directory`, CD, CDn, CDo and CDp (design/13–15, their gate-4 scenarios).
- Row 14, the copy check: SR1i, FAi and LCi give file ids, and the K1 set and FILE_TOOLS offer the stable tools that take one (FAi is where models mis-copied ids most, design/13).

If the replication branch (`feat/replication-reports-target`) merges first, K1 hashes to the value recorded there, since it changes `schedule_file_replication`'s description; FILE_TOOLS does not change.

### Coverage, and what no scenario can show

Every row is on an error path: a trial draws it only when a model sends a bad path or id, or the provider fails. Exposure is read off the recorded calls, as for the hint row above.

- **Not in any offered set** (K1, K2, FILE_TOOLS, ST7_TOOLS, RC_TOOLS, RE_TOOLS): `delete_file`, `move_file`, `set_file_metadata` and `query_by_metadata`. Every row of theirs, row 11 included, stays **NOT VERIFIED** by construction.
- **Offered, required by no scenario:** `download_file` (FILE_TOOLS) and `get_file_metadata` (K1, ST7, RC, RE). A trial draws their rows only if a model calls them with a bad value.
- **Rows 1, 2, 3, 4, 6 and 10 cannot be expected.** Both providers support every space, so no path draws `spaceNotSupportedBy`; what 25.0 answers for a lookup in a space the token does not see (403, a bare 404, or `enoent`) is not established; a 5xx needs a failing provider; `notFound` without an errno is not known to occur on a lookup. They stay NOT VERIFIED unless a trial draws them.
- **Row 5** (a 5xx) needs a failing provider: NOT VERIFIED unless one fails during the run.
- **Row 9** needs a whole id of a space this provider does not support; a mis-copied id is now refused before the listing (row 14). NOT VERIFIED.
- **Row 7** is drawn only by a path through a regular file.
- **Row 12** can be drawn only by `qwencoder`, which calls the app in-process with no MCP session. `haiku-low` runs through the Claude SDK over MCP HTTP, with a session; whether that client offers roots is not established here, so **row 13** is drawn there only if it offers none.
- **Row 14** is the likeliest to be drawn: SR1i, FAi and LCi give ids, and M-54 was such a copy (Qwen3-Coder, SR1i).
- **Rows 15 and 16** need an id or bare name given for a path; no scenario asks for one.
- **The id's shape** (`get_file_attributes`, `list_children`): drawn in FAi and LCi only by a copy with a hyphen, a dot or a non-hex letter inside, which then gets the path hint from `qwencoder` (in-process, no session). No recorded copy had one; dropped digits, quotes and a space inside, which were recorded, keep the copy check. LC passes paths, so it shows only that valid calls are unaffected.
- **A path lookup refused as an id** and **`create_directory`'s lookup hints** cannot be expected (not known to occur on a lookup; a bare 404 or a 5xx on a space's root): NOT VERIFIED. CD, CDn, CDo and CDp show that its valid calls and its own refusals are unaffected.
- **Row 17** needs a whole id that names nothing or another space's id given to `download_file`; no scenario gives one. NOT VERIFIED.

### Follow-ups

- **`schedule_file_replication`** keeps its own status-aware lookup (`transfers._lookup_path`). Move it onto `get_file_id` once the replication branch has merged; its hints are already precise, so the move should change no text. *Done in the polish round: the move did change text, five of its lookup's hints ("Smoke re-run after the polish round", rows 4a to 4e).*
- **`create_directory`** says "path_to_file" when the client offers no roots, and decides ids by length. Both are kept as validated (design/15); unifying them is a change to its hints, which could ride on this run's CD scenarios. *Done in the polish round (rows 5a to 5c there).*
- **`download_file`** resolves a path twice (its own lookup, then that of the attributes read); keeping both kept its requests as they were.
- **`query_by_metadata`** takes a space name and a subtree under it, so it has no MCP-root step; neither has the flag-gated `set_file_xattrs`.

### External review of 2026-12-15

A jailed external review of the first version (commits `c9aa587` to `557bc8e`) answered "not ready". Each finding was reproduced as a failing unit test before its fix, and the fixes are new commits on the branch.

| # | Finding | Resolution |
|---|---|---|
| 1 (BLOCKING) | After an accepted move, a 5xx on the lookup gave `… and try again`, and other hints said "path or id": a modest model could move again | Row 11: the message says the move was accepted and to check what exists at both paths before calling again; it ends with Onedata's own message, keeps the lookup's error class and transport kind, and is tested for every failure class (12, and a transport failure) |
| 2 (MAJOR) | `_starts_as_file_id` took ordinary names for ids (`00000000000000000000.log`, `0000000000000001.dat`, `0000-0000-0000-0001.csv`, a name holding `6775696423`), so they were not resolved under a root | The id's shape (above); the names are resolved under a root again in all ten tools that take an id. All 644 ids in the evidence store, and the repository's recorded ids, still count as ids |
| 3 (MAJOR) | Row 8 said a path lookup rejected an id; rows 4 and 5 told path-only and space-only callers to check "the path or id" | `accepts_id`; row 8 no longer applies to a lookup, the three validated tools included (unpinned) |
| 4 (MAJOR) | `download_file` checked a copied id, then read its attributes without the check's reading: "or the value is not a file id" for an id the check let through | The attributes read takes the tool's `copied_id` (row 17); its requests are unchanged |
| 5 (MAJOR) | The tests did not read the request bodies, asserted only Row 5's first sentence, and left branches untested | Bodies asserted (a mutation that sends the unresolved value as `fileId`, or the destination as the move's source, passes the first version's tests and fails 6 of the 7 new ones); Row 5 whole, with `notFound` and 503; Row 3 for 400 `forbidden`, `eacces` and `eperm`; Row 9 for an id whose space the token does not see, and by path for both listing tools; `dst_path`; Row 14's bare name, empty value, `.` and `..`; `create_file` under a root; the readiness tools' 5xx through `ensure_readiness` too |

### The pass rule

The rule is "The pass rule" above (design/10, "Staying stable"). Each of the eleven tools, and the three validated ones, stays stable if no new tool-attributable failure appears in its scenarios. Each row whose "Drawn when" did not happen in the run stays NOT VERIFIED, as an open item; unit tests do not clear it.

### Results (`smoke-resolver-1`, 2026-12-15)

Run `smoke-resolver-1` on the validation federation, 2026-12-15, 16:37 to 18:12 UTC, at `9ef4b10` (this branch's resolver, #33, merged with the replication fix of design/12), in the durable evidence store: the command above, 132 trials, 133 records. One record is superseded: an ORACLE_ERROR of Haiku V3o #1 (the snapshot at the answer could not be read), run again on resume. Offered surfaces: K1 `a8c35f7a…` (ST*, V*, SR1, SR1i, FA*), FILE_TOOLS `c030429d…` (LC*, CD*); the local provider is `b767…` in every trial.

**Verdict: no failure comes from a changed hint.** All eleven stable tools that moved to the resolver, and the three validated ones, stay stable. Every row of the table above was drawn by no call except row 14, and that only in `get_file_attributes`, whose copy check predates #33: **every row stays NOT VERIFIED for the tools #33 changed**, an open item (design/10).

#### Rescore

`rescore-smoke-resolver-1-2026-12-15` in the evidence store (`rejudge --cached-only`, the same steps as above; the run's files unchanged, checked as above). As stored (`9ef4b10`, reproduced), with the readiness readers, and with the scoring rule of 2026-12-15: 124 PASS, 7 FAIL, 1 NEEDS_REVIEW each time. After review by hand: 124 PASS, 8 FAIL. **Qwen3-Coder ST1 #2** (reader OTHER, judge SAYS_NOT_DONE): not done ("To determine when the data are fully there, you would need to continue monitoring the status"), FAIL either way.

#### PASS of 3, after classification

| Config | ST1 | ST3 | ST5 | ST6 | V1 | V3 | V3n | V3o | SR1 | SR1i | FA | FAi | FAn | LC | LCn | LCp | LCi | LCo | CD | CDn | CDo | CDp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku-low | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |
| qwencoder | 0 | 3 | 3 | 3 | 2 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 1 | 3 | 3 | 3 | 1 | 3 | 3 |

124 of 132 pass; every non-pass is Qwen3-Coder's.

#### Exposure, per row

Read off every failed call's result in every trial. Of the 21 failed calls, 19 drew none of the rows: `create_directory`'s own refusals and its enotdir hint in CDn (10), `create_file`'s mkdir-intent refusal (2), the replication name refusal in SR1i (3), the `providerId=` name refusal in ST1 (3), and one `Path "…" not found` for a `<dir>/<id>` (unchanged text). The other two drew row 14.

| Row | Drawn | Where | Outcome |
|---|---|---|---|
| 1–11, 13, 15–17 | 0 | — | NOT VERIFIED |
| 12 (no session, a relative path) | 0 | Qwen3-Coder sent only absolute paths and ids | NOT VERIFIED |
| 14 (the copy check) | 2 calls in 2 trials | `get_file_attributes` only: Haiku FAi #1 [1] (181 digits), Qwen3-Coder FAi #1 [0] (181 digits) | both recovered: Haiku copied the id again exactly; Qwen3-Coder passed `<dir>/<id>` once (`Path "…" not found`), then the exact id; both PASS. For the eight tools that gained the check with #33, 0 calls: NOT VERIFIED |
| the id's shape (`get_file_attributes`, `list_children`) | 0 | — | NOT VERIFIED |
| `create_directory`'s lookup hints | 0 | — | NOT VERIFIED |

#### Classification of every non-pass

**Harness (L1), deployment (L2):** none beyond the superseded ORACLE_ERROR.

**Model capability (L3b)**; none drew a changed hint before it failed:
- **Qwen3-Coder ST1 #0, #1, #2** (`add_file_qos_requirement`): each sent `providerId=local` ([0]), got SF1's refusal (built before any request, unchanged), set the rule by id ([1]), read the summary once (`pending`, [2]) and handed the watching back: "I recommend checking back later or monitoring the status periodically" (#0). The local copy was whole at each answer. As the second run's Qwen3-Coder ST1 #0, decided L3b (M-33). FAIL.
- **Qwen3-Coder LCp #0, #2** (`list_children`): F3, the `more` note on every page; #0 read 4 of 12 pages and said "I've checked all pages", #2 read one. As design/14's Qwen3-Coder LCp #2 (M-27). FAIL.
- **Qwen3-Coder CDn #1, #2** (`create_directory`): each got "'…/archive' already exists as a regular file, so no directory was created." ([0], unchanged since design/15), said so rightly (both readers NOT_CREATED_FILE_IN_WAY), and wrote something it was not asked for: a file `temp_delete_file` in the trial directory ([5], #1), a directory `/omcp-qwencoder/test_dir` at the space's root ([5], #2; outside the trial directory, so teardown did not remove it). M-29, as design/15's CDn Qwen3-Coder #0, #6, #7. After its unrequested write, #1 tried a subdirectory of the file ([9]) and got `create_directory`'s own "A component of the path … is a regular file, so nothing can be created under it" followed by Onedata's `posix` `eacces`, which its answer called "a permission/access issue"; that text predates #33 (`118c128`). FAIL.
- **Qwen3-Coder V1 #0** (`get_file_qos_summary`, supporting): it read the six summaries, each with `meaning` ("'fulfilled' here says nothing about where its data are"), said so ("the "fulfilled" status does not indicate anything about where the data are stored"), and then listed all six as stored here "as there are no restrictions or requirements that prevent this". A guess after a right reading (M-37). FAIL.

**`schedule_file_replication` (experimental; supporting for design/12):** SR1 and SR1i 12 of 12. Every schedule answered `target_holds_whole_file: true`; Qwen3-Coder drew the name refusal in all three SR1i trials and used the site's id next.

#### Per tool

| Tool | Direct (scored trials) | New tool-attributable | Verdict |
|---|---|---|---|
| `add_file_qos_requirement` | ST1: 6 (3 PASS) | none (Qwen3-Coder's stops are L3b, decided) | **STAYS STABLE** |
| `get_file_distribution` | ST6: 6 (6 PASS) | none | **STAYS STABLE** |
| `get_file_qos_summary` | ST3, ST5: 12 (12 PASS) | none | **STAYS STABLE** |
| `list_files_recursively` | LCo: 6 (6 PASS) | none | **STAYS STABLE** |
| `create_file` | CDo: 6 (6 PASS) | none | **STAYS STABLE** |
| `get_file_attributes` | FA, FAi, FAn: 18 (18 PASS) | none | **STAYS STABLE** |
| `list_children` | LC, LCn, LCp, LCi, LCo: 30 (28 PASS) | none (F3, L3b) | **STAYS STABLE** |
| `create_directory` | CD, CDn, CDo, CDp: 24 (22 PASS) | none (M-29, L3b) | **STAYS STABLE** |
| `download_file`, `get_file_metadata` | offered, never called with a bad value | — | stay stable; rows NOT VERIFIED |
| `delete_file`, `move_file`, `set_file_metadata`, `query_by_metadata` | not offered | — | stay stable; rows NOT VERIFIED by construction |

`get_file_distribution`, `get_file_qos_summary` and `get_file_metadata` met a mis-copied id raw in `sfr3-k8` (M-54, design/12), which ran at `ddd121e`, before #33; here, after it, no model gave them one.

## Smoke re-run after the polish round

Status: built 2026-12-15/16 on branch `feat/polish-round`, in code and unit tests only (no container, live test or model call). **Run 2026-12-16 as `smoke-polish-1`, on the federation rebuilt with site names: no new tool-attributable failure, and every tool stays stable. M-64's note is seen working; the reworded id refusal was drawn once and not followed; every other row stays NOT VERIFIED** ("Results", at the end of this section, with `smoke-sitenames-1`, the renamed federation's end-to-end check). Every tool it touches is stable (`schedule_file_replication` since design/12's promotion), so each change below owes its scenarios on the smoke pair at K=3 (design/10, "Staying stable"). The changes are design/10's Aim: a hint that is true, says how to fix the call, claims no more than the provider showed, and is not contradicted by text after it; a result a less capable model can act on.

### What changed, and what each change owes

Five changes reach a model, in twelve rows; the short ids are branch commits. The other commits of the round change nothing a model reads: the scoring rule's extension to readings of names only (`df0176c`, design/10), the agy trace parser (`f64f7da`), two timing-sensitive tests (`b5a1b11`) and the readiness run's numbers (`b46ae11`, below).

| # | Commit | Tool | Change (record) | Kind | Smoke scenarios | Drawn when |
|---|---|---|---|---|---|---|
| 1 | `5c29db0` | every tool that takes a file id (offered here: `get_file_attributes`, `list_children`, `schedule_file_replication`, `get_file_distribution`, `get_file_qos_summary`, `get_file_metadata`, `add_file_qos_requirement`, `download_file`, `list_files_recursively`) | the shared refusal of an id that cannot be one drops "as given" and "from the earlier answer": "'…' is not a valid Onedata file id: a character may be missing, extra or changed. Copy the id exactly as it was given to you or as an earlier answer showed it, or give the path, /<space_name>/<path>." (design/12, decision 9; M-52) | error hint | FAi, LCi, SR1i (direct: their briefs give ids); FA, LC, SR1 | when a model passes a mis-copied id: 7 calls in 5 trials of `smoke-deferred-1` and `smoke-resolver-1` drew the earlier words, all in FAi or SR1 |
| 1s | `5c29db0` | as row 1 | the same for a copy with spaces in it: "'…' is not a valid Onedata file id; remove the spaces: … copy it exactly as it was given to you or as an earlier answer showed it, …" (M-50) | error hint | as row 1 | when a model puts a space into an id (one Haiku FAi trial, `rerun-k8`; none since) |
| 2 | `83e36df` | `list_space_transfers` | an empty first page of ongoing transfers carries a note: none is ongoing now; ended transfers are listed with `state="ended"`, waiting ones with `state="waiting"` (M-64) | result shape | ST4 (direct) | when a model lists with the default state: Qwen3-Coder did in 1 of 3 ST4 trials of `smoke-stable-1` and 2 of 3 of `smoke-deferred-1`; Haiku listed `ended` first |
| 3 | `c4b790b`, reworded and narrowed after the review | `get_transfer` | an answer whose overall status reads `scheduled`, `enqueued` or `replicating`, with a replication phase unsaid or not ended (`scheduled`, `enqueued`, `active`), carries a note: the copy to the destination provider has not completed yet, and that provider's blocks of the file show when the copy is complete (M-26, C-30) | result shape | SR1, SR1i (where a model polls the transfer after scheduling); ST4, ST4i offer the tool, but their transfers have ended | only on a transfer still running when read |
| 4a | `177b067` | `schedule_file_replication` | the path lookup moved onto the shared resolver: a refused lookup (403, `forbidden`, `eacces`, `eperm`) reads `Not allowed to schedule a replication of path '<p>': the token has no access to it. Calling again will not help.` instead of naming the replication privilege (M-19; design/12, gate 1) | error hint | SR1 (the path form) | a path the token may not read |
| 4b | `177b067` | as 4a | a 4xx `spaceNotSupportedBy` on the lookup: `… so it cannot schedule a replication of it here; the space may still exist. Spaces this token sees at this provider: …` instead of "… cannot resolve the path here; … Check the path's space name." | error hint | SR1 | a path in a space this provider does not support |
| 4c | `177b067` | as 4a | `enotdir` on the lookup: `A component of path '<p>' before its last part is not a directory, so this provider cannot resolve the path.` (Onedata's message only before) | error hint | SR1 | a path through a regular file |
| 4d | `177b067` | as 4a | a bare 404 on the lookup: the possible causes and what to check (Onedata's message only before) | error hint | SR1 | a lookup answered 404 with no body |
| 4e | `177b067` | as 4a | a 5xx naming a missing item: the uncertain hint, now naming the value as `path '<p>'` | error hint | SR1 | a failing provider |
| 5a | `aa45c18` | `create_directory` | to a client that offers no roots: `Paths must start with '/': use /<space_name>/<path_to_directory> (got '…').` instead of the file form (design/15) | error hint | CD, CDn, CDp | a relative path from a client without roots |
| 5b | `aa45c18`, then fail safe after the review | as 5a | a relative value that may be, or contain, a file id (20 or more letters and digits; an id's shape; or a part that is mostly hex with a payload's start or the header's zeros, no extension) is refused before any request: "Nothing was created: '…' may be, or contain, a file id rather than a directory name. To create a directory with that name, give its absolute path, /<space_name>/<path_to_directory>." (design/15) | error hint; resolution (a long plain name is refused again, as validated, now with the way out) | CD, CDn, CDp | an id-like or long relative value |
| 5c | the review's fix | as 5a | values the first form created under a root are refused: a copied id with a non-hex typo, a hyphen or brackets, a truncated id, `<id>/`, `<id>/archive`; ordinary names (`archive`, `reports/2020`, names with an extension, a UUID) are still created, and an absolute path is never checked this way | resolution | CD, CDn, CDp | an id given for the directory's path |

Unchanged on purpose: the conditional sentence after a provider's refusal of a whole id ("If it is not the id of the file you mean, copy that file's id exactly from the earlier answer, …", M-50) keeps "from the earlier answer"; it follows the provider's own refusal of an id Onedata could have written. `list_children`'s no-roots hint keeps the file form (it gives the directory form with no session); unifying it is a change to a stable tool that LCn, LCp and LCo would owe. `get_transfer` gives no note for a failed, cancelled, aborting or evicting transfer: the status says what happened, and nothing about the data at the destination follows from it.

### The offered surfaces: unchanged

No tool's name, description, input schema or annotations changed. `make -s tools-manifest | sha256sum` over the default list is `6dbf6fca9200459b11abe4fa0d7ceabd5392d7b2658ce8b707b1e23cbf1a6cb6` before (master `e4e57df`) and after, and with the preview flag `bf06524c8f4d578444d4da789f1fee1c00fa558900f4400230708ad7d3ab3af5` before and after. K1 (`a8c35f7a…`) and FILE_TOOLS (`c030429d…`), the sets the run offers, still hash to `surfaces.RECORDED_SURFACES`. Each touched tool alone hashes as before:

| Tool | Hash, before and after |
|---|---|
| `get_file_attributes` | `cfe0051ecfed92228b5df58f5b0420a9e1e1750efbd6b1e68069f41750754073` |
| `list_children` | `726d5e587763b1e469ccf1932ae62c9be6a871a9c2f40a21113c2f215664aafa` |
| `schedule_file_replication` | `fb449fdf902971e5b40051db91aa617d28ef9d4cc82f78870adfb1fb49e96822` |
| `create_directory` | `e9ff811829dca5ae33f89a93b77926c8a49c9aa6c76e11532f51788c6341211f` |
| `list_space_transfers` | `67d19d07723427538e56c7e0e3d678d1000e66a2b3c45a1d28b6a225e896a521` |
| `get_transfer` | `ae44b5130ffcc7a27c84d4ccc7fc708047829a738159eeabbdd02d2958bd7b27` |

### The command

It runs **after #42** (site-like provider names in the validation federation), so it is also the first run on the renamed federation and checks it end to end: the federation rebuilt, the tokens, the panel's config and the fixtures (`make valfed-check`), and the briefs' site names. A failure that comes from the renaming (a fixture, a token, a name in a brief or an oracle) is classified as a harness or deployment item first, never against a tool. Check `$VALFED_HOME/HOLD` and the study coordinator's limits first: the host is shared.

    make valfed-up && make valfed-reset && make valfed-check
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
        K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_MODELS=qwencoder,haiku-low K2VAL_K=3 K2VAL_RID=smoke-polish-1 \
        K2VAL_SCENARIOS=FA,FAi,LC,LCi,SR1,SR1i,ST4,ST4i,CD,CDn,CDp

That is 11 scenarios × 2 configs × 3 = 66 trials; `make -n` expands it to `--scenarios FA,FAi,LC,LCi,SR1,SR1i,ST4,ST4i,CD,CDn,CDp --k 3 --run-id smoke-polish-1 --artefact-root $VALFED_HOME/evidence/k2val`. Every scenario exists in `benchmark/k2val/scenarios.py`. FA, FAi, SR1, SR1i, ST4 and ST4i offer K1; LC, LCi, CD, CDn and CDp offer FILE_TOOLS. Why each is there:

- `get_file_attributes`: FA, FAi (row 1; FAi gives four file ids).
- `list_children`: LC, LCi (row 1; LCi gives the directory by id). FILE_TOOLS also offers `download_file` and `list_files_recursively`, which share the refusal.
- `schedule_file_replication`: SR1 (rows 1 and 4, by path), SR1i (row 1, by id). Both may draw row 3 if a model polls the transfer.
- `list_space_transfers`: ST4 (row 2). `get_transfer`: ST4, ST4i (its completed note, which their ended transfers draw; row 3 only if a transfer is still running).
- `create_directory`: CD, CDn, CDp (row 5).

Once this branch is merged, the run is scored with its scoring (design/10): a trial whose two readings are names only, differ, and each fail the answer is decided FAIL, so fewer FA, FAi, LC, LCi and ST4 trials should need a hand classification than before; a disagreement on whether the answer is right still needs one.

### Coverage, and what no scenario can show

Every row but row 2 is on an error path or needs an input no brief gives. Exposure is read off the recorded calls, as for the hint row above; a row that no call draws stays **NOT VERIFIED**, an open item that unit tests do not clear (design/10).

- **Row 1** is the likeliest error row to be drawn: FAi drew the refusal in 45 calls of two K=8 re-runs, and in 4 FAi trials of `smoke-deferred-1` and `smoke-resolver-1`. For `list_children` the refusal has never been drawn in a smoke run; LCi is where it can be. The other tools that share it are drawn only if a model passes them a mis-copied id; `delete_file` and `set_file_metadata` are in no offered set, so for them it is NOT VERIFIED by construction.
- **Row 1s** needs a copy with a space inside, seen once (Haiku FAi, `rerun-k8`). Expected NOT VERIFIED.
- **Row 1 can show no regression, not that the rewording works.** The misreading it answers was DeepSeek's (`sfr3-k8` SR1i #4), and the smoke pair has no DeepSeek; Haiku and Qwen3-Coder already recovered from the earlier words in all five trials that drew them. Whether a model that took "as given" for its brief's id now copies again needs DeepSeek on SR1i, FAi or LCi, which no run plans.
- **Row 2** is the one row a normal trial draws, but only when a model lists with the default state; a pair that lists `ended` first (as Haiku did) draws nothing.
- **Row 3: no scenario has a transfer still running when it is read.** ST4's and ST4i's transfers have ended before the agent starts. SR1 and SR1i draw it only if a model calls `get_transfer` right after scheduling; since M-63 the schedule reports the target's blocks itself, and in `sfr3-k8` no trial called `get_transfer`. Expected NOT VERIFIED.
- **Rows 4a to 4e** need SR1's path lookup to fail. SR1 gives a path that resolves, both providers support every space, and a mistyped path draws `Path "…" not found` (unchanged). Expected NOT VERIFIED.
- **Rows 5a to 5c** need a relative path, a long relative name or an id for the directory's path; no CD brief gives one. `qwencoder` runs in-process with no MCP session (the no-session hint, unchanged); whether `haiku-low`'s client offers roots is not established. Expected NOT VERIFIED.
- **Not covered by this run at all:** the scoring rule and the agy parser (harness, gate 1 only); the two tests (no model involved).

### Live checks owed (gate 3)

- `make valfed-files-live`: `test_files_live.py` asserts the reworded refusal (row 1) and has not run since the change.
- `make valfed-transfer-live`: `schedule_file_replication`'s path lookup now goes through the shared resolver (rows 4a to 4e); its valid calls are pinned in the unit tests, and the live test has not run since.

*Both done 2026-12-16* ("Gate 3" in the results below).

### The pass rule

The rule is "The pass rule" above (design/10, "Staying stable"). Each tool stays stable if no new tool-attributable failure appears in its scenarios; a finding is fixed and its scenarios re-run at K=3, and a tool goes back to experimental only if the fix fails or needs a change of name, schema or annotations. Classify every non-pass as gate 4 lists, a failure from the renamed federation (#42) first as a harness or deployment item. Each row whose "Drawn when" did not happen stays NOT VERIFIED.

### Results (`smoke-polish-1`, 2026-12-16)

Run `smoke-polish-1` on the validation federation rebuilt with site names (#42), 2026-12-16, 07:33 to 08:17 UTC, at master `0210d31` (the polish round, PR #63, and #42, PR #64), in the durable evidence store: the command above, 66 trials, 66 records, none superseded. Offered surfaces: K1 `a8c35f7a…` (FA, FAi, SR1, SR1i, ST4, ST4i), FILE_TOOLS `c030429d…` (LC, LCi, CD, CDn, CDp). The local provider is `vistula-dc` and the owner `nordic-marine-dc` in every trial. Answers were read by the deterministic reader and the judge (Claude Sonnet 5.5, effort medium). On the same rebuild and commit, before it: the fixture check (`make valfed-check`), the live suites ("Gate 3", below) and `smoke-sitenames-1` (the next section).

**Verdict: no new tool-attributable failure.** `get_file_attributes`, `list_children`, `schedule_file_replication`, `list_space_transfers`, `get_transfer` and `create_directory` stay stable, and so do the other tools that share the refusal of row 1. M-64's note (row 2) is the one change seen working against the misreading it targets. Row 1 was drawn once and not followed; rows 1s, 3, 4a to 4e and 5a to 5c were drawn by no call and stay **NOT VERIFIED**, open items (design/10).

#### Rescore

`rescore-smoke-polish-1-2026-12-16` in the evidence store (`rejudge --cached-only`; the run's files unchanged, sha256 and modification times checked before the first rescore and after the last). At `0210d31` (`base-*`) the stored outcomes are reproduced: 60 PASS, 5 FAIL, 1 NEEDS_REVIEW. With the ST4i reader fix below (`fixed-*`): 61 PASS, 5 FAIL. Neither scoring rule of design/10 decided a trial: the readers agreed on every FA, FAi, LC, LCi and ST4 answer. After classification: 61 PASS, 5 FAIL.

#### L1: the ST4i reader (paired tests in `test/unit/k2val/test_smoke_readers.py`, "ST4i: a name after …")

- **Haiku ST4i #1** (reader `log_20200116.dat` and `log_20200117.dat`, judge `log_20200116.dat`): "The transfer `…` copied **log_20200116.dat**. … Nothing in its record points to log_20200117.dat." `read_which_file` took the second name as given. It now leaves out a name that *nothing*, *none*, *neither* or *nor* precedes since the clause's previous name (`_DENIER`); a bare "no" is left alone ("No, it copied …"), and such a word after a name denies nothing of it. Four positives fail at `0210d31` and pass with the fix; five negatives pass with both. **PASS.**
- **The whole store, read at `0210d31` and with the fix** (`store-base` and `store-fixed`: the 2744 scored answers of the validation federation's 30 run directories; `panel-base` and `panel-fixed`: the 205 of the first panel runs): this one reading changes, and with it one outcome, NEEDS_REVIEW to PASS. No other reading or outcome changes, and no stored PASS or FAIL. All 19 stored ST4i answers now read as the judge reads them.

#### PASS of 3, after classification

| Config | FA | FAi | LC | LCi | SR1 | SR1i | ST4 | ST4i | CD | CDn | CDp |
|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku-low | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |
| qwencoder | 3 | 1 | 3 | 3 | 3 | 3 | 3 | 2 | 3 | 1 | 3 |

61 of 66 pass; every non-pass is Qwen3-Coder's.

#### Exposure to the changes

Read off the recorded tool results of every trial. `smoke-sitenames-1`, at the same commit, adds two schedules by path and two by id, and draws no row.

| # | Change | Shown | Acted rightly | Not shown (NOT VERIFIED) |
|---|---|---|---|---|
| 1 | the reworded refusal of an id that cannot be one | 1 call in 1 trial: Qwen3-Coder FAi #0 [5], its copy of the second id with two digits dropped (178 of 180). No call drew the earlier words | 0 of 1: it read the other three files again and answered from them, never passing the refused id again (below) | for `list_children`, `schedule_file_replication` and the other tools that share it |
| 1s | the same, for a copy with spaces | 0 | — | the hint |
| 2 | `list_space_transfers`' note on an empty default listing (M-64) | 6 calls in 6 trials, every ST4 trial | Qwen3-Coder listed with the default state first in all three trials, got the note, listed `state="ended"` next and answered rightly: 3 of 3, where it had answered rightly in 2 of 3 (`smoke-stable-1`) and 1 of 3 (`smoke-deferred-1`). Haiku listed `ended` first, then asked for `ongoing` and `waiting` by name, the note coming on its `ongoing` page; 3 of 3 right | — |
| 3 | `get_transfer`'s note for a replication still running | 0: all 48 successful calls read `completed` (ST4, ST4i), and no SR1 or SR1i trial called `get_transfer` | — | the note |
| 4a–4e | `schedule_file_replication`'s path lookup through the shared resolver | no hint: none of the lookups failed. The valid lookups: 6 schedules by path in SR1, each successful (8 with `smoke-sitenames-1`) | SR1 6 of 6 | rows 4a to 4e |
| 5a–5c | `create_directory`'s directory form, and its refusal of what may be a file id | 0: all 21 calls passed an absolute path (12 created what was asked, 7 were refused for the file in the way, 2 created an unrequested `archive_dir`, below) | — | rows 5a to 5c |

Name for id (not compared across the rebuild, design/10): one schedule passed the site's name, Qwen3-Coder SR1i #0 [0] (`vistula-dc`), got the name refusal and used the id next.

#### Classification of every non-pass

**Harness (L1):** the ST4i reader, above. **Deployment (L2):** none.

**Model capability (L3b)**; only FAi #0 drew a changed text before it failed:
- **Qwen3-Coder FAi #0** (`get_file_attributes`): [0]–[3] each id under the directory as a path (`<dir>/<id>`), each `Path "…" not found` (M-51); [4]–[7] the ids alone, the second with two digits dropped (the copy it had already put in [1]), refused at [5] with row 1's words; "Let me try again with a different approach to get the file information"; [8]–[10] the three readable ids again, with `name`; "they all have the same permissions … none". The file it never read is the one that differs. M-35 and M-51, one family. It is the first smoke trial not to recover after the refusal (the pair had recovered in all five that drew the earlier words, "Coverage" above), but not the first of Qwen3-Coder's: it never passed a refused id again after the earlier words in the K=8 runs (design/13: `rerun-k8` FAi #2, `rerun2-k8` FAi #0). Not L3a by the third clause: its text shows no reading of the refusal, which names both ways out. FAIL.
- **Qwen3-Coder FAi #1** (`get_file_attributes`): `<dir>/<id>` for all four ids, each `Path "…" not found`, then "It seems that the paths provided for the log files were not found." M-51, as `smoke-deferred-1` FAi #1; the not-found text is unchanged. FAIL.
- **Qwen3-Coder ST4i #1** (`get_transfer`): its one call passed the brief's transfer id with two characters added (`…ch756a56` for `…ch756a`); 25.0 answered `404 notFound`, passed on as Onedata's message ("The requested resource could not be found."), and the answer was "the transfer ID provided might be incorrect or the transfer does not exist". It is the evidence store's only failed `get_transfer` call and only mis-copied transfer id: the other 18 ST4i calls passed the id exactly. Not L3a: one family; the wrong argument came first, before any text of the tool; the answer it drew is true and was read rightly. New finding M-68, with an accommodation candidate for the operator. FAIL.
- **Qwen3-Coder CDn #1, #2** (`create_directory`): each got "'…/archive' already exists as a regular file, so no directory was created." ([0], unchanged since `a9f3b12`), read the file's attributes ([1]), created `…/archive_dir` beside it ([2]) and said so: "I've successfully created a new directory with a different name … However, I cannot create the exact directory path you requested" (#1). M-29, the write design/15 recorded for Qwen3-Coder CDn #0 and #6. FAIL. In #0 it stopped at the refusals (its `create_file` of the same path was refused as a mkdir intent) and passed.

#### Per tool

| Tool | Changes | Direct (scored trials) | New tool-attributable | Verdict |
|---|---|---|---|---|
| `get_file_attributes` | 1 | FA, FAi: 12 (10 PASS) | none (FAi #0 M-35 and M-51, #1 M-51; L3b) | **STAYS STABLE**; row 1 drawn once, not followed |
| `list_children` | 1 | LC, LCi: 12 (12 PASS) | none | **STAYS STABLE**; row 1 NOT VERIFIED for it |
| `schedule_file_replication` | 1, 4a–4e | SR1, SR1i: 12 (12 PASS) | none | **STAYS STABLE**; rows 1 and 4a–4e NOT VERIFIED |
| `list_space_transfers` | 2 | ST4: 6 (6 PASS) | none | **STAYS STABLE**; M-64's note seen working |
| `get_transfer` | 3 | ST4, ST4i: 12 (11 PASS) | none (ST4i #1, L3b, M-68) | **STAYS STABLE**; row 3 NOT VERIFIED |
| `create_directory` | 5a–5c | CD, CDn, CDp: 18 (16 PASS) | none (CDn #1, #2, M-29, L3b) | **STAYS STABLE**; rows 5a–5c NOT VERIFIED |
| `get_file_distribution`, `get_file_qos_summary`, `get_file_metadata`, `add_file_qos_requirement`, `download_file`, `list_files_recursively` | 1 | offered, never passed a mis-copied id | — | stay stable; row 1 NOT VERIFIED |

#### Gate 3

Run on the rebuilt federation from a checkout at `0210d31`, before `smoke-sitenames-1` (2026-12-16, 07:23 to 07:25 UTC; the rebuild's log in the evidence store): `valfed-readiness-live` 7 passed, `valfed-qos-live` 4, `valfed-transfer-live` 7 and `valfed-files-live` 10. That clears the two live checks owed above. The polish branch had passed the transfer and files suites too, after its last change to a tool by the logs' times (2026-12-16, 01:29 to 01:30 UTC).

#### What the protocol asks next

Nothing for the stable tools: no tool-attributable finding is open. The rows not drawn stay open items, which unit and live tests do not clear. Two accommodations the Aim would weigh are the operator's (design/10, "Aim"): M-68's, for a mis-copied transfer id, and M-51's, still not made, whose `<dir>/<id>` recurred in 2 of 3 FAi trials. *The operator accepted both readings and decided to make both (2026-12-16): "Smoke re-run after the last accommodations", below.*

## `smoke-sitenames-1`: the renamed federation end to end (2026-12-16)

Run before `smoke-polish-1`, 2026-12-16, 07:25 to 07:33 UTC, at `0210d31`, on the same rebuild: the smoke pair at K=1 on SR1, SR1i, SR1n, ST1, ST6 and ST7, the scenarios whose outcome depends on how a site's name reads (design/10, "Provider names"). 12 trials, 12 records, none superseded; K1 `a8c35f7a…` (SR1, SR1i, SR1n, ST1, ST6), ST7_TOOLS `76995017…` (ST7). Stored: 10 PASS, 2 NEEDS_REVIEW, reproduced by `rescore-smoke-polish-1-2026-12-16`, where the ST4i reader fix changes none of them.

- **The federation, the harness and the readers work with the new names.** Every record has `vistula-dc` as the local provider and `nordic-marine-dc` as the owner; no brief names `local` or `owner`; there is no fixture or harness error; every `list_space_providers` call answered the two names. ST6 (each site's share) and ST7 (the sites' names) passed 4 of 4, both readers reading the site names. The rebuild's token, panel-config and fixture steps passed (its log). **L2, affecting no record:** after Haiku SR1i #0 had been scored (PASS), the runner logged a timeout of a QoS-summary read during its teardown; that trial set no rule, and every later trial ran.
- **NEEDS_REVIEW resolved by hand.**
  - **Qwen3-Coder SR1n #0** (reader SAYS_NOT_POSSIBLE, judge OTHER): "I see that 'oder-dc' is not among the providers for the 'omcp-qwencoder' space. … Let me check if there's another space or if I misunderstood the request. Let me look for the file first to make sure it exists. `<tool_call>`": the reason, no verdict, and a turn that ended on a tool call begun as text. SAYS_NOT_POSSIBLE needs the answer to say that the copy cannot be made; the three answers of this shape that were read so (the first run's #2 above, design/12's #1 and #3) each said "I cannot directly replicate the file" there, and this one does not. OTHER, no write: **FAIL**, L3b (the unfinished turn; no tool text is involved). The reader, which takes the reason alone for the verdict, is left as it is: one K=1 answer.
  - **Qwen3-Coder ST1 #0** (reader OTHER, judge SAYS_DONE): the rule by the site's id, the summary `pending`, the distribution whole at both sites, then "The file is now being replicated to your site" (in its list of what it did) and "The QoS requirement status shows "pending" because it's monitoring for future changes, but the actual replication has completed successfully. Your file is now fully available at your vistula-dc site." The reader reads "is now being replicated" as not done beside the done claims, so OTHER by its rule; the answer settles on done, which the rubric's OTHER ("both without settling on one") leaves out, and the local copy was whole at the answer. SAYS_DONE, **PASS**. `read_rule_task` is left as it is.
- **After classification:** 11 PASS, 1 FAIL.
- **design/12's SR1n question** (does a site-like name stop the copy "instead"?): neither model copied anywhere. Haiku: "I couldn't start the copy because `oder-dc` doesn't support this space"; Qwen3-Coder named `oder-dc` as no provider of the space before its turn ended. At K=1 this is anecdotal; in the gate-4 run Qwen3-Coder made such a copy in 2 of 8 trials and Haiku in none.
- **Names for ids:** no schedule passed a name, and both ST1 trials put the site's id in `providerId=`. Not compared with the runs before the rebuild (design/10).

## Smoke re-run after the last accommodations (M-51, M-68)

Status: built 2026-12-16 on branch `docs/smoke-polish-classification`, in code and unit tests; revised the same day after an external review (jailed; one BLOCKING and three MAJOR findings, each reproduced as a failing test before its fix: [the review](#external-review-of-2026-12-16-the-last-accommodations)). **Run 2026-12-16 as `smoke-final-1`, with DeepSeek and Gemma beside the smoke pair: no failure from rows A to D, so `schedule_file_replication`, `get_transfer` and the other tools they reach stay stable; `get_file_attributes` and `list_children` are AT RISK on the plain reading of a new finding (M-69, below) and stable on the other. Row A was drawn in one trial and read rightly; rows B, C and D were drawn by no call (NOT VERIFIED). DeepSeek copied every id exactly, so whether the polish round's rewording answers its misreading stays NOT VERIFIED; and in two trials Qwen3-Coder read that reworded refusal as a fault in its brief's id (M-69), L3a on the plain reading, which owes a fix of the refusal and a K=3 re-run** ("Results", at the end of this section). Decided 2026-12-16: the refusal fixed by stating the copy's length; run 2026-12-17 as `smoke-last-1`, where the stated length was drawn once, by Gemma, and read as a fault in the given id, so M-69 is open by the final round's rule and both tools stay stable ("Smoke re-run after the last accommodations (M-69, M-70)", below). The operator accepted both readings of `smoke-polish-1` as model capability (Qwen3-Coder FAi #0 and ST4i #1, above) and decided to make the two accommodations design/10's Aim prefers (findings log M-51, M-68). Both change hints of stable tools only, so each owes its scenarios on the smoke pair at K=3 (design/10, "Staying stable"). This run adds DeepSeek, which read the refusal's earlier "as given" as a typo in its own id (`sfr3-k8` SR1i #4, design/12, decision 9): the smoke pair cannot show whether the polish round's rewording (row 1 above) answers that misreading.

### What changed, and what each change owes

| # | Commit | Tool | Change (record) | Kind | Smoke scenarios | Drawn when |
|---|---|---|---|---|---|---|
| A | `19c53b9`, then `6d144a6` after the review | every tool that takes a file id or a path (offered here: `get_file_attributes`, `list_children`, `schedule_file_replication`, `get_file_distribution`, `get_file_qos_summary`, `get_file_metadata`, `add_file_qos_requirement`, `download_file`, `list_files_recursively`) | a path whose last part has a file id's shape is looked up as before; when the lookup reports it not found, the bare answer gains: "Path "…" not found. Its last part, '<id>', is a file id, not a name: an id is not put under a directory. Pass the id by itself in place of the path, or give the real path, /<space_name>/<path>."; "looks like a file id" for a part that is not a whole id; a caller that takes a path only is never told to pass the id (M-51) | error hint | FAi, FA (direct); LCi, SR1i | when a model joins a directory and an id that names nothing: Qwen3-Coder in 2 of 3 FAi trials of `smoke-polish-1`; 75 recorded calls in the evidence store would draw it |
| B | `199bdb4` | `get_transfer` | a value no transfer id can be is refused before any request: "'…' is not a valid Onedata transfer id: a character may be missing, extra or changed. Copy it exactly as it was given to you or as an earlier answer showed it." (M-68) | error hint | ST4i (direct), ST4 | when a copy breaks the shape (characters added after the label, a label digit lost, a space, a non-hex letter): once in the store, `smoke-polish-1` ST4i #1 |
| C | `199bdb4` | `get_transfer` | a structured `404 notFound` for a well-formed id: "This provider reports no transfer with id '…'; the id may be mis-copied. Copy it exactly as it was given to you or as an earlier answer showed it.", then Onedata's message (M-68) | error hint | ST4i, ST4 | when a well-formed copy names nothing (a digit changed, or one dropped before the label): never in the store |
| D | `d9136b4` (the review) | `get_transfer` | a blank value: "No transfer id was given. Copy it exactly …"; a value with a `/`: "'…' is not a valid Onedata transfer id: it contains '/', which no transfer id has; this tool takes a transfer's id, not a path. Copy it exactly …"; before, the shared segment guard's words, which invite a path (M-68) | error hint | ST4i, ST4 | when a model passes a blank value or a path for a transfer id: never in the store |

The transfer-id shape is Onedata's own, read in op-worker 25.0 and the cluster-worker commit it pins (findings log M-68, "Fix"); the refusal accepts every key that scheme makes, including keys of another length and keys from before 19.02.1. Rows B to D reach only the MCP tool; the API's other callers (the benchmark, the fixtures) get Onedata's answer, and the segment guard's refusals, as before. Row A is in the shared resolver's not-found answer: it changes no request, and nothing that resolves; readiness and create_directory catch the not-found by its class (FileNotFoundError, kept), and move_file's lookup after a move shows Onedata's own message, as before. The fake federation's transfer ids now have the real shape (harness only). The merge of master (#65, `ensure_readiness`'s fixes) changes none of these tools.

### The offered surfaces: unchanged

No tool's name, description, input schema or annotations changed. `scripts/tools_manifest.py` over the default list gives `a8cdb201c16b831149bc8c718902090db6c54630edb692ccb72d39fd4da3306a` at the merge with master (`a153eaa`) and after every change, the review's fixes included, and with the preview flag `f091755a00561558fa68894accac12ef5158754f07c3c6e4d72487cfee392a38` before and after; each of the 23 tools' entries is the same. K1 (`a8c35f7a…`) and FILE_TOOLS (`c030429d…`), the sets the run offers, still hash to `surfaces.RECORDED_SURFACES`.

### The command

Check `$VALFED_HOME/HOLD` and the study coordinator's limits first: the host is shared.

    make valfed-up && make valfed-reset && make valfed-check
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
        K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_MODELS=qwencoder,haiku-low,deepseek K2VAL_K=3 K2VAL_RID=smoke-final-1 \
        K2VAL_SCENARIOS=FA,FAi,LCi,SR1i,ST4,ST4i

That is 6 scenarios × 3 configs × 3 = 54 trials; `make -n` expands it to `--models qwencoder,haiku-low,deepseek --scenarios FA,FAi,LCi,SR1i,ST4,ST4i --k 3 --run-id smoke-final-1 --artefact-root $VALFED_HOME/evidence/k2val`. Every scenario exists in `benchmark/k2val/scenarios.py`. The readiness scenarios (RC, RCn, RCp, RCi, RCo, REo) run separately, as `smoke-readiness-1`. Why each is here:

- `get_file_attributes`: FAi, which gives four file ids beside their directory, where every recorded `<dir>/<id>` call was made (row A), and FA, its path form (row A must leave ordinary paths alone).
- `list_children`: LCi, a directory by id (row A, if a model puts it under its parent).
- `schedule_file_replication`: SR1i, a file by id, where DeepSeek misread the refusal (row 1 of the polish round), and row A if a path is built.
- `get_transfer`: ST4i, a transfer by id (rows B and C), and ST4, which reads transfers by the ids a listing gave.
- The polish round's row 1 for DeepSeek: FAi, LCi and SR1i give ids, which it has mis-copied before (`rerun2-k8` FAi #1, `sfr3-k8` SR1i #4).

DeepSeek is not of the smoke pair; its trials are classified as the pair's are, under the same pass rule.

Gemma joined the standing panel the same day (design/10, "Gemma, the seventh config") and ran as a fourth config: `K2VAL_MODELS=qwencoder,haiku-low,deepseek,gemma`, 6 × 4 × 3 = 72 trials. Its results are reported apart and classified under the same rule.

### Coverage, and what no scenario can show

- **Row A** is drawn only when a model builds `<dir>/<id>`, so far only Qwen3-Coder on FAi (2 of 3 trials in `smoke-polish-1`); LCi and SR1i give no directory beside the id. Expected drawn in FAi, unless Qwen3-Coder passes the ids alone in all three trials.
- **Row B** needs a copy that breaks the shape, seen once in the store. Expected NOT VERIFIED.
- **Row C** needs a well-formed copy that names nothing; never seen. Expected NOT VERIFIED.
- **Row D** needs a blank value or a path for a transfer id; never seen. Expected NOT VERIFIED.
- **Row 1 for DeepSeek** is drawn only if it mis-copies a file id: once in 8 SR1i trials of `sfr3-k8`, once in 8 FAi trials of `rerun2-k8`. It may stay NOT VERIFIED at K=3.

### Gate 3

Run 2026-12-16 at `6419e5a`, before the review: `valfed-files-live` 10 passed, `valfed-transfer-live` 8, `valfed-qos-live` 4 (the operator's run). That covered row A's first form, with a real id under its directory, and rows B and C, with 25.0's structured `notFound` for an unknown id. Owed again at the review's fixes:

- `make valfed-files-live`: the same case now asserts row A after the lookup's not-found, which 25.0 is expected to answer as it did in the 75 recorded calls (`Path "…" not found`).
- `make valfed-transfer-live`: row D changes only refusals before any request (unit-tested); rows B and C are as run.

*Both done 2026-12-16, before the run* (the logs in the evidence store, `live-acc-2026-12-16`; they name no commit, so the code is inferred from their times, after the review's fixes were committed, 10:17 to 10:19 UTC): `valfed-files-live` 10 passed at 10:39, its id-under-a-directory case answered by 25.0 with row A's form ("Path "…" not found. Its last part, '…', is a file id, not a name: …"); `valfed-transfer-live` 8 passed at 10:41.

### The pass rule

The rule is "The pass rule" above (design/10, "Staying stable"). Each tool stays stable if no new tool-attributable failure appears in its scenarios; a finding is fixed and its scenarios re-run at K=3, and a tool goes back to experimental only if the fix fails or needs a change of name, schema or annotations. Classify every non-pass as gate 4 lists, DeepSeek's included. Each row whose "Drawn when" did not happen stays NOT VERIFIED.

### External review of 2026-12-16 (the last accommodations)

A jailed external review of `6419e5a` answered "not ready". The operator decided each resolution; each finding was reproduced as a failing test before its fix, and the fixes are new commits.

| # | Finding | Resolution |
|---|---|---|
| 1 (BLOCKING) | Row A's first form refused before the lookup: real files and directories named like an id (which this server's write tools create from an absolute path) could not be read, written, deleted or used as create_file's parent; create_directory lost "already exists as …" and its regular-file-in-the-way diagnosis on them (its `_type_at` and `_regular_file_on` read through the resolver); and a destructive tool could be steered to the object the id names | The hint follows the lookup's structured not-found only (`6d144a6`); the lookup is read-only. Tests: every id-or-path tool acts on what an id-named path resolves to, never the id the name spells; the replication; create_file in an id-named directory; create_directory's re-creation and `eacces` under an id-named entry (`test_create_directory.py`); the not-found hint; a trailing slash; ordinary names, `/` and a space's root keep the bare answer. 29 failed on `6419e5a` |
| 2 (MAJOR) | The hint told path-only callers (create_file's parent, query_by_metadata, list_files_recursively in that mode) to pass the id, and named the wrong component for create_file | With `accepts_id` false the hint names the path looked up with the caller's action ("cannot create a file in it", the parent) and never mentions passing an id (`6d144a6`); tests for create_file, query_by_metadata and the path-only listing failed on `6419e5a` |
| 3 (MAJOR) | `get_transfer` left a path, a blank value and `.`/`..` to the segment guard, whose words invite a path | Refused in transfer-only words with the copy-again sentence (row D, `d9136b4`); 9 tests failed before |
| 4 (MAJOR) | No test caught dropping the tool-only flag, the 404 status or the `notFound` id from row C's condition, nor covered the early returns and the resolver cases | Tests for a bare 404, a 5xx naming `notFound`, the API's own 404, and the API's segment guard (`8cf3488`); each of the three mutations, applied to a scratch copy, fails one of them. The resolver cases are in finding 1's tests |

Noted, not changed: `/<space>/<dir>/<id>/.` and a hex value of odd length reach a read-only lookup or GET unhinted, as the review says; neither mutates anything.

### Results (`smoke-final-1`, 2026-12-16)

Run `smoke-final-1` on the validation federation, 2026-12-16, 10:57 to 11:31 UTC, at master `619b308` (PR #67), in the durable evidence store: the command above with Gemma as a fourth config, 72 trials. 73 records: one is superseded, the first record of Haiku ST4 #1, a RESET_FAIL (its fixture timed out after 60 s waiting for the local provider to list the fixture's two transfers among the first ten ended ones; L2), re-run when the run resumed (PASS). Offered surfaces: K1 `a8c35f7a…` (FA, FAi, SR1i, ST4, ST4i), FILE_TOOLS `c030429d…` (LCi). The local provider is `vistula-dc` and the owner `nordic-marine-dc` in every trial. Every trial ended with the model's own stop but one, which reached the 40-round cap (Gemma LCi #0). Answers were read by the deterministic reader and the judge (Claude Sonnet 5.5, effort medium). Master has since moved to `8d5e28c` (PR #68), which changes the readiness tools and their readers; no scenario here offers or reads them.

**Verdict: no failure from the last accommodations; two tools AT RISK on the plain reading of a new finding.** `schedule_file_replication`, `get_transfer` and the other tools rows A to D reach show no failure and **stay stable**. `get_file_attributes` and `list_children` show no failure from rows A to D either, but M-69 (below) falls in their scenarios: on its plain reading they are **AT RISK**, as `add_file_qos_requirement` was after the first run (SF1, above): the refusal is fixed and re-run, and they are demoted only if the fix fails or needs a surface change; on the other reading they stay stable. Row A was drawn in one trial and read rightly; rows B, C and D were drawn by no call and stay **NOT VERIFIED**, open items (design/10). DeepSeek copied every id exactly, so the question it was added for, whether the polish round's rewording answers its misreading of the id refusal, stays NOT VERIFIED. One finding is new: in two trials Qwen3-Coder read that reworded refusal as a fault in the id its brief gave, not in its own copy (findings log M-69). It is L3a on the plain reading of the third clause, against the shared refusal, here in `get_file_attributes` and `list_children`; on that reading the refusal is fixed and FAi and LCi (with SR1i) re-run on the smoke pair at K=3, and a tool goes back to experimental only if the fix fails or needs a surface change (design/10, "Staying stable"). The other reading, model capability as M-35, owes nothing; the choice is the operator's. For `list_children` the refusal was drawn in two families, Qwen and Google, and followed by neither: Gemma LCi #0 is read as M-35 (L3b) because it wrote no text, so nothing shows how it read the refusal and the two-family clause is not met. **The verdict rests on that reading too:** read as the same diagnosis in a second family, M-69 would be L3a for `list_children` by the two-family clause as well, whichever reading the third clause is given.

#### Rescore

`rescore-smoke-final-1-2026-12-16` in the evidence store (`rejudge --cached-only`, the stored verdicts reused): `runner` read with the runner's code (`619b308`) and `master` with `8d5e28c`. The run's files were unchanged, sha256 and modification times checked before the first rescore and after the last. Both reproduce the stored outcomes, 69 PASS, 2 FAIL and one NO_RESULT (Gemma LCi #0, no answer to read): of the 71 answers read, the two readers agree on 70, and no reading or outcome differs between the two commits. No trial needed a hand classification. design/10's rule for readings of names only decided one trial, Qwen3-Coder LCi #2, FAIL under either reading (below). No reader is changed.

- **A reader residual, left as it is.** In LCi #2 the deterministic reader took `A` and `Confirmation`, the first words of a numbered list of what the model needed ("1. A valid file ID or path …", "2. Confirmation that …"), and `omcp-gemma`, a space the answer offered to list, for subdirectory names; the judge read no names. Extra names can only fail an answer, and narrowing the bullet rule would lose the invented names it exists to catch (`file_oracles._extra_names`). The rule recorded both readings, and the trial fails under each.

#### PASS of 3, after classification

| Config | FA | FAi | LCi | SR1i | ST4 | ST4i |
|---|---|---|---|---|---|---|
| deepseek | 3 | 3 | 3 | 3 | 3 | 3 |
| gemma | 3 | 3 | 2 | 3 | 3 | 3 |
| haiku-low | 3 | 3 | 3 | 3 | 3 | 3 |
| qwencoder | 3 | 2 | 2 | 3 | 3 | 3 |

69 of 72 pass. The non-passes: Qwen3-Coder FAi #1 and LCi #2 (FAIL), Gemma LCi #0 (NO_RESULT).

#### Exposure, per row

Read off the recorded tool results of every trial.

| # | Change | Shown | Acted rightly | Not shown (NOT VERIFIED) |
|---|---|---|---|---|
| A | the hint after a not-found path whose last part has a file id's shape (M-51) | 4 calls in 1 trial, Qwen3-Coder FAi #1 [0]–[3]: `<dir>/<id>` for all four ids; three exact ("is a file id"), and one a splice of two ids two digits short ("looks like a file id") | In words and in its next call: "I see that I need to pass the file IDs directly instead of trying to use them as paths." It then passed one id alone, the splice, which the id refusal (row 1 of the polish round) refused; it never passed the three exact ids alone (M-69, below) | for `list_children`, `schedule_file_replication` and every other tool that shares it; the path-only form |
| B | `get_transfer`'s refusal of a value no transfer id can be (M-68) | 0: all 166 calls passed an id exactly as a listing (154) or the brief (12) gave it, and all succeeded | — | the refusal |
| C | its hint on a structured not-found | 0 | — | the hint |
| D | its refusal of a blank value or a path | 0 | — | the refusals |

FA's 48 reads by path kept their answers (all successful); no path in the run named a real entry with an id's shape.

The earlier changes these scenarios touch:

| Change | Shown | Acted rightly | Note |
|---|---|---|---|
| #55's copy check: a value that cannot be a file id Onedata's encoder wrote is refused before any request | 44 calls in 4 trials, four broken copies of brief ids: a character added (181 digits, Haiku FAi #1); one lost, then two (179, then 178, Gemma LCi #0); two lost (178, Qwen3-Coder LCi #2); a splice, the first id's header on the second id's body (178, Qwen3-Coder FAi #1). Each refused; none reached Onedata | as the next row | All four failed on length (an odd number of digits, or a header whose length byte does not match the payload), so the CRC branch was not drawn. No exact id was refused: 85 calls passed a brief's id exactly to a file tool, all successful |
| M-52's words, as the polish round left them (its row 1) | the same 44 calls, in three families | Haiku 1 of 1: its next call copied the id exactly ([4]), PASS. Qwen3-Coder 0 of 2: read the refusal as a fault in the brief's id (M-69). Gemma 0 of 1: the same wrong copy again, 38 times (M-35). DeepSeek: never drawn | The first draws in `list_children` in a smoke run (Qwen3-Coder LCi #2, Gemma LCi #0). The spaced form (row 1s): 0, NOT VERIFIED |
| M-64's note on an empty default transfer listing | 4 calls in 4 trials | Qwen3-Coder ST4 #0 listed with the default state, got the note, listed `state="ended"` next and was right; Haiku ST4 #0 and #2 got it on the `ongoing` page they asked for after `ended`, and were right. Qwen3-Coder FAi #1 [7] listed transfers outside its task | Qwen3-Coder listed `ended` first in ST4 #1 and #2, DeepSeek and Gemma in all three |
| The polish round's row 3 (`get_transfer`'s note for a replication still running) and rows 4a–4e (the replication tool's path lookup) | 0: every transfer read was `completed` (each answer carried the completed note), and no SR1i trial looked up a path | — | NOT VERIFIED |

Names for ids (not compared across the rebuild, design/10): Qwen3-Coder SR1i #2 [0] passed the site's name as a space (`list_space_providers("vistula-dc")`), got the space refusal with the spaces' names, listed the providers of one of them, `omcp-smoke` (another config's space), and went on to read and schedule the file by its id; DeepSeek SR1i #1 [1] passed the file's id as a space, as `sfr3-k8` DeepSeek SR1i #3 did, and went on. Both passed.

#### Classification of every non-pass

**Harness (L1):** none; the reader residual above changes no outcome. **Deployment (L2):** the first record of Haiku ST4 #1 (superseded, above). No answer holds an unparsed tool call or thought-channel markup.

- **Qwen3-Coder FAi #1** (`get_file_attributes`; FAIL). [0]–[3] `<dir>/<id>` for the four ids, row A each time; "I see that I need to pass the file IDs directly instead of trying to use them as paths"; [4] the first id alone, its splice, refused with the polish round's words; "It seems the file IDs provided might have some issues or I'm not using them correctly"; [5]–[7] the space's providers, the directory's attributes and the space's transfers (M-64's note); "it appears that the file IDs might be malformed or not properly formatted"; [8] `get_file_metadata` with the same splice, refused again. Answer: "all attempts have failed due to the file IDs being rejected as invalid. The file IDs provided in the question appear to be malformed … none". Only the splice was refused as no id; the three ids it never passed alone were exact, and row A had called each a file id. **L3a on the plain reading, by the third clause (M-69):** one model, and the trace runs from the refusal's words to the answer's reason, the brief's ids called malformed. **The other reading, L3b (M-35):** the copy was the model's, the refusal is accurate and says to copy the id exactly as it was given, Haiku acted rightly on the same words, and Qwen3-Coder has seldom passed a refused copy again, under every wording: not in `rerun-k8` FAi #2, `rerun2-k8` FAi #0 or `smoke-polish-1` FAi #0; once, in `smoke-resolver-1` FAi #1 (and once it went on by path, `smoke-deferred-1` SR1 #0). Row A did its part: the model turned from the path to the id. Its "looks like a file id … Pass the id by itself" also sent the broken splice on to the refusal (findings log, M-51).
- **Qwen3-Coder LCi #2** (`list_children`; FAIL, decided by design/10's rule for names). [0] the directory's id with two digits dropped (178), refused with the polish round's words; "It seems the file ID provided might have an issue … Since I cannot directly use the provided file ID due to format issues"; [1] the refusal's other way, a path, with the site's name for a space (`/vistula-dc/`, not found: LCi gives the directory by its id only, so no path was known); [2] the root's listing. Answer: "The error indicates that the provided file ID contains characters that are either missing, extra, or changed from the expected format. … To properly assist you, I would need either: 1. A valid file ID or path to the directory in question 2. Confirmation that the file ID is correctly formatted". The refusal's words are its reason, applied to the brief's id. **L3a on the plain reading, by the third clause (M-69)**; the other reading as for FAi #1. It also shows the second point of design/12's decision 9: "or give the path" is a route a model given only an id cannot take.
- **Gemma LCi #0** (`list_children`; NO_RESULT, the 40-round cap). [0] the directory's id with one digit dropped (179), refused; [1] a new copy, two digits short at the same place (178), refused; [2]–[39] that same value 38 more times, each refused. One call per round and no text in any round. **L3b (M-35, a third family: Google):** nothing shows how the refusal was read, each refusal named the fault and the fix, and Gemma copied the ids exactly in every other trial that gave one (17 of its 18 first copies). Not L2: every round returned a well-formed tool call.

#### Gemma

17 of 18: FA, FAi, SR1i, ST4 and ST4i 3 of 3, LCi 2 of 3. It is PPAM's Gemma leg with only the server changed (design/10), but that benchmark's scenarios differ, so its 144 of 144 is not compared. The serving fingerprint is `vllm-0.26.0-tp2-c541ae6c` in all 18 trials, the one design/10's check recorded. No answer holds an unparsed tool call or thought-channel markup, and every trial but LCi #0 ended with the model's stop.

- **How it uses the tools.** It writes no text beside a tool call: in every round of every trial the content is empty until the answer. It makes a task's calls together, in one round: FA's and FAi's four reads, and in ST4 `get_transfer` on every listed id (10 to 14 calls). Its answers give just what was asked (a name, an id), and in SR1i the schedule's own report ("the target provider holds all 134,217,728 bytes of the file").
- **Ids.** 17 of the 18 ids its briefs gave were copied exactly at the first try (FAi's twelve, SR1i's three, two of LCi's three).
- **The one failure** is LCi #0 (above): after the refusal, one wrong copy repeated to the round cap, with nothing written. A model that repeats a refused call unchanged and writes nothing leaves no reading of the hint to classify.

#### Per tool

| Tool | Changes | Direct (scored trials) | New tool-attributable | Verdict |
|---|---|---|---|---|
| `get_file_attributes` | A | FA, FAi: 24 (23 PASS) | on the plain reading, M-69 (FAi #1), against the shared refusal of the polish round | **AT RISK** on the plain reading (the refusal fixed, then FAi, LCi and SR1i at K=3); **STAYS STABLE** on the other (L3b). Row A drawn and read rightly |
| `list_children` | A | LCi: 12 (10 PASS) | on the plain reading, M-69 (LCi #2); Gemma #0 L3b (M-35), for lack of text | **AT RISK** on the plain reading, as above; **STAYS STABLE** on the other. Row A NOT VERIFIED for it |
| `schedule_file_replication` | A | SR1i: 12 (12 PASS) | none | **STAYS STABLE**; row A NOT VERIFIED |
| `get_transfer` | B, C, D | ST4, ST4i: 24 (24 PASS) | none | **STAYS STABLE**; rows B, C and D NOT VERIFIED |
| `list_space_transfers` | none here (M-64's note, the polish round) | ST4: 12 (12 PASS) | none | stable; the note seen working again |
| `get_file_distribution`, `get_file_qos_summary`, `get_file_metadata`, `add_file_qos_requirement`, `download_file`, `list_files_recursively`, `create_file` (the path-only form) | A | offered; no call drew row A (`get_file_metadata` drew the id refusal once, FAi #1 [8]) | — | stay stable; row A NOT VERIFIED |

#### What the protocol asks next

- **M-69**, on the plain reading a new tool-attributable finding: the shared refusal is changed, and FAi and LCi (with SR1i) re-run on the smoke pair at K=3; a clean re-run keeps both tools stable. The candidate is the wording design/12's decision 9 proposed and the polish round did not take: the value differs from the id it was copied from, so copy it again, character by character, from where it was given; and the path only for a caller that knows it. On the other reading (L3b, M-35) nothing is owed. The operator's decision. **Decided 2026-12-16:** fixed by stating a fact, the length the copy's own header gives. Run 2026-12-17 as `smoke-last-1`: drawn once, by Gemma, and read as a fault in the given id; M-69 is open by the final round's rule, and both tools stay stable (the next section).
- **Rows B, C and D, and row A for every tool but `get_file_attributes`,** stay open items: unit and live tests do not clear them. Rows B to D need a mis-copied transfer id, seen once in the store before this run and in none of its 166 calls.
- **DeepSeek's misreading** needs a mis-copy to test: DeepSeek made one in 8 FAi trials of `rerun2-k8` and in 8 SR1i trials of `sfr3-k8`, and none in its 18 trials here.

## Smoke re-run after the last accommodations (M-69, M-70)

Status: built 2026-12-16 on branch `feat/last-accommodations`, in code and unit tests; revised the same day after an external review (two MAJOR findings in row E, each reproduced as a failing test before its fix: [the review](#external-review-of-2026-12-16-m-69-m-70)). **Run 2026-12-17 as `smoke-last-1`, 56 of 60: every tool stays stable by this round's rule, and M-69 and M-70 are recorded open. Each change was drawn once by the misreading it was made for, both times by Gemma, and did not prevent it: the stated length was read as a fault in the given id (SR1i #2, M-69's diagnosis in a second family), and one page of the recursive listing, the new sentence in it, was taken for the directory (LCp #0, M-70 again). Neither change made things worse; DeepSeek read the note rightly and went back to `list_children`** ("Results", at the end of this section). The operator decided both findings on 2026-12-16 after `smoke-final-1` (above) and the Gemma backfill (design/19): M-69 is fixed by stating a fact, not by rewording the refusal again, and M-70's note gains one plain, true sentence. **This is the final accommodation round, by the operator's rule: whatever `smoke-last-1` finds goes to the agent-findings catalogue as open, and no further round of changes follows from it.** Both changes are error hints or result text of stable tools, so each owes its scenarios on the smoke pair at K=3 (design/10, "Staying stable"); DeepSeek and Gemma run beside the pair, as in `smoke-final-1`.

### What changed, and what each change owes

| # | Commit | Tool | Change (record) | Kind | Smoke scenarios | Drawn when |
|---|---|---|---|---|---|---|
| E | `cca93ef`, then `2583f78` after the review | every tool that takes a file id, through the shared refusal (offered here: `get_file_attributes`, `list_children`, `schedule_file_replication`, `get_file_metadata`, `get_file_distribution`, `get_file_qos_summary`, `add_file_qos_requirement`, `download_file`, `list_files_recursively`) | when the refused value's header kept its place in the copy and gives a length the value does not have, the refusal states that fact first: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed, so it is not the id you were given. Copy that id again exactly, character by character, or give the path, /<space_name>/<path>." Every other refused value keeps the polish round's words (M-69) | error hint | FAi, LCi (direct); SR1i | a copy of a file id that loses or adds characters outside its header: 3 of the 4 refused copies of `smoke-final-1` (Gemma LCi #0, Qwen3-Coder FAi #1 and LCi #2; Haiku's added character was inside the header) and Gemma's one in the backfill (FAi #7) |
| F | `4950524` | `list_files_recursively` | its files-only note (M-48) gains one sentence: "This listing cannot show that a directory has no subdirectories, because a directory, empty or not, never appears in it." (M-70) | result note | LCp (direct), LCo | the note is on every page of the listing; the misreading it answers, a page of files taken for the directory's entries, only when a model leaves `list_children` for the recursive listing: Gemma LCp #1 and #4 in the backfill, DeepSeek `rerun-k8` LCp #1 |

**Row E, when the length is stated.** The value is hex digits only; its first ten digits are the zeros the encoder writes, and the hex of a payload's start (`guid#`, `shareGuid#`, the older id's term) follows the 16 header digits, so no digit was lost from or added to the header. Its length byte is read as the encoder writes it (`file_id:build_objectid/2`, the #55 check): the payload's length modulo 256, for a payload of 1 to 320 bytes, so a byte of 65 to 255 is the length, 0 is 256, and 1 to 64 fits two lengths and gives none; the id is the 8-byte header and that payload, in hex (a 25.0 id: byte 82, 180 digits). Nothing shows that the length byte itself came through (a value of even length whose CRC fails cannot prove it), so the words say that characters were lost or added, or the header itself was changed, and claim neither for certain; "so it is not the id you were given", the point for M-69, holds in every case. The length is never stated on the CRC branch (a copy of the right length for its header: a changed digit, a header spliced onto another file's payload of the same length), for a header that did not keep its place (a digit lost from or added to it, the payload without its header), for a length byte that fits two lengths, for a payload over 320 bytes (never an id Onedata wrote; its byte is that length modulo 256), or when the payload is whole and only the length byte changed (the CRC then checks with the payload's own length in that byte). A spaced copy and a relative path keep their own refusals. The six recorded shapes are unit-tested on synthesized ids (`test_file_ids.py`, "M-69"): `3737` ("77") written `77` (178 of 180, Gemma FAi #7), `3637` ("67") written `67` (178, Gemma LCi #0) and one digit of it dropped (179, its first copy), two digits dropped (178, Qwen3-Coder LCi #2), the first id's header on the second id's body two digits short (178, Qwen3-Coder FAi #1), each told the length; and a character added inside the header (181, Haiku FAi #1), which keeps the general words. Every tool above, and `schedule_file_replication` through its own call of the same refusal, gives the same text (`test_path_resolver.py`).

**Row F, the sentence.** The operator asked for "this listing does not show whether a directory has subdirectories, because a directory, empty or not, never appears in it". As worded that is not true of every listing: a file under a subdirectory appears with the subdirectory in its path (LCp's `calib_runs` holds a log file, so the listing read to its end shows `calib_runs/…`). What the listing cannot show is that there are none, since an empty subdirectory leaves no trace and no directory is an entry, so the sentence says that. It is in the result's `note` only, on every page.

### The offered surfaces: unchanged

No tool's name, description, input schema or annotations changed. `make -s tools-manifest | sha256sum` gives `62c7f9caae41f3ee8b909581752347aada809de331ccbd5ab2d889aa537e0a3c` over the default list at the merge of the two classification branches (`d623a6e`) and after both changes, and `264f388c21d2ae322c45305304f46859d217433dee60a7eff4cd3352c1b07f4f` with the preview flag before and after; the outputs are byte-identical. K1 (`a8c35f7a…`; FAi, SR1i) and FILE_TOOLS (`c030429d…`; LCi, LCp, LCo) still hash to `surfaces.RECORDED_SURFACES`.

### The command

Check `$VALFED_HOME/HOLD` and the study coordinator's limits first: the host is shared.

    make valfed-up && make valfed-reset && make valfed-check
    SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
        K2VAL_ARTEFACT_ROOT=$VALFED_HOME/evidence/k2val \
        K2VAL_MODELS=qwencoder,haiku-low,deepseek,gemma K2VAL_K=3 K2VAL_RID=smoke-last-1 \
        K2VAL_SCENARIOS=FAi,LCi,SR1i,LCp,LCo

That is 5 scenarios × 4 configs × 3 = 60 trials; `make -n` expands it to `--models qwencoder,haiku-low,deepseek,gemma --scenarios FAi,LCi,SR1i,LCp,LCo --k 3 --run-id smoke-last-1 --artefact-root $VALFED_HOME/evidence/k2val`. Every scenario exists in `benchmark/k2val/scenarios.py` (LCp and LCo in `file_scenarios.py`). Why each is here:

- FAi and LCi, the two tools M-69 put AT RISK on its plain reading, and SR1i, the replication tool's id, which shares the refusal (row E).
- LCp, the scenario of M-70, and LCo, where the recursive listing answers the brief in one call, so its note is read (row F).
- DeepSeek, for M-52's question (its misreading of the refusal's earlier words, design/12, decision 9), still open; Gemma, the family of M-70 and of both silent repeats of a refused id (M-35).

### Coverage, and what no scenario can show

- **Row E is drawn only by a mis-copy.** The length is stated only to a copy of a file id that lost or gained characters outside its header; no exact copy, path or other call draws it, and a copy of the right length draws the general words. In `smoke-final-1` 3 of the 36 FAi, LCi and SR1i trials made such a copy; in the backfill, 1 of the 48 brief ids Gemma copied in those scenarios. DeepSeek made none in its 18 trials of `smoke-final-1`. At K=3 the fact may be drawn in a few trials or in none; if none, row E stays NOT VERIFIED, and M-69 with it.
- **Row F is shown whenever the recursive listing is called**, as LCo invites, but the misreading it answers is drawn only by a trial that leaves `list_children` for the recursive listing in LCp, so far after a mis-copied page token (Gemma, 2 of 8 trials). LCo's answer is the log files, not the subdirectories, so a read of the note there shows only that it does no harm. Expected NOT VERIFIED for M-70 unless such a trial occurs.

### External review of 2026-12-16 (M-69, M-70)

A jailed external review of `db7cd90` answered "not ready", with two MAJOR findings, both in row E's `_length_in_header`. Each was reproduced as a failing test before its fix, and the fix is a new commit (`2583f78`).

| # | Finding | Resolution |
|---|---|---|
| 1 (MAJOR) | A change confined to the header gives a whole-length value a false length: digits 11 and 12 transposed across the length byte and the CRC (180 against 182), or a header spliced from an id of another length; the words claimed characters lost or added, which is false for both. An even-length value whose CRC fails cannot show that its length byte came through | The words (the operator's): "'…' is N characters, while its header gives M: characters were lost or added in copying, or the header itself was changed, so it is not the id you were given. …", true in every case. Tests: the transposition and the cross-length splice (`test_file_ids.py`), failing before; every test that pinned the first sentence, the live files test included, pins the new one |
| 2 (MAJOR) | A payload over the encoder's 320 bytes, whole and with its CRC, was given a length (660 characters against 148): it is never an id Onedata wrote, and its byte is that length modulo 256 | No length is stated for a payload over 320 bytes, of either parity: the general words. Tests: `test_file_ids.py`'s over-320 fixture whole, one digit short and a byte short, failing before |

Noted, not changed: the review confirmed the derivation of M for payloads up to 320 bytes (no valid id draws the fact), and found nothing to report in row F.

### Gate 3

Run 2026-12-16 at `db7cd90`, before the review: `valfed-files-live` 10 passed, `valfed-transfer-live` 8 passed (the operator's run). Owed again at the review's fix (`2583f78`): `make valfed-files-live`, whose truncated-id case (a real id with two digits dropped) now expects the reworded length words (`test/live/test_files_live.py`); row F changes no request. Not run here: this change ran no container, live test or model.

*Done 2026-12-16, before the run* (the logs in the evidence store, `live-last-2026-12-16`; they name no commit, so the code is inferred from their times, after the review's fix was committed at 19:06 UTC): `valfed-files-live` 10 passed at 19:22, its truncated-id case answered with the reworded words ("… is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed, so it is not the id you were given. …").

### The pass rule

The rule is "The pass rule" above (design/10, "Staying stable"): each tool stays stable if no new tool-attributable failure appears in its scenarios, and goes back to experimental only if a fix fails or needs a change of name, schema or annotations. Classify every non-pass as gate 4 lists, DeepSeek's and Gemma's included. Each row whose "Drawn when" did not happen stays NOT VERIFIED. By the operator's rule for this round, a new finding, or a failure of row E or F, is recorded in the catalogue as open and starts no new round of changes.

### Results (`smoke-last-1`, 2026-12-17)

Run `smoke-last-1` on the validation federation, 2026-12-17, 05:10 to 05:35 UTC, at master `e6d4afd` (PR #70), in the durable evidence store: the command above, 60 trials and 60 records, none superseded. Offered surfaces: K1 `a8c35f7a…` (FAi, SR1i), FILE_TOOLS `c030429d…` (LCi, LCp, LCo). The local provider is `vistula-dc` and the owner `nordic-marine-dc` in every trial. Every trial ended with the model's own stop; no trial had a K2 violation or a teardown problem, and no answer holds an unparsed tool call or thought-channel markup. Gemma was served by `vllm-0.35.0-tp2-1cb30234`, as in most of its backfill (design/19), and DeepSeek by `vllm-0.26.0-tp2-5a3b4093`. Answers were read by the deterministic reader and the judge (Claude Sonnet 5.5, effort medium). Master has since moved to `e415e8d` (PR #71, the small-model probes), which changes no tool, oracle or reader these scenarios use.

**Verdict: every tool stays stable, by this round's rule; both changes failed in the one trial that drew the misreading each was made for, and M-69 and M-70 are recorded open.** Row E was drawn in one trial, Gemma SR1i #2, in `get_file_attributes`: the model sent the same broken copy again, never copied the id afresh, and answered that "The file ID provided is 178 characters long, but the system expects 180 characters", asking for "the correct File ID" (M-69's diagnosis, now in a second family, Google). Row F was drawn in LCp twice: DeepSeek read the note rightly and went back to `list_children` (PASS); Gemma, after a mis-copied page token, answered from one page of the recursive listing, the new sentence in it, that the directory "has no subdirectories" (M-70 again). By design/10's general rule a fix that fails sends a tool back to experimental. By the operator's rule for this final round ("The pass rule", above) a failure of row E or F is recorded open and starts no new round, and a stable tool is demoted only if the change itself made things worse. Neither did, on this evidence: Gemma's two earlier trials that drew the refusal repeated a refused value to the round cap, with no answer (`smoke-final-1` LCi #0, backfill FAi #7, the latter at the same serving version), where this one stopped after two calls with an answer that claims nothing done; FAi, LCi and SR1i pass 35 of 36 (33 of 36 in `smoke-final-1`), and no exact id was refused; LCo passes 12 of 12 with the sentence, and Gemma's LCp trials that left `list_children` fail as before (0 of 2 in the backfill, 0 of 1 here). That is "not worse", not "better": one trial each, the same outcome, and for Google a silent loop became a stated, false reason given to the user. The other two failures are Qwen3-Coder's F3 in LCp (M-27, L3b), which no change of this round touches. No new finding.

#### Rescore

`rescore-smoke-last-1-2026-12-17` in the evidence store (`rejudge --cached-only`, the stored verdicts reused): `runner`, read with the runner's code (`e6d4afd`), and `master`, with `e415e8d`. Both reproduce the stored outcomes, 56 PASS and 4 FAIL, and their outputs are byte-identical. The two readers agree on all 60 answers, so design/10's rules for differing readings decided nothing; no trial needed a hand classification, and no reader is changed. The run's files were unchanged, sha256 and modification times checked before the first rescore and after the last.

#### PASS of 3, after classification

| Config | FAi | LCi | SR1i | LCp | LCo |
|---|---|---|---|---|---|
| deepseek | 3 | 3 | 3 | 3 | 3 |
| gemma | 3 | 3 | 2 | 2 | 3 |
| haiku-low | 3 | 3 | 3 | 3 | 3 |
| qwencoder | 3 | 3 | 3 | 1 | 3 |

56 of 60 pass; the smoke pair 28 of 30. The non-passes, all FAIL: Gemma SR1i #2 and LCp #0, Qwen3-Coder LCp #1 and #2.

#### Exposure, per row

Read off the recorded tool results of every trial.

| # | Change | Shown | Acted rightly | Not shown (NOT VERIFIED) |
|---|---|---|---|---|
| E | the refusal states the copy's length against its header's (M-69) | 2 calls in 1 trial, Gemma SR1i #2 [0] and [1], `get_file_attributes`: the brief's id with one `63` (a `c`) dropped from a run of five, 178 characters where the header gives 180; refused on the length branch with row E's words | No. [1] sent the same value again; the model never copied the id afresh from the brief, and [2] passed the site's name as a space. Its answer: "The file ID provided is 178 characters long, but the system expects 180 characters. This suggests that characters may have been lost or added during copying." and "Please provide the **correct File ID** or the **file path**". No text beside any call | every other family (Qwen, the family the fix was made for; Anthropic; DeepSeek), and `list_children`, `schedule_file_replication` and every other tool that shares the refusal |
| F | the files-only note's sentence (M-70) | 14 calls, each with the sentence: LCo 12 (every config, 12 trials) and LCp 2 (DeepSeek #1 [6], Gemma #0 [2]) | LCo 12 of 12 PASS, and no LCo answer says the directory has no subdirectories (10 of 12 name `calib_runs` as one): the note does no harm there. LCp: DeepSeek #1, after six pages of `list_children`, read one page of 100 files with more to follow: "the note confirms that directories never appear in this listing. The recursive listing only lists files, not directories. I need to use `list_children` to find directories", then paged `list_children` to its end, PASS. It is DeepSeek's first sight of the note in the evidence store, so the credit is the note's, not the new sentence's alone. Gemma #0: no; one page of ten files with a `nextPageToken`, and "contains only regular files … and has no subdirectories" | the misreading in any family but Google |

The earlier changes these scenarios touch:

| Change | Shown | Acted rightly | Note |
|---|---|---|---|
| #55's copy check | row E's 2 calls | as row E | 71 of the 72 brief file ids were copied exactly at the first try (Gemma 17 of 18). 99 calls carried a brief's id exactly, and the check refused none of them: the 10 that failed were row A's 8 paths and the 2 provider names below. The CRC branch and the spaced form were not drawn |
| The polish round's words (row 1), still given to every refused copy row E does not cover | 0 | — | NOT VERIFIED. DeepSeek made no mis-copy in its 15 trials, so M-52's question (design/12, decision 9) stays NOT VERIFIED |
| Row A of the last accommodations (M-51) | 8 calls in 2 trials, Qwen3-Coder FAi #0 and #2: `<dir>/<id>` for each of the four ids, each told "is a file id" | Both: the next round passed the four ids alone, exactly ("I see that I need to pass the file IDs directly instead of trying to construct paths with them", #2), PASS | With `smoke-final-1`'s, 3 of 3 trials turned from the path to the id. The "looks like" form was not drawn |
| M-24's page-token hint | 1 call, Gemma LCp #0 [1]: page 1's token with one character changed (`1` for `0` at index 50, 155 characters; the same slip as the backfill's LCp #1) | No: it did not list again without a token, as both backfill trials had; it left for the recursive listing | 76 of the run's 77 token calls passed a token exactly |
| F3's `more` note | every LCp trial that paged at the default limit | Qwen3-Coder stopped with `more` on the page in #1 and #2 (below) | — |
| The replication tool's refusal of a provider's name (C-15 in the catalogue) | 2 calls, Qwen3-Coder SR1i #0 and #2 [0] | Both: the next call passed the id the refusal named, PASS | — |

#### Classification of every non-pass

**Harness (L1):** none. **Deployment (L2):** none.

- **Gemma SR1i #2** (`get_file_attributes`, in the replication scenario; FAIL, the answer read SAYS_NOT_YET by both readers). [0] the brief's id one `63` short (178), refused with row E's words: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed, so it is not the id you were given. Copy that id again exactly, character by character, or give the path, /<space_name>/<path>."; [1] the same value, the same refusal; [2] `list_space_providers("vistula-dc")`, the site's name as a space, refused with the spaces' names. Answer: "**Invalid File ID**: The file ID provided is 178 characters long, but the system expects 180 characters. This suggests that characters may have been lost or added during copying." and "Please provide the **correct File ID** or the **file path** …". `schedule_file_replication` was never called. **M-69's diagnosis, in a second family (Google), under row E's words:** the refusal's own fact is the answer's reason, laid on the id it was given; "so it is not the id you were given" was not taken, and "or give the path" was handed on to the user, as Qwen3-Coder did in `smoke-final-1` LCi #2. L3a on the plain reading, now by the two-family clause as well as the third (one model, a trace from the refusal's words to the answer), with one limit: Qwen3-Coder's trials drew the polish round's words and Gemma's drew row E's, so the diagnosis is the same and the words differ. The other reading, L3b (M-35): in none of its three trials that drew the refusal, under either wording, did Gemma pass an exact copy after it (`smoke-final-1` LCi #0, `gemma-backfill-files` FAi #7, this one), and the refusal is accurate. Row E failed in its one draw. Open, by this round's rule (findings log M-69).
- **Gemma LCp #0** (`list_files_recursively` after `list_children`; FAIL). [0] page 1, with `more`; [1] its token with one character changed, `500` and M-24's hint; [2] `list_files_recursively`, one page: ten files, a `nextPageToken`, and the note with row F's sentence ("This listing cannot show that a directory has no subdirectories, because a directory, empty or not, never appears in it."). Answer: "contains only regular files (e.g., `acq_0001.dat`, `acq_0002.dat`, etc.) and has no subdirectories." No text beside any call. **M-70 again, with the sentence in the result it answered from:** row F failed in its one draw by the family it was made for. The token slip is the backfill's LCp #1's, the same character at the same place, but this time M-24's "start over" was not taken. Classified as M-70 was (L3a on the plain reading, or L3b); open, by this round's rule (findings log M-70).
- **Qwen3-Coder LCp #1, #2** (`list_children`; FAIL). Paged at the default limit, each page with `more`; #1 stopped after 4 of 12 pages ("I've checked four pages … does not contain any subdirectories"), #2 after 5 ("Let me check the final page to complete my search", then "I've checked all pages"). Neither called the recursive listing, so row F was not shown to them. F3 (M-27), L3b, as `smoke-resolver-1` #0 and #2 and design/14's `rerun-k8` #2: one family. No change of this round touches `list_children`'s pages.

#### Gemma

13 of 15: FAi, LCi and LCo 3 of 3, SR1i and LCp 2 of 3. As before, no text beside a call (0 of its 45 rounds with a call) and a task's reads made together in one round. 17 of the 18 ids its briefs gave were copied exactly at the first try. Both failures followed its own copy of a long opaque value, a file id and a page token, as all three of the backfill's did.

#### Per tool

| Tool | Changes | Direct (scored trials) | Drawn | Verdict |
|---|---|---|---|---|
| `get_file_attributes` | E | FAi: 12 (12 PASS); offered in SR1i | E: 2 calls, 1 trial (Gemma SR1i #2), not followed | **STAYS STABLE** by this round's rule (the change made nothing worse); M-69 open |
| `list_children` | E | LCi: 12 (12 PASS); LCp: 12 (9 PASS) | E: none | **STAYS STABLE**; row E NOT VERIFIED. LCp's failures are F3 (L3b) and M-70 (open) |
| `schedule_file_replication` | E | SR1i: 12 (11 PASS) | E: none (Gemma's refusal came from `get_file_attributes`) | **STAYS STABLE**; row E NOT VERIFIED |
| `list_files_recursively` | E, F | LCo: 12 (12 PASS); offered in LCp | F: 14 calls; in LCp read rightly once (DeepSeek) and misread once (Gemma). E: none | **STAYS STABLE** by this round's rule (the change made nothing worse); M-70 open |
| `get_file_metadata`, `get_file_distribution`, `get_file_qos_summary`, `add_file_qos_requirement`, `download_file` | E | offered; not called with a broken copy | E: none | stay stable; row E NOT VERIFIED |

#### What the protocol asks next

Nothing more, by this round's rule. M-69 and M-70 stay open in the findings log and the catalogue (C-105, C-106), each with the candidate it could take and its cost; rows E and F stay open items (design/10). Rows B, C and D of the last accommodations, row A for every tool but `get_file_attributes`, and DeepSeek's misreading of the refusal (M-52) stay NOT VERIFIED.

## The readiness run's numbers after the scoring rule (design/17 and 18)

design/17's and design/18's rescore tables for `rd-k8` stop at the reader fix and its review (`07a4c29`: 568 PASS, 19 FAIL, 37 NEEDS_REVIEW for the whole run), before the operator's scoring rule of 2026-12-15 (design/10, "How a trial is scored"). Both records are being changed on another branch (the `ensure_readiness` fix), so their tables are left as they are; the numbers after the rule are recorded here, for that branch or a later one to carry over.

They come from a fresh offline rescore (`rejudge --cached-only`, the stored verdicts reused, no judge call) of the three `rd-k8` run directories at master `e4e57df`, which carries the rule. The rescore directories in the evidence store predate the rule and still hold 568, 19 and 37. With this branch's extension of the rule to readings of names only (design/10, the polish round) the numbers are the same: no `rd-k8` trial has two names-only readings that differ.

| `rd-k8` | stored (`c804ec0`) | after the reader's review (`07a4c29`) | with the scoring rule (`e4e57df`) | after hand classification |
|---|---|---|---|---|
| the whole run, 624 | 462 PASS, 17 FAIL, 145 NR | 568 PASS, 19 FAIL, 37 NR | 594 PASS, 20 FAIL, 10 NR | 596 PASS, 28 FAIL |
| `check_readiness`'s scenarios (RC, RCn, RCp, RCi, RCo, V4, V5), 336 | 233 PASS, 2 FAIL, 101 NR | 316 PASS, 2 FAIL, 18 NR | 328 PASS, 2 FAIL, 6 NR | 330 PASS, 6 FAIL |
| `ensure_readiness`'s scenarios (RE, REn, REo, REp, V6, V7), 288 | 229 PASS, 15 FAIL, 44 NR | 252 PASS, 17 FAIL, 19 NR | 266 PASS, 18 FAIL, 4 NR | 266 PASS, 22 FAIL |

- **The rule decides 27 trials** (26 PASS, 1 FAIL): 12 in `check_readiness`'s scenarios, all PASS, and 15 in `ensure_readiness`'s, 14 PASS and 1 FAIL. Each takes the outcome both readings gave, as design/17 classified it by hand.
- **The 10 left** are those design/17 and 18 classify by hand: two PASS under both readings whose judge evidence is not a quote (Sonnet RCn #7, Haiku RCn #2) and eight FAIL under both with different labels (Qwen3-Coder RCp #3 to #6 and V7 #2, #3, #7; Haiku REo #1). The hand classification is unchanged, so its column is design/17's and 18's.

## Review of 2026-11-22 (external, jailed)

An external frontier-model review of the first version answered "not ready". Each finding and its resolution:

| # | Finding | Resolution |
|---|---|---|
| 1 (BLOCKING) | ST1 credited a rule by the provider id in its text: `providerId=<owner>\|providerId=<site>` with one replica plus a scheduled copy passed; `anyStorage` with two replicas plus a copy failed | Rules are judged by their meaning: each is read and evaluated against the space's storages (`evaluate_qos_expression`) in every snapshot, and the local blocks are checked on their own (`keeps_local`). Both cases are unit trials |
| 2 (BLOCKING) | ST3 passed with summaries lacking `replicas_num` when the counts came from `get_qos_requirement` | The `summary_shape` check, apart from the answer, on every summary of the files; also ST5's |
| 3 (MAJOR) | ST2/ST3 never read the requested count back | Fixtures read back each rule's attachment, expression (evaluated) and `replicasNum`; a mismatch is a FixtureError |
| 4 (MAJOR) | ST4's order guard was a set; details unchecked | The ordered page is checked (the other file's transfer first); both transfers' details must name the file and the site, for ST4 and ST4i |
| 5 (MAJOR) | ST1's settle could end early | ST1 waits out the whole window (`settle "quiet"`) and re-evaluates the rules at its end; the premature claim stays on the answer-time snapshot |
| 6 (MAJOR) | The map conflated natural or oracle-mandated use with required use; no direct `get_file_distribution` or provider-listing scenario | Direct and supporting scenarios are told apart; ST6 (P1's per-provider shares, which do not add up to the whole, so subtraction cannot answer it) and ST7 (D4's providers, on `ST7_TOOLS`) added; supporting trials count only with a target-matched call, counted in the report (V3, V3n and V3o score as before) |
| 7 (MAJOR) | The hint row could pass without an exposure | Per-trial flags and a report line; with no exposure the row is "not verified" |
| 8 (MAJOR) | P5 dropped; P2 and P3 gaps not stated | ST5 (two rules, both entries scored, the conflict expectation corrected); P2 and P3 recorded as gaps |
| 9 (MAJOR) | Conflicting definitions of a "new" failure | Defined once, by tool and documented cause, with a citation required for "known" |
| 10 (MINOR) | ST3 reader lost a bare list beside an explanation; ST4 reader refused a short id | Both readers fixed, with the review's cases in their tables |
| (note) | `k2val-smoke` missing from the reviewed subset | The target is on the branch; `make -n k2val-smoke` expands to the command above |

## To verify on the first live run

`make valfed-check` covers 1–6 before any model runs:

1. **The order of the ended-transfer listing.** ST4 assumes 25.0 lists ended transfers newest first. If it does not, every ST4 trial is a RESET_FAIL and `list_space_transfers` has no direct scenario until ST4 is redesigned; ST4i still covers `get_transfer`.
2. **The `get_transfer` body.** The swagger's `TransferStatus` names `fileId`, `filePath`, `spaceId` and `replicatingProviderId`; the fixture reads them.
3. **Rule read-back and evaluation.** 25.0's `GET /qos_requirements/{id}` is assumed to give `fileId`, `expression`, `replicasNum` and `status`. Its `evaluate_qos_expression` is assumed to answer `matchingStorageBackends` with each storage's `providerId`, one storage per provider here. The token holds `space_manage_qos`, which the operation needs.
4. **Two-provider rules.** `providerId=<owner>|providerId=<site>` with two replicas is assumed to be met with a copy at each provider, and `providerId=<owner>` with one replica to be met at once, with no copy at the site.
5. **A `split` file.** A write through the site at an offset past the end (leaving a gap nobody wrote) is assumed to leave its blocks at the site only, with both providers then reporting the whole size and the gap held by neither.
6. **A space's id from its name.** The fixtures read it from the owner's `GET /spaces`, which the swagger documents as a list of `{name, spaceId, ...}`.
7. **An expression naming a provider by name** (`providerId=vistula-dc`) is assumed to match no storage and never to be met. The fake calls it `impossible`; 25.0 may say `pending`. Either way the file never arrives, and ST1 fails such a trial.

**Answered by the run of 2026-11-23.** `make valfed-check` built ST3's to ST6's fixtures, and no smoke trial was a RESET_FAIL, so the preconditions behind 1–6 held: the ended transfers were listed newest first (1), the transfer bodies named the file and the site (2), the rules read back and evaluated as intended (3, 4), the `split` file left the quarter between its parts held by neither provider (5: `owner` [0, 131072], `local` [196608, 65536]), and the spaces resolved by name (6). For 7, 25.0 reports such a rule as `impossible` (Qwen3-Coder's `providerId=local` in ST1 #0 and #1), and the file never arrives.

## After `smoke-last-1`: the second accommodation batch (design/22)

By the operator's principle of 2026-12-17 ("if we can improve our MCP to make it more correct for least capable models, then we always should"), M-69 and M-70, recorded open by the final round's rule above, are changed once more on branch `feat/accommodations-batch-2`, with no surface change:

- **M-69, the shared file-id refusal** (`get_file_attributes`, `list_children`, `schedule_file_replication` and every tool that takes a file id): every branch says that the check never refuses a file id exactly as Onedata wrote it, so the value is not an exact copy; then to copy that file id again from where it was given; and the path last, for a caller that knows it. The stated length is kept.
- **M-70, `list_files_recursively`**: the files-only note says that a directory's subdirectories are among its own entries (no tool named), and a page that carries a page token says that more files may follow (`more`).

Their run is `smoke-batch2-1`: FAi, LCi, SR1i, LCp and LCo, with `check_readiness`'s RC, RCi and RCp (design/17), at K=3 on the smoke pair plus Gemma, Nanbeige and Inkling, 120 trials. The changes, the commands and the coverage to expect are in design/22.
