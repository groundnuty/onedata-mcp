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
