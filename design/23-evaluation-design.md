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
