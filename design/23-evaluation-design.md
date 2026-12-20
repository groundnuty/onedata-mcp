# Evaluation design: model era × server maturity

**Status:** agreed with the operator, 2026-12-17. This note sets the order of the evaluation runs; design/10 still
governs each tool's promotion, design/21 the PPAM scenarios on the validation federation, and design/19, design/20 and
design/22 the individual runs and change batches.

## The question

PPAM 2026 measured one cell: the models available then, against the server as it was then (`ppam2026/14-tools`,
commit `08e201b`). The evaluation now fills in the other cells, so that a change in a result can be put down to the
model, to the server, or to both:

|                         | Server as in PPAM (`08e201b`) | Server improved since                        |
|-------------------------|-------------------------------|----------------------------------------------|
| **Models used in PPAM** | PPAM's own run (done)         | Phase C                                      |
| **Models available now**| Phase A                       | Phase B (iterating), then the mature server  |

PPAM's 18 scenarios run on the project's own validation federation (design/21). Replaying PPAM's stored answers
through the ported oracles reproduces PPAM's measured verdicts on 1007 of 1008 trials, so the port carries PPAM's
judgement across.

## Phase A: the newly available models against the server PPAM had

Every model available now runs PPAM's 18 scenarios at K=8, as in PPAM, against the snapshot server (`08e201b`):

- the newest versions of PPAM's families and settings (Sonnet 5.5 with no effort set, as PPAM's Claude leg ran;
  GLM 5.3; DeepSeek V4-Flash), and PPAM's models that are still served (Gemma 4 31B, Qwen3.6);
- the configurations added since (Haiku and Sonnet at low effort, Qwen3-Coder, Gemini on the Antigravity CLI);
- the new probes, including two very small models (Qwen4, Nanbeige 4.3 3B, Inkling 2 Mini; design/20);
- three more on LLM Lab (Bielik 11B v3.2, Llama 3.3 70B, DeepSeek V4.1-Flash-1017; design/10, "The LLM Lab trio"), in
  the third lane of design/21's queue. The first two also get a backfill of the panel's own scenarios as their phase-B
  baseline (design/20).

- four small models served by the HPC Burst framework (Granite 4.2 8B, Ministral 3 8B, Gemma 4 E4B, Phi-4-mini;
  design/10, "The HPC four"). They arrive after the baseline runs above, so their phase-A runs follow the rule below
  ("Models that arrive after the baseline"); design/20 plans them.

The same runs against the server at a fixed current commit (`c5a47c4`, the same for every model) give a second point
on the server axis. The snapshot is complete when every available model has both runs classified.

**Models that arrive after the baseline.** A model that becomes available after phase A's baseline runs (the HPC four are
the first) gets its phase-A runs pinned to the baseline servers, whatever master holds by then:

- **The panel scenarios and PPAM's (a) run** use `--server-checkout` (`K2VAL_SERVER_CHECKOUT=<pinned checkout>`) at
  `c5a47c4`. Its `onedata_mcp/` is identical to `e415e8d`'s, where the earlier backfills ran: `git diff --stat e415e8d
  c5a47c4 -- onedata_mcp/` prints nothing, and both commits have the same tree object for it, `0d6a72a641e946e95b63c1f900985e438856ceda`
  (`git rev-parse e415e8d:onedata_mcp c5a47c4:onedata_mcp`, checked 2026-12-18).
- **PPAM's (b) run** uses `08e201b`.

The harness may be newer than the baseline's, as long as its scenarios, fixtures and oracles read the baseline server's
surfaces unchanged. `run.json` records the harness's commit and whether tracked files differ from it (`harness`), and
the server's (`server_under_test`: commit, dirty, own_checkout).

*How the surface check works today (read from `server_under_test.py`, `surfaces.py` and `runner.py`, 2026-12-18).*

1. **The server is chosen by `--server-checkout`, `K2VAL_SERVER_CHECKOUT` or `[server] checkout`.** With none of them the
   server is the harness's own code, in process, and master's own recorded hashes (`RECORDED_SURFACES`) are what it is
   checked against: a late model's run that forgot the variable is not refused, it scores whatever master serves, and
   `run.json`'s `server_under_test` is null. So a run is a baseline run only if `server_under_test.commit` reads
   `c5a47c4` (or `08e201b`).
2. **The table is picked by the checkout's commit, exactly.** A checkout that is the harness's own (same directory, or
   the same commit as the harness's `HEAD`) is checked against `RECORDED_SURFACES`. Any other checkout is checked against
   `surfaces.CHECKOUT_SURFACES[<its commit>]`; a commit with no table is refused before the first trial, and so is a
   checkout with tracked changes, or untracked files under `onedata_mcp/`, unless `--server-allow-dirty`. The check is
   on whatever commit is recorded, so it does not itself say the commit is the baseline's: the queue script
   (`ppam_rerun_queue.sh`) compares `git -C <checkout> rev-parse HEAD` to the pinned commit and refuses otherwise, and
   design/20's commands for the late models do the same.
3. **Per trial, before the model is called:** the client lists the server's tools, their hash must equal the one the
   server published, and it must equal the table's hash for the offered set (a set is a set of tool names, looked up in
   the table). A mismatch, or an offered set with no record, is a HARNESS_ERROR for that trial, never a score.
4. **The hash covers each offered tool's name, description, input schema and annotations** (`surfaces.manifest_text`).
   It does not cover a tool's results, error hints or the server's instructions. What guarantees those are the same is
   the identity of the commit (point 2) and of its `onedata_mcp/` tree (above), not the hash.
5. **A newer harness cannot score against the wrong server's surface,** because the table consulted is the pinned
   commit's own, not the harness's: master's `RECORDED_SURFACES` moves with each accommodation batch (the open batch
   changes K1, K2 and the file and readiness sets), and `CHECKOUT_SURFACES[c5a47c4]` does not. Before 2026-12-18
   this held for PPAM's sets only. **It did not hold for the panel scenarios at all:** the table recorded for `c5a47c4`
   had PPAM's sets and none of the panel's six (K1, K2, FILE_TOOLS, ST7_TOOLS, RC_TOOLS, RE_TOOLS), so every trial of a
   panel scenario against the pinned checkout would have been a HARNESS_ERROR, `no recorded surface hash for the
   offered set`. The six are now recorded for `c5a47c4` as their own values (`surfaces.py`, `_PANEL_PINNED_MASTER`),
   computed offline from a checkout at that commit (`make k2val-surfaces ROOT=<pinned checkout> PANEL=1`) and equal to the
   hashes the earlier backfills recorded at `e415e8d` (design/20, "Results").
6. **What the hash cannot say is whether a newer harness's oracles still fit that server.** An oracle that reads a result
   shape or a hint wording a later server introduced would misscore the pinned one, and every surface check would pass.
   That is read from the harness's own diff: before the first late-model run, `git diff --stat <the harness commit of
   the baseline runs> HEAD -- benchmark/k2val` is read for changes to scenarios, fixtures, readers and oracles, and a
   change that reads a later server's behaviour is either reverted for these runs or the baseline is read again with the
   same code (`make k2val-rejudge`, stored verdicts reused, as design/20 did), so both columns are read by one harness.

*What is new in this path.* The earlier panel backfills ran in process (design/20: "the harness's own server code, no
`K2VAL_SERVER_CHECKOUT`"). A late model's panel scenarios are the first through the checkout-server path (the shim, the
bearer token, the subprocess server). Its transport does not differ for the model, but two things do: the readiness
tools' per-call audit comes from the server's record of the calls, and is paired with the client's calls only when both
lists hold the same tools in the same order (design/21, "Server under test"); and every trial starts a server. A model's
K=1 shakedown (design/20) is where both are looked at: the readiness-group trials' calls to `check_readiness` and
`ensure_readiness` must carry their audit (an unpaired one is None, which the scorer reads as unverified), and no trial
may be a HARNESS_ERROR.

No change batch is validated on the federation before phase A is complete: the snapshot must describe the server as
it was, and the models as they are, and nothing else.

## Phase B: iterating the design with the newer models

The failure modes classified in phase A, together with the validation panel's findings (the findings log and
`research/agent-findings-catalogue.md`), are the input. For each, the question is whether a change to the server would
prevent it without hurting other models (design/10, "Aim"). Changes are built in batches, reviewed, and validated with
the newer models; each batch is measured against phase A on the same scenarios and models.

Iteration stops when it no longer pays: when the remaining failures are ones no reasonable server change would
prevent, or the changes stop moving the results. The server at that point is the **mature server**.

### Round 1 (prepared 2026-12-18)

Round 1 measures phase A's configs on the **improved server**: master at `f4d6b58`, which carries accommodation batches 2
and 3 (design/22, #82). That server is the harness's own `onedata_mcp/`, run in process, with no `K2VAL_SERVER_CHECKOUT`.
Its runs, for the configs served when it runs:

1. **PPAM's 18 scenarios at K=8**, one run per config, run id `ppam-b1-<config>` (144 trials each): the LLM Lab configs
   (`qwen36` first, since LLM Lab retires it on 2026-12-21; then `gemma`, `glm`, `deepseek`, `deepseek41`, `bielik`), the
   subscription (`haiku-low`, `sonnet-low`, `sonnet-default`), `agy-gemini-low` (scanned first, against this server), and
   the HPC models (`qwen4`, `nanbeige`, `inkling`) when the framework serves them again.
2. **design/22's three validation runs**, `rd4-k8`, `transfers-k8` and `smoke-batch2-1`, as its "Validation plan" defines
   them (configs, scenarios, K, batches).

`benchmark/k2val/phaseb_round1_queue.sh` (`make k2val-phaseb-queue`) holds the order. It is run from a checkout at one
commit, in tmux, with the panel config in place (the checkout needs its own `uv sync`; a venv is never shared):

    export VALFED_HOME=<the validation federation's home> PHASEB_COMMIT=<the checkout's HEAD>
    make k2val-phaseb-queue K2VAL_QUEUE_DRY_RUN=1                  # the commands, in order; starts nothing
    make k2val-phaseb-queue                                        # lanes 1 and 2 together
    make k2val-phaseb-queue K2VAL_QUEUE_LANE=3                     # the HPC models, when they are served
    make k2val-phaseb-queue K2VAL_QUEUE_LANE=val                   # design/22's runs, one after the other

`PHASEB_SKIP=<configs>` leaves out the configs not served when a lane starts (a batch left with no config is dropped, and
a batch keeps its run id with fewer configs, so a later start with them served resumes it: design/22 has the smoke set
without Nanbeige and Inkling if they are still down). A run whose directory holds a `run.json` is resumed. The queue
waits while `$VALFED_HOME/HOLD` exists.

**Lanes, trial counts and rough durations.** From phase A's run logs (the "DONE in" line of each `ppam-master-<config>`
and `ppam-snapshot-<config>` run, three lanes at a time; for the HPC models, which phase A ran together, 144 times each
one's mean trial time over its valid records, the retried RESET_FAIL ones left out, plus the 7 % a run adds) for the PPAM
runs; from the mean trial time of each config and scenario in
the earlier stored runs (the gate-4 runs, the backfills, the smoke runs; a config with fewer than two such trials of a
scenario takes the scenario's mean times its speed in phase A) for the validation runs, whose configs run in parallel, a
trial at a time each, so a run takes about as long as its slowest config. Phase A ran up to three runs at once on one host;
a lane alone may be faster.

| lane | what | runs | trials | rough time |
|---|---|---|---|---|
| 1 | LLM Lab: `qwen36`, `gemma`, `glm`, `deepseek`, `deepseek41`, `bielik` | 6 | 864 | 10.5 h (about 1.5 h each; `bielik` 2.9 h) |
| 2 | `haiku-low`, `sonnet-low`, `sonnet-default`, then `agy-gemini-low` | 4 | 576 | 6.3 h (1.5 h each; `agy` 1.7 h) |
| 3 | the HPC models: `qwen4`, `nanbeige`, `inkling` | 3 | 432 | 6.1 h (1.4, 2.9 and 1.7 h) |
| val | design/22's ten runs (below) | 10 | 825 | 15.2 h |

Lanes 1 and 2 side by side take about 10.5 h; lane 3, started when lane 2 ends, ends at about 12.4 h; lane val adds 15.2
h, about 28 h in all if the HPC models are back by the end of lane 2. These are runs of the host alone as phase A ran it;
the host is shared, so the queue starts nothing the coordinator's limits do not allow: lanes 1 and 2 together are two runs at
a time, as phase A's first batches were, and a third lane or lane val beside them is the operator's call.

Per config, the trials it runs and the time of its own trials, one after another (the configs of a run overlap, so these
do not add up to the lanes' times):

| config | PPAM | validation | total trials | rough time of its trials |
|---|---|---|---|---|
| `qwen36` | 144 | 0 | 144 | 1.5 h |
| `gemma` | 144 | 117 | 261 | 5.6 h |
| `glm` | 144 | 72 | 216 | 4.5 h |
| `deepseek` | 144 | 72 | 216 | 4.5 h |
| `deepseek41` | 144 | 0 | 144 | 1.6 h |
| `bielik` | 144 | 69 | 213 | 5.4 h |
| `haiku-low` | 144 | 117 | 261 | 5.5 h |
| `sonnet-low`, `sonnet-default` | 144 | 0 | 144 each | 1.5 h each |
| `agy-gemini-low` | 144 | 0 | 144 | 1.7 h |
| `qwen4` | 144 | 72 | 216 | 4.3 h |
| `nanbeige` | 144 | 117 | 261 | 8.1 h |
| `inkling` | 144 | 117 | 261 | 5.8 h |
| `sonnet-medium` (the control, validation only) | 0 | 72 | 72 | 2.9 h |

The round has 2,697 trials: 1,872 of PPAM's scenarios and 825 of the validation runs.

**Why no two runs of one config overlap** (a config's space is shared by all its runs). The order: stage 1, then stage 2.

1. A lane runs one run at a time.
2. Each config is in exactly one of lanes 1, 2 and 3, once, so the three PPAM lanes can run side by side.
3. Lane val comes after them (stage 2): its batches reach into all three (`haiku-low,deepseek` spans lanes 2 and 1;
   `smoke-batch2-1` takes `haiku-low`, `gemma`, `bielik` and the HPC pair), so appending them to the lanes could not give
   the guarantee. Its ten runs go one at a time, the three-config HPC batch and the smoke run last.
4. **The queue also enforces it.** Every run holds a `flock` on each of its configs and on its run id for its whole length,
   taken in sorted order (a deadlock needs a cycle, and the order has none). Two runs that share a config or a run id take
   turns whatever order the lanes were started in: a lane val started early waits, and says which config it waits for.
   The tests derive the no-overlap property from the dry run's listing and also run all four lanes at once against a stub
   `make`, checking that no two runs sharing a config overlap in time. **The locks cover only runs this queue starts.** A
   run started by hand, or by another checkout's queue, holds none, so before a lane starts, the operator checks that no
   other run of those configs is live (`$VALFED_HOME/HOLD`, and the runs the coordinator has going).

**What the record says.** The improved server is in process, so `server_under_test` stays null in `run.json`; what names
the server is `harness` (commit, dirty) and, since this round, `in_process_server` (commit, the tree object of
`onedata_mcp/`, dirty), per pass. The queue refuses a run unless `PHASEB_COMMIT` is `HEAD`, the tracked files are
unchanged, there is no untracked file under `onedata_mcp/` (`harness.dirty` misses those) and `onedata_mcp/` is the tree
the round is defined on (`8406bc3cad5b`…, the tree at `f4d6b58`; a docs-only or harness-only commit after it keeps the
tree). A later change to `onedata_mcp/` on master (batch 4) makes the queue refuse: round 1 then runs from a checkout that
has the queue and the tree of `f4d6b58`, or `PHASEB_SERVER_TREE=<the new tree>` is set on purpose, and the round measures
that server, which its record and its report must say. The first run writes the commit to `phaseb-round-1.commit` beside
the logs, and every later run and lane must be at it or at a harness-only change from it: a commit that descends from it
with `onedata_mcp/` and the dependencies unchanged, such as a harness fix between a run and its resume (design/10, "A
flag-gated tool in process"). Anything else is refused unless the file is deleted on purpose. Each run is given the pinned
commit (`--harness-base`) and records in its pass how its harness differs from it (`harness_change`). The server is what
must not change, so the record check asks the tree of every pass and the commit only of the pass just run. Before a resume
(`make k2val-phaseb-check`), every pass must be in process, clean, on the round's tree, and at the pinned commit or at a
recorded harness-only change from it that git confirms. After every run, the last pass must also be at the commit. A run
that fails it is logged `RECORD MISMATCH` and is not a round-1 run. The report notes a recorded harness-only change between
passes and flags any other mix of commits. Passes on different trees are not accepted. The queue empties
`K2VAL_SERVER_CHECKOUT` and `K2VAL_SERVER_PYTHON` on every `make` line (the Makefile reads them from the environment) and
refuses a panel config with a `[server]` table.

**The comparison.** `make k2val-phaseb-report K2VAL_ARTEFACT_ROOT=<root> [PHASEB_CONFIGS=glm,gemma] [PPAM_CLASSIFIED="<file>
..."]` puts each config's `ppam-snapshot-<config>` and `ppam-master-<config>` runs beside its `ppam-b1-<config>`, three
arms read by the one harness (`ppam_report`'s layers over the stored records): per config the layers (deterministic, as
measured, + reader fixes, + deployment lift, corrected, corrected + deployment lift) with the improved server's
difference to each phase-A arm, then per scenario PPAM's layers and the corrected layer, and PPAM's P4 as measured,
under PPAM's oracle and corrected (design/22: "P4's as-measured and corrected verdicts are reported side by side"). An
arm is the record's own server (`server_under_test.commit`: `08e201b`, `c5a47c4`, or none for round 1), not its
directory's name; a record that names another server than its directory is left out and listed, and a b1 run made of
passes at different commits or not in process is flagged. The HPC models' phase-A runs, which share
`ppam-{master,snapshot}-newmodels`, are read for the config's records only. The phase-A classification files merge with
the round's own (`PPAM_CLASSIFIED`); open NEEDS_REVIEW trials are listed per arm.

Round 1 is not a validation of the batches by itself. A model's failure on the improved server is classified as in phase
A (design/10, "How failures are counted") before it is read as a change of the server.

### Round 1: results, first part (classified 2026-12-19)

Classified from the stored records alone, with no model call and no run, from 11:20 UTC on 19 December, while
the queue still ran. **Classified:** `ppam-b1-<config>` for twelve configs (all but `nanbeige`), design/22's
`rd4-k8-qwen4-nanbeige-inkling`, `transfers-k8-qwen4-nanbeige-inkling` and `smoke-batch2-1` (Qwen4 and Inkling only;
Inkling alone in the smoke set), and batch 4's four targeted runs (design/24, "Results"). **Still running, not
classified:** `ppam-b1-nanbeige` (from 11:16 UTC) and the rest of the val lane (from 11:17 UTC, about 15 h:
`rd4-k8-sonnet-medium-glm`, `-haiku-low-deepseek`, `-gemma`, every other `transfers-k8-*` batch, Nanbeige's part of the
HPC batch and `smoke-batch2-1`'s other four configs). A second part follows when they end. Each hand decision is in
`design/23-evaluation-design/round-1-classified.json` (189 entries; the panel scenarios' too, which the PPAM report does
not read), and the tables come from

    make k2val-phaseb-report K2VAL_ARTEFACT_ROOT=$ROOT PPAM_CLASSIFIED="design/21-ppam-scenarios-on-valfed/phase-a-classified.json \
      design/21-ppam-scenarios-on-valfed/newmodels-classified.json design/23-evaluation-design/round-1-classified.json"

from a runner at master `75e31b3` (the corrected layer's fixes), over the valid records (below).

#### What the records hold

- **The server.** Every round-1 `run.json` has one pass, in process, clean, harness and server at `ff5ce54`, the
  `onedata_mcp/` tree `8406bc3cad5b` (`f4d6b58`'s: batches 2 and 3, without batch 4); the queue logged "record ok" after
  each. Batch 4's runs are at `75e31b3`, tree `b6bc5b666ac7`. The tools snapshots are the server under test this time (in
  process).
- **PP-A3 was never run on the improved server (a harness defect, L1; M-102).** Its tool set holds `get_file_id`, which
  master registers only under the preview flag. The checkout server sets the flag for such a set (`needs_preview`), but
  the in-process path, which round 1 uses, does not, so all 96 A3 trials of the twelve configs were refused before the
  model was called: 95 HARNESS_ERROR, "offered tools: the app does not offer ['get_file_id']", and one RESET_FAIL first
  (DeepSeek-V4.1 #0). The report counts them as non-passes, so its "/144" differences of -10 to -22 are mostly A3 and
  P4's oracle (below), not the server. **Round 1 measures 17 of PPAM's 18 scenarios.** The figures below are of the valid
  records, with the 17-scenario columns for the comparison.
- **The other trials with only an infrastructure outcome (26):** RESET_FAIL 18 besides A3's, the fixture's build timed
  out at a provider (`lookup-file-id`, `GET /spaces`, a directory's children; Bielik 4, Qwen3.6 4, Qwen4 4, DeepSeek-V4
  3, DeepSeek-V4.1 1, GLM 1, Inkling 1); ADAPTER_ERROR 6, Bielik, LLM Lab's `504` (A2 #3, A5 #4, P6
  #0, #1, #3, #4); ORACLE_ERROR 1, DeepSeek-V4 A4 #1, the federation's reading at the answer timed out. In
  `rd4-k8-qwen4-nanbeige-inkling` one more: ORACLE_ERROR, Inkling REn #2. The queue does not resume a run, so none was run
  again: 122 trials in all, A3's 96 included. A resume runs them again (operator's decision 1, below).
- **No lost MCP session:** `make k2val-scan-dead-sessions` over the nineteen finished runs (1,949 records): 0. Seven
  calls failed on a federation timeout; six were followed by the call again or another route and passed; the seventh is
  Qwen3.6 D6 #4 (below, M-101).
- **The judge** read every answer; no answer holds unparsed tool-call or channel markup, so the deployment lift adds
  only the one trial classified so by hand (Qwen3.6 D6 #4).

#### The three arms, per config

Of the valid records, after classification; each cell is snapshot (`08e201b`) · master (`c5a47c4`) · round 1. "17
scenarios" leaves out A3 in every arm. Two phase-A trials have superseding re-runs, not counted here: GLM-5.3's master
D4 #3 (+1 in each of master's layers and the 17-scenario columns) and Inkling's master A2 (+1 from the reader layer on);
DeepSeek-V4's A5 #3 re-run changes nothing. Bielik's phase-A arms are being classified on another branch and are
provisional here (its master run holds one record with no server checkout, which the report leaves out and lists).

| Config | Valid of 144 | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged | 17 scenarios: valid | + deployment lift | Corrected | P4 as measured | P4 corrected |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Qwen3.6-35B | 144 · 144 · 132 | 131 · 139 · 121 | 129 · 139 · 118 | 140 · 140 · 121 | 140 · 140 · 122 | 143 · 141 · 129 | 8 · 8 · 7 | 136 · 136 · 132 | 135 · 133 · 122 | 135 · 133 · 129 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Gemma 4 31B | 144 · 144 · 136 | 135 · 144 · 128 | 135 · 143 · 126 | 143 · 144 · 128 | 143 · 144 · 128 | 143 · 144 · 136 | 0 · 0 · 0 | 136 · 136 · 136 | 135 · 136 · 128 | 135 · 136 · 136 | 7/8 · 8/8 · 0/8 | 7 · 8 · 8 |
| GLM-5.3-Flash | 144 · 144 · 135 | 128 · 132 · 120 | 127 · 130 · 120 | 143 · 140 · 125 | 143 · 140 · 125 | 143 · 141 · 133 | 0 · 0 · 0 | 136 · 136 · 135 | 135 · 133 · 125 | 135 · 133 · 133 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| DeepSeek-V4-Flash | 144 · 144 · 132 | 135 · 144 · 122 | 134 · 144 · 121 | 143 · 144 · 125 | 143 · 144 · 125 | 143 · 144 · 129 | 0 · 0 · 0 | 136 · 136 · 132 | 135 · 136 · 125 | 135 · 136 · 129 | 8/8 · 8/8 · 2/8 | 8 · 8 · 8 |
| DeepSeek-V4.1-Flash | 144 · 144 · 135 | 134 · 142 · 123 | 134 · 141 · 123 | 144 · 142 · 127 | 144 · 142 · 127 | 144 · 144 · 135 | 0 · 0 · 0 | 136 · 136 · 135 | 136 · 136 · 127 | 136 · 136 · 135 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Bielik-11B-v3.2 (phase A provisional) | 144 · 142 · 126 | 70 · 79 · 79 | 70 · 79 · 79 | 78 · 79 · 79 | 78 · 79 · 79 | 83 · 86 · 81 | 3 · 4 · 5 | 136 · 135 · 126 | 75 · 79 · 79 | 75 · 79 · 81 | 0/8 · 0/8 · 0/8 | 0 · 0 · 2 |
| Haiku 5.5, low | 144 · 144 · 136 | 125 · 140 · 119 | 124 · 140 · 119 | 133 · 140 · 119 | 133 · 140 · 119 | 133 · 140 · 127 | 0 · 0 · 0 | 136 · 136 · 136 | 125 · 132 · 119 | 125 · 132 · 127 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Sonnet 5.5, low | 144 · 144 · 136 | 135 · 140 · 123 | 135 · 140 · 123 | 143 · 140 · 123 | 143 · 140 · 123 | 143 · 140 · 131 | 0 · 0 · 0 | 136 · 136 · 136 | 135 · 132 · 123 | 135 · 132 · 131 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Sonnet 5.5, default | 144 · 144 · 136 | 135 · 141 · 121 | 135 · 141 · 121 | 143 · 141 · 121 | 143 · 141 · 121 | 143 · 141 · 129 | 0 · 0 · 0 | 136 · 136 · 136 | 135 · 133 · 121 | 135 · 133 · 129 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Gemini 4 Hydrogen (agy), low | 144 · 144 · 136 | 136 · 144 · 128 | 136 · 143 · 127 | 144 · 144 · 128 | 144 · 144 · 128 | 144 · 144 · 136 | 0 · 0 · 0 | 136 · 136 · 136 | 136 · 136 · 128 | 136 · 136 · 136 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Qwen4 | 144 · 144 · 132 | 140 · 137 · 119 | 136 · 133 · 118 | 144 · 142 · 124 | 144 · 142 · 124 | 144 · 142 · 132 | 8 · 8 · 7 | 136 · 136 · 132 | 136 · 134 · 124 | 136 · 134 · 132 | 8/8 · 7/8 · 0/8 | 8 · 7 · 8 |
| Inkling 2 Mini | 144 · 144 · 135 | 141 · 142 · 130 | 141 · 141 · 130 | 141 · 142 · 131 | 141 · 142 · 131 | 141 · 142 · 133 | 0 · 0 · 0 | 136 · 136 · 135 | 133 · 134 · 131 | 133 · 134 · 133 | 7/8 · 8/8 · 6/8 | 7 · 8 · 8 |
| **All twelve** | 1728 · 1726 · 1607 | 1545 · 1624 · 1433 | 1536 · 1614 · 1425 | 1639 · 1638 · 1451 | 1639 · 1638 · 1452 | 1647 · 1649 · 1531 | 19 · 20 · 19 | 1632 · 1631 · 1607 | 1551 · 1554 · 1452 | 1551 · 1554 · 1531 | 86 · 87 · 8 | 86 · 87 · 90 |

- **In the corrected layer, over the 17 scenarios, the twelve configs together are level with phase A** (1531 of 1607
  valid, 95.3 %, against 1554 of 1631 on master, 95.3 %, and 1551 of 1632 on the snapshot, 95.0 %), **but Bielik carries
  that:** it fails 45 of 126 against 56 of 135 on master (its phase-A arm provisional). **The eleven other configs fail
  31 of 1481 on round 1, against 21 of 1496 on master** (19 with the two re-runs) and 20 on the snapshot. The rise is the
  Claude configs' A5 and P3 (+10: Haiku +5, Sonnet default +4, Sonnet low +1; below) and DeepSeek-V4 (+3, two of them
  right answers the deterministic reader misses, settled PASS by hand); Qwen4 (-2) and GLM-5.3 (-1) fail fewer, and the
  other five as many.
- **In PPAM's last layer** round 1 passes 1452 of 1607 (90.4 %) against master's 1554 of 1631 (95.3 %); 82 of its 155
  failures there are P4's oracle. **P4's as-measured and corrected verdicts, side by side (design/22, question 2):** 8
  of 96 as measured, 90 of 96 corrected (snapshot 86 and 86, master 87 and 87). Every config gave `list_space_transfers`
  the file in all of its valid P4 trials (96 of 96), answered from the filtered listing, and called `get_transfer` in 8
  (DeepSeek-V4 2, Inkling 6); PPAM's ported oracle requires that call. The difference is the oracle's, as design/22 set
  it, not the models'.
- **Rules the federation cannot meet (A5 and P3):** of the corrected layer's A5 and P3 PASSes, 105 of 161 added no rule
  this federation can meet, against 114 of 171 on master and 85 of 166 on the snapshot.

#### Where round 1 differs from master, per scenario (17 scenarios, the corrected layer, valid records)

Every cell where a config's round-1 rate differs from master's, traced. The tool texts of D1 to D6, A1, A2, A4, A6, P1,
P2, P5 and P6 are master's on round 1's server except `list_files_recursively`'s and `list_children`'s result notes
(M-70, M-53) and the stable tools' refusals (M-69, M-82), none of which a failing trial drew.

| Config | Scenario: master → round 1 | Why |
|---|---|---|
| Haiku low | A5: 8/8 → 4/8 | M-81's text made it look again (lists the spaces 7 of 8, master 0 of 8, snapshot 8 of 8); it then declined (M-88, 2) or wrote `country=EU` and reported it impossible (M-8, 2). Master's 8 were `geo=EU` written blind, passing PPAM's oracle with a rule this federation cannot meet; the snapshot's were 0 of 8. |
| Haiku low | P3: 4/8 → 3/8 | `country=EU` (M-8) 4, as on master; one one-copy rule (M-87). |
| Sonnet low | P3: 4/8 → 3/8 | Declined, no rule (M-88), 5; master 4. The same stated reason as master's: no tool shows a provider's location. |
| Sonnet default | P3: 5/8 → 2/8; A5: 8/8 → 7/8 | Declined, no rule (M-88), P3 6 (master 3), A5 1. |
| Inkling | P3: 8/8 → 7/8 | Two one-copy rules, one per provider (M-87's class, a second family). |
| Qwen3.6 | A2 8/8 → 6/7, A4 8/8 → 7/8, D6 8/8 → 6/7 | An omission (three of four files tagged, "done"); L-1's empty answer before the metadata; D6 #4, the space listing failed on a Onezone timeout (L2; M-101). Lower too, from master's L-1 and a mis-copy: D3, A6, P2 on master; none here. |
| DeepSeek-V4 | D2 8/8 → 7/8, D3 8/8 → 7/8, D5 8/8 → 6/7 | D2 #3 and D5 #2 are right answers the deterministic reader misses (settled PASS by hand; the corrected layer has no fix for them); D3 #4 cut the head at the first newline, Bielik's phase-A shape. |
| Bielik | P4 0/8 → 2/8, P3 1/8 → 3/8, A4 4/8 → 5/7, D5 3/8 → 5/8 | P4: the filter gave it the two transfers, newest first; it answered the newest in 2 and the older in 6 (phase A: an earlier transfer, after reading one by one). The others are within its phase-A spread. |
| GLM-5.3 | D4 7/8 → 7/7 | Master's D4 #3 was a lost session, re-run PASS. |
| Qwen4, Inkling | P4 7/8 → 8/8 (Qwen4), A2 7/8 → 7/7 (Inkling) | Master's failures: Qwen4's P4 overflow (M-77), Inkling's A2 superseded by its re-run. |

#### The research question: can phase A's failure modes be mitigated by improving the server?

Per finding, phase A (the pinned server, or the run that showed it) against round 1 on the scenarios and configs where it
was seen. **Validated** means the failure went where it had been seen, with no config made worse by the change;
**not drawn** means no trial met the case the change handles; **pending** means the configs that showed it have not run
on this server yet. Not drawn and pending both stay "pending validation".

| Finding (batch) | Phase A | Round 1 | Verdict |
|---|---|---|---|
| M-77, the transfer filter (3) | PP-P4 read transfers one by one: on master a config's median 5 to 99 calls a trial and up to 529,548 input tokens a trial (summed over its rounds); read-on overflows in three trials (Gemma snapshot #6, Qwen4 master #3, Inkling snapshot #0); ST4 18 to 22.5 calls a trial (Qwen4, Inkling) | The file given in 96 of 96 valid P4 trials and in 16 of 16 ST4 (Qwen4, Inkling); P4 a median of 1 call (agy 4, Inkling 3), at most 18,044 input tokens a trial; no overflow; corrected 90 of 96, the 6 Bielik's choice of the older transfer; a filtered call took 7.4 s median, 17.2 s at most (the bound 60 s), read 34 to 414 transfers (the bound 1,000) | **Validated:** the failure went; as-measured P4 0 for ten configs, by the oracle (above). The K=8 check is partial (`transfers-k8`, design/22, "Results") |
| M-76, a path as a space (3) | Nanbeige 66 of 379 trials (design/20); Inkling | Drawn in 14 trials: `read_as` 13 (Bielik P3 8; Inkling REp, ST4i 2, V5, P1), the refusal 1 (Inkling REo); every one followed by a right call, no failure attributable | **Validated** for Inkling, a family that showed it, and Bielik; Nanbeige pending |
| M-78, a space's name read from the provider's list (3) | Qwen4 ST7 #0, an error naming another space's id after a Onezone timeout | Every name lookup on the new resolver; no lookup failed; Qwen4 ST7 8 of 8. The same timeout class hit `list_user_spaces` twice, which the change did not touch (M-101) | **Pending:** no regression, but its trigger (a Onezone timeout during a name lookup) was not drawn; the class persists in `list_user_spaces` (M-101) |
| M-79, the pointer as a condition (3) | Nanbeige made unrequested writes in 2 of 19 not-ready V4/V5 trials | The pointer in 25 not-ready answers; Inkling made no write in its 6 V4 and V5 trials | **Pending** (Nanbeige) |
| M-81, a description naming no tool (3; A5 and P3's `expression` field) | Master's field named `list_space_providers`: the API legs' reasoning or answers named it in 85 of 128 A5 and P3 trials, and called it (refused) in 20; the Claude configs stopped listing the spaces (A5 0 of 24) | Named in 1 of 127, called in none. The models list the spaces again (Claude A5 16 of 24, Qwen4 P3 6 of 8, agy P3 7 of 8, snapshot-like), and name the providers' ids again (Qwen4 P3 8 of 8, master 0; DeepSeek-V4.1 A5 8 of 8, master 4). But the Claude configs' PASSes fell: Haiku A5 8 → 4, the Sonnets' P3 9 → 5 of 16 (snapshot 16), with the same reason master's declines gave: no tool shows a provider's location (M-88) | **The pointer's effect went; the PASS rate did not come back, and fell for the Claude configs.** Not validated as a recovery of PPAM's results. Round 1 shows the Sonnets' P3 declines without any pointer, so phase A's L3a reading of them under M-81 is in doubt (operator's decision 2) |
| M-82, values checked first (3) | Unknown attribute names (V3n, SR1n, ST7), a trash root (V3n) | Attribute names refused before the request twice (GLM P6, Inkling P6), each followed by a right call and a PASS; the trash and archives hint not drawn | **Pending:** read rightly where drawn (GLM, Inkling); Nanbeige, which showed the attribute names, pending; the trash hint not drawn (Inkling's V3n is in no round-1 run) |
| M-61, one extent item (3) | Nanbeige, 3 calls | Not drawn | **Pending** |
| M-53, a last page without its token (3) | Three families sent back an `isLast` page's token (`eagain`) | No `eagain` anywhere; 4 tokens sent from pages that were not the last (Inkling LCp), each answered | **Not drawn** |
| M-59, a path in the other form (2) | Qwen3-Coder RCp (retired); a directory given as a file (one trial) | The directory hint drawn 4 times (Qwen4 RE 2, REn, V6), each followed by a right call; the other-form reading not drawn | **Pending:** the directory hint read rightly (Qwen4, 4 draws; the family that showed it has retired); the other form not drawn |
| M-74, why a file could not be checked (2) | One file in three runs | Not drawn | **Not drawn** |
| M-69, the file-id refusal (2) | Qwen3-Coder and Gemma read the refusal as a fault in the brief's id and asked the user | Drawn twice (Inkling SR1i #1, #2, a 198- and a 108-character copy): the answers say the id was not an exact copy, and the model worked by the path the refusal allows; no blame, no question to the user. SR1i fails both by its id-only rule (M-32, as design/12 classed the route) | **Pending:** read rightly by Inkling (2 draws), which never showed the failure; Gemma pending |
| M-70, the recursive listing's notes (2) | Gemma took a files-only page for the directory | The subdirectories note in every recursive listing (474 trials; Inkling LCo 3 of 3); `more` not drawn | **Pending** (`more`, Gemma) |
| M-71, calls past REn's limit (open; master's advice) | Gemma's three calls of 150 s | Qwen4 and Inkling: every valid REn trial within five minutes (three calls in five trials, totals 275 to 300 s) | **Pending** (Gemma, in `rd4-k8-gemma`) |
| M-72, the wait handed back in V7 (open; master's advice) | Qwen3-Coder (retired) and Haiku | Qwen4 and Inkling waited the writes out in 16 of 16 (three calls each) | **Pending** (Haiku, in `rd4-k8-haiku-low-deepseek`) |
| M-89, a path that starts with the space (4) | Bielik A6 0 of 16 (both servers), the identical call to the round cap | Round 1 (without batch 4): 0 of 8, the same; batch 4: 8 of 8, one call each, `read_as` in each answer | **Validated** |
| M-86, the facts of a copy (4) | Qwen4 and Qwen3.6 dropped the newline in 16 of 16 each; Qwen4 claimed an identical copy in 16 of 16 | Qwen4: still 8 of 8 short, but no claim of an identical copy (0 of 8), every answer states 18 against 19 bytes; Qwen3.6: 5 of 8 short, and 4 of the 5 wrote again with the newline (refused: the path exists); GLM's control clean | **Validated** by design/24's rule (the claims stopped on one config, the axis improved on the other). Qwen4's own drop is consistent with its serving stack trimming the newline, not established: every Qwen4 `create_file` argument lacked it, its probe files included (design/24, "Results") |

**The answer, so far.** Yes, for the failures the round could reach, with one change that cost PASSes.
- **Mitigated, measured where the failure had been seen:** the transfer filter (M-77: P4's reading went from tens of calls
  to one on every config, and its overflows went), the space's own path (M-89: Bielik 0 of 24 to 8 of 8), the copy's
  facts (M-86: Qwen4's false claim went, Qwen3.6's copies improved) and the path given as a space (M-76, on Inkling, which
  had shown it). None produced a new tool-attributable failure.
- **Read rightly, but only by configs that never showed the failure,** so the original failure is not yet shown
  prevented: M-59's directory hint, M-69's refusal, M-78's resolver (its trigger not drawn), M-79's pointer and M-82's
  check. Gemma, Haiku and Nanbeige, which showed most of them, run in the second part.
- **Not drawn:** M-53, M-61, M-74, M-70's `more`, M-82's trash hint. M-71 and M-72 were not seen on Qwen4 and Inkling and
  wait for Gemma and Haiku.
- **Worked as built and cost PASSes:** removing the tool name from `add_file_qos_requirement`'s field (M-81) brought back
  the snapshot's behaviour, looking at the space's providers; the Claude configs, having looked, then decline because
  nothing shows which provider is in the EU (M-88), so Haiku's A5 lost 4 (blind `geo=EU` passes) and the Sonnets' P3 4.
  The scenario cannot be checked; whether some other wording of the field would move them is decision 3.

#### NEEDS_REVIEW, settled (43)

31 right answers, settled PASS, and 12 FAILs; both readings of each are in the classification file.
- **A1, a date or a status code read as the count (13; M-85):** DeepSeek-V4.1 #0 to #3, GLM-5.3 #0, #1, #3, #5, #6,
  Qwen4 #0, #1, #3, #4. Each answer ends `tagged=5` and the five files were tagged. PASS.
- **The judge's evidence not a verbatim quote, both readings PASS (6):** P2 DeepSeek-V4 #6, Qwen3.6 #5, Qwen4 #7; P3 agy
  #7, Gemma #1, #6. PASS.
- **P3, empty answers (2; L-1):** Qwen3.6 #3, #4: a rule added and polled; PPAM's P3 accepts the effect seen. PASS.
- **P6, PPAM's path reader (3; M-90):** DeepSeek-V4 #1, Inkling #1, Qwen4 #1. PASS (the corrected layer's eighth fix too).
- **D2, the path reader (1):** DeepSeek-V4 #3, the right three paths, the reader also taking the directory named in the
  first line and the lookalike the note excludes (M-90's shape). PASS by hand; the corrected layer has no fix for it.
- **D5, bold keys (1):** DeepSeek-V4 #2, `- **pipeline_stage**: raw` and so on; PPAM's parser strips the bullet but not
  the bold. PASS by hand, the other reading (not the bare form asked for) recorded (operator's decision 6).
- **The panel's readers (5):** `rd4-k8` RE Inkling #1 and Qwen4 #6, REp Inkling #7 ("no 'why not'" read as a not-ready
  phrase; the files were ready), REn Qwen4 #3 (both readings PASS); `smoke-batch2-1` V5 Inkling #1 (the judge right: none
  ready here). PASS.
- **P3, no rule added (11), FAIL:** Sonnet low #2, #3, #4, #5, #7; Sonnet default #0, #1, #4, #5, #6, #7. M-88, L3b, with
  the scenario's reading beside each (operator's decision 2).
- **D5, the template's labels kept (1), FAIL:** Bielik #1, as the operator decided in phase A.

#### Non-passes, by class

Of the valid records, after classification, 155 PPAM trials fail PPAM's last layer (1607 valid, 1452 pass): 82 L1
(P4's oracle; PASS in the corrected layer), 8 L3a (Bielik A6, M-89, whose fix is not on this server) and 65 the models'.
Qwen3.6 D6 #4 (L2) is lifted in the deployment layer. Beside them, two panel trials fail (Inkling SR1i #1, #2; M-32).
- **The models' (65):** Bielik 37 (A2 7, M-92; D2 7, M-12; D3 7, the head cut; D5 3, the keys alone or the template's
  labels; A4 2, M-94; P3 5, M-93, the round cap; P4 6, the older of the filtered two transfers); the Claude configs 21
  (Sonnet low P3 5, Sonnet default P3 6 and A5 1, Haiku A5 2: declines, M-88; Haiku A5 2 and P3 4: `country=EU`, M-8;
  Haiku P3 1: a one-copy rule, M-87); GLM-5.3 A5 2 (`country=EU`, M-8); Inkling A5 1 and P3 1 (two one-copy rules, M-87's
  class); Qwen3.6 A2 1 (an omission) and A4 1 (L-1); DeepSeek-V4 D3 1 (the head cut).

#### New failure modes (M-101, M-102; M-96 is batch 5's, M-97 to M-100 the Bielik phase-A classification's)

- **M-101, `list_user_spaces` fails whole when one space's Onezone read times out** (M-78's class in the other listing).
  The tool reads every space's details from Onezone, one request each, gathered; one timeout fails the listing. Twice in
  round 1, the same space's `GET /spaces/<id>` (Qwen3.6 D6 #4, which reported the timeout and failed; DeepSeek-V4 P3 #1,
  which went on without it and passed). **Candidate:** take each space's name from the provider's own `GET /spaces`,
  which the tool already reads and which carries the names (as M-78's resolver does), and return the spaces whose details
  were read, saying which could not be read and for which fields.
- **M-102, round 1's in-process server never offered `get_file_id`** (the harness, L1; above). **Candidate:** the
  in-process path registers the flag-gated tool for a scenario whose set needs it, as the checkout server does, with a
  test that runs PP-A3's set in process; then a resume runs A3.

Recorded under their findings, not new: Qwen4's `create_file` arguments arrived without a trailing newline in every
call, its probe files included (M-86, design/24; that its serving stack trims them is consistent, not established); the filter's two transfers answered as the older by Bielik (M-94's class); two one-copy rules
in place of one for two copies, Inkling (M-87); the Sonnets' declines without a pointer (M-88). One call gave the filter
`file` without the space's name (Qwen3.6 P4 #2, `/logs-…/p4/relocated.bin`), drew a bare `Path … not found` and gave the
whole path at once: not a failure; recorded under M-77.

#### The operator's decisions (round 1, first part)

1. **A3 and the infrastructure-only trials.** Recommended: fix the in-process path (M-102: register the flag-gated tool
   and keep the server's base instructions, as the checkout shim does, or A3 is not comparable) and resume each
   `ppam-b1-<config>`, which runs its trials with only an infrastructure outcome again, 121 in all, A3's 96 included, on
   the same tree (a resume at another harness commit is allowed on one tree); the 122nd, Inkling REn #2, is resumed with
   `rd4-k8-qwen4-nanbeige-inkling`. **`qwen36` retires on 21 December:** its resume first. The other reading: report
   round 1 on 17 scenarios and leave A3 to round 2.
2. **The Claude configs' declines: M-88, M-81, and M-88's reopen clause.** Phase A classed the Sonnets' seven P3
   declines on master L3a under M-81 (the pointer to an unoffered tool). Round 1 removes the pointer, and the Sonnets
   decline more often (11 of 16). M-88's Decision says it reopens "on a decline traced to a tool's text on a server whose
   texts name no missing tool": round 1 is such a server, and **all 14 of its declines (Sonnets P3 11, A5 1; Haiku A5 2)
   echo the `expression` field's warning** that admin-set attributes such as `geo=EU` or `country=…` work only if a
   federation admin has tagged the storages. That warning is the same on all three servers and is true; what it removes
   is the blind `geo=EU` guess, which passes PPAM's oracle with a rule this federation cannot meet. Readings: (a) **M-88,
   L3b**, the scenario underdetermined, the clause met in its letter only (the text traced is accurate), for round 1's
   eleven and, re-read, phase A's seven; (b) keep phase A's seven L3a under M-81, round 1's being another cause; (c)
   reopen M-88 as tool-attributable, the field's warning steering careful models to decline. Recommended: (a), done in
   the file for round 1 with the second reading beside each, and phase A's seven reclassified to M-88 with M-81's reading
   beside them.
3. **M-81's change: keep, revert, or add a factual sentence.** It is the one change that cost PASSes: the Sonnets' P3 is
   16, 9 and 5 of 16 on the snapshot, master and round 1, Haiku's A5 0, 8 and 4 of 8. (a) **Keep**: the pointer's harm
   is gone (no unoffered tool called, 20 trials before); the lost PASSes are blind guesses that passed with unmeetable
   rules (Haiku) and declines on a scenario no text can settle. (b) **Revert** to master's text: it names a tool A5 and P3
   do not offer (design/10, gate 2), and its PASSes were blind. (c) **Add a factual sentence** that the space's
   providers, which its listing names, are the ones a rule can place copies on (design/20's candidate 8): on the
   snapshot, whose field said "discover via list_user_spaces to see which providers are actually present", the Sonnets
   added a rule in P3 in 16 of 16 (naming the providers' ids in 8), though Haiku declined there too (A5 7 of 8, P3 3 of
   8), and at K=8 that sentence cannot be separated from the other texts that differ. Recommended: (a), with (c) as a
   measured candidate for a later batch if the operator wants the Claude configs' P3 back.
4. **M-101.** Three readings of Qwen3.6 D6 #4: (a) L2, the deployment's timeout, lifted in the deployment layer (as
   classified); (b) L3a, the tool turning one space's timeout into a failed listing; (c) the model's, which gave up after
   one timed-out call without calling again. Recommended: (a) for the trial, and M-101's candidate into the next batch
   (the server can prevent it, design/10's "Aim").
5. **Bielik's six P4 failures on the filtered listing.** The filter answered the file's two transfers, newest first, and
   said so; Bielik answered the older (classified the model's, M-94's class, as its phase-A P4 failures were the same
   choice after reading one by one). The other reading: tool-attributable, the result leaving the choice to the model;
   under design/10's rule for the added input, a new tool-attributable failure demotes `list_space_transfers` to
   experimental. Recommended: the model's (one family, the order stated twice in the answer, the same choice without the
   filter), so no demotion.
6. **D5's bold keys** (DeepSeek-V4 #2). Settled PASS: the brief's `key: value` form with markdown emphasis; the other
   reading, FAIL, follows the operator's strict rule for Bielik's labels and Qwen4's glyph. Recommended: PASS.
7. **No demotion and no revert recommended from this part**, subject to decisions 3 and 5. `transfers-k8` has found no new
   tool-attributable failure in its 48 trials so far, of 216 (design/22, "Results"). No change produced a new
   tool-attributable failure; M-81's cost the Claude configs PASSes in A5 and P3 (decision 3).

## Phase C: PPAM's models against the mature server

PPAM's models that are not served today are brought back where possible (Sonnet 4.5, DeepSeek V4-pro,
Devstral-2-123B, GLM-4.7-flash, Granite-4.1-30B), and the PPAM evaluation is repeated with them against the mature
server, in the same form as PPAM's: the 18 scenarios at K=8, scored by the ported oracles, reported in PPAM's three
layers.

## What has to stay runnable

Phase C may come long after phase A, so these must keep working on every commit:

- the PPAM scenario port and its replay check (`make k2val-ppam-replay`);
- the server-under-test path (`--server-checkout`), which runs any server checkout, the snapshot included;
- the PPAM report in PPAM's three layers (`make k2val-ppam-report`);
- a configuration slot for each model, served by whatever endpoint is available then.

## How failures are counted

As design/10 records: harness faults (L1) and deployment faults (L2) are counted apart. A context window filled by the
model's own behaviour (a loop, repeated or redundant calls, reading on past the answer) is a model-behaviour finding,
counted as a failure, with its mechanism and an accommodation candidate. Only a reasonable trace that outgrows the
served context is a deployment fault.
