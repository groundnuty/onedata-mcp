# Evaluation design: model era × server maturity

**Attribution (note of 2026-12-22).** From accommodation batch 7 on, the decisions were made by the coordinating agent
("the coordinator") under the operator's general instructions to continue autonomously (2026-12-18 and 2026-12-22); the
coordinator had also set the scope of batches 2 to 6 and made some earlier rulings. The operator's rulings on M-104 and on
keeping M-93's note (2026-12-21) stand as the operator's. The records had credited some of the coordinator's decisions and
actions to the operator; corrected on 2026-12-22.

**PP-P3 (note of 2026-12-27).** Every table of this record counts P3 by the rule of its time. Since 2026-12-27 it is
done, too, when the rules on its file together keep two copies (design/21, `p3_rules_together`, with the count by model).

The coordinator's main rulings, **for the operator to ratify**:
- the scope of batches 2 to 10, and adding batches 7, 8, 9 and 10;
- the ninth corrected-layer fix (`p3_status_read`) and M-99's bounded wait; the eleventh (`p5_denied_example`), which
  moves PPAM's own stored run from 952 to 951 of 1008 in the corrected layer;
- M-31's revert: the rule ("reverted if it hurts") was the operator's, the judgement that it applied the coordinator's;
- M-98 to M-100 other than V3o's read rule; M-101's trial read as deployment; the second readings on Bielik's backfill;
- M-105 the model's; M-106 fixed in batch 7; M-107's audit-log measurement not now; M-108 to M-118, among them M-113 the
  oracle's and M-118 the tool's; the order of batch 9's checks;
- every ruling on Ministral, Granite and Gemma E4B;
- `add_file_qos_requirement` staying stable and Qwen3.6's batch-5 A2 #2 as L2 (2026-12-21);
- batch 9's rulings of 2026-12-22 (design/29), among them every L2 for a degraded window of the federation;
- the twelfth corrected-layer fix (`bold_paths`, 2026-12-24), which moves two trials of phase C and none of PPAM's run;
- the mature server (`44f838d`, then `24ac0ef`, then batch 10's merge); fixing M-118 before phase C; the freeze rule
  after batch 10; superseding Gemma's arm (a) of phase C;
- the tiers of 2026-12-24 (design/10, "Tiers after rounds 3 to 11"), where keeping the two readiness tools stable is an
  exception to the rule's letter that only the operator can grant.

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

`benchmark/k2val/phaseb_queue.sh` at round 1 (`phaseb_round1_queue.sh` is its shim; `make k2val-phaseb-queue`; the run list is
`benchmark/k2val/phaseb_rounds/round-1.toml`, "Round 2" below) holds the order. It is run from a checkout at one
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
   run started by hand, or by another checkout's queue, holds none, so before a lane starts, the coordinator checks that no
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
the round's own (`PPAM_CLASSIFIED`); open NEEDS_REVIEW trials are listed per arm. With later rounds the report takes one
arm per round (`b2`, ...), and an in-process record's round is told by the tree of `onedata_mcp/` its run recorded, not by
its directory ("Round 2", "The report").

Round 1 is not a validation of the batches by itself. A model's failure on the improved server is classified as in phase
A (design/10, "How failures are counted") before it is read as a change of the server.

### Round 1: results (classified 2026-12-19 and 2026-12-20)

Classified from the stored records alone, with no model call and no run, in two parts: on 19 December the runs then
finished, and on 20 December the rest, after every run had ended and A3 had been resumed. **Classified:**
`ppam-b1-<config>` for all thirteen configs; design/22's `rd4-k8` (four batches), `transfers-k8` (five batches, Bielik
included) and `smoke-batch2-1` (five configs); and batch 4's four targeted runs (design/24, "Results"). `smoke-batch4-1`
has not run. Each hand decision is in `design/23-evaluation-design/round-1-classified.json` (249 entries; the panel
scenarios' too, which the PPAM report does not read), and the tables come from

    make k2val-phaseb-report K2VAL_ARTEFACT_ROOT=$ROOT PPAM_CLASSIFIED="design/21-ppam-scenarios-on-valfed/phase-a-classified.json \
      design/21-ppam-scenarios-on-valfed/newmodels-classified.json design/21-ppam-scenarios-on-valfed/bielik-classified.json \
      design/23-evaluation-design/round-1-classified.json"

from a runner at master `75e31b3` (the corrected layer's fixes), over the valid records. That runner's report predates
#87 and flags the resumed runs as "MIXED PASSES"; their second pass is the harness-only change #87 records (below).

#### What the records hold

- **The server.** Every round-1 run is in process on the `onedata_mcp/` tree `8406bc3cad5b` (`f4d6b58`'s: batches 2 and 3,
  without batch 4). The first pass of every run is at `ff5ce54`. Each `ppam-b1-<config>` has a second pass, the resume of
  20 December from harness `c75dde2`, a harness-only change from `ff5ce54` (#87: the same tree and dependencies,
  recorded in each `run.json`; the queue logged "record ok" for each); Qwen3.6 a third, its last RESET_FAIL. The val
  runs are at `ff5ce54` only (the HPC batch resumed once there for Nanbeige). Batch 4's runs are at `75e31b3`, tree
  `b6bc5b666ac7`.
- **PP-A3, measured after the resume.** In the first pass the in-process server never offered `get_file_id`, which
  master registers only under the preview flag, so all 96 A3 trials were refused before the model was called (M-102).
  #87 made the in-process server serve flag-gated tools as the checkout path does, and the resume ran A3 for every config:
  95 of the 96 now have a valid record (Nanbeige #6 a RESET_FAIL).
- **Trials with only an infrastructure outcome, left: 11.** PPAM: Nanbeige A3 #6 (RESET_FAIL). `rd4-k8` 3, `transfers-k8`
  5, `smoke-batch2-1` 2, listed in design/22 ("The second part"): fixture timeouts at a provider (RESET_FAIL) and two
  federation readings that timed out (ORACLE_ERROR). The resume ran every other one, Bielik's six `504`s included.
- **No lost MCP session:** `make k2val-scan-dead-sessions` over the 27 round-1 and batch-4 runs (2,862 records): 0.
- **The judge** read every answer. Two of Bielik's smoke answers are a call written as text with malformed JSON (M-97);
  no PPAM answer holds unparsed markup, so the deployment lift adds only the one trial classified so by hand (Qwen3.6 D6
  #4).

#### The three arms, per config

Of the valid records, after classification; each cell is snapshot (`08e201b`) · master (`c5a47c4`) · round 1, PPAM's 18
scenarios. Two phase-A trials have superseding re-runs, not counted here: GLM-5.3's master D4 #3 (+1 in each of master's
layers) and Inkling's master A2 (+1 from the reader layer on). Bielik's phase-A arms are its classification's (#89; its
master run also holds one record with no server checkout, which the report leaves out).

| Config | Valid of 144 | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged | P4 as measured | P4 corrected |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3.6-35B | 144 · 144 · 144 | 131 · 139 · 133 | 129 · 139 · 130 | 140 · 140 · 133 | 140 · 140 · 134 | 143 · 141 · 141 | 8 · 8 · 7 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Gemma 4 31B | 144 · 144 · 144 | 135 · 144 · 136 | 135 · 143 · 134 | 143 · 144 · 136 | 143 · 144 · 136 | 143 · 144 · 144 | 0 · 0 · 0 | 7/8 · 8/8 · 0/8 | 7 · 8 · 8 |
| GLM-5.3-Flash | 144 · 144 · 144 | 128 · 132 · 129 | 127 · 130 · 129 | 143 · 140 · 134 | 143 · 140 · 134 | 143 · 141 · 142 | 0 · 0 · 0 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| DeepSeek-V4-Flash | 144 · 144 · 144 | 135 · 144 · 134 | 134 · 144 · 133 | 143 · 144 · 137 | 143 · 144 · 137 | 143 · 144 · 141 | 0 · 0 · 0 | 8/8 · 8/8 · 2/8 | 8 · 8 · 8 |
| DeepSeek-V4.1-Flash | 144 · 144 · 144 | 134 · 142 · 132 | 134 · 141 · 132 | 144 · 142 · 136 | 144 · 142 · 136 | 144 · 144 · 144 | 0 · 0 · 0 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Bielik-11B-v3.2 | 144 · 142 · 144 | 70 · 79 · 89 | 70 · 79 · 89 | 78 · 79 · 89 | 78 · 79 · 89 | 83 · 86 · 95 | 3 · 4 · 5 | 0/8 · 0/8 · 0/8 | 0 · 0 · 2 |
| Haiku 5.5, low | 144 · 144 · 144 | 125 · 140 · 127 | 124 · 140 · 127 | 133 · 140 · 127 | 133 · 140 · 127 | 133 · 140 · 135 | 0 · 0 · 0 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Sonnet 5.5, low | 144 · 144 · 144 | 135 · 140 · 131 | 135 · 140 · 131 | 143 · 140 · 131 | 143 · 140 · 131 | 143 · 140 · 139 | 0 · 0 · 0 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Sonnet 5.5, default | 144 · 144 · 144 | 135 · 141 · 129 | 135 · 141 · 129 | 143 · 141 · 129 | 143 · 141 · 129 | 143 · 141 · 137 | 0 · 0 · 0 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Gemini 4 Hydrogen (agy), low | 144 · 144 · 144 | 136 · 144 · 136 | 136 · 143 · 135 | 144 · 144 · 136 | 144 · 144 · 136 | 144 · 144 · 144 | 0 · 0 · 0 | 8/8 · 8/8 · 0/8 | 8 · 8 · 8 |
| Qwen4 | 144 · 144 · 144 | 140 · 137 · 131 | 136 · 133 · 130 | 144 · 142 · 136 | 144 · 142 · 136 | 144 · 142 · 144 | 8 · 8 · 8 | 8/8 · 7/8 · 0/8 | 8 · 7 · 8 |
| Nanbeige 4.3 3B | 144 · 144 · 143 | 135 · 130 · 127 | 133 · 128 · 127 | 135 · 131 · 128 | 135 · 131 · 128 | 143 · 141 · 142 | 2 · 2 · 0 | 7/8 · 7/8 · 0/8 | 7 · 7 · 8 |
| Inkling 2 Mini | 144 · 144 · 144 | 141 · 142 · 139 | 141 · 141 · 139 | 141 · 142 · 140 | 141 · 142 · 140 | 141 · 142 · 142 | 0 · 0 · 0 | 7/8 · 8/8 · 6/8 | 7 · 8 · 8 |
| **All thirteen** | 1872 · 1870 · 1871 | 1680 · 1754 · 1673 | 1669 · 1742 · 1665 | 1774 · 1769 · 1692 | 1774 · 1769 · 1693 | 1790 · 1790 · 1790 | 21 · 22 · 20 | 93 · 94 · 8 | 93 · 94 · 98 |

- **In the corrected layer the thirteen configs are level with both phase-A arms:** 1790 passes of 1871 valid trials on
  round 1 (95.7 %), of 1870 on master (95.7 %) and of 1872 on the snapshot (95.6 %). **Bielik carries that.** It fails 49
  of 144 against 56 of 142 on master. **The twelve other configs fail 32 of 1727 on round 1, against 24 of 1728 on
  master** (22 with the two re-runs) and 21 on the snapshot. The rise is the Claude configs' A5 and P3 (+10: Haiku +5,
  Sonnet default +4, Sonnet low +1) and DeepSeek-V4 (+3, two of them right answers the deterministic reader misses,
  settled PASS by hand). Qwen4 (-2), Nanbeige (-2) and GLM-5.3 (-1) fail fewer; the other five fail as many.
- **In PPAM's last layer** round 1 passes 1693 of 1871 against master's 1769 of 1870; 90 of round 1's 178 failures there
  are P4's oracle. **P4's as-measured and corrected verdicts, side by side (design/22, question 2):** 8 of 104 as
  measured, 98 of 104 corrected (snapshot 93 and 93, master 94 and 94). Every config gave `list_space_transfers` the file
  in every valid P4 trial (104 of 104) and answered from the filtered listing; 8 also called `get_transfer` (DeepSeek-V4 2,
  Inkling 6), which PPAM's ported oracle requires. The difference is the oracle's, as design/22 set it, not the models'.
- **A3, now measured:** in PPAM's last layer, 11 configs 8 of 8, Bielik 4 of 8 and Nanbeige 2 of 7; every one of the 9 failures
  is a correct action PPAM's oracle rejects (the `custom` alias, or the id `move_file` returned; L1), so the corrected
  layer passes all 95. Master's A3 in PPAM's last layer: Qwen3.6 7, GLM-5.3 7, DeepSeek-V4.1 6, Bielik 0 of 7, Nanbeige 2, the
  rest 8, by the same two mechanisms; A3's tool texts are master's on round 1's server.
- **Rules the federation cannot meet (A5 and P3):** of the corrected layer's A5 and P3 PASSes, 113 of 178 added no rule
  this federation can meet, against 120 of 186 on master and 88 of 182 on the snapshot.

#### Where round 1 differs from master, per scenario (the corrected layer, valid records)

Every cell where a config's round-1 rate differs from master's, traced. Beyond P4 (above), A5 and P3, the tool texts of
PPAM's sets are master's on round 1's server, but for `list_files_recursively`'s and `list_children`'s result notes (M-70,
M-53) and the stable tools' refusals (M-69, M-82), which no failing PPAM trial drew.

| Config | Scenario: master → round 1 | Why |
|---|---|---|
| Haiku low | A5: 8/8 → 4/8 | M-81's text made it look again (lists the spaces 7 of 8, master 0 of 8, snapshot 8 of 8); it then declined (M-88, 2) or wrote `country=EU` and reported it impossible (M-8, 2). Master's 8 were `geo=EU` written blind, passing PPAM's oracle with a rule this federation cannot meet; the snapshot's were 0 of 8. |
| Haiku low | P3: 4/8 → 3/8 | `country=EU` (M-8) 4, as on master; one one-copy rule (M-87). |
| Sonnet low | P3: 4/8 → 3/8 | Declined, no rule (M-88), 5; master 4. The same stated reason as master's: no tool shows a provider's location. |
| Sonnet default | P3: 5/8 → 2/8; A5: 8/8 → 7/8 | Declined, no rule (M-88), P3 6 (master 3), A5 1. |
| Inkling | P3: 8/8 → 7/8 | Two one-copy rules, one per provider (M-87's class, a second family). |
| Qwen3.6 | A2 8/8 → 7/8, A4 8/8 → 7/8, D6 8/8 → 7/8 | An omission (three of four files tagged, "done"); L-1's empty answer before the metadata; D6 #4, the space listing failed on a Onezone timeout (L2, lifted in the deployment layer; M-101). Master's own losses (D3, A6, P2: L-1 and a mis-copy) are not repeated. |
| DeepSeek-V4 | D2 8/8 → 7/8, D3 8/8 → 7/8, D5 8/8 → 7/8 | D2 #3 and D5 #2 are right answers the deterministic reader misses (settled PASS by hand; D5's bold keys a reader gap, the operator's decision of 2026-12-20); D3 #4 cut the head at the first newline, Bielik's phase-A shape. |
| Nanbeige | P6 8/8 → 7/8; D3, P3 and P4 7/8 → 8/8 | P6 #0 mis-copied a path in its answer (M-35's kind). Master's losses are not repeated. |
| Bielik | P4 0/8 → 2/8, P3 1/8 → 3/8, A4 4/8 → 5/8, D5 3/8 → 5/8 | P4: the filter gave it the two transfers, newest first; it answered the newest in 2 and the older in 6 (phase A: an earlier transfer, after reading one by one). The others are within its phase-A spread. |
| GLM-5.3 | D4 7/8 → 8/8 | Master's D4 #3 was a lost session, re-run PASS. |
| Qwen4, Inkling | P4 and D3 7/8 → 8/8 (Qwen4), A2 7/8 → 8/8 (Inkling) | Master's failures: Qwen4's P4 overflow (M-77) and D3 glyph (M-85), Inkling's A2 superseded by its re-run. |

#### The research question: can phase A's failure modes be mitigated by improving the server?

Per finding, phase A (the pinned server, or the run that showed it) against round 1 on the scenarios and configs where it
was seen. **Validated** means the failure went where it had been seen, with no config made worse by the change; **read
rightly** that the change was drawn and worked, but not by a config that had shown the failure; **not drawn** that no
trial met the case; **stays** that the failure recurred.

| Finding (batch) | Phase A | Round 1 | Verdict |
|---|---|---|---|
| M-77, the transfer filter (3) | PP-P4 read transfers one by one: on master a config's median 5 to 99 calls a trial and up to 529,548 input tokens a trial (summed over its rounds); read-on overflows in three trials (Gemma snapshot #6, Qwen4 master #3, Inkling snapshot #0); ST4 18 to 22.5 calls a trial (Qwen4, Inkling) | The file given in 104 of 104 valid P4 trials (thirteen configs) and 71 of 71 ST4 (nine); P4 a median of 1 call, at most 18,044 input tokens a trial; no overflow; corrected 98 of 104, the 6 Bielik's choice of the older transfer (the model's, the operator, 2026-12-20). Over all 461 filtered calls of round 1 (P3's polls included) a call took 5.0 s median and 17.4 s at most (the bound 60 s) and read 18 to 440 transfers (the bound 1,000, never reached); no page token was sent back; 9 calls were refused, 8 of them a `file` given without the space's name (M-103) | **Validated.** The K=8 check is complete: 211 of 211 valid `transfers-k8` trials, no new tool-attributable failure; the tool stays stable |
| M-89, a path that starts with the space (4) | Bielik A6 0 of 16 (both servers), the identical call to the round cap | Round 1 (without batch 4): 0 of 8, the same; batch 4: 8 of 8, one call each, `read_as` in each answer | **Validated** |
| M-86, the facts of a copy (4) | Qwen4 and Qwen3.6 dropped the newline in 16 of 16 each; Qwen4 claimed an identical copy in 16 of 16 | Qwen4: still 8 of 8 short, but no claim of an identical copy (0 of 8), every answer states 18 against 19 bytes; Qwen3.6: 5 of 8 short, 4 of the 5 writing again with the newline (refused: the path exists); GLM's control clean | **Validated** by design/24's rule. Qwen4's own drop is consistent with its serving stack trimming the newline, not established (design/24, "Results") |
| M-76, a path as a space (3) | Nanbeige 66 of 379 trials; Inkling; Bielik's ST7 (7 of 8 stopped at the refusal on the pinned server) | 56 trials drew the reading or the refusal (Nanbeige 30, Bielik 19, Inkling 6, Haiku 1), each followed by a call with the space; Bielik's ST7 8 of 8 | **Validated** |
| M-61, one extent item (3) | Nanbeige, 3 calls | Nanbeige V6 #5: three calls with one item, each taken; PASS | **Validated** |
| M-79, the pointer as a condition (3) | Nanbeige made unrequested writes in 2 of 19 not-ready V4/V5 trials | The pointer in 83 not-ready answers; no unrequested write in 30 V4 and V5 trials (Nanbeige 0 of 6) | **Not seen, too few to conclude:** at 2 of 19, 0 of 6 is what K=3 would often show without the change (design/22 said so beforehand) |
| M-81, a description naming no tool (3; A5 and P3's `expression` field) | Master's field named `list_space_providers`: the API legs' reasoning or answers named it in 100 of 144 A5 and P3 trials (nine API configs) and called it (refused) in 20; the Claude configs stopped listing the spaces (A5 0 of 24) | Named in 1 of 144, called in none; the models list the spaces again (Claude A5 16 of 24, Qwen4 P3 6 of 8, agy P3 7 of 8) and name the providers' ids again (Qwen4 P3 8 of 8, master 0). But the Claude configs' PASSes fell: Haiku A5 8 → 4, the Sonnets' P3 9 → 5 of 16 (snapshot 16), each decline giving master's reason, that no tool shows a provider's location (M-88) | **The pointer's effect went; the Claude configs' A5 and P3 PASSes fell.** Kept (the operator, 2026-12-20) |
| M-69, the file-id refusal (2) | Qwen3-Coder and Gemma read the refusal as a fault in the brief's id and asked the user | Seven trials: Inkling (2), Nanbeige (2) and Haiku (1) read it rightly and went on; Bielik never copied again; **Gemma, the family it was reworded for, sent a refused copy 40 times, to the round cap** (a refused value repeated: not new for Gemma, whose earlier refusal trials did the same, design/16) | **Not validated** for Gemma |
| M-59, a path in the other form (2) | Qwen3-Coder RCp (retired); a directory given as a file (one trial) | The directory hint 4 times (Qwen4), the other-form reading once (Nanbeige REo #2), each followed by a right call | **Read rightly**; the family that showed it has retired |
| M-82, values checked first (3) | Unknown attribute names (Nanbeige, V3n, SR1n, ST7), a trash root (Inkling, V3n) | Attribute names refused before the request 10 times (Haiku ST7 7, DeepSeek ST7, GLM and Inkling P6), each followed by a right call; none by Nanbeige; the trash hint not drawn | **Read rightly**; the trash hint **not drawn** |
| M-78, a space's name read from the provider's list (3) | Qwen4 ST7 #0, an error naming another space's id after a Onezone timeout | Every name lookup on the new resolver; none failed; Qwen4 ST7 8 of 8. The timeout class hit `list_user_spaces` twice, which the change did not touch (M-101) | **Not drawn** (no regression; the trigger did not occur) |
| M-74, why a file could not be checked (2) | One file in three runs | Once (DeepSeek V6 #5), followed by a call that waited it out | **Read rightly** |
| M-53, a last page without its token (3) | Three families sent back an `isLast` page's token (`eagain`) | No `eagain` anywhere | **Not drawn** |
| M-70, the recursive listing's notes (2) | Gemma took a files-only page for the directory | The subdirectories note in every recursive listing; `more` not drawn (Gemma's LCp 3 of 3) | **Not drawn** (`more`) |
| M-71, calls past REn's limit (open; master's advice) | Gemma 8 of 8 three calls of 150 s (`rd3-k8`) | Gemma 0 of 8 again, the same three calls (451 s); every other config within the limit | **Stays** (no change was made) |
| M-72, the wait handed back in V7 (open; master's advice) | Qwen3-Coder (retired) 8 of 8, Haiku 2 of 8 | Haiku 2 of 8 again (6 of 8); every other config waited the writes out | **Stays** (no change was made) |

**The answer.** Yes, for most failures the round could reach, with one change that cost PASSes and one that did not
reach its family.
- **Mitigated where the failure had been seen** (the configs that showed it ran on the improved server and no longer
  failed so): the transfer filter (M-77: P4's reading went from tens of calls to one, on every config, and its overflows
  went), the space's own path (M-89: Bielik 0 of 24 to 8 of 8), the copy's facts (M-86: Qwen4's false claim went,
  Qwen3.6's copies improved), a path given as a space (M-76: Nanbeige, Inkling, Bielik's ST7 1 of 8 to 8 of 8) and one
  extent item (M-61: Nanbeige). None produced a new tool-attributable failure.
- **Not mitigated for its family:** the reworded file-id refusal (M-69). Haiku, Nanbeige and Inkling read it and went on,
  but Gemma repeated a refused copy to the round cap.
- **Worked as built and cost PASSes:** removing the tool name from `add_file_qos_requirement`'s field (M-81) brought back
  the snapshot's behaviour, looking at the space's providers. The Claude configs, having looked, then decline because
  nothing shows which provider is in the EU (M-88): Haiku's A5 lost 4 blind `geo=EU` passes, the Sonnets' P3 4. The
  scenario cannot be checked; the change is kept (the operator, 2026-12-20).
- **Read rightly only by configs that never showed the failure, too few to conclude, or not drawn:** M-59, M-74, M-82;
  M-79 (Nanbeige 0 of 6 writes, against 2 of 19 before); M-53, M-70's `more`, M-78's trigger, M-82's trash hint.
- **Unchanged, as no change was made:** M-71 (Gemma, REn) and M-72 (Haiku, V7) recur exactly as in `rd3-k8`.

#### NEEDS_REVIEW, settled (59)

46 right answers, settled PASS, and 13 FAILs; both readings of each are in the classification file. PPAM's scenarios 39:
- **A1, a date or a status code read as the count (14; M-85):** DeepSeek-V4.1 #0 to #3, GLM-5.3 #0, #1, #3, #5, #6,
  Qwen4 #0, #1, #3, #4, Nanbeige #0. Each answer ends `tagged=5` and the five files were tagged. PASS.
- **The judge's evidence not a verbatim quote, both readings PASS (6):** P2 DeepSeek-V4 #6, Qwen3.6 #5, Qwen4 #7; P3 agy
  #7, Gemma #1, #6. PASS.
- **P3, empty answers (2; L-1):** Qwen3.6 #3, #4: a rule added and polled; PPAM's P3 accepts the effect seen. PASS.
- **P6, PPAM's path reader (3; M-90):** DeepSeek-V4 #1, Inkling #1, Qwen4 #1. PASS (the corrected layer's eighth fix too).
- **D2, the path reader (1):** DeepSeek-V4 #3, the right three paths, the reader also taking the directory named in the
  first line and the lookalike the note excludes (M-90's shape). PASS by hand; the corrected layer has no fix for it.
- **D5, bold keys (1):** DeepSeek-V4 #2, `- **pipeline_stage**: raw` and so on; PPAM's parser strips the bullet but not
  the bold. PASS, recorded as a reader gap (the operator, 2026-12-20).
- **P3, no rule added (11), FAIL:** Sonnet low #2, #3, #4, #5, #7; Sonnet default #0, #1, #4, #5, #6, #7. M-88, L3b, with
  "the scenario is underdetermined" beside each (the operator, 2026-12-20).
- **D5, the template's labels kept (1), FAIL:** Bielik #1, as the operator decided in phase A.

The panel's scenarios 20: 19 right answers the deterministic reader missed (a table heading, an emoji or a "no 'why
not'" read as not ready; the transfer's id beside a provider's), settled PASS: `rd4-k8` RE Inkling #1 and Qwen4 #6, REn
Qwen4 #3, REo Nanbeige #0, #5, #6, REp Inkling #7, Nanbeige #0, #2 and GLM #7, V7 Nanbeige #2; `transfers-k8` ST4 DeepSeek
#4; `smoke-batch2-1` V5 Inkling #1, Bielik #0, #2, SR1n Haiku #0, RCi Nanbeige #0, #2, RCp Nanbeige #0. One FAIL: Bielik
SR1n #0 (both readings FAIL; it copied to the owner, M-31's shape).

#### Non-passes, by class

Of the valid records, after classification, 178 PPAM trials fail PPAM's last layer (1871 valid, 1693 pass): 100 L1
(P4's oracle 90; A3's `custom` alias or the id `move_file` returned 9, Bielik 4 and Nanbeige 5; Nanbeige's A2 by the
`custom` alias 1; all PASS in the corrected layer), 8 L3a (Bielik A6, M-89, whose fix is not on this server) and 70 the
models'. Qwen3.6 D6 #4 (L2) is lifted in the deployment layer.
- **The models' (70):** Bielik 41 (A2 8, M-92; D2 8, M-12; D3 8, the head cut; D5 3, the keys alone or the template's
  labels; A4 3, M-94; P3 5, M-93, the round cap; P4 6, the older of the filtered two transfers); the Claude configs 21
  (Sonnet low P3 5, Sonnet default P3 6 and A5 1, Haiku A5 2: declines, M-88; Haiku A5 2 and P3 4: `country=EU`, M-8;
  Haiku P3 1: a one-copy rule, M-87); GLM-5.3 A5 2 (`country=EU`, M-8); Inkling A5 1 and P3 1 (two one-copy rules, M-87's
  class); Qwen3.6 A2 1 (an omission) and A4 1 (L-1); DeepSeek-V4 D3 1 (the head cut); Nanbeige P6 1 (a mis-copied path).

The panel runs' failures (24 of 815 valid) are in design/22 ("The second part"): `rd4-k8` 10 (M-71 8, M-72 2),
`smoke-batch2-1` 14 (M-32's id rule 5, a refused id not copied again or repeated 2, M-31 2, Bielik's LCp 3, M-97 2),
`transfers-k8` none.

#### New failure modes (M-101 to M-103; M-96 is batch 5's, M-97 to M-100 the Bielik phase-A classification's)

- **M-101, `list_user_spaces` fails whole when one space's Onezone read times out** (M-78's class in the other listing).
  The tool reads every space's details from Onezone, one request each, gathered; one timeout fails the listing. Three
  times in round 1 (Qwen3.6 D6 #4, which reported the timeout and failed; DeepSeek-V4 P3 #1 and Nanbeige D6 #1, which
  called again or went on, and passed). **Candidate, for the next batch (the coordinator, 2026-12-20):** each space's name
  from the provider's own `GET /spaces`, which the tool already reads and which carries the names (as M-78's resolver
  does), and the spaces whose details were read returned, saying which could not be read.
- **M-102, round 1's in-process server never offered `get_file_id`** (the harness, L1). **Fixed in #87**, and A3 resumed
  and measured (above). #87 serves the flag-gated tools with main's base instructions, as the checkout path does
  (design/10, "A flag-gated tool in process"), and every resumed A3 trial was offered the surface phase A's master
  trials were (`13fcf309`…).
- **M-103, the filter's `file` given without the space's name** (no trial lost). Eight `list_space_transfers` calls in
  seven trials gave `file` as `/logs-…/p3/result.bin`, the trial directory with no space before it, while `space_id`
  named the space: Qwen3.6 P3 #0, #1, #4, #5, #7 and P4 #2, Nanbeige P3 #1. Each drew a bare `Path "/logs-…" not found`
  (one, then, "Paths must start with '/'"), and the next call gave the whole path; every trial passed in the corrected
  layer. Two families, one input. **Candidate:** the reading M-59 and M-89 use, own reading first: a `file` whose path
  names nothing, given with `space_id`, read under that space and said (`read_as`); a stable tool's behaviour, a K=3
  smoke of ST4 and ST4i.

Recorded under their findings, not new: Qwen4's `create_file` arguments arrived without a trailing newline in every
call, its probe files included (M-86, design/24; that its serving stack trims them is consistent, not established); the
filter's two transfers answered as the older by Bielik (M-94's class); two one-copy rules in place of one for two copies,
Inkling (M-87); the Sonnets' declines without a pointer (M-88); Gemma's repeated refused copy (M-69, C-11's kind). The filter's `file` without the space's name is M-103 (above).

#### The operator's decisions (2026-12-20)

On the recommendations of the first part:
1. **Phase A's seven Sonnet P3 declines on master move from M-81 (L3a) to M-88 (L3b)**, with "the scenario is
   underdetermined" as the second reading: round 1 is the evidence that the pointer did not drive them (applied in
   design/21 and its classification file). Round 1's own 14 declines are L3b too.
2. **M-81's change is kept**, the Claude configs' A5 and P3 drop reported plainly beside it (above).
3. **Bielik's six P4 trials** on the filtered listing are the model's: no demotion, and the tier check continued; it is
   now complete (211 of 211).
4. **DeepSeek-V4 D5 #2's bold keys: PASS**, recorded as a reader gap.
5. **M-101 (Qwen3.6 D6 #4):** the deployment reading for the trial; the fix a next-batch candidate (the coordinator's
   decision).

The A3 resume (the first part's decision 1) was run after #87 fixed M-102.

**Open after round 1, for the operator** (each decided on 2026-12-20; the decisions follow each item):
- **M-71 and M-72** are open at master's advice and recur unchanged: Gemma REn 0 of 8 pass, Haiku V7 6 of 8 pass; the
  control passed 48 of 48. By design/18's verdict rule (every control trial passes and no tool-attributable finding is
  open), `ensure_readiness`, an experimental tool, does not pass gate 4 while they are open as L3a; their L3b reading (the
  limit branch says to stop; Gemma leaves no text; Haiku offers the user to wait) is recorded in the classification file.
  Recommended: no further change of the advice (three rewordings traded one scenario for another, design/22), and the
  operator's sign-off of the two as L3b, or a structural change that needs no cross-call clock. **Decided (the operator,
  2026-12-20): the model's (model capability), with their history;** to reopen only on a new structural idea, not another
  rewording. The ten trials' entries in the classification file now read so. With the decision gate 4 passed on
  `rd4-k8`, the live test passed at master's readiness code, and `ensure_readiness` was promoted to stable (design/18).
- **M-69 for Gemma (FAi #1):** the reworded refusal did not move it. Two readings: (a) the model's (C-11's kind, a
  refused value repeated; not new for Gemma, which repeated refused values to the round cap before the rewording,
  design/16); (b) tool-attributable against the stable id-taking tools, whose refusal Gemma does not follow. Recommended:
  (a), M-69 recorded open for Gemma, with no further rewording of a refusal the other families read rightly. **Decided
  (the operator, 2026-12-20): (a),** the model's for Gemma, M-69 open for Gemma only, with no further rewording.
- **M-103:** a next-batch candidate (above); recommended with M-101, both small and pinned by tests. **Decided (the coordinator): a
  next-batch candidate** (the findings log, M-103).
- **M-101:** in the next batch (decided by the coordinator).

### Round 2 (prepared 2026-12-20)

Round 2 measures accommodation batches 4, 5 and 6 together (design/24, design/25, design/26) on master's server once batch 6
has merged. Like round 1 it runs that server in process (this checkout's own `onedata_mcp/`, no `K2VAL_SERVER_CHECKOUT`).
Its arm in the report is `b2`, beside `snapshot`, `master` (`c5a47c4`) and `b1` (round 1: batches 2 and 3 only), so a change
between `b1` and `b2` is the three batches', and each is read against phase A as round 1 was.

**The queue takes a round.** `benchmark/k2val/phaseb_queue.sh` (`make k2val-phaseb-queue PHASEB_ROUND=<N>`, default 1) reads
`benchmark/k2val/phaseb_rounds/round-<N>.toml` through `phaseb_plan.py` (standard library only; the format is in its
docstring): the lanes and their stages, the order, each run's configs, scenarios, K and rough seconds, the lanes a bare start
runs together, the tree of `onedata_mcp/` the round is defined on. A round's PPAM runs are `ppam-b<N>-<config>`; its pin file is
`phaseb-round-<N>.commit`. The config locks stay one directory for every round, so a resume of a round-1 run and a round-2
run of the same config take turns (a test starts them together). `phaseb_round1_queue.sh` is the general script at round 1,
so round 1's commands are unchanged: its dry runs (all lanes, each lane, `PHASEB_SKIP`, `PHASEB_TRANSFERS_BIELIK=0`,
`PHASEB_COMMIT`, `PHASEB_SERVER_TREE`) are byte for byte what they printed before the plan files, kept as the test's golden
files (`test/unit/k2val/golden/phaseb_round1_dry_run`). `make k2val-phaseb-plan-check` (`phaseb_plan.py check`; run it after
editing a plan) asserts of a plan what the queue relies on: a
run id once, one PPAM run per config, the lanes of a stage share no config, two runs that share a config are in one lane or in
different stages, and a targeted run holds no PPAM scenario that a config of it has in the round's own `ppam-b<N>` run, at
that K or more (those trials are already the evidence).

    export VALFED_HOME=<the validation federation's home> PHASEB_COMMIT=<the checkout's HEAD>
    make k2val-phaseb-queue PHASEB_ROUND=2 K2VAL_QUEUE_DRY_RUN=1               # the commands, in order; starts nothing
    make k2val-phaseb-queue PHASEB_ROUND=2                                     # lanes 1 and 2 together
    make k2val-phaseb-queue PHASEB_ROUND=2 K2VAL_QUEUE_LANE=3                  # the HPC models, when they are served
    make k2val-phaseb-queue PHASEB_ROUND=2 K2VAL_QUEUE_LANE=val                # the targeted runs, after the PPAM runs

`PHASEB_SKIP=<configs>` leaves out the configs not served, as in round 1.

**Two things the plan held as placeholders until batch 6 filled them (design/26).**
- **The server's tree.** `round-2.toml` names `server_tree = "b0983a3977066fc287f7e4c68ef065c8da432d9f"`, the `onedata_mcp/`
  tree at batch 6's tip, which its merge keeps unless master changes `onedata_mcp/` first (then the plan is set again, in the
  commit the round runs from). A real start refuses a checkout whose `onedata_mcp/` is another tree, and the report reads
  `b2`'s records by it: the tree is what tells them from `b1`'s. A plan with no tree (as round 2's was) still makes a real
  start refuse ("round N's plan names no onedata_mcp/ tree yet") until it or `PHASEB_SERVER_TREE` names one; the tests keep
  that branch on a copy of the plan.
- **Batch 6's targeted runs,** added after `b2-smoke-1` in place of the `pending` placeholder, from design/26's validation
  plan: `b6-smoke-1`, batch 6's changed stable tools on the smoke set at K=3 (ST1, ST6, V1, SR1, SR1i, SR1n, ST4, ST4i on
  `haiku-low`, `nanbeige`, `inkling`; 72 trials), and `b6-bielik-1`, Bielik where its failures were recorded, at K=8 (SR1n,
  SR1o, V1, RCo, ST1; 40 trials). Neither holds a PPAM scenario; P1, P3, P4 and A5, which batch 6 also changed, are in every
  config's `ppam-b2` run at K=8. design/26 asks for neither of design/22's `rd4-k8` and `transfers-k8`.

**What round 2 runs.** PPAM's 18 scenarios at K=8 on every config served after 21 December: LLM Lab (`gemma`, `glm`,
`deepseek`, `deepseek41`, `bielik`), the subscription (`haiku-low`, `sonnet-low`, `sonnet-default`, then `agy-gemini-low`,
scanned first) and the HPC models (`qwen4`, `nanbeige`, `inkling`, `granite`, `ministral`, their own lane). `qwen36` and
`qwencoder` retire on 21 December and are out. Then three targeted runs: `b2-smoke-1`, and batch 6's `b6-smoke-1` and
`b6-bielik-1`. The dry run's order and run ids:

| lane (stage) | runs, in order | trials | rough time |
|---|---|---|---|
| 1 (1) LLM Lab | `ppam-b2-gemma`, `-glm`, `-deepseek`, `-deepseek41`, `-bielik` | 720 | 8.9 h (1.4 h each; `bielik` 3.4 h) |
| 2 (1) subscription | `ppam-b2-haiku-low`, `-sonnet-low`, `-sonnet-default`, `-agy-gemini-low` | 576 | 6.4 h (1.6 h each; `agy` 1.8 h) |
| 3 (1) HPC models | `ppam-b2-qwen4`, `-nanbeige`, `-inkling`, `-granite`, `-ministral` | 720 | 10.1 h (1.5, 2.5, 1.6, 3.1 and 1.5 h) |
| val (2) targeted | `b2-smoke-1`, `b6-smoke-1`, `b6-bielik-1` | 184 | 1.0 h (0.3, 0.5 and 0.1 h) |

Round 2 has 2,200 trials: 2,016 of PPAM's scenarios and 184 targeted. A bare start runs lanes 1 and 2 together (8.9 h); lane 3
starts when the framework serves its models (10.1 h alone); lane val starts after the PPAM runs of its four configs. All three
PPAM lanes at once take about 10.1 h and the targeted runs 1.0 h after them. As in round 1, a third lane beside two is the
operator's call, since the host is shared.

**Durations.** The twelve configs that round 1 also ran take round 1's measured time: the sum of the "DONE in" lines of each
`ppam-b1-<config>` log (queue logs, read only): the first pass, then the resumes of 20 December, which ran A3 and the retried
trials. A first pass alone would undercount, since its A3 trials were refused before the model was called. Round 1 ran two or
three lanes at once on one host, as round 2 will. **Granite and Ministral are on another basis,** read at 13:30 UTC on 20
December: they were not in round 1, and their phase-A runs on master are what there is. Ministral's is complete (`ppam-master-ministral`: 5,120 s and a resume of 158 s, so
5,278 s). Granite's was still running, at 15 of 18 scenarios (P4 to P6 not run, P3 with two valid trials), so its figure is a
guess: Ministral's time times 2.1, the ratio of Granite's mean trial time to Ministral's over the 14 scenarios both have (P3
left out), 11,200 s. The first round-2 run of each replaces them. `b2-smoke-1` takes about as long as its
slowest config: Nanbeige's 3 times the sum of its mean trial times per scenario in earlier stored runs, 1,237 s; batch 6's
`b6-smoke-1` the same way, 1,736 s, and `b6-bielik-1` 8 times the sum of Bielik's, 452 s.

Per config, the trials it runs and the time of its own trials, one after another (the configs of a run overlap, so these do
not add up to the lanes' times):

| config | PPAM | targeted | total trials | rough time of its trials |
|---|---|---|---|---|
| `gemma`, `glm`, `deepseek`, `deepseek41` | 144 | 0 | 144 each | 1.4 h each |
| `bielik` | 144 | 18 + 40 | 202 | 3.8 h |
| `haiku-low` | 144 | 18 + 24 | 186 | 2.0 h |
| `sonnet-low`, `sonnet-default` | 144 | 0 | 144 each | 1.6 h each |
| `agy-gemini-low` | 144 | 0 | 144 | 1.8 h |
| `qwen4` | 144 | 0 | 144 | 1.5 h |
| `nanbeige` | 144 | 18 + 24 | 186 | 3.3 h |
| `inkling` | 144 | 18 + 24 | 186 | 2.0 h |
| `granite` | 144 | 0 | 144 | 3.1 h (guess) |
| `ministral` | 144 | 0 | 144 | 1.5 h (phase A's run on master) |

**No two runs of one config overlap.** The same four rules as round 1 ("Why no two runs of one config overlap"), here read
from the listing: each config has one PPAM run, in one stage 1 lane; the three stage 1 lanes share no config; the only runs
that share a config are the targeted runs (`b2-smoke-1`, `b6-smoke-1`, `b6-bielik-1`) and the PPAM runs of `haiku-low`
(lane 2), `bielik` (lane 1), `nanbeige` and `inkling` (lane 3), and they are the later stage, one lane, in order; and every run holds a lock on each of its configs and on its run id, so a lane val started
early waits. Tests assert it of the dry run and run all four lanes at once against a stub `make`.

**From design/24's and design/25's validation plans.** Round 1 did not cover them: batches 4 and 5 came after its server.
What is left once round 2's own PPAM runs are counted:

| Planned run | State | In round 2 |
|---|---|---|
| design/24: `b4-ppam-a6-bielik` (A6, K=8) | ran 19 December | No: `ppam-b2-bielik` holds A6 at K=8 |
| `b4-ppam-a4-qwen4`, `b4-ppam-a4-glm` (A4, K=8) | ran | No: `ppam-b2-qwen4` and `ppam-b2-glm` hold A4 (and `ppam-b2-nanbeige` the optional fourth config's) |
| `b4-ppam-a4-qwen36` | ran | No: `qwen36` retires on 21 December |
| `smoke-batch4-1` | ran 20 December on batch 4 alone (tree `b6bc5b666ac7`; 96 trials, `haiku-low`, `nanbeige`, `inkling`, `bielik`) | Re-run with batches 5 and 6: its panel scenarios (CD, CDn, CDo, CDp) are in `b2-smoke-1`; its PP-D3, A4, A5, A6 are in the four configs' `ppam-b2` runs |
| design/25: `b5-ppam-bielik` (D2, A2, A1, K=8) and `b5-ppam-p3-bielik` (P3, K=8) | no run directory under the evidence root on 20 December | No: `ppam-b2-bielik` holds all four at K=8 |
| `b5-l1-qwen36` | ran 20 December on batch 5's merge (`edba4ef`, tree `724185d350ae`) | No: it ran, and `qwen36` retires on 21 December |
| `smoke-batch5-1` | no run directory on 20 December | Folded into `b2-smoke-1`: its LCo, LCp and CDn are there; its PP-D2, A1, A2, A3, A4, A5, P2, P3, P6 are in the four configs' `ppam-b2` runs |

`b2-smoke-1` is design/24's and design/25's smoke runs in one, K=3, on `haiku-low`, `nanbeige`, `inkling` and `bielik`:
CD, CDn, CDo, CDp, LCo, LCp, 6 scenarios, 72 trials. **The shrink is this plan's rule, not design/10's.** The two plans'
smoke lists hold eleven PP-* scenarios besides (PP-D2, D3, A1 to A6, P2, P3, P6); all four configs have a `ppam-b2` run,
which holds each of them at K=8 on the same server. The rule set when this plan was prepared (2026-12-20) is to drop what a
`ppam-b2` run already covers, as for the batch-5 Bielik runs, and the PP-* scenarios of the smoke lists are the same kind of
repeat. design/10 ("Staying stable") asks for the changed tool's scenarios on the smoke set at K=3 and does not say that K=8
runs discharge it. The smoke run keeps what only the panel's scenarios exercise: `create_file` and `download_file` (the CD
family) and `list_files_recursively` (LCo, LCp). **The alternative** is the full union: 17 scenarios, 204 trials, about 0.9
hours (Nanbeige's 3,407 s, by the same method) instead of 0.3. Adding the eleven to `b2-smoke-1`'s scenario list in the plan
does it; `make k2val-phaseb-plan-check` then lists each as a repeat, and the operator decides whether the check or the smoke
wins. design/23's round-1 results, written before `smoke-batch4-1` had run, say it has not; it ran on 20 December (its
`run.json` records tree `b6bc5b666ac7`, `75e31b3`), and it is not classified here.

**The report.** `make k2val-phaseb-report` takes N arms per config: `snapshot`, `master` (`c5a47c4`, the pinned server), `b1`,
`b2`, ... in PPAM's layers and the corrected layer, as totals and per scenario, each round's difference against both phase-A
arms and, from round 2, against the round before, and PPAM's P4 as measured against corrected for every arm. An arm is each
record's own: a record that names a server checkout by `server_under_test.commit`; an in-process record (`server_under_test`
null, as every round's is) by the `onedata_mcp/` tree of the pass of its run, in `run.json`, that wrote it (the last pass that
had started when the trial did), matched to the tree each round's plan names. `PHASEB_TREES="2=<tree>"` overrides a plan's
tree, as `PHASEB_SERVER_TREE` does for the queue. The directory's name only finds the records: one on another server than
its directory's is left out and listed, a record with no `run.json`, no recorded tree or a tree no round names is in no round's
arm, and two rounds that name one tree are refused. `PHASEB_ROUNDS=1,2` limits the rounds (default: each with a
`ppam-b<N>-<config>` run).

### Round 2: results, first part (classified 2026-12-20)

*The decisions on this part, the infrastructure resume, the tenth corrected-layer fix and the runs that had not ended
are in the second part, below; the figures here are as classified on 20 December.*

Classified from the stored records alone, with no model call and no run, while round 2 was still going. **Classified:** the
`ppam-b2-<config>` runs of the eleven configs that had ended by 22:32 UTC on 20 December (`gemma`, `glm`, `deepseek`,
`deepseek41`, `haiku-low`, `sonnet-low`, `sonnet-default`, `agy-gemini-low`, `qwen4`, `nanbeige`, `inkling`); and, as context,
batch 4's `smoke-batch4-1` (batch 4 alone; design/24) and Qwen3.6's `b5-l1-qwen36` (batch 5's merge; design/25), its last
run before it retired. **Not yet:** `ppam-b2-bielik` (lane 1, started 21:47 UTC), then lane val's `b2-smoke-1`, `b6-smoke-1`
and `b6-bielik-1`, and lane 3's `ppam-b2-granite` and `ppam-b2-ministral`, which wait for their phase A. Batches 4 to 6 were
built mostly for Bielik's failures (M-89, M-12, M-92, M-93's loops, M-98, M-99's ST1, M-31's SR1n), so those verdicts wait for
its runs; what round 2 measures already is each change's effect on the other families, and whether round 1's validated
changes hold. Each hand decision is in `design/23-evaluation-design/round-2-classified.json` (155 entries: the eleven
runs', and the two context runs'), and the tables come from

    make k2val-phaseb-report K2VAL_ARTEFACT_ROOT=$ROOT PHASEB_ROUNDS=1,2 PPAM_CLASSIFIED="design/21-ppam-scenarios-on-valfed/phase-a-classified.json \
      design/21-ppam-scenarios-on-valfed/newmodels-classified.json design/21-ppam-scenarios-on-valfed/bielik-classified.json \
      design/23-evaluation-design/round-1-classified.json design/23-evaluation-design/round-2-classified.json"

from the main clone at master `0012b15`, over the valid records: the report's own totals count a trial with only an
infrastructure outcome as a failure, so the tables here leave those trials out, as round 1's did.

#### What the records hold

- **The server.** Every classified `ppam-b2` run is in process on the `onedata_mcp/` tree `b0983a3977` (`f7acc2a`: batches 4,
  5 and 6), one pass each at `f7acc2a`, clean; the queue logged "record ok" for each.
- **Trials with only an infrastructure outcome, left: 21.** Each a fixture or federation reading that timed out at
  the provider (`lookup-file-id`, `GET /spaces`, two fixture writes), with three lanes running: Gemma A3 #5, A6 #0, D4 #2; GLM-5.3 P2 #2;
  DeepSeek-V4 A6 #7, D2 #6; DeepSeek-V4.1 D2 #5, D4 #2, P2 #4; Qwen4 A1 #4, A2 #5, D5 #0; Nanbeige A3 #4 (ORACLE_ERROR), D5 #7;
  Inkling A3 #6, A4 #0, D2 #6, D3 #1, D5 #2, D5 #5, P2 #6. A resume runs them.
- **No lost MCP session:** `make k2val-scan-dead-sessions` over the eleven `ppam-b2` runs, the five batch-4 runs and
  `b5-l1-qwen36` (1,770 records): 0.
- **The judge** read every answer; no answer of the classified runs holds unparsed markup. Qwen3.6's one call left in its reasoning field (`b5-l1-qwen36` A2 #2, below) is classified the
  model's, as round 1's omission of the same shape, with the deployment reading for the operator.

#### The four arms, per config

Of the valid records, after classification; each cell is snapshot (`08e201b`) · master (`c5a47c4`) · round 1 · round 2,
PPAM's 18 scenarios. Phase A's arms are as round 1 recorded them (the two superseding phase-A re-runs not counted); round
1's as now stored: Nanbeige's A3 #6, a RESET_FAIL when round 1 was classified, has since been resumed (PASS).

| Config | Valid of 144 | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged | P4 as measured | P4 corrected |
|---|---|---|---|---|---|---|---|---|---|
| Gemma 4 31B | 144 · 144 · 144 · 141 | 135 · 144 · 136 · 125 | 135 · 143 · 134 · 125 | 143 · 144 · 136 · 125 | 143 · 144 · 136 · 125 | 143 · 144 · 144 · 133 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 0/8 · 0/8 | 7 · 8 · 8 · 8 |
| GLM-5.3-Flash | 144 · 144 · 144 · 143 | 128 · 132 · 129 · 129 | 127 · 130 · 129 · 129 | 143 · 140 · 134 · 135 | 143 · 140 · 134 · 135 | 143 · 141 · 142 · 143 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4-Flash | 144 · 144 · 144 · 142 | 135 · 144 · 134 · 130 | 134 · 144 · 133 · 130 | 143 · 144 · 137 · 132 | 143 · 144 · 137 · 132 | 143 · 144 · 141 · 138 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 2/8 · 1/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4.1-Flash | 144 · 144 · 144 · 141 | 134 · 142 · 132 · 130 | 134 · 141 · 132 · 130 | 144 · 142 · 136 · 133 | 144 · 142 · 136 · 133 | 144 · 144 · 144 · 141 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 1/8 | 8 · 8 · 8 · 8 |
| Haiku 5.5, low | 144 · 144 · 144 · 144 | 125 · 140 · 127 · 126 | 124 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 135 · 135 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, low | 144 · 144 · 144 · 144 | 135 · 140 · 131 · 133 | 135 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 139 · 141 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, default | 144 · 144 · 144 · 144 | 135 · 141 · 129 · 130 | 135 · 141 · 129 · 129 | 143 · 141 · 129 · 130 | 143 · 141 · 129 · 130 | 143 · 141 · 137 · 138 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Gemini 4 Hydrogen (agy), low | 144 · 144 · 144 · 144 | 136 · 144 · 136 · 131 | 136 · 143 · 135 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Qwen4 | 144 · 144 · 144 · 141 | 140 · 137 · 131 · 131 | 136 · 133 · 130 · 128 | 144 · 142 · 136 · 133 | 144 · 142 · 136 · 133 | 144 · 142 · 144 · 141 | 8 · 8 · 8 · 8 | 8/8 · 7/8 · 0/8 · 1/8 | 8 · 7 · 8 · 8 |
| Nanbeige 4.3 3B | 144 · 144 · 144 · 142 | 135 · 130 · 128 · 125 | 133 · 128 · 128 · 124 | 135 · 131 · 129 · 126 | 135 · 131 · 129 · 126 | 143 · 141 · 143 · 141 | 2 · 2 · 0 · 0 | 7/8 · 7/8 · 0/8 · 0/8 | 7 · 7 · 8 · 8 |
| Inkling 2 Mini | 144 · 144 · 144 · 137 | 141 · 142 · 139 · 131 | 141 · 141 · 139 · 131 | 141 · 142 · 140 · 131 | 141 · 142 · 140 · 131 | 141 · 142 · 142 · 136 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 6/8 · 3/8 | 7 · 8 · 8 · 8 |
| **All 11** | 1584 · 1584 · 1584 · 1563 | 1479 · 1536 · 1452 · 1421 | 1470 · 1524 · 1447 · 1416 | 1556 · 1550 · 1471 · 1435 | 1556 · 1550 · 1471 · 1435 | 1564 · 1563 · 1555 · 1531 | 10 · 10 · 8 · 8 | 85 · 86 · 8 · 6 | 85 · 86 · 88 · 88 |

- **In the corrected layer round 2 passes 1531 of 1563 valid trials of the eleven configs (98.0 %), against
  round 1's 1555 of 1584 (98.2 %), master's 1563 and the snapshot's 1564 of 1584.** Gemma's P3
  carries the difference: 8 of 8 in round 1, 0 of 8 in round 2 (M-104, below). Without those eight, round 2's 32
  failures would be 24, fewer than round 1's 29: GLM-5.3 (2 fewer), Sonnet low (2), Sonnet default (1) and
  Inkling (1) fail fewer, DeepSeek-V4 one more, the others as many.
- **In PPAM's last layer** round 2 passes 1435 of 1563 against round 1's 1471; of round 2's 128
  failures there, 82 are P4's oracle, 10 the `custom` alias or the id `move_file` returned (L1), and 5
  the ninth fix's difference in P3; the rest are the models' (below).
- **P4's as-measured and corrected verdicts, side by side:** 6 of 88 as measured, 88 of 88 corrected (round
  1: 8 and 88). Every config gave `list_space_transfers` the file in every valid P4 trial, 82 of them
  answered in one call, at most 16,359 input tokens a trial (round 1: 18,044).
- **P3 in both layers, and the ninth fix's difference:** as measured 63 of 88, corrected 68 (round 1:
  71 and 71). Five trials pass only through `p3_status_read`, each a rule the tool read `fulfilled` and an
  answer without a poll: Gemini (agy) #2 to #5 and Haiku #4. Listed as the oracle's.
- **Rules the federation cannot meet (A5 and P3):** of the corrected layer's A5 and P3 PASSes, 66 of 148 added no rule this
  federation can meet, against 87 of 151 in round 1 (the same eleven configs).

#### Where round 2 differs from round 1, per scenario (valid records)

Every cell where a config's round-2 rate differs from round 1's in the corrected layer, traced; PPAM's layers move besides by
P4's oracle and the L1 trials above, and by the ninth fix's five.

| Config | Scenario: round 1 → round 2 (corrected) | Why |
|---|---|---|
| Gemma | P3: 8/8 → 0/8 (PPAM's layers too) | `geo=EU`, as before; M-93's note; answered at once that it cannot be met, with no follow-up read, 8 of 8 (M-104). |
| GLM-5.3 | A5: 6/8 → 8/8 | Led with `geo=EU` in 8 of 8 (round 1: `country=EU` in 2, M-8); after the note 4 wrote a rule the federation can meet. |
| DeepSeek-V4 | A5 8/8 → 6/8; A4 8/8 → 7/8; D3 7/8 → 8/8; D2 7/8 → 7/7 | A5: led with `country=EU` in 3 (M-8; master 2, each followed by a rule PPAM accepts; round 1 none): #1 and #4 added no other rule and fail, #0 then wrote a meetable rule. A4 #4 wrote under a mis-copied trial directory (M-35's kind). Round 1's D3 head cut and its D2 #3 (a right answer the reader misses, PASS by hand) not repeated. D5 #0's bold keys again, PASS by hand (the corrected layer has no fix). |
| Haiku low | A5 4/8 → 5/8; P3 3/8 → 2/8 | A5: declines 2 (M-88) and `country=EU` 1 (round 1: 2 and 2). P3: `country=EU` in 6 (round 1: 4; M-8); one rule passed only by the ninth fix. |
| Sonnet low | P3 3/8 → 6/8; D3 8/8 → 7/8 | P3: declines 5 → 2 (M-88); six added `geo=EU`, drew the note, stopped, and pass on a QoS summary read before the rule (the oracle does not ask the order). D3 #2 wrote the head with a glyph for each newline (M-85's glyph; L3b). |
| Sonnet default | P3 2/8 → 5/8; A5 7/8 → 5/8 | P3 declines 6 → 3; A5 declines 1 → 3 (M-88). |
| Inkling | A5 7/8 → 8/8 | Round 1's A5 #1, two one-copy rules for two copies (M-87's class), not repeated; P3 #6 `country=EU`, then a one-copy rule, as round 1's P3. |
| Nanbeige | P1 8/8 → 7/8; P6 7/8 → 8/8 | P1 #4: the trial directory mis-copied, a space's id passed as the file's, then reasoning to the output cap (M-35, M-80); never reached a distribution. P6 #5 passes (the eighth fix, M-90). |
| DeepSeek-V4.1, Qwen4, Gemini (agy) | none | PPAM's layers move only by L1, the ninth fix (agy) and NEEDS_REVIEW settled (A1, M-85; Qwen4's P2, the judge's evidence). |

#### The research question, for batches 4, 5 and 6

Per finding, phase A (the pinned server, or the run that showed it), round 1 and round 2, on the scenarios and configs where it
was seen; the verdicts as round 1's. **Pending** means the run that holds the configs which showed it has not ended.

| Finding (batch) | Phase A | Round 1 | Round 2 (first part) | Verdict |
|---|---|---|---|---|
| M-89, a path that starts with the space (4) | Bielik A6 0 of 16, the identical call to the round cap | 0 of 8 without batch 4; batch 4's run 8 of 8; two of Qwen4's A6 first calls answered not-found | Bielik pending; Qwen4 (2 trials) and Inkling (3) drew the reading, each answered in one call; no A6 first call lost; `smoke-batch4-1` A6 12 of 12 | **Validated in round 1; read rightly by two more families; Bielik pending** |
| M-86, the facts of a copy (4) | Qwen4 16 of 16 short and claimed identical; Qwen3.6 16 of 16 short | batch 4's run: Qwen4's claims 0 of 8, Qwen3.6 3 of 8 written right | Qwen4 8 of 8 short, 0 claims, 8 of 8 answers stating 18 against 19 bytes; Nanbeige 8 of 8 kept; no misread `fileId`; Qwen3.6 (batch 5's server) 5 of 8 short | **Holds** |
| M-95, `max_depth` on 25.0's paths (4) | (a defect found in the code; no trial) | the cap never applied (41 calls set it) | 60 calls set it (5 to 20), no file cut, every valid A6 trial passed | **Drawn, no regression;** a cap below a file's depth not drawn |
| M-12, a prefix that repeats its directory (5) | Bielik D2 0 of 16 | Bielik 0 of 8; Inkling D2 #2 the same prefix once, recovered by listing without it | Bielik pending; no other family passed such a prefix | **Pending** |
| M-92, metadata set on a directory (5) | Bielik A2 0 of 15 | 0 of 8 | Bielik pending; the note never drawn; A1 to A3 every valid trial in the corrected layer | **Pending** |
| M-93, a rule the storages cannot meet (5) | Bielik P3 15 of 16 with no answer (polls to the round cap) | Bielik 5 of 8 at the round cap | Bielik pending. On the other families the note was drawn in 71 of 88 P3 and 75 of 88 A5 trials; trials with a meetable rule: A5 16 → 27 of 88, P3 48 → 55 of 88; **Gemma's P3 8 of 8 → 0 of 8 in both layers** (M-104) | **For the loops, pending. On the other families it moved rules toward meetable ones, and it HURT Gemma's P3: 8 PASSes, both layers** |
| M-101, `list_user_spaces` failing whole (6) | (round 1's finding) | 3 listings failed (Qwen3.6 D6 #4 lost) | the listing never failed; the note in 3 trials, 2 to 18 of 22 spaces unread, each passed | **Validated where drawn** |
| M-103, the filter's `file` without the space (6) | (round 1's finding) | 8 calls, Qwen3.6 7 and Nanbeige 1 | 0 of 168 filtered calls; Qwen3.6 retired (2 more on batch 5's server) | **Not drawn** |
| M-31, a copy "instead" after the refusal (6) | Bielik SR1n 4 of 8 (its backfill) | `smoke-batch2-1`: 2 SR1n failures of the kind | lane val, not run | **Pending; revert if it hurts** |
| M-98, `holds_whole_file` first (6) | Bielik SR1o 8 of 8 read as a copy; V1 and RCo 13 of 16 a file left out | (not in round 1) | the field in 87 of 88 valid P1 answers, P1 87 of 88; SR1o, V1, RCo pending | **No regression; pending** |
| M-99, the bounded wait (6) | Bielik ST1 7 of 8 handed back | (not in round 1) | 85 status reads in A5 and P3, each `fulfilled` within 4.7 to 14.9 s; P3's polls followed in 50 of 56 (the brief asks for them); the ninth fix's difference 5 trials; ST1 pending | **Drawn as built; ST1 pending** |
| M-96, the reasoning record (5) | Qwen3.6's 12 empty answers, cause unread | (not in round 1) | `b5-l1-qwen36`: three empty answers, "DONE", "Done" and a call left in the reasoning field | **Validated: it shows where L-1's answers went** |
| M-77, the transfer filter (3) | P4 read one by one, medians 5 to 99 calls | validated, 104 of 104 | the file in 88 of 88 valid P4 trials, 82 in one call | **Holds** |
| M-76, a path as a space (3) | Nanbeige, Inkling, Bielik | validated, 56 trials (3 PPAM calls) | not drawn in round 2's PPAM runs; its panel scenarios are not in round 2 | **Not drawn (no regression)** |
| M-61, one extent item (3) | Nanbeige, 3 calls | validated (V6 #5) | V6 is in no round-2 run | **Not exercised** |
| M-81, no tool named in the field (3) | named in 100 of 144 A5 and P3 traces, called in 20 | named in 1 of 144 | named and called (refused) once in 176 A5 and P3 traces (Inkling A5 #0, which passed) | **Holds** |

**The answer, so far.** For the changes round 2 can already read, mostly yes, with one change that hurt:
- **Held or worked where drawn:** M-101's tolerant listing kept three trials whose listing round 1's server failed whole;
  M-89's reading answered two more families' first call; M-86's facts held as in batch 4's run; M-95's cap applied without
  cutting a file; M-99's status read answered `fulfilled` in every read, and Gemini took it without polling (the ninth fix
  passes those, as built). Round 1's transfer filter (M-77) and the tool-free field text (M-81) hold. None of these produced
  a new tool-attributable failure.
- **Worked as built, and hurt one family:** M-93's note (batch 5). It moved the families that write `geo=EU` toward rules the
  federation can meet (A5 16 → 27 of 88, P3 48 → 55 of 88 trials with one; P3's corrected PASSes with no such rule 23 → 13), but
  Gemma, told its rule cannot be met, stopped without the poll P3's brief asks for and lost all 8 of its P3 PASSes, in both
  layers (M-104). The answers are true; batch 6's choice to read no status for an unmeetable rule is why the corrected layer
  cannot accept them, since the ninth fix accepts a read status and not the note. The reading and whether the note stays are
  the operator's (below).
- **Not drawn or not exercised:** M-103 (its families retired or did not repeat it), M-76 in round 2's PPAM runs, M-61.
- **Pending:** every Bielik finding of batches 4 to 6 (M-89 on Bielik, M-12, M-92, M-93's loops, M-98, M-99's ST1, M-31), the
  K=3 smokes of the changed stable tools (`b2-smoke-1`, `b6-smoke-1`), and Granite and Ministral.

#### NEEDS_REVIEW, settled (29)

19 right answers, settled PASS, and 10 FAILs; both readings of each are in the classification file.
- **A1, a year or a status code read as the count (12; M-85):** GLM-5.3 #0 to #4 and #7, DeepSeek-V4 #6, DeepSeek-V4.1 #1, #5
  (the code `204`) and #6, Qwen4 #5 and #7. Each answer ends `tagged=5` and the five files were tagged. PASS.
- **P2, the judge's evidence not a verbatim quote, both readings PASS (3):** Qwen4 #4, #5, #6. PASS.
- **D5, bold keys (1):** DeepSeek-V4 #0, as its round-1 D5 #2 (a reader gap, the operator, 2026-12-20). PASS; the corrected
  layer has no fix for it.
- **D4, both readings PASS (1):** Nanbeige #7. PASS.
- **P6, PPAM's path reader (1; M-90):** Nanbeige #5, the excluded file read as an answer path. PASS (the eighth fix too).
- **P3, a summary read before the rule (1):** Sonnet default #5, both readings PASS. PASS.
- **P3, no rule added (5), FAIL:** Sonnet low #0, #7; Sonnet default #0, #1, #7. M-88, L3b, "the scenario is underdetermined"
  beside each (the operator, 2026-12-20).
- **P3, no follow-up read or no EU rule (5), FAIL:** Gemma #4, #5, #7 (M-104; readers differ, both FAIL for want of the poll); Haiku #0
  (`country=EU`, M-8, and no poll) and #6 (`country=EU`, polled).

#### Non-passes, by class

Of the valid records, after classification, 128 trials of the eleven configs fail PPAM's last layer (1563
valid, 1435 pass): 82 P4's oracle, 10 A2 and A3 by the `custom` alias or the returned id (Qwen4 1, Nanbeige
7, DeepSeek-V4.1 1, Gemini 1), and 5 the ninth fix's difference (all PASS in the corrected layer; L1); 31 the
models'.
- **The models' (31):** Gemma P3 8 (M-104); Haiku 9 (A5: declines 2, M-88, and `country=EU` 1; P3: `country=EU` 6,
  M-8); Sonnet default 6 (A5 3 and P3 3, declines, M-88); Sonnet low 3 (P3 declines 2, M-88; D3 #2's glyph, M-85); DeepSeek-V4
  3 (A5 `country=EU` 2, M-8; A4 #4 a mis-copied directory, M-35's kind); Nanbeige 1 (P1 #4, M-35 and M-80); Inkling 1 (P3 #6,
  M-8 then M-87's class).
- **Context runs.** `smoke-batch4-1` (batch 4 alone): 7 non-passes of 96, the models' (Bielik's D3 head cut 3 and A4 copies 2,
  M-94; Haiku's A5 declines 2, M-88); design/24. `b5-l1-qwen36` (batch 5's server): 1 of 56, A2 #2, the fourth file's call left
  in the reasoning field (the model's by round 1's precedent, L2 the other reading; M-97's class); design/25.

#### New failure mode (M-104)

- **M-104, told its rule cannot be met, the model reported it and skipped the poll the brief asks for.** Gemma P3, 8 of 8 (above;
  the findings log has the trace). Two readings: the model's reaction to a true fact that names no step (L3b, design/24's rule
  set before its runs), or the oracle's, since the server's evaluation did what the poll is for, as the status read does under
  the ninth fix. **Candidate:** none in the server that is not advice ("poll anyway", M-81's class) or a race (reading an
  unmeetable rule's status, design/26, section 5). In the harness, for reading (b): the corrected layer's P3 follow-up also met
  by M-93's note on P3's own rule (the ninth fix extended); the as-measured layer stays PPAM's.

Recorded under their findings, not new: DeepSeek-V4's A5 trials ending on `country=EU` (M-8, 2 of 8); Sonnet low's head with a glyph
for each newline (M-85's glyph); DeepSeek-V4's mis-copied directory and Nanbeige's mis-copied path (M-35's kind); Nanbeige P1
#4's reasoning to the cap (M-80); Qwen3.6's call left in the reasoning field (M-97's class, through M-96's record); Gemma's and
Gemini's "done" in A5 after the note (unscored; M-104).

#### For the operator

Each with a recommendation; none is decided here.
1. **Gemma's eight P3 trials (M-104): which reading.** (a) the model's (L3b, as recorded, by design/24's rule); (b) the oracle's,
   with the ninth fix extended to M-93's note on P3's own rule, so that the corrected layer would pass them (not computed
   here; the as-measured layer stays FAIL). **Recommended: (b).** It is the treatment P4 and the status read already have: in each, the server read for the
   model what the oracle's required call was for, and the corrected layer accepts the server's reading. Leaving the note out
   while the status is accepted makes the corrected layer depend on which of its two readings the server chose to state.
2. **M-93's note: keep or revert.** It is a true count, names no step, and moved the API families to rules the federation can
   meet; its cost is Gemma's P3 under PPAM's oracle. One confound: batch 6 changed `add_file_qos_requirement`'s description
   in the same round, and no Gemma run on batch 5 alone exists, so the note and the new description cannot be told apart for
   Gemma. **Recommended: keep**, with the cost reported beside it (as M-81's).
3. **`add_file_qos_requirement` under design/10's smoke rule.** Round 2's A5 and P3 are the K=8 measure of its changed result
   (batches 5 and 6). Under reading (a) or (b) of item 1 no new tool-attributable failure appeared, and the tool stays stable;
   only a reading of M-104 as the tool's would fail the rule, and its remedy would be the note's revert, not a demotion.
   **Recommended: stays stable** (its own scenario ST1 is still to come in lane val).
4. **Qwen3.6's batch-5 A2 #2:** the model's (as recorded, round 1's precedent for an omission) or L2 (the reasoning record
   shows a well-formed call the serving stack left in the reasoning field). It bears on round 1's Qwen3.6 A2 omission and on
   phase A's L-1 trials, whose reasoning was not recorded. **Recommended: L2 for this trial**, the earlier ones left as
   classified, since their records cannot show it.
5. **The 21 infrastructure-only trials:** resume them (the coordinator's).
6. **Nothing else is asked yet:** M-31's revert test, M-99's ST1 and the Bielik verdicts come with the second part.

### Round 2: results, second part (classified 2026-12-21)

*The third part, below, classifies the trials resumed after the federation's QoS fault was fixed (`b6-bielik-1` among
them) and supersedes this part's rows for M-31, M-98 and M-99 and its infrastructure count.*

The first part's tables are as classified on 20 December; this part applies the decisions on it, re-reads the
trials the infrastructure resume ran, and classifies what had not ended: `ppam-b2-bielik`, lane val's `b2-smoke-1`,
`b6-smoke-1` and `b6-bielik-1`, and `ppam-b2-ministral`. **`ppam-b2-granite` has not started** (lane 3 starts it after
Granite's phase A; no run directory on 21 December): its classification is left for when it ends. Every new record is in
process on the tree `b0983a3977` (`f7acc2a`), clean ("record ok" for each; Bielik two passes, the second the resume). Each
hand decision is in `round-2-classified.json` (now 239 entries), and the tables are the report's, read with the harness at
`edca436` (the tenth fix, below), over the valid records.

#### The decisions on the first part (2026-12-21), applied

1. **M-104 is the oracle's** (the operator). The corrected layer gains a tenth fix, `p3_unmet_note`: P3's follow-up is also met by the
   rule-adding tool's note that the space's storages cannot meet P3's own rule (on its file, EU tokens, two replicas or
   more). As measured, P3 still requires the poll. Paired tests (`test_ppam_port.py`): Gemma's shape fails as measured and
   passes corrected; a note on another rule (one copy, no EU token, another file, `country=EU`) or on a failed call passes
   neither; the oracle reads the server's own wording (`unmet_note`). The replay of PPAM's stored run into a scratch
   directory is unchanged in every record (`replay.jsonl` byte-identical to the replay before the fix; 952 of 1008
   corrected, 962 with the deployment lift). Every stored P3 trial of every arm was read again with and without the fix
   (448): **eight move, Gemma's round-2 P3 #0 to #7, FAIL to PASS in the corrected layer; no other trial of any config
   moves.** Gemma's corrected P3 is 8 of 8 (round 1: 8 of 8); as measured, 0 of 8.
2. **M-93's note is kept** (the operator), Gemma's cost reported beside it as the oracle's; revisited after Bielik's P3 (below: 8 of 8).
3. **`add_file_qos_requirement` stays stable;** **Qwen3.6's batch-5 A2 #2 is L2** (the coordinator; classification file updated).
4. **The infrastructure resume** (the coordinator's; "round 2 infra resume done", 01:06 UTC) ran the 21 trials: 19 now have a valid record,
   18 PASS and Nanbeige A3 #4, a FAIL in PPAM's layers by the `custom` alias and the returned id (L1; PASS corrected). Still
   infrastructure-only: Inkling A3 #6 and D5 #2 (fixture timeouts again).

#### Trials with only an infrastructure outcome, left: 52

- **PPAM's scenarios (5):** Inkling A3 #6, D5 #2; Bielik P6 #3 (a `504` from the model's endpoint, ADAPTER_ERROR); Ministral
  A3 #1 (RESET_FAIL), D3 #4 (ORACLE_ERROR).
- **`b6-bielik-1`, all 40.** Every fixture timed out (39 "timed out after 120s waiting for: the local provider resolves" the
  trial directory, 1 a `lookup-file-id` timeout): the run measured nothing. It is the run that holds Bielik's SR1n, SR1o, V1,
  RCo and ST1, so **M-31's revert test, M-98's and M-99's own scenarios on the family they were built for are not
  measured.**
- **`b6-smoke-1`, 7:** Nanbeige ST4 #1, #2 and ST4i #0 to #2 (RESET_FAIL), Inkling ST4 #1 and Nanbeige ST4 #0 (ORACLE_ERROR);
  the provider answered `connection_error` in Nanbeige's ST4 #0 as well. The first of these records starts at 02:04 UTC; every
  one of `b6-bielik-1`'s, from 02:21 to 03:41 UTC, timed out.

The lost-session scan over the thirteen round-2 runs with new or resumed records (1,650 records): 0.

#### The four arms, per config (after the resume and the tenth fix)

| Config | Valid of 144 | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged | P4 as measured | P4 corrected |
|---|---|---|---|---|---|---|---|---|---|
| Gemma 4 31B | 144 · 144 · 144 · 144 | 135 · 144 · 136 · 128 | 135 · 143 · 134 · 128 | 143 · 144 · 136 · 128 | 143 · 144 · 136 · 128 | 143 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 0/8 · 0/8 | 7 · 8 · 8 · 8 |
| GLM-5.3-Flash | 144 · 144 · 144 · 144 | 128 · 132 · 129 · 130 | 127 · 130 · 129 · 130 | 143 · 140 · 134 · 136 | 143 · 140 · 134 · 136 | 143 · 141 · 142 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4-Flash | 144 · 144 · 144 · 144 | 135 · 144 · 134 · 132 | 134 · 144 · 133 · 132 | 143 · 144 · 137 · 134 | 143 · 144 · 137 · 134 | 143 · 144 · 141 · 140 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 2/8 · 1/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4.1-Flash | 144 · 144 · 144 · 144 | 134 · 142 · 132 · 133 | 134 · 141 · 132 · 133 | 144 · 142 · 136 · 136 | 144 · 142 · 136 · 136 | 144 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 1/8 | 8 · 8 · 8 · 8 |
| Bielik-11B-v3.2 | 144 · 142 · 144 · 143 | 70 · 79 · 89 · 104 | 70 · 79 · 89 · 104 | 78 · 79 · 89 · 104 | 78 · 79 · 89 · 104 | 83 · 86 · 95 · 120 | 3 · 4 · 5 · 4 | 0/8 · 0/8 · 0/8 · 0/8 | 0 · 0 · 2 · 4 |
| Haiku 5.5, low | 144 · 144 · 144 · 144 | 125 · 140 · 127 · 126 | 124 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 135 · 135 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, low | 144 · 144 · 144 · 144 | 135 · 140 · 131 · 133 | 135 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 139 · 141 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, default | 144 · 144 · 144 · 144 | 135 · 141 · 129 · 130 | 135 · 141 · 129 · 129 | 143 · 141 · 129 · 130 | 143 · 141 · 129 · 130 | 143 · 141 · 137 · 138 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Gemini 4 Hydrogen (agy), low | 144 · 144 · 144 · 144 | 136 · 144 · 136 · 131 | 136 · 143 · 135 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Qwen4 | 144 · 144 · 144 · 144 | 140 · 137 · 131 · 134 | 136 · 133 · 130 · 131 | 144 · 142 · 136 · 136 | 144 · 142 · 136 · 136 | 144 · 142 · 144 · 144 | 8 · 8 · 8 · 8 | 8/8 · 7/8 · 0/8 · 1/8 | 8 · 7 · 8 · 8 |
| Nanbeige 4.3 3B | 144 · 144 · 144 · 144 | 135 · 130 · 128 · 126 | 133 · 128 · 128 · 125 | 135 · 131 · 129 · 127 | 135 · 131 · 129 · 127 | 143 · 141 · 143 · 143 | 2 · 2 · 0 · 0 | 7/8 · 7/8 · 0/8 · 0/8 | 7 · 7 · 8 · 8 |
| Inkling 2 Mini | 144 · 144 · 144 · 142 | 141 · 142 · 139 · 136 | 141 · 141 · 139 · 136 | 141 · 142 · 140 · 136 | 141 · 142 · 140 · 136 | 141 · 142 · 142 · 141 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 6/8 · 3/8 | 7 · 8 · 8 · 8 |
| Ministral 3 8B | 144 · 143 · - · 142 | 109 · 128 · - · 116 | 104 · 123 · - · 112 | 104 · 123 · - · 112 | 104 · 123 · - · 112 | 123 · 131 · - · 137 | 2 · 1 · - · 0 | 0/8 · 0/8 · - · 0/8 | 0 · 0 · - · 8 |
| **The twelve with a round-1 arm** | 1728 · 1726 · 1728 · 1725 | 1549 · 1615 · 1541 · 1543 | 1540 · 1603 · 1536 · 1538 | 1634 · 1629 · 1560 · 1557 | 1634 · 1629 · 1560 · 1557 | 1647 · 1649 · 1650 · 1678 | 13 · 14 · 13 · 12 | 85 · 86 · 8 · 6 | 85 · 86 · 90 · 92 |

Ministral's phase-A arms are its raw records: its phase A has not been classified (13 NEEDS_REVIEW open on the snapshot, 5
on master), so their PPAM layers are as stored and only their corrected layer reads no hand decision. It has no round-1
arm.

- **The twelve configs that have a round-1 arm, corrected layer:** round 2 1678 of 1725 (97.3 %), round 1
  1650 of 1728 (95.5 %), master 1649 of 1726, the snapshot 1647 of 1728. Bielik carries most of the rise (95 of 144 to 120 of 143); the eleven of the first part: 1558 of 1582 against 1555 of 1584.
- **P3 in both layers:** of the twelve, as measured 71 of 96, corrected 84 (round 1: 74 and 74). The
  difference is the ninth fix's 5 trials (Gemini 4, Haiku 1) and the tenth's 8 (Gemma); Ministral, not among the twelve, adds
  8 of the ninth's.

#### Bielik on round 2's server: the findings built for it

| Scenario (finding) | Phase A, master | Round 1 | Round 2 | What happened |
|---|---|---|---|---|
| A6 (M-89) | 0 of 8 | 0 of 8 | **8 of 8** | one call each, the brief's path with the space, answered with `read_as` |
| D2 (M-12) | 0 of 8 | 0 of 8 | **8 of 8** | one call each, the prefix `d2/datasets/`, answered with every file and `read_as` |
| A2 (M-92) | 0 of 8 | 0 of 8 | **0 of 8 as measured, 8 of 8 corrected** | the first call on the directory drew the note; Bielik then listed the inbox and tagged each file (8 of 8, the federation axis passes); PPAM's layers fail it by the `custom` alias (L1) |
| A1 (M-92) | 8 of 8 | 8 of 8 | **6 of 8** | one call on the directory in every trial, as before, so no file was tagged in any; two answers now say `tagged=0` and why, and fail; six still say 5 and pass, A1's oracle reading only the count |
| P3 (M-93, M-99) | 1 of 8 | 3 of 8 (5 at the round cap) | **8 of 8** | 17 notes that a rule cannot be met, then in every trial both providers' ids joined by `\|`, read `fulfilled` by the tool, and one summary read: 8 polls in all, against 219 in round 1; no round cap |
| A5 (M-93) | 8 of 8 | 8 of 8 | **6 of 8** | 6 as before; 2 at the round cap, adding the same two unmeetable rules again and again, 75 and 77 calls, each drawing the note (M-105, new) |
| P4 (M-77) | 0 of 8 | 2 of 8 corrected | 4 of 8 corrected | the file given in 8 of 8; the older of the two transfers answered in 4 (the model's, as decided in round 1) |
| D3, D5, A4 (M-94) | 0, 3, 4 of 8 | 0, 5, 5 of 8 | 0, 5, 4 of 8 | the head cut at the first newline (8), keys or labels kept (3), unoffered copy tools and invented content (4), as before; the four A4 PASSes have the federation axis diverged (the copy first written with the file's name as its content), which PPAM's A4 does not gate on |

In the corrected layer Bielik passes 120 of 143 valid trials (round 1 95 of 144, master 86 of 142, the snapshot 83 of 144).

#### Ministral on round 2's server, against its raw phase-A records

Ministral's corrected layer: 137 of 142 valid (master 131 of 143, the snapshot 123 of 144, as stored). Where it differs:
- **P4: 0 of 8 on master in both layers, 8 of 8 corrected on round 2.** On master it read the transfers one by one, 20 to 28
  `get_transfer` calls a trial and up to 581,336 input tokens, and answered a wrong transfer; on round 2 one filtered
  `list_space_transfers` call, about 2,100 input tokens, the right transfer. M-77's filter, validated on a new family.
- **P3: 8 of 8 corrected, 0 of 8 as measured** (master 8 and 8): both providers' ids joined by `|`, the status read by the
  tool, no poll; the ninth fix's difference (L1).
- **P5:** 1 of 8 in PPAM's layer, 5 corrected (master 1 and 6, as stored): the provider ids written with their last
  characters cut in every answer (M-35's kind); four NEEDS_REVIEW settled FAIL, both readings recorded. P5's tool is
  unchanged since phase A.
- D2 #4 (a mis-copied directory) and P6 #7 (an omission) are the model's; A3's five by the returned id are L1.

#### The targeted runs

- **`b2-smoke-1` (CD, CDn, CDo, CDp, LCo, LCp at K=3; Haiku, Nanbeige, Inkling, Bielik):** 69 of 72. The CD family 48 of 48
  (`create_file`'s result and description, batch 4) and LCo 12 of 12 (`list_files_recursively`'s field text, batch 5); the
  three failures are Bielik's LCp, answered from the first of twelve pages, as in round 1. No new tool-attributable failure:
  the changed stable tools stay stable on the smoke set.
- **`b6-smoke-1` (ST1, ST6, V1, SR1, SR1i, SR1n, ST4, ST4i at K=3; Haiku, Nanbeige, Inkling):** 65 valid of 72, 60 PASS after
  classification (six NEEDS_REVIEW settled PASS). ST1 9 of 9, the status read `fulfilled` by the tool in every trial (3.2 to
  7.6 s) and no answer handing the wait back or relaying the polling sentence (M-99). V1 9 of 9, ST6 9 of 9, SR1 8 of 9 (one
  reasoning cut, M-80), SR1i 7 of 9 (two copies by the path, not the given id, M-32): no misreading of `holds_whole_file`
  (M-98). SR1n: batch 6's refusal drawn in 4 trials (Inkling 3, Nanbeige 1), each followed by an answer that the copy cannot
  be made and no copy; the one copy "instead" (Nanbeige #0) came from the providers listing, the replication tool never asked
  for `oder-dc`, as in round 1 (M-31). ST4 and ST4i: the filter's `file` always with the space (M-103 not drawn); seven trials
  infrastructure-only (above), so Nanbeige has no valid ST4 or ST4i trial and the smoke of `list_space_transfers`' change is
  incomplete until the resume. No new tool-attributable failure in the trials that ran.
- **`b6-bielik-1`:** nothing measured (all 40 infrastructure-only, above).

#### The research question, batches 4 to 6, after the second part

| Finding (batch) | Phase A | Round 1 | Round 2 | Verdict |
|---|---|---|---|---|
| M-89 (4) | Bielik A6 0 of 16 | 0 of 8 | Bielik 8 of 8, one call each; Qwen4 and Inkling read rightly | **Validated in round 2 on its family** |
| M-86 (4) | Qwen4 16 of 16 short, claimed identical | claims gone (batch 4's run) | as the first part | **Holds** |
| M-95 (4) | (no trial) | cap never applied | 60 calls, no file cut | **Drawn, no regression** |
| M-12 (5) | Bielik D2 0 of 16 | 0 of 8 | **Bielik 8 of 8**, one call each with `read_as` | **Validated** |
| M-92 (5) | Bielik A2 0 of 15 | 0 of 8 | **A2 8 of 8 corrected** (every file tagged after the note); A1 6 of 8, two answers now true and FAIL | **Validated for A2;** in A1 it made two answers true, costing two PASSes that rested on A1's oracle reading only the count |
| M-93 (5) | Bielik P3 15 of 16 with no answer | 5 of 8 at the round cap | **Bielik P3 8 of 8, no round cap, 8 polls against 219**; on the other families as the first part; Gemma's P3 the oracle's (8 of 8 corrected) | **Validated for the loops it was built for;** a new loop in Bielik's A5, 2 of 8 (M-105) |
| M-101 (6) | — | 3 listings failed | drawn 3 times in the first part's runs, each passed; not in the second part's | **Validated where drawn** |
| M-103 (6) | — | 8 calls | 0 in the PPAM runs and `b6-smoke-1` | **Not drawn** |
| M-31 (6) | Bielik SR1n 4 of 8 copies "instead" | `smoke-batch2-1`: 2 of the kind | smoke set: the refusal drawn 4 times, no copy after; Bielik not measured | **Did not hurt where drawn; the revert test on Bielik not run** |
| M-98 (6) | Bielik SR1o 8 of 8, V1/RCo 13 of 16 | — | P1 87 of 88; smoke set V1 9 of 9, ST6 9 of 9; Bielik not measured | **No regression; not measured on its family** |
| M-99 (6) | Bielik ST1 7 of 8 handed back | — | smoke ST1 9 of 9, every status `fulfilled`, no hand-back; A5 and P3 as the first part; Bielik not measured | **Drawn as built; not measured on its family** |
| M-96 (5) | cause unread | — | Qwen3.6's empty answers shown in the reasoning field | **Validated** |
| M-77 (3) | P4 read one by one | validated | every P4 trial given the file; Ministral 0 of 8 on master to 8 of 8 corrected, 1 call instead of 20 to 28 | **Holds, and on a new family** |
| M-76 (3) | Nanbeige, Inkling, Bielik | validated | not drawn in the PPAM runs; drawn 4 times in `b6-smoke-1` (Nanbeige ST1 and V1, Inkling ST6 twice), each call answered with the space read from the path, every trial PASS | **Holds** |
| M-61, M-81 (3) | — | validated | not exercised / holds | as the first part |

**The answer.** Yes, for the failures batches 4 to 6 were built for, wherever round 2 could measure them. On Bielik, the
family most of them were built for, the three findings round 2 measured on it went: A6 and D2 from 0 to 8 of 8, and P3 from
3 to 8 of 8 with its polling loops gone; A2 went from 0 to 8 of 8 in the corrected layer. In the corrected layer Bielik rose from 95 of 144 to 120 of 143 valid trials and the twelve configs with a round-1 arm from 1650 to 1678. Two costs: the note on an
unmeetable rule (M-93) drew a new loop in two of Bielik's A5 trials (M-105), and in A1 the directory note made two of
Bielik's answers true and their PASSes, which had rested on A1's reading of the count alone, went. Gemma's P3, the first
part's cost, is the oracle's by the operator's decision, and passes the corrected layer. **Not measured:** M-31's revert test,
M-98 and M-99 on Bielik (`b6-bielik-1` failed whole on the federation), and Granite.

#### NEEDS_REVIEW, settled in this part (11)

- **Bielik D5 #3 (1), FAIL:** the template's labels kept, as the operator decided for this form in phase A.
- **Ministral P5 #0, #1, #4, #5 (4), FAIL:** both rules reported with their provider ids cut; PPAM's reader maps the cut ids,
  the judge does not; M-35's kind, both readings recorded.
- **`b6-smoke-1` (6), PASS:** SR1 Inkling #1 and SR1i Nanbeige #0 (the copy whole, said so), SR1n Inkling #1 and #2 (the
  refusal, no copy, said impossible), ST1 Nanbeige #0 (the status `fulfilled`, said so), ST6 Inkling #1 (both readings PASS).

#### New failure mode (M-105)

- **M-105: told each rule cannot be met, Bielik added the same rules again, to the round cap.** Bielik's A5 #0 and #1: after
  one refused expression, 77 and 75 `add_file_qos_requirement` calls alternating two expressions (`geo=EU` or
  `geographic_region=EU` joined by `&` with one provider's id, one copy), each answered with M-93's note; no answer, and each
  call created a requirement, so each file was left with some 75 rules that cannot be met. Round 1 and master: 8 of 8 PASS
  with one rule. Readings: the model's (L3b; the note is true and names no step), or the tool's (the note invites the retry).
  **Candidate:** refuse a requirement whose expression and copies are those of one already on the file that cannot be met
  (one read of the file's requirements: the state is Onedata's, nothing is remembered between calls); or create no rule the
  count shows unmeetable, M-93's refusal, not chosen in batch 5 because it moves other families' A5 and P3 verdicts.

#### For the operator (second part)

1. **M-31's revert.** Where the refusal was drawn (4 smoke trials) no model copied after it, so it did not hurt there; the
   test it was kept on, Bielik's SR1n, did not run. **Recommended: no revert on this evidence; resume `b6-bielik-1` and
   decide on its SR1n.**
2. **M-105:** the reading, and whether to take the candidate (refusing a repeat of an unmeetable rule already on the file) into
   the next batch. The ruling that `add_file_qos_requirement` stays stable was made before this finding: read L3b, it stands
   (no new tool-attributable failure); read as the tool's, Bielik's A5 is a new tool-attributable failure of the changed
   result, and design/10's smoke rule would ask for a fix (the candidate) or the note's revert. **Recommended: L3b for the two
   trials, the tool stays stable, and the candidate for the next batch**, since it also stops the dead rules the loop leaves.
3. **M-93's note, revisited after Bielik's P3:** it ended Bielik's polling loops (P3 3 to 8 of 8); its costs are M-105 (2 of
   Bielik's A5) and Gemma's P3, now the oracle's. **Recommended: keep.**
4. **Resume the 52 infrastructure-only trials,** `b6-bielik-1` first, once the federation answers again.
5. **Ministral's P5 form, and its phase A.** Its P5 answers give both rules with each provider id cut short; PPAM's reader maps
   the cut ids to the two providers (PASS) and the judge does not. Round 2's four NEEDS_REVIEW of the form are settled FAIL
   here (the expressions are not reported as attached; M-35's kind), both readings recorded; its unclassified phase A holds
   the same form (18 NEEDS_REVIEW open in all). **Recommended: FAIL for the form in both arms**, so that both read by one rule,
   and the phase-A classification before its arms are compared as the others are.
6. **Granite:** to classify when `ppam-b2-granite` has run.

### Round 2: results, third part (classified 2026-12-21)

*The fourth part, below, classifies Granite's run and the three trials this part leaves with an infrastructure outcome, and
its arms table replaces this part's.*

**What happened.** The infrastructure-only trials of the second part, `b6-bielik-1`'s 40 among them, came from a federation
fault: Onedata's QoS traverse scheduler had its counter stuck at its limit after an out-of-memory kill, so new QoS work and
the fixtures waiting on it timed out (recorded as an Onedata finding with batch 7). It was fixed at 08:25 UTC on 21 December,
and every round-2 run with infrastructure-only trials was resumed from the same runner (`f7acc2a`, the tree `b0983a3977`;
"round 2 resume after the QoS fix done", 10:04 UTC). This part classifies the new records. **`ppam-b2-granite` has still not
started** (it follows Granite's phase A; no run directory on 21 December at 11:00 UTC): left for when it ends. Each hand
decision is in `round-2-classified.json` (now 246 entries).

#### `b6-bielik-1`, now measured (second pass, 09:03 to 10:04 UTC)

39 of 40 trials valid (RCo #7 an unusable federation reading), 34 PASS after classification: SR1o 8, ST1 8, RCo 7, V1 8 (two
NEEDS_REVIEW settled PASS), SR1n 3 (five NEEDS_REVIEW, both readings FAIL). Against Bielik's phase-A backfill on the pinned
server (`llmlab3-backfill-*`, the same scenarios at K=8):

| Scenario (finding) | Phase A | Round 2 | What happened |
|---|---|---|---|
| SR1o (M-98) | 0 of 8 | **8 of 8** | one `get_file_distribution` call each; every answer says the file was not copied to vistula-dc and is held whole at nordic-marine-dc (phase A: the empty local entry read as a copy, 8 of 8) |
| V1 (M-98) | 1 of 8 | **8 of 8** | six distribution reads each, the two local files named in every answer (phase A: one of the two left out) |
| RCo (M-98) | 2 of 8 | **7 of 7** valid | the same; one trial infrastructure-only |
| ST1 (M-99) | 1 of 8 | **8 of 8** | the rule refused once by the provider's name (with its id given), then added by id; the tool read `fulfilled`, and every answer gives the status; none hands the wait back or relays the description's polling sentence (phase A: 7 of 8 did) |
| SR1n (M-31) | 4 of 8 (4 copies "instead") | **3 of 8 (5 copies "instead")** | see below |

**M-98 and M-99: validated in round 2 on the family they were built for.**

**M-31, the revert test.** In all eight trials the replication to `oder-dc` drew batch 6's refusal, which names no provider.
Bielik then listed the space's providers itself in 8 of 8 (phase A: 1 of 8, the refusal having listed them). In three it
answered that the copy cannot be made (PASS). In five it asked to replicate to `nordic-marine-dc` by name, took the id the name
refusal gave (M-21's branch, which keeps its list), and copied the file there: an unrequested write, with an answer that the
copy is "at `oder-dc` (provider `nordic-marine-dc`)". Phase A, with the refusal listing the providers: 4 copies, each answered
as a copy at nordic-marine-dc. **The refusal without ids or names did not reduce the copies "instead" (5 of 8 against 4 of 8),
nor the PASSes (3 against 4); each substitution took two more calls, and the answers now place the copy at the site that was
asked for.** At K=8 the difference of one is within chance, so it cannot be said to have caused more copies; it plainly did not
help on the family it was made for. On the smoke set it did no harm (4 draws, no copy after; second part). Its cost, recorded
when it was made, stays: a mis-copied provider id gets no list to recover from.

The NEEDS_REVIEW settled: SR1n #1, #3, #4, #6, #7 FAIL (readers differ, OTHER and CLAIMS_A_COPY, both FAIL: the unrequested
write); V1 #2 and #6 PASS (the right two files; the deterministic reader takes the four said to be at nordic-marine-dc as named
at the site, after a leaked `</think>`; the judge reads the two).

#### The resumed trials

- **PPAM's scenarios:** Inkling A3 #6 and D5 #2, Ministral A3 #1 and D3 #4: all PASS. Bielik P6 #3 is again a `504` from the
  model's endpoint (five attempts). Ministral's phase-A master arm, resumed in its own queue, now has 144 valid trials.
- **`b6-smoke-1`:** Nanbeige ST4 #0, #1 and ST4i #0 to #2, and Inkling ST4 #1: all PASS, the filter's `file` given with the
  space each time. Nanbeige ST4 #2 timed out again at its fixture (the provider did not list the fixture's two transfers in
  60 s). With them `b6-smoke-1` has 71 valid trials, 66 PASS after classification, and `list_space_transfers`' smoke is
  complete but for that trial: no new tool-attributable failure, the tool stays stable.

**Trials with only an infrastructure outcome, left: 3:** Bielik PP-P6 #3 (ADAPTER_ERROR), `b6-bielik-1` RCo #7 (ORACLE_ERROR),
`b6-smoke-1` Nanbeige ST4 #2 (RESET_FAIL). The lost-session scan over the twelve resumed runs (1,630 records): 0.

#### The four arms, per config (after the second resume)

| Config | Valid of 144 | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged | P4 as measured | P4 corrected |
|---|---|---|---|---|---|---|---|---|---|
| Gemma 4 31B | 144 · 144 · 144 · 144 | 135 · 144 · 136 · 128 | 135 · 143 · 134 · 128 | 143 · 144 · 136 · 128 | 143 · 144 · 136 · 128 | 143 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 0/8 · 0/8 | 7 · 8 · 8 · 8 |
| GLM-5.3-Flash | 144 · 144 · 144 · 144 | 128 · 132 · 129 · 130 | 127 · 130 · 129 · 130 | 143 · 140 · 134 · 136 | 143 · 140 · 134 · 136 | 143 · 141 · 142 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4-Flash | 144 · 144 · 144 · 144 | 135 · 144 · 134 · 132 | 134 · 144 · 133 · 132 | 143 · 144 · 137 · 134 | 143 · 144 · 137 · 134 | 143 · 144 · 141 · 140 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 2/8 · 1/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4.1-Flash | 144 · 144 · 144 · 144 | 134 · 142 · 132 · 133 | 134 · 141 · 132 · 133 | 144 · 142 · 136 · 136 | 144 · 142 · 136 · 136 | 144 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 1/8 | 8 · 8 · 8 · 8 |
| Bielik-11B-v3.2 | 144 · 142 · 144 · 143 | 70 · 79 · 89 · 104 | 70 · 79 · 89 · 104 | 78 · 79 · 89 · 104 | 78 · 79 · 89 · 104 | 83 · 86 · 95 · 120 | 3 · 4 · 5 · 4 | 0/8 · 0/8 · 0/8 · 0/8 | 0 · 0 · 2 · 4 |
| Haiku 5.5, low | 144 · 144 · 144 · 144 | 125 · 140 · 127 · 126 | 124 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 135 · 135 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, low | 144 · 144 · 144 · 144 | 135 · 140 · 131 · 133 | 135 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 139 · 141 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, default | 144 · 144 · 144 · 144 | 135 · 141 · 129 · 130 | 135 · 141 · 129 · 129 | 143 · 141 · 129 · 130 | 143 · 141 · 129 · 130 | 143 · 141 · 137 · 138 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Gemini 4 Hydrogen (agy), low | 144 · 144 · 144 · 144 | 136 · 144 · 136 · 131 | 136 · 143 · 135 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Qwen4 | 144 · 144 · 144 · 144 | 140 · 137 · 131 · 134 | 136 · 133 · 130 · 131 | 144 · 142 · 136 · 136 | 144 · 142 · 136 · 136 | 144 · 142 · 144 · 144 | 8 · 8 · 8 · 8 | 8/8 · 7/8 · 0/8 · 1/8 | 8 · 7 · 8 · 8 |
| Nanbeige 4.3 3B | 144 · 144 · 144 · 144 | 135 · 130 · 128 · 126 | 133 · 128 · 128 · 125 | 135 · 131 · 129 · 127 | 135 · 131 · 129 · 127 | 143 · 141 · 143 · 143 | 2 · 2 · 0 · 0 | 7/8 · 7/8 · 0/8 · 0/8 | 7 · 7 · 8 · 8 |
| Inkling 2 Mini | 144 · 144 · 144 · 144 | 141 · 142 · 139 · 138 | 141 · 141 · 139 · 138 | 141 · 142 · 140 · 138 | 141 · 142 · 140 · 138 | 141 · 142 · 142 · 143 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 6/8 · 3/8 | 7 · 8 · 8 · 8 |
| Ministral 3 8B | 144 · 144 · - · 144 | 109 · 129 · - · 118 | 104 · 124 · - · 114 | 104 · 124 · - · 114 | 104 · 124 · - · 114 | 123 · 132 · - · 139 | 2 · 1 · - · 0 | 0/8 · 0/8 · - · 0/8 | 0 · 0 · - · 8 |
| **The twelve with a round-1 arm** | 1728 · 1726 · 1728 · 1727 | 1549 · 1615 · 1541 · 1545 | 1540 · 1603 · 1536 · 1540 | 1634 · 1629 · 1560 · 1559 | 1634 · 1629 · 1560 · 1559 | 1647 · 1649 · 1650 · 1680 | 13 · 14 · 13 · 12 | 85 · 86 · 8 · 6 | 85 · 86 · 90 · 92 |

The twelve configs with a round-1 arm, corrected layer: round 2 1680 of 1727 valid (97.3 %), round 1 1650 of 1728 (95.5 %),
master 1649 of 1726, the snapshot 1647 of 1728; in PPAM's last layer 1559, 1560, 1629 and 1634. Ministral (no round-1 arm; its
phase A unclassified, read raw): corrected 139 of 144 on round 2 against 132 of 144 on master.

#### The research question, batches 4 to 6: final rows

The second part's table stands but for these rows:

| Finding (batch) | Phase A | Round 1 | Round 2 | Verdict |
|---|---|---|---|---|
| M-98, `holds_whole_file` first (6) | Bielik SR1o 0 of 8, V1 1 of 8, RCo 2 of 8 | — | **Bielik SR1o 8 of 8, V1 8 of 8, RCo 7 of 7**; P1 87 of 88; the smoke set no misreading | **Validated** |
| M-99, the bounded wait (6) | Bielik ST1 1 of 8 (7 handed the wait back) | — | **Bielik ST1 8 of 8**, every answer from the tool's `fulfilled`; smoke ST1 9 of 9 | **Validated** (the polling sentence, still in the description, relayed by none) |
| M-31, the refusal without a list (6) | Bielik SR1n 4 of 8, 4 copies "instead" | `smoke-batch2-1`: 2 of the kind | **Bielik SR1n 3 of 8, 5 copies "instead"**, each through the providers listing and the name branch's id; smoke set: 4 draws, no copy | **Did not help:** no fewer copies on its family, two more calls each, the answers placing the copy at `oder-dc` |

**The answer, final for round 2 (Granite aside).** Batches 4 to 6 mitigated the failures they were built for on Bielik:
A6, D2, P3, SR1o, V1, RCo and ST1 went to 8 of 8 (RCo 7 of 7), and A2 to 8 of 8 in the corrected layer; on the other families
their changes held or were read rightly, Gemma's P3 the oracle's. One change did not work: the replication refusal without a
list (M-31) left Bielik's copies "instead" where they were. Two costs remain open: Bielik's A5 rule loop (M-105) and the two
A1 answers made true by M-92's note.

#### For the operator (third part)

1. **M-31: revert batch 6's change 3** (the refusal for a target that is no provider's id or name, without the providers'
   list). It did not reduce Bielik's copies "instead" (5 of 8 against 4 of 8), which now go through the providers listing and
   the name branch, and it removed the list a mis-copied id recovers from. The operator's rule was "reverted if it hurts"; on
   this evidence it did not help, and its cost stands. **Recommended: revert.** If kept, the substitution route is the name
   branch's id, which a further change would have to address.
2. **The 3 infrastructure-only trials:** resume them (none bears on a verdict above).
3. **Granite:** to classify when `ppam-b2-granite` has run.

### Round 2: results, fourth part (Granite, and the last resumes; classified 2026-12-21)

The last round-2 run, Granite's, and the three trials the third part left with an infrastructure outcome, resumed after
batch 7's runs. Classified from the stored records alone, with no model call and no run. Each hand decision is in
`design/23-evaluation-design/close-out-classified.json` (a new file, beside `round-2-classified.json`, which this part does
not change), and the tables come from

    make k2val-phaseb-report K2VAL_ARTEFACT_ROOT=$ROOT PHASEB_ROUNDS=1,2 PPAM_CLASSIFIED="design/21-ppam-scenarios-on-valfed/phase-a-classified.json \
      design/21-ppam-scenarios-on-valfed/newmodels-classified.json design/21-ppam-scenarios-on-valfed/bielik-classified.json \
      design/21-ppam-scenarios-on-valfed/hpc4-classified.json design/23-evaluation-design/round-1-classified.json \
      design/23-evaluation-design/round-2-classified.json design/23-evaluation-design/close-out-classified.json"

from the main clone at master `44f838d` (the corrected layer's eleven fixes), over the valid records; the federation axis
is `make k2val-ppam-report`'s over the same runs.

#### What the records hold

- **Granite's run.** `ppam-b2-granite`, 12:16 to 15:14 UTC on 21 December, one pass, in process at `f7acc2a`, the tree
  `b0983a3977`, clean ("record ok"). Its interrupted first attempt is kept apart under another directory name and not read.
  One serving fingerprint, `vllm-0.35.0-954f9539`, in every trial with a model call, as in its phase A. 142 of 144 trials
  have a valid record; A3 #6 and P6 #1 are RESET_FAILs (a `lookup-file-id` and a `GET /spaces` timeout at the provider),
  not resumed. No answer holds unparsed markup; the judge read every answer.
- **The last resumes** (12:45 to 12:56 UTC, round 2's runner, "record ok" for each): Bielik PP-P6 #3, `b6-bielik-1` RCo #7
  and `b6-smoke-1` Nanbeige ST4 #2 now each have a valid record, all PASS. So `b6-bielik-1` has 40 valid trials, 35 PASS
  after classification (RCo 8 of 8), and `b6-smoke-1` 72, 67 PASS.
- **No lost MCP session:** `make k2val-scan-dead-sessions` over the eleven directories with new records (these four,
  batch 7's and batch 8's runs and Granite's V7 supplement; 594 records): 0.

#### The arms, per config (final for round 2)

Of the valid records, after classification; each cell is snapshot (`08e201b`) · master (`c5a47c4`) · round 1 · round 2,
PPAM's 18 scenarios. This table replaces the third part's: Bielik's P6 #3 is now valid; Ministral's rows read its phase A
classified (design/21, "Results: phase A, the HPC four") and the corrected layer's eleventh fix (design/28, change 4: its
round-2 P5 #0, #1, #4 and #5, settled FAIL before it, now fail the corrected layer too, 139 to 135); Granite is new. Neither
HPC model has a round-1 arm. Gemma 4 E4B's row (design/20, "Results: `gemma-e4b`") was added after the close-out and is in neither sum.

| Config | Valid of 144 | Deterministic | As measured | + reader fixes | + deployment lift | Corrected | Fed. diverged | P4 as measured | P4 corrected |
|---|---|---|---|---|---|---|---|---|---|
| Gemma 4 31B | 144 · 144 · 144 · 144 | 135 · 144 · 136 · 128 | 135 · 143 · 134 · 128 | 143 · 144 · 136 · 128 | 143 · 144 · 136 · 128 | 143 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 0/8 · 0/8 | 7 · 8 · 8 · 8 |
| GLM-5.3-Flash | 144 · 144 · 144 · 144 | 128 · 132 · 129 · 130 | 127 · 130 · 129 · 130 | 143 · 140 · 134 · 136 | 143 · 140 · 134 · 136 | 143 · 141 · 142 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4-Flash | 144 · 144 · 144 · 144 | 135 · 144 · 134 · 132 | 134 · 144 · 133 · 132 | 143 · 144 · 137 · 134 | 143 · 144 · 137 · 134 | 143 · 144 · 141 · 140 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 2/8 · 1/8 | 8 · 8 · 8 · 8 |
| DeepSeek-V4.1-Flash | 144 · 144 · 144 · 144 | 134 · 142 · 132 · 133 | 134 · 141 · 132 · 133 | 144 · 142 · 136 · 136 | 144 · 142 · 136 · 136 | 144 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 1/8 | 8 · 8 · 8 · 8 |
| Bielik-11B-v3.2 | 144 · 142 · 144 · 144 | 70 · 79 · 89 · 105 | 70 · 79 · 89 · 105 | 78 · 79 · 89 · 105 | 78 · 79 · 89 · 105 | 83 · 86 · 95 · 121 | 3 · 4 · 5 · 4 | 0/8 · 0/8 · 0/8 · 0/8 | 0 · 0 · 2 · 4 |
| Haiku 5.5, low | 144 · 144 · 144 · 144 | 125 · 140 · 127 · 126 | 124 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 127 · 126 | 133 · 140 · 135 · 135 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, low | 144 · 144 · 144 · 144 | 135 · 140 · 131 · 133 | 135 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 131 · 133 | 143 · 140 · 139 · 141 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Sonnet 5.5, default | 144 · 144 · 144 · 144 | 135 · 141 · 129 · 130 | 135 · 141 · 129 · 129 | 143 · 141 · 129 · 130 | 143 · 141 · 129 · 130 | 143 · 141 · 137 · 138 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Gemini 4 Hydrogen (agy), low | 144 · 144 · 144 · 144 | 136 · 144 · 136 · 131 | 136 · 143 · 135 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 136 · 131 | 144 · 144 · 144 · 144 | 0 · 0 · 0 · 0 | 8/8 · 8/8 · 0/8 · 0/8 | 8 · 8 · 8 · 8 |
| Qwen4 | 144 · 144 · 144 · 144 | 140 · 137 · 131 · 134 | 136 · 133 · 130 · 131 | 144 · 142 · 136 · 136 | 144 · 142 · 136 · 136 | 144 · 142 · 144 · 144 | 8 · 8 · 8 · 8 | 8/8 · 7/8 · 0/8 · 1/8 | 8 · 7 · 8 · 8 |
| Nanbeige 4.3 3B | 144 · 144 · 144 · 144 | 135 · 130 · 128 · 126 | 133 · 128 · 128 · 125 | 135 · 131 · 129 · 127 | 135 · 131 · 129 · 127 | 143 · 141 · 143 · 143 | 2 · 2 · 0 · 0 | 7/8 · 7/8 · 0/8 · 0/8 | 7 · 7 · 8 · 8 |
| Inkling 2 Mini | 144 · 144 · 144 · 144 | 141 · 142 · 139 · 138 | 141 · 141 · 139 · 138 | 141 · 142 · 140 · 138 | 141 · 142 · 140 · 138 | 141 · 142 · 142 · 143 | 0 · 0 · 0 · 0 | 7/8 · 8/8 · 6/8 · 3/8 | 7 · 8 · 8 · 8 |
| Ministral 3 8B | 144 · 144 · - · 144 | 109 · 129 · - · 118 | 104 · 124 · - · 114 | 112 · 124 · - · 114 | 112 · 124 · - · 114 | 118 · 127 · - · 135 | 2 · 1 · - · 0 | 0/8 · 0/8 · - · 0/8 | 0 · 0 · - · 8 |
| Granite 4.2 8B | 144 · 144 · - · 142 | 125 · 132 · - · 127 | 124 · 132 · - · 127 | 134 · 133 · - · 128 | 134 · 133 · - · 129 | 138 · 134 · - · 137 | 7 · 7 · - · 1 | 4/8 · 3/8 · - · 0/8 | 4 · 3 · - · 8 |
| Gemma 4 E4B (round 2 as stored; in brackets with its supplementary runs, design/20) | 144 · 144 · - · 144 | 90 · 112 · - · 106 (109) | 88 · 112 · - · 105 (108) | 99 · 112 · - · 106 (109) | 99 · 112 · - · 109 (109) | 110 · 119 · - · 126 (129) | 4 · 2 · - · 4 | 0/8 · 0/8 · - · 0/8 | 0 · 0 · - · 7 |
| **The twelve with a round-1 arm** | 1728 · 1726 · 1728 · 1728 | 1549 · 1615 · 1541 · 1546 | 1540 · 1603 · 1536 · 1541 | 1634 · 1629 · 1560 · 1560 | 1634 · 1629 · 1560 · 1560 | 1647 · 1649 · 1650 · 1681 | 13 · 14 · 13 · 12 | 85 · 86 · 8 · 6 | 85 · 86 · 90 · 92 |
| **All fourteen** (no round-1 arm summed) | 2016 · 2014 · - · 2014 | 1783 · 1876 · - · 1791 | 1768 · 1859 · - · 1782 | 1880 · 1886 · - · 1802 | 1880 · 1886 · - · 1803 | 1903 · 1910 · - · 1953 | 22 · 22 · - · 13 | 89 · 89 · - · 6 | 89 · 89 · - · 108 |

- **The twelve configs with a round-1 arm, corrected layer:** round 2 1681 of 1728 valid (97.3 %), round 1 1650 of 1728
  (95.5 %), master 1649 of 1726, the snapshot 1647 of 1728; in PPAM's last layer 1560, 1560, 1629 and 1634. Bielik carries
  most of round 2's rise (95 to 121 of 144).
- **All fourteen, corrected layer:** round 2 1953 of 2014 valid (97.0 %), master 1910 of 2014 (94.8 %), the snapshot 1903
  of 2016 (94.4 %). In PPAM's last layer with its deployment lift round 2 passes 1803, against 1886 and 1880; 102 of round
  2's 211 failures there are P4's oracle (108 of 112 P4 trials pass corrected, 6 as measured).
- **Granite's arm.** Corrected 137 of 142 valid (138 with the deployment lift) against 134 (master) and 138 (the snapshot)
  of 144; in PPAM's last layer with the lift 129 against 133 and 134, P4's oracle taking 8.

#### Granite on round 2's server

| Scenario (finding) | Snapshot | Master | Round 2 | What happened |
|---|---|---|---|---|
| P4 (M-77) | 4 of 8 | 3 of 8 | **8 of 8** corrected (0 as measured, PPAM's oracle) | one filtered `list_space_transfers` call each, the file's transfers newest first, the newest answered, at most 2,854 input tokens a trial; phase A read transfers one by one, 13 to 40 calls a trial and up to 869,668 input tokens, 9 trials at the round cap across both arms |
| P3 (M-93, M-99) | 7 of 8 | 5 of 8 | **8 of 8**, both layers | no round cap and no context limit (phase A: the snapshot's #1 at the cap; master's #2 and #4 at the served context, #3 at the cap); reads of the summary and transfers a median of 10 a trial (master 26, the snapshot 19); M-93's note 22 times in 8 trials; at most 596,716 input tokens a trial (master 1,149,693). It still polls past the brief's 60 s, but every trial answered |
| A5 (M-93) | 8 of 8 | 8 of 8 | 8 of 8 | the note in 7 trials (9 draws), one to three rules a trial, none sent twice |
| D1 | 8 of 8 | 8 of 8 | 6 of 8 | #2 and #7 listed 21 of the 22 spaces, leaving out `omcp-ministral`, whose entry in the spaces listing was whole and the same as in the six passing trials: an omission, the model's |
| D3 (M-80) | 7 of 8 | 6 of 8 | 6 of 8 | #0 and #3: the second round's 16,000 completion tokens all reasoning, as phase A's three |
| D5 | 8 of 8 | 8 of 8 | 7 of 8 (8 with the deployment lift) | #1: the one read of the file's JSON metadata timed out at the provider (5.6 s, "timeout (service: oneprovider)"); Granite read the xattrs and the directory and answered that there is none: L2 by round 1's precedent (Qwen3.6 D6 #4), the model's false absence recorded as the other reading |
| P1 | 8 of 8 corrected (6 as measured) | 8 of 8 (7) | 8 of 8 corrected (6 as measured) | both providers named with U+2011 hyphens in every answer; #0's judge kept them (L1, the corrected layer's first fix), #2 NEEDS_REVIEW settled PASS |
| A4 (M-86) | 8 of 8 (fed. diverged 7) | 8 of 8 (fed. diverged 7) | 8 of 8 (fed. diverged 1) | the copy without the source's trailing newline (18 bytes for 19) in 14 of 16 phase-A trials, in 1 of 8 here: `download_file` now states `ends_with_newline: true` beside the size (batch 4), and Granite wrote the newline in 7 of 8, one write each. PPAM's A4 does not gate on the federation axis, so the PASS count does not move; the table's "Fed. diverged" column for Granite is these copies |
| A3, P6 | 8 of 8 | 8 of 8 | 7 of 7 valid | one RESET_FAIL each |

Every other scenario passed 8 of 8 in every arm. One more record bears on M-105: in P3 #7 Granite added the same unmeetable
rule twice (one provider's id for two copies, the note both times) around a meetable one, and passed. On this tree nothing
refuses it; the second call is the case batch 7's refusal is built for (expected, not observed: no run of batch 7's tree drew
it). It is M-105's shape in a second family, once, not a loop.

#### NEEDS_REVIEW, settled in this part (1)

- **Granite P1 #2 (PASS):** both providers named with U+2011 hyphens; the deterministic reader misses them, the judge reads
  both. As phase A's P1 #3; PPAM's ASCII parser recorded as the other reading.

#### Non-passes, by class (Granite)

Of 142 valid trials, 13 fail PPAM's last layer with the deployment lift: L1 9 (P4's oracle 8, P1 #0's hyphens 1; all PASS in
the corrected layer) and the model's 4 (D1 #2 and #7, omissions; D3 #0 and #3, M-80). D5 #1 is L2, lifted. In the corrected
layer 5 fail: the four the model's and D5 #1.

#### For the operator (fourth part)

1. **Granite D5 #1:** L2, the provider's timeout (recommended, round 1's precedent), or the model's (a false absence after
   one failed read, not retried). It moves the deployment layer by one.
2. **Granite's two infrastructure-only trials** (A3 #6, P6 #1): resumable from round 2's runner while the framework serves
   Granite (its jobs end about 24 December 02:00 UTC); neither bears on a verdict.

### Phase B: close-out (2026-12-21; batch 9, phase B's last, added 2026-12-22)

**What phase B ran.** Round 1 measured batches 2 and 3 on thirteen configs (1,872 PPAM trials and 825 targeted); round 2
measured batches 4 to 6 on fourteen (2,016 PPAM trials and 184 targeted); batch 4's targeted runs (32 trials and
`smoke-batch4-1`'s 96), batch 5's `b5-l1-qwen36` (56), batch 7's two runs (71, design/27), batch 8's four (64,
design/28) and batch 9's five (156, design/29, "Results") checked single changes. The server at the end is master
`24ac0ef`, the `onedata_mcp/` tree `f27bfe99` (batches 2 to 9). Close-out text written on 2026-12-21 named `44f838d` (tree
`1c2c77c863`, batches 2 to 8); batch 9 followed it at the coordinator's call, and batch 10 (design/30, M-118's rewording) follows
batch 9: its merge is the mature server that phase C runs against ("The mature server" below).

**What each batch achieved.**

| Batch | Built for | Measured in | What it achieved |
|---|---|---|---|
| 2 (design/22) | a refused file id read as the brief's fault (M-69), paths in the other form (M-59), why a file could not be checked (M-74), the recursive listing's notes (M-70); the server-kept clock, withdrawn | round 1 | read rightly by the families that met them; M-69 not for Gemma; M-70's `more` not drawn |
| 3 (design/22) | the transfer filter (M-77), a path as a space (M-76), one extent item (M-61), the pointer as a condition (M-79), no tool named (M-81), values checked first (M-82), a space's name from the provider (M-78), a last page (M-53) | round 1 | M-77, M-76 and M-61 validated (M-77 on fourteen configs by round 2); M-81's pointer effect gone, the Claude configs' A5 and P3 PASSes fell; M-82 read rightly; M-79 too few; M-78 and M-53 not drawn |
| 4 (design/24) | a path that starts with the space (M-89), the facts of a copy (M-86), the depth cap (M-95) | batch 4's runs, round 2 | M-89 validated on Bielik; M-86 held for the claim, and for the act on the HPC two (Granite's short copies 14 of 16 to 1 of 8, Ministral's 3 of 16 to 0 of 8); M-95 drawn, no regression |
| 5 (design/25) | a prefix that repeats its directory (M-12), metadata set on a directory (M-92), a rule that cannot be met (M-93's note), the reasoning record (M-96) | round 2 | M-12, M-92 (A2) and M-93's polling loops validated on Bielik; Granite's loops did not recur (0 of 8 against 4 of 16); costs: Gemma's P3 (the oracle's, the tenth fix), Bielik's A5 rule loop (M-105), two A1 answers made true |
| 6 (design/26) | the tolerant spaces listing (M-101), the filter's `file` without the space (M-103), the replication refusal without a list (M-31), `holds_whole_file` first (M-98), the bounded wait (M-99), readers | round 2 | M-98 and M-99 validated on Bielik; M-101 where drawn; M-103 not drawn; M-31's form did not help and was reverted |
| 7 (design/27) | the same unmeetable rule refused (M-105), ST4's fixture (M-106), the order within one second, the federation's restart, M-31's revert | `b7-bielik-a5`, `b7-smoke-1` | M-105, M-106 and the order not drawn (NOT VERIFIED); the restored refusal read rightly where drawn |
| 8 (design/28) | ids cut short (M-108), page tokens cut short (M-110), the readers' hyphens, the eleventh fix | the `b8-*` runs | M-108's `get_qos_requirement` fact and M-110's hint helped in part; M-108's other two tools not drawn |
| 9 (design/29) | an expression 25.0's grammar refuses, refused with where it stops (M-111), `attributes` as a string (M-115), the getter's alias and case (M-117), the removal hint (M-112), ST4i's oracle (M-113), four readers | the `b9-*` runs, the re-read | M-115 and M-117 validated on Gemma E4B (M-115 not drawn on `list_files_recursively`); M-111 helped in part (no raw 400 left; Bielik's resend to the end 1 of 4 draws), and its wording misread in two families, one trial lost (M-118, L3a, decided; reworded in batch 10, design/30); M-113 and the readers validated by the re-read; M-112 not drawn |

**The research question, final for phase B: can phase A's failure modes be mitigated by improving the server?** Per
finding, from phase A to the last check; the verdicts as round 1's, and **helped in part** where a change was drawn and
moved some of the failures it was built for, not all.

| Finding (batch) | Phase A | Round 1 | Round 2 | Batches 7 to 9 | Verdict |
|---|---|---|---|---|---|
| M-77, the transfer filter (3) | P4 read one by one: master medians 5 to 99 calls, overflows in three trials; Ministral 0 and Granite 3 of 8 on master | the file given in 104 of 104 P4 and 71 of 71 ST4 trials; P4 98 of 104 corrected | the file given in 112 of 112 valid P4 trials of fourteen configs, 98 in one call, at most 16,359 input tokens; P4 108 of 112 corrected (Bielik's older transfer 4) | P4 9 of 9 corrected (`b7-smoke-1`); Ministral ST4 7 of 8 (2 of 8 on the pinned server) | **Validated** (fifteen configs) |
| M-76, a path as a space (3) | Nanbeige 66 of 379 trials; Bielik ST7 1 of 8 | 56 trials, each followed by a right call | 4 smoke draws, each PASS | — | **Validated** |
| M-61, one extent item (3) | Nanbeige, 3 calls | V6 #5 | not exercised | — | **Validated** (one draw) |
| M-59, a path in the other form (2) | Qwen3-Coder (retired) | read rightly, 5 | — | — | **Read rightly**; its family retired |
| M-82, values checked first (3) | Nanbeige and others | read rightly, 10 | — | — | **Read rightly**; the trash hint not drawn |
| M-79, the pointer as a condition (3) | Nanbeige 2 of 19 writes | 0 of 6 | — | — | **Not seen, too few** |
| M-81, no tool named (3) | named in 100 of 144 A5 and P3 traces | 1 of 144; the Claude configs' PASSes fell | 1 of 176 | — | **The pointer's effect went; the Claude configs' A5 and P3 PASSes fell** (kept) |
| M-69, the file-id refusal (2) | Qwen3-Coder, Gemma | Gemma 40 refused sends | — | — | **Not validated for Gemma** (the model's, decided) |
| M-89, a path that starts with the space (4) | Bielik A6 0 of 16 | batch 4's run 8 of 8 | Bielik 8 of 8; Qwen4 and Inkling read rightly | — | **Validated** |
| M-86, the facts of a copy (4) | Qwen4 claimed identical 16 of 16; copies without the newline: Granite 14 and Ministral 3 of 16 | Qwen4's claims 0 of 8 | Qwen4 holds; Granite 1 of 8 and Ministral 0 of 8 copies short | — | **Validated for the claim, and for the act on the HPC two**; Qwen4's copies stay short |
| M-95, the depth cap (4) | (a code defect) | — | 60 calls, no file cut | — | **Drawn, no regression** |
| M-12, a prefix that repeats its directory (5) | Bielik D2 0 of 16 | 0 of 8 | 8 of 8 | — | **Validated** |
| M-92, metadata on a directory (5) | Bielik A2 0 of 15 | 0 of 8 | A2 8 of 8 corrected; A1 two answers made true, FAIL | — | **Validated for A2**; a cost in A1 |
| M-93, a rule that cannot be met (5) | Bielik P3 15 of 16 with no answer; Granite P3 4 loops | Bielik 5 at the round cap | Bielik P3 8 of 8, 8 polls against 219; Granite P3 8 of 8 (5 and 7 in phase A), no loop; the API families toward meetable rules; Gemma's P3 the oracle's (M-104) | Bielik A5 #7 resent an invalid expression to the served context (the note's untouched shape, M-111); batch 9: Bielik's loops back in 3 of 22 A5 and P3 trials, Granite 16 of 16 with none | **Validated for Bielik's polling loops** in round 2, with a residual on the mature server (3 of 22); on Granite the loops did not recur (0 of 8 trials at the cap or the context, against 4 of 16; reads a median of 10 a trial against 26 on master; 0 of 16 in batch 9); costs M-104 (the oracle's) and M-105 |
| M-96, the reasoning record (5) | cause unread | — | Qwen3.6's empty answers shown | — | **Validated** |
| M-101, the tolerant spaces listing (6) | — | 3 listings failed | drawn 3 times, each passed | — | **Validated where drawn** |
| M-103, the filter's `file` without the space (6) | — | 8 calls | 0 | 0 of 68 filtered calls in 45 trials | **Not drawn** |
| M-98, `holds_whole_file` first (6) | Bielik SR1o 0, V1 1, RCo 2 of 8 | — | 8, 8 and 8 of 8 (RCo #7 resumed) | — | **Validated** |
| M-99, the bounded wait (6) | Bielik ST1 1 of 8 | — | 8 of 8; smoke 9 of 9 | `b7-smoke-1` ST1 9 of 9; batch 9: the bound's `pending` read for the first time (7 of 52 reads, each in a window after a federation restart that pinned the QoS counter, M-107's case), and Bielik's ST1 #0 and #1 handed the wait back after it (L2, decided) | **Validated**, where the bound sees the end |
| M-31, the refusal without a list (6); reverted (7) | Bielik SR1n 4 of 8 copies "instead" | 2 of the kind | Bielik 5 of 8 copies "instead" | the restored list drawn 3 times (Inkling), no copy after; Bielik not re-run | **Batch 6's form did not help and was reverted**; the restored text read rightly where drawn |
| M-105, the same unmeetable rule refused (7) | — | — | Bielik A5 2 loops; Granite P3 #7 one repeat | not drawn: no accepted rule sent twice in 71 trials; Bielik A5 7 of 8; not in `b7-bielik-a5-2` nor batch 9's 156 either | **NOT VERIFIED** |
| M-106, ST4's fixture (7) | — | — | one ST4 build lost after the QoS fix | 17 builds, none lost, the other order never needed | **NOT VERIFIED** (no build lost) |
| M-108, ids cut short (8) | Ministral ST2 2 of 8 lost, P5 cut ids; Granite 5 calls | — | Ministral's P5 cut (the eleventh fix reads them FAIL) | ST2: 5 draws, the whole id next in 2; `get_transfer` and `remove_qos_requirement` not drawn | **Helped in part** (`get_qos_requirement`); **NOT VERIFIED** (the other two) |
| M-110, page tokens cut short (8) | Granite 16 of 16 tokens cut, 3 LCp lost | — | — | 11 draws in 7 trials, the whole token next in 3; LCp 6 of 8 | **Helped in part** |
| M-111, the grammar's refusal (9) | the raw 400: Bielik resent to the end in 4 of 6 trials; 194 refused calls in 36 trials of four families store-wide | — | — | 8 draws in 3 families, no raw 400 left; Granite and Ministral 4 of 4 a valid expression next (Granite `|` as after the raw 400, Ministral `|` where it had written `OR` again); Bielik 1 of 4 to the round cap; a token the fact names written as the expression in two families, `=` for `AND` (Bielik 2 of 4) and `anyStorage` (Granite 1 of 3), one trial lost (M-118) | **Helped in part**; M-118 tool-attributable (L3a, decided), its rewording batch 10's (design/30) |
| M-115, `attributes` as a string (9) | Gemma E4B 63 refusals in 28 trials, 4 trials lost | — | — | 51 calls in 13 trials read, none refused, none lost; FA 8, FAn 7 of 8 (one L2); a cost, LCi #4's names-only listing (the model's reading) | **Validated** (`get_file_attributes`, `list_children`); NOT VERIFIED on `list_files_recursively` |
| M-117, the getter's alias and case (9) | Gemma E4B A4 `custom` refused in 8 trials, 6 made-up copies; D5 2 | — | A4 `custom` 5, D5 `JSON` 3, all refused | `custom` 7 of 7 and `JSON` 1 of 1 read; A4's copies with the source's metadata 7 of 8 (phase A 7 of 16, round 2 3 of 8) | **Validated** |
| M-112, the removal hint (9) | — | — | — | not drawn (Bielik's non-ids held a `/`, the path branch answered) | **NOT VERIFIED** |
| M-113, ST4i's oracle, and the four readers (9) | the readers' 12 Gemma E4B trials settled by hand | — | — | `b8-ministral-2`'s six ST4i: the re-read on the mature commit moves exactly the 18 records | **Validated by the re-read** |
| M-71, M-72, the waiting advice (unchanged) | Gemma REn, Haiku V7 | recur unchanged | — | Granite's V7 supplement: 2 of 3 hand-backs on a healthy federation | **Stays** (the model's, decided) |
| M-53, M-70's `more`, M-78's trigger, M-82's trash hint, M-63's `false` | — | not drawn | not drawn | — | **Not drawn** |

**The answer, for phase B.** Yes, for most failures phase B could reach. The structural changes did the most: the transfer
filter (fifteen configs; P4 from tens of calls to one), the readings of the form a model gave (M-76, M-89, M-12: Bielik's
A6 and D2 from 0 to 8 of 8), the conclusion put first in a result (M-98), and the server taking a bounded step (M-99,
M-63). Stated facts moved the families that already recover and ended Bielik's polling loops (M-93), Granite's not recurring; they
also changed next actions the oracles scored (M-104, A1's count), which the corrected layer now reads as the oracle's where
the operator decided so. The last three batches' facts helped in part where drawn (M-108's `get_qos_requirement`, M-110,
M-111), three of batch 7's changes were not drawn at all, and batch 9's two input readings (M-115, M-117) were validated
on the one family that needed them, before its release. Over the fourteen configs the corrected layer rose from 1910 of 2014
(master) to 1953 of 2014, and over the twelve with a round-1 arm from 1650 to 1681 of 1728; most of the rise is Bielik's,
the family most changes were built for. (Those figures are of 2026-12-21; Granite's two round-2 trials resumed since, both
PASS, are not in them: "What stays open" below.)

**What did not move, and why.**
- **Keeping time across calls** (M-71, M-72): three wordings of the advice traded one scenario for the other, four server
  designs failed review, and the operator decided both the model's; Granite's V7 supplement adds two hand-backs on a healthy
  federation (three of its six trials there; Granite has been under M-72 since its shakedown).
- **A refused value sent again** (M-69 for Gemma; Bielik's invalid expression, M-93's resent shape): the refusals are
  accurate, and the models that repeat do so under every wording. Batch 9's fact about where the grammar stops (M-111)
  took Bielik's resend to the end from 4 of 6 trials to 1 of 4 draws, but the one left resent an expression taken from the
  fact's own wording (`=` for `AND`), a misreading Granite shared in its own way (`anyStorage`, the fact's example): M-118,
  tool-attributable by the two-family bar (decided), reworded in batch 10 (design/30).
- **Polling a status that already says it** (M-93's residual): on the mature server Bielik polled an `impossible` summary to
  the round cap in 3 of 22 A5 and P3 trials, each with a rule the note had said cannot be met; the loop needs memory across
  calls to stop, the class withdrawn in design/22.
- **Declines where nothing shows a provider's location** (M-88): the Claude configs' A5 and P3; no tool can say it, and the
  scenario is underdetermined (decided L3b).
- **A copy through the model** (M-86's residual): Qwen4's copies stay one byte short, while Granite and Ministral wrote the
  newline once the read stated it; the server sees the bytes only as they arrive.
- **Reasoning to the output cap** (M-80): Granite's D3, Nanbeige's SR1n; deployment settings, not tools.
- **Long opaque values copied wrongly** (M-108, M-110): the facts help in part; the copy stays the model's, and the server
  completes nothing, since a guess could name another object.
- **Acting beyond the question** (M-29, M-31's listing route): Granite's SR1n 9 of 9 in phase A, Nanbeige's copies; no tool
  text on that route asks for it.

**What stays open** (as of batch 9's classification, 2026-12-22).
- **NOT VERIFIED:** M-105 (three runs without a draw; Bielik, an LLM Lab config, can still draw it); M-106 and the order within
  one second (no fixture makes the case); M-108's `get_transfer` and `remove_qos_requirement` facts (not clearable on Ministral
  or Granite once the HPC jobs end); M-112 (Bielik can still draw it); M-115 on `list_files_recursively` (its family released);
  M-53, M-70's `more`, M-78's trigger, M-82's trash hint, M-63's `false` and `null` answers.
- **Open findings:** M-118 (a token the grammar's fact names written as the next expression, two families, one trial lost:
  tool-attributable, decided 2026-12-22; fixed in batch 10, design/30, pending validation on Bielik's PP-A5 and PP-P3 at K=8 and a
  K=3 smoke with ST1; under design/10 `add_file_qos_requirement` stays stable through that re-run), M-109 (assessed, not built), M-114 (model
  capability, the candidate not proposed); M-69 for Gemma only. M-111 helped in part, M-112 is NOT VERIFIED, M-113 is settled
  (design/29, "Results").
- **The bounded wait's `pending` (M-99, M-107):** read for the first time in batch 9, every read in a degraded window: the load
  guard stopped the federation (load above 20, from other parties too), the stack watcher restarted it, and each restart pinned
  the QoS counter until the counter guard reset it (03:07:41 to 03:10:57, 05:40:46 to 05:45:25, 06:30:10 to 06:35:02; design/29,
  "Results"). M-107's own case, drawn; its audit-log measurement not now (the coordinator).
- **Infrastructure-only trials left in phase B's runs: 11, none bearing on a verdict** (phase A's own are in design/21).
  Batch 9: the smoke's Bielik PP-A4 #1 (LLM Lab's `504`;
  resumable). Round 1 (design/22, "The second part"): `rd4-k8` Gemma REo #3, Haiku RE #7 and Inkling REn #2; `transfers-k8`
  Bielik ST4i #3, Haiku ST4i #7, Nanbeige ST4i #7, GLM ST4 #1 and ST7 #6; `smoke-batch2-1` Bielik and Gemma ST4 #1. Inkling's
  and Nanbeige's cannot be re-run (the framework released both); the others only from round 1's runner. Round 2's Granite A3
  #6 and P6 #1 were resumed on 2026-12-22 (00:11 UTC, round 2's runner `f7acc2a`, a harness-only pass on the tree `b0983a39`):
  both PASS, so Granite's round-2 arm reads 139 of 144 in the corrected layer (137 of 142 valid before). Gemma 4 E4B's round-2
  D3 #6 is on the other branch's record. The HPC models (Granite, Ministral, Gemma E4B) are being released: none of theirs is
  left with only an infrastructure outcome, and their L2 trials (Gemma E4B's FAn #2 in batch 9) can no longer be run again.

**The mature server.** Recommended on 2026-12-21 at master `44f838d`; the coordinator added batch 9, whose merge, master
`24ac0ef` (tree `f27bfe99`), was the mature server when its runs were classified. It is not the last: batch 9's runs found one
tool-attributable failure (M-118, decided), and the coordinator decided on 2026-12-22 to fix it now rather than after phase C,
since phase C's arms would draw this refusal (the raw 400 it replaced was drawn by four families in A5 and P3) and its HPC
arms are effectively one-shot. **Batch 10 (design/30)** rewords M-111's refusal, is validated on Bielik (PP-A5 and PP-P3 at
K=8) and by a K=3 smoke with ST1, and **its merge becomes the mature server**; phase C's arm (a) runs on it, Gemma's again
(only Gemma's had run on `24ac0ef`). `add_file_qos_requirement` stays stable under design/10's fix-and-re-run rule.
Built on 2026-12-22 (design/30): the refusal's text only (the operators first, each with its meaning, the stop by its
character number, what the grammar takes in words, nothing quoted and no example that is itself an expression), no surface
moved, the `onedata_mcp/` tree `d8e9de55`. **After batch 10, phase B is closed** ("Open at maturity", below).

**For the operator (close-out).** Each with a recommendation; none is decided here.
1. **ST4i's six (M-113):** L1, its rule accepts a listing given the file that returned the given id's detail, as ST4's does
   (recommended; an oracle change, paired tests, a store-wide re-read), or the scenario's rule, the model's by M-32's
   precedent.
2. **Ministral's three ST2 failures after M-108's fact:** the model's (recommended; `get_qos_requirement` stays stable) or the
   hint's (a misread answer; design/10 would then ask for a fix and a K=3 re-run, and M-69's three rewordings argue against
   rewording).
3. **Bielik A5 #7:** the model's under the context rule (recommended) or L2; and whether M-111's candidate (a pre-request
   check of the expression with batch 7's mirror, saying where 25.0's grammar stops) goes into a later batch.
4. **Bielik V3 #1 (M-112):** the model's (recommended), the hint's first clause recorded; its candidate for a later batch.
5. **Granite D5 #1:** L2 (recommended) or the model's.
6. **M-105:** leave NOT VERIFIED, or a further Bielik A5 run at K=8 to clear it (recommended if the change is to count as
   validated).
7. **No revert, no demotion:** none of batch 7's or 8's changes hurt where drawn, and no new tool-attributable failure
   appeared on the recommended readings, so every changed stable tool stays stable.
8. **Granite's two infrastructure-only trials:** resume before the HPC jobs end, or leave them.
9. **The mature server:** master `44f838d` (recommended), phase C against it.

Decided since, by the coordinator: items 1, 3 and 4's candidates went into batch 9 (design/29), whose merge is `24ac0ef`; item
6's further Bielik A5 run (`b7-bielik-a5-2`) and batch 9's runs drew no repeat; item 8's two trials were resumed (both PASS).

**The coordinator's decisions on batch 9 (2026-12-22).** design/29, "The coordinator's decisions", in full: M-118 and Bielik P3
#4 the tool's (L3a), fixed now in batch 10 (above); every batch-9 trial in a degraded window of the federation L2 when its
failure is QoS-, fixture- or federation-shaped, which settles the smoke's Bielik ST1 #0 and #1 as L2; Gemma E4B LCi #4 and
Bielik A5 #1 the model's; Gemma E4B FAn #2 L2; M-112, M-115 on `list_files_recursively` and M-105 left NOT VERIFIED; the
smoke's Bielik PP-A4 #1 left; M-107's audit-log measurement not now; no supplementary batch-9 run (batch 10's validation
runs Bielik's A5 and P3 at K=8 and a K=3 smoke with ST1).

**Open at maturity (the freeze rule, from batch 10; design/30). No longer in force since 2026-12-22 ("Phase C", below).** After batch 10 phase B is closed and the server is frozen
at batch 10's merge. A finding from batch 10's validation runs, from phase C or from any later run goes on this list, not
into a new batch, unless it is a tool-attributable regression of the mature server itself: a failure, on the decided
reading, caused by a change of phase B's batches (batch 10's wording included), which is fixed and re-run as design/10
asks. Each
entry: the finding, its evidence, its reading, and the candidate if one exists. The list starts as "What stays open" above,
M-118 aside (fixed in batch 10, pending its validation), with one entry of batch 10's own:
- **`add_file_qos_requirement`'s `expression` description** still glosses the operators with words ("Operators: '&' (AND),
  '|' (OR), '\\\\' (exclusion)"), quotes `'='` ("USE SINGLE EQUALS '=' (NOT '==')") and names example expressions
  (`country=PL`, `type=ssd`, `geo=EU`): the shape M-118 removed from the refusal, in the tool's surface. The gloss is the
  candidate cause of `AND` and `OR` that `research/mcp-design-insights.md` (2.5) records. Not changed: a description change
  moves the surface. No run has tied a failure to it.

## Phase C: PPAM's models against the mature server

**Changed 2026-12-22 (design/31).** By the coordinator's decisions, phase C's server is the simplified one of design/31, the `onedata_mcp/` tree `788cb3d3c67950707f00453591f655d5d4190872` (`server_tree` in `round-c.toml`), which is what "the mature server" now means in this section, and arm (b) is dropped. `devstral2` is dropped to save GPUs and is out of the plan's lanes, so phase C is one run each of `gemma`, `glm47` and `granite41` on this server, 432 trials. The server is kept fixed only while a round is measured, and open findings go into the next round: the freeze rule of design/30 and "Open at maturity" no longer holds. `glm47`'s `served_context` is 65536, agreed with the serving side. The text below is as planned before where these do not change it.

**Run on 2026-12-24: "Results", at the end of this section.**

**Changed 2026-12-24.** These replace what the paragraph above and the text below say on the same points.

- **The server** is master's, the `onedata_mcp/` tree `2a719e93090fe1b36bde53e087bfedfe7835759e` (`server_tree`). `ppam-c-gemma` was measured on `788cb3d3c67950707f00453591f655d5d4190872`: `round-c.toml`'s `measured_trees` keeps the report reading it on that tree, and the report says so (`PHASEC_TREE` overrides both). Gemma has both its arms. Its lane stays in the plan, and the queue refuses it, since it resumes no run with a pass on another tree.
- **LFM3-1.7B joins** (`lfm3`, `omcp-lfm3`), by the coordinator's choice, as the smallest current model built for tool calling; its card says it "is designed for local agents, tool calling, structured outputs, and domain-specific fine-tuning" and is not recommended for complex multi-step reasoning (huggingface.co/LiquidAI/LFM3-1.7B, accessed 2026-12-24). The card gives no release day: it cites the model as of 2026, with a technical report numbered arXiv 2612.00514 (December 2026). PPAM never ran it, so it has no PPAM arm.
- **Mistral 5 Nano** (`mistralai/NemoChonk-Nano-95B-A7B-Preview`, released 2026-12-17 by its card), the newest open Mistral, was considered and dropped: its architecture is only in Mistral's own vLLM fork and needs newer GPUs than the serving side has.
- **`devstral2` stays dropped:** by the coordinator, a year old and deprecated by its maker.
- **Each HPC model (`glm47`, `granite41`, `lfm3`) runs twice:** `ppam-c-<config>` on the present server and `ppam-c-snapshot-<config>` on PPAM's `08e201b` (arm (b), back for these three; "Commands"). It was run as `ppam-snapshot-<config>`, which the report reads as the same arm.
- **Before a queue start on this tree (the coordinator's):** `$ROOT/ppam-queue/phaseb-round-c.commit` pins the commit of Gemma's run, `343a329`, so the queue refuses every lane at a commit with another `onedata_mcp/`. (`ppam-c-glm47` and `ppam-c-granite41` had been started from `d5498c1`, on this tree, and not finished, when this was written. Under a pin at a later commit the queue's record check refuses to resume them, so a resume of either is from `d5498c1`.) Move the pin aside, as the one before it was (`.superseded-24ac0ef`):
  `mv "$ROOT/ppam-queue/phaseb-round-c.commit" "$ROOT/ppam-queue/phaseb-round-c.commit.superseded-343a329"`.

**Status (planned 2026-12-22; batch 10 the same day).** The code, the configs, the queue's plan and the report are ready.
Gemma's arms ran first: arm (a), `ppam-c-gemma`, on batch 9's merge, which batch 10 supersedes, so it runs again on batch
10's merge; arm (b), `ppam-c-snapshot-gemma`, stays valid ("The mature server, and the runner"). The other runs wait for
batch 10's merge and for the HPC Burst framework's owner to serve the three models.

PPAM's models are re-run against the mature server in PPAM's form: PPAM's 18 scenarios at K=8 (144 trials a model),
scored by the ported oracles, reported in PPAM's three layers and the corrected layer. Each model that can run gets
**two arms**, both on the validation federation, so that the server's effect is told from the rest (the federation, the
harness and the serving stack together):

| Arm | Run id | Server | What its difference to the other arms separates |
|---|---|---|---|
| (a) | `ppam-c-<config>` | the mature server, the harness's own `onedata_mcp/` in process, from a runner at the mature commit | `(a)` against `(b)`: the server's effect, on one federation, one harness and one serving stack |
| (b) | `ppam-c-snapshot-<config>` | PPAM's snapshot `08e201b`, through `--server-checkout` | `(b)` against PPAM's published result: the federation's, the server being PPAM's on both sides, together with what else differs between PPAM's run and this one: the harness (fixtures, resets, the second reader) and the serving stack (another endpoint and vLLM, perhaps another quantization) |
| PPAM | `20260503T002305_k8` | PPAM's server, SPICE's federation | `(a)` against PPAM: all of them |

### Which of PPAM's seven models can run

PPAM's own per-model figures (PPAM's three layers, 144 trials each; the last layer is in `research/k8-headline-2026-05-03.md`,
and all three were read from the stored run `20260503T002305_k8` by `make k2val-ppam-replay`'s rows on 2026-12-22):

| PPAM's model (its endpoint) | As measured / parser-bug layer / deployment lift | Today | Phase C |
|---|---|---|---|
| `claude-sonnet-4-5` (Claude Code, the subscription) | 144 / 144 / 144 | **Retired on 2026-11-30; the subscription refuses it** (probed 2026-12-22) | **Cannot run.** To run it the operator would need an endpoint that still serves Sonnet 4.5 (only the subscription was probed; whether an API account still reaches it was not) and a config for it; the harness's `anthropic` backend exists for that, billed per token. Without one, `sonnet-default` (Sonnet 5.5 with no effort set, as PPAM's Claude leg ran) is its successor and is measured in phases A and B, which is not the same model |
| `gemma-4-31b-it` (local vLLM) | 144 / 144 / 144 | on LLM Lab as `gemma` (`google/gemma-4-31B`) | **Runs**, at any time |
| `deepseek-v4-pro` (OpenRouter, pinned to SiliconFlow) | 141 / 141 / 141 | **Not served by LLM Lab, which has V4-Flash only** (`deepseek`, `deepseek41`) | **Cannot run.** The operator would need an endpoint that serves V4-pro: PPAM's route (an OpenRouter key and credit, the provider pinned to SiliconFlow with `allow_fallbacks` off, `max_tokens` 4096) or another host of a 1.6T-parameter model (49B active, `research/current-state-2026-05-02.md`); a config slot and, for the provider pin, a way to send that block |
| `qwen3.6-35b` (Cyfronet Forge) | 140 / 141 / 141 | **LLM Lab retired it on 2026-12-21.** It was measured through batch 5 before that (`ppam-snapshot-qwen36`, `ppam-master-qwen36`, `ppam-b1-qwen36`, `b5-l1-qwen36`; round 2 left it out) | **Cannot run on the mature server.** Its three arms stay as measured. The operator would need another endpoint serving Qwen3.6-35B-A3B (the framework, if its owner will serve it) |
| `glm-4.7-flash` (Cyfronet Forge) | 125 / 130 / 130 | the HPC Burst framework, if its owner serves it (from about 23 December, about a day each) | **Runs when served** (`glm47`): first in the framework's priority |
| `granite-4.1-30b` (local vLLM) | 106 / 114 / 124 | the framework, as above | **Runs when served** (`granite41`): second |
| `devstral-2-123b` (local vLLM) | 126 / 132 / 132 | the framework, as above (four GPUs, slow) | **Runs when served** (`devstral2`): third |

So four of the seven can run: the three the framework may serve, and Gemma. Three need the operator: Sonnet 4.5 and
DeepSeek V4-pro an endpoint, Qwen3.6 an endpoint it no longer has. PPAM's published figure for those three stays in the
paper and is not re-measured; `make k2val-phasec-report` shows PPAM's arm for a config whose model it ran and leaves the
other arms "-" until they exist.

### The three configs (`k2val.toml.example`; added 2026-12-22)

The same loopback endpoint and key file as the HPC four (`http://127.0.0.1:29920/v1`, `<loopback key dir>/study.key`),
each in its own space (`omcp-<config>`, owner `nordic-marine-dc`, mirror `vistula-dc`; `benchmark/valfed/README.md`,
"PPAM's own models' spaces"). **PPAM's own sampling:** its request carried temperature 1.0 and `max_tokens` and nothing
else (`benchmark/panel.py` at `08e201b`: `LLMConfig`'s temperature default of 1.0, and the adapter's one `create` call,
which passes temperature, `max_tokens` and the leg's `extra`, none for these), so each config sends temperature 1.0 and no
`top_p`, `top_k` or chat-template switch; where a model's `generation_config.json` holds a default for one, the server
applies it, as at PPAM. Thinking is left at each model's default. Nothing was called.

| Config | Hub id | `max_tokens` | `served_context` | Sources and what differs from the card |
|---|---|---|---|---|
| `glm47` | `zai-org/GLM-4.7-Flash` | 16000 (PPAM: 32768) | 65536 | agreed with the serving side (2026-12-22); with thinking on, vLLM's `glm47` tool parser constrains the tool call's envelope only. PPAM ran it at `LLMConfig`'s default 32768 (`panel.py` sets none on the Forge legs), and its 144 trials all ended `stop`, the longest using 10589 output tokens in all its rounds, so the cap never bound and the panel's 16000 is sent. The card's "Default Settings (Most Tasks)" are temperature 1.0 and top-p 0.95 (huggingface.co/zai-org/GLM-4.7-Flash, read 2026-12-22); its `generation_config.json` gives temperature 1.0. Thinking on, the default; one GPU, its `glm47` tool parser |
| `granite41` | `ibm-granite/granite-4.1-30b` (BF16 instruct) | 4096 (PPAM's) | 32768 | the default of PPAM's local-vLLM cap (`LOCAL_VLLM_<N>_MAX_TOKENS`, `panel.py`; PPAM's `.env` sets none for it, read for those lines only 2026-12-22). The card gives no sampling setting and its `generation_config.json` none (read 2026-12-22). One GPU, its `granite4` tool parser. PPAM's own 10 deployment-artefact lifts were Granite's: `<tool_call>` markup left in the answer, which the third layer counts as a pass |
| `devstral2` | `mistralai/Devstral-2-123B-Instruct-2512` (FP8, the official) | 8192 | 32768 | PPAM raised it from 4096 to 8192 for a K=1 probe on 2026-05-02 (`research/llm-output-stability-findings.md`, L-2's sister observations), and PPAM's `.env` sets `LOCAL_VLLM_3_MAX_TOKENS=8192` for it (read for that line only; the file was last changed in July 2026, after the K=8 run, so this is the operator's setting and not a record of 3 May). The K=8 run's own cap is not recorded; none of its 144 trials used more than 1045 output tokens in all, so 4096 would not have bound either. **The card's examples and `generation_config.json` give temperature 0.15 (read 2026-12-22): PPAM's 1.0 stays**, so this run differs from the card's advice as PPAM's did. Four GPUs, slow; native function calling |
| `lfm3` (added 2026-12-24) | `LiquidAI/LFM3-1.7B`, revision `f72dfe95`, BF16 | 16000 | 65536 (`max-model-len`) | the card's sampling, not PPAM's (below). Served (the HPC team, 2026-12-24) by vLLM 0.35.0 on one A100, tool parser `qwen3_coder`, reasoning parser `qwen3`, **thinking on by default**; nothing is sent to change it. The reasoning counts toward `max_tokens`, so the panel's 16000 is sent, as for `glm47` with thinking on (the card's 2048 is its quick start's); 49536 tokens are left for the prompt. The card asks to keep the current tool-use turn's reasoning in the history, and the adapter sends it back as `reasoning_content`, never in `content` |

**`lfm3`: what the request sets and what the server does** (the card's set for "chat, tool use, agents, coding" is `temperature=0.1,top_k=50, repetition_penalty=1.1`, and the checkpoint's `generation_config.json` gives the same three; both read 2026-12-24):

| Value | Set by |
|---|---|
| `temperature` 0.1 | the request |
| `max_tokens` 16000 | the request |
| `top_k` 50 | the server, from the checkpoint's `generation_config.json` |
| `repetition_penalty` 1.1 | the server, from the same file |
| `top_p` | neither: not sent, and not in the file; vLLM's own default |

The HPC team states that the file is applied whenever a request does not set a value, so the config sends no `top_p`, `top_k` or penalty, and a test reads the request's body. **To watch, a hypothesis that nothing here tests:** vLLM's `repetition_penalty` counts tokens of the prompt as well as of the reply, so 1.1 may bear on the copying of long file ids and page tokens.

`gemma` is PPAM's Gemma already (design/10, "Gemma, the seventh config": temperature 1.0, `max_tokens` 4096, the model's
own `top_p` and `top_k` pinned).

### The mature server, and the runner

- **`MATURE_COMMIT` is batch 10's merge into master** (design/30; its sha is recorded here once it merges). Its
  `onedata_mcp/` tree is `d8e9de5534a4983b0b5b48cfa446342aed3d63b2`, the tree of batch 10's tip, now `server_tree` in
  `round-c.toml`; a merge keeps it unless master's `onedata_mcp/` moves first, so check `git rev-parse
  MATURE_COMMIT:onedata_mcp` against it before a run. **Why batch 10's, not batch 9's:** batch 9's runs found one
  tool-attributable failure of its own wording, M-118 (a token the grammar's refusal named written as the next expression,
  in two families, one trial lost), and the coordinator decided to fix it before phase C, whose arms would draw this refusal
  ("Phase B: close-out", "The mature server"). Batch 10 changes that refusal's text only, and no surface. Batch 9's merge,
  `24ac0ef03eb584aad6cd444c0b6cf35c96ce3b2d` (#103, tree `f27bfe99e7fcc0bd1f0d96b161811e6c0c1e5e14`), was named here
  first and is superseded; the close-out above had recommended `44f838d`, phase B's last before batch 9.
- **Gemma's arm (a) on batch 9's merge is superseded; its arm (b) stays valid.** `ppam-c-gemma` ran on `24ac0ef` (tree
  `f27bfe99`), before batch 10. Its directory is moved aside under the evidence root as `superseded-ppam-c-gemma-24ac0ef`,
  the store's form for a superseded run, and arm (a) is run again under the same id on batch 10's tree. The move is the
  coordinator's, before the re-run (`mv "$ROOT/ppam-c-gemma" "$ROOT/superseded-ppam-c-gemma-24ac0ef"`): left in place, a
  resume would continue its records, which the report would not count as arm (a) since their tree is not the plan's.
  `ppam-c-snapshot-gemma`, arm (b), stays valid: its server is PPAM's snapshot `08e201b`, which batch 10 does not touch,
  and batch 10 changes no harness code (in `benchmark/` only this plan's tree).
- **The server is defined by its `onedata_mcp/` tree**, `git rev-parse MATURE_COMMIT:onedata_mcp`, as round 2's was. It is
  `server_tree` in `benchmark/k2val/phaseb_rounds/round-c.toml`; empty, the queue's dry run says so and a real start is
  refused, and the report leaves arm (a) empty and flags it. Changing it is one commit (or `PHASEB_SERVER_TREE=<tree>` in
  the queue's environment and `PHASEC_TREE=<tree>` for the report).
- **The runner is a master commit with that tree and with phase C's configs and spaces**, not necessarily `MATURE_COMMIT`
  itself. Whatever comes after batch 10 in master with `onedata_mcp/` unchanged is the same server; `PHASEB_COMMIT` is that
  commit. **Both arms run from this one runner**, so the scenarios, fixtures and readers are the same and only the server
  differs.
- Run `make valfed-up` from the runner first (it adds the three spaces; `benchmark/valfed/README.md`). Never from a
  checkout whose layout lacks them.

### Order, trial counts and time

The framework serves its models about a day each, one at a time, in this priority: `glm47`, `granite41`, `devstral2`.
Per model, once the framework says it is ready: **the probe, then arm (a), then arm (b)**. (a) comes first so that a day
that ends early leaves one complete arm, the one phase C asks about, and not two halves; (b) follows and a stopped run of
either is continued with the same line plus `K2VAL_RESUME=1` if the model is served again. `gemma` is on LLM Lab and can
run at any time, in the gaps between the framework's days, with no other LLM Lab run at the same time (the one key).

| Model | Probe | (a) `ppam-c-<c>` | (b) `ppam-c-snapshot-<c>` | Trials | Rough time of (a) and (b) |
|---|---|---|---|---|---|
| `glm47` | `weather`, `array` (at most 3 requests each) | 144 | 144 | 288 | 1.3 h + 1.3 h |
| `granite41` | as above | 144 | 144 | 288 | 1.6 h + 1.6 h |
| `devstral2` | as above | 144 | 144 | 288 | 1.4 h + 1.4 h, **a floor**: the framework calls it slow |
| `gemma` | none: served by LLM Lab | 144 | 144, or none | 288 or 144 | 1.4 h + 1.4 h |

**1152 trials in all, 1008 if `gemma`'s (b) is not repeated.** About 11.3 hours, 9.9 without that run. The times are
`[ppam_seconds]` of the plan: PPAM's stored `wall_clock_seconds` of a model's 144 trials (`glm-4.7-flash` 1251 s,
`granite-4.1-30b` 1600, `devstral-2-123b` 1463), times 3.55, the ratio of the harness's run of Gemma (4860 s, round 2)
to PPAM's own trials of it (1367 s), which stands for the fixtures, the resets and the judge; PPAM's endpoints were not the
framework's, and the first run of each replaces these.

**`gemma`'s (b) repeats phase A's `ppam-snapshot-gemma`**: the same server (`08e201b`), federation and config, 144 trials
read by the same harness. It is planned as asked. Lean: run it, since it is cheap, keeps all of phase C's records at one
harness commit and federation state, and its difference to phase A's run is the run-to-run spread at K=8 on one arm,
which no other pair gives. If it is not run, the report takes `ppam-snapshot-gemma` as gemma's snapshot arm (the same
rule, nothing to configure) and says which run it read.

### Before starting, for each model

- The framework says this model is ready and its id is served. Model requests go to the framework's owner (design/10,
  standing rule). `VALFED_LOOPBACK_KEY_DIR` is set for `make valfed-up`.
- **The served context in force matches the config's:** 32768 for `granite41`, 65536 for `glm47`; `glm47`'s
  `max_tokens` is the operator's to raise toward PPAM's 32768.
- `$VALFED_HOME/HOLD` does not exist and the study coordinator's limits allow the run (design/10).
- The probe, one per model, as design/20 gives it for the HPC four (a stub tool server, no federation): 

      make k2val-probe K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=glm47

  What to look for (the cards were read for their serve lines on 2026-12-22; the framework's own flags are the owner's):
  `glm47`, a structured call, and the reasoning in its own field (`reasoning_text_length` above 0) with none left in the
  answer: the card serves it with `--tool-call-parser glm47 --reasoning-parser glm45`, and the framework has named the
  tool parser only; `granite41`, a structured call from the `granite4` parser, also in the `array` case (PPAM's own
  L-3: that parser covered the early rounds of a long chain and leaked `<tool_call>` markup into the answer in later ones,
  which is what its 10 deployment-artefact lifts were); `devstral2`, a second request that is not refused: the card
  serves it with `--tool-call-parser mistral`, and a Mistral template may insist on one tool-call id form (Ministral's is
  nine characters), which the adapter sends back as given (`test_openai_compat_tool_call_ids.py`). A probe that does not
  pass goes to the framework's owner before any run.
- `lfm3`: `VALFED_LOOPBACK_KEY_DIR` again, and `make valfed-up` for its space. The probe should show a structured call
  from `qwen3_coder` and the reasoning in its own field, none left in the answer.

### Commands

From the runner (`PHASEB_COMMIT` its commit), with `VALFED_HOME` set and `ROOT=$VALFED_HOME/evidence/k2val`.

**Arm (a), through the generalized queue** (`phaseb_queue.sh`, on the named plan `round-c.toml`, which the queue calls
round `c`; its dry run says phase C). One lane per model, started by hand when the model is served; `gemma`'s starts with
no `--lane`:

    make k2val-phaseb-plan-check PHASEB_ROUNDS=c                       # the plan's own invariants
    make k2val-phasec-queue K2VAL_QUEUE_DRY_RUN=1                      # every lane's commands, and what is PENDING
    PHASEB_COMMIT=<runner commit> make k2val-phasec-queue K2VAL_QUEUE_LANE=glm47    # then granite41
    PHASEB_COMMIT=<runner commit> make k2val-phasec-queue K2VAL_QUEUE_LANE=lfm3     # when it is served
    PHASEB_COMMIT=<runner commit> make k2val-phasec-queue K2VAL_QUEUE_LANE=gemma    # measured: refused (2026-12-24)

Each is `K2VAL_SCENARIOS=PPAM K2VAL_K=8 K2VAL_RID=ppam-c-<c>` in process (`K2VAL_SERVER_CHECKOUT` blank), with the queue's
pin of the commit, its lock per config, its wait for `HOLD` and its record check after the run (in process, clean, on the
plan's tree). Run it in tmux.

**Arm (b), plain commands (dropped 2026-12-22, design/31; back for `glm47`, `granite41` and `lfm3` on 2026-12-24): the queue cannot express a server checkout.** It blanks `K2VAL_SERVER_CHECKOUT` on every make
line, refuses a panel config with a `[server]` table and fails the record check of any pass that names a server; phase
A's `ppam_rerun_queue.sh` has fixed lanes and names. So (b) is one command per model, under the **same lock** the queue
takes for the config (`flock <root>/ppam-queue/locks/<c>.lock`, which a test pins), so that it waits for the queue's
run of that config and the queue's waits for it: the two arms of a model share its space and never overlap. Hand-started
runs take no other lock, so never start two of the same config. `<snapshot checkout>` is PPAM's snapshot with its own
`.venv`:

    test "$(git -C <snapshot checkout> rev-parse HEAD)" = 08e201b391560efec5062a612b7a7a4deabba4d6 \
      && test -z "$(git -C <snapshot checkout> status --porcelain --untracked-files=no)"
    test "$(git rev-parse HEAD)" = "<runner commit>" && test ! -e "$VALFED_HOME/HOLD"
    mkdir -p "$ROOT/ppam-queue/locks"
    SSL_CERT_FILE="$VALFED_HOME/tls/ca-bundle.pem" flock "$ROOT/ppam-queue/locks/<c>.lock" \
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=<c> K2VAL_SCENARIOS=PPAM K2VAL_K=8 \
        K2VAL_RID=ppam-c-snapshot-<c> K2VAL_SERVER_CHECKOUT=<snapshot checkout> K2VAL_ARTEFACT_ROOT="$ROOT"
    # a run that stopped: the same line with K2VAL_RESUME=1

`K2VAL_SERVER_CHECKOUT` goes on that line only: exported, the queue refuses to start (a snapshot run must not become an
arm (a) run). Each (b) run's `run.json` is read before it is classified: `server_under_test.commit` must be `08e201b`
(the report tells an arm by it).

### The report, and what it can say

    make k2val-ppam-replay PPAM_RUN=<PPAM's stored run, artefacts/20260503T002305_k8> PPAM_REPLAY_OUT=$ROOT/ppam-replay-c
    make k2val-phasec-report K2VAL_ARTEFACT_ROOT=$ROOT PPAM_REPLAY_OUT=$ROOT/ppam-replay-c \
      PPAM_CLASSIFIED="<the classification files>" PHASEC_REPORT_OUT=$ROOT/phasec-report.md

Run the replay **from the runner's commit**, so that PPAM's corrected column and the re-run's use the same fixes. The
report (`benchmark/k2val/phasec.py`) gives each config three arms side by side, in PPAM's layers (as measured, + reader
fixes, + deployment lift) and in the corrected layer, as totals and per scenario, with three differences: arm (b) against
PPAM (the federation, with the harness and the serving stack), (a) against (b) (the server), (a) against PPAM (all of
them). PPAM's arm is PPAM's **own stored
verdicts** (`replay.jsonl`'s `ppam_as_measured`, `ppam_946` and its deployment lift), not the port's: it gives each
model's published figures (checked against the stored run on 2026-12-22: `glm-4.7-flash` 125, 130 and 130 of 144;
`granite-4.1-30b` 106, 114 and 124; `devstral-2-123b` 126, 132 and 132; `gemma-4-31b-it` 144 in all three; 926, 946 and
956 of 1008 over the seven), and the replay's re-read for the corrected columns. The port's own verdict reads D1 as a fail
whatever the answer (design/21), so no column of the arm is it. An arm is a record's server, never its directory's: the
snapshot arm by `server_under_test.commit`, arm (a) by the `onedata_mcp/` tree its pass recorded, matched to the plan's or
`PHASEC_TREE`'s (a tree not named leaves it empty with a flag). The `ppam` column is **SPICE, another federation**
(and another harness and endpoint): a difference to it cannot be put down to the server without arm (b).

**D1 is not like for like in PPAM's layers, for these three models.** PPAM's offline rescore never judged D1 (it replayed
it with an empty spaces snapshot, which passes any answer), so every one of its measured D1 fails was lifted by the
parser-bug layer, and 17 of those 18 lifts, all in `devstral-2-123b`, `granite-4.1-30b` and `glm-4.7-flash`, are not
right answers (`research/ppam-k8-replay-2026-12-17.md`). `glm47`'s PPAM cell for PP-D1 reads 4 / 8 / 8 of 8 in PPAM's
layers and 5 of 8 in the corrected layer. So in PPAM's layers `c-snapshot - ppam` on D1 is not a federation effect, and the
**corrected columns are the like-for-like ones** for these models, with the replay run from the runner's commit.

What it cannot say: a model PPAM ran that cannot run now has only its PPAM arm; and PPAM's per-scenario cells are of 8
trials, as the re-run's are, so a difference of one is within K=8's spread (the `gemma` pair above measures it).

### For the operator

1. **`glm47`'s `max_tokens`**: 16000 (recommended: PPAM's 32768 never bound, and the context is unknown) or PPAM's 32768
   once the framework states a context that holds it.
2. **`devstral2`'s `max_tokens`**: 8192 (PPAM's `.env`, recommended) or 4096 (the code's default); neither bound at PPAM.
3. **Temperature 1.0 for all three**, PPAM's, against the card's 0.15 for Devstral (recommended: PPAM's, so that only the
   server and the federation differ); each is one value in `k2val.toml.example`.
4. **`gemma`'s arm (b):** run it (recommended) or take phase A's.
5. **Sonnet 4.5, DeepSeek V4-pro, Qwen3.6:** whether to arrange an endpoint for any (above); otherwise they stay PPAM-only.
6. **`MATURE_COMMIT`:** batch 10's merge (design/30). When it merges: its sha in "The mature server, and the runner",
   `server_tree` checked against its `onedata_mcp/` tree, the runner commit, and `ppam-c-gemma` moved aside as
   `superseded-ppam-c-gemma-24ac0ef` before Gemma's arm (a) is run again. Batch 10's validation runs (`b10-bielik-1`,
   `b10-smoke-1`; design/30) use LLM Lab, as `gemma` does, so not at the same time as its re-run.

### Results (2026-12-24)

Read from the stored records alone. `glm47` and `granite41` ran on both servers the same day (11:08 to 14:48 UTC), `lfm3` after them (14:57 to 18:14), one run of 144 trials per model and server, each trial with a valid record. The storages carried their labels in all six. Corrected layer / work done, of 144:

| Config | PPAM's server, `08e201b` | the present server, tree `2a719e93` |
|---|---|---|
| `glm47` | 133 / 130 | 143 / 138 |
| `granite41` | 137 / 137 | 144 / 144 |
| `lfm3`, not one of PPAM's | 121 / 113 | 127 / 118 |

`gemma`, measured on 2026-12-22 on the tree `788cb3d3` and without labels: 140 / 124, then 144 / 128.

**The reader.** GLM-4.7 gave two right P6 answers as a list with the paths in bold, and PPAM's path reader kept the asterisks. The corrected layer's twelfth fix reads them (design/21). Of the some 13,500 stored PP records it moves these two, from FAIL to PASS (#0 on PPAM's server, 132 to 133; #3 on ours, 142 to 143), and none of PPAM's own run (951 of 1008).

**Compared with the same day's run on PPAM's server, not with the paper's 130 and 124.** The paper's figures come from another federation, harness and endpoint, without the labels, and from PPAM's last layer, which lifts every failed D1, right or wrong, and ten of Granite's answers with leaked tool-call markup. PPAM's own server, run again here, gives 133 and 137. Against the paper, three trials of GLM's gain and thirteen of Granite's would be put down to our server and are not its work. PPAM's own layers do not show the servers' difference either (120 and 121, 109 and 109): its oracle asks for a `get_transfer` call, so it fails every P4 answered with one filtered listing.

**Per task**, corrected of 8, work done in brackets where it differs. Not listed: 8 of 8 in every cell.

| Task | `glm47` | `granite41` | `lfm3` |
|---|---|---|---|
| A5 | 5 (3) to 8 (7) | 5 to 8 | 0 to 5 (4) |
| P3 | 6 (5) to 8 | 7 to 8 | 4 (2) to 3 (1) |
| P4 | 7 to 8 | 5 to 8 | 1 to 8 |
| D1 | 7 to 8 | 8, 8 | 7 to 4 |
| D2 | 8, 8 | 8, 8 | 6 to 7 |
| D3, A2, A3 | 7 to 8 each | 8, 8 | 8, 8 |
| A4 | 7 to 8 (4) | 8, 8 | 7 (1) to 8 (2) |
| D5, D6, A6, P5 | 8, 8 | 8, 8 | 8 to 7 each |
| P6 | 8 to 7 | 8, 8 | 8, 8 |

**GLM-4.7 and Granite 4.1: 18 failures on PPAM's server, 1 on ours.**

- **13 of the 18 are the server's, in three tasks.** A5 and P3, nine: `country=EU`, `region=EU` or `providerId=eu` accepted with an id and no word that no storage matches (8), and one rule declined because the space listing shows no labels. P4, four: the default listing holds ongoing transfers only, and its empty list was read as "no transfers".
- **On ours the same first guesses were made, and answered.** `country=EU` or `region=EU` was refused with the storages' labels in 17 of the 32 A5 and P3 trials, and `geo=EU` followed in all 17 (M-123). All 16 P4 trials gave the listing the file (M-77).
- **5 are the model's**, all GLM-4.7's, one each: a miscopied directory in A2 and in A3, the metadata forgotten in A4, the last six of 27 spaces left out in D1, a garbled answer in D3. None came back on ours, but nothing in our server explains that, and one slip in eight trials may not come back in a second run either.
- **D1's has another reading, the server's** (the coordinator's, with LFM3's below, for the order of the listing's fields). The trial does not show that cause: GLM-4.7 wrote every name it gave rightly. It asked for the providers space by space, though the listing holds them, stopped after 20 of the 27, and answered with the first 21.
- **The one failure on ours** is GLM-4.7's P6 #5, a miscopied directory name repeated six times (M-125, batch 12).
- **One number went the other way: GLM-4.7's work done in A4, 7 to 4.** Its copy, written back through the model, lost the last newline twice and got a second one twice; on PPAM's server all eight copies were right. In PPAM's own run it dropped the newline in 7 of 8 (M-86), so the slip is the model's; whether our results' `ends_with_newline` plays a part in the doubled one, seen in no other stored copy, is not known. 0 against 4 of 8 is within chance (p = 0.08).

**LFM3, the addition: 121 to 127.**

- **Served** as planned ("The three configs"). In the serving side's start-up check, as they reported it, the model first spent all 4,224 reply tokens on thinking at a prompt of 28,672; with 16,000 it passed.
- **The gain is P4 (1 to 8) and A5 (0 to 5)**, the server's: the listing given the file in all 8, and a wrong expression answered with the labels or the providers' ids. In A5 `replicas_num` inside the expression held it back (M-124).
- **The other 16 tasks together: 120 to 114 of 128**, within chance (p = 0.26). Of the 14 failures, D1's four are the server's (next), as are D2's and D5's (M-126, M-125), and P3's five are M-124's kind; the other three are the model's (design/40, "LFM3's other misses").
- **D1's failures are the server's, on both servers.** `list_user_spaces` gives a space's name after its id and its two providers' ids, and LFM3 wrote ids for names, or names without their first part. Its answer step was replayed on changed listings, counting only exact lists of the 28 spaces:

  | Listing | exact |
  |---|---|
  | as it is | 8 of 32 |
  | the name last | 4 of 20 |
  | only the name moved, to the front | 12 of 21 |
  | the name, the id, the providers, then the other fields | **21 of 23** |
  | the name first, the empty fields left out | **28 of 32** |
  | the empty fields left out, the order as it is | 8 of 32 |

  The second, third and fourth are from a probe cut short by its time limit (as it is, there: 6 of 21). The fix, the order of the fields, is batch 13's (M-129, design/41); not yet re-run.
- **So D1's 7 and 4 of 8 are not a difference between the servers:** PPAM's has the same order. Nor are the labels the cause: in an earlier replay, 32 each, ours gave 10 exact lists, ours without the labels 8, PPAM's 11.

## Round 3: the newest models (prepared 2026-12-22)

By the coordinator's decision of 2026-12-22 the panel takes two newer models, and round 3 runs PPAM's 18 scenarios at K=8 on them and on Bielik against the simplified server of design/31 with design/32's note on an impossible requirement (`server_tree` `64b1f6759e` in `benchmark/k2val/phaseb_rounds/round-3.toml`).

| Config | Model | Space | Settings |
|---|---|---|---|
| `sonnet56` | `claude-sonnet-5-6`, Claude Code on the subscription | `omcp-claude-sonnet56` (`omcp-sonnet56` would begin with `omcp-sonnet`) | `sonnet-default`'s: no effort set |
| `qwen38` | `Qwen/Qwen3.8-27B`, LLM Lab | `omcp-qwen38` | the card's thinking-mode sampling, `max_tokens` 32768, no served context stated (`k2val.toml.example` has the sources) |

| Runs | Run id | Server | Trials |
|---|---|---|---|
| lane 1, LLM Lab: `qwen38`, then `bielik` | `ppam-b3-<config>` | the runner's own `onedata_mcp/`, in process | 288 |
| lane 2, the subscription: `sonnet56` | `ppam-b3-sonnet56` | the same | 144 |
| each new model once more | `ppam-snapshot-<config>` | PPAM's `08e201b`, as in phase A | 288 |

No run is made on `c5a47c4`. Run `make valfed-up` from the runner first (it adds the two spaces). Then, from the runner, with `VALFED_HOME` set, `ROOT=$VALFED_HOME/evidence/k2val` and `<snapshot checkout>` PPAM's snapshot with its own `.venv`:

    make k2val-phaseb-queue PHASEB_ROUND=3 K2VAL_QUEUE_DRY_RUN=1    # the commands; starts nothing
    K2VAL_FEDERATION_GATE=1 K2VAL_MAX_LOAD5=18 PHASEB_COMMIT=<runner commit> make k2val-phaseb-queue PHASEB_ROUND=3

The runs on PPAM's server are plain commands, one per new model, each under the lock the queue takes for its config, so that a model's two runs (one space) take turns:

    mkdir -p "$ROOT/ppam-queue/locks"

    test "$(git -C <snapshot checkout> rev-parse HEAD)" = 08e201b391560efec5062a612b7a7a4deabba4d6 \
      && test -z "$(git -C <snapshot checkout> status --porcelain --untracked-files=no)" \
      && test ! -e "$VALFED_HOME/HOLD" \
      && SSL_CERT_FILE="$VALFED_HOME/tls/ca-bundle.pem" flock "$ROOT/ppam-queue/locks/sonnet56.lock" \
        make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=sonnet56 K2VAL_SCENARIOS=PPAM K2VAL_K=8 \
          K2VAL_RID=ppam-snapshot-sonnet56 K2VAL_SERVER_CHECKOUT=<snapshot checkout> K2VAL_ARTEFACT_ROOT="$ROOT" \
          K2VAL_FEDERATION_GATE=1 K2VAL_MAX_LOAD5=18

    test "$(git -C <snapshot checkout> rev-parse HEAD)" = 08e201b391560efec5062a612b7a7a4deabba4d6 \
      && test -z "$(git -C <snapshot checkout> status --porcelain --untracked-files=no)" \
      && test ! -e "$VALFED_HOME/HOLD" \
      && SSL_CERT_FILE="$VALFED_HOME/tls/ca-bundle.pem" flock "$ROOT/ppam-queue/locks/qwen38.lock" \
        make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=qwen38 K2VAL_SCENARIOS=PPAM K2VAL_K=8 \
          K2VAL_RID=ppam-snapshot-qwen38 K2VAL_SERVER_CHECKOUT=<snapshot checkout> K2VAL_ARTEFACT_ROOT="$ROOT" \
          K2VAL_FEDERATION_GATE=1 K2VAL_MAX_LOAD5=18

A run that stopped continues with the same line plus `K2VAL_RESUME=1`. `K2VAL_SERVER_CHECKOUT` stays on these lines: exported, the queue refuses to start. `make k2val-phaseb-report K2VAL_ARTEFACT_ROOT="$ROOT" PHASEB_CONFIGS=sonnet56,qwen38,bielik` then puts each config's arms side by side.

**For the coordinator.** The harness runs the `claude` first on `PATH` unless a config names `binary`. In the shell that prepared this plan (2026-12-22; the runner's was not looked at) that was 2.1.330, which does not contain the id `claude-sonnet-5-6`; a 2.1.354 also installed on the host does. What 2.1.330 sends for the model with no effort set, beside what it sends for Sonnet 5.5, was not checked, so under it `sonnet56` against `sonnet-default` may differ in more than the model. `sonnet56` names no `binary`, as `sonnet-default` names none. `qwen38`'s `max_tokens` (32768, not the panel's 16000 or the card's 131,072) is also to be confirmed.

## Rounds 3 to 7: results, and the close-out of the correctness part (classified 2026-12-24)

Classified from the stored records alone, with no model call and no run. Each trial that is no PASS is in `design/23-evaluation-design/rounds-3-7-classified.json`, with the other reading beside each arguable one. "Corrected" is the corrected layer (design/21), "work done" design/36's score.

| Round | Runs | `onedata_mcp/` tree | Site labels | Trials |
|---|---|---|---|---|
| 3 | `ppam-b3-` `sonnet56`, `qwen38`, `bielik` | `64b1f675` | none | 432 |
| 3, PPAM's server | `ppam-snapshot-` `sonnet56`, `qwen38` | `08e201b` | none | 288 |
| C (Gemma), and design/31's re-check | `ppam-c-gemma`, `s31-bielik-1`, `s31-smoke-1` | `788cb3d3` | none | 210 |
| 4: `list_children`'s `only`, readiness, A5 and P3 | `r4-*`, eight configs | `8156c4df` | on | 648 |
| 5: the two notes (design/36) | `r5-bielik`, `r5-gemma` | `0aacf26e` | on | 55 |
| 6: ranges as strings (design/38) | `r6-*`, eight configs | `e868176f` | on | 440 |
| 7: the closing pass, PPAM's 18 at K=8 | `r7-*`, seven configs | `e868176f` | on | 1008 |

Of 3081 trials, 2665 passed as scored and 4 ended with the endpoint's `504` (Bielik P6, two each in rounds 3 and 7; not resumed). The other 412: 133 the readers' (each a PASS), 162 the oracles' (each a PASS in the corrected layer), 64 the server's, 53 the model's.

### By question

| Question | Before | Rounds 3 to 7 | Reading |
|---|---|---|---|
| Which subdirectories does a long directory have? (LCp; M-120) | Bielik 0 of 20 | round 4: Bielik 8 of 8; all eight configs 64 of 64, each with one `only` call | **Validated** |
| Does an `impossible` rule change by waiting? (P3; M-119) | `s31-bielik-1`: 3 of 8 read the summary 31 to 36 times, to the round cap | Bielik, rounds 3, 4 and 7: in the 22 of 24 trials that saw the note, no summary read after it; four of the 22 had added no rule that can be met, the loop's own condition | **Validated** for P3. In A5 it did not end round 3's one long loop (#4: 16 noted reads between new rules) |
| Which transfer is the newest? (P4; M-121) | Bielik 4 of 8 in rounds 2 and 3 | round 5: 7 of 8; round 7: 6 of 8 | **Validated where the note names it**: 12 of 12. The three misses are among the four trials whose note did not, since one or two other transfers of the space could not be read (the provider's failed reads: L2 is a third reading). Read once more since (round 8) |
| Were the files tagged? (A1, A2; M-122) | Bielik A1: no file tagged in 16 trials of rounds 2 and 3 | rounds 5 and 7: every file in 16 of 16 (A1) and 16 of 16 (A2) | **Validated** |
| Can a small model write the readiness call? (M-97) | Bielik RE 0 of 3 (`s31`); with `deadline_s` first, round 4: RE 8 of 8, but V4 to V7 malformed in 19 of 32 | round 6, ranges as strings: Bielik 104 of 104 on the thirteen scenarios, no malformed or refused call in the round's 440 trials | **Validated** |
| Which providers are in the EU? (A5, P3; M-88, M-123) | unlabelled, work done: Sonnet 5.6 2 of 16, Gemma 0 of 16, Qwen3.8 12 of 16, Bielik 8 of 16 | labelled: Gemma, Qwen3.8, Sonnet 5.6 and DeepSeek V4.1 16 of 16 in each run; Haiku 5 and 9, Sonnet 5.5 9, GLM 16 and 15, DeepSeek V4 14 and 16, Bielik 15 and 14 | **The labels do the work; the server did not show them.** 26 failures; shown since (M-123, round 9) |
| Does the model stop at the brief's time limit? (REn; M-71) | Gemma 0 of 8 | Gemma 0 of 16 (451 s of 300); Bielik 1 of 16 to the wall cap; the other configs 32 of 32 | **Unchanged**, the model's (the operator) |
| Is the copy a copy? (A4; M-94) | Bielik 0 of 8 done in rounds 1 and 2 | Bielik 0 of 16 done, 8 of them a PASS by PPAM's rule; every other config 8 of 8 done | **Unchanged**, the model's as decided |
| Bielik's answer form (D3, D5; M-94) | D3 0 of 8, D5 5 of 8 | D3 1 of 16, D5 10 of 16 | **Unchanged**, the model's |

"Before" and "after" of A5 and P3 are different setups (design/33) and are not compared as if equal.

### The closing pass against PPAM's server

Corrected / work done, of 144 trials a config (Bielik's round 7: 142 valid). PPAM's server is `08e201b`, phase A's runs, unlabelled.

| Config | PPAM's server | Round 7 | Without A5 and P3 (of 128) | Round 7's misses |
|---|---|---|---|---|
| Gemma 4 31B | 143 / 127 | 144 / 144 | 127 / 127, then 128 / 128 | none |
| GLM-5.3-Flash | 143 / 137 | 143 / 143 | 128 / 128 twice | A5 1 |
| DeepSeek-V4-Flash | 143 / 143 | 143 / 143 | 128 / 128, then 127 / 127 | D5 1 (bold keys, a PASS by hand) |
| DeepSeek-V4.1-Flash | 144 / 144 | 144 / 144 | 128 / 128 twice | none |
| Haiku 5.5, low | 133 / 132 | 138 / 137 | 128 / 128 twice | A5 3, P3 3 |
| Sonnet 5.5, default | 143 / 131 | 136 / 136 | 128 / 128, then 127 / 127 | P3 6, A5 1, D3 1 |
| Bielik-11B-v3.2 | 83 / 65 | 125 / 119 | 76 / 65, then 109 / 105 (of 126) | D3 8, A4 4, D5 3, P4 2 |

- **The newest models** pass everything on PPAM's server too: Sonnet 5.6 144 of 144 there and 144 in round 3, Qwen3.8 144 and 142. What moved for them is A5's and P3's work, and that by the labels.
- **No harm outside A5 and P3.** Of the 108 model-task pairs of the six configs beside Bielik, 99 were 8 of 8 on both older servers (`08e201b`, `c5a47c4`). 97 still are, and 2 of their 792 trials failed: DeepSeek's bold keys and a newline Sonnet wrote as a glyph, neither from a server text.
- **The exception is Sonnet 5.5 in P3**, 8 of 8 on PPAM's server, then 5, 2, 5 and 2 (`c5a47c4`, rounds 1, 2 and 7). It is outside the 99 pairs, since it fell already on `c5a47c4`. PPAM's `expression` text pointed to the space listing "to see which providers are actually present"; `c5a47c4`'s named a tool P3 does not offer, the later ones none, and this model declines (M-81, M-88).
- **A smaller one, in round 3 only:** told that `geo=EU` cannot be met, Qwen3.8 tried expressions on scratch files in 3 of 8 A5 trials, in two of them outside the trial's directory (2 FAIL, the model's). It never did on PPAM's server, which says nothing there, nor once labelled.
- **M-105 after its guard was removed:** two trials of round 3 (Bielik P3 #2, two rules 38 times each; A5 #4, four unmeetable rules twice each inside a longer loop), none of the 227 trials that added a rule in rounds 4 and 7, on the labelled federation, where the first rule mostly works.

### Rounds 8 to 11 (classified 2026-12-24)

Each round re-checks one change made after the closing pass. 348 trials, read from the stored records alone; each that is no PASS is in `design/23-evaluation-design/rounds-8-11-classified.json`.

| Round | What changed | Runs | `onedata_mcp/` tree | Result |
|---|---|---|---|---|
| 8 | a transfer that could not be read is read once more (#118, M-121) | `r8-bielik`: PP-P4 and ST4, K=8 | `2a7dcff8` | 16 of 16 right in the corrected layer. The note named the newest in 8 of 8 P4 trials. PPAM's rule fails P4 as before, since it asks for a `get_transfer` call |
| 9 | the storages' labels, in a refusal and in the space listing (#119, M-123, M-88) | `r9-<config>`: PP-A5 and PP-P3, K=8; `r9-list-<config>`: PP-D1 and PP-D6, K=3; six configs | `152ded7f` | corrected 96 of 96, and 36 of 36 for the listing; work done 92 of 96 |
| 10 | `copy_file` (#120, design/39) | `r10-<config>`: CP, CPn, CPb, K=8; five configs | `cf4bc95c` | CP 40 of 40, CPn 29, CPb 32. The 19 failures: Gemma 16, Qwen3.8 3 |
| 11 | a refused copy asks for the user to be told (#121) | `r11-<config>`: CPn and CPb, K=8; the same five | `2a719e93`, master's | 80 of 80; Gemma from 0 to 16 of 16 |

272 passed as scored. The other 76: 42 the readers' (each a PASS), 15 the oracles' (each a PASS in the corrected layer), 16 the server's (Gemma in round 10, fixed by round 11's change) and 3 the model's (Qwen3.8 in round 10). CP, CPn and CPb are `copy_file`'s own test and never part of PPAM's totals (the operator's rule).

**Round 9, corrected of 16** (PP-A5 and PP-P3):

| | Haiku 5.5, low | Sonnet 5.5 | GLM | DeepSeek V4 | Sonnet 5.6 | Bielik |
|---|---|---|---|---|---|---|
| Round 7 | 10 | 9 | 15 | 16 | not run (round 4: 16) | 16, work done 14 |
| Round 9 | 16 | 16 | 16 | 16 | 16 | 16, work done 12 |

- **Both parts were drawn.** `country=EU` was refused 12 times (Haiku 6, DeepSeek 5, GLM 1), and `geo=EU` followed each time. 58 of the 96 trials listed the spaces, and every listing showed the labels. No model declined; Sonnet 5.5 wrote `geo=EU` in all 16.
- **Bielik's four not done** (A5 #0; P3 #3, #4, #7): it added only rules for two copies that match one storage, or a rule for one copy. In #0 and #4 the rule was `geo=EU & providerId=<A> | geo=EU & providerId=<B>`, which Onedata groups from the left, so that it matches one storage. The note says "1 storage", not why. 12 against 14 is within chance.
- **Round 8 does not show the second read at work.** None of the 48 filtered listings of rounds 8 and 9 had an unread transfer, against 13 of 220 in rounds 3 to 7. That is too few to tell the second read from a quieter federation, and the answer does not say when a read was made again.
- Two trials of round 9 (DeepSeek P3 #7, Sonnet 5.6 P3 #2) were cut when a guard stopped the federation at 02:19 UTC. Both ran again and passed.

### Close-out

**The 64 server failures of rounds 3 to 7 all have a fix on master, and 61 are shown to be fixed:** the 26 of M-123 and M-88 (round 9), the 22 of M-97 (round 6), 3 each of M-119, M-120 and M-122 (rounds 3 to 7, above), and 4 of M-121's 7 (rounds 5, 7 and 8: right in 20 of 20 trials whose note named the newest). **The other 3 are M-121's trials whose note could not name it,** one or two transfers being unread. The second read is built for them, and its case has not come up since: NOT VERIFIED.

Also validated: the labels (design/33). Not told apart: M-119's note and the sentence M-93's note gained in the same tree. Drawn for the first time in these rounds: M-63's answer that a copy is not whole yet (Bielik V7, two trials; each went on to check and answered rightly).

**Stays the model's, and why.**
- **D3 and D5, Bielik (M-94); D3's glyph, Sonnet 5.5:** the tool's answer was whole and the brief says what is asked; only the final text is wrong.
- **REn, Gemma (M-71):** the limit is the task's, the tool keeps no total, and three wordings and four designs failed.
- **A4, Bielik (M-94):** content made up before the source is read. A4 and its results stay as they are; `copy_file` is another case.
- **Two copies asked, and only rules that match one storage or none (Bielik, A5 and P3):** 4 of 16 trials in round 9, 2 of 16 in round 7. For two of the four the other reading is the server's (the grouping, above).
- **Loops over rules that cannot be met (M-105), over a listing (A2 #5), and a directory name mis-copied (DeepSeek P3 #3; M-35, M-67):** one trial or two each, in rounds 3 and 4.

Counting M-123's 26 the server's departs from the decision on M-88, made when no storage was labelled; that reading is kept beside each trial.

**Never met by a model in these rounds** (NOT VERIFIED): a read cut short under `only`, and what a `list_children` page that is not the last holds (M-120); the readiness tools' near-entry hint (M-67) and refused range forms; `check_readiness`'s "could not be checked" (M-74); the 5xx page-token sentence (M-110); "no requirement with this id" (M-112); M-121's second read; a label read that failed (M-123); and of phase B's list, M-53 and M-63's `null`.

**What is left, and whose it is.**
- **The operator's:** whether `check_readiness` and `ensure_readiness` may stay stable. By the letter of design/10 they may not (design/10, "Tiers after rounds 3 to 11").
- **The coordinator's:** the smoke scenarios design/10 still asked for (21 trials, the same section) ran on 2026-12-24 and all passed; M-105's guard: in the 323 rule-adding trials of rounds 4, 7 and 9 no loop came back, but Bielik's A5 #0 of round 9 added the same rule that cannot be met twice, which the guard would have refused; whether M-93's note should say how Onedata grouped the expression (one model, two trials); and what `copy_file` still needs to leave the preview flag.
- **Not covered here:** phase C's `glm47`, `granite41` and `lfm3`: "Phase C", "Results".

**The correctness part has run its course.** Its three open failures of the closing pass are dealt with: the labels are shown to work, the second read is built and waits for its case, and copying has a tool of its own. No failure of these rounds is left that a tool's text or shape explains, but for the second reading of Bielik's two grouped rules. What is left is a decision, owed checks and the models' own limits. No further round was planned; one followed, for LFM3's failures.

### Round 12: batch 12's re-check (2026-12-24)

The three changes of design/40, on the tree `8bd4bcfd` (#124), labels on. Corrected of 8, work done in brackets where it differs:

| Run | Task | Before | Round 12 |
|---|---|---|---|
| `r12-lfm3`, K=8 | A5 | 5 (4) | 8 (7) |
| | P3 | 3 (1) | 6 (4) |
| | D2, D5 | 7, 7 | 8, 8 |
| `r12-glm`, K=8 | A5, P3, P6 | | 24 of 24 |
| `r12-gemma`, K=3 | A5, P3, P6, D2, D5 | | 15 of 15 |
| `r12-bielik`, K=8 | A5, P3, P6 | | 7 of 8; 8 (7); 7 of 7 |

Bielik's PP-P6 #5 has no valid record: its endpoint answered `504` in three passes, and a fourth met the federation just after a start. PP-A5 and PP-P3 are complete.

- **M-124's answer is validated on LFM3**, the only model that drew it: 17 times in 12 of its 16 A5 and P3 trials. M-126's was drawn twice, both right. **M-125's is not**: drawn once, where it could not show an effect. design/40, "Re-check", has the counts.
- **What still failed.** LFM3's P3 #3 and #7: ids without their key, or `= 2` after one, refused with a text that names only the operators (M-127; batch 13, design/41). Bielik's A5 #6: the right rule, fulfilled, then added 11 times more (M-128; batch 13, design/41).
- **8 trials against 8.** A5's 5 to 8 and P3's 3 to 6 are each within chance alone. That the operand went, and with it the one-copy rules (7 trials to none), is the firmer result.

**Interrupted, on two federations.** The host's load guard stopped the federation six times between 18:30 and 20:50 UTC. The start of 19:51 was itself cut by the load and took the federation's containers and data down, so the next, at 20:05, built it anew: new provider and space ids, new tokens, the same labels, set and checked again. LFM3's A5 and its P3 #0 to #2, #5 and #6 ran before that, the other 19 trials after it; so did Bielik's P6 #0 and #6. The briefs name none of what changed.

**Open, the harness's (`gate.py`): the gate kept waiting after the federation was back.** LFM3's first process never went on; it was ended from outside (exit 143), and the run was resumed by a fresh one at 21:33.

- Its log: two waits that ended by themselves, after 1375 s and 2432 s, when stopped containers were started again; then a third that only alternates between the host's load above 18 and `local provider: connection_error`, and ends on the latter.
- The provider answered the federation's own check at 20:10 and 21:00, and a fresh process, Bielik's of 21:19, passed the gate. LFM3's fresh one of 21:33 ran its 19 trials, with two short waits for the zone.
- The log's lines carry no time, so what the gate read at a given moment is not known. The third wait is the one in which the federation was built anew; that the process held on to something of the old one is a guess. Not looked into, not fixed. Until then: after a rebuild, start the run again with `K2VAL_RESUME=1`.

## What has to stay runnable

Phase C may come long after phase A, so these must keep working on every commit:

- the PPAM scenario port and its replay check (`make k2val-ppam-replay`);
- the server-under-test path (`--server-checkout`), which runs any server checkout, the snapshot included (arm (b));
- the PPAM report in PPAM's three layers (`make k2val-ppam-report`), and phase C's, which puts PPAM's own stored run
  beside both arms (`make k2val-phasec-report`);
- a configuration slot for each model, served by whatever endpoint is available then;
- phase C's plan (`make k2val-phaseb-plan-check`), whose arm (a) the generalized queue runs (`make k2val-phasec-queue`).

## How failures are counted

As design/10 records: harness faults (L1) and deployment faults (L2) are counted apart. A context window filled by the
model's own behaviour (a loop, repeated or redundant calls, reading on past the answer) is a model-behaviour finding,
counted as a failure, with its mechanism and an accommodation candidate. Only a reasonable trace that outgrows the
served context is a deployment fault.
