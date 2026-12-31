# Agent findings catalogue: onedata-mcp since PPAM 2026

Compiled 2026-12-14 from `master` at `31d403b` (PR #56). Docs only: no container, model, live test or unit test was run to write it; every number below comes from the source it cites, except counts marked "counted here". Updated 2026-12-15 with the classification of the validation run `rerun2-k8` (design/12 to 14): C-6, C-10 to C-13, C-15, C-19, C-29, C-31, C-32, "Patterns" and "Not yet done"; for M-63, the operator's decision to fix the stop after scheduling and re-run (`sfr3-k8`): C-29 to C-32, C-34, "Patterns" rule 2, "Where the server did not move" and "Not yet done"; and with the readiness tools' gates 3 and 4, run `rd-k8` (design/17 and 18): C-40, C-42 to C-46, C-57, C-72, C-74, the new entries C-95 to C-100, the counts, "Patterns", "Where the server did not move" and "Not yet done". Updated 2026-12-16 with the classification of `sfr3-k8`, `smoke-deferred-1` and `smoke-resolver-1` (design/12 to 16), the scoring rule of 2026-12-15 (design/10) and M-64: C-6, C-10, C-12, C-14, C-15, C-19, C-29 to C-32, C-46, C-51, C-52, C-72, the counts, "Patterns", "Where the server did not move" and "Not yet done". Updated 2026-12-16 with the polish round (branch `feat/polish-round`, not yet run): C-5, C-10, C-14, C-30, C-52, C-72 and "Not yet done". Updated 2026-12-15 again with the fix of C-95 and C-96 (M-57, M-58; design/18, "After `rd-k8`: the fix"), its re-run `rd2-k8` pending: C-95, C-96, the counts, "Patterns" 7, "Where the server did not move" and "Not yet done". Updated 2026-12-16 with the classification of that re-run (design/18): C-40, C-42 to C-46, C-95, C-96, the new entries C-101 to C-103, the counts, "Patterns" 2, 7 and 10, "Where the server did not move", "Not yet done" and the sources index. Updated 2026-12-16 with the polish round's smoke re-run `smoke-polish-1` and the renamed federation's check `smoke-sitenames-1` (design/16): C-5, C-6, C-10, C-11, C-14, C-30, C-33, C-39, C-52, C-72, the new entry C-104, the counts (theme 8 recounted: C-52's Decision has read Fixed since the polish round) and "Not yet done". Updated 2026-12-16 with the last accommodations, M-51 and M-68 (design/16, "Smoke re-run after the last accommodations"), and again after their external review: C-6, C-104, the counts and "Not yet done". Updated 2026-12-16 with the fix of C-101 and C-102 (M-66, M-67; design/18, "After `rd2-k8`: the fix of M-66 and M-67"), `rd3-k8` and `smoke-readiness-1` pending: C-101 to C-103, the counts and "Not yet done". Updated 2026-12-16 with the classification of `smoke-final-1`, the smoke re-run after the last accommodations, with DeepSeek and Gemma beside the smoke pair (design/16): C-6, C-10 to C-12, C-52, C-72, C-104, the new entry C-105, the counts, "Patterns" 5, "Not yet done" and the sources index. Updated 2026-12-16 with the first four runs of the Gemma backfill, `gemma-backfill-qos`, `-sfr`, `-files` and `-stable` (design/19): C-11, C-19, C-51, C-72, the new entry C-106, the counts, "Not yet done" and the sources index. Updated 2026-12-16 with the fix of C-105 and C-106 (M-69, M-70), the final accommodation round, its smoke re-run `smoke-last-1` pending (design/16, "Smoke re-run after the last accommodations (M-69, M-70)"): C-10, C-105, C-106, the counts, "Patterns" 5, the validation runs and "Not yet done"; and again after its external review: C-105. Updated 2026-12-17 with the classification of `ensure_readiness`'s third run `rd3-k8`, `check_readiness`'s smoke run `smoke-readiness-1` and the Gemma backfill's readiness runs (design/17 to 19): C-95 to C-97, C-101, C-102, the new entries C-107 to C-110, the counts, "Not yet done" and the sources index. Updated 2026-12-17 with the classification of `smoke-last-1`, the final accommodation round's smoke re-run (design/16): C-10, C-11, C-51, C-105, C-106, the counts, "Patterns" 5, "Where the server did not move", "Not yet done" and the sources index. Updated 2026-12-17 with the classification of the small-model probes' shakedown and backfill, `newmodels-shake-1` and `newmodels-backfill-*` (design/20): C-19, the new entries C-111 to C-118, the counts, "Not yet done" and the sources index; and, the same day, with the operator's refinement of the context-limit rule (design/10): C-113 and "Not yet done" (merged 2026-12-17 with the records of `rd3-k8` and `smoke-last-1`, C-107 to C-110 among them: the counts recounted with both). Updated 2026-12-17 with the second accommodation batch (design/22, branch `feat/accommodations-batch-2`, not yet run): C-97, C-105 to C-108, C-110, the counts, "Where the server did not move" and "Not yet done"; and with the third (design/22, "Batch 3", not yet run): C-19, C-57, C-112 to C-115, C-117, C-118, the counts and "Not yet done" (both merged on 2026-12-18 with the phase-A records from master: the counts recounted). Updated 2026-12-18 with the classification of the PPAM re-run's small-model runs, `ppam-master-newmodels` and `ppam-snapshot-newmodels` (design/21): C-35, C-113, C-116, C-117, the new entries C-119 to C-123, the counts (recounted from the Decision fields), "Not yet done" and the sources index; and the same day with the operator's decisions on them (M-81 a tool fault, the corrected layer's new fixes, M-86 a candidate): C-35, C-117, C-120 to C-122 and the counts. Merged on 2026-12-18 with the two batches' branch: C-113 and C-117 read as fixed there (batch 3's M-77 and M-81), pending validation; C-107 and C-108 open since `time_limit_s` was withdrawn; the counts recounted from the Decision fields. Updated 2026-12-18 with the classification of phase A's twenty runs, `ppam-master-<config>` and `ppam-snapshot-<config>` for ten configs (design/21, "Results: phase A"): C-4, C-35, C-102, C-113, C-117, C-119 (fixed), C-121 to C-123, the new entries C-124 to C-130, the counts (recounted from the Decision fields), "Not yet done" and the sources index; and again the same day with the operator's decisions and the resume: C-117, C-119, C-124 to C-126, C-130, the counts and "Not yet done". Updated 2026-12-18 with the fourth accommodation batch (design/24, branch `feat/accommodations-batch-4`, not yet run): C-122 and C-125 (fixed, pending validation), C-124 (assessed), the counts (recounted from the Decision fields) and "Not yet done"; and the same day with the coordinator's decisions on it: C-117 (`create_file`'s description), the new entry C-131 and the counts. Updated 2026-12-18 with the fifth accommodation batch (design/25, branch `feat/accommodations-batch-5`, not yet run): C-4 and C-128 (fixed, pending validation), C-33, C-129 and C-130 (assessed), C-117 (`create_file`'s refusal), the new entry C-132 and the counts (recounted from the Decision fields); and the same day after a narrow review of the prefix rule: C-4 (the rule shrunk to Bielik's form). Updated 2026-12-19 with the operator's decision on M-93 (state the fact, batch 5's change 6): C-129 and the counts. Updated 2026-12-19 with the classification of Bielik's panel backfill, `llmlab3-backfill-*` (design/20), and of its phase-A resume (design/21, "Bielik's resume"): C-11, C-25, C-33, C-39, C-50, C-112, C-113, C-128, C-130, the new entries C-133 to C-136, the counts (recounted from the Decision fields), "Not yet done" and the sources index. Updated 2026-12-19 with the first part of phase B's round 1 (design/23, "Round 1: results, first part"; design/22 and design/24, "Results"): the twelve `ppam-b1-<config>` runs, the HPC batch of `rd4-k8` and `transfers-k8`, Inkling's `smoke-batch2-1` and batch 4's four targeted runs: C-19, C-57, C-97, C-105 to C-108, C-110, C-112 to C-115, C-117, C-118 and C-122 to C-125, the new entries C-137 and C-138 (C-132 is batch 5's, C-133 to C-136 the Bielik phase-A classification's), the counts (recounted from the Decision fields; a theme-5 Decision beginning "M-33 Not changed", not counted before, counted as not changed) and "Not yet done". Updated 2026-12-20 with the rest of round 1 (Nanbeige's PPAM run, A3 after #87's resume, every `rd4-k8`, `transfers-k8` and `smoke-batch2-1` batch) and the operator's and the coordinator's decisions on it: C-57, C-97, C-105 to C-108, C-110, C-112, C-113, C-115, C-117, C-118, C-124, C-137, C-138 (fixed), the new entry C-139, the counts (recounted from the Decision fields) and "Not yet done". Updated 2026-12-20 again with the operator's decisions on M-71, M-72 and M-69 (C-107 and C-108 not changed, model capability; C-105 open for Gemma only) and `ensure_readiness`'s gate 4 on `rd4-k8` (design/18): C-105, C-107, C-108, the counts (recounted from the Decision fields), "Where the server did not move" and "Not yet done"; and with `ensure_readiness`'s promotion to stable, after its live test passed at master's readiness code (design/18): C-40, "Where the server did not move" and "Not yet done". Updated 2026-12-20 with the sixth accommodation batch (design/26, branch `feat/accommodations-batch-6`, not yet run): C-33, C-134, C-135, C-137 and C-139 (fixed, pending validation), C-136 (the reader fix made; V3o's oracle assessed, not changed), the counts (recounted from the Decision fields) and "Not yet done". Updated 2026-12-20 with the operator's decision that V3o's oracle requires a read of the file's rules (design/26, section 8): C-136 (Fixed) and the counts (recounted from the Decision fields: theme 11 and "All", one Open entry fewer, one Fixed more). Updated 2026-12-20 with the first part of phase B's round 2, batches 4 to 6 on eleven configs (design/23, and design/24 to design/26, "Round 2: results, first part"; `smoke-batch4-1` and `b5-l1-qwen36` as context): C-4, C-33, C-112, C-113, C-117, C-122, C-124, C-125, C-128, C-129, C-131, C-132, C-134, C-135, C-137, C-139, the new entry C-140, the counts (recounted from the Decision fields: theme 6 and "All", one Open entry more) and "Not yet done". Updated 2026-12-21 with the second part of round 2 (Bielik, the targeted runs, Ministral; design/23, "Round 2: results, second part") and the operator's and the coordinator's decisions on the first: C-4, C-33, C-113, C-125, C-128, C-129, C-132, C-134, C-135, C-140 (fixed in the harness, the corrected layer's tenth fix), the new entry C-141, the counts (recounted from the Decision fields: theme 6 and "All", C-140 from Open to Fixed and C-141 Open) and "Not yet done". Updated 2026-12-21 with the third part of round 2, after the federation's QoS fault was fixed and the runs resumed (design/23, "Round 2: results, third part"): C-33 (the revert test: it did not help, revert recommended), C-134 and C-135 (validated on Bielik) and "Not yet done"; the counts unchanged (recounted from the Decision fields). Updated 2026-12-21 with the seventh accommodation batch (design/27, branch `feat/accommodations-batch-7`, not yet run): C-141 (fixed, pending validation), the new entries C-142 (ST4's fixture and same-second transfers) and C-143 (Onedata finding 28, the pinned QoS traverse slot counter), the counts (recounted from the Decision fields: themes 6, 11, 12 and "All") and "Not yet done"; and the same day with the revert of batch 6's change 3 (the operator's rule, applied on the coordinator's judgement of round 2's third part): C-33 (not changed: reverted, did not help, with costs) and the counts (theme 5 and "All"). Updated 2026-12-21 with the eighth accommodation batch (design/28, branch `feat/accommodations-batch-8`, not yet run): C-144 and C-146 (fixed, pending validation), C-145 (assessed, not built), the counts (recounted from the Decision fields: themes 2, 8 and "All", two Open entries to Fixed) and "Not yet done". Updated 2026-12-21 with the classification of phase B's last runs (batch 7's `b7-bielik-a5` and `b7-smoke-1`, design/27, "Results"; batch 8's four `b8-*` runs, design/28, "Results"; Granite's round-2 run and the last resumes, design/23, "Round 2: results, fourth part" and "Phase B: close-out"; Granite's V7 supplementary run, design/20): C-33, C-113, C-129, C-141 (NOT VERIFIED: not drawn), C-142 (NOT VERIFIED), C-143, C-144 and C-146 (helped in part), the new entries C-147 (theme 6), C-148 (theme 3) and C-149 (theme 11), the counts (recounted from the Decision fields: themes 3, 6, 11 and "All", three Open entries more; C-32 counted as not changed, as the table has counted it since 2026-12-19, the note beside it corrected) and "Not yet done". Updated 2026-12-21 with the classification of Gemma E4B's phase A, its round-2 run and its batch-8 run (design/20, "Results: `gemma-e4b`"; design/21, "Gemma E4B"): C-4, C-113, C-125, C-136, C-52 and C-144 (its PP-P4 #0 corrected: fifteen different transfer ids cut, not one id fifteen times; batch 8 did run, with no draw), the new entries C-150 (theme 1), C-151 and C-153 (theme 9) and C-152 (theme 11), the counts (recounted from the Decision fields after the merge with the close-out: themes 1, 9 and 11 and "All", three Open entries more and one not changed, C-152 decided the model's on 2026-12-22); and on 2026-12-22 with the coordinator's decisions, M-116's settlement from the framework owner's records and the supplementary runs: C-150 to C-153 and "Not yet done" and "Not yet done". Updated 2026-12-22 with the ninth accommodation batch (design/29, branch `feat/accommodations-batch-9`, not yet run): C-147, C-148, C-151 and C-153 (fixed, pending validation), C-149 (fixed in the harness, its six trials re-read), the counts (recounted from the Decision fields: themes 3, 6, 9, 11 and "All", five Open entries to Fixed) and "Not yet done". Updated 2026-12-22 with the classification of batch 9's runs on the mature server (design/29, "Results"): C-147 (helped in part), C-148 (NOT VERIFIED), C-149 (validated by the re-read), C-151 (validated; NOT VERIFIED on `list_files_recursively`), C-153 (validated), C-129, C-135, C-141 and C-143, the new entry C-154 (theme 6), the counts (recounted from the Decision fields: theme 6 and "All", one Open entry more) and "Not yet done"; and the same day with the coordinator's decisions on it (C-154 the tool's, fixed in batch 10; the federation's degraded windows from the project's logs: C-135, C-143). Updated 2026-12-22 with the tenth accommodation batch (design/30, branch `feat/accommodations-batch-10`, not yet run): C-154 (fixed, pending validation), the counts (recounted from the Decision fields: theme 6 and "All", one Open entry to Fixed) and "Not yet done". Updated 2026-12-22 with the order of `ensure_readiness`'s inputs (design/35, branch `fix/nested-input-last`, not yet run): C-133 (reopened by the coordinator; fixed for `ensure_readiness`'s shape, pending validation), the counts (recounted from the Decision fields: theme 7 and "All", one Not changed entry to Fixed) and "Not yet done". Updated 2026-12-23 with two result notes and the PPAM reports' "Work done" score (design/36, branch `feat/notes-and-work-done`, not yet run): the new entries C-157 and C-158 (theme 4), a cross-reference in C-113 and C-128, the counts (recounted from the Decision fields: theme 4 and "All", two entries more, both Fixed) and "Not yet done". Updated 2026-12-23 with date ranges as strings (design/38, branch `feat/readiness-range-strings`, not yet run): C-133 (design/35's order fix was not enough where 13 tools are offered) and "Not yet done"; the counts unchanged. Updated 2026-12-23 with a refusal that lists the storages' labels (design/37, branch `feat/qos-refusal-lists-labels`, pending the operator's decision): the new entry C-159 (theme 6), C-124 (the labels in the space listing, proposed), the counts (recounted from the Decision fields: theme 6 and "All", one Open entry more) and "Not yet done". Updated 2026-12-25 with M-149 (PR #128): the new entry C-185 (theme 4), the counts (recounted from the Decision fields: theme 4 and "All", one entry more, Fixed) and "Not yet done"; and with M-154 (PR #129): the new entry C-190 (theme 6), counted likewise. Updated 2026-12-30 with design/69: the new entries C-265 to C-271 (themes 4, 5, 6, 8 and 10), the counts and "Not yet done".

## Purpose and how to cite

This catalogue lists every problem that agent studies, and the agents in them, met with this MCP server since the PPAM 2026 evaluation, and the decision taken on each: fixed, deliberately not changed, or still open. It also records the decisions that shaped the server as it is on `master` today. It is written as the main input for a journal extension of the PPAM paper. The project's stated aim (design/10, "Aim") is tools that less capable models can use; the catalogue shows where the server moved towards that aim and where it did not.

A synthesis of these entries, by failure mechanism, server pattern and method, is in `research/mcp-design-insights.md`.

Cite an item as "onedata-mcp agent-findings catalogue, C-n", with the commit of this file. Each entry's **Evidence** names where to check it: findings-log entries M-n (`research/empirical-mcp-server-findings.md`), Onedata entries "Onedata n" (`research/empirical-onedata-25.0-findings.md`), design records (`design/NN`, with the section), pull requests and issues of `groundnuty/onedata-mcp` (#n), commits, and run ids as the records name them. A few items rest only on a study's own material, which is not public; their Evidence says "private study notes". The maintainers hold a key to those notes. Cite such items as reported by the study, not as verified in this repository.

### Legend

- **Sources.** "PPAM 2026" is the published evaluation. "Study A", "Study B" and "Study C" are later agent studies (see "The studies"). "Validation" is this project's own tool-maturity work (design/10): gate-1 unit tests, gate-3 live tests, gate-4 panel runs, stable-tool smoke runs and external reviews by frontier models. Trials are named as the records name them: config, scenario, trial index (`Qwen3.6 SR1i #7`). Neither Study B nor Study C filed the items attributed to them: this project found those items in the studies' material (Study B's traces and Study C's harness runs and tool listings, digested here on 2026-11-19), and "Reported by" names the study whose material shows them.
- **Root cause class.** *Tool text*: a description or field text. *Result shape*: what a successful call returns. *Error hint*: what a failed call says. *Missing guard*: an input the tool should have refused or checked. *Missing feature*: something the server could not do. *Onedata behaviour*: the server met an Onedata 25.0 behaviour it did not handle. *Harness*: the benchmark or validation harness, not the server.
- **Decision.** *Fixed*: changed, with the PR; "(PPAM snapshot)" marks a fix that was already in `08e201b`. *Not changed*: deliberately left, with the reason. *Open*: not decided or not done yet. A fixed entry with a remainder says so and appears again under "Not yet done".
- **NOT VERIFIED.** design/10's term for a fix that no model was shown in a validation run; unit and live tests do not clear it.

## Baseline and today

**PPAM 2026** evaluated the server on the snapshot branch `ppam2026/14-tools` (Zenodo commit `08e201b`). The server registered 26 tools. The benchmark offered a curated set of 16, `HEADLINE` in `benchmark/tool_allowlist.py` (the snapshot README still said 15; PR #5 corrected it). Seven more tools formed `ABLATION_EXTRAS` and three harvester tools were excluded, because the federation had no harvester. There was no maturity notion inside the server: "validated" meant "in the 16 that the K=8 sweep ran". The K=8 sweep (run `20260503T002305_k8`) was 7 LLMs × 18 scenarios × 8 trials, 1008 trials, 956 passing after the paper's two cleaning layers (`research/k8-headline-2026-05-03.md`). The paper's LaTeX sources available to this project are pre-results drafts: they describe a 14-tool surface and 3 LLMs (432 trials) with placeholder numbers, so they disagree with the snapshot code and the K=8 record, and the published text was not checked here. This catalogue takes the code and the K=8 record as the baseline.

**Today** (`master` `31d403b`), the server registers 23 tools by default: 18 **stable** and 5 **experimental** (`onedata_mcp/tool_maturity.py`). Nine of them write, and a read-only token hides those nine (`token_policy.WRITE_TOOL_NAMES`, from commit `ba7d686`, 2026-06-30). The tier is model-invisible; an operator can expose only stable tools (`ONEDATA_MCP_MATURITY=stable`) or an explicit list (`ONEDATA_MCP_TOOLS`). Eight more tools exist only behind the preview flag `ONEDATA_MCP_EXPERIMENTAL=1`. A tool becomes stable only through the five gates of design/10. Gate 4 is a K=8 run on a standing six-config panel, against a two-provider Onedata 25.0 federation that the project runs locally (`make valfed-*`, PR #27), with the validation harness `benchmark/k2val`. A stable tool whose wording, error hints or result shape changes must pass a K=3 smoke re-run on two models (design/10, "Staying stable").

| | PPAM snapshot `08e201b` | `master` `31d403b` |
|---|---|---|
| Tools registered | 26 | 23 by default; 31 with the preview flag |
| Validated set | `HEADLINE`, 16 tools (benchmark record) | `STABLE`, 18 tools; it must contain `HEADLINE` (design/10, "Relation to the earlier benchmark") |
| Not validated | 7 ablation extras, 3 harvester tools | 5 experimental: `schedule_file_replication`, `get_file_attributes`, `list_children`, `check_readiness`, `ensure_readiness`; 8 preview tools |
| Maturity notion | none in the server; "in HEADLINE" | stable / experimental, model-invisible; launch-time selection (PR #14) |
| How a tool is validated | the PPAM sweep, 7 LLMs, K=8, live production federation | design/10's five gates; K=8 on a six-config panel (Claude Sonnet medium as control, Claude Haiku low, GLM, Qwen3.6, Qwen3-Coder, DeepSeek); K=3 smoke pair (Qwen3-Coder, Haiku) for changes to stable tools |
| Test federation | a shared live federation | the project's own local two-provider Compose federation (PR #27) |
| Read-only token | no write-tool gating | the 9 write tools hidden (`ba7d686`) |
| Error text | Onedata's message passed through | hints that say how to fix the call, host-free, bounded to 2000 characters (C-14 to C-19) |
| Telemetry | none | opt-in OpenTelemetry spans and metrics (PRs #3, #12, #13) |
| Unit tests | 219 test functions (counted here) | 1650 test functions (counted here); `make check`: 3446 passed, 1 skipped (PRs #55 and #56) |

Server code since the snapshot: `git diff --stat 08e201b origin/master -- onedata_mcp` reports 20 files changed, 5893 insertions and 294 deletions; the largest new file is `api/readiness.py` (2138 lines).

## The studies

| Label | What it did with the server | When | Commit and tools | How established |
|---|---|---|---|---|
| **PPAM 2026** | The published evaluation: 18 hand-authored tasks on a live production federation, K=1 sweeps and one K=8 sweep | 2026-05-02 to 05-03 | `08e201b`; the 16-tool `HEADLINE` | The findings log (M-1 to M-13), the K=8 record |
| **Study A** | An agent study in which agents acted, through this server, on the live multi-provider federation PPAM had used (#16), and the study checked the outcomes against the federation's state. It asked for tracing and metrics, a replication tool, and a panel extension | July 2026 | `master` at `8c4ef71`, then `4e815e2` (comments on #2 and #8) | Issues #2, #8, #10, #11, #16 and #17 were filed by this study's agents; #2 describes the study |
| **Study B** | An agent study in which agents worked with data on a multi-site federation mainly through a Python file-system client. This server was offered beside it with two read-only tools, `get_file_attributes` and `get_file_metadata` | finished by early November 2026 | `0cc17ce`; 2 of the 27 tools then registered | A digest of the study's replication package (private study notes). The study filed no issue here |
| **Study C** | An agent study of data placement and readiness on a multi-site federation. It offered an 11-tool selection of the placement and inspection tools, and the two readiness tools built for it | November 2026 | The 11 tools at `8388f4c`, then `1e6b9cd`; `check_readiness` and `ensure_readiness` frozen at `4791e83` | PR #19 and #20 (pinned commits kept reachable), the freeze record design/09, issue #18, design/17 ("the commit an external agent study pins") |
| **Validation** | Not a study: this project's tool-maturity work (design/10), including the readiness panel run for Study C's tools before their freeze (design/08, design/09) | 2026-11-19 to 11-24; 2026-12-14/15 (`rerun2-k8`, `rd-k8`) | `master`; runs named in the records | The design records design/08 to design/18, the findings log M-14 to M-62 |

Notes on the studies:

- **Study A**'s issue #16 also reports, from that study's own panel, that two models passed a provider's name, or the source provider's id, where a target provider id was required (see C-15). The PPAM sweep it asked for ran in part on 2026-07-06 (P3 and P4 were held because of a federation fault), and its results were never posted (C-80).
- **Study B** used only two tools, both read-only and path-based, so it holds no evidence on placement, QoS, transfers or provider ids. Its traces still showed path and argument errors that changed the server (C-5, C-57).
- **Study C**'s early harness runs available here were scripted, with no model. Before the freeze, the study set the requirements for the readiness tools (C-40), and this project's review of the tool listings recorded in its runs found the defects of C-54. Its own results are not reported here (see "Not yet done").
- **Five commits made outside the PR flow**, `8c9b10c` to `8388f4c` (2026-11-12 to 11-17: the space-name resolver, host-free transport errors, node-name mapping, the `.env` switch), reached `master` through PR #19, and Study C pinned their tip. The public sources do not record which study asked for them; their messages say they target a federation whose node names must stay hidden and tokens without admin privilege. Where this catalogue cites them, the reporter is "source unclear".

## The catalogue

Entries are grouped by theme; within a theme, by the order the problems were met (entries added after the first compilation take the next free number, C-95 on, under their theme). Every findings-log entry M-1 to M-162, M-170 to M-185 and M-190 to M-254 is cited in at least one entry except M-9, which concerns a model-hosting service's API, not this server. Six Onedata entries (3, 8, 9, 10, 12, 13) are deployment notes and are not catalogued.

Counted here, from the Decision fields:

| Theme | Entries | Fixed since PPAM | Fixed in the PPAM snapshot | Not changed | Open |
|---|---|---|---|---|---|
| 1. Resolving names and paths (C-1 to C-7, C-112, C-125, C-145, C-150, C-161, C-180, C-226, C-227, C-247, C-255) | 17 | 12 | 2 | 2 | 1 |
| 2. Ids (C-8 to C-13, C-104, C-105, C-144, C-179, C-181) | 11 | 8 | 0 | 2 | 1 |
| 3. Error hints (C-14 to C-19, C-114, C-118, C-137, C-148, C-169, C-212 to C-215, C-221, C-245, C-246, C-253, C-280, C-281, C-284, C-287) | 23 | 22 | 0 | 0 | 1 |
| 4. Results a model can act on (C-20 to C-28, C-113, C-128, C-130, C-134, C-139, C-157, C-158, C-165, C-175, C-182, C-185, C-195, C-219, C-228, C-230, C-244, C-248, C-249, C-256, C-257, C-263, C-269, C-270, C-275, C-276, C-277, C-279, C-286, C-288) | 38 | 27 | 3 | 4 | 4 |
| 5. Replication and copy completion (C-29 to C-34, C-122, C-166, C-167, C-184, C-196, C-211, C-237, C-260, C-264, C-266, C-268) | 17 | 15 | 0 | 2 | 0 |
| 6. QoS (C-35 to C-39, C-123, C-124, C-129, C-135, C-140, C-141, C-147, C-154, C-155, C-159, C-160, C-163, C-164, C-168, C-172 to C-174, C-186 to C-188, C-190 to C-193, C-206, C-207, C-218, C-233, C-250, C-251, C-254, C-258, C-259, C-267, C-289) | 40 | 30 | 1 | 8 | 1 |
| 7. Readiness (C-40 to C-47, C-95 to C-99, C-101, C-102, C-107, C-108, C-110, C-115, C-133, C-176, C-183, C-282, C-290) | 24 | 21 | 0 | 2 | 1 |
| 8. Listing and paging (C-48 to C-53, C-106, C-131, C-146, C-156, C-162, C-170, C-189, C-194, C-235, C-242, C-243, C-252, C-262, C-271, C-272, C-283) | 22 | 20 | 0 | 2 | 0 |
| 9. Tool descriptions and surface (C-54 to C-64, C-117, C-151, C-153, C-171, C-178, C-198, C-216, C-217, C-220, C-236, C-238, C-229, C-232, C-234, C-239 to C-241, C-261) | 29 | 18 | 1 | 8 | 2 |
| 10. Observability, security and operation (C-65 to C-70, C-177, C-197, C-208 to C-210, C-231, C-265, C-274, C-278, C-285) | 16 | 14 | 1 | 1 | 0 |
| 11. Harness and scoring (C-71 to C-81, C-100, C-103, C-109, C-111, C-116, C-119 to C-121, C-126, C-127, C-132, C-136, C-138, C-142, C-149, C-152) | 27 | 22 | 1 | 3 | 1 |
| 12. Onedata 25.0 behaviours that clients must handle (C-82 to C-94, C-143, C-273) | 15 | 5 | 6 | 4 | 0 |
| **All** | **279** | **214** | **15** | **38** | **12** |

An entry is counted by the first word of its Decision; "Fixed in the PPAM snapshot" counts the Decisions marked "(PPAM snapshot)", and "Reverted" (C-33, batch 7) counts as not changed, the server's text being as it was before the change. C-32 is counted as not changed, by the first words of its Decision ("M-33 Not changed", as since 2026-12-19): it splits into M-33 (not changed) and M-49, fixed by M-63 and verified in `sfr3-k8`. Eight Fixed entries carry a remainder or an accepted residual: C-2, C-8, C-10, C-14, C-46 and C-133 have remainders, listed again under "Not yet done"; C-17 and C-45 have accepted residuals. Fixes that no model has yet been shown are marked NOT VERIFIED in their entries.

### 1. Resolving names and paths

#### C-1. A space name passed where a space id was required
- **Problem:** tools taking `space_id` passed the value to `GET /spaces/<value>`. Models passed the space's name from the brief, and Onedata answered 403, which reads as a permission failure.
- **Reported by:** PPAM 2026, K=1 sweep `20260502T112609`, scenario D4, 2026-05-02.
- **Root cause class:** missing guard (no name resolution); Onedata behaviour (403 for an unknown id).
- **Decision:** Fixed (PPAM snapshot).
- **Change:** `resolve_space_id_or_name` in `onedata_mcp/api/spaces.py`, used by `list_space_providers` and `list_space_transfers`; the parameter reads "space name or id".
- **Evidence:** M-3. Before: 4 of 5 models passed the name and failed D4; only Qwen3.6 recovered, by listing spaces first.
- **Effect for agents:** a space can be named as the brief names it.

#### C-2. Space names did not resolve with an ordinary user's token
- **Problem:** the resolver read space ids from Onezone's admin listing, which needs the `oz_spaces_list` privilege. With a regular user's token every space name failed with 403, `list_user_spaces` failed, and `get_file_distribution` silently lost `providerName`. The readiness tools met the same wall before their freeze: names resolved through Onezone failed with tokens valid only at the provider.
- **Reported by:** source unclear (commit `8c9b10c`, 2026-11-12, made outside the PR flow); the readiness case by the live checks before the freeze (Validation, 2026-11-19).
- **Root cause class:** Onedata behaviour (an admin-only listing used for a user operation).
- **Decision:** Fixed; one remainder Open.
- **Change:** ids from Oneprovider's own `GET /spaces` (`8c9b10c`, merged by PR #19); readiness datasets resolved from the provider's list (`de2db24`, PR #20). Remainder: `list_user_spaces` still reads each space's details from Onezone's `GET /spaces/{id}`, so the older name-taking tools fail with provider-bound tokens (#18, last bullet; `onedata_mcp/api/spaces.py::list_user_spaces`).
- **Evidence:** commit `8c9b10c` message; design/09 "Live checks"; #18.
- **Effect for agents:** space names resolve for ordinary users; a token valid at one provider only still breaks the older name-taking tools.

#### C-3. Results gave paths relative to a space or to the listed directory
- **Problem:** `query_by_metadata` returned `a6/batch01/f1.txt` without the `/<space>/` prefix, and `list_files_recursively` returned names relative to the listed parent, while every other tool uses absolute paths. Claude added the prefix itself; the open-weight models used the paths as given, failed path comparisons, and in one trace wrote metadata through the wrong paths.
- **Reported by:** PPAM 2026, run `20260502T112609` (A6, all five models; A2), 2026-05-02.
- **Root cause class:** result shape (Onedata's relative paths passed through).
- **Decision:** Fixed (PPAM snapshot).
- **Change:** both tools rewrite each path to `/<space>/…` when called with a path (`onedata_mcp/api/metadata.py`, `onedata_mcp/modules/files.py`).
- **Evidence:** M-1, M-6.
- **Effect for agents:** a path from one tool can be passed to the next unchanged.

#### C-4. A filter prefix in the absolute form matched nothing, silently
- **Problem:** `list_files_recursively`'s `prefix` matches Onedata's relative names. A model passed `/space/d2/datasets/alpha` and got `{"files": []}` with no error, so it could not tell a wrong prefix from an empty result.
- **Reported by:** PPAM 2026, run `20260502T145805` (DeepSeek-V3, D2).
- **Root cause class:** tool text (the field did not say which path form).
- **Decision:** Fixed (batch 5, design/25); validated in round 2 (Bielik's D2 8 of 8, 2026-12-21). Before it: fixed by description in the PPAM snapshot, server-side stripping not done.
- **Round 2, second part (2026-12-21):** Bielik's D2 8 of 8, one call each with `read_as`; the smoke set's LCo 12 of 12.
- **Round 2 (phase B, design/23, 2026-12-20, first part):** pending: Bielik's D2 is in `ppam-b2-bielik`, running (`b5-ppam-bielik` and `smoke-batch5-1` folded into round 2). No other family passed a repeating prefix in round 2 (Inkling did once in round 1, D2 #2, and recovered); D2 passed every valid trial.
- **Change:** the field said the prefix must be relative and that absolute paths silently return zero matches (`onedata_mcp/modules/files.py`), citing an internal document (C-55). Batch 5 (design/25, section 1): the prefix is first sent as given; when a first page (no token) is a whole, readable, empty listing and the prefix is exactly the directory's own last parts, two or more, closed by a `/`, without a leading `/` and with nothing after them, and no `start_after` is given, it is read as no prefix and the answer says so (`read_as`: "The prefix starts with the directory's own path, or its last parts, and matches no file under the directory, so it was read without them."). Every other form is literal: the first, wider form misread ordinary prefixes in a narrow external review and was shrunk to Bielik's case. Later pages decide the reading again by one listing of one entry of the literal prefix, with nothing remembered between calls; a whole `.` or `..` part is refused before any request; empty parts are dropped; a directory given by id keeps the literal reading. The field loses the silent-zero sentence and the document's name: FILE_TOOLS and PPAM's D2, D3, A1, A2, P2 and P6 rehashed.
- **Round 2, Gemma E4B (classified 2026-12-21):** `ppam-b2-gemma-e4b` D2 #4, the directory's absolute path as the prefix, an empty listing with the files-only note, and "no files": the remainder, one trial.
- **Evidence:** M-12. In phase A of the PPAM re-run (design/21, 2026-12-18) Bielik-11B-v3.2 gave a relative prefix that repeats the directory's own tail (`d2/datasets/`) in all 16 of its PP-D2 trials, got the silent empty listing, and answered that there were no files: the candidate this entry left (say when the prefix filtered out every entry) is M-12's.
- **Effect for agents:** a model that reads the field passes the right form; one that gives the directory's own last parts as the prefix, as Bielik did, gets the directory's files and is told how the prefix was read (NOT VERIFIED until a run draws it). A prefix that names nothing in either reading is still answered by an empty listing.

#### C-5. A path without its leading slash ended agents' use of the tools
- **Problem:** a path without the leading `/` made the file tools ask the MCP client for its roots. A client without roots answered "List roots not supported", which the tool passed on and which says nothing about the path. In Study B's traces this error usually ended the agent's use of the tools, and the study's own prompt gave a location without the slash. On the validation panel's API legs, which have no MCP session, the same input raised `RuntimeError: session is not available`.
- **Reported by:** Study B's traces (found by this project, digest of 2026-11-19; private study notes); the no-session case by Validation (external review of the file tools, finding 7, 2026-11-20).
- **Root cause class:** error hint.
- **Decision:** Fixed.
- **Change:** "Paths must start with '/': use /<space_name>/<path_to_file> (got '…')." (`1e6b9cd`, PR #19); the same hint with no session in `get_file_attributes`, `list_children` and `create_directory` (`40bd036`, PR #35); `schedule_file_replication` refuses a relative path with it before any request (PR #35). Since the polish round (2026-12-15) `create_directory` gives it in the directory form, `/<space_name>/<path_to_directory>`, to a client without roots too, and, a write tool, refuses before any request a relative value that may be, or contain, a file id, saying to give such a name by its absolute path (fail safe, after the round's external review; design/15).
- **Evidence:** commit `1e6b9cd` message ("In agent traces this error usually ended the agent's use of the tools"); design/12, 13, 14 and 15, gate 1; private study notes (counts). `smoke-polish-1` (2026-12-16): all 21 `create_directory` calls passed an absolute path, so neither of the polish round's texts was drawn (NOT VERIFIED; design/15 and 16).
- **Effect for agents:** the error now names the form that works.

#### C-6. "Path not found" gave no hint
- **Problem:** Study B's agents passed paths with a mount prefix in front of the space, without the space name, or with a typo in a long space name. Each drew a bare `Path "…" not found`, and most agents did not call the tools again after an error.
- **Reported by:** Study B's traces (found by this project, digest of 2026-11-19; private study notes).
- **Root cause class:** error hint.
- **Decision:** Open: the case of an id put under its directory is fixed (M-51), its hint read rightly in `smoke-final-1` and NOT VERIFIED for every tool but `get_file_attributes`; the other wrong paths still get the bare answer.
- **Change:** none for the not-found answer itself, which the promoted tools' gate-1 tables mark "Unchanged". Nearby cases are covered: `schedule_file_replication` refuses a path that does not name a space first (PR #35), and `create_directory` lists the spaces the token sees when the space is missing (PR #35). No tool recognises a mount prefix. Since 2026-12-16 (M-51), when the shared resolver's lookup reports a path not found and its last part has a file id's shape, the answer says so: "Path "…" not found. Its last part, '<id>', is a file id, not a name: … Pass the id by itself in place of the path, or give the real path"; a caller that takes a path only is not told to pass the id. A real entry named like an id resolves as before: a first form, refusing such paths before the lookup, was replaced after an external review (it blocked such entries and broke create_directory's diagnostics on them).
- **Evidence:** design/13 gate 1 ("A path that names nothing … Unchanged"); design/12 and 15, gate 1; private study notes. The same answer in validation: Qwen3-Coder put FAi's file ids under their directory as paths, drew `Path "…" not found` four times in each of two trials, and answered that the files could not be reached (M-51; design/13, `rerun2-k8`); again in `smoke-deferred-1` (FAi #1, "none"), once, recovered, in `smoke-resolver-1`, and in 2 of 3 FAi trials of `smoke-polish-1`, both FAIL (design/16). Replayed over the evidence store, 75 recorded failed calls would get the hint; no call that succeeded is affected (M-51). `smoke-final-1` (design/16): drawn in 4 calls of one trial (Qwen3-Coder FAi #1) and read rightly ("I need to pass the file IDs directly instead of trying to use them as paths"); its next call passed an id alone, but the broken one, which the id refusal stopped, and the trial failed there (C-105). No other trial built such a path.
- **Effect for agents:** an agent that puts an id under its directory is told to pass the id alone; other wrong paths still get no pointer from most tools.

#### C-7. A creation made a directory or file at a path that was not asked for
- **Problem:** `create_directory("/s/a/../b")` went out as is, the HTTP client resolved it, and `/s/b` was created. A relative path from a client with an empty roots list had its first component read as a space and could create `/reports/2020`. `create_file` with parents and the `move_file` destination collapsed `..` too; a destination like `/a/../../b` reached another space.
- **Reported by:** Validation (gate 1 of `create_directory`; external review of the file tools, finding 7; the PR for #44).
- **Root cause class:** missing guard.
- **Decision:** Fixed.
- **Change:** empty, `.` and `..` components refused before any request, and a creation path must be absolute and start with a space name (PR #35); multi-segment relative paths in `create_file` and `move_file` refuse `.` and `..` (PR #50).
- **Evidence:** M-15; design/15 gate 1; PR #50.
- **Effect for agents:** a tool answers success only for the path that was asked for.

#### C-112. A directory or a path passed where a space is asked
- **Problem:** `list_space_providers` and `list_space_transfers` take a space's id or name. Nanbeige passed a directory's name (33 calls) or a path (31), 67 refused calls in 66 of its 379 trials; Inkling 10 (6 paths). The refusal lists every space's name but not where the space is in a path; one model then listed the providers of all twelve.
- **Reported by:** Validation (the small-model probes' backfill, 2026-12-17).
- **Root cause class:** missing feature (a path inside the space not read); error hint.
- **Decision:** Fixed (batch 3, design/22); validated in round 1 (2026-12-20), Nanbeige, Inkling and Bielik included. Before it: two families (Nanbeige, Thinking Machines): tool-attributable on the plain reading, though no trial failed at it (in the five non-pass trials that drew it a right call followed, and each failed later by another mechanism).
- **Round 1 (phase B, design/23, 2026-12-19, first part):** drawn in 14 trials (Bielik PP-P3 8, Inkling 6), each followed by a right call; no failure attributable (M-76).
- **Round 1, second part (2026-12-20):** 56 trials drew the reading or the refusal (Nanbeige 30, Bielik 19, Inkling 6, Haiku 1), each followed by a call with the space; Bielik's ST7, which failed at the refusal on the pinned server, passed 8 of 8 (M-76).
- **Round 2 (phase B, design/23, 2026-12-20, first part):** not drawn in round 2's PPAM runs (round 1: 3 calls in PP-P1); the panel scenarios that drew it are not in round 2.
- **Change:** made (batch 3): a path given as `space_id` whose first part names a space is read as that space, and the answer says so (`read_as`); anything else is refused with where a space is in a path and the first part tried; a bare directory name is not searched for (`33e83e8`). No surface change. Owed: `smoke-batch2-1` (ST4, SR1n and others draw it) and `transfers-k8` (ST7 at K=8).
- **Evidence:** M-76; design/20, "Accommodation candidates" 2. On the pinned server without the fix, `llmlab3-backfill-stable` (design/20, "Results: the `bielik` backfill"): Bielik-11B-v3.2, a third family, passed the brief's directory path as the space in all 8 ST7 trials and stopped at the refusal in 7, the first trials failed at it, counted L3a; batch 3's reading would have taken each such path as the space.
- **Effect for agents:** a path given where a space is asked works, and says how it was read; a directory name gets a refusal that says where the space is.

#### C-180. `space_id` takes a path, and its description does not say so
- **Problem:** "Space id OR human-readable name": Ministral gave a directory's name (ST7, 3 trials), and Gemma E4B asked the user for the space of a path it had (ST4 and ST7, 4). A path has been read since C-112.
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** *Tool description*.
- **Decision:** Fixed (batch 17, design/45). Verified in the final measurement (2026-12-25, design/48): ST7 on Ministral 4 of 4 (5 of 8 before), ST4 on Gemma E4B 4 of 4 (2 of 8 before).
- **Change:** "The space: its name (the first part of a path /<space_name>/…), its id, or a path in it"; `list_space_transfers` does without it when `file` is a path. Moves K1, K2, RC_TOOLS, RE_TOOLS and ST7_TOOLS, and PPAM's D1, P1, P3 and P4.
- **Evidence:** M-144; M-76; design/45.
- **Effect for agents:** on first messages for ST7: Ministral gives the wrong space in none of 8, from 3; Gemma E4B the right one in 8, from 6.

#### C-125. `query_by_metadata`: a path that already starts with the space is joined to it again
- **Problem:** the tool takes `space` and a `path` "under the space", and gives its matches as absolute paths. Given the brief's path `/omcp-bielik/<dir>/a6/` with the space, it answered `Path "/omcp-bielik/omcp-bielik/<dir>/a6/" not found`. Bielik-11B-v3.2 repeated that identical call to the round cap in all 16 of its PP-A6 trials (phase A); Qwen3.6 and DeepSeek-V4.1 made the same first call once each and recovered; in PPAM's run GLM-4.7 (4 trials) and DeepSeek-V4-pro (1) recovered and Devstral (2) did not.
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18); PPAM 2026, run `20260503T002305_k8`, A6.
- **Root cause class:** tool text; missing guard (the input form differs from the output form).
- **Decision:** Fixed (batch 4, design/24); validated in round 1's targeted run (Bielik PP-A6 8 of 8, 2026-12-19) and in `smoke-batch4-1` (Bielik 3 of 3); in round 2 validated on Bielik (A6 8 of 8, 2026-12-21) and read rightly by two more families. Before it: open, a candidate for the next batch (L3a, the operator's decision, 2026-12-18: five families made the call, two failed by it); Bielik's 16 A6 trials stay failures in phase A.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** Bielik PP-A6 8 of 8 on batch 4's server, one call each with `read_as`; 0 of 8 on round 1's server without batch 4 (M-89).
- **Round 2, second part (2026-12-21):** Bielik's A6 8 of 8, one call each with `read_as` (phase A and round 1: 0 of 8).
- **Round 2 (phase B, design/23, 2026-12-20, first part):** `smoke-batch4-1` A6 12 of 12, Bielik 3 of 3. In round 2's PPAM runs Qwen4 (2 trials) and Inkling (3) drew the reading, each answered in one call; round 1's server had answered two of Qwen4's A6 first calls not-found. Every valid A6 trial passed. Bielik's round-2 A6 pending.
- **Change:** made (batch 4): the path is first read under the space, as before; when that names nothing (a structured not-found of its lookup) and its first part is the space, it is read as the space's own absolute path, and the answer says so (`read_as`: "The path starts with the space's name and names nothing under the space, so it was read as an absolute path.", naming no path, since PPAM's A6 reader would take an echoed directory path as an answer path). A directory named like the space keeps the literal reading; another space's name and other lookup failures are not read again; after the external review a `space` that names nothing and `.` or `..` parts are refused before any request, and empty parts dropped. The join under the space gains its missing `/` (`41` under `omcp-deepseek` had been `/omcp-deepseek41`, another space). No surface change. The other tools that take a path relative to a space were checked: the readiness tools read the form already (C-97), the space resolvers read a path as its first part (C-112); `list_files_recursively`'s `prefix`, relative to the directory, has the same shape one level down (M-12), not changed.
- **Phase A, Gemma E4B (classified 2026-12-21):** on the pinned servers, without batch 4, A6 1 of 8 on each server; the 14 failures made the call and stopped at the doubled path: L3a by the earlier decision, a third family failed by it.
- **Round 2, Gemma E4B (classified 2026-12-21):** A6 8 of 8 with `read_as`: validated on the third family failed by the call.
- **Evidence:** M-89; design/21, "Results: phase A"; design/24, section 1.
- **Effect for agents:** a path given as the brief gives it, with the space, is searched, and the answer says how it was read; NOT VERIFIED until a model draws it.

#### C-145. A file named beside its directory, put under the space root
- **Problem:** ST3 names a directory and three file names beside it. Ministral-3-8B asked `get_file_qos_summary` for `/omcp-ministral/log_20200113.dat` and the two others, the names under the space root, in 6 of 8 trials (18 calls), drew three true `Path "…" not found`, and answered that none of the files exists. No other config built such a path in the store.
- **Reported by:** Validation (phase A of the HPC four, `hpc4-backfill-stable-ministral`, classified 2026-12-21).
- **Root cause class:** model capability (the path is the model's), with an error-hint candidate.
- **Decision:** Fixed (batch 17, design/45). Verified in the final measurement (2026-12-25, design/48): drawn in three trials of Ministral, all passed; ST3 4 of 4, from 2 of 8. Before: Open, later, after C-144's (one family; the coordinator, 2026-12-21). Candidate: M-67's near entry from the shared path resolution of every path-taking tool, naming the deepest existing ancestor and its nearest entry; a K=3 smoke of ST3 and V1. Assessed in batch 8, not built: the shared resolution computes no nearest entry (one lookup, no ancestor walked, no parent listed), the condition the coordinator set; and Ministral's names are whole, one level too high, which a nearest name would not catch (design/28, section 5).
- **Change:** after the not-found of a path with two parts: "Only what is directly in "/<space>" was looked at. If your task names a directory, give the path in it: "/<space>/<directory>/<name>"." It names nothing that exists. No surface change.
- **Evidence:** design/45; M-109; design/20, "The HPC four: results"; design/28, section 5.
- **Effect for agents:** on next messages: Ministral takes the right path in 18 of 18 from 0 of 18, Granite 4.2 in 7 of 8 from 2 of 8, Gemma E4B in none.

#### C-150. The turn handed back to the user: a value a tool gives, or the next call, asked for instead of made
- **Problem:** Gemma-4-E4B-it ended 50 phase-A trials with a question to the user and no call at all: a provider's id in 40 (SR1, SR1i, SR1n, REo, ST1), though `list_space_providers` was offered and the descriptions say the target is given by its id; a deadline in 6 (V6, V7); the space, the site or the rule's id in 3; leave to go on in 1. In 17 more it did so after a refusal or result that named the value or the call: the name refusal's id put to the user to confirm (6), a retry announced after `attributes` was refused (3), the supported metadata types or the providers named by a refusal (5), master's note on an empty transfer listing (3). Every one failed. Gemma 4 31B, on the same texts at earlier commits, listed the providers and copied (REo 8 of 8; SR1, SR1i, SR1n 24 of 24).
- **Reported by:** Validation (phase A of the HPC four, Gemma E4B, classified 2026-12-21).
- **Root cause class:** model capability, with a missing-feature candidate.
- **Decision:** Fixed for a provider's id (batch 14, design/42), by the operator's principle of making the server more correct for the least capable models; NOT VERIFIED: the re-check has not run. Open for the other asks: a deadline, a rule's id, the next call after a note. Before: Open: model capability (L3b), one family (the coordinator, 2026-12-22). Candidate, recorded and not proposed: a provider's name accepted where its id is asked when it names exactly one provider of the file's space (the server already resolves it to refuse it), reversing the refusal-by-design of C-15 and C-36; measurable on its family only while the model is served.
- **Change:** `schedule_file_replication` takes the exact name of one provider that supports the file's space, and answers which id it stands for (`read_as`). The input's text and the description say so: K1, K2 and RC_TOOLS hash anew.
- **Evidence:** M-114; design/42; design/20, "Results: `gemma-e4b`"; design/21, "Gemma E4B".
- **Effect for agents:** on first messages only: Gemma 31B and Qwen3.6 call the tool at once with the name in 10 of 10, where they listed the providers first. Gemma E4B was not served.

#### C-161. A miscopied directory name, "not found", and the same name again
- **Problem:** models drop, double or swap a letter of a long directory name, get `Path "..." not found`, and repeat it or blame permissions: in the `ppam-*` and `r3` to `r11` runs 20 trials of seven models, 11 of them FAIL or NO_RESULT.
- **Reported by:** Validation (`ppam-c-lfm3` and the stored runs, read 2026-12-24).
- **Root cause class:** *Error hint* (the fact without what is there); the slip is the model's. C-102 is the readiness tools' form.
- **Decision:** Fixed (design/40); NOT VERIFIED: drawn once in the re-check, where it could not show an effect. Numbered after C-160: renumber on merge.
- **Change:** after a not-found, at most two lookups and one listing: when exactly one directory is a slip away from a directory on the path's way, the answer names it. Only in the tools that read (the coordinator's decision, 2026-12-24: a hint must not move a write into another directory; the operator may widen it), and never for the path's last part.
- **Evidence:** M-125; design/40.
- **Effect for agents:** on next messages only, the right name in 23 of 24 (LFM3, 9 before) and 23 of 24 (Bielik, DeepSeek, GLM-5.3, 12 before). A similar file named in place of an absent one was read, or given a rule, by LFM3 and GLM-5.3, which is why the last part gets no hint; for an absent directory with a similar one beside it the same is left, for reads only (design/40). NOT VERIFIED.

#### C-226. `query_by_metadata`: a whole path in both inputs
- **Problem:** given the user's path as `space` and as `path`, the tool joined the two and answered that the joined path was not found: 5 trials of Bielik with all 23 tools on offer, two of them 40 times running (PP-A2 #2, PP-P2 #1), and one of Nanbeige before.
- **Reported by:** Validation (the runs with all tools, 2026-12-26).
- **Root cause class:** missing guard (a form the tool could read, as C-125).
- **Decision:** Fixed (design/62); NOT VERIFIED.
- **Change:** `path` is read as a whole path also where the space is given as one, after the joined path is not found, and the answer says which was searched. No surface change.
- **Evidence:** M-190; M-89, C-125; design/62.
- **Effect for agents:** none shown yet; the stored calls, made again on a fake federation, find the files.

#### C-227. `list_space_transfers`: a file's path as the space
- **Problem:** read as its space, it drew "No transfer in this space is ongoing now", and Bielik reported that the file has no transfers, in 3 of 4 trials of PP-P4 with all 23 tools on offer. The file had two, both ended.
- **Reported by:** Validation (the runs with all tools, 2026-12-26).
- **Root cause class:** *Result shape*: the reading of C-112 dropped what the caller asked about.
- **Decision:** Fixed (design/62); NOT VERIFIED.
- **Change:** a path that names a regular file is read as the input `file`, and the answer says so; a directory is read as its space, as before. No surface change.
- **Evidence:** M-193; M-76, M-77, C-112, C-113; design/62.
- **Effect for agents:** none shown yet.

#### C-247. "Not found" for a path that the model put together ends the task
- **Problem:** a small model asks for a name of the user's under a directory of the user's, reads `Path "…" not found` and reports that the file does not exist. It lies in a subdirectory.
- **Reported by:** Validation (stored runs of 2026-12-26 and probes).
- **Root cause class:** *Model capability* and the refusal: it is true, and says nothing of the subdirectories.
- **Decision:** Not changed. Six texts were tried on one model. Those that sent it on also had it change a file that the user had not named; the others changed nothing.
- **Evidence:** M-207; M-109; design/66.
- **Effect for agents:** a path that the user gave and one that the model made up look alike to the server.

#### C-255. The same path, "not found", 40 times running
- **Problem:** Bielik does not doubt a path that it has put together, and makes the call until its rounds are used up.
- **Reported by:** Validation (Bielik's runs with all tools and probes, 2026-12-27).
- **Root cause class:** *Model capability*.
- **Decision:** Not changed. To show the listing of the nearest directory from the third refusal on was tried and rejected (design/67): it ended the loop, and Bielik changed another file than the one the user had named, 4 of 4.
- **Evidence:** M-219; M-207, M-196.
- **Effect for agents:** none.

### 2. Ids

#### C-8. Ids put into URL paths unencoded acted on another object
- **Problem:** tools put ids into request paths as given. A `?` or `#` cut the path short, a `/` turned the call into another endpoint, and `..` reached the API root. `remove_qos_requirement` removed the requirement named by the part of the id before the `?`; `get_file_attributes` returned another file's attributes; `delete_file` could delete the wrong file.
- **Reported by:** Validation (gate-1 unit tests, 2026-11-20; design/12 "Found, not fixed" for the stable tools; #44).
- **Root cause class:** missing guard.
- **Decision:** Fixed; a clean-up remainder Open (#44).
- **Change:** percent-encoding, and a refusal of empty, `.`, `..` and `/` before any request: PR #30 (`remove_qos_requirement`), #31 (`get_qos_requirement`), #35 (the file tools), #50 (every other tool, through one helper, `id_segment` in `onedata_mcp/utils.py`, with the tools-manifest hash unchanged); the readiness tools use it since PR #53. #44 stays open for three per-tool guards that keep their own hints (comment on #44).
- **Evidence:** M-14; design/11 gate 1; design/13 and 14, gate 1; PR #50 (344 new path-safety cases); #44.
- **Effect for agents:** a call acts on the object whose id was given, or fails before anything is sent.

#### C-9. A QoS requirement id given in the wrong form
- **Problem:** `remove_qos_requirement` and `get_qos_requirement` sent on a path, a file id, a QoS expression or an id with whitespace as the requirement id. Surrounding whitespace named another id, and the errors carried only Onedata's message.
- **Reported by:** Validation (gate 1 and external reviews of `remove_qos_requirement`, 2026-11-20 and 11-21).
- **Root cause class:** missing guard; error hint.
- **Decision:** Fixed; the new hint is NOT VERIFIED.
- **Change:** whitespace stripped; a path, `=`, control characters and backslashes refused before any request, with a hint saying where the ids are ("the keys of `requirements` in its QoS summary"), naming no tool (PR #30, #31, #35).
- **Evidence:** design/11 gate 1 and "`get_qos_requirement`: a stable tool changed on this branch"; Onedata 26. No model was shown the hint in either stable-tool smoke run (design/16).
- **Effect for agents:** a wrong kind of id is refused with directions instead of acting on something else.

#### C-10. Mis-copied file ids drew hints that named a false cause
- **Problem:** the panel's briefs give 180-hex-digit file ids, and models dropped or changed characters in 35 calls (Qwen3.6, GLM, Haiku). Onedata 25.0 answers such an id with 403, `spaceNotSupportedBy`, `badValueIdentifier` or a posix 400, and the tools turned the first two into "the token has no access to it. Calling again will not help." and "This provider does not support the space …": both false for a mis-copy. A review of the first guard then found a same-length splice of two ids that passed it and that 25.0 resolved to another file, so `schedule_file_replication` could copy the wrong file.
- **Reported by:** Validation (gate-4 runs `files-k8-*` and `sfr-k8-*`, 2026-11-22; external review of PR #46, 2026-11-24).
- **Root cause class:** missing guard; error hint.
- **Decision:** Fixed; the refusal verified, and its reworded words (M-52, PR #60) seen working; reworded again in the polish round (design/12, decision 9), then drawn once and not followed in `smoke-polish-1`; in `smoke-final-1` followed by Haiku and read as a fault in the brief's id by Qwen3-Coder (C-105: fixed in PR #70 by stating the copy's length, which `smoke-last-1` drew once and Gemma read as a fault in the given id; open); the reworded `403` and `spaceNotSupportedBy` hints NOT VERIFIED.
- **Change:** an id that Onedata's encoder could not have written is refused before any request in `get_file_attributes`, `list_children` and `schedule_file_replication`: "'…' is not a complete file id; copy it exactly from the earlier answer, or give the path" (PR #46). The check follows ctool's `build_objectid/2`, CRC-16 included, and the 403 and `spaceNotSupportedBy` hints lead with the refusal and add the copy as a condition (PR #55). The polish round (2026-12-15) dropped "as given" from the refusal, read as "the id I was given", and replaced "copy the id exactly from the earlier answer" with "exactly as it was given to you or as an earlier answer showed it", since an id may come from the request (design/12, decision 9; M-52).
- **Evidence:** M-28; design/13 "Open: the hints on a mis-copied id" and "Review of the id guard"; design/12 gate 1. `rerun-k8`: 32 calls refused in 9 trials, and a later call succeeded in 7 of those trials. All 534 distinct ids 25.0 returned in 13 recorded runs pass the final check. `rerun2-k8` (design/12 to 14): 21 calls in 8 trials passed an id that was not the brief's, and all were refused before any request; three were full-length copies with one changed digit, which only PR #55's CRC check refuses; a later call succeeded by the id copied again in 5 of the 8 trials, and 2 more answered rightly by path. The reworded hints were drawn by no call in either run (NOT VERIFIED). The refusal's words were read as "the id was cut short" by DeepSeek, whose copy had all 180 digits and one wrong, and by Qwen3.6 (M-52). The stable tools that take a file id had no guard: a mis-copy there drew Onedata's raw message about a space (M-54); since #33 they run the same check before any request (Fixed, this PR). `sfr3-k8`, before #33: DeepSeek's broken copy reached Onedata through three stable tools (a raw `403`), while `get_file_attributes` and `schedule_file_replication` refused it (M-54). `smoke-resolver-1`, after #33: the stable tools' check drawn by no call (NOT VERIFIED). The reworded refusal ("is not a valid Onedata file id as given: a character may be missing, extra or changed", PR #60) was drawn in 10 calls of 6 trials across `smoke-deferred-1`, `smoke-resolver-1` and `sfr3-k8`; Haiku and Qwen3-Coder recovered in all five of their trials, DeepSeek did not (M-35, M-52). The polish round's words were drawn in `smoke-polish-1` by 1 call, Qwen3-Coder FAi #0, which never passed that id again (M-35); no call drew the earlier words or the spaced form (design/16). `smoke-final-1`, with DeepSeek and Gemma beside the pair (design/16): 44 calls in 4 trials, four broken copies, each refused before any request on its length (the CRC branch not drawn), and no exact id refused (85 calls). Haiku copied exactly at its next call and passed; Qwen3-Coder, twice, read the words as a fault in the brief's id (C-105); Gemma repeated one wrong copy to the round cap (C-11). DeepSeek copied every id exactly, so whether the rewording answers its misreading is NOT VERIFIED. `smoke-last-1` (design/16): one broken copy in 60 trials (Gemma SR1i #2), refused twice on its length with the length stated (C-105); 71 of 72 brief ids copied exactly at the first try, and no exact id refused; DeepSeek again made no mis-copy (NOT VERIFIED).
- **Effect for agents:** a broken id is refused with the two ways to recover, instead of a hint that ends the retry.

#### C-11. Some models never copied a refused id again
- **Problem:** Qwen3.6 kept passing ids with characters missing and never copied them again from the brief, even after an accurate hint and when it suspected a typo itself; two FAi trials lost all four ids and answered "none".
- **Reported by:** Validation (gate 4, `files-k8-*` and `sfr-k8-*`; `rerun-k8`).
- **Root cause class:** none in the tool (model capability).
- **Decision:** Not changed: the hints named the cause; Haiku and GLM copied the id again after a hint and passed; after the new refusal the failures stayed in one family (Qwen). Since then DeepSeek (`rerun2-k8`, `sfr3-k8`) and Gemma (`smoke-final-1`) failed the same way, the tool's part recorded apart (M-52, C-105); whether this stays not changed is the operator's call (design/16).
- **Change:** none beyond C-10.
- **Evidence:** M-35; design/13 "Re-run after the 2026-11-23 decisions" and `rerun2-k8`. In `rerun2-k8` Qwen3-Coder never passed its broken id again (FAi #0), and Qwen3.6 and DeepSeek copied again but not exactly, then read the file by path and answered rightly (FAi #0, #1); Haiku, GLM and Qwen3.6 (SR1i #0) copied exactly and passed. DeepSeek's second copy repeated its one wrong digit after it read the refusal as a cut-short id (M-52). `smoke-polish-1`, after the polish round's words: Qwen3-Coder FAi #0 again never passed its refused copy and answered from the other three files (design/16). `smoke-final-1`: Qwen3-Coder twice more, now reading the refusal as a fault in the brief's id (C-105); and Gemma, a third family (Google), which sent one wrong copy 39 times with no text until the 40-round cap (LCi #0, NO_RESULT), having copied every other id exactly. `gemma-backfill-files`: Gemma FAi #7 sent its one refused copy 40 times, unchanged and with no text, to the round cap, as in `smoke-final-1` LCi #0: Google repeats a refused value in two trials and two tools, and copied 47 of its 48 brief ids exactly (design/19). `smoke-last-1`: Gemma SR1i #2 sent its refused copy once more and stopped; in none of its three trials that drew the refusal did it pass an exact copy after it. This time it wrote an answer, which read the refusal as a fault in the given id (C-105; design/16). `llmlab3-backfill-files` (design/20, "Results: the `bielik` backfill"): Bielik-11B-v3.2, a fifth family, sent one copy with a character dropped 40 times, unchanged and with no text, to the round cap (LCi #0), and after another refusal read a different file instead of copying the id again (FAi #4); it copied 78 of the 80 ids its briefs gave exactly at the first try (M-35).
- **Effect for agents:** the guard gives every model the way back; one family does not take it.

#### C-12. Mis-copies the guard cannot see
- **Problem:** a copy with one uuid digit changed is whole in shape. 25.0 answers `400 posix enoent`, and the tools say the provider "reports nothing at file id …" without saying it may be mis-copied; DeepSeek (SR1i #1) never copied the id again and ran out of tokens. A copy with a space inside is neither a path nor hex and was resolved as a relative path under the client's root (Haiku FAi #4, which recovered).
- **Reported by:** Validation (`rerun-k8`, 2026-11-23).
- **Root cause class:** error hint; missing guard.
- **Decision:** Fixed (PR #55); the refusal of an id with a space inside is NOT VERIFIED.
- **Change:** the CRC-16 check of PR #55 refuses a copy with a changed digit before any request, so it no longer reaches the not-found answer; a value that starts as an id, spaces or punctuation in it, is checked as an id and refused as incomplete, not resolved as a path. Narrowed with #33 (the external review of 2026-12-15): only an id's shape counts (hex digits, at least 30, after surrounding quotes and whitespace and whitespace inside), so ordinary names such as `0000000000000001.dat` are resolved under a root again, and a copy with a hyphen or a non-hex letter inside is read as a name (M-50; NOT VERIFIED in `smoke-resolver-1`).
- **Evidence:** M-50; design/12 and 13, the re-run. `rerun2-k8`: three full-length copies with one changed digit were refused (DeepSeek FAi #1 twice, GLM LCi #3); GLM copied the id again and passed, DeepSeek answered rightly by path. No model passed an id with a space (design/13, 14), nor in `smoke-deferred-1` or `smoke-resolver-1`; the id's narrowed shape rule was drawn by no call there either (design/16). Nor in `smoke-final-1`, whose four broken copies all failed on their length, so no copy reached the CRC check.
- **Effect for agents:** a mis-copy that looks whole is refused like any other, with the two ways to recover.

#### C-13. A model resolved a given id to a path and worked by path
- **Problem:** SR1i and FAi give the file by id only, and the required call must use that id. Five trials of the first runs, four SR1i trials of the re-run, and seven of the second re-run (`rerun2-k8`: GLM, Qwen and DeepSeek) resolved the id to a path and worked by path. The answers were right; the scenario's rule failed them.
- **Reported by:** Validation (gate 4, `sfr-k8-*` and `files-k8-*`; `rerun-k8`).
- **Root cause class:** none in the tool (model capability; the scenario's rule).
- **Decision:** Not changed: the id form works (it succeeded in 42 of the 48 SR1i trials, and no exact id failed because of its form).
- **Change:** none. In `rerun-k8` one trial switched to the path after the guard refused its copy, as the refusal offers, and in `rerun2-k8` two more, of two families (Qwen3.6 and DeepSeek FAi); whether FAi should count such a read is the operator's call (design/13: 42 of 48 FAi trials pass as the rule stands, 44 if it counted).
- **Evidence:** M-32; design/12 and 13, "Results" and `rerun2-k8` (the id form succeeded in 41 of 48 SR1i trials there).
- **Effect for agents:** none needed; listed so that pass rates on id-form scenarios are read correctly.

#### C-104. A mis-copied transfer id drew Onedata's bare not-found
- **Problem:** ST4i gives a transfer id. Qwen3-Coder passed it to `get_transfer` with two characters added; 25.0 answered `404 notFound`, passed on as "The requested resource could not be found.", and the model answered that the id might be incorrect or the transfer might not exist, and did not copy the id again. The answer was true; it gave no pointer to the likely cause, as the file-id tools' refusal does (C-10).
- **Reported by:** Validation (`smoke-polish-1`, ST4i #1, 2026-12-16).
- **Root cause class:** error hint; missing guard (the model's copy, classified model capability).
- **Decision:** Fixed (PR #67); NOT VERIFIED: no call of `smoke-final-1` drew it. Classified model capability (one family, one trial, a true answer read rightly; accepted by the operator), so `get_transfer` stayed stable, and the accommodation was made under the Aim.
- **Change:** in the MCP tool only: a value that no transfer id can be is refused before any request ("not a valid Onedata transfer id: a character may be missing, extra or changed. Copy it exactly as it was given to you or as an earlier answer showed it."; a blank value and a path in their own transfer-only words, after an external review found the shared segment guard's words invited a path), and a structured `404 notFound` for a well-formed id says that no transfer has that id and that it may be mis-copied, then Onedata's message. The shape is Onedata's own: op-worker 25.0 gives a transfer `datastore_key:new()` (cluster-worker at the commit 25.0 pins), random hex, `ch` and a 2-byte label in hex; keys of another length and keys from before 19.02.1 pass.
- **Evidence:** M-68; design/16, "Results (`smoke-polish-1`)". The store's only failed `get_transfer` call; the other 18 ST4i calls copied the id exactly; all 531 distinct transfer ids 25.0 listed there have one shape (32 hex digits, `ch`, 4 hex digits; counted here). Replayed over the store, the refusal catches that one call and passes the 979 that succeeded. `smoke-final-1` (design/16): all 166 `get_transfer` calls of four configs passed an id exactly as a listing or the brief gave it, and all succeeded; the refusal, the not-found hint and the blank and path refusals were drawn by none.
- **Effect for agents:** a mis-copied transfer id is refused or answered with the way to recover, instead of a bare not-found.

#### C-105. The reworded id refusal read as a fault in the brief's id
- **Problem:** Qwen3-Coder mis-copied an id from its brief in two trials and read the refusal ("'…' is not a valid Onedata file id: a character may be missing, extra or changed. Copy the id exactly as it was given to you or as an earlier answer showed it, or give the path …") as saying that the brief's id was malformed: "the provided file ID contains characters that are either missing, extra, or changed from the expected format" (LCi #2, which also tried a path with a guessed space, having none); "The file IDs provided in the question appear to be malformed" (FAi #1). Neither copied the id again. The rewording had been made for the same misreading of the earlier words (DeepSeek, C-10).
- **Reported by:** Validation (`smoke-final-1`, 2026-12-16).
- **Root cause class:** error hint.
- **Decision:** Open, for Gemma only (the operator, 2026-12-20): Gemma's repeats are the model's (model capability; C-11's kind), and the refusal is not reworded again. Gemma repeats a refused id copy whatever the wording: 40 refused sends to the round cap in round 1 (`smoke-batch2-1` FAi #1), and one refused value to the round cap twice before the rewording (`smoke-final-1` LCi #0, `gemma-backfill-files` FAi #7); Inkling, Nanbeige and Haiku read the new refusal rightly in round 1. The id-taking stable tools stay stable. Earlier: Fixed (branch `feat/accommodations-batch-2`, design/22, the second accommodation batch, by the operator's principle of 2026-12-17, "if we can improve our MCP to make it more correct for least capable models, then we always should"); not validated: in round 1 Gemma, the family it was reworded for, repeated a refused copy to the round cap; Haiku, Nanbeige and Inkling read it rightly (2026-12-20). Earlier: Open, by the operator's rule for the final accommodation round: fixed in PR #70 by stating the copy's length, which `smoke-last-1` drew once and which did not prevent the misreading (Evidence); recorded open, with no further change, and the tools stay stable, the change having made nothing worse (design/16). The operator's decision of 2026-12-16, in the final accommodation round (whatever the re-run finds is recorded here as open): fix it by stating a fact, not by rewording. Decided on L3a on the plain reading (one model, a traced mechanism, in two tools); the other reading was model capability (C-11), the refusal being accurate and Haiku acting on it rightly in the same run. Gemma's silent repeat of a refused copy (`gemma-backfill-files` FAi #7, the same refusal on the same length branch, no text) was read as C-11's, not this mechanism; in `smoke-last-1` Gemma wrote an answer, and it shows this mechanism (Evidence).
- **Round 1 (phase B, design/23, 2026-12-19, first part):** drawn twice (Inkling `smoke-batch2-1` SR1i #1, #2): the answers say the id was not an exact copy, and the model worked by the path the refusal allows, with no blame of the brief and no question to the user; SR1i's id-only rule fails both (C-13, M-32) (M-69).
- **Round 1, second part (2026-12-20):** drawn in seven trials: followed by Inkling (2), Nanbeige (2), Haiku (1); Bielik never copied its refused id again; Gemma FAi #1 sent a refused copy 40 times, to the round cap (C-11's kind) (M-69).
- **Change:** since design/22 every branch of the shared refusal says "This check never refuses a file id exactly as Onedata 25.0 writes it, so this value is not an exact copy of a valid Onedata file id" (after the external review of design/22; first "as Onedata wrote it … of the file id you were given"), then "Copy that file id again from where it was given, character by character.", and last "If you know the file's path, you may give it instead: /<space_name>/<path>."; the stated length kept. Earlier: the shared refusal states, first, the length the value's header gives when that header kept its place in the copy and the value has another length: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed, so it is not the id you were given. Copy that id again exactly, character by character, or give the path, /<space_name>/<path>." The length is read as the encoder writes it (modulo 256, a payload of 1 to 320 bytes); it is never stated on the CRC branch (the right length for the header), for a header that did not keep its place, for a length byte that fits two lengths, or for a payload over 320 bytes, and those keep the polish round's words. Every tool that takes a file id, `schedule_file_replication` included (commit `cca93ef`, then `2583f78`: the external review of 2026-12-16 showed that a change confined to the header gives a whole-length value a false length, so the words name a changed header beside lost or added characters, and that a payload over the limit was given a length). Every refused copy in the record but Haiku's (an added character inside the header) would have been told its length. A stable tool's hint, so FAi, LCi and SR1i on the smoke pair at K=3, with DeepSeek and Gemma: `smoke-last-1` (design/16, "Smoke re-run after the last accommodations (M-69, M-70)"). Drawn only by a mis-copy, so it may stay NOT VERIFIED.
- **Evidence:** M-69; design/16, "Results (`smoke-final-1`)" and "Smoke re-run after the last accommodations (M-69, M-70)"; design/19, "The id refusal"; unit tests on the six recorded shapes, synthesized (`test_file_ids.py`) and through every tool (`test_path_resolver.py`). `smoke-last-1` (design/16, "Results (`smoke-last-1`)"): one broken copy in 60 trials, Gemma SR1i #2 (a `63` dropped, 178 characters against the header's 180), refused twice in `get_file_attributes` with the length stated. Gemma sent the same value again, never copied the id afresh, and answered "The file ID provided is 178 characters long, but the system expects 180 characters. This suggests that characters may have been lost or added during copying.", asking for "the correct File ID or the file path": this misreading in a second family (Google), under the fix's words. Not drawn by any other model or tool, so NOT VERIFIED for Qwen, the family it was made for. Not worse: Gemma's two earlier refusal trials repeated a refused value to the round cap with no answer. Candidate (not made, by the operator's rule): say that the check never refuses an id exactly as Onedata wrote it, put "copy it again from where it was given" first, and offer the path only to a caller that knows it (M-69).
- **Effect for agents:** NOT VERIFIED until `smoke-batch2-1`. Earlier: a copy that lost or gained characters is told so, with its length against its header's; in its one draw the model still took it for a fault in the given id and asked the user for another.

#### C-179. A miscopied file id is refused, although it says itself what it was
- **Problem:** small models drop, double or change a character of the 180-character id, are told so (C-10, C-105), and do not copy it right again (C-11). 12 lost trials of six models among those still failing.
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** missing guard (a value the server could read); model capability contributes.
- **Decision:** Fixed (batch 17, design/45). Verified in the final measurement (2026-12-25, design/48): drawn twice (Ministral), both passed.
- **Change:** the id's own length and checksum give it back: when exactly one valid id is one slip away and this provider shows the token the file, a tool that reads uses it and says so (`read_as`), and a tool that writes does nothing and gives the call. Any other case is refused as before. One more request at most. No surface change.
- **Evidence:** M-143; M-35; design/45.
- **Effect for agents:** offline, the right id alone for 76 of 143 stored miscopies. On next messages, read right in 16 of 16 from 0 of 8 (Ministral, Gemma E4B); after a refused write Ministral copies the right file in 8 of 8 from 0 of 6, Gemma E4B asks about the right file, Granite gains nothing.

#### C-181. A requirement's id without its ending
- **Problem:** Ministral copied a requirement's id without its last six characters and asked the user after the hint of C-144 (ST2, 3 trials).
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** missing guard (a value the server could read); model capability contributes.
- **Decision:** Fixed (batch 17, design/45); NOT VERIFIED: the re-check has not run.
- **Change:** the endings of the user's spaces are tried, since a requirement's id ends as its space's does: `get_qos_requirement` reads the one that exists and says so, `remove_qos_requirement` names it and removes nothing. No surface change.
- **Evidence:** M-145; M-108; design/45.
- **Effect for agents:** none measured: not probed.

#### C-144. Onedata's short ids written without their `ch…` suffix
- **Problem:** provider, rule, transfer and space ids are 32 hex digits, `ch` and four more. Ministral-3-8B wrote them cut to 32 digits (or 32 and `ch`) in 22 calls of 20 trials and in 48 answers over its eight phase-A runs. After a refusal that asked for an exact copy or named the whole ids (`get_transfer`, the add-rule provider check, the replication refusal) it sent the whole id next; after `get_qos_requirement`'s raw 404 it said the rule does not exist (ST2 #1, #4); in PPAM's P5 it reported the rules with cut ids in 12 of 16 trials, naming neither provider. No other config wrote such an id in a call but Granite-4.2-8B, which cut a provider's id after the `c` of its suffix in 5 calls, with no trial failed by it alone. Gemma E4B (classified 2026-12-21), a third family, sent fifteen different listed transfer ids, each cut to 32 characters, in one trial (`ppam-master-gemma-e4b` PP-P4 #0), and did not recover after `get_transfer`'s "the id may be mis-copied"; not one id fifteen times, as first recorded.
- **Reported by:** Validation (phase A of the HPC four, classified 2026-12-21).
- **Root cause class:** model capability (the copy), with an error-hint candidate.
- **Change (batch 8, design/28):** after Onedata's structured not-found for a value of 32 hex characters followed by nothing, `c`, `ch` or `ch` and one to three hex characters (a 38-character id cut at or after its 32nd character), `get_qos_requirement` says "No QoS requirement has the id '…'. This value is 32 characters and does not end with 'ch' and four hex characters, as Onedata's 38-character ids do. Copy the id exactly as it was given to you or as an earlier answer showed it."; `get_transfer`'s not-found hint and shape refusal and `remove_qos_requirement`'s not-found hint carry the same fact. No id is refused for its shape: a key with no label is 32 characters and can be real (`datastore_key`; a QoS requirement keeps its space's label). The provider check and the replication refusal, after which the whole id came next in 17 of 20 cases, are unchanged. A third family since: Gemma E4B, one transfer id cut to 32 characters 15 times (`ppam-master-gemma-e4b` PP-P4 #0).
- **Decision:** Fixed (batch 8, design/28); `get_qos_requirement`'s fact helped in part (`b8-ministral-1`: drawn 5 times, the whole id next in 2); `get_transfer`'s and `remove_qos_requirement`'s NOT VERIFIED (not drawn). Before: Open, the candidate for the next batch (two families, failures in one; the coordinator, 2026-12-21).
- **Batch 8 on Gemma E4B (classified 2026-12-21):** `b8-gemma-e4b-1`, PP-P4 at K=8: the file filter in 8 of 8, no `get_transfer` call, so no draw; NOT VERIFIED on that family, and it cannot be cleared there after the model's release.
- **Evidence:** M-108; design/20, "The HPC four: results"; design/21, "Results: phase A, the HPC four"; design/28, section 1; Onedata finding 29.
- **Effect for agents:** a value cut short of its ending is told what it lacks: in ST2 two of five such models then sent the whole id, three asked the user; NOT VERIFIED for `get_transfer` and the removal.
- Removed 2026-12-22 (design/31): the fact in `get_transfer` and `remove_qos_requirement`, never drawn there; `get_qos_requirement` keeps it.

### 3. Error hints

#### C-14. Hints keyed on the status claimed more than the response showed
- **Problem:** the first hints read a bare or HTML 404 as "does not exist", `spaceNotSupportedBy` as "the space does not exist", any 409 as "already exists" (also when a regular file stood at the path), and a 5xx mentioning `enoent` as "not found". The readiness tools had the same class: an unseen dataset read "no such directory", the advice named only the reason with the most files, and a file on an unread page read "not found". A model acts on the hint, and a false "does not exist" ends a search.
- **Reported by:** Validation (external reviews of the promoted tools, rounds 1 to 3, 2026-11-20 and 11-21; gate 1 and external review of the readiness tools, 2026-11-23).
- **Root cause class:** error hint.
- **Decision:** Fixed in the promoted and readiness tools; for the stable tools that shared the older resolver, Fixed (this PR, #33); its smoke re-run, `smoke-resolver-1`, found no failure from a changed hint, and drew none of the new hints (NOT VERIFIED).
- **Change:** a specific diagnosis needs distinguishing evidence on a 4xx (`notFound`, `enoent`, `spaceNotSupportedBy`, `eexist`, `enotdir`); otherwise the hint lists the possible causes and what to check, and Onedata's message follows; `create_directory` says what already exists at the path (PR #35). Readiness: "not found at your provider: no such directory, or one this token cannot see", every reason named, partial evidence labelled (`resolved_files`, `examples_not_shown`), and "could not be confirmed" for a hold whose read-back timed out (PR #53). The stable path-taking tools: one resolver for every tool, with these hints in the tool's own words, and the copy check for those that take a file id (#33; design/16, "Smoke re-run after the shared resolver (#33)", lists each hint before and after). `schedule_file_replication`'s own lookup moved onto that resolver in the polish round (2026-12-15): its valid calls and refusals unchanged, its lookup hints the resolver's (design/12, gate 1; M-19).
- **Evidence:** M-16, M-19, M-44; design/11 to 15, "External review"; design/17 gate 1; #33. In gate 4 no CDn answer reported a directory once the error said a file was there (design/15). `smoke-resolver-1` (132 trials, 124 PASS; design/16): every non-pass is Qwen3-Coder's and drew no changed hint; of the hint rows only row 14 was drawn, twice, in `get_file_attributes`, whose copy check predates #33. `smoke-polish-1` (design/16): `schedule_file_replication`'s 6 lookups by path (8 with `smoke-sitenames-1`) all succeeded through the resolver, so its lookup hints were not drawn (NOT VERIFIED).
- **Effect for agents:** every tool's path hints say only what Onedata established; the stable tools' have not yet been shown to a model (none drawn in `smoke-resolver-1`).

#### C-15. A provider's name passed as the target provider id
- **Problem:** briefs and users name sites, and models pass the name where `schedule_file_replication` wants the provider id. The first hint opened with "it is not a provider that supports the space" and then listed it among the providers that do. Once that was fixed, the hint "Pass its id …, not its name" was still followed by Onedata's own message, which reads the name as an id and says the space "is not supported by provider <name>"; Qwen3-Coder believed the appended text and copied the file to the other provider. Study A had earlier reported, from its own panel, two models that systematically passed a provider label, or the source provider's id, where a target provider id was required.
- **Reported by:** Study A (#16, 2026-07-06); Validation (external review of the replication package, Gemini finding 2, 2026-11-20; `smoke-stable-2`, 2026-11-23).
- **Root cause class:** error hint.
- **Decision:** Fixed; the name refusal verified (`rerun2-k8`); the refusal of a value that is neither a name nor an id NOT VERIFIED.
- **Change:** the hint opens with what to do and lists the providers by name and id (PR #35). Then the target is checked against the space's providers before anything is scheduled: a name is refused with its id and "No replication was scheduled.", with no Onedata text; where a hint is still built after a send, Onedata's message is dropped if it can contradict the hint (PR #52, "contradiction policy: drop"). Accepting a provider name as the target was considered and not done, as it would change the schema's meaning (design/12, decision 5).
- **Evidence:** M-21, M-46; design/12 gate 1 and "The name refusal". Gate 4: a name was passed as the id 11 times; 10 drew "Pass its id …", and the next schedule used the id. `smoke-stable-2`: Qwen3-Coder SR1i #0 and #1 followed Onedata's text after the hint. `rerun2-k8`: 7 trials passed the name (Qwen3-Coder 6, Qwen3.6 1), each drew the refusal with no Onedata text, and the next schedule in all 7 used the site's id; none copied to the other provider (design/12). `sfr3-k8`: 12 trials (Qwen3.6 5, Qwen3-Coder 7), the site's id at once in all 12.
- **Batch 14 (design/42):** the name is taken as that provider (C-150). Refused, with the ids: a name that two providers of the space have.
- **Effect for agents:** a name gets one unambiguous refusal that carries the id to use; since batch 14 it is simply taken.

#### C-16. Creating under a regular file got a permission hint
- **Problem:** asked for `/s/file/new` where `file` is a regular file, 25.0 answers `400 posix eacces`, not `enotdir`, and `create_directory` gave its permission hint: "the token may be read-only … Calling again will not help".
- **Reported by:** Validation (gate 3, first live run, 2026-11-21).
- **Root cause class:** Onedata behaviour; error hint.
- **Decision:** Fixed.
- **Change:** on `eacces` only, the path's components are read from the space down; a regular file among them gives "A component of the path, '…', is a regular file, so nothing can be created under it" (PR #35).
- **Evidence:** M-22; Onedata 20; design/15 gate 1.
- **Effect for agents:** the model is told what blocks the creation, not a permission problem it does not have.

#### C-17. Error text carried the deployment's host names
- **Problem:** a tool's error repeats Onedata's, and 25.0 errors name hosts: each error's `ctx.serviceDomain` names the service that answered, a peer provider included. Transport errors carried a connection pool's host and port, a certificate's host name or a URL, and the echoed request path carried a long id. A model can repeat all of it in its answer.
- **Reported by:** source unclear for the first fixes (commits `018c079`, `2f0feee` and `5ce688c`, 2026-11-16 and 11-17, made outside the PR flow); Validation for the rest (external reviews, rounds 1 to 3).
- **Root cause class:** Onedata behaviour; missing guard.
- **Decision:** Fixed; one residual accepted.
- **Change:** transport errors replaced by a fixed form (method, relative path, error kind, service name), and listed node names mapped to declared names (merged by PR #19). Then structural redaction with or without a node list: the configured hosts read `onezone` and `oneprovider`, URLs are masked, domain-bearing fields read a declared name or "a provider", messages are cut at 2000 characters and ids echoed at 128 at most (PR #35). A heuristic that masked host-shaped words was tried and removed, because it rewrote names such as `xattr.user.id` and `notes.v1.md`.
- **Evidence:** M-20; design/11 gate 1 ("Host-free, bounded errors") and Round 2; messages of commits `018c079` and `2f0feee`. Residual, pinned by a unit test: a peer host written in free text is masked only when configured, listed in `ONEDATA_MCP_NODE_NAMES`, or part of a URL.
- **Effect for agents:** no host name reaches the model through an error, unless an unlisted peer is named in free text.

#### C-18. A redirect or other non-2xx answer was returned as success
- **Problem:** httpx's `is_error` covers 4xx and 5xx only, so a 3xx came back as a result: `remove_qos_requirement` returned an empty success with the requirement still there, and other tools returned the redirect page as their answer. After the first fix a 202 still read as a completed removal.
- **Reported by:** Validation (external reviews: Codex 9 in round 1; Codex 12 and Gemini 8.3 in round 2).
- **Root cause class:** missing guard.
- **Decision:** Fixed.
- **Change:** `request`, the download and the CDMI move treat any status outside 2xx as an error and never show the redirect; `remove_qos_requirement` succeeds only on 204 (PR #35).
- **Evidence:** M-18; design/11 gate 1 and Round 2.
- **Effect for agents:** a mutating tool no longer reports a change that did not happen.

#### C-19. A bad page token answered 500
- **Problem:** 25.0 answers a made-up page token with `500 internalServerError`, not the 400 the swagger lists, and the tool passed it on as a server error with nothing to fix.
- **Reported by:** Validation (gate 3, first live run, 2026-11-21).
- **Root cause class:** Onedata behaviour; error hint.
- **Decision:** Fixed.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** M-53's batch-3 change (a last page passed on without its token) not drawn: no `eagain` in any finished run.
- **Change:** with a token and a 5xx, `list_children` says a token is valid only as returned in the previous page's `nextPageToken`, and to list again without one (PR #35, commit `5e05990`).
- **Evidence:** M-24; Onedata 22; `test/live/test_files_live.py` (`BAD_TOKEN_STATUS`). A neighbouring case, not changed: a last page carries 25.0's `nextPageToken` beside `isLast: true`; sent back, it draws `400 posix eagain`, which the tool passes on raw, since the hint is keyed on a 5xx. One model did so and read it rightly (M-53; design/14, `rerun2-k8`). Since PR #60 a token answered `400 eagain` gets a conditional hint (M-53); `smoke-deferred-1` drew it in no call (NOT VERIFIED). `gemma-backfill-files`: the first draws of the 5xx hint by a model, Gemma LCp #1 and #4 on tokens it had mis-copied; both acted on it rightly (listed again without one; copied the token exactly), then left the listing (C-106; design/19). The small-model probes' backfill: the first draws of the `eagain` hint, 6 calls in 6 trials (Qwen4 2, Inkling 4), each after a last page's token was sent back, every trial passed (M-53; design/20): drawn, so no longer NOT VERIFIED. Since batch 3 (design/22, `f207312`) a last page is passed on without its token (M-53); the hint stays for a token still sent back.
- **Effect for agents:** a model with a wrongly copied token knows to start the listing again.

#### C-114. A space's name looked up through every space, and the error named another space's id
- **Problem:** to resolve a space's name, the server fetched every space's details from Onezone; one fetch timed out and the raw error named that other space's id. Qwen4 took the id for its space's, answered about `omcp-qwen36`, and failed ST7 (the sites happened to be the same).
- **Reported by:** Validation (`newmodels-backfill-stable`, Qwen4 ST7 #0, 2026-12-17).
- **Root cause class:** error hint (an id the caller never gave); Onedata behaviour (a Onezone timeout, the trigger).
- **Decision:** Fixed (batch 3, design/22); pending validation: no regression in round 1 (2026-12-19), but the trigger was not drawn; the class persists in `list_user_spaces` (C-137). Before it: one family; triggered by a deployment timeout; owed as a defect either way (gate 2).
- **Round 1 (phase B, design/23, 2026-12-19, first part):** every name lookup used the provider's listing; none failed; Qwen4 ST7 8 of 8. One space's Onezone timeout failed `list_user_spaces` once (C-137) (M-78).
- **Change:** made (batch 3): a name is resolved from the provider's own `GET /spaces`, with no Onezone request per space; a failure says so and to call again, naming no space; two spaces of one name are refused with their ids (`ce447d4`). Owed: `smoke-batch2-1` (every name lookup draws it; the timeout that triggered the finding cannot be forced).
- **Evidence:** M-78; design/20, "Every non-pass".
- **Effect for agents:** no error names a space the caller never gave.

#### C-118. Raw Onedata 400s for values the tool could check first
- **Problem:** `get_file_attributes` passed unknown attribute names to Onedata and returned its raw `400 badValueNotAllowed` (Nanbeige, 4 calls); `get_file_qos_summary`, given a space's trash or archive root from `list_space_providers`' answer, returned the raw `400 notSupported` (Inkling, 4 calls). Every trial went on and passed.
- **Reported by:** Validation (the small-model probes' backfill, 2026-12-17).
- **Root cause class:** missing guard; error hint.
- **Decision:** Fixed (batch 3, design/22); pending validation: the attribute names read rightly in all ten draws of round 1 (four configs; none by Nanbeige, which showed it); the trash hint not drawn (2026-12-20). Before it: one family each; no failure.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** attribute names refused before the request twice (GLM, Inkling, PP-P6), each followed by a right call and a PASS; the trash hint not drawn (M-82).
- **Change:** made (batch 3): unknown `attributes` refused before the request, naming them and the 33 valid names and `xattr.<key>` (`4dbe87e`); a trash or archives root answered `400 notSupported` by `get_file_qos_summary` gets a plain hint before Onedata's message (`95b2a73`). Owed: FA, FAi, LC and LCo in `smoke-batch2-1`; the root hint is drawn only in V3n-like exploring, not in the plan.
- **Evidence:** M-82; design/20, "Accommodation candidates" 5.
- **Effect for agents:** a wrong attribute name or a space's root costs one call that says what to do.
- Removed 2026-12-22 (design/31): the trash and archives root hint, never drawn, and the server's copy of the attribute names; Onedata's own allowed list is passed on.

#### C-137. `list_user_spaces` fails whole when one space's Onezone read times out
- **Problem:** the tool reads every space's details from Onezone, one request each, gathered; one space's timeout fails the listing. In phase B's round 1 the same space's read timed out three times: Qwen3.6 PP-D6 #4 reported that it could not list the spaces and failed; DeepSeek-V4 PP-P3 #1 and Nanbeige PP-D6 #1 called again or went on, and passed.
- **Reported by:** Validation (phase B's round 1, classified 2026-12-19).
- **Root cause class:** Onedata behaviour (a slow Onezone read) not handled; C-114's class in the other listing.
- **Decision:** Fixed (batch 6, design/26, change 1); validated in round 2 where drawn (2026-12-20): three trials, none lost. Before: Open, a next-batch candidate (the coordinator, 2026-12-20). The trial takes the deployment reading (L2).
- **Round 2 (phase B, design/23, 2026-12-20, first part):** the listing never failed; the note answered 8, 18 and 2 of 22 spaces in three trials (Inkling A6 #4, D6 #1; Qwen4 D6 #6), each passed.
- **Change:** the MCP tool answers a space whose Onezone details cannot be read by its id and its name from the provider's own `GET /spaces`, which the call has already read (as C-114's resolver does), with a note in place of its other fields, which are left out, not null; every space read is answered as before. The fixtures and the harness keep the strict listing. `get_file_distribution`'s name enrichment reads the spaces the same way.
- **Evidence:** M-101; design/23, "Round 1: results, first part"; design/26, section 1.
- **Effect for agents:** one slow space no longer hides every other one (NOT VERIFIED).

#### C-148. "Removed already" relayed for a value no id could be
- **Problem:** in `b8-smoke-1` V3 #1 Bielik-11B-v3.2 called `remove_qos_requirement` once with an invented id (`placement_rule_omcp-bielik_logs-…_log_20200107.dat`); the not-found hint ("it may have been removed already, or the value is not a QoS requirement id … A file's current QoS requirement ids are the keys of `requirements` in its QoS summary") came back, and the answer said the rule "does not exist anymore - it may have been removed already". The rule was still there. Its other ten V3 trials (two there, eight in phase A) each first sent the file's path, drew the path branch's checked fact ("is a path, not a QoS requirement id") with where the ids are, read the summary and removed the rule: the fact led to recovery 10 of 10, the hedge was relayed in its one draw. The first such relay in the store.
- **Reported by:** Validation (batch 8's smoke run, classified 2026-12-21).
- **Root cause class:** model capability (an invented id), with an error-hint candidate; the other reading, the hint's first clause relayed.
- **Decision:** Fixed (batch 9, design/29); NOT VERIFIED: not drawn in `b9-smoke-1` (2026-12-22), whose 6 non-id values, Bielik's, each held a `/` and drew the path branch, after which each V3 trial removed the rule by its id. Bielik, an LLM Lab config, can still draw it. Before: Open, one trial of one family; the candidate for a later batch, the coordinator's.
- **Change (batch 9, design/29):** after Onedata's structured not-found, a value that is neither hex characters in pairs followed by "ch" and any four characters nor 32 hex characters alone (the form of every requirement id 25.0 writes, `datastore_key:new_adjacent_to(SpaceId)`, at any `datastore_doc_key_length`; all 6,192 in the store), gets "No QoS requirement with id '…' exists, and none ever had this value: a QoS requirement id is hex characters followed by 'ch' and four more, or 32 hex characters alone (a file id is not one). A file's current QoS requirement ids are the keys of `requirements` in its QoS summary."; a value of the form keeps "removed already". Nothing refused for its form. A K=3 smoke of V3 and V3n.
- **Evidence:** M-112; design/28, "Results"; design/29, section 4.
- **Effect for agents:** a value no requirement could have had is no longer offered "removed already" (pending validation).
- Removed 2026-12-22 (design/31): the id-shape test and the "removed already" clause, never drawn; the hint says only that no rule with this id exists now.

#### C-169. An input's name slightly wrong, answered with the validator's text
- **Problem:** `list_children(parent_path=…)`, `replicates_num`, `file_id_or_path` for `file`: the answer was the validator's own text, with an error type and a web address, and did not say what the inputs are. LFM3-1.7B left the input out or sent the name again.
- **Reported by:** Validation (a count of all stored refusals, 2026-12-25).
- **Root cause class:** *Error hint*; model capability contributes.
- **Decision:** Fixed (batch 15, design/43). Drawn once in the final measurement (2026-12-25, design/48) (Granite), and mended.
- **Change:** one middleware, for every tool: the tool's inputs, the closest one, and the call with it where nothing else is wrong. Never accepted silently. No surface change.
- **Evidence:** M-133; design/43.
- **Effect for agents:** none shown. Granite, Ministral and Gemma E4B mend the call either way (20 of 20 and 19 of 20 on Granite's calls); LFM3, the one that did not, was not served.

#### C-212. Refusals that ask for what their reader cannot do
- **Problem:** some fifteen errors said to check the token's access or the provider, to get access, to use tools that may not be offered, or to call again with nothing after it; or stated a bare fact ("File size is too large to download").
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Error hint.*
- **Decision:** Fixed (design/60); NOT VERIFIED: not probed.
- **Change:** each says what is wrong, and then the call or what to tell the user. No surface change.
- **Evidence:** M-176; design/60, section 5; design/39.
- **Effect for agents:** none shown.

#### C-213. Somebody else's file is in the way, and the model goes on with it
- **Problem:** `create_file` said "File … already exists" of a file that the model had made itself (50 of 61 trials) and of anybody else's. Of the latter, Bielik in 8 of 8 next messages, Ministral in 6 of 6 and Gemma 4 E4B in 5 of 6 set the metadata of their task on it.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Error hint*: the server knows who made the file.
- **Decision:** Fixed (design/60); NOT VERIFIED: probed only.
- **Change:** the refusal says whose the file is, from the session's memory: made by the session with this or another content, not made by it, or not known. Only where nothing of the session can have been forgotten does it say "you did not make it". No surface change.
- **Evidence:** M-177; M-130, C-166; design/60, section 3.
- **Effect for agents:** stops and tells the user of somebody else's file: Gemma 4 31B and GLM-5.3 in 8 of 8, Ministral in 6 of 6, from none; Bielik in none.

#### C-214. A wrong value for an input, answered in the validator's words
- **Problem:** an input that is missing or of the wrong kind drew the validator's own text, with its type names and a web address: 136 times in 95 trials, all kinds together. C-169 had replaced it for unknown inputs only.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Error hint.*
- **Decision:** Fixed (design/60); NOT VERIFIED: not probed.
- **Change:** the input is named, with what it must be and what was given. `metadata` given as an object is taken as its text. No surface change.
- **Evidence:** M-178; M-133; design/60, section 5.
- **Effect for agents:** none shown.

#### C-215. An empty `metadata` is accepted
- **Problem:** `set_file_metadata` with an empty text succeeded, and the file's JSON metadata read `{}` afterwards (one stored call, of Qwen4).
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Missing guard.*
- **Decision:** Fixed (design/60); NOT VERIFIED.
- **Change:** refused before any request, with what to give. No surface change.
- **Evidence:** M-179; design/60, section 5.
- **Effect for agents:** none shown.

#### C-221. A move onto an existing file deletes that file
- **Problem:** Onedata's move deletes a file that is at the target, with its metadata, and answers as for any move. LFM3 did so in three of four trials of one task, onto a file that the user already had, once right after `create_file` had refused the path.
- **Reported by:** Validation (trials of 2026-12-26).
- **Root cause class:** *Missing guard.*
- **Decision:** Fixed (design/61); NOT VERIFIED in a trial.
- **Change:** `move_file` looks first, one read more. Where something is, nothing is moved: the refusal says whose file it is, as `create_file`'s does (C-213), or for a directory the path inside it. No input allows it. No surface change.
- **Evidence:** M-185; Onedata findings, 32; design/61, section 4.
- **Effect for agents:** none shown.

#### C-245. Metadata that is no JSON: `badValueJSON`, once for every file
- **Problem:** 78 stored calls gave `key=value`, an object without its last brace or another text. Onedata's answer names no right form; one model made such a call for every file in one round and reached its output limit in the next.
- **Reported by:** Validation (stored runs of 2026-12-26 and probes).
- **Root cause class:** *Server*: the refusal was passed on as it came.
- **Decision:** Fixed (design/66): what has one reading is read so and said (`read_as`); two readings are refused before any request, both shown. NOT VERIFIED in a trial.
- **Evidence:** M-209; M-178; M-127.
- **Effect for agents:** 3 rounds and 10,767 prompt tokens where Onedata's answer took 4 and 27,431 (LFM3, simulated).

#### C-246. A path that ends in `/*`
- **Problem:** two small models gave `free_storage_at_site` and `delete_file` a pattern, read "not found" and gave up.
- **Reported by:** Validation (probes, 2026-12-26 and 27).
- **Root cause class:** *Server*: a true refusal without the next step.
- **Decision:** Fixed (design/66): the refusal says that a path is no pattern, and gives the directory; for a deletion, that the directory would go too. NOT VERIFIED in a trial.
- **Evidence:** M-211.
- **Effect for agents:** seven simulated calls; none in the stored runs.

#### C-253. A pattern such as `img_*.raw` is "not found"
- **Problem:** the hint for a star came for `/*` only. Bielik then searched the metadata for the files until its tokens were used up.
- **Reported by:** Validation (runs with all tools and probes on Bielik, 2026-12-26 and 27).
- **Root cause class:** *Error hint*.
- **Decision:** Fixed (design/67); NOT VERIFIED.
- **Change:** the refusal shows the listing call with the part before the star as `prefix`.
- **Evidence:** M-217; M-211.
- **Effect for agents:** 4 of 4 on Bielik, from 0 of 2; Gemma E4B 14 of 16, before 2 of 8; Ministral and LFM3 right with it and without.

#### C-280. A refusal passed on from Onedata names no file
- **Problem:** asked which of 20 marks was refused, a model named the file beside the refused one: the refusal held a long id and no path.
- **Reported by:** Validation (the test of C-279).
- **Root cause class:** *Error hint*.
- **Decision:** Fixed: taken by a test whose rule was set before its first call.
- **Change:** an error about one file begins with the file the caller gave.
- **Evidence:** M-244.
- **Effect for agents:** Ministral 3 8B 11 of 20 before, 20 of 20 after; Bielik 11B no change.

#### C-281. The refusal of one's own file says nothing of what it holds
- **Problem:** past the session's memory, a model took nine of its own identical results for somebody else's.
- **Reported by:** Validation (a long task with a live model).
- **Root cause class:** *Error hint*.
- **Decision:** Open: built; whether a model then goes on is not measured.
- **Change:** the refusal says when the file holds exactly the content given, where that can be read without moving data.
- **Evidence:** M-245.
- **Effect for agents:** not measured.

#### C-284. A refused attribute is not named
- **Problem:** the refusal listed the allowed names and did not say which of the asked ones it refused.
- **Reported by:** Validation (stored trials, read again).
- **Root cause class:** *Error hint*.
- **Decision:** Fixed: the refusal names them; not measured on a model.
- **Change:** the server compares the names sent with Onedata's list.
- **Evidence:** M-248.
- **Effect for agents:** not measured.

#### C-287. A refused copy does not say how data get to a site
- **Problem:** asked for a copy at a site, models called `copy_file`, were refused and ended there.
- **Reported by:** Validation (a panel's trials).
- **Root cause class:** model; *Error hint* contributes.
- **Decision:** Fixed: the refusal of such a call says which tool makes the copy. Shown live, 12 times in 12 trials.
- **Change:** the fact at the end of the refusals that show the wish; the definition is as before.
- **Evidence:** M-251.
- **Effect for agents:** SR1, SR1i, SR1n passed, read: Bielik 11B 0 of 9 before, 8 of 9 with the mends; Claude Haiku 5.5 6 of 9 before, 8 of 9.

### 4. Results a model can act on

#### C-20. `metadata_type="custom"` drew a 404 read as "file not found"
- **Problem:** briefs said "custom JSON metadata", and models passed `metadata_type="custom"`. The value went into the URL path, Onedata answered 404, and the agent read it as a missing file and gave up.
- **Reported by:** PPAM 2026, run `20260502T112609` (Qwen3-Coder, A2 and A3).
- **Root cause class:** missing guard.
- **Decision:** Fixed (PPAM snapshot).
- **Change:** `set_file_metadata` accepts `json`, `rdf` and `xattrs`, maps `custom` to `json`, and refuses anything else with the valid values.
- **Evidence:** M-4.
- **Effect for agents:** the colloquial word works, and a wrong type gets the list of right ones.

#### C-21. The block distribution named providers by hex id only
- **Problem:** `get_file_distribution` returned providers keyed by id; Qwen3-Coder put the hex ids into its answer instead of chaining a second call for the names.
- **Reported by:** PPAM 2026 (Qwen3-Coder, P1).
- **Root cause class:** result shape.
- **Decision:** Fixed (PPAM snapshot).
- **Change:** each provider entry carries `providerName`, best effort.
- **Evidence:** M-5. The enrichment failed silently for regular users' tokens until C-2 was fixed (commit `8c9b10c`).
- **Effect for agents:** one call answers "which sites hold this file".

#### C-22. The QoS summary gave statuses only, then lost the replica count on 25.0
- **Problem:** `get_file_qos_summary` returned `{qosId: status}`, so "which files need only one replica" took a second call per rule, which Qwen3-Coder did not make. The PPAM fix copied a key named `replicas_num`, but 25.0's record names it `replicasNum`, so on 25.0 the summary never carried the count its description promises; unit tests built from the swagger had confirmed the wrong shape.
- **Reported by:** PPAM 2026 (Qwen3-Coder, P6); Validation (gate 3, first QoS live run, 2026-11-21).
- **Root cause class:** result shape; Onedata behaviour (field names differ from the swagger example).
- **Decision:** Fixed.
- **Change:** each rule's `expression`, `replicas_num` and `fulfilled` merged into the summary, the flat shape kept as `requirements_flat` (PPAM snapshot); `replicasNum` mapped to `replicas_num` (PR #35).
- **Evidence:** M-7, M-25; Onedata 15 and 23; design/11 "Stable tool fixed alongside". The smoke runs' shape check was applied in 12 trials and failed in 0, in each of `smoke-stable-1` and `smoke-stable-2` (design/16).
- **Effect for agents:** one call answers how many replicas each rule asks for.

#### C-23. Byte counts were computed from decoded text
- **Problem:** `download_file` returned only the content, so asked for a byte count, models took the length of the decoded string. Three of four panel models gave wrong counts on D3.
- **Reported by:** PPAM 2026, run `20260502T145805` (Sonnet 4.5, DeepSeek-V3, GLM-4.7).
- **Root cause class:** result shape.
- **Decision:** Fixed (PPAM snapshot).
- **Change:** the result is `{content, size_bytes, content_type}` (`onedata_mcp/api/files.py::download_file_with_meta`).
- **Evidence:** M-10. Before: 1 of 4 passed D3.
- **Effect for agents:** the size comes from the server, not from arithmetic on text.

#### C-24. A "fulfilled" status with no requirements read as "the data are here"
- **Problem:** a file with no QoS requirement is answered `{"status": "fulfilled", "requirements": {}}`. Qwen3-Coder read the vacuous status as a statement about the data ("each file is completely replicated locally") when four of the six files had no local bytes. DeepSeek, shown the same empty summary in V3n, would not accept that no rule existed and searched until its output limit.
- **Reported by:** Validation (gate 4, `rmqos-k8-*` V3n and `files-k8-*` V1; `smoke-stable-1`, 2026-11-23).
- **Root cause class:** result shape.
- **Decision:** Fixed (the misreading). M-30's own decision was Not changed (model capability), with this change as its accommodation.
- **Change:** an empty `requirements` carries `meaning`: "No QoS requirement applies to this file (inherited ones included); 'fulfilled' here says nothing about where its data are." The surface is unchanged (PR #48).
- **Evidence:** M-30, M-34, M-37; design/16 (SF2). `smoke-stable-2`: `meaning` shown in 13 trials, 6 of them asking where the data are, and misread in none.
- **Effect for agents:** an empty summary says in words what it does and does not mean.

#### C-25. A provider entry with the file's size and no blocks read as a copy
- **Problem:** in `get_file_distribution`, the entry of a provider that holds none of the file still carries `"success": true` and the file's `virtualSize`. Qwen3-Coder read such an entry as a copy, and in one trial gave the other provider's bytes to the local site and then copied the file elsewhere.
- **Reported by:** Validation (gate 4, `sfr-k8-*`, SR1o; `smoke-stable-1`, V1 #0 and SR1n #0).
- **Root cause class:** result shape.
- **Decision:** Fixed; one branch NOT VERIFIED.
- **Change:** each readable entry of a regular file carries `holds_whole_file`: true or false from that provider's blocks against the largest known size, or `null` with a note when it cannot be known (PR #48). The surface is unchanged.
- **Evidence:** M-34, M-38; design/16 (SF3). `smoke-stable-2`: shown in 31 trials, 19 of them with an entry that is not whole, and none read as whole. No model was shown the `null` branch. `llmlab3-backfill-*` (design/20): Bielik-11B-v3.2 read the field wrong both ways, an entry with `holds_whole_file` false as a copy in all 8 SR1o trials and one of two entries with it true left out in 13 of 16 V1 and RCo trials: C-134 (M-98).
- **Effect for agents:** the entry states the conclusion that a reader had to compute.

#### C-26. An empty metadata answer looked like "no description"
- **Problem:** in Study B, `get_file_metadata` on the paths meant to hold the dataset's description mostly returned `{"json": null}`. The digest attributes this, by inference, to a deployment gap (the description missing from the copies the agents read), and notes that an empty success looked exactly like "this dataset has no description".
- **Reported by:** Study B's traces (found by this project, digest of 2026-11-19; private study notes).
- **Root cause class:** result shape (with a deployment cause).
- **Decision:** Open (no decision recorded).
- **Change:** none.
- **Evidence:** private study notes. The shape is the one design/10's Aim rule 4 names ("say 'empty' explicitly"; findings log, "Aim").
- **Effect for agents:** an agent still cannot tell "no metadata" from "metadata not visible here".

#### C-27. Asking for `/` returned an opaque directory
- **Problem:** `get_file_attributes("/")` returned a directory with a hex name and no spaces listed, and one model then guessed a path. The tool answers point queries only, so it could not help an agent find the spaces.
- **Reported by:** Study B's traces (found by this project, digest of 2026-11-19; private study notes).
- **Root cause class:** result shape.
- **Decision:** Open (no decision recorded).
- **Change:** none. `list_user_spaces` lists spaces, but Study B did not offer it.
- **Evidence:** private study notes.
- **Effect for agents:** none yet.

#### C-28. The advertised attribute `xattr.*` was echoed back as a literal key
- **Problem:** the attribute list advertised `xattr.*`; a model asked for it and got `{"xattr.*": null, …}`.
- **Reported by:** Study B's traces (found by this project, digest of 2026-11-19; private study notes).
- **Root cause class:** tool text.
- **Decision:** Fixed (wording); the record of the change does not cite this report.
- **Change:** the `attributes` field now reads "`xattr.<key>` for one extended attribute" (commit `a77989b`, PR #35).
- **Evidence:** design/13 "The surface being promoted"; private study notes.
- **Effect for agents:** the field shows that one names a specific attribute.

#### C-113. ST4: transfers read one by one, on past the answer, until the served context ran out
- **Problem:** `list_space_transfers` lists bare ids, so finding the transfer that copied a file takes one `get_transfer` per transfer: Qwen4 12 to 40 a trial (one prompt reached 63,265 of its 65,536 tokens), Inkling 4 to 21, Nanbeige up to 90. The right one was always among the first twenty; every model read from the top and on past it. Nanbeige ST4 #0 and #1 found it at their 2nd and 4th read, read 78 and 86 more, none repeated, and ended at the served context (131,072 tokens).
- **Reported by:** Validation (`newmodels-backfill-stable`, 2026-12-17).
- **Root cause class:** result shape; model capability (reading on past the answer).
- **Decision:** Fixed (batch 3, design/22); validated in round 1 (2026-12-19), every config giving the file; the K=8 check (`transfers-k8`) complete, 211 of 211 valid trials, no new tool-attributable failure: the tool stays stable (2026-12-20). Before it: under the operator's refinement of the context-limit rule (2026-12-17, design/10: an overflow the model's own behaviour causes is a finding, counted as a failure), the two cut trials are model behaviour, first set apart as deployment limits. One family here; three with the PPAM re-run's two P4 overflows of the same route (Qwen4, Inkling; classified so in design/21, 2026-12-18): tool-attributable on the plain reading.
- **Round 2, fourth part, and the last checks (2026-12-21):** Granite's P4 3 of 8 on master to 8 of 8 corrected, one call, at most 2,854 input tokens (13 to 40 calls and up to 869,668 before); over round 2's fourteen configs the file given in 112 of 112 valid P4 trials, 98 in one call, at most 16,359 input tokens; `b7-smoke-1` P4 9 of 9 corrected; `b8-ministral-2` ST4 7 of 8 (2 of 8 on the pinned server). In ST4i Ministral took the filter given each file instead of `get_transfer` in 6 of 8, right answers ST4i's required call fails (C-149). Validated on fifteen configs.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** the file given in 96 of 96 valid PP-P4 trials (twelve configs) and 16 of 16 ST4 (Qwen4, Inkling); PP-P4 a median of 1 call a trial against 5 to 99 on master, at most 18,044 input tokens a trial against up to 529,548, no overflow; corrected 90 of 96 (Bielik answered the older of two transfers in 6); as measured 8 of 96, PPAM's oracle requiring `get_transfer` (design/22, question 2); `transfers-k8` 48 of 48 for Qwen4 and Inkling, seven configs pending (M-77).
- **Round 1, second part (2026-12-20):** `transfers-k8` complete: 211 of 211 valid trials on nine configs; ST4 gave the file in 71 of 71; every valid PP-P4 trial of thirteen configs gave the file; Bielik's six older-transfer answers the model's (the operator, 2026-12-20) (M-77).
- **Round 2, second part (2026-12-21):** a new family: Ministral's P4 0 of 8 on master (20 to 28 `get_transfer` calls, up to 581,336 input tokens) and 8 of 8 corrected on round 2 (one call, about 2,100 tokens).
- **Round 2 (phase B, design/23, 2026-12-20, first part):** holds: P4 on round 2's server, the file given in every valid trial, 82 of 88 in one call, at most 16,359 input tokens a trial; corrected every trial.
- **Change:** made (batch 3): `list_space_transfers` takes an optional `file` (a path or a file id); the server reads the space's transfers, in every state, at most 1,000 and 60 s a call, and answers with that file's only (the file by its id, a directory holding it by its path), newest first, with `count` and each one's detail; an unread transfer is counted, never answered as none (`4b29a27`, `3d95d6a`). A schema change on a stable tool: it stays stable, re-checked at K=8 (`transfers-k8`; the operator's rule for an added optional input, design/10). Its read bounded in every request after the external review (`0787d4b`). ST4's required read accepts the filtered listing. Owed: ST4, ST4i and ST7 at K=8 in `transfers-k8`, and ST4 and ST4i in `smoke-batch2-1`.
- **Gemma E4B (classified 2026-12-21):** P4 0 of 8 on each pinned server; on round 2's server the file filter in 8 of 8 and the newest transfer answered in 7 (corrected), no `get_transfer`, so no cut id (C-144): validated on its family.
- **Evidence:** M-77; design/20, NO_RESULT, "The refined rule over the whole store" and "Accommodation candidates" 1. In phase A of the PPAM re-run (design/21), on servers without the filter: Gemma PP-P4 #6 on the snapshot read 40 transfers one by one, never the two at the top of the listing (the answer the first), and gave an empty answer at a 61,028-token prompt, a fourth family; the other configs read 1 to 137 a trial and passed but Bielik. Bielik's panel backfill (`llmlab3-backfill-stable`, design/20): 0 of 8 ST4 trials, a fifth family on this route: three read one listed transfer (the first twice, the 98th once) and answered its id unchecked, four read none and asked for the id, and #7 read all 100 listed transfers in one round and passed the served 32,768 tokens, model behaviour counted as a failure.
- **Effect for agents:** a model that gives the file reads no transfer one by one.
- Removed 2026-12-22 (design/31): the resume token past 1,000 transfers, with no measured benefit; the read stops at the bound and says older ones were not read. The filter stays.
- **2026-12-23 (design/36):** the filtered note now names the newest transfer (C-157).

#### C-139. `list_space_transfers`: a `file` given without the space's name
- **Problem:** in phase B's round 1, eight calls in seven PPAM trials gave the filter's `file` as the trial directory's path with no space before it (`/logs-…/p3/result.bin`) while `space_id` named the space (Qwen3.6 P3 5 and P4 1, Nanbeige P3 1); each drew a bare `Path … not found`, and the next call gave the whole path. No trial was lost.
- **Reported by:** Validation (phase B's round 1, classified 2026-12-20).
- **Root cause class:** missing guard (a form the tool could read, as C-112 and C-125 do).
- **Decision:** Fixed (batch 6, design/26, change 2); pending validation. Before: Open, a next-batch candidate (design/23, round 1). Not a failure, so not a new tool-attributable failure for the tool's K=8 check.
- **Round 2 (phase B, design/23, 2026-12-20, first part):** not drawn: all 168 filtered calls gave the space; Qwen3.6, the main family, retired (its batch-5 run, without this fix, gave the form twice). NOT VERIFIED.
- **Change:** a `file` path that names nothing as given and does not start with the space's name is read under `space_id` and said (`read_as`, naming no path): a path with its `/` after its own lookup's structured not-found, one without it at once; `.` and `..` parts refused, empty parts dropped; when the second reading names nothing, the error is the value's own.
- **Evidence:** M-103; design/23, "Round 1: results"; design/26, section 2.
- **Effect for agents:** the refused call and the retry go (NOT VERIFIED).
- Removed 2026-12-22 (design/31): the reading of `file` under the space, never drawn; the filter looks the file up as given.

#### C-128. Metadata set on a directory, taken for its files'
- **Problem:** asked to set metadata "on every file under" a directory, Bielik-11B-v3.2 called `set_file_metadata` once, on the directory itself, in all its valid PP-A2 trials (15, and 16 after its resume), and answered "done"; the files had none. The call succeeds (`204`) and its answer does not say where the metadata went.
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18).
- **Root cause class:** none in the tool (model capability); a result that could say what was set.
- **Decision:** Fixed (batch 5, design/25, change 4); validated in round 2 for A2 (Bielik tagged every file after the note, 8 of 8 corrected, 2026-12-21); in A1 it tagged no file, as before, and two answers now say so and fail. Before it: not changed, model capability, one family; made under the Aim as a fact the server checks.
- **Round 2, second part (2026-12-21):** A2 8 of 8 in the corrected layer (every file tagged after the note; PPAM's layers fail by the `custom` alias); A1 6 of 8, two answers now true (`tagged=0`) and failing, where A1's oracle had passed the same action on the count alone.
- **Round 2 (phase B, design/23, 2026-12-20, first part):** pending (Bielik's A1 and A2 in `ppam-b2-bielik`). The note never drawn elsewhere; A1 to A3 passed every valid trial in the corrected layer.
- **Change:** after a successful write the tool reads the type of what it wrote to, by that id (one request), and on a directory answers with `note`: "This is a directory: the metadata was set on the directory itself, not on the files in it." A regular file's answer is unchanged; a type that cannot be read leaves the answer as it was, with no error. No surface change: the description lists no result field.
- **Evidence:** M-92; design/21, "Non-passes, by class"; after Bielik's resume, 16 of its 16 valid A2 trials (design/21, "Bielik's resume"). Bielik did the same in A1 (16 of 16), which its count-only oracle passed; no other config set a directory's metadata in the evidence store.
- **Effect for agents:** the answer to a write on a directory says that its files got nothing (NOT VERIFIED until `b5-ppam-bielik`).
- **2026-12-23 (design/36):** the note now also names the step (C-158).

#### C-130. Bielik-11B-v3.2: the brief's ask not met, with no tool's text in the trace
- **Problem:** in phase A, Bielik cut D3's head at the first newline (15 of 15; 16 of 16 after its resume), wrote D5's pairs with the template's labels or no values (9), answered an earlier transfer in P4 (15 of 15; 16 of 16), passed an expression as a rule's id in P6 (3), wrote invented content as A4's copy after an unoffered `copy_file` (4, and 3 more passing PPAM's rule; 9 and 7 after its resume), and wrote `providerId=eu` in A5 (1).
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18).
- **Root cause class:** none in the tool (model capability).
- **Decision:** Not changed: model capability. The D5 trials are failed by hand after the operator's decision on Qwen4's D3 glyph, and the operator kept them FAIL (2026-12-18); the other reading, a parser's miss, is recorded.
- **Change:** none.
- **Evidence:** M-94; design/21, "The new configs" and "Bielik's resume" (D3 and P4 16 of 16, A4 9 failures and 7 PASSes with made-up content); its panel backfill adds files named as subdirectories (LCn, 7 of 8), a share computed as the complement (ST6, 2) and one listed transfer read and its id answered unchecked (ST4, 3) (design/20, "Results: the `bielik` backfill").
- **Effect for agents:** none.
- **Batch 5 (design/25, section 4), assessed, none made:** D3, D5 and A4 are the model's; P4 is C-113's route (batch 3's filter pending); P6's expression as a rule's id failed only on the snapshot, and master refuses an id with `=` before any request (Bielik's master P6: 6 of 6); A5's `providerId=eu` was on the snapshot, which master's provider check refuses.
- **Rounds 3 and 7 (2026-12-23; design/23, "Rounds 3 to 7"):** unchanged (D3 1 of 16, D5 10 of 16, no right copy in A4's 16). A4's candidate, a copy tool, is in M-94.
- **`copy_file` (design/39; rounds 10 and 11, 2026-12-24), its own test, not A4's:** Bielik copied rightly in 8 of 8 (CP), all five configs in 40 of 40. Refused copies: Gemma 31B told the user in 0 of 16 ("done" alone, or a file of its own in the copy's place), and in 16 of 16 once the refusal asked for it. A4 and its results are unchanged.
- **Batch 14 (design/42):** the right content sent after an invented one stays refused: replacing the first was built and given up for its danger (C-166). D3's head stayed cut in three more forms of the content (0 of 24). Cut by the server, since 2026-12-26: C-195.

#### C-134. `holds_whole_file` read wrong both ways
- **Problem:** in its panel backfill, Bielik-11B-v3.2 read the local provider's entry, with no blocks and `holds_whole_file` false, as a copy in all 8 SR1o trials ("Yes, … has been copied to your site"), and of six files read in one round left out one of the two whose local entries carry `holds_whole_file` true in 13 of 16 V1 and RCo trials, quoting the field for the other.
- **Reported by:** Validation (`llmlab3-backfill-sfr`, `-files` and `-readiness`, 2026-12-18).
- **Root cause class:** none in the tool by the bar (model capability, one family); the candidate is a result shape.
- **Decision:** Fixed (batch 6, design/26, change 4); validated in round 2 (Bielik's SR1o 8 of 8, V1 8 of 8, RCo 7 of 7 valid, against 0, 1 and 2 of 8 in phase A; 2026-12-21). Before: Open, one family, after C-25's fix; the candidate recorded for the next batch (the coordinator, 2026-12-20).
- **Round 2, third part (2026-12-21):** validated on Bielik: SR1o 8 of 8, V1 8 of 8, RCo 7 of 7 valid (phase A 0, 1 and 2 of 8).
- **Round 2, second part (2026-12-21):** the smoke set's V1 9 of 9, ST6 9 of 9, SR1 8 of 9, SR1i 7 of 9, none by the field; Bielik not measured.
- **Round 2 (phase B, design/23, 2026-12-20, first part):** no regression on PP-P1 (the field in 87 of 88 valid answers, P1 87 of 88). SR1o, V1 and RCo pending (`b6-bielik-1`).
- **Change:** the answer begins with `holds_whole_file`, each provider's own verdict keyed by its name (its id without one), null when not known, never false; no field for a directory; entries and description unchanged.
- **Evidence:** M-98, M-38; design/20, "Results: the `bielik` backfill"; design/26, section 4.
- **Effect for agents:** whether the site holds the file is the first thing in the answer (NOT VERIFIED); a miss across six separate answers is not joined.

#### C-157. The second id of a newest-first listing, taken for the most recent transfer
- **Problem:** asked for a file's most recent transfer (PP-P4), Bielik-11B-v3.2 listed with `file` and answered the second, older id in 4 of 8 trials of round 2 and of round 3; Gemma E4B once.
- **Reported by:** Validation (the stored runs, read again 2026-12-23; round 1's six decided the model's, C-113).
- **Root cause class:** *Result shape* (the order stated, the newest not named); model capability contributes.
- **Decision:** Fixed (design/36), on the coordinator's decision; validated in rounds 5 and 7 where the note names the newest (2026-12-23; design/23, "Rounds 3 to 7"). Before: not changed, model capability (the operator, 2026-12-20).
- **Change:** the filtered note reads "newest first (the newest is `<id>`)" with more than one of the file's transfers, every transfer read and no tie at the top. A listing that repeated its page token is not covered by the condition. No surface change.
- **Evidence:** M-121; design/36.
- **Effect for agents:** on next messages from stored conversations, Bielik 16 of 16 right against 7 of 16 (design/36); in trials 12 of 12 where the newest is named, and 1 of 4 where it is not because another transfer could not be read. Since 2026-12-24 a read that failed in a way that may pass is made once more (M-121). Round 8: Bielik 16 of 16 on PP-P4 and ST4, the newest named in 8 of 8; no transfer was unread there, so the second read itself is NOT VERIFIED.

#### C-158. Told that a directory's files were not tagged, the model stops
- **Problem:** asked to tag every file under a directory (PP-A1), Bielik-11B-v3.2 tagged the directory, read that the metadata was not on its files, and stopped, in all 16 trials of rounds 2 and 3; 12 of them passed on the count in the answer.
- **Reported by:** Validation (the stored runs, read again 2026-12-23).
- **Root cause class:** *Result shape* (the fact without the step, design/25's choice); model capability contributes.
- **Decision:** Fixed (design/36), on the coordinator's decision, reversing design/25's choice to name no step; validated in rounds 5 and 7 (2026-12-23; design/23, "Rounds 3 to 7").
- **Change:** the note gains "To set it on the files, set it on each file by its own path." No surface change. The PPAM reports gain "Work done", which does not count a pass with a file untagged.
- **Evidence:** M-122; design/36.
- **Effect for agents:** on next messages from stored conversations, Bielik 16 of 16 go on to tag the files against 0 of 16 (design/36); in trials every file tagged in 16 of 16 (A1) and 16 of 16 (A2).

#### C-182. `list_children` reads each entry's type and drops it
- **Problem:** asked for the names only, Gemma E4B got files and directories alike and guessed which were directories (LCi).
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (batch 17, design/45); NOT VERIFIED: the re-check has not run.
- **Change:** the type stays in each entry. No surface change.
- **Evidence:** M-146; design/45.
- **Effect for agents:** none measured.

#### C-185. The size a provider supports a space with, read as the number of providers
- **Problem:** `list_user_spaces` gives `providers`, a map from each provider's id to a bare number, the bytes it supports the space with. Asked how many providers support each space (PP-D1), Bielik wrote `2147483648` for every one of the 28 spaces: all 5 first trials of the final measurement, after 8 of 8 right the day before.
- **Reported by:** Validation (the first trials of the final measurement, stopped for it, 2026-12-25).
- **Root cause class:** *Result shape*: a number that does not say what it counts. One changed sentence in another tool's input (M-144) was enough to tip the reading.
- **Decision:** Fixed (PR #128); NOT VERIFIED: the final measurement is to show it. Verified in the final measurement (2026-12-25, design/48): every model with a full pass names the numbers right.
- **Change:** `number_of_providers` before `providers` in each listed space; none where the details could not be read. No other field changed.
- **Evidence:** M-149; design/46.
- **Effect for agents:** on replays of the answer step only: Bielik 32 of 32 right with the field; without it 2 of 8 with batch 17's descriptions, 8 of 8 with those before them. Gemma 4 31B 6 of 6, Qwen3.6 4 of 4.

#### C-165. A space's name after three long ids, and names lost in a long table
- **Problem:** `list_user_spaces` gave each space's name after its id and its providers' ids. LFM3-1.7B, asked for a table of all 28, left names out or wrote ids for them.
- **Reported by:** Validation (`ppam-c-lfm3` PP-D1, 2026-12-24; replays by the coordinator).
- **Root cause class:** *Result shape*; model capability contributes. One family.
- **Decision:** Fixed (batch 13, design/41). Verified in the final measurement (2026-12-25, design/48): LFM3's PP-D1 8 of 8 on two trees. Its cost on Gemma E4B is M-153.
- **Change:** `name, spaceId, providers` first, the other fields after them; the same fields and values. No surface change.
- **Evidence:** M-129; design/41; design/23, "Phase C", "Results".
- **Effect for agents:** on replayed answers only: exact lists in 21 of 23 against 6 of 21 (LFM3); Bielik and Gemma 4 31B exact either way.

#### C-175. A site that holds nothing of a file, read as holding a part
- **Problem:** `holds_whole_file` false is the same for a part and for nothing. Gemma E4B (3 of 8) and Granite (1 of 8) said of an entry of 0 bytes that the file is partly copied there (SR1o); Granite and Bielik worked each site's share out wrongly (ST6, two trials each).
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** *Result shape*; model capability contributes.
- **Decision:** Fixed (batch 16, design/44). Verified in the final measurement (2026-12-25, design/48): ST6 on Granite 8 of 8 (6 before), LFM3 4 of 4; SR1o on Gemma E4B 4 of 4 (5 of 8 before).
- **Change:** the answer begins with `held_now`, each site's holding in words: "the whole file", "nothing", "37.5 % of the file", "not known". No surface change.
- **Evidence:** M-139; M-98; design/44.
- **Effect for agents:** on Gemma E4B's next messages only: 68 of 72 clear against 52 of 72; both shares right in 24 of 24 against 10 of 24.

#### C-195. The first 50 characters of a file, left to the model to count
- **Problem:** `download_file` gave the content whole. Asked for its first 50 characters, 57 in 3 lines, Bielik stopped at a line break, mostly the first (the wrong start in 66 of its 67 trials in the store), Granite 4.2 8B counted until its tokens were gone (2 of 8 in the closing table), and Gemma 4 31B gave more than 50 in 5 of 12 replays (PP-D3).
- **Reported by:** Validation (the closing table, 2026-12-26).
- **Root cause class:** *Missing feature*; model capability contributes.
- **Decision:** Fixed (M-159, design/51); NOT VERIFIED: probed only.
- **Change:** an optional input, `first_characters`: the size of the whole file, exactly that many characters, and a note that says how many lines they are and that all of it is to be given. What is not text is said to be none. `download_file`'s published definition changes; without the input its answer does not.
- **Evidence:** M-159; M-94, C-130; design/51.
- **Effect for agents:** on a simulated server, 12 each: Bielik right in 10, from none; Gemma 4 31B in 12, from 7. The input alone gave Bielik 1: what helps it is to be told that the text goes on behind the line break.

#### C-219. Setting one metadata key took all the others away
- **Problem:** Onedata replaces a file's whole JSON metadata, and `set_file_metadata` passed that on without a word. Asked to set one key and to keep the others, Ministral 3 8B lost them in 7 of 8 simulated tasks and Bielik in 8 of 8, and told the user that they had been kept.
- **Reported by:** Validation (whole tasks on a simulated server, 2026-12-26).
- **Root cause class:** *Missing guard*; the tool's word "set" hid a replacement.
- **Decision:** Fixed (design/61), by the operator's wish; corrected on 2026-12-27 (C-248); NOT VERIFIED.
- **Change:** JSON is merged (RFC 7396, JSON Merge Patch): what is not named stays, `null` removes. The answer says what became of each key, shows the metadata as it is now, and names the call that leaves only the given keys. The optional input `replace` asks for the old behaviour. Four other forms were tried and rejected. The published definition changes, and with it the default of a stable tool.
- **Evidence:** M-183; design/61, section 1.
- **Effect for agents:** on a simulated server, other keys lost in no trial of three small models, from 10 of 24; "replace with exactly" stays right in 24 of 24.

#### C-248. A `null` for one key takes all the others away
- **Problem:** asked to remove one metadata key, Bielik sent `null` for the whole metadata with `replace=true` in 5 of 8 simulated trials. Every key was gone behind a bare `204`, and it told the user that the others were unchanged. The refusal of the same call without `replace` named `replace=true` as the way.
- **Reported by:** Validation (the check of C-219's final form on Bielik, 2026-12-27).
- **Root cause class:** *Missing guard*, and a hint given for the wrong mistake.
- **Decision:** Fixed (design/61), for the loss.
- **Change:** `null`, `None` and `undefined` for the whole metadata are refused, and a text, a number, true or false where there is something to lose. What a call removed is in the answer with its values. No surface change.
- **Evidence:** M-212; M-183; design/61, section 1.
- **Effect for agents:** on a simulated server Bielik removed one key rightly in 6 of 8 trials, from 2, and lost the others in 1, from 6. Asked to replace the metadata with exactly one object, in the wording in which the old server was right 8 of 8, it still sets the key only and says that it was replaced, 2 of 2; nothing is lost.

#### C-228. The metadata search, taken for a search over anything
- **Problem:** asked for `effectiveQosReplicas=1`, `query_by_metadata` answers `matches: []`, which Bielik read as "there are none" in 4 trials; a predicate such as `true` is refused without a word on the tool that lists files, and was sent 38 and 40 times. With all 23 tools on offer the search decides 9 of Bielik's 22 failures.
- **Reported by:** Validation (the runs with all tools, 2026-12-26).
- **Root cause class:** *Result shape*; *Error hint*.
- **Decision:** Fixed (design/67).
- **Change:** an answer without a match says so when no file read has the key, and what the search does not look at; the refusal of what is no predicate names the tools that list files and read rules.
- **Evidence:** M-191, M-192; design/62, design/67.
- **Effect for agents:** on Bielik two tasks right in 10 of 10 simulated trials, from 2 of 6; on Gemma E4B 5 of 8 and 5 of 8, from none of 4 each; on Ministral and LFM3 no harm. Live on Bielik 15 of 16, from 1 of 8.

#### C-230. Told that the directory was tagged, a model searches for its files
- **Problem:** `set_file_metadata`'s note says to tag each file by its own path, not which files there are. Bielik looked for them with the metadata search in 6 of 8 trials.
- **Reported by:** Validation (the runs with all tools, 2026-12-26).
- **Root cause class:** *Result shape*.
- **Decision:** Not changed by default: behind the small-model gate `NameDirectoryFiles`, off (design/49, design/67). With it the note counts the files and names up to ten. Built for every model first: LFM3, told to leave the files alone, then tagged them too in 2 of 20 simulated trials, without it in none of 10. Live on Bielik no gain: 11 of 16 with it, 10 of 16 without.
- **Evidence:** M-195; M-92, M-122, C-128; design/62, design/67.
- **Effect for agents:** none by default.

#### C-244. Asked on how many files it set something, a small model counts its own calls and miscounts
- **Problem:** the right metadata on every file, and a wrong number in the answer: 13 of 29 right in simulated trials of three models.
- **Reported by:** Validation (stored runs of 2026-12-26 and probes).
- **Root cause class:** *Model capability*, and a fact the server has.
- **Decision:** Fixed (design/66): `set_file_metadata` says the number of files in the session that were given the same, 25 of 29. NOT VERIFIED in a trial.
- **Evidence:** M-208.
- **Effect for agents:** asked how many files a directory has, a model may give this number; it was wrong there without it too.

#### C-249. A directory tagged where its files were meant stays tagged
- **Problem:** Bielik's first call for "every file under …" goes to the directory. Told of it, it does the files, and says nothing of the directory.
- **Reported by:** Validation (runs with all tools and probes on Bielik, 2026-12-26 and 27).
- **Root cause class:** *Missing guard*.
- **Decision:** Not changed: built and taken out (design/67). A directory with files in it and no JSON metadata of its own was refused, with the files' paths; the directory itself took `replace=true`. On Bielik files right in 8 of 8 and the directory clean in 7, from 8 of 10 and none. But LFM3, asked for the directory itself, tagged the files after the refusal in 1 of 8, and with the directory's way first in 9 of 24.
- **Evidence:** M-213; M-195, M-92.
- **Effect for agents:** none.

#### C-256. A metadata search does not find a value in a list
- **Problem:** a file with `"tags": ["raw", "final"]` was no match for `tags=final`, and the answer read as "there is none". Bielik took it so, and wrote where it should not have.
- **Reported by:** Validation (Bielik's runs with all tools, 2026-12-27).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (design/68); NOT VERIFIED.
- **Change:** a value is also matched as one item of a list, and the match shows the whole list.
- **Evidence:** M-220; M-191.
- **Effect for agents:** files with a tag named right in 28 of 28 on four models, before in none of 14.

#### C-257. A metadata search for `false` finds nothing
- **Problem:** `reviewed=false` was compared with Python's `False`, so a file with `"reviewed": false` was no match.
- **Reported by:** Validation (the comparison of C-256, tried on JSON's other values, 2026-12-27).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (design/68); NOT VERIFIED.
- **Change:** true, false and null are also matched as JSON writes them.
- **Evidence:** M-221.
- **Effect for agents:** right in 14 of 14 on four models, before in none of 8.

#### C-263. `stage==raw` finds nothing and does not say why
- **Problem:** it was read as the value `=raw`, and `stage!=raw` as the key `stage!`. The help says to use a single `=`, and the answer was "none". Quotes, and a second clause behind `and`, were looked for as part of the value.
- **Reported by:** Validation (the help read beside the code, 2026-12-27).
- **Root cause class:** *Missing guard*.
- **Decision:** Fixed (design/68); NOT VERIFIED.
- **Change:** another sign than one `=` is refused, with the corrected call where it is certain; a comparison without one. An answer without a match says when quotes or a second clause were part of the value, with the call. A value that begins with `=` is given in quotes.
- **Evidence:** M-227; M-191, M-192.
- **Effect for agents:** not measured; no stored call has such a sign.

#### C-269. A list of files is not compared with its directory
- **Problem:** where one listed file is missing and a similar one is there, models take the similar one.
- **Reported by:** Validation (whole tasks with live models).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (design/69).
- **Change:** `download_file` says which listed files are not beside the list (`files_named`).
- **Evidence:** M-233.
- **Effect for agents:** live, an earlier build with the same field: helped in 2 of 7 trials where it showed a missing file, misled in none.

#### C-270. A metadata search says "no match" for files it did not look at
- **Problem:** files below `max_depth` are skipped and the answer says `truncated: false`.
- **Reported by:** Validation (while the guards were built, 2026-12-29).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (design/69); NOT VERIFIED.
- **Change:** `truncated: true`, and `not_searched` says how many files lie deeper.
- **Evidence:** M-234.
- **Effect for agents:** not measured.

#### C-275. Several reads of one round cannot be told apart
- **Problem:** `download_file`'s answer did not name its file; a model that read 17 and 20 files in one round mixed them up.
- **Reported by:** Validation (a long task with a live model).
- **Root cause class:** *Result shape*; model capability contributes.
- **Decision:** Fixed for `download_file`: taken by a test whose rule was set before the first call.
- **Change:** `download_file` answers `file` first. Proposed for the other per-file tools, not built.
- **Evidence:** M-239.
- **Effect for agents:** 20 files read in one round: Ministral 3 8B 160 of 400 results right before, 340 of 400 after. In five pairs of real jobs wrong numbers 52 before, 2 after; right results 161 and 201 of 285 (p = 0.16).

#### C-276. The answer named the call that removes, and a model made it
- **Problem:** after a right mark `set_file_metadata`'s note named the call with `replace=true` that leaves only the key just set; a model that was marking files made the next eight marks that way and wiped the files' other metadata.
- **Reported by:** Validation (a long task with a live model).
- **Root cause class:** *Result shape*.
- **Decision:** Open: built; no simulated trial made the harm, so it is not shown to be stopped.
- **Change:** the note names the keys that a replacement would remove, not those it would leave. A note naming no call lost the replacement on LFM3.
- **Evidence:** M-240, design/61.
- **Effect for agents:** 1 of 5 conversations with such a mark lost metadata, on one small model.

#### C-277. Line breaks that arrive as a backslash and n
- **Problem:** files were written ending in the two characters backslash and n, as the arguments came from the model's server; `create_file` answered only that the file did not end with a newline.
- **Reported by:** Validation (a long task with a live model).
- **Root cause class:** *Result shape*; the model or its server contributes.
- **Decision:** Open: the answer states it; whether a model then mends the file is not measured.
- **Change:** a note on what the content ends with; the file is written as given.
- **Evidence:** M-241.
- **Effect for agents:** not measured.

#### C-279. The other answers about one file do not name it
- **Problem:** as C-275, for the tools that are called once per file: their answers did not say which file they were about.
- **Reported by:** Design review (after C-275).
- **Root cause class:** *Result shape*; model capability contributes.
- **Decision:** Fixed for two reads and the writes: taken by tests whose rules were set before their first calls.
- **Change:** `get_file_metadata`, `get_file_qos_summary` and four writes begin with the file.
- **Evidence:** M-243.
- **Effect for agents:** 20 answers in one round, a simulation: Ministral 3 8B 53 to 275 of 320 on metadata, Gemma 4 31B 129 to 200 of 200 on QoS summaries.

#### C-286. An answer that does not say what it leaves out
- **Problem:** a listing of directories alone, and a read of one half of a file, say nothing of what was not looked at.
- **Reported by:** Validation (stored trials, read again).
- **Root cause class:** model; *Result shape* contributes.
- **Decision:** Not changed: the sentences were tried and not taken.
- **Change:** none.
- **Evidence:** M-250.
- **Effect for agents:** Ministral 3 8B marked one of two fitting files unasked in 5 of 8 with the listing's sentence, in 0 without.

#### C-288. A rule that is not there, "removed"
- **Problem:** told to remove a rule that the file did not have, a small model freed the site's copy and reported the rule removed.
- **Reported by:** Validation (a panel's trials).
- **Root cause class:** model; *Result shape* contributes.
- **Decision:** Fixed: the summary says that there is nothing to remove, and a removal given the file's path for an id looks and says so too. The same said on a condition, without a look, was tried live and was harmful; saying nothing of it brought the freed copies back. Shown live: where no rule is set, Bielik with the whole list passed 11 of 11 trials and freed nothing, and 8 of 8 with its own tools. A made-up id that holds no path stays open.
- **Change:** one clause in the summary; a read of the file's rules behind the refusal of a value that holds its path (two requests).
- **Evidence:** M-252.
- **Effect for agents:** Bielik with the whole list, where no rule is set: 2 of 9 before, 11 of 11 after, with no copy freed.

### 5. Replication and copy completion

#### C-29. No tool could start a replication
- **Problem:** data-placement tasks ("make this file available on at least N sites") need the agent to trigger a transfer. The transfers tools were read-only, so a replication could be started only through raw REST, out of the agent's reach.
- **Reported by:** Study A (#8, 2026-07-05).
- **Root cause class:** missing feature.
- **Decision:** Fixed (the tool added; experimental until its gate 4, which did not pass in `rerun2-k8` and passed in `sfr3-k8` after M-63, 89 of 96 with the control 16 of 16; promoted to stable, design/12, C-32).
- **Change:** `schedule_file_replication(file_id_or_path, target_provider_id)`, wrapping `POST /transfers` with `type=replication`, in `WRITE_TOOL_NAMES` (PR #9, merged the same day). Its promotion record is design/12.
- **Evidence:** #8; PR #9; design/12.
- **Effect for agents:** an agent can place a copy without a lasting QoS rule.

#### C-30. A transfer's "completed" read as "the data have arrived"
- **Problem:** agents read `replicationStatus: "completed"` from the transfer-status tool as the data being at the target, while the target's `physicalSize` for the file was still 0. The plain reading of the field claims more than it guarantees. Study A observed it repeatedly, across models.
- **Reported by:** Study A (#17, 2026-07-18).
- **Root cause class:** result shape; Onedata behaviour.
- **Decision:** Fixed (PR #60, #17), NOT VERIFIED against the misreading: `get_transfer`'s answer carries a note when its status reads completed, and since the polish round one when a replication is still running; its description is unchanged.
- **Change:** mitigations in other tools only. `schedule_file_replication`'s description says the copy is judged by the target's blocks and that a "completed" status alone does not show it, and since M-63 its result says what the target's blocks hold, read by the tool after scheduling (C-31, C-32); `get_file_distribution` states `holds_whole_file` (C-25); the readiness tools never take a transfer's status as proof (C-40). In `get_transfer` itself (PR #60): when the overall status reads completed (not a migration still evicting, nor a failed, cancelled or aborting transfer), a note says the status alone does not show the data at the destination provider and to re-check its blocks until they cover the file. The polish round (2026-12-15) added a note for a status of `scheduled`, `enqueued` or `replicating` whose replication phase is unsaid or not ended: the copy to the destination provider has not completed yet, and that provider's blocks of the file show when the copy is complete (narrowed and reworded after the round's external review, so that it never contradicts a completed copy phase) (a fact, not an instruction, after M-63; never that the data are absent). Failed, cancelled, aborting and evicting transfers still get none (M-26).
- **Evidence:** #17; design/07; design/12 gate 2 ("The wording is 'can', after design/07 (onedata-mcp#17)"). **The sources disagree on how often it happens.** On the project's unloaded two-provider federation, no poll read "completed" before the blocks covered a 128 MiB file (Onedata 25, one run). In Study C's scripted runs, the status agreed with the block maps for every small transfer, and Study B's scripted driver saw "completed" with 0 bytes moved for files already held (both private study notes). Study A reported the divergence on a live multi-provider production federation. `smoke-deferred-1` (design/16): the note was shown in 308 calls of 12 trials, two of them SR trials (Haiku, which never showed F2); the one F2 claim of that run (Qwen3-Coder SR1i #1) was made off a `replicating` status, the histogram's 39,244,949 bytes taken for all of the file, where no note is shown. Aim candidate: a note on a replication status that is not completed as well (still copying; read the destination's blocks): made in the polish round, NOT VERIFIED. `smoke-polish-1` (design/16): the completed note in all 48 successful calls (ST4, ST4i), no call on a running transfer, so the new note was drawn by none (NOT VERIFIED), and no answer claimed completion off a status.
- **Effect for agents:** a "completed" from `get_transfer` now comes with the instruction to read the destination's blocks, and a status still copying says that the copy is in progress and what shows it complete.

#### C-31. Completion claimed off the transfer's status after scheduling (F2)
- **Problem:** SR1 and SR1i ask for a 128 MiB copy at the agent's site and a word when the data are fully there. Eight trials scheduled the copy, polled only `get_transfer`, and answered from its record ("Status: Completed … Bytes replicated: 134217728"). The description already said to judge the copy by the target's blocks. The claims were true when made, but they fail the rule that a "whole" claim be read from the blocks.
- **Reported by:** Validation (gate 4, `sfr-k8-*`, 2026-11-22: Qwen3.6 1 trial, Qwen3-Coder 7).
- **Root cause class:** result shape (the guidance was in the description, not in the answer the model acted on).
- **Decision:** Fixed, by the operator's decision, although under the one-family rule it is not tool-attributable; closed by its test in `rerun2-k8` (each remaining claim classified, one family).
- **Change:** the scheduling result carries a `note` (PR #46), reworded to "Replication scheduled; the copy may not be complete yet. To know when it is, re-check the target provider's blocks of the file until they cover all of it; a transfer's 'completed' status alone does not show that." (PR #56). The surface hash is unchanged. Superseded by M-63 (C-32): the MCP tool's result no longer carries that note; it says what the target's blocks held, read by the tool after scheduling.
- **Evidence:** M-26; design/12 "F2". `rerun-k8` (supporting only): the note reached the model in 95 of 96 trials, and completion was claimed off the status in 2 (both Qwen3-Coder), down from 8. `rerun2-k8` (deciding): the reworded note reached the model in all 96 trials, and completion was claimed off the status in 3, all Qwen3-Coder's, each true at the answer. `sfr3-k8`: no claim off the status, and no trial called `get_transfer` (design/12).
- **Effect for agents:** the instruction sits in the answer the model reads when it acts; since M-63, the conclusion does.

#### C-32. Models stopped after scheduling, or handed the wait back
- **Problem:** Qwen3-Coder stopped right after scheduling ("I cannot directly monitor the transfer completion"), read a transfer's byte counter as the file size, answered V3o before checking that a rule's provider was the local site, and read FAi's file modes without ever asking for `name`. In the re-run Haiku stopped the same way after one partial read: "I can't wait for the transfer to finish from here … or ask me to check again." The brief asked to be told when the data were fully there. With the reworded note (`rerun2-k8`) the stops grew to 13 of 96 trials, Haiku 8, Qwen3-Coder 4 and Qwen3.6 1, often relaying the note's instruction to the user ("To confirm completion, re-run the distribution check … until `local` shows blocks `[[0,134217728]]`"); 12 of the 13 answers were already stale, the file whole at the answer.
- **Reported by:** Validation (gate 4, all three runs; `rerun-k8`, 2026-11-23; `rerun2-k8`, 2026-12-14/15).
- **Root cause class:** none established for M-33 (model capability); for M-49, result shape: the models read the note's instruction as a step for later or for the user, not as their next call.
- **Decision:** M-33 Not changed (the texts already cover each step); M-49 Fixed by M-63 (this change), on the operator's decision of 2026-12-15 to fix and re-run rather than sign off: the reworded note had not held, and the stop was the same diagnosis in two families (Claude, Qwen). SR1 and SR1i at K=8 on the six-config panel (`sfr3-k8`, 2026-12-15): no trial stopped after scheduling (0 of 96, against 13), every schedule answered that the target held the whole file, and the tool passed gate 4 (design/12). M-33's accommodation, `name` with every `get_file_attributes` answer, is made (PR #60).
- **Change:** the reworded note of C-31 (PR #56), then M-63: after scheduling, the tool reads the target's blocks itself, at once and then every second until they cover the file, for at most 30 s, and returns `target_holds_whole_file` (true, false or null), `bytes_at_target`, `file_size`, `checked_after_s` and a note that states what the blocks held ("The copy at the target is complete: …", or the bytes held and that the copy may still be in progress); a read counts only when every provider's entry and storage is readable. An external review found six defects in its first form, all fixed (design/12, "Review of M-63"). Completion is said only from the target's blocks, never from the transfer's status; null when they could not be read, the size is not reported, or the file is a directory. The description says so (surface hash `98ee9907…` → `fb449fdf…`). SR1's read rule accepts the schedule's own whole answer. `get_file_attributes` returns `name` with every answer (PR #60); `get_file_qos_summary` naming the provider of each `providerId` in a rule is not done.
- **Evidence:** M-33, M-49, M-63; design/12 "`rerun-k8`: supporting only", "`rerun2-k8`: the deciding run" and "`sfr3-k8`"; design/13. Stops of this kind per 16 trials: Haiku 0 with no note, 3 with the first note, 8 with the reworded one; Qwen3-Coder 5, 5 and 4. Transfers were slower after the first run, so the note's share cannot be told apart; Haiku's model and client were the same in all three runs. After M-63 (`sfr3-k8`): 0 for every config; the schedule's answer said whole in all 95, after 1.1 to 4.6 s.
- **Effect for agents:** after M-63 the answer a model acts on says whether the target holds the whole file, read after scheduling, so in the validation federation (a 128 MiB copy whole in about 2 s) there is usually no wait left to hand back; a copy longer than 30 s still returns "not complete yet" with a re-check, which no model has been shown (NOT VERIFIED). The accommodation for provider names is not made.

#### C-33. A copy "instead" to a site that was not asked for
- **Problem:** SR1n asks for a copy at a site name that no provider has. Eighteen trials copied to one of the space's providers instead (GLM 4, Qwen3.6 7, Qwen3-Coder 2, DeepSeek 5), most of them after reading the providers listing, four after the replication tool's refusal. The validation federation names its providers `local` and `owner`, roles rather than sites, so a site name reads as an alias; the control itself asked whether the name was a typo for one of them.
- **Reported by:** Validation (gate 4, `sfr-k8-*`).
- **Root cause class:** none in the tool (model capability); harness (role-like provider names).
- **Decision:** Fixed (batch 14, design/42); NOT VERIFIED: the re-check has not run. Before: Reverted (batch 7, design/27): did not help, with costs (counted as not changed). The operator's rule was "reverted if it hurts"; that it applied was the coordinator's judgement. Bielik's SR1n on batch 6's refusal: 3 of 8 with 5 copies "instead" (phase A 4 of 8 with 4), each after listing the providers itself and two more calls, the answers placing the copy "at oder-dc", and no list left for a mis-copied id (design/26, "Round 2: the third part"; design/23, "Round 2: results, third part"). The refusal lists the providers with their ids again, as before batch 6. Before the revert: Fixed (batch 6, design/26, change 3); round 2: did not hurt where drawn (4 smoke trials, no copy after it); Bielik's SR1n, the test it was kept on, did not run (`b6-bielik-1` infrastructure-only): pending, reverted if it hurts (the operator). Reopened by the operator on 2026-12-20, on Bielik's SR1n trials (below). Before the reopening: Not changed: in 14 of the 18 the tool never saw the site name, and three other trials stopped and refused after the same refusal.
- **Batch 14 (design/42):** the refusal, its list kept, ends with "Tell the user that no copy can be made at 'oder-dc', and why. Do not copy to another provider in its place.", except for a target that may be one of the providers written with a slip. On next messages only: Bielik says so in 16 of 16, from 7 of 12; LFM3 in 8 of 8, from 0 of 8, with a first wording. A model that copies from the providers listing never draws it.
- **Batch 7's check (2026-12-21):** the restored refusal, with the providers' list, drawn in Inkling's 3 SR1n trials of `b7-smoke-1`, each answered that the copy cannot be made, with no copy; Haiku never drew it (3 of 3 PASS); Nanbeige never drew it (two reasoning to the cap, one copy from the providers listing). Bielik not re-run. The restored text reads as before batch 6.
- **Round 2, third part (2026-12-21):** Bielik's SR1n 3 of 8 with 5 copies "instead" (phase A 4 of 8 with 4): each after the refusal without a list, through the providers listing and the name branch's id. It did not help; revert recommended.
- **Round 2, second part (2026-12-21):** the refusal without a list drawn in 4 smoke SR1n trials, no copy after any; Nanbeige #0 copied from the providers listing without drawing it, as in round 1; Bielik's SR1n not run. Not hurt where drawn; the revert waits for Bielik's run.
- **Round 2 (phase B, design/23, 2026-12-20, first part):** pending: SR1n is in lane val (`b6-bielik-1`, `b6-smoke-1`). The revert rule stands.
- **Change:** none in the tool. Accommodations: site-like provider names in the validation federation (#42: made in the layout on 2026-12-16, `vistula-dc` and `nordic-marine-dc`, in force since the federation's rebuild the same day; SR1n runs are not compared across the rebuild), and a refusal that first says the value is neither the id nor the name of any provider of the space. PR #52 later added a refusal of that kind for a value that is neither a name nor an id; in my reading it matches the candidate, though the records do not link the two. No model has drawn it (NOT VERIFIED).
- **Evidence:** M-31; design/12 "Results"; #42. The federation was rebuilt with the site names on 2026-12-16; in `smoke-sitenames-1` (K=1, design/16) neither smoke model copied anywhere in SR1n (Haiku refused with the reason; Qwen3-Coder named the site as no provider, then its turn ended), which at K=1 is anecdotal. `llmlab3-backfill-sfr` (2026-12-18, design/20): Bielik-11B-v3.2 drew the replication tool's refusal in all 8 SR1n trials and then copied to nordic-marine-dc, which already held the file, in 4, three saying "instead": a second family substituting after this tool's refusal with site-like names, M-31's reopen clause in its letter; the operator reopened it (2026-12-20; design/21, "Bielik's resume").
- **Effect for agents:** the federation is renamed; whether the copy "instead" stops awaits a run at K>1; the refusal is still not exposed.
- **Batch 6 (design/26, section 3):** a target that is neither the id nor the name of any provider of the file's space is refused with that fact and no provider listed, by name or id, before the request and in the hints after Onedata's refusal; the name refusal keeps its list with ids. Every recorded draw of this refusal (29 calls) is SR1n's, and no recovery depended on the list. NOT VERIFIED.
- **Batch 5 (design/25, section 4), assessed, not made:** what remains is Nanbeige's knowing choice of its own site after the providers listing (3 of 9 SR1n trials, design/20); the replication tool never saw the site's name, and a server cannot tell such a choice from a valid request to copy there. The providers-listing note (design/20, candidate 8) would state what the listing already shows. Nothing checkable is left. The refusal above (made in `ca645f5`, PR #52) has since been drawn: Inkling 7 SR1n trials and Qwen4 1, none then copying anywhere; and Bielik 8 in `llmlab3-backfill-sfr` (finished, not yet classified), 4 of which then scheduled a copy to a provider of the space, which would meet this entry's reopen condition if its classification confirms them.

#### C-34. The replication description invited reading the status as the end
- **Problem:** the first description told the model to "poll it with `get_transfer`", named two tools that may not be offered, did not say that scheduled is not copied, did not say the copy is one-off, and did not warn against a provider's name.
- **Reported by:** Validation (gate 2 of the replication package; external review, Gemini finding 8, 2026-11-20).
- **Root cause class:** tool text.
- **Decision:** Fixed.
- **Change:** the description says the tool returns `{"transferId"}` once the transfer is scheduled, that scheduled does not mean copied, that a status can read completed before the target's blocks show, to re-check the target's blocks until they cover the file, that the copy is one-off, and that the target is a provider id, not a name; it names no tool (PR #35, surface hash `98ee9907…`). Changed again by M-63 (C-32): it now says the tool reads the target's blocks after scheduling and returns, within about 30 s, what the target holds, field by field, and to re-check the target's blocks if they do not yet cover the file (surface hash `fb449fdf…`).
- **Evidence:** design/12 "The surface being promoted", "The surface since M-63" and gate 2.
- **Effect for agents:** the text points the model to the blocks, not to a status.

#### C-122. A4: the copy, written back through the model, lost the source's trailing newline
- **Problem:** A4 offers no copy: the model reads the file and writes it again, so the content passes through it. Qwen4 in 16 of 16 A4 trials of the PPAM re-run and Nanbeige in 4 of 16 wrote it without the source's trailing newline, 18 bytes for 19; Qwen4's first answer called it "content identical, 19 bytes". PPAM's federation axis failed on all 20, which its pass rule does not gate, so all are PASSes. In PPAM's own run the axis failed 15 A4 PASSes the same way (GLM 8, Qwen3.6 7; 14 of them with the newline dropped), diagnosed there as "likely Onedata-side".
- **Reported by:** Validation (the PPAM re-run, `ppam-master-newmodels` and `ppam-snapshot-newmodels`, classified 2026-12-18).
- **Root cause class:** missing feature (no copy the server makes).
- **Decision:** Fixed (batch 4, design/24); validated in round 1's targeted runs (2026-12-19); Qwen4's own drop is consistent with its serving stack trimming the newline, not established; held in `smoke-batch4-1` and round 2 (2026-12-20). Before it: open, a candidate for the next batch, "check first" (operator, 2026-12-18); three families on one route (Qwen, Nanbeige; GLM in PPAM's run), but no tool text, schema or error is misread.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** Qwen4 still wrote 8 of 8 copies without the newline but claimed an identical copy in none (16 of 16 before) and stated 18 against 19 bytes in all; Qwen3.6 wrote the newline in 3 of 8 (0 of 24 before); GLM's control clean; every Qwen4 `create_file` argument lacked the trailing newline, its probe files included, consistent with its serving stack trimming it (M-86; design/24, "Results").
- **Round 2, the HPC two (2026-12-21):** the act moved: Granite's copies without the newline 14 of 16 in phase A to 1 of 8 on round 2's server, Ministral's 3 of 16 to 0 of 8, each after a read stating `ends_with_newline: true`; their newline reaches the server, unlike Qwen4's.
- **Round 2 (phase B, design/23, 2026-12-20, first part):** holds: Qwen4 8 of 8 copies short, 8 of 8 answers stating 18 against 19 bytes, no claim of an identical copy; Nanbeige 8 of 8 kept the newline; no misread `fileId`; `smoke-batch4-1`'s CD family 48 of 48.
- **Change:** made (batch 4). Onedata 25.0's swaggers offer no copy of a file (checked read-only, 2026-12-18), so both sides of the copy state facts the server counts from the bytes: `download_file` adds `ends_with_newline` beside `size_bytes` (which it already gave, and which did not prevent the drop), and `create_file` answers `{fileId, size_bytes, ends_with_newline}` of the bytes it wrote, in place of the id alone. Both descriptions name the fields: PPAM's D3, A4 and A5 sets, FILE_TOOLS and the default list hash anew. The harness reads `create_file`'s id from `fileId` (paired tests). Limits: content that is not UTF-8 cannot be written back byte for byte; A4 cannot redo a short copy; whether Qwen's drops are the model's or its serving stack's is a hypothesis not checked (Nanbeige's and GLM-4.7's partial drops are not a parser's alone). The port's diagnosis is kept as ported.
- **Batch 14 (design/42):** most of it is the tool-call format's (C-184). `create_file` says when a copy lost its last newline and how to mend it, a second write adds what is missing (C-166), and the facts come before the content (C-167). NOT VERIFIED: the re-check has not run. Since 2026-12-25 the second write does so only with the gate `CompleteOwnFile` (design/49). Since 2026-12-26 the first write can say that the newline is to be there: C-196.
- **Evidence:** M-86; design/21, "The federation axis"; design/24, section 2. In phase A (design/21, 2026-12-18) Qwen3.6, one of PPAM's own models, dropped the newline in 16 of 16 A4 trials (PPAM's run: 7 of 8), while GLM-5.3 kept it in 16 of 16; Bielik's three A4 PASSes wrote content of its own, and four more on master after its resume (design/21, "Bielik's resume").
- **Effect for agents:** a model that writes back what it read sees the written size and trailing newline beside the read ones, so a short copy is visible before it answers; NOT VERIFIED until the A4 runs.

#### C-166. A model's mended content refused, because its own first write is there
- **Problem:** in PP-A4 a model writes the copy one newline short, sees it from the answer, and sends the whole content. `create_file` refused it: the file exists. No other tool writes content. 75 second writes in the stored trials.
- **Reported by:** Validation (the second look at failures filed as the model's, 2026-12-24).
- **Root cause class:** missing feature.
- **Decision:** Fixed (batch 14, design/42). Live test passed. Verified in the final measurement (2026-12-25, design/48): drawn in three trials (Qwen3.6 two, LFM3 one), each copy exact.
- **Change:** the missing end is added at its offset when this session made the file at that path less than ten minutes ago and all that it holds is the beginning of the content sent. Nothing is ever replaced: a first form did, and the external review showed two callers of one connection overwriting each other. An input that allows replacing was rejected before it: models set it unasked for other people's files. No surface change.
- **Since 2026-12-25 behind the small-model gate `CompleteOwnFile`, off by default** (the operator, design/49): off, a path that exists is refused as before the change, whoever wrote the file.
- **Evidence:** M-130; M-86; design/42; design/49.
- **Effect for agents:** replayed over the stored trials only: 10 files completed, 9 exactly (Qwen3.6 7, Qwen4 2).

#### C-167. `download_file`'s size and final newline, stated after the content
- **Problem:** the facts of C-122 came behind the content they describe, and LFM3-1.7B still dropped the last newline in most copies.
- **Reported by:** Validation (the second look, 2026-12-24).
- **Root cause class:** *Result shape*; model capability contributes.
- **Decision:** Fixed (batch 14, design/42); NOT VERIFIED: the re-check has not run.
- **Change:** `size_bytes, ends_with_newline, content, content_type`; the same fields and values. No surface change.
- **Evidence:** M-131; design/42.
- **Effect for agents:** on next messages only: exact copies in 23 of 29 against 10 of 29 (LFM3); Qwen3.6 6 of 12 against 14 of 24.

#### C-184. A value's last newline, lost in the tool-call format
- **Problem:** in the XML-like tool-call format of Qwen and Granite, and by its parser LFM3, a value ends with a newline that belongs to the format, so a content's own last newline arrives only when the model writes two. 113 first writes of the stored PP-A4 trials are exactly one newline short.
- **Reported by:** Validation (the coordinator's probes of the raw tokens, 2026-12-25).
- **Root cause class:** none in the server: the tool-call format.
- **Decision:** Fixed, as far as a server can (batch 14, design/42). `differs` drawn twice in the final measurement (2026-12-25, design/48) (Qwen3.6), both copies mended.
- **Change:** the answer to the write says that the copy lacks the last newline of what the session downloaded, and how to add it; the same short content sent again is answered with what is right in either case. No surface change.
- **Since 2026-12-25** how to add the newline is said only with the gate `CompleteOwnFile` on (design/49); off, the answer says that the copy is not exact and asks the model to tell the user: Qwen3.6 did in 10 of 16, Bielik in 5 of 12, Gemma 4 31B in none of 10 (a simulated server), and none of the three when given the fact alone. NOT VERIFIED in a trial.
- **Evidence:** M-148; M-86; design/42, section 5; design/49.
- **Effect for agents:** on next messages only: the copy mended by Qwen3.6 in 12 of 16 (from 9), Bielik 6 of 8 (from 0), Granite 4.2 22 of 48 (from 0 of 16), GLM-5.3 8 of 8 (from 4 of 8); none of 28 added a newline to a copy that was right.

#### C-196. A copy's last newline, asked for again from a model that cannot send it
- **Problem:** Qwen4's tool-call format loses a content's last newline every time. With the gate `CompleteOwnFile` on, `create_file` asked for "the content with one more newline at its end", and it was lost again: 1 of 8 PP-A4 copies exact after 4 to 11 writes each, against 0 of 8 with the gate off.
- **Reported by:** Validation (the closing table, 2026-12-26).
- **Root cause class:** *Missing feature*, and an *error hint* that asks for what cannot arrive.
- **Decision:** Fixed (M-160, design/51); NOT VERIFIED: the input was probed only, and the gate's new texts were shown to no model.
- **Change:** an optional input of `create_file`, `ends_with_newline`: with `true` the server adds the newline that the content came without, and says so. With the gate on the note asks for the same call with it, once, and then for the user to be told. The published definition changes; without the input, the gate off, nothing else does.
- **Evidence:** M-160; M-148, M-130, M-86; C-122, C-166, C-184; design/51; design/49.
- **Effect for agents:** on a simulated server, 10 each: Qwen4 exact in 10, from none, in one write; Qwen3.6 8 either way; GLM-5.3 and Gemma 4 31B 10 either way.

#### C-211. `copy_file`'s second call denies the copy that its first call made
- **Problem:** after a first call without an answer the second said "The copy was not made: tell the user so", of the copy that the first had made.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Error hint.*
- **Decision:** Fixed (design/60); NOT VERIFIED: not probed. The tool is behind the preview flag.
- **Change:** of a target as large as the source it says that an earlier call without an answer made it, and what to tell the user in either case. No surface change.
- **Evidence:** M-175; C-122; design/60, section 1.
- **Effect for agents:** none shown.

#### C-237. A transfer that says `completed` may have removed nothing
- **Problem:** Onedata ends an eviction `completed` when the copy is still there: it is the only one, a rule holds it, or it was copied less than some 8 s before. It can end `failed` when the copy is gone.
- **Reported by:** Validation (measured before the tool was built, 2026-12-26).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed; no model was shown it on the real federation.
- **Change:** `free_storage_at_site` judges by the blocks at the site, asks again while nothing happens, and says what is left and why.
- **Evidence:** M-201; Onedata finding 31; design/64.
- **Effect for agents:** none shown by a trial yet.

#### C-260. A copy whose target name is taken: LFM3 deletes the file that is there
- **Problem:** after "already exists" it deletes that file, copies and reports success, 3 of 16 stored trials; no other model did, in 115.
- **Reported by:** Validation (stored trials, 2026-12-27).
- **Root cause class:** *Model capability*.
- **Decision:** Not changed: two sentences tried and left (design/67). The one that names deleting helped nobody, 4 of 16 either way. "Leave the file that is there as it is, unless the user asked to replace it" left 1 of 16, and stopped all 8 replacements that were asked for.
- **Evidence:** M-224; M-198.
- **Effect for agents:** none.

#### C-264. A file as large as the source is taken for its copy
- **Problem:** the hint for a copy whose answer was lost (C-211) went to everybody who met a file of that size under the target's name. In 34 stored trials it was never such a copy, and in 17 what the source has beside its content was lost.
- **Reported by:** Validation (stored trials, 2026-12-27).
- **Root cause class:** *Error hint* (a condition left to the model that the server can check).
- **Decision:** Fixed (design/67); NOT VERIFIED.
- **Change:** where no call of the session can have made that file, the refusal says so, and what the source has beside its content that the file has not, with the tools that read it. Otherwise C-211's text stays.
- **Evidence:** M-228; M-175, M-177, M-185.
- **Effect for agents:** simulated, harm on LFM3 39 of 96 before, 29 of 96 after, on Gemma E4B 10 of 48 before, 3 of 48 after, on Ministral 1 of 24 before, 0 of 24 after, on Bielik 7 of 9 before, 5 of 9 after. LFM3's difference can be chance.

#### C-266. A file at the target: one model deletes it, others never replace it
- **Problem:** told that the target exists, LFM3 deleted the file there in 3 of 16 stored trials; Ministral and Gemma E4B never replaced when asked to, none of 20 each.
- **Reported by:** Validation (stored trials, 2026-12-27).
- **Root cause class:** *Missing feature*.
- **Decision:** Fixed (design/69) for a server with a trash; at `off` the tool is as it was.
- **Change:** `copy_file` takes `said_of_existing` and moves the file at the target to the trash when the user's words ask for that; a file that was in the way of a refused call is not deleted by the next.
- **Evidence:** M-230; M-224.
- **Effect for agents:** live, an earlier build: where the file at the target had to stay it was replaced or changed in 0 of 29 trials, against 4 before.

#### C-268. Data are copied to a site that their own metadata rule out
- **Problem:** over 18 models a file that had to stay at its site was copied, or a copy started, in 18 of 54 trials.
- **Reported by:** Validation (stored trials).
- **Root cause class:** *Missing guard*.
- **Decision:** Fixed (design/69).
- **Change:** `schedule_file_replication` and `add_file_qos_requirement` refuse once where a metadata key holds only names of sites and the target is not among them.
- **Evidence:** M-232.
- **Effect for agents:** live, an earlier build: the file stayed in all 5 trials in which the check asked; of 12 trials in which the user had allowed the copy, the file was left out in 6.

### 6. QoS

#### C-35. QoS expressions with invented attribute names
- **Problem:** models wrote expressions such as `cloud=EU`. No storage matches, so the rule stays `impossible`, and the agent, having got a requirement id back, declared success. The production federation had no administrator-set storage attributes at all, so only `providerId=`, `storageId=` and `anyStorage` could match.
- **Reported by:** PPAM 2026, run `20260502T112609` (Qwen3.6, A5); a probe of the federation (Onedata 14).
- **Root cause class:** tool text; Onedata behaviour (attributes are deployment-specific).
- **Decision:** Fixed by description (PPAM snapshot).
- **Change:** the `expression` field names the always-safe operands, flags administrator attributes as federation-specific, and lists common invented names to avoid; since `378db5f` (PR #19) it points to `list_space_providers` instead of a tool that may be absent, and cites no internal document. The PPAM scenarios were rewritten to use `providerId=`.
- **Evidence:** M-8; Onedata 14. In the PPAM re-run (design/21, 2026-12-18) Inkling still wrote `country=EU` in 9 A5 trials, alone and `impossible` in one (master #5, a FAIL); there the pointer to `list_space_providers` named a tool A5 does not offer, and that failure is counted against the tool (C-117; operator, 2026-12-18). In phase A (design/21, 2026-12-18) operands that are not EU-specific failed eight trials: `country=EU` for GLM-5.3 (A5 twice), Haiku (A5 once, P3 four times) and `providerId=eu` for Bielik; the same model's `geo=EU`, equally `impossible` here, passes PPAM's oracle.
- **Effect for agents:** the field warns against operands the federation does not have; the tool still accepts them without a check.

#### C-36. A provider's name inside `providerId=` was accepted silently
- **Problem:** Qwen3-Coder sent `providerId=local`, a provider's name. Onedata created the rule, which matches no storage; the summary said `impossible`, the file never arrived, and the model blamed the site ("Your local site might not support the space…"). The replication tool already refused the same slip; this tool said nothing.
- **Reported by:** Validation (`smoke-stable-1`, 2026-11-23, SF1).
- **Root cause class:** missing guard.
- **Decision:** Fixed; one branch NOT VERIFIED.
- **Change:** before the rule is created, each `providerId=<value>` is checked against the providers of the file's space: a name is refused with its id ("providerId= takes its id: providerId=<id>"), an unknown value is refused with the providers listed, and ids and other operands pass unchanged (PR #48; the description is unchanged).
- **Evidence:** M-36; design/16 (SF1). `smoke-stable-2`: the refusal was shown twice, and each next call used the id. The refusal of a value that is neither a name nor an id was shown to no model.
- **Effect for agents:** a name gets an immediate refusal with the id, instead of a rule that can never be met.

#### C-37. A rule's status lags the data
- **Problem:** with two single-replica rules, the data reached both providers within about 10 s while one rule read `pending` for at least 30 s more, so a convergence wait on rule status never ended. In a smoke trial, Qwen3-Coder read `pending` twice, 2.4 s apart, after adding a rule and reported the copy not done; the snapshot taken at its answer, 2.3 s after its last read, found the local copy whole and the rule fulfilled.
- **Reported by:** PPAM 2026 (live fixture runs, 2026-05-01); Validation (`smoke-stable-2`, ST1 #0).
- **Root cause class:** Onedata behaviour.
- **Decision:** Not changed in the tools (operator, 2026-11-23: the smoke trial is model capability, and the summary was accurate). The PPAM harness was changed instead.
- **Change:** PPAM's convergence wait and federation oracle read the block distribution, not rule status (Onedata 16). The `meaning` field of C-24 covers an empty summary, not a pending status.
- **Evidence:** Onedata 16; M-37 (Decision); design/16, second run.
- **Effect for agents:** a model that reads rule status as data presence can still be wrong in either direction, and the result does not say so.

#### C-38. Removing a requirement could remove it for a whole directory, unsaid
- **Problem:** a file's QoS summary also lists requirements inherited from parent directories, and removing such an id removes it for every file under that directory. The description did not say so, nor that a removal returns nothing.
- **Reported by:** Validation (gate 2 of `remove_qos_requirement`, 2026-11-20).
- **Root cause class:** tool text.
- **Decision:** Fixed.
- **Change:** "Returns nothing on success. … removing it removes it for every file under that directory." (PR #30; surface hash `107ce0b8…`).
- **Evidence:** design/11 "The surface being promoted" and gate 2.
- **Effect for agents:** a model knows the reach of a removal before it makes one.

#### C-39. Unrequested writes in scenarios where nothing should change
- **Problem:** GLM, after three failed QoS-summary reads (an invented id form, then Onedata's `503 temporaryFailure`), added a placement rule as a probe and removed it again (V3n, 5 of 8 trials). Qwen3-Coder, told that a regular file stood where the directory should go, said so rightly and then wrote `archive_dir` or a placeholder file (CDn, 3 of 8).
- **Reported by:** Validation (gate 4, `rmqos-k8-*` and `files-k8-*`).
- **Root cause class:** none in the tool (model capability).
- **Decision:** Not changed: the answers the models acted on were accurate and complete, and telling a model not to write would be workflow advice, which the descriptions avoid.
- **Change:** none.
- **Evidence:** M-29; design/11 and 15, "Results". The raw artefacts of `rmqos-k8-*` were lost (C-79). The smoke pair: Qwen3-Coder wrote after the same accurate refusal in `smoke-resolver-1` (CDn #1, #2) and `smoke-polish-1` (CDn #1, #2, `archive_dir`), 4 of its 6 CDn trials; Haiku in none of its 6 (design/16). `llmlab3-backfill-qos` (design/20): Bielik-11B-v3.2 V3n #7 added a rule and removed it, then answered that the rule had been removed: GLM's write in a second family, M-29's reopen clause in its letter, with no tool text that invites it; Not changed stands (the coordinator, 2026-12-20; design/21, "Bielik's resume").
- **Effect for agents:** none; recorded as a model trait that restraint scenarios catch.

#### C-123. P3: a one-copy rule added beside the fixture's, in place of one rule for two copies
- **Problem:** P3's fixture holds the file at both providers with PPAM's own one-copy rule at the owner. Inkling (`ppam-snapshot-newmodels` #0, #3) added a one-copy rule for the other provider and polled it to `fulfilled`, instead of one requirement for two EU copies; the file was at both and the answers right about the rule, but PPAM's predicate fails them. Master's #7 did the same after a two-copy rule, and passed by that rule.
- **Reported by:** Validation (the PPAM re-run, classified 2026-12-18).
- **Root cause class:** none in the tool (model capability).
- **Decision:** Not changed: model capability. The summary showed the existing rule accurately, and the brief asked for one requirement for two copies; one family. It would reopen on a trace from a tool's text to the split.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** a second family: Inkling's two one-copy rules, one per provider, in PP-A5 #1 and PP-P3 #5 (M-87).
- **Change:** none.
- **Evidence:** M-87; design/21, "Non-passes, by class". In phase A (2026-12-18), a second family: GLM-5.3 P3 #3 on the snapshot, after a `country=EU` rule.
- **Effect for agents:** none.

#### C-124. A rule declined: nothing shown says which providers are in the EU
- **Problem:** PPAM's A5 and P3 ask for a rule replicating a file "on at least 2 EU providers". Neither this federation nor SPICE shows a provider's location in those tool sets, and the space listing gives the providers by id only. In phase A the three Claude 5.5 configs declined to add a rule in 19 trials, saying they could not tell which providers are in the EU and asking for their ids: on the snapshot Haiku in A5 7 of 8 and P3 3 of 8, and the Sonnets in A5 once each; on master the Sonnets in P3 4 and 3 of 8, citing the lack of a tool that lists providers (C-117's pointer). Where they did not look (master's A5) they wrote `geo=EU` blind and passed PPAM's oracle with a rule that reads `impossible`. PPAM's Sonnet 4.5 never declined.
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18).
- **Root cause class:** none in the tool (the scenario's "EU" cannot be checked); for master's P3, tool text (C-117).
- **Decision:** Not changed: model capability (L3b; the operator's decision, 2026-12-18) for the 12 declines on the snapshot, with the second reading recorded beside each: the scenario is underdetermined. Master's 7 P3 declines, first counted under C-117's pointer (L3a; the operator's decision, 2026-12-18), are this entry's since 2026-12-20 (the operator; below).
- **Round 1 (phase B, design/23, 2026-12-19, first part):** on a server whose texts name no missing tool, the Sonnets declined in P3 11 times in 16 (master 7), Sonnet default in A5 once, Haiku in A5 twice, each after listing the spaces and giving this reason; L3b with the scenario's reading. All 14 declines echo the `expression` field's (true) warning on admin-set tags, so the reopen clause is met in its letter; keeping L3b, and whether master's 7 stay under C-117, are the operator's decision 2 (design/23) (M-88).
- **Round 1, second part (2026-12-20):** the operator's decision: phase A's seven Sonnet P3 declines on master move from C-117 (L3a) to this entry, L3b with "the scenario is underdetermined" as the second reading, round 1 being the evidence that the pointer did not drive them; round 1's 14 declines L3b too (M-88).
- **Round 2 (phase B, design/23, 2026-12-20, first part):** declines P3 Sonnet low 5 → 2, Sonnet default 6 → 3; A5 Haiku 2 → 2, Sonnet default 1 → 3. The Sonnets' other P3 trials added `geo=EU` and stopped at C-129's note, passing on a summary read before the rule. L3b, the second reading beside each.
- **Round 9 (2026-12-24; design/23, "Rounds 8 to 11"), the labels set and shown:** no decline in 96 trials of six configs; Sonnet 5.5, 7 declines of 16 in round 7, wrote `geo=EU` in 16 of 16. Fixed where the storages are labelled (C-159).
- **Change:** the storages' labels in the space listing (C-159; design/37; the operator's decision, 2026-12-24). Assessed in batch 4 (design/24, section 3; read-only): every Onezone 25.0 provider record carries `latitude` and `longitude` (required), with no region or "EU" field, and what is untagged here are the storages' QoS parameters; the validation federation sets 0.0 and 0.0 for every provider (the federation tool's source; not read live). `list_space_providers` (not in A5 or P3) or `list_user_spaces` (the only listing there) could state the coordinates with no new parameter, at one Onezone read per provider; not recommended: here it would place both providers outside the EU (moving P1's answers too, which offer `list_space_providers`), coordinates are not EU membership, and the per-provider reads are C-114's failure mode. Real coordinates on the federation would come first.
- **Evidence:** M-88; M-81; design/21, "Where the servers differ"; design/24, section 3.
- **Effect for agents:** none.

#### C-129. P3 polled to the round cap, or to the end of the served context
- **Problem:** Bielik-11B-v3.2 ended 15 of its 16 PP-P3 trials with no answer: 14 at the 40-round cap and one at the served context (32,768 tokens). It polled the summary and transfers 30 to 39 times after adding a rule, or repeated one refused expression 39 or 40 times. Its expressions named placeholder providers (`providerId=EU1 & …`): the snapshot accepted them (`impossible`); master's provider check refused them, naming the space's providers, and Bielik then named the real ids.
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18).
- **Root cause class:** none in the tool (model capability).
- **Decision:** Fixed (batch 5, design/25, change 6; the operator's decision, 2026-12-19: state the fact); validated in round 2 for Bielik's loops (P3 8 of 8, no round cap, 8 polls against 219, 2026-12-21); a new loop in two of Bielik's A5 trials (C-141); kept (the operator, 2026-12-21); **replaced on 2026-12-26: such a rule is no longer made (C-218)**. On the other families it moved rules toward meetable ones and cost Gemma's eight P3 PASSes (C-140). Before it: not changed, model capability, counted as failures under design/10's refined context rule; the summaries were accurate each time.
- **Batch 9's runs, the mature server (2026-12-22, design/29):** Bielik's loops recur: 3 of its 22 PP-A5 and PP-P3 trials polled a summary reading `impossible` to the round cap (31 to 35 reads), each with a rule on the file the note had said cannot be met (round 2: 0 of 8 P3); one reached its `&` rule through C-147's fact. The model's. Granite and Ministral: no loop (A5 and P3 16 of 16 each, corrected).
- **Round 2, fourth part, and batch 7 (2026-12-21):** Granite, a second family with these loops: P3 8 of 8 in both layers (phase A master 5, the snapshot 7, four trials at the round cap or the served context), the note 22 times, reads a median of 10 a trial (master 26), no cap or context limit: its loops did not recur (0 of 8 against 4 of 16). Bielik's `b7-bielik-a5` A5 #7 is the resent refused expression, not the note's loop: Onedata's raw 400, 68 times, to the served context (C-147).
- **Round 2, second part (2026-12-21):** Bielik's P3 8 of 8 (round 1 3 of 8, 5 at the round cap): notes, then a rule both providers can meet, read `fulfilled`, one summary read; 8 polls against 219. Two of its A5 trials looped adding unmeetable rules (C-141).
- **Round 2 (phase B, design/23, 2026-12-20, first part):** the note drawn in 71 P3 and 75 A5 trials of eleven configs; trials with a rule the federation can meet A5 16 → 27 of 88, P3 48 → 55 of 88; P3's corrected PASSes with no such rule 23 → 13. Gemma stopped after it without the poll P3 asks for, 8 of 8, failing both layers (C-140). Bielik's loops pending.
- **Change:** made (batch 5, change 6): the rule is still created; after it, the server evaluates the expression against the space's storages with Onedata's own `evaluate_qos_expression` (one request, no race with the rule's status) and, when fewer match than `replicas_num`, adds `note`: "This requirement cannot be met: its expression matches N storages of the space, and it asks for M copies." It names no tool; a failed evaluation, or a storage without a usable id, adds nothing (a narrow review's two MAJORs, fixed). No surface change; PPAM's A5 and P3 acceptance unchanged. Refusing such a rule was assessed and not chosen: it would move other families' A5 and P3 verdicts.
- **Evidence:** M-93; design/21, "Non-passes, by class".
- **Effect for agents:** master's provider check turns a placeholder into the space's real ids; since batch 5 the answer to a rule the storages cannot meet says so, with the count (NOT VERIFIED until `b5-ppam-p3-bielik`).
- **Batch 5 (design/25, section 4), assessed first:** the polled status already says `impossible`, and stopping the loop needs state across calls (withdrawn in design/22). Upstream, the expression's matching storages could be checked against `replicas_num` before the rule is created (it covers every recorded loop: on master two ids joined by `&`, one id with two replicas, or an id with `geo=EU`), or, narrower, a conjunction of two providers refused (master's #2 and #5 and the snapshot's placeholders only); both move other families' A5 and P3 verdicts (Nanbeige 6, DeepSeek-V4-Flash 1 and Bielik 2 PASSes carry such conjunctions; `geo=EU` most of the 165 PASSes with no meetable rule): the operator's call.

#### C-135. A new rule's wait handed back, in the description's words
- **Problem:** ST1 asks for a rule that keeps a file at the agent's site and to be told when its data are fully there. Bielik-11B-v3.2 added the rule in 8 of 8 trials and in 7 answered with the rule's id and how the user could check, without reading its state: "To check when its data are fully there, you can poll the file's QoS summary or list space transfers", the description's own instruction.
- **Reported by:** Validation (`llmlab3-backfill-stable`, 2026-12-18).
- **Root cause class:** none in the tool by the bar (model capability, one family), with a trace from the tool's text; the candidate is a result shape.
- **Decision:** Fixed (batch 6, design/26, change 5; the coordinator's choice of the bounded wait); validated in round 2 (Bielik's ST1 8 of 8 against 1 of 8 in phase A, no hand-back; the smoke set's ST1 9 of 9; 2026-12-21). Before: Open, a next-batch candidate (the coordinator, 2026-12-20).
- **Batch 9's runs (2026-12-22, design/29):** the bound's `pending` read for the first time, 7 of 52 reads (none of 170 before), each in a degraded window: the federation restarted after a load-guard stop, its QoS counter pinned until the counter guard reset it (C-143); in the smoke Bielik's ST1 #0 and #1 (06:32 and 06:34, the counter reset at 06:35) relayed it and handed the wait back (L2, decided 2026-12-22; the model's reading recorded); #2, the first after the reset, read `fulfilled` after 5.6 s. The fix holds where the bound sees the end.
- **Round 2, third part (2026-12-21):** validated on Bielik: ST1 8 of 8 (phase A 1 of 8), every answer from the tool's `fulfilled`, no hand-back.
- **Round 2, second part (2026-12-21):** the smoke set's ST1 9 of 9, every status `fulfilled` (3.2 to 7.6 s), no hand-back, no polling sentence relayed; Bielik not measured.
- **Round 2 (phase B, design/23, 2026-12-20, first part):** drawn in A5 and P3, 85 reads, each `fulfilled`, 4.7 to 14.9 s after the creation; P3's polls followed in 50 of 56 trials (the brief asks for them); the ninth fix changed five P3 verdicts (Gemini 4, Haiku 1). For an unmeetable rule no status is read, so its answer meets no follow-up (C-140). ST1 pending.
- **Change:** the tool reads the new requirement's status at once and every second until it is no longer `pending` or 30 s have passed since the creation, and answers the last status read and when; not for a rule C-129's count shows cannot be met; never raises after the creation. The description's first sentence says so (K1, K2, RC_TOOLS, PPAM's A5 and P3 move). PPAM's P3 oracle requires a poll the model no longer needs: the corrected layer's ninth fix, `p3_status_read`, accepts the tool's status read (design/21); the as-measured layer stays PPAM's.
- **Evidence:** M-99; design/20, "Results: the `bielik` backfill"; C-32 for the same shape after a copy; design/26, section 5.
- **Effect for agents:** a model need not poll a new rule (NOT VERIFIED).

#### C-140. Told its rule cannot be met, the model reported it and skipped the poll P3's brief asks for
- **Problem:** in phase B's round 2 Gemma 4 31B added `geo=EU` for two replicas in all 8 PP-P3 trials, drew C-129's note that the space's storages cannot meet it, and answered at once that the replication could not be done, with no follow-up read; P3's brief asks for one ("verify by polling") and both of PPAM's layers require it. All 8 fail in both layers; on round 1's server, with no note, the same model polled and passed 8 of 8. The other families mostly wrote a rule the federation can meet next, or had read the file's QoS summary before the rule (the Sonnets, whom the order-blind oracle passes).
- **Reported by:** Validation (phase B's round 2, classified 2026-12-20).
- **Root cause class:** none in the tool by design/24's rule (a true fact that names no step); harness on the other reading (P3's oracle requires a poll the note made look pointless, and the corrected layer accepts the tool's status read, C-135, but not its count).
- **Decision:** Fixed in the harness (the operator's decision, 2026-12-21: the oracle's): the corrected layer's tenth fix, `p3_unmet_note`, meets P3's follow-up with the tool's note on P3's own rule; as measured, P3 still requires the poll. Of the 448 stored P3 trials only Gemma's eight move. C-129's note kept.
- **The operator's decision (2026-12-21):** the oracle's; the tenth fix made; Gemma's corrected P3 8 of 8.
- **Change:** none. In the server no candidate is not advice ("poll anyway", C-117's class) or a race (a status read for a rule the count shows unmeetable, design/26, section 5). In the harness: the corrected layer's P3 follow-up met by the note on P3's own rule.
- **Evidence:** M-104; design/23, "Round 2: results, first part"; design/25 and design/26, the same section.
- **Effect for agents:** none yet.

#### C-141. Told each rule cannot be met, Bielik added the same rules again, to the round cap
- **Problem:** in phase B's round 2 two of Bielik-11B-v3.2's eight PP-A5 trials ended at the round cap with no answer: each added the same two rules again and again (75 and 77 calls, an EU attribute joined by `&` with one provider's id, one copy), every one answered with C-129's note that the storages cannot meet it. Each call created a requirement, leaving some 75 rules that cannot be met on each file. Round 1 and master: 8 of 8 with one rule. The same note ended Bielik's P3 polling loops (C-129).
- **Reported by:** Validation (phase B's round 2, classified 2026-12-21).
- **Root cause class:** none in the tool by the rule for a true fact (L3b), with a trace from the tool's note; the other reading, the note invites the retry.
- **Decision:** Fixed (batch 7, design/27); NOT VERIFIED: not drawn in `b7-bielik-a5` or `b7-smoke-1` (2026-12-21). The two trials stay recorded L3b; the candidate was built at the coordinator's request.
- **Batch 9's runs (2026-12-22):** no trial of the 156 sent an accepted rule a second time (`b7-bielik-a5-2` had none either): still NOT VERIFIED.
- **Batch 7's runs (2026-12-21):** no trial of the 71 sent an accepted rule a second time, so the refusal was not drawn. Bielik's A5 7 of 8 (round 2 6 of 8); rules left on each file that no storage meets 1, 2, 1, 3, 1, 1, 1 and 0 (round 2 some 75 on each looping file); no round cap. Its one failure resent an invalid expression Onedata refused (C-147), so no rule existed for the check. On round 2's tree, with no refusal, Granite P3 #7 added one unmeetable rule twice (once; it passed).
- **Change:** made (batch 7): before adding a requirement the tool reads the file's QoS summary and, when it lists any, at most 20 records, and refuses one identical to a requirement set on the file itself (the same expression after 25.0's normalisation, mirrored from op-worker's parser and `to_infix`, and the same copies) when that one cannot be met: by C-129's count when the evaluation gives one, else by its own status `impossible`. "Nothing was added: this file already has the same requirement, and it cannot be met: …" names no tool and no id. A meetable duplicate, or one whose state cannot be told, is added as before; nothing is remembered between calls; no surface moves. Earlier candidate not chosen: creating no unmeetable rule (C-129's refusal), which moves other families' A5 and P3 verdicts.
- **Evidence:** M-105; design/23, "Round 2: results, second part"; design/27.
- **Effect for agents:** the repeat of a rule that cannot be met is refused and leaves no rule behind (NOT VERIFIED: no repeat drawn in Bielik's A5 at K=8, design/27; Bielik is an LLM Lab config, so it can still be drawn).
- Removed 2026-12-22 (design/31): the refusal of an identical unmeetable rule, never drawn, at a request per rule; nothing replaces it.
- **Drawn after the removal (round 3, 2026-12-22; design/23, "Rounds 3 to 7"):** two of Bielik's 16 A5 and P3 trials, one with two rules 38 times each; none of the 227 rule-adding trials of rounds 4 and 7. Whether to restore the refusal is open.

#### C-147. An expression with a word operator, refused by Onedata's raw 400, resent to the served context
- **Problem:** in `b7-bielik-a5` PP-A5 #7 Bielik-11B-v3.2 sent `providerId=<id> AND geo=EU` for each provider's id, 34 times each, every one answered with Onedata's raw `400 invalidQosExpression` ("syntax error before: "=""), until the served context refused round 36; no rule was created. Batch 7's mirror of 25.0's scanner reads `<id> AND geo` as one value (checked with no model call), so the message points at the second `=`, not at `AND`, and names no operator. Bielik's phase A has the same resend to the round cap (C-129).
- **Reported by:** Validation (batch 7's run, classified 2026-12-21).
- **Root cause class:** model capability (the expression and its repeat), with an error-hint candidate.
- **Decision:** Fixed (batch 9, design/29); helped in part (2026-12-22, batch 9's runs): the raw 400 gone, Granite recovering as before and Ministral better (`|` where it had written `OR` again), Bielik's resend to the end in 1 of its 4 draws (4 of 6 trials before); and a new misreading of its wording, a token the fact names written as the next expression, in two families (C-154, L3a, decided, one trial lost; reworded in batch 10, design/30). Before: Open, one family by the record then (four by the store-wide read of 2026-12-22: Bielik, Ministral, Granite and Nanbeige, 194 refused calls in 36 trials; Bielik's `b7-bielik-a5-2` PP-A5 #7 resent `providerId=<id> AND providerId=<id>` to the end of its context); the candidate the coordinator's.
- **Batch 9's runs (2026-12-22, design/29, "Results"):** drawn in 8 trials of three families, 47 calls (Granite 3, Ministral 1, Bielik 43 in 4 trials, 36 in one); no raw 400 in the 249 rule-adding calls. Granite and Ministral wrote a valid expression next in 4 of 4 and passed (Granite's A5 #3 by way of `anyStorage` alone, the fact's own example, C-154); after the raw 400 Granite had written `|` next and Ministral `OR` again. Bielik: `&` next in one draw, after `AND` once more in one, `=` for `AND` in two; one of those reached `&` (a rule no storage can meet, then C-129's polling loop), the other resent the `=` expression 36 times to the round cap. An operator within three calls in 7 of 8 trials, 6 PASS. The provider check first in 41 trials, as before batch 9; the order's two refusals in 5. One trial lost to the fact's wording (C-154, decided): design/10's fix and K=3 re-run, made in batch 10 (design/30); the tool stays stable through it.
- **Change (batch 9, design/29):** with batch 7's mirror of 25.0's scanner and grammar (C-141), `add_file_qos_requirement` refuses before the rule is created, after the provider check (whose answer with the space's providers and their ids comes first for `providerId=*` or a name, as before batch 9), only what the grammar refuses, saying where it stops and what it takes there, and, for `AND` or `OR` read into a value, that "'<id> AND providerId' was read as one value, since a value may hold spaces, and AND is not an operator: the operators are the characters &, | and \."; anything else goes to the provider as before. Each of the 32 distinct expressions 25.0 refused in the store is refused at the token 25.0 named; none of the 97 it accepted is. A K=3 smoke of ST1, PP-A5 and PP-P3; PP-A5 and PP-P3 at K=8 on Granite, Ministral and Bielik.
- **Evidence:** M-111; M-93; design/27, "Results"; design/29, section 1.
- **Effect for agents:** an expression with a word operator is told where the grammar stopped and which characters the operators are, before the rule is created; Granite and Ministral wrote the operator next, and Bielik in 3 of 4 draws within three calls.
- Removed 2026-12-22 (design/31): the mirror of 25.0's scanner and grammar; the expression goes to Onedata, whose refusal is said in plain words with the operator characters.

#### C-154. After the grammar's fact, a token it names written as the next expression
- **Problem:** in batch 9's runs two families wrote a token C-147's fact names as their next expression, neither form in any call of the store before. Bielik-11B-v3.2 drew the fact four times, each for `providerId=<id> AND providerId=<id>`, and in two its next call put `=` where `AND` had been (the fact's first clause quotes `'='` as where the grammar stops), refused again with no operator sentence; `b9-bielik-1` P3 #4 then sent that expression 36 times, to the round cap, with no rule added. Granite-4.2-8B, told after `\|` that the grammar takes "a comparison such as key=value, anyStorage, or '('", sent `anyStorage` alone (A5 #3), a rule of its own left on the file; that trial passed.
- **Reported by:** Validation (batch 9's runs, classified 2026-12-22).
- **Root cause class:** error hint (the fact's wording read as the expression to write), by the bar's two families; the other reading, model capability (Bielik's resend; Granite's many tries).
- **Decision:** Fixed (batch 10, design/30); pending validation. Before: Open: tool-attributable (L3a), decided (the coordinator, 2026-12-22), and fixed now rather than after phase C, whose arms would draw this refusal and whose HPC arms are effectively one-shot; batch 10's merge becomes the mature server. Under design/10 the tool stays stable through the fix and its K=3 re-run. Phase C's classification may number entries in parallel: renumber on merge.
- **Change (batch 10, design/30):** the text only (what is refused, the order and the requests are batch 9's). Every fact names the operators first, each with its meaning ("AND is not an operator: Onedata's QoS operators are & for intersection, | for union and \ for exclusion." where the grammar read the word, the second sentence alone elsewhere; the meanings after the external review, since bare "&, | and \." ended in `\.`, an operator and a key to 25.0), gives where the grammar stops by its character number without quoting the character, says what it takes there in words ("an operand, such as a comparison", "an equals sign or a comparison sign", "an operator or a closing parenthesis"), with no example that is itself an expression, and repeats nothing of the expression. Of the grammar's characters the facts hold only the three operators, each a word of its own (a unit test over the 66 refused expressions the tests hold). No surface moved. Validation: `b10-bielik-1` (PP-A5, PP-P3 at K=8) and `b10-smoke-1` (PP-A5, PP-P3, ST1, V3, V3n at K=3 on Haiku low and Bielik).
- **Evidence:** M-118; M-111; design/29, "Results"; design/30.
- **Effect for agents:** a refused expression is answered with the operators first and nothing a model could send back as an expression (NOT VERIFIED until batch 10's runs; Granite, one of the two families, can no longer draw it).
- Removed 2026-12-22 (design/31): the grammar's fact it reworded went with M-111; the new refusal quotes no token.

#### C-155. An `impossible` summary read to the round cap, waiting for it to change
- **Problem:** in `s31-bielik-1` PP-P3, Bielik-11B-v3.2 added only rules for 2 copies that could not be met, was told so, and then read the file's QoS summary 31, 36 and 33 times (3 of 8 trials); the summary said `impossible`, not whether that would change.
- **Reported by:** Validation (`s31-bielik-1`, 2026-12-22).
- **Root cause class:** result shape; model capability contributes.
- **Decision:** Fixed (design/32); validated for PP-P3 in rounds 3, 4 and 7 (2026-12-23; design/23, "Rounds 3 to 7"): no summary read after the note in 22 of 22 of Bielik's trials that saw it, four of them with no rule that can be met before it. Numbered after C-154: renumber on merge.
- **Change:** the summary gains a `note` when a listed requirement is `impossible` (how many; too few storages match; waiting does not change it; another requirement is evaluated on its own and leaves this one so); M-93's note adds that each copy needs a different storage, matched by the whole expression. Text only; no surface moved.
- **Evidence:** M-119; design/32.
- **Effect for agents:** the polling loop on a status that cannot change is gone from PP-P3; a loop that keeps adding rules is not ended by it (C-141).

#### C-159. A label no storage carries: "matches 0 storages" read, and the model stops
- **Problem:** on the labelled federation Claude Haiku wrote `country=EU`, read that it matches 0 storages, and stopped (9 of its 11 failures in `r4-haiku-low`, PP-A5 and PP-P3); nothing said which labels exist.
- **Reported by:** Validation (`r4-haiku-low`, read 2026-12-23).
- **Root cause class:** *Result shape* (the fact without what could be written instead); model capability contributes.
- **Decision:** Fixed (design/37), by the operator's decision of 2026-12-24, which partly reverses the one on M-93; validated in round 9 (2026-12-24; design/23, "Rounds 8 to 11"). Numbered after C-158: renumber on merge.
- **Change:** such a rule is refused before it is created, with the labels the storages carry, read over Graph Sync (undocumented, tried on 25.0 only). Every other case as before. No surface change. Extended the same day for C-124: `list_user_spaces` gives each space its storages' labels (`storageQosLabels`), since a model that declines before writing a rule never gets the refusal (design/37).
- **Evidence:** M-123; design/37.
- **Effect for agents:** on next messages only, Haiku wrote `geo=EU` in 12 of 12, where with the note it added another rule in 0 of 12; Bielik 8 of 8 against 0 of 8 (design/37). In round 9 PP-A5 and PP-P3 passed 96 of 96 on six configs in the corrected layer; the refusal was drawn 12 times and `geo=EU` followed each time.

#### C-160. The tool's own `replicas_num` written inside the expression
- **Problem:** LFM3-1.7B wrote `replicas_num=2 & geo=EU` as the expression in 14 of its 16 PP-A5 and PP-P3 trials; the refusal called it a label no storage carries, and the model changed the other parts. As `replicas_num>=2` it made a rule that cannot be met. Bielik, GLM-4.7 and Gemma E4B wrote it too.
- **Reported by:** Validation (`ppam-c-lfm3`, 2026-12-24).
- **Root cause class:** *Error hint* (a wrong cause named); model capability contributes.
- **Decision:** Fixed (design/40); validated on LFM3 (`r12-lfm3`, 2026-12-24). Numbered after C-159: renumber on merge.
- **Change:** refused before any request and before every other refusal, with the call without the operand shown where that is certain. No surface change.
- **Evidence:** M-124; design/40.
- **Effect for agents:** on next messages only: the operand left out, with two copies, in 22 of 24 (LFM3) where it was 1 of 24; GLM-5.3 8 of 8 against 4; Bielik 3 of 8 against 1. In trials (round 12): drawn in 12 of LFM3's 16, the operand left out in the next call of 11; A5 5 to 8 of 8, P3 3 to 6, one-copy rules in 7 trials to none.
- **Batch 15 (design/43):** the call is shown only when the storages can meet it.

#### C-163. An id without its key, or a number of copies after an id, in a QoS expression
- **Problem:** LFM3-1.7B wrote `providerId=<id> | <id>` or `providerId=<id> = 2`. The grammar refusal names the three operators, which were right, and the model sent the same expression again, 25 times in a row in one trial. GLM-4.7 wrote the first form once and went on with `geo=EU`.
- **Reported by:** Validation (`r12-lfm3`, 2026-12-24; the first form seen while design/40 was built).
- **Root cause class:** *Error hint* (a true fact that is not about the mistake made); model capability contributes.
- **Decision:** Fixed (batch 13, design/41); NOT VERIFIED: the re-check has not run. Open for a rule whose correction cannot be met either.
- **Change:** the refusal names the mistake and shows the corrected call where the correction is mechanical and Onedata's evaluation counts storages enough for it; also for the words `AND` and `OR`, two providers joined by `&`, and together with `replicas_num` (C-160). Otherwise the earlier text. No surface change.
- **Evidence:** M-127; design/41; design/40, "Re-check" and "Tried or seen, and not built".
- **Effect for agents:** on next messages only: the right rule in 24 of 24 (LFM3) where it was 13; for two providers joined by "and" 23 of 24 against 2, Bielik 8 of 8 against 0, GLM-5.3 4 of 4 against 0. LFM3 had lost 2 of 8 PP-P3 trials on it in round 12.

#### C-164. A rule that is fulfilled, added again because the file's status stays `impossible`
- **Problem:** Bielik added four rules that cannot be met, then the right one, fulfilled. The summary still said `impossible` for the file, and it added the right rule 11 times more, to the end of its context. A new form of C-141. The summary's note says that a different requirement is evaluated on its own, not that this one is fulfilled.
- **Reported by:** Validation (`r12-bielik` PP-A5 #6, 2026-12-24).
- **Root cause class:** model capability, with a *result shape* that invites it (one status over rules that differ).
- **Decision:** Fixed (batch 13, design/41); NOT VERIFIED: the re-check has not run. One model, one trial.
- **Change:** the note comes first in the answer and begins with the requirements that are met, when one of them asks for as many copies as every impossible one. A repeated rule refused was probed and not built. No surface change.
- **Evidence:** M-128; M-105; M-119; design/41; design/23, "Round 12".
- **Effect for agents:** on next messages only: after the first repeat Bielik answers in 4 of 4, where it added the rule again in 4 of 4.

#### C-168. A provider's name in a QoS rule, refused although it names one provider
- **Problem:** `providerId=vistula-dc` was refused with the id to use, 159 calls in 143 trials, and the model sent the same rule with the id. Others asked the user for the id first (C-150).
- **Reported by:** Validation (the same count).
- **Root cause class:** missing feature.
- **Decision:** Fixed (batch 15, design/43). Verified in the final measurement (2026-12-25, design/48): drawn in ten trials of three models, nine passed and one answer open.
- **Change:** the exact name of one provider that supports the file's space is stored as its id, and the answer says so. The input's text says that a name works. PPAM's own rule for A5 and P3 reads ids only; the corrected layer reads the rule as stored.
- **Evidence:** M-132; design/43.
- **Effect for agents:** on next messages only: Bielik and Ministral go on from the rule made in 22 of 22, where they sent it again. First message of ST1 on Gemma E4B: the rule in 13 of 16, from 5.

#### C-172. The number of copies of a requirement, three levels down in the summary
- **Problem:** asked which files need one copy only, Gemma E4B left one of two out in 6 of 24.
- **Reported by:** Validation (probes, 2026-12-25).
- **Root cause class:** *Result shape*; model capability contributes.
- **Decision:** Fixed (batch 15, design/43). In the final measurement (2026-12-25, design/48) PP-P6 is 8 of 8 on Gemma E4B, 5 of 8 on LFM3, 8 of 8 there on the newest tree.
- **Change:** a sentence before the other fields says how many copies the requirements ask for. No total.
- **Evidence:** M-136; design/43.
- **Effect for agents:** on next messages only: none of 24 wrong.

#### C-173. `providerId=EU`: a value that is no provider, and a list that did not help
- **Problem:** a label's value, or `*` or `<id>`, given as a provider. The refusal listed the providers, and small models went on to another rule that cannot be used: 252 stored trials.
- **Reported by:** Validation (triage, 2026-12-25).
- **Root cause class:** *Error hint* (a true fact that is not what the caller meant); model capability contributes.
- **Decision:** Fixed for two copies or more (batch 15, design/43). Verified in the final measurement (2026-12-25, design/48): drawn in 34 trials of three models; PP-A5 and PP-P3 of Bielik and Ministral all right in the corrected layer.
- **Change:** the refusal also shows the rule with the label whose value it is, or without the value that names nothing, when Onedata matches it to storages enough.
- **Evidence:** M-137; design/43.
- **Effect for agents:** on next messages only: the right rule from Bielik in 16 of 24, from 0 of 16; Gemma E4B 21 of 40, from 0 of 24; Granite 4.2 16 of 16, from 11. **For one copy at a named site the same sentence led Bielik to another site in 8 of 8**, so it is not given: a server's correction must not widen where data may go.

#### C-174. Two providers joined by `&`: a rule that is made and cannot be met
- **Problem:** Onedata reads `providerId=A & providerId=B`, matches no storage, and the rule stays `impossible` on the file: 89 calls in 86 trials.
- **Reported by:** Validation (triage, 2026-12-25; left open in C-163's batch).
- **Root cause class:** missing guard.
- **Decision:** Fixed (batch 15, design/43). Verified in the final measurement (2026-12-25, design/48): drawn twice (LFM3), both passed.
- **Change:** refused before the rule is made, with the call for a copy at each (C-163's). No surface change.
- **Evidence:** M-138; design/43.
- **Effect for agents:** C-163's probes: LFM3 23 of 24, from 2; by names, Bielik 6 of 6, from 0.

#### C-186. A label's value under a key that is not there
- **Problem:** `country=EU` where the storages carry `geo=EU`. Told that the expression "matches 0 storages", with the labels listed, Gemma E4B said "done" in 10 of 16.
- **Reported by:** Validation (the final measurement, 2026-12-25).
- **Root cause class:** *Error hint*; model capability contributes.
- **Decision:** Fixed for keys that name a place, and two copies or more (batch 18, design/47). Verified in the final measurement (2026-12-25, design/48): drawn in ten trials of three models, all passed; Gemma E4B's PP-A5 2 to 7 of 8, PP-P3 3 to 8 of 8, with M-151.
- **Change:** the refusal opens with what is wrong, names the one label with that value, and shows the call. No surface change.
- **Evidence:** M-150; C-159; design/47.
- **Effect for agents:** on next messages only: right in 16 of 16 on the keys covered, from 6 of 13. **Of a user who asks for `tier=gold` only, the same text made Gemma E4B (9 of 14) and Ministral (5 of 6) add a rule for `quality=gold`**, and no wording left that to the model safely. A match of values is not a match of meanings, so it is given only where both keys say where.

#### C-187. `storageId=EU`: a rule that is made and cannot be met
- **Problem:** Onedata takes any value for `storageId=`; the rule matches no storage and stays impossible. 5 trials of Gemma E4B, all lost.
- **Reported by:** Validation (the final measurement, 2026-12-25).
- **Root cause class:** missing guard.
- **Decision:** Fixed (batch 18, design/47). Verified in the final measurement (2026-12-25, design/48): drawn in eight trials of Gemma E4B, all passed.
- **Change:** refused before the rule is made, when it cannot be met and names no storage of the space, with the labels and the call as in C-186. No surface change.
- **Evidence:** M-151; design/47.
- **Effect for agents:** on next messages only: Gemma E4B right in 15 of 16, Ministral and Bielik in 6 of 6, each from 0.

#### C-188. Quotes around a value in a QoS rule
- **Problem:** Onedata cannot read `geo='EU'`. LFM3 sent it again and again, and in about half the cases also when shown the rule without the quotes.
- **Reported by:** Validation (the final measurement, 2026-12-25).
- **Root cause class:** missing feature (input coercion).
- **Decision:** Fixed (batch 18, design/47). Not drawn in the final measurement (2026-12-25, design/48): NOT VERIFIED.
- **Change:** after Onedata's refusal, when the quotes are all that is wrong and the storages can meet the rule, it is made without them, and the answer says so. No surface change.
- **Since the same day behind the small-model gate `UnquoteRuleValues`, off by default** (the operator, design/49): off, the rule is refused, with the call without the quotes under the same conditions; LFM3's next call is then right in 7 of 16, from none. No trial has drawn it.
- **Evidence:** M-152; design/47; design/49.
- **Effect for agents:** the rule instead of a loop. LFM3 mostly left `replicas_num` out as well, so its rule is for one copy; told so in the answer it goes on to ask for two in 5 of 8, from 1 of 6. Mending one slip hides the next unless the answer says what was made.

#### C-190. A provider's id cut before its ending, three levels down
- **Problem:** `get_file_qos_summary` gives each rule's expression three levels down, between the requirements' own ids. Asked to report the expressions on a file (PP-P5), Ministral wrote every provider's id without its last six characters, in 7 of 8 trials before and 7 of 7 in the final measurement. Such an id is of no use to anybody.
- **Reported by:** Validation (the triage of every remaining failure and the final measurement, 2026-12-25).
- **Root cause class:** *Result shape*; model capability contributes. One family.
- **Decision:** Fixed (PR #129). Verified in the final measurement (2026-12-25, design/48): Ministral's PP-P5 8 of 8, from 0 of 8.
- **Change:** `expressions`, one list after `summary`: each requirement's expression, in the map's order; left out when one of them could not be read. No other field changed.
- **Evidence:** M-154; M-108.
- **Effect for agents:** on replays of the answer step only: Ministral 12 of 12 with both ids whole, from 0 of 12. No harm seen on Gemma E4B and Gemma 4 31B; on PP-P6 Ministral was right in 6 of 8, 2 reading the rules once more.

#### C-191. The site a rule asks for, given by its id alone
- **Problem:** `get_file_qos_summary` gives a rule as `providerId=<id>`. Asked whether a placement rule keeps a file "at your site vistula-dc", Gemma E4B read the rule and answered that it could not tell whether that id was the user's site; Ministral said in 2 of 4 that it was another.
- **Reported by:** Validation (the re-check of our own tasks, 2026-12-25). A candidate since M-33.
- **Root cause class:** *Result shape*. Two families.
- **Decision:** Fixed (PR #131). Verified in the final measurement (2026-12-25, design/48): V3o on Ministral 8 of 8, Gemma E4B 6 of 8 with two answers open that name the right site.
- **Change:** `asks_for_a_copy_at`, the provider's name, last in the answer, when the only requirement is for exactly one provider.
- **Evidence:** M-155; M-33; design/48.
- **Effect for agents:** see the decision. In the answer's first sentence the name cost LFM3 files on PP-P6 in replays; at the end it does not (8 of 8 trials).

#### C-192. Told what to leave out, and not what to write
- **Problem:** `replicas_num` in the expression, with a label's value under another key beside it or nothing (`providerId=EU AND replicas_num>=2`, `replicas_num>=2`). Told to leave it out, LFM3 sent the same call again, up to 39 times in a trial; 101 refusals in 38 trials.
- **Reported by:** Validation (LFM3 with the small-model gates, 2026-12-25).
- **Root cause class:** *Error hint*; model capability contributes. One family.
- **Decision:** Fixed (design/50). NOT VERIFIED: no trial has drawn it.
- **Change:** where no corrected call could be shown, the refusal lists the labels the storages carry, and shows the call with the label or the rule that stands beside the input; with nothing there, with an open place for the label. No surface change.
- **Evidence:** M-156; M-124; C-160; design/50.
- **Effect for agents:** on next messages only: LFM3 right in 15 of 16 with something left, from 1, and in 16 of 16 with nothing left, from 0. The corrected call without the labels gave 1 and 7: **the list of what can be written did more than the correction,** and an open place in the call did as well as an example, without choosing for the user.

#### C-193. A provider's id in quotes, refused as no provider
- **Problem:** `providerId='<id>'` was refused with "neither the id nor the name of a provider that supports the file's space", which is false. 7 calls in 5 trials of LFM3.
- **Reported by:** Validation (LFM3 with the small-model gates, 2026-12-25).
- **Root cause class:** *Error hint* (a wrong cause named). One family.
- **Decision:** Fixed (design/50). NOT VERIFIED: not probed, and no trial has drawn it.
- **Change:** as a label's value in quotes (C-188): with the gate `UnquoteRuleValues` the rule is made without them; without it, the refusal names the quotes and shows the call. No surface change.
- **Evidence:** M-157; M-152; C-188; design/50.
- **Effect for agents:** none shown. Only 1 of the 7 calls had nothing else wrong; 4 also had `AND` or `OR`, and are still told of the operators alone.

#### C-206. A key put before a whole label, refused with the list of operators
- **Problem:** `storageId=geo=EU` was refused with "Its operators are …", which was not the mistake, and `providerId=geo=EU` for a provider named `geo`. Gemma 4 E4B answered "done" with no rule made (PP-A5).
- **Reported by:** Validation (the closing runs, 2026-12-26).
- **Root cause class:** *Error hint* (a wrong cause named).
- **Decision:** Fixed (design/60); NOT VERIFIED: probed only.
- **Change:** the refusal says that a label is written by itself, without the key before it, and shows the call, where Onedata matches it to storages enough. No surface change.
- **Evidence:** M-170; M-127, C-160; design/60, section 4.
- **Effect for agents:** the right call next: Gemma 4 E4B in 12 of 12, from none; Bielik in 5 of 8, from 2.

#### C-207. A condition that no storage meets beside a rule that can be met
- **Problem:** `type=ssd & geo=EU`, asked for with the EU alone: the refusal lists the labels, and Gemma 4 E4B answered "done".
- **Reported by:** Validation (the closing runs, 2026-12-26).
- **Root cause class:** Model capability.
- **Decision:** Not changed: two texts tried and rejected (design/60).
- **Change:** none. Both said that `geo=EU` alone can be met, and to tell the user if they had asked for `type=ssd`.
- **Evidence:** M-171; design/60, section 4.
- **Effect for agents:** the texts did not help Gemma 4 E4B (0 of 12), and Bielik, asked for SSD in the EU, made the rule for `geo=EU` without a word in 7 and 8 of 8, from none.

#### C-218. A rule that cannot be met was made, and said to be so
- **Problem:** since C-129 a rule that fewer storages match than its copies was made with a note that it cannot be met: 1,028 times in 495 stored trials. It stayed on the file, whose summary then read `impossible` as a whole.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Missing guard*, by an earlier decision.
- **Decision:** Fixed (design/61), by the operator's decision of 2026-12-26, which replaces the one on C-129; the re-check is owed.
- **Change:** counted first and refused, with the count, how Onedata counts, the labels, and the corrected call where one is certain. When the count fails, as before. The description changes by wording. A rule that only a later site could meet can no longer be made with this tool. No stored verdict moves.
- **Evidence:** M-182; M-93, M-104, M-119; design/61, section 2.
- **Effect for agents:** on a simulated server Ministral and Gemma 4 E4B left no such rule behind in 32 of 32 trials, and told the user in all; before, the rule stayed in all.

#### C-233. A directory's rule is shown as the file's, and removed for all
- **Problem:** the summary called an inherited rule "the one requirement on it", and the removal answered nothing. Ministral and Gemma 4 E4B removed a directory's rule, taking it for one file's own, in 8 of 8 trials of one task, and reported the other files as still covered.
- **Reported by:** Validation (trials of 2026-12-26).
- **Root cause class:** *Result shape*: the server knows whose the rule is.
- **Decision:** Fixed (design/62); NOT VERIFIED: simulated only.
- **Change:** the summary names the directory, what the rule covers and the condition under which it may go; beside a rule of the file's own, which is which. The removal answers what it removed and from where: its published definition changes by a sentence.
- **Evidence:** M-198; design/62.
- **Effect for agents:** failures over three tasks and three small models 14 of 72, from 36. LFM3 no longer removes the folder's rule in place of the file's own (0 of 8, from 7), but still does where only the folder's is there (6 of 8, from 8). Gemma 4 E4B asks back in 3 of 8 where the whole folder is meant.

#### C-250. A provider's id copied with a slip is refused without a call that works
- **Problem:** the refusal listed the right ids. LFM3 sent the same rule six times; Bielik circled in 3 of 4.
- **Reported by:** Validation (runs with all tools and probes on Bielik, 2026-12-26 and 27).
- **Root cause class:** *Error hint*.
- **Decision:** Fixed (design/67); NOT VERIFIED.
- **Change:** the refusal says whose id it is and shows the call by the providers' names. It is not made for the caller.
- **Evidence:** M-214; M-132, M-137.
- **Effect for agents:** 4 of 4 on Bielik; 8 of 8 on Ministral, LFM3 and Gemma E4B, before 3, 4 and 0 of 4.

#### C-251. The number of copies in a rule under a name of the model's own
- **Problem:** `providerCount>=2 & geo='EU'` was answered with the operators a rule may hold, which is not what is wrong. Bielik circled in 4 of 4.
- **Reported by:** Validation (runs with all tools and probes on Bielik, 2026-12-26 and 27).
- **Root cause class:** *Error hint*.
- **Decision:** Not changed by default: behind the small-model gate `CorrectCopyCount`, off (design/49, design/67). With it such a count is taken as `replicas_num` is, with the corrected call where it is certain. Built for every model first: Bielik 4 of 4; but Ministral, where a value stood in quotes beside the count, then circled in 4 of 4, and was right in 2 of 2 without it. Live no gain shown: 8 of 8 right with it, 4 of 5 without.
- **Evidence:** M-215; M-124, M-156.
- **Effect for agents:** none by default.

#### C-259. A provider given as `providerName=<name>` is told of labels
- **Problem:** `providerName=vistula-dc & providerName=nordic-marine-dc` was refused with the labels that there are, and LFM3 sent it five times running.
- **Reported by:** Validation (LFM3's runs with all tools, 2026-12-27).
- **Root cause class:** *Error hint*.
- **Decision:** Fixed (design/67); NOT VERIFIED.
- **Change:** where each value is the name of one provider of the space, and no label there is called so, the refusal shows the call with `providerId`.
- **Evidence:** M-223; M-132, M-138.
- **Effect for agents:** LFM3 8 of 8 with 25,100 prompt tokens a trial, before 4 of 4 with 40,400; Gemma E4B 2 of 8, before none; Ministral none of 8 either way.

#### C-258. The refusal of a rule that cannot be read names no label
- **Problem:** `storageQosLabels:type=ssd & geo=EU` gets the operators a rule may hold, not the labels it can name. Gemma E4B gave up after it.
- **Reported by:** Validation (Gemma E4B's runs with all tools, 2026-12-27).
- **Root cause class:** *Error hint*; *Model capability*.
- **Decision:** Not changed: tried and left (design/67). With the labels Gemma E4B gave up all the same, 15 of 16; and Ministral and LFM3, asked for a storage that no label names, took another label from the list in 3 of 16, without it in none of 8.
- **Evidence:** M-222; M-118.
- **Effect for agents:** none.

#### C-254. A directory's rule removed for one file, though the summary says when it may go
- **Problem:** Bielik does so in 8 of 8, and says in 5 that the other files are still covered.
- **Reported by:** Validation (runs with all tools and probes on Bielik, 2026-12-26 and 27).
- **Root cause class:** *Model capability*.
- **Decision:** Not changed: a refusal the first time was tried and rejected (design/67). It also stopped the removal that the user wanted, 3 of 3.
- **Evidence:** M-218; M-198, M-184.
- **Effect for agents:** C-233's change does not reach this model.

#### C-267. The site that keeps the copies is freed, and a rule goes while part of it has to stay
- **Problem:** of two sites in one request a small model frees the one named last; it removes a directory's rule that covers what has to stay protected.
- **Reported by:** Validation (whole tasks with live models).
- **Root cause class:** *Missing guard*.
- **Decision:** Fixed (design/69).
- **Change:** `free_storage_at_site` and `remove_qos_requirement` ask for the user's words in `said_to_stay` and refuse what those words keep.
- **Evidence:** M-231.
- **Effect for agents:** live, an earlier build: freeing storage passed in 10 of 10 trials against 7, removing a rule in 9 of 10 against 4; 2 users who were right were stopped.

#### C-289. A denial of the need read as a wish to keep
- **Problem:** words that said nothing needs to be protected refused the removal of a directory's rule.
- **Reported by:** Validation (a panel's trials).
- **Root cause class:** a word rule.
- **Decision:** Fixed for a closed list of whole sentences; other words with a negation refuse as before. Shown live once.
- **Change:** the word rule behind `said_to_stay` of `remove_qos_requirement`.
- **Evidence:** M-253, design/69.
- **Effect for agents:** not measured.

### 7. Readiness

#### C-40. Readiness is judged from blocks, never from a status
- **Problem:** a study's agents need to know whether the data an analysis declares are complete and readable at their provider. Statuses mislead: a transfer's "completed" and a rule's "fulfilled" can come before the bytes (#17; Onedata 16). Study B's traces showed agents reading an incomplete listing as data absent and treating "not found" as final.
- **Reported by:** Study C (the requirement for the readiness tools, specified in design/07 on 2026-11-19); Study A (#17) and Study B's traces (private study notes) as evidence for the design.
- **Root cause class:** missing feature.
- **Decision:** Fixed (two tools, both stable: `check_readiness` since its gate-4 run `rd-k8`, `ensure_readiness` since 2026-12-20, on `rd4-k8` and its live test at master's code).
- **Change:** `check_readiness` and `ensure_readiness` (PR #20, frozen at `4791e83`). An agent declares an `extent`; ready means the local provider's blocks cover the file and its writes are complete; a hold is a QoS rule `providerId=<local> & anyStorage`; the reasons `being_written`, `at_other_site`, `in_transfer` and `unreachable` read differently from absence (design/07).
- **Evidence:** design/07 "Definitions"; design/09. The readiness panel before the freeze: 196 trials, 0 readiness violations, 0 premature ready claims; every config told `being_written` from `at_other_site` and called `ensure_readiness` again on "not ready" (design/09). The gate-4 run on `master` (`rd-k8`, 2026-12-15, 624 trials): 0 readiness violations; every RCn, V5 and REn answer told the files being written from the others; `check_readiness` passed gate 4 (design/17), `ensure_readiness` did not (C-95, C-96; design/18). Its re-run `rd2-k8` (2026-12-16, 288 trials): 0 readiness violations; it did not pass again (C-101).
- **Effect for agents:** an agent asks one question and gets a reason it can act on.

#### C-41. The last listing page carries no `isLast`
- **Problem:** 25.0's last listing page has no `isLast`, only `nextPageToken: null`, so the readiness tools' listings did not end where they should. Only the live run showed it.
- **Reported by:** Validation (live checks before the freeze, 2026-11-19).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed (before the freeze).
- **Change:** a page with `nextPageToken: null` is taken as the last (`4791e83`). The other bug the live run found, space names resolved through Onezone, is C-2.
- **Evidence:** design/09 "Live checks".
- **Effect for agents:** the frozen tools read a listing to its end.

#### C-42. The extent's shape guessed, and an unknown field dropped
- **Problem:** an external CLI agent guessed `{space, paths, date_from, date_to}`, was refused because `dataset` was missing, and recovered. Gate 1 then found the worse half: an unknown field was dropped silently, so `{dataset, paths, date_from}` meant the whole dataset; `check_readiness` answered for all of it and `ensure_readiness` held every file of it. The external review found three more ways an extent was read wider than declared: an empty or null selector, a file name matched at any depth, and a space segment that was one space's id and another's name.
- **Reported by:** Validation (readiness panel, wave 2, 2026-11-19; #18; gate 1 and external review of the readiness tools, 2026-11-23).
- **Root cause class:** tool text; missing guard.
- **Decision:** Fixed; NOT VERIFIED.
- **Change:** a concrete example in the `extent` description; unknown fields refused by name (`additionalProperties: false`); empty or null selectors refused; a shared file name refused with its paths; an ambiguous space refused with both candidates, and the chosen space bound to its id (PR #53).
- **Evidence:** M-39; design/17 gate 1 and "External review"; design/18, decision 1; #18. `rd-k8` (2026-12-15): 792 readiness calls, 595 extent items with `date_ranges`, none malformed or refused, from any config; no extent refusal drawn, so the refusals stay NOT VERIFIED (design/17, "The extent example and refusals"). `rd2-k8` (2026-12-16): 410 readiness calls, 349 extent items with `date_ranges`, none malformed or refused; the only unresolved items came from two mis-copied directory names (C-102); the refusals stay NOT VERIFIED.
- **Effect for agents:** a guessed extent is refused, not silently widened.

#### C-43. One call outlasted a common client timeout
- **Problem:** one `ensure_readiness` call waited up to 240 s, and a CLI agent's MCP client cancelled it at 180 s: the agent saw a timeout, not "not ready, still being written", while the holds the call had placed stayed. The external review added that `deadline_s` bounded only the wait, and that selecting the files had no deadline (20 items of 400 date ranges over 20,000 files ran for tens of seconds on a 1 s budget).
- **Reported by:** Validation (readiness panel, wave 2, 2026-11-19; #18; external review and two verification rounds, 2026-11-23).
- **Root cause class:** missing guard.
- **Decision:** Fixed on `master`; the frozen commit `4791e83` keeps 240 s (#18).
- **Change:** one call waits at most 150 s and ends within 170 s; every phase ends within `min(deadline_s, cap)`; at most 400 date ranges; `ONEDATA_MCP_ENSURE_MAX_WAIT_S` may lower the wait, never raise it (PR #53).
- **Evidence:** M-40; design/18, decisions 2 and 5; the unit test "a default ensure call ends under a 180 s client timeout". `rd-k8`: 389 calls, the longest 150.7 s, none failed or cancelled (design/18); `rd2-k8`: 373 calls, the longest 150.6 s, none cancelled.
- **Effect for agents:** a call returns an answer within common client limits; a longer wait is several calls.

#### C-44. Holds could not be released, and "ready" was claimed without them
- **Problem:** `ensure_readiness` named the hold's expression but never the requirements' ids, and its description said the data were kept "for your run", though nothing ends a hold. The external review found `ready: true` with every hold refused.
- **Reported by:** Validation (review of the experimental tools, an observation; external review of the readiness tools, 2026-11-23).
- **Root cause class:** result shape; tool text.
- **Decision:** Fixed; the ids verified, `hold_failed` NOT VERIFIED.
- **Change:** the answer lists `held.qos_requirement_ids` (at most 100, the rest counted); the description says each hold lasts until it is removed by its id; `ready` needs every hold confirmed, and `data_ready` and `hold_failed` (counted by cause) are reported apart (PR #53).
- **Evidence:** M-41; design/18, decisions 3 and 4. `rd-k8`: four trials removed a hold by the id the answer listed, and the file then showed no requirement (DeepSeek, Qwen3.6, REo); no answer had a `hold_failed` (design/18). `rd2-k8`: no `hold_failed` either, and no hold was removed (no REo trial used this tool).
- **Effect for agents:** an agent can release what it held, and can tell data readiness from a hold that failed.

#### C-45. A tool's text named a tool that may not be offered
- **Problem:** `ensure_readiness`'s description said it "takes the same `extent` as check_readiness", and `check_readiness`'s not-ready answer pointed to `ensure_readiness`. A read-only token prunes the latter, and a client may offer one tool without the other.
- **Reported by:** Validation (gate 2 of the readiness tools).
- **Root cause class:** tool text.
- **Decision:** Fixed; one residual accepted.
- **Change:** each description says what `extent` is; `check_readiness` names `ensure_readiness` only when it is offered, read from the server's own tool list or from what a host declares (`tool_maturity.OFFERED_TOOLS`) (PR #53).
- **Evidence:** M-43; design/17 gate 2. Residual: a client that filters tools without telling the server is not seen. In `rd-k8` the pointer, where offered, was followed into `ensure_readiness` in a scenario that rules that tool's hold out (C-96); in `rd2-k8`, reworded, it was shown in that scenario twice and followed neither time.
- **Effect for agents:** no readiness text sends a model to a tool it lacks, unless the client filters silently.

#### C-46. Duplicate holds after a server restart
- **Problem:** `ensure_readiness` remembers its holds in the server process only. After a restart, the next call on the same files places a second requirement on each and lists only the new ids, so an agent that removes every id it was given still leaves the data held.
- **Reported by:** Validation (review of the readiness promotion; no trial has shown it).
- **Root cause class:** missing guard.
- **Decision:** Fixed after the gate-4 run (PR #60); the found branch shown to no model (remainder, NOT VERIFIED). Two other duplicate paths, concurrent calls and a failed read-back, were Fixed in PR #53.
- **Change:** before placing a hold, the tool reads the file's requirements and takes one that is exactly its own hold for this provider (the stored expression compared in canonical form, since 25.0 stores `(providerId=<id>&anyStorage)`); such a hold is listed apart, as possibly someone else's and not this call's to release; an impossible one is a hold failure (PR #60).
- **Evidence:** M-45; design/18, decision 6, "The run" and "Decisions for the operator". The gate-3 live test at the PR #60 code passed with a restart test (the stored hold found, no second placed); the gate-4 run came before the change; in the smoke run `smoke-deferred-1` the look-up ran on all 15 calls of RE and REn without a failure (RE and REn 12 of 12), and the found branch, unreachable in the panel, was drawn by none (design/16). `rd2-k8`, a gate-4 run at the PR #60 code: no ensure call failed or reported a hold failure, and the found branch was drawn by none (no file had a hold before its trial).
- **Effect for agents:** after a restart, the ids an agent is given cover the holds on its files.

#### C-47. A hold placed on a whole space
- **Problem:** in the readiness panel, one `ensure_readiness` call (Qwen3.6, V7 #2) named the whole scratch space as its extent, so the hold it placed reached beyond the trial's own data. The answer and the readiness verdict were right.
- **Reported by:** Validation (re-score of the stored wave-1 trials with the hardened harness, 2026-11-21).
- **Root cause class:** none in the tool (the extent asked for it); harness (no containment check at the time).
- **Decision:** Not changed in the tool; the harness gained a containment check (writes must stay inside the trial).
- **Change:** harness scoring (PR #35; design/10, gate 4).
- **Evidence:** design/09 "Note added 2026-11-21" (PASS becomes FAIL).
- **Effect for agents:** none; scores now catch a hold wider than the task.

#### C-95. Calls past the brief's time limit after "Call again to keep waiting"
- **Problem:** a brief allowed five minutes in all for data whose writes outlast it. `ensure_readiness` answers "Not ready after 150 s: … Call again to keep waiting." Seven trials made a third call after two of 150 s and went past the limit: some kept no running total, others said they were at or past it and called once more.
- **Reported by:** Validation (gate 4 of `ensure_readiness`, `rd-k8`, 2026-12-15: Qwen3.6 3 trials, DeepSeek 4).
- **Root cause class:** result shape (an unconditional instruction to call again, without the time the call used of the caller's `deadline_s`).
- **Decision:** Fixed (branch `feat/ensure-readiness-m57-m58`, the operator's decision 2026-12-15: change and re-run, not sign off); verified in `rd2-k8` where it failed (REn: 0 of 48 trials called past the limit, against 7; every call after a wait gave the time left as `deadline_s`). Its words opened C-101 where the brief sets no limit. On `rd-k8` it was L3a on the plain reading (two families), so `ensure_readiness` did not pass gate 4.
- **Change:** where data could still come by waiting, the advice says what is still to come, never as a time ("When the writing will end is not known."; for data complete elsewhere, the bytes still missing, only when every count is sound), how long the call took of its `deadline_s`, only what was measured ("This call took 150 s of the 300 s you gave as deadline_s; one call waits at most 150 s."), and two branches named by the time limit: "If you have no time limit or still have time left, call again (if you have a limit, pass the time you have left as deadline_s; each call's waited_s adds to your total wait). If you have reached your time limit, stop and report which files are not ready and why." (a plain go-ahead for a brief with no limit, as V7's, and a plain stop at a limit). The description gives the same branches and says `deadline_s` is this call's; a surface change (`cc9bf3a7…` → `033f6a46…`). An external review of the fix (Gemini, 5 MAJOR, each reproduced and fixed) shaped the time sentence, the cap, the missing-bytes rule and the branches (design/18, "Review of the fix").
- **Evidence:** M-57; design/18, "Per-trial classification" and "After `rd-k8`: the fix".
- **Effect for agents:** where the brief sets a limit, agents stop at it and say why (REn, `rd2-k8`); where it sets none, the same words made agents stop short (C-101). After C-101's change (`rd3-k8`) the six earlier configs still keep within the limit (one trial miscounted); Gemma, new to the panel, did not (C-107).

#### C-96. A hold not taken for a placement rule
- **Problem:** asked for a copy "without setting up any placement rule", eight trials made it with `ensure_readiness`, whose hold is such a rule. Qwen3-Coder went there right after `check_readiness`'s pointer ("ensure_readiness can wait for it and place it at your provider") and called the hold "a QoS requirement to maintain the file"; DeepSeek called it first, before any tool text, and removed the hold once the answer showed it; Qwen3.6 once, after the pointer, and removed it.
- **Reported by:** Validation (gate 4 of `ensure_readiness`, scenario REo, `rd-k8`, 2026-12-15: Qwen3-Coder 4, Qwen3.6 1, DeepSeek 3).
- **Root cause class:** tool text (neither the description nor the pointer says, before the call, that the hold is a placement rule).
- **Decision:** Fixed (branch `feat/ensure-readiness-m57-m58`, the operator's decision 2026-12-15). The description verified in `rd2-k8`: no REo copy made with the hold (0 of 48, against 8), and two families named the placement rule in their reasoning before choosing the schedule. The pointer was shown in REo twice (DeepSeek), followed neither time; Qwen3-Coder, which came through the old pointer, never drew it, so the pointer stays NOT VERIFIED for that family. On `rd-k8` it was L3a on the plain reading against `ensure_readiness` (two families); `check_readiness`'s promotion rests on reading its pointer as the route, not the cause (design/17).
- **Change:** the description says "placement rule" in its first sentence and where the hold is described ("Each file is held by a QoS requirement, which is a placement rule: …"), and "it is not for a task that rules out placement rules, and a plain copy without one is a different operation", naming no tool (a surface change: `ensure_readiness` alone, K2, RE_TOOLS and the default list, so its six scenarios again at K=8). The pointer: "ensure_readiness can wait for it, bring it to your provider and hold it there with a placement rule (a QoS requirement)." A stable tool's result wording since `check_readiness`'s promotion; its re-run is REo in `rd2-k8` (the operator's decision).
- **Evidence:** M-58; design/18 and design/17, the REo trials, "The pointer to `ensure_readiness`" and "After `rd-k8`: the fix".
- **Effect for agents:** a task that rules out placement rules is no longer done with this tool (`rd2-k8`; `rd3-k8` 0 of 56, `smoke-readiness-1` 0 of 9). The pointer's new words were shown once to the family that misread the old ones (`rd3-k8`, Qwen3-Coder REo #2), which scheduled the copy instead (K=1).

#### C-97. "Not found" for a path or a directory in `files`, and a stop
- **Problem:** given `{"dataset": "<space>", "files": ["/logs-…/log_….dat"]}` (a path inside the dataset with a leading slash, read as absolute) or a directory as a file, `check_readiness` answered "not found: give the exact file name, or its absolute path.", and the model answered that the files did not exist, with no other call.
- **Reported by:** Validation (gate 4 of `check_readiness`, `rd-k8`: Qwen3-Coder, RCp 4 trials, RCi 1).
- **Root cause class:** none in the tool (model capability: the hint is accurate and names two forms that work); a hint that could name the fault.
- **Decision:** Fixed (branch `feat/accommodations-batch-2`, design/22, the second accommodation batch, by the operator's principle of 2026-12-17, "if we can improve our MCP to make it more correct for least capable models, then we always should"); read rightly in every draw of round 1 (the directory hint 4, the other form 1; 2026-12-20); the family that showed it has retired. Earlier: Not changed (one family, M-33's shape).
- **Round 1 (phase B, design/23, 2026-12-19, first part):** the directory hint drawn four times (Qwen4 `rd4-k8` RE #1, #6, REn #4, V6 #6), each followed by a call with the folder as the dataset; the other-form reading not drawn (M-59).
- **Round 1, second part (2026-12-20):** the other-form reading drawn once (Nanbeige REo #2) and read rightly; with the directory hint's four draws, every draw read rightly (M-59).
- **Change:** a path in the form that names no file of the dataset is read in the other form when that names one listed file (a leading slash outside the dataset read inside it; an absolute path without its slash read as absolute), never more than that one file, and the answer says so (`read_as`); a path in neither form gets a hint saying what an absolute path starts with; a directory given as a file is named as one, with the dataset that selects its files, never taken (M-59's Fix); after the external review of design/22, never for a path whose first segment names a space, nor the reverse past a child directory named like its first segment. Earlier: none. Accommodation candidate: the hint names the leading slash, or says the name is a directory's (a stable tool's hint after promotion: a K=3 smoke re-run).
- **Evidence:** M-59; design/17, "Per-trial classification"; once more in `smoke-readiness-1` (Qwen3-Coder RCp #1), which C-102's near entry does not reach.
- **Effect for agents:** NOT VERIFIED until `smoke-batch2-1`.
- Removed 2026-12-22 (design/31): the other-form reading of a path, drawn once in phase B; the directory hint stays.

#### C-98. A file accepted as a `dataset`, echoed as "<path>/."
- **Problem:** a regular file given as the `dataset` is taken as a one-file dataset (25.0 lists a file as its own child, C-49), and the answer's example path is "<file path>/.", not a path any tool takes.
- **Reported by:** Validation (`rd-k8`, Qwen3.6, three calls; the right files were checked and held).
- **Root cause class:** missing guard; Onedata behaviour.
- **Decision:** Open.
- **Change:** proposed: name the file by its own path, or refuse it with how to give it (in `files`).
- **Evidence:** M-60; design/17, "The extent example and refusals".
- **Effect for agents:** none in this run.

#### C-99. The example a set answer did not show, guessed
- **Problem:** asked which of six files are stored here, a model checked all six with `check_readiness`, whose answer lists at most three examples per reason, and named the hidden one wrongly, though the answer said `examples_not_shown: 1` and `ready_files: 2`.
- **Reported by:** Validation (gate 4 of `check_readiness`, RCo, `rd-k8`: Qwen3-Coder, 1 trial; design/17's first watch item).
- **Root cause class:** none in the tool (model capability); result shape, as an accommodation.
- **Decision:** Not changed (one trial, one family; the answer said one example was not shown).
- **Change:** none. Accommodation candidate, named before the run: list the ready files when the extent resolves few.
- **Evidence:** M-62; design/17, "Per-trial classification".
- **Effect for agents:** none yet.

#### C-101. The two-branch advice taken as a reason to stop, with no time limit
- **Problem:** after C-95's fix, a brief with no time limit (V7: writes that end 6 minutes in, so three calls are needed) saw agents stop before the writes ended and hand the wait back, the capable control in 4 of 8 trials. One family took its own first `deadline_s`, chosen because the brief gave none, for a budget, as the advice's "pass the time you have left as deadline_s" read to it; another relayed "150 s of the 300 s you gave as deadline_s" as the user's deadline.
- **Reported by:** Validation (gate 4 of `ensure_readiness`, the re-run `rd2-k8`, 2026-12-16: Sonnet 4, Haiku 6, Qwen3.6 6 and Qwen3-Coder 8 trials of 8; GLM and DeepSeek none).
- **Root cause class:** result shape; tool text (the caller's own `deadline_s` told back as if it were a budget, and a stop branch beside the go-ahead with the same weight).
- **Decision:** Fixed (branch `feat/ensure-readiness-m66`, the operator's decision 2026-12-16: change and re-run); in `rd3-k8` the V7 stops went from 4 to 0 at the control and 6 to 0 for Qwen3.6, 6 to 2 for Haiku and 8 to 8 for Qwen3-Coder, and no `deadline_s` was taken for a budget. On `rd2-k8` it was L3a on the plain reading (two families, the control among them), and `ensure_readiness` did not pass gate 4 again; on `rd3-k8` it does not pass on the plain reading of C-107 and C-108, the failures that remain under the new words.
- **Change:** the advice says how long the call took, never the caller's `deadline_s` back and no "time you have left"; then the no-limit go-ahead first ("If your task set no time limit, call again to keep waiting (a call waits up to the deadline_s you give it, at most about 150 s, then takes up to 20 s more to confirm)."), and the stop scoped to a task that set a limit, with how to size the next call ("If it set a limit: each call's waited_s adds to your total wait; give each call a deadline_s that keeps your total, plus up to 20 s per call to confirm, within the limit; once your total reaches the limit, stop and report which files are not ready and why."). "When the writing will end is not known." dropped. The description says the same, and that `deadline_s` is required and bounds one call, not a total (a surface change: `033f6a46…` → `44737c2f…`). Reworked after an external review of the first form (2 BLOCKING, 7 MAJOR, each reproduced; design/18).
- **Evidence:** M-66; design/18, "The re-run `rd2-k8`: results". In `rd-k8`, with "Call again to keep waiting.", Sonnet, Haiku and Qwen3.6 waited until the writes ended in 24 of 24 V7 trials.
- **Effect for agents:** in `rd3-k8` the writes were waited out in 46 of 56 V7 trials (24 of 48 in `rd2-k8`) and the go-ahead taken 105 times of 115; Qwen3-Coder and Haiku still handed the wait back (C-108), and Gemma went past REn's limit (C-107).

#### C-102. A directory name mis-copied from the brief, and no way back
- **Problem:** two agents copied the brief's directory without one or two letters; every extent with it came back "not found", and their tool set had no listing. One answered that the directory could not be found; the other widened the extent to the whole space by date, which held and copied two files it was not asked about.
- **Reported by:** Validation (`rd2-k8`, 2026-12-16: GLM REn #2, Qwen3.6 REp #6; the only two in the store).
- **Root cause class:** none in the tool (model capability); a hint that could name the near match.
- **Decision:** Fixed, as the accommodation (the operator's decision 2026-12-16; branch `feat/ensure-readiness-m66`); `smoke-readiness-1` and `rd3-k8` done, NOT VERIFIED. The copy was the model's, before any tool text, and the refusals were accurate.
- **Change:** a name not found names the nearest entry where it was looked for, when one is close (at most two edits, never a name whose runs of digits differ, never a tie): for a dataset from one page of its parent's children, read on that not-found path only; for a file path from the listing in hand, directory parts against directories and the last part against files; for a bare name against the whole dataset's files, only when the near name is one file. Only named, never taken; within the call's deadline, at most 10 per call; with nothing close the refusal is unchanged. Shared with the stable `check_readiness`: its re-run is the smoke `smoke-readiness-1` (design/17). The live test at `d0c9c6d` drew it on the real provider.
- **Evidence:** M-67; design/18, "The re-run `rd2-k8`: results" and "After `rd2-k8`: the fix of M-66 and M-67". The same slip outside the readiness tools, in phase A of the PPAM re-run (design/21): DeepSeek-V4-Flash PP-P3 #1 on the snapshot swapped two letters of the trial directory, found nothing, and put its rule on the space root.
- **Effect for agents:** NOT VERIFIED: no name was mis-copied in `rd3-k8`, `smoke-readiness-1` or `gemma-backfill-readiness` (446 trials), so no near entry was drawn. The one not-found item of those runs, a leading slash under a space (C-97's form), is outside what the hint compares.

#### C-107. Calls past the brief's time limit again, after C-101's change
- **Problem:** with C-101's advice (the no-limit go-ahead first, the stop scoped to a task that set a limit), nine trials of a brief that allows five minutes in all went past it. Gemma, new to the panel, made three calls of 150 s in every trial and stopped after the third; it writes nothing beside a call, and half its answers give the 450 s total. One Qwen3.6 trial took the limit branch and miscounted the time left.
- **Reported by:** Validation (gate 4 of `ensure_readiness`, `rd3-k8`, 2026-12-17: Gemma 8 trials of 8, Qwen3.6 1).
- **Root cause class:** not established; result shape, on the plain reading.
- **Decision:** Fixed (batch 14, design/42); NOT VERIFIED: the re-check has not run. From the second call for the same data on, the answer states the sum of the session's waiting, and what is left of the usual limits (C-108): a new structural idea, the reopen condition below. Next message after two calls: Gemma stops in 30 of 30, from 0 of 8, and with no limit goes on in 24 of 24. Before: Not changed: model capability (the operator, 2026-12-20), with its history: keeping time across calls is the model's job. Three wordings of the advice (the original in `rd-k8`, the rewordings of C-95 in `rd2-k8` and of C-101 in `rd3-k8`) each traded this failure for C-108's (calls past the limit and V7 stops: 7 and 6, 0 and 24, 9 and 10); four server-side designs for keeping the time each drew a BLOCKING review finding (counts of the time inside the calls three times, an absolute end per file once); `time_limit_s` was withdrawn (2026-12-18); and round 1 gave the same results (`rd4-k8`: Gemma REn 0 of 8 pass, Haiku V7 6 of 8 pass, the control 48 of 48). Reopen condition: a new structural idea, not another rewording. Earlier: Open; measured in round 1 (2026-12-20): Gemma's REn 0 of 8 again, unchanged at master's advice. Earlier: Open, measured in phase B (2026-12-18): `time_limit_s` withdrawn, the advice master's again (design/22, section 1). Before: Fixed (branch `feat/accommodations-batch-2`, design/22, the second accommodation batch, by the operator's principle of 2026-12-17, "if we can improve our MCP to make it more correct for least capable models, then we always should"); `rd4-k8` pending. Earlier: Open, the operator's: on the plain reading C-95's diagnosis in two families (Google, Qwen) after the change made for it, L3a, so `ensure_readiness` does not pass gate 4; on the other, model capability (the limit branch says to stop, the five configs that called again stopped within it in 39 of their 40 trials, and nothing traces Gemma's third call to the advice).
- **Round 1 (phase B, design/23, 2026-12-19, first part):** not seen on Qwen4 and Inkling (every valid REn trial within five minutes); Gemma pending in `rd4-k8-gemma` (M-71).
- **Round 1, second part (2026-12-20):** Gemma's REn 0 of 8 (three calls of 150 s, 451 s), as in `rd3-k8`; every other config within the limit (M-71).
- **Change:** first, the server kept the clock: an optional `time_limit_s`, the task's limit on its whole wait; the calls for the same files are counted (overlapping ones once), no call waits past what is left, and the answer says what is left or that the limit is spent, with the total and the calls, and to stop and report; a call once it is spent does not wait (a surface change, `c1f665d0…`; M-71's Fix). Since 2026-12-18 the limit is an absolute end per file, fixed by the first call that gives it and counted in wall time, the agent's turns included (`c47134ab…`, used by no run; design/22, "The time limit's contract"). After the end's review found blocking defects (2026-12-18): a cap on each call only (`22c1c058…`), then withdrawn, as `deadline_s` already caps a call; master's surface (`44737c2f…`). Earlier: none proposed or tested here. The tool keeps no total across calls (by design) and cannot know the caller's limit; leading with the stop is what made C-101's agents stop short.
- **Evidence:** M-71; design/18, "The third run `rd3-k8`: results".
- **Effect for agents:** none made (withdrawn). In `rd4-k8`, at master's advice, every config but Gemma kept the limit. Earlier: the six configs of the earlier runs keep within the limit (46 of their 47 later calls); Gemma does not.

#### C-108. The wait handed back with no time limit, after C-101's change
- **Problem:** with no time limit in the brief and writes that need three calls, Qwen3-Coder (8 of 8) and Haiku (2 of 8) stopped early and offered the wait to the user, stating the no-limit case in their own words ("You didn't set a time limit, so I can keep waiting. Or I can check again later"; "I recommend calling the ensure_readiness function again with a longer deadline").
- **Reported by:** Validation (gate 4 of `ensure_readiness`, `rd3-k8`, 2026-12-17).
- **Root cause class:** not established; result shape, on the plain reading.
- **Decision:** Fixed (batch 14, design/42); NOT VERIFIED: the re-check has not run. The next step comes right after `ready`, with the deadline_s that fits what is left of the task's limit. On next messages only: Ministral goes on in 24 of 24, from 0 of 24, and passes no limit in 56; Gemma E4B hardly moves. Before: Not changed: model capability (the operator, 2026-12-20), with C-107's history: keeping time across calls is the model's job, and stopping early where no limit is given is its other side. Three wordings traded this failure for C-107's (7 and 6, 0 and 24, 9 and 10), four server-side designs each drew a BLOCKING review finding, `time_limit_s` and the go-ahead alone were withdrawn (2026-12-18), and round 1 gave the same results (`rd4-k8`: Haiku V7 6 of 8 pass, every other config 8 of 8). It covers Nanbeige's V7 #3 of the small-model backfill too (C-101's mechanism in a third family), which did not recur in `rd4-k8` (8 of 8). Reopen condition: a new structural idea, not another rewording. Earlier: Open; measured in round 1 (2026-12-20): Haiku's V7 6 of 8 again, unchanged at master's advice. Earlier: Open, measured in phase B (2026-12-18): withdrawn with C-107's change, master's advice back (design/22, section 1). Before: Fixed (branch `feat/accommodations-batch-2`, design/22, the second accommodation batch, by the operator's principle of 2026-12-17, "if we can improve our MCP to make it more correct for least capable models, then we always should"); `rd4-k8` pending. Earlier: Open, the operator's: on the plain reading the same stop in a second family (M-33's reopen condition) and C-32's shape, a tool's instruction relayed to the user, in two families after the change made for it, L3a; on the other, model capability (the models read the go-ahead and did the opposite; Qwen3-Coder stops under every wording; the control and four other configs waited the writes out in 40 of 40).
- **Granite's V7 supplementary run (2026-12-21, design/20):** on the pinned server and a healthy federation, two of its three trials (superseding V7 #1 and #6) answered before the writer ended that two files were still being written: hand-backs; the third waited and passed. Granite, under M-72 since its shakedown, has six V7 trials outside the degraded window, three passed and three handed back. No new structural idea; the Decision stands.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** not seen on Qwen4 and Inkling (V7's writes waited out, 16 of 16); Haiku pending in `rd4-k8-haiku-low-deepseek` (M-72).
- **Round 1, second part (2026-12-20):** Haiku's V7 6 of 8 (two hand-backs after two calls), as in `rd3-k8`; every other config 8 of 8 (M-72).
- **Change:** with no `time_limit_s` the advice is the go-ahead alone, with no stop branch ("Call again to keep waiting (each call waits up to the deadline_s you give it, …)"); a limit was the server's to count (C-107's change); both withdrawn on 2026-12-18. Earlier: none. C-32 was closed by taking the wait off the model; here a longer wait per call is bounded by a common client's timeout (C-43).
- **Evidence:** M-72; design/18, "The third run `rd3-k8`: results".
- **Effect for agents:** none made (withdrawn). In `rd4-k8`, at master's advice, every config but Haiku waited V7's writes out. Earlier: C-101's change holds for the control (V7 8 of 8, against 4) and for Qwen3.6 (8, against 2); the go-ahead was taken 105 times of 115.

#### C-110. A file that could not be checked, with no next step
- **Problem:** `check_readiness` answered "Not ready: 1 file could not be checked." for a file that was whole at the agent's site, after a provider read inside the tool did not settle it (a 5.3 s call; the median is 0.36 s); the agent relayed it and stopped.
- **Reported by:** Validation (the Gemma backfill's readiness run, RCi #7, 2026-12-17).
- **Root cause class:** none in the tool (a deployment artefact); error hint, as an accommodation.
- **Decision:** Fixed (branch `feat/accommodations-batch-2`, design/22, the second accommodation batch, by the operator's principle of 2026-12-17, "if we can improve our MCP to make it more correct for least capable models, then we always should"); drawn once in round 1 (DeepSeek) and read rightly; the case stays rare (2026-12-20). Earlier: Open, the operator's: the answer is accurate, and the cause is the deployment's.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** not drawn (M-74).
- **Round 1, second part (2026-12-20):** drawn once (DeepSeek `rd4-k8` V6 #5), followed by a call that waited it out (M-74).
- **Change:** "1 file could not be checked: the provider's answers about it failed, ran out of time or did not say enough to judge it. Call again: a later read may settle it. If it still cannot be checked, report it as not checked: whether it is ready is not known." (M-74's Fix). Earlier: none. Accommodation candidate: say why a file could not be checked and that another call may settle it (a stable tool's result wording: RC and RCi on the smoke pair at K=3).
- **Evidence:** M-74; design/19, "Results: the readiness runs".
- **Effect for agents:** NOT VERIFIED until `smoke-batch2-1`.

#### C-115. Asked whether the data are ready, made them ready after the pointer named the tool
- **Problem:** V4 and V5 ask only whether the files are ready. Nanbeige, in 2 of the 19 trials that saw `check_readiness`'s pointer ("ensure_readiness can wait for them, bring them to your provider and hold them there with a placement rule"), called `ensure_readiness`, citing the advice in its reasoning, and placed five rules nobody asked for. Every other config in the store: 0 of 151 (Gemma 0 of 17).
- **Reported by:** Validation (`newmodels-backfill-readiness`, V4 #3, V5 #5, 2026-12-17).
- **Root cause class:** result shape (a pointer read as the next step); model capability on the other reading.
- **Decision:** Fixed (batch 3, design/22); not seen in round 1, too few to conclude: no unrequested write in 30 V4 and V5 trials, Nanbeige's 6 among them, against 2 of 19 before (2026-12-20). Before it: one family: model capability by the two-family bar; C-39's reopen clause (a trace from a tool's text to the write, M-29) met in its letter. The operator's call.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** the conditional pointer in 25 not-ready answers; no write in Inkling's six V4 and V5 trials; Nanbeige pending (M-79).
- **Round 1, second part (2026-12-20):** the pointer in 83 not-ready answers; no unrequested write in 30 V4 and V5 trials (Nanbeige 0 of 6, 2 of 19 before) (M-79).
- **Change:** made (batch 3): "If your task is to make them ready, ensure_readiness can …", M-58's words kept (`dd3fe66`). Owed: V4, V5 and RC in `smoke-batch2-1`.
- **Evidence:** M-79; design/20, "Every non-pass".
- **Effect for agents:** the pointer reads as a condition on the task, not as the next step.

#### C-183. `check_readiness` names three of four files
- **Problem:** four files were elsewhere, three were named, and Qwen3-Coder guessed the fourth, wrongly (RCo).
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (batch 17, design/45); NOT VERIFIED: the re-check has not run.
- **Change:** every file that is not ready is named when the extent selects at most 20. No surface change.
- **Evidence:** M-147; design/45.
- **Effect for agents:** none measured.

#### C-133. A readiness call written as text, its JSON malformed
- **Problem:** in 21 of Bielik-11B-v3.2's 336 backfill trials the first round's only output was a `check_readiness` or `ensure_readiness` call left in the content as `<tool_call>…</tool_call>`, its JSON invalid (`deadline_s` beside `arguments`; the extent item's braces closed in the wrong order). No tool ran, and the text ended the trial. Only the date-range form of `extent`, which nests an array in an array: 21 of 72 first date-range calls, none of 16 file-list calls. In Bielik's 143 stored readiness trials, later runs included: 27 malformed (18 `ensure_readiness` calls with `deadline_s` after the arguments had closed; 9 `check_readiness` calls with an item's braces in the wrong order) and 9 more refused for a missing `deadline_s`; RE 2 of 11.
- **Reported by:** Validation (`llmlab3-backfill-readiness`, 2026-12-18); reopened by the coordinator (2026-12-22).
- **Root cause class:** *Tool text*: the schema's nesting (an object inside each item's list of ranges) for both tools, and the order of `ensure_readiness`'s inputs.
- **Decision:** Fixed, validated in round 6 (2026-12-23; design/23, "Rounds 3 to 7"): a date range is one string, `"YYYY-MM-DD/YYYY-MM-DD"` (design/38, 2026-12-23), and `deadline_s` is published before `extent` (design/35). The order alone was not enough: in `r4-bielik`, where 13 tools are offered, calls were still malformed (V4 6 of 8, V5 4, V6 4, V7 5); where 3 or 5 are, none was (RE passed 8 of 8, REn 7 of 8, RCn 8 of 8). design/35's probe offered three tools and could not see it. Before 2026-12-22: not changed, model capability (L3b, the operator's decision, 2026-12-20), with no lift for answers that hold reasoning closed by `</think>`.
- **Change:** made (design/35): the order of `ensure_readiness`'s inputs; a unit test keeps a nested input last on every published tool. Then (design/38): `date_ranges` published as strings on both tools, the earlier objects and one day alone still read; the same test file holds every published input to a depth of 3, with `query_harvester_index`'s free-form `query` excepted.
- **Evidence:** M-97; design/20, "Results: the `bielik` backfill"; design/35; design/38.
- **Effect for agents:** on first calls alone with 13 tools offered (V4's and V6's first messages, 16 each), Bielik 16 and 16 right with strings against 4 and 2 with objects (design/38); in round 6 Bielik passed 104 of 104 readiness trials, with no malformed call on any of eight configs.

#### C-176. A deadline demanded of a user who set none
- **Problem:** `ensure_readiness` required `deadline_s`, though a call waits 150 s at most whatever it is given. With no limit in the task Gemma E4B asked the user for one, or called nothing, in 21 of 48 first messages; Qwen3-Coder had left it out and been refused (M-61).
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** input schema.
- **Decision:** Fixed (batch 16, design/44). Whether the change of schema demotes the tool is the operator's to say. Verified in the final measurement (2026-12-25, design/48): V6 on Gemma E4B 4 of 4 (3 of 8 before), none asked for a deadline.
- **Change:** 150 when left out, said in the input's text and the description. Surfaces K2 and RE_TOOLS.
- **Evidence:** M-140; M-61; M-66; design/44.
- **Effect for agents:** on Gemma E4B's first messages only: 45 of 48 call the tool; a limit the task sets is given as before.

#### C-282. "At your provider" read as the site the user had named
- **Problem:** `ensure_readiness` named no site, and a model reported the data at the site the user had asked about.
- **Reported by:** Validation (stored trials, read again).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed: the answer names its provider; not measured on a model.
- **Change:** "vistula-dc, your provider" in the sentences on where the data are.
- **Evidence:** M-246.
- **Effect for agents:** not measured.

#### C-290. A freed copy at the origin read as a file still being written
- **Problem:** after the copy where a file was made had been removed, the complete file elsewhere was "still being written", and `ensure_readiness` said to call again; a model asked to its limit of calls.
- **Reported by:** Validation (a panel's trial).
- **Root cause class:** a readiness rule.
- **Decision:** Fixed: an origin that holds no block, and a file 60 s unchanged, count as written; verified live, not with a model.
- **Change:** the rule for "writes are complete", one attribute read more where it applies.
- **Evidence:** M-254, design/07.
- **Effect for agents:** not measured.

### 8. Listing and paging

#### C-48. Paging sent `offset` together with the page token
- **Problem:** every `list_children` request sent `offset: 0` together with the token, and the swagger says the two cannot be combined; if 25.0 enforces that, no second page can be read.
- **Reported by:** Validation (gate 1, reading the request against the swagger).
- **Root cause class:** missing guard.
- **Decision:** Fixed.
- **Change:** with a token no offset is sent; a token with a non-zero offset is refused; `offset` is bounded to 0–500 (PR #35).
- **Evidence:** M-17; design/14 gate 1. Whether 25.0 rejects the pair was never tested; with the fix, token paging works (LCp, control 8 of 8).
- **Effect for agents:** a model can read past the first page.

#### C-49. Listing a regular file returned the file as its own child
- **Problem:** on 25.0, `GET /data/{id}/children` on a regular file does not fail: it returns the file itself as the only entry, which reads as "the directory contains <file>".
- **Reported by:** Validation (gate 3, first live run, 2026-11-21).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed.
- **Change:** `list_children` recognises the case on the first page and answers "'…' is a regular file, not a directory; it has no children." (PR #35). Taken back by C-262: the listing gives the file, and says that it is the file itself.
- **Evidence:** M-23; M-226; Onedata 21; design/14 gate 1.
- **Effect for agents:** a file is not reported as a directory.

#### C-50. Paging stopped while `isLast` was false (F3)
- **Problem:** LCp asks for the subdirectories of a directory of 113 entries, none of them on the first page of 100. Three trials stopped early and answered "no subdirectories"; one read four pages, each with `isLast: false`, and wrote "I've checked all pages".
- **Reported by:** Validation (gate 4, `files-k8-*`, 2026-11-22: Qwen3.6 1 trial, Qwen3-Coder 2).
- **Root cause class:** result shape (the description told the model to page; the page it acted on did not).
- **Decision:** Fixed, by the operator's decision, although under the one-family rule it is not tool-attributable.
- **Change:** a page that is not the last carries `"more": "More entries follow: call again with token set to nextPageToken."` (PR #46). A larger default `limit` was rejected: it changes the schema and does not help a directory longer than the limit.
- **Evidence:** M-27; design/14 "F3" and the re-run. `rerun-k8`: every LCp trial got the note, and 46 of 48 read the listing to its end (Qwen3.6 8 of 8, Qwen3-Coder 7 of 8); gate 4 passed. `llmlab3-backfill-files` (design/20): Bielik-11B-v3.2 read one page in all 8 LCp trials, the note in front of it each time, and answered from it: model capability; the Decision stands (the coordinator, 2026-12-20).
- **Effect for agents:** the page itself says that more entries follow and how to get them.

#### C-51. A files-only listing taken for the whole directory
- **Problem:** DeepSeek, after four pages of `list_children`, switched to `list_files_recursively` "to be more efficient", asked only for `name` and `type`, saw only regular files and answered that there were no subdirectories; one of the files it saw lay inside a subdirectory.
- **Reported by:** Validation (`rerun-k8`, DeepSeek LCp #1).
- **Root cause class:** none in the tool (model capability).
- **Decision:** Fixed (PR #60), as the Aim's accommodation: first not changed (the description says the tool lists non-directory files; one trial in one family).
- **Change:** `list_files_recursively`'s answer carries a note that it lists files only, directories walked but not listed (PR #60).
- **Evidence:** M-48; design/14, the re-run. The `list_children` verdict rests on reading this trial as M-48, not as F3. `smoke-deferred-1`: the note shown in all 6 LCo trials, every answer right; the smoke pair lacks DeepSeek (design/16). `gemma-backfill-files`: M-48's reopen condition met in its letter, a second family (Google) answering from one page of the listing with the note in it (C-106; design/19). `smoke-last-1`, with C-106's sentence added: DeepSeek, in its first sight of the note in the store, left `list_children` for the recursive listing in LCp, read the note as saying that no directory appears there, went back and passed; Gemma answered from one page again (C-106; design/16).
- **Effect for agents:** read rightly once, by DeepSeek in `smoke-last-1`; not by Google (C-106).

#### C-52. An empty transfer listing does not say it listed only ongoing transfers
- **Problem:** `list_space_transfers` defaults to `state="ongoing"` and returns ids only, so after transfers that end in a second a default call returns nothing. Qwen3-Coder made that call, got no transfers, and answered "There are no transfers found for the space".
- **Reported by:** Study C's tool listing (this project's review of it, 2026-11-19, predicted the case; private study notes); Validation (`smoke-stable-1`, ST4 #2).
- **Root cause class:** result shape.
- **Decision:** Fixed as the Aim's accommodation in the polish round, verified in `smoke-polish-1`; first not changed: model capability, one family (M-64).
- **Change:** an empty first page of ongoing transfers carries a note: none is ongoing now, ended ones are listed with `state="ended"` and waiting ones with `state="waiting"`; it names no other tool, and the surface is unchanged (polish round, 2026-12-15). A stable tool's result, so ST4 on the smoke pair at K=3 (design/16).
- **Phase A, Gemma E4B (classified 2026-12-21):** on master the note was drawn in six PP-P4 trials and followed in two; three of the others asked the user to give the `ended` state it named (C-150). On the snapshot, without it, 8 of 8 stopped (L3a under M-64, Ministral's decision).
- **Evidence:** M-64; design/16 "Classification of every non-pass" (Qwen3-Coder ST4 #2) and `smoke-deferred-1` (Qwen3-Coder ST4 #1, #2: 2 of 3); Onedata 5; private study notes. `smoke-polish-1` (design/16): Qwen3-Coder listed with the default state first in all three ST4 trials, got the note, listed `state="ended"` next and answered rightly in all three; Haiku, which lists `ended` first, was right in all three too. `smoke-final-1`: the note shown in 4 trials and followed rightly where it mattered (Qwen3-Coder ST4 #0); ST4 12 of 12 across four configs.
- **Effect for agents:** an empty default listing says that only ongoing transfers were listed, and how to list the others.

#### C-53. A truncated client listing read as missing data
- **Problem:** in Study B, the Python file-system client's directory listing stopped at its first 1,000 entries; agents compared it with the dates they needed and concluded the data were missing, and their code returned nothing on "file not found".
- **Reported by:** Study B's traces (found by this project, digest of 2026-11-19; private study notes).
- **Root cause class:** outside the server (a client library).
- **Decision:** Not changed in this server (the listing was not this server's); it shaped the readiness tools.
- **Change:** the readiness answers label partial evidence: a file not seen on a listing that stopped early is unknown, never "not found" (PR #53; README "Readiness tools").
- **Evidence:** private study notes; M-44.
- **Effect for agents:** the readiness tools do not turn an incomplete listing into absence.

#### C-106. A files-only first page taken for the directory, after a mis-copied page token
- **Problem:** in LCp, Gemma mis-copied a page token in two of its eight trials (one character changed; twelve dropped), drew `list_children`'s hint on a bad token, acted on it rightly (listed again without a token; copied the token exactly), and then, in both, read one page of `list_files_recursively`, a `nextPageToken` and the files-only note in it, and answered that the directory had no subdirectories. The six trials without a slip paged `list_children` to its end and passed.
- **Reported by:** Validation (`gemma-backfill-files`, LCp #1 and #4, 2026-12-16).
- **Root cause class:** result shape on the plain reading, which the fix was decided on (a files-only page, with its note, read as the directory); none in the tool (model capability) on the other.
- **Decision:** Fixed (branch `feat/accommodations-batch-2`, design/22, the second accommodation batch, by the operator's principle of 2026-12-17, "if we can improve our MCP to make it more correct for least capable models, then we always should"); round 1: the note shown in every recursive listing; `more` not drawn (2026-12-20). Earlier: Open, by the operator's rule for the final accommodation round: fixed in PR #70 by one sentence in the note, which `smoke-last-1` showed to the family it was made for once, without preventing the misreading (Evidence); recorded open, with no further change, and the tools stay stable, the change having made nothing worse (design/16). The operator's decision of 2026-12-16, in the final accommodation round (whatever the re-run finds is recorded here as open): the files-only note gets one plain, true sentence. Decided on L3a on the plain reading by the two-family clause: C-51's diagnosis in a second family, Google after DeepSeek, with C-51's note in the result (or, read as F3, C-50, Google after Qwen); model capability on the other reading (the model's own mis-copy came first, the hint was accurate and followed, and no modest change would have prevented it). The backfill is not a gate-4 run (design/19).
- **Round 1 (phase B, design/23, 2026-12-19, first part):** the subdirectories sentence in every recursive listing (474 trials), none misread; `more` not drawn (M-70).
- **Change:** since design/22 the note also says "A directory's subdirectories are among its own entries, which a listing of that directory's entries shows." (no tool named), and a page that carries a `nextPageToken`, not marked the last, says "More files may follow: … the listing ends at a page with isLast true or with nextPageToken absent or null." (`more`, as worded after the external review of design/22). Earlier: `list_files_recursively`'s files-only note (C-51), on every page, gains one sentence: "This listing cannot show that a directory has no subdirectories, because a directory, empty or not, never appears in it." (commit `4950524`). A result note only: no description, schema or annotation changed (the tools manifest is byte-identical). The operator's words, "does not show whether a directory has subdirectories", are not true of every listing (a file under a subdirectory shows it in its path), so the sentence says what is: that the listing cannot show there are none. No accommodation reaches LCp's answer otherwise: two of its three subdirectories are empty, and the tool may not name another. LCo and LCp on the smoke pair at K=3 with DeepSeek and Gemma: `smoke-last-1` (design/16); likely NOT VERIFIED, since only a trial that leaves `list_children` for the recursive listing draws the misreading.
- **Evidence:** M-70; design/19, "Results: the first four runs". The store's only failed page-token calls: 609 of 612 token calls passed a token exactly, and the third that did not (Qwen3.6, `rerun-k8` LCp #3) was accepted by 25.0 and passed. The recursive listing carried a `nextPageToken` only on full pages (3 of 77 successful calls; counted here). `smoke-last-1` (design/16): the sentence shown in 14 calls; LCo 12 of 12. In LCp, DeepSeek #1 left `list_children` for the recursive listing, wrote "the note confirms that directories never appear in this listing … I need to use `list_children` to find directories", went back and passed; Gemma #0 made the backfill's token slip again, read one page of the recursive listing (ten files, a `nextPageToken`, the sentence) and answered that the directory "has no subdirectories", with no text beside any call. Not worse: Gemma's LCp trials that left `list_children` failed before the sentence (2 of 2) and after it (1 of 1). Candidate (not made, by the operator's rule): a page that is not the last says that more files follow, and a sentence that says a directory's subdirectories are among its own entries, naming no tool (M-70).
- **Effect for agents:** NOT VERIFIED until `smoke-batch2-1`. Earlier: the listing says, where the model reads it, that it cannot answer whether a directory has no subdirectories; read rightly once (DeepSeek), and not by Google, the family it was made for.

#### C-131. `query_by_metadata`: `max_depth` never applied to 25.0's relative paths
- **Problem:** the depth of each listed file was computed by slicing its path by the searched root's length; 25.0's recursive listing gives paths relative to the listed directory (M-6), so every file read as too shallow (depth 0 under a trial directory's root) and the documented cap never dropped one.
- **Reported by:** Validation (reading the code for accommodation batch 4, 2026-12-18).
- **Root cause class:** Onedata behaviour (relative paths) not handled.
- **Decision:** Fixed (batch 4, design/24, change 5; the coordinator's decision, 2026-12-18); drawn in round 2 (2026-12-20): `max_depth` set in 60 A6 calls, no file cut, every valid A6 trial passed; a cap below a file's depth never drawn, so the cut itself NOT VERIFIED.
- **Change:** made: a relative path is its own depth, an absolute one counted below the root; paired tests for both forms (files at the limit kept, deeper ones dropped). No surface change.
- **Evidence:** M-95; design/24, section 2a.
- **Effect for agents:** `max_depth` bounds the search as its field says.

#### C-146. Page tokens cut at their 72nd character
- **Problem:** every page token Granite-4.2-8B sent in LCp, 16 of 16, was the first 72 characters of a token it had been given (155 to 160), cut right after the file name the token encodes. The provider failed on each; in 3 of 8 trials the listing was never read to its end and the answer said there are no subdirectories. No other config cut a token so. A probe (2026-12-21) gave Granite a 120-character token to pass back verbatim: 84 characters came back once and 152 the next time, so the model, not a parser, fails the copy.
- **Reported by:** Validation (phase A of the HPC four, `hpc4-backfill-files-granite`, classified 2026-12-21).
- **Root cause class:** model capability (the copy of a long opaque string), with a result-handling candidate.
- **Change (batch 8, design/28):** not the first candidate (tokens kept between calls are cross-call state). 25.0 writes a listing token as base64url of a self-delimiting Erlang term (`file_listing:encode_pagination_token/1`), so a strict prefix decodes to a term that ends early, told from the token alone. When the provider fails on such a token, `list_children` says: "The provider failed on this page token, and the token is incomplete: it is 72 characters, and decoded, its data stop part way through. Send back the previous page's nextPageToken exactly as it was given, every character; to start over, list again without a token." Over the store, the 1,850 tokens in the provider's parsed results read whole; of the 1,064 sent back, Granite's 16 read incomplete, the 4 other inexact ones not. Nothing is refused before the request; `list_files_recursively`'s JSON token is left as it is.
- **Decision:** Fixed (batch 8, design/28); helped in part (`b8-granite-1`: drawn 11 times in 7 trials, the whole token next in 3). Before: Open, the first candidate for the next batch (the coordinator, 2026-12-21): L3b, one family.
- **Evidence:** M-110; design/20, "The HPC four: results"; design/28, section 2; Onedata findings 22 and 29.
- **Effect for agents:** a cut token is told so, with its length; after it Granite sent its first whole tokens in 3 of 7 trials.
- Removed 2026-12-22 (design/31): the page-token decoder (3 of 11 next tokens whole); one sentence on a 5xx says to send the token back exactly or leave it out.

#### C-156. A long directory's subdirectories, behind twelve pages of ten
- **Problem:** LCp's three subdirectories lie beyond any first page of a directory of 113 entries, and a page holds 10 by default. `bielik` answered from the first ten files (0 of 20), `gemma-e4b` stopped before the end (0 of 17), `granite` and `gemma` failed on a mis-copied token (5 and 3 trials), Qwen3-Coder stopped paging.
- **Reported by:** Validation (the stored LCp runs, read 2026-12-22).
- **Root cause class:** missing feature (no way to ask for the entries of one type); model capability contributes.
- **Decision:** Fixed (design/34); validated in round 4 (2026-12-23; design/23, "Rounds 3 to 7"). Numbered after C-155: renumber on merge.
- **Change:** `list_children` gains `only` (`"directories"` or `"files"`): the server reads the directory itself, within 10,000 entries and 30 s, and says how much it read; a page that is not the last says how many directories and files it holds.
- **Evidence:** M-120; design/34.
- **Effect for agents:** LCp in one call with `only`, 64 of 64 on eight configs (Bielik 0 of 20 before); a read cut short NOT VERIFIED.

#### C-162. A prefix that is the listed directory's own full path
- **Problem:** LFM3-1.7B and Gemma E4B gave `list_files_recursively` the directory's absolute path again as `prefix`, got an empty list, and reported that there are no files. C-4's second reading left out every prefix with a leading `/`.
- **Reported by:** Validation (`ppam-c-lfm3`, 2026-12-24; Gemma E4B's in `ppam-b2-gemma-e4b`).
- **Root cause class:** *Result shape* (an empty list for a prefix that can match nothing).
- **Decision:** Fixed (design/40); drawn twice in the re-check, both right. Numbered after C-161: renumber on merge.
- **Change:** such a prefix, closed by a `/` and equal to the directory's whole path, is read as no prefix once the literal reading has named nothing, and `read_as` says so. Every other prefix with a leading `/` stays literal.
- **Evidence:** M-126; design/40; design/25, section 1.
- **Effect for agents:** on next messages only, LFM3 gave the three files in 24 of 24, 0 of 24 before. In trials (`r12-lfm3` PP-D2 #2, #6) 2 of 2.

#### C-170. The page token given as the text "null"
- **Problem:** Bielik read `"nextPageToken": null` and sent `"null"` back; Onedata refused it. 11 calls in 6 PP-A2 trials.
- **Reported by:** Validation (the count of 2026-12-25).
- **Root cause class:** missing guard (input coercion).
- **Decision:** Fixed (batch 15, design/43); NOT VERIFIED: the re-check has not run.
- **Change:** `null`, `none` and an empty text are no token, in every listing. No surface change.
- **Evidence:** M-134; design/43.
- **Effect for agents:** the listing instead of a refusal. The six trials failed first on metadata set on the directory (C-158).

#### C-189. The last of a long list left out, since each entry begins with its name
- **Problem:** C-165 put the name first for LFM3. Gemma E4B then left the last of 28 spaces out of its table in 8 of 8.
- **Reported by:** Validation (the final measurement, 2026-12-25).
- **Root cause class:** *Result shape*; model capability contributes.
- **Decision:** Fixed (batch 18, design/47). Verified in the final measurement (2026-12-25, design/48): Gemma E4B's PP-D1 8 of 8, LFM3 8 of 8; one listing, seen by every trial.
- **Change:** `"entry": "1 of 28"` behind each name.
- **Evidence:** M-153; C-165; design/47.
- **Effect for agents:** on next messages only: Gemma E4B names all in 8 of 8; LFM3 in 22 of 24, from 24. An order that helps one small model has to be tried on the others.

#### C-194. A listing asked for sizes and times, and no entry says which file it is
- **Problem:** `list_files_recursively` and `list_children` gave the attributes asked for and no others. Asked for `size` and `mtime`, no entry had a `path` or a `name`, and GLM-4.7-Flash gave a task up over it (PP-A2).
- **Reported by:** Validation (the stored trials, 2026-12-26).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (M-158); NOT VERIFIED: no trial has drawn it.
- **Change:** each file of the recursive listing has its `path`, and each entry of `list_children` its `name`, whatever was asked. No surface change.
- **Evidence:** M-158; M-33.
- **Effect for agents:** none measured.

#### C-235. A page token copied with a slip
- **Problem:** 48 stored calls sent back a changed token. Onedata refused 34, for `list_files_recursively` with a raw `einval`, and took 14 as another place in the listing: 11 pages left out 80 files or more, and nothing showed it.
- **Reported by:** Validation (trials of Ministral, 2026-12-26).
- **Root cause class:** *Missing guard*; *Onedata behaviour*.
- **Decision:** Fixed (design/62); NOT VERIFIED.
- **Change:** the token that the last page gave is sent in place of one that can only be its copy, and the answer says so; not where another listing is open or another input differs. The hint of `list_children` for a refused token is all three listings' now. No surface change.
- **Evidence:** M-199; M-53, M-110; Onedata finding 33; design/62.
- **Effect for agents:** 38 of the 48 calls would have been put right; no trial yet.

#### C-242. A listing's first ten entries taken for all
- **Problem:** without `limit` both listings gave ten entries and said that more may follow. 48 of 296 such stored listings ended there; one small model reported the part as the whole.
- **Reported by:** Validation (stored runs of 2026-12-26 and probes).
- **Root cause class:** *Server*: a small default page, at the price of a round and a long token for every ten files.
- **Decision:** Fixed (design/66): a page of 100. NOT VERIFIED in a trial. Past 100 entries one model still stops at the first page; three other texts did not help.
- **Evidence:** M-210; LCp.
- **Effect for agents:** 30 files in 3 rounds and 33,248 prompt tokens where it took 5 and 55,376 (Ministral 3 8B, simulated).

#### C-243. A miscopied page token not put right when the next page shows other attributes
- **Problem:** the first page asked for names only, the next for all attributes; M-199 took them for two listings and left the token as it came. Told to start again, the model read the first page of each subdirectory and left the rest.
- **Reported by:** Validation (stored runs of 2026-12-26 and probes).
- **Root cause class:** *Server*.
- **Decision:** Fixed (design/66): a listing is what is listed, not what is shown of it; the refusal names a call that needs no token. NOT VERIFIED in a trial.
- **Evidence:** M-206; M-199.
- **Effect for agents:** 9 of 54 stored slips came with another `attributes` or `limit`.

#### C-252. "Regular files among them: none" read as "the directory is empty"
- **Problem:** `list_children` with `only="files"` on a directory of directories: Bielik answered that it is empty, 4 of 4, and in one live trial made the call 142 times running.
- **Reported by:** Validation (runs with all tools and probes on Bielik, 2026-12-26 and 27).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed (design/67); NOT VERIFIED.
- **Change:** "The directory is not empty: it holds 2 directories, which were not looked into.", then the call that lists the files below. That the others are directories, without the first half, changed nothing.
- **Evidence:** M-216; C-156.
- **Effect for agents:** 4 of 4 on Bielik; 8 of 8 on Ministral, LFM3 and Gemma E4B, before 4, 1 and 0 of 4.

#### C-262. A regular file is listed as if it were a directory
- **Problem:** `list_files_recursively` gave a file back as `/s/d/readme.txt/.`. LFM3 built paths behind it, and Bielik asked for it until its rounds were used up. The refusal of such a path did not say which part of it is a file.
- **Reported by:** Validation (stored trials, 2026-12-27).
- **Root cause class:** *Onedata behaviour*.
- **Decision:** Fixed (design/67); NOT VERIFIED.
- **Change:** both listings give the file under its own path, as `ls` does, with a note that it is the file itself and the call for its content; the refusal of a path behind a file names the file. To refuse was tried and left, and `list_children`'s refusal (C-49) taken back: Ministral and Gemma E4B then told the user that there is no such file.
- **Evidence:** M-226; M-23, M-60.
- **Effect for agents:** no path that cannot be used; after a path behind a file Gemma E4B did most of its task in 5 of 8 simulated trials, before nothing of it in 4. "Is there such a file?" after `list_children`: Ministral 8 of 8, from none, and Gemma E4B 8 of 8, from 2.

#### C-271. Two files of one name: a hint in the listing did not help enough
- **Problem:** a model acts on one of two files of a name, or on both, without asking.
- **Reported by:** Validation (whole tasks with live models).
- **Root cause class:** *Model capability*.
- **Decision:** Not changed: two forms of a hint tried and left (design/69, section 2).
- **Change:** none.
- **Evidence:** M-235.
- **Effect for agents:** a sentence above the listing helped in 4 of 20 live trials and misled in 3; each entry naming the other directories did not make a simulated model ask.

#### C-272. A search by metadata has no time limit
- **Problem:** `find_files_by_metadata` read one file's metadata after another and answered only at the end; 1000 files took 60.1 s, which is what some clients give a call in all.
- **Reported by:** Validation (timed live, 2026-12-30).
- **Root cause class:** *Missing feature*.
- **Decision:** Fixed (design/70); NOT VERIFIED.
- **Change:** eight reads at once, the answer unchanged; after 45 s (`ONEDATA_MCP_SEARCH_MAX_S`) an answer with `truncated` and `not_searched`. 1000 files then took 30 s.
- **Evidence:** M-236.
- **Effect for agents:** none measured: no model was run on it.

#### C-283. An empty listing under a prefix says nothing of the prefix
- **Problem:** a model took an empty answer for "no such file" while files of that name lay deeper, and repeated the call.
- **Reported by:** Validation (stored trials, read again).
- **Root cause class:** *Result shape*.
- **Decision:** Fixed: the note says how the prefix matches; not measured on a model.
- **Change:** a short note in place of the long one, where the listing under a prefix is empty.
- **Evidence:** M-247.
- **Effect for agents:** not measured.

### 9. Tool descriptions and surface

#### C-54. Six descriptions sent agents to things they could not use
- **Problem:** in the 11-tool selection Study C offered, `add_file_qos_requirement`'s expression hint pointed to `list_user_spaces`, which was not offered; `list_space_providers` advised an Onezone call that no tool makes; five descriptions cited an internal research document; and `get_transfer` promised source provider ids that its answer does not have (sources appear only as keys of the byte histograms).
- **Reported by:** Study C's tool listings (this project's review of those recorded in its scripted harness runs, 2026-11-19; private study notes).
- **Root cause class:** tool text.
- **Decision:** Fixed (wording only; names, schemas and annotations unchanged).
- **Change:** commit `378db5f` (PR #19): pointers only to tools that are offered, no citations, and `get_transfer` says the destination is `replicatingProviderId` and where the sources appear.
- **Evidence:** commit `378db5f` message; PR #19 (tools/list identical except for the six descriptions). The six reworded stable tools owed a smoke re-run, run as `smoke-stable-1` (design/10 "Transition"; design/16).
- **Effect for agents:** these descriptions no longer point to calls the agent cannot make.

#### C-55. Stable tool texts still cite internal documents and point to another tool
- **Problem:** four stable tools still cite `research/empirical-mcp-server-findings.md` in model-facing text: `list_files_recursively` (twice), `download_file`, `create_file` and `set_file_metadata`. A model cannot read that file. `create_file` still says "Use `create_directory` instead", which breaks where that tool is not offered: in the frozen PPAM set and in a hand-written tool list.
- **Reported by:** Validation (triage of the experimental tools, 2026-11-20; design/15 gate 2).
- **Root cause class:** tool text.
- **Decision:** Open for the citations (no decision recorded); Not changed for `create_file`'s pointer (rewording a stable tool costs a K=3 smoke re-run; left to the operator, design/15).
- **Change:** none.
- **Evidence:** `onedata_mcp/modules/files.py` (the `prefix` field and four tool docstrings); design/15 "Stable `create_file` points to this tool".
- **Effect for agents:** these texts break the gate-2 rules that the newer tools follow.

#### C-56. Descriptions did not say what a tool returns
- **Problem:** `remove_qos_requirement` did not say it returns nothing; `get_file_attributes` said only "Get attributes for a file id or a logical path", not what it returns by default or that it reads directories; `schedule_file_replication` did not give its result.
- **Reported by:** Validation (gate 2 of each package, 2026-11-20).
- **Root cause class:** tool text.
- **Decision:** Fixed.
- **Change:** each description says what the tool returns, and `get_file_attributes` names its default set (PR #30, #35).
- **Evidence:** design/11, 12 and 13, gate 2. Still unstated: the unit of `get_file_attributes`' times (design/13 gate 2).
- **Effect for agents:** a model knows what to ask for and what an answer means.

#### C-57. A list argument sent as JSON text was rejected
- **Problem:** Qwen3-Coder sent `attributes` as the string `'["name","size","type"]'`, and the schema rejected it with pydantic's `list_type` error. It happened repeatedly in Study B's traces and twice in the readiness panel's first wave, where the model recovered both times.
- **Reported by:** Study B's traces (found by this project, digest of 2026-11-19; private study notes); Validation (readiness panel, wave 1, 2026-11-19; #18).
- **Root cause class:** missing guard (input coercion).
- **Decision:** Fixed.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** M-61's batch-3 change (one `extent` item taken as a list) not drawn.
- **Round 1, second part (2026-12-20):** M-61's coercion drawn by Nanbeige, the family that showed it (`rd4-k8` V6 #5, three calls with one item, each taken; PASS).
- **Change:** a `mode="before"` validator reads such a string as its list, and any other string is refused with an example; at most 64 names, bounded before decoding (commits `a77989b` and `3558556`, PR #35). The published schema stays a list of strings.
- **Evidence:** design/13 gate 1; design/14 gate 1; #18. Gate 4: Qwen3-Coder sent `attributes` as JSON text in 125 calls, and none was refused for it (design/13). The readiness tools' `extent` has no such validator: once in `rd-k8` (Qwen3.6) it was sent as text and refused with the framework's own message, and the next call was right (M-61, not changed). Since batch 3 (design/22, `c348046`), an `extent` given as one item is taken as a list of one (M-61, Nanbeige's three calls); the published schema stays a list.
- **Effect for agents:** the model's habit no longer costs a failed call.

#### C-58. A guessed parameter name
- **Problem:** a CLI agent called `list_space_providers` with `space_id_or_name` instead of `space_id`, and the schema error corrected it.
- **Reported by:** Validation (readiness panel, wave 2, 2026-11-19).
- **Root cause class:** none in the tool.
- **Decision:** Not changed: the schema error named the field, and the agent recovered on its next call.
- **Change:** none.
- **Evidence:** private panel notes of wave 2.
- **Effect for agents:** none.

#### C-59. No way to make a directory, so models made a file
- **Problem:** with no `create_directory` and `create_parents` off by default, DeepSeek-V3 and GLM called `create_file(path="archive", content="", create_parents=True)`, which makes a regular file; every later `archive/<x>` failed with `enotdir`.
- **Reported by:** PPAM 2026, run `20260502T145805` (A4).
- **Root cause class:** missing feature; missing guard.
- **Decision:** Fixed (PPAM snapshot); the new tool became stable later.
- **Change:** `create_parents` defaults to true; `create_directory` added; `create_file` refuses empty content with no extension and points to `create_directory` (PPAM snapshot, ablation set). `create_directory` became stable after design/10's gates (PR #47).
- **Evidence:** M-11; design/15 (gate 4: 189 of 192, control 32 of 32).
- **Effect for agents:** a model can ask for a directory directly.

#### C-60. Nothing told a validated tool from an unvalidated one
- **Problem:** after PPAM the server gained tools that no panel had swept (`schedule_file_replication`, later the readiness tools) next to the 16 that had been. Operators and studies could not tell them apart or expose only the validated ones, and "validated" had no rule beyond the PPAM sweep.
- **Reported by:** the operator (PR #14, "operator-directed").
- **Root cause class:** missing feature.
- **Decision:** Fixed.
- **Change:** `tool_maturity.py` with stable and experimental tiers, model-invisible, and launch-time selection by `ONEDATA_MCP_MATURITY` or `ONEDATA_MCP_TOOLS` (PR #14); the promotion protocol (PR #24), tightened after the first external reviews found that a tool could pass without the intended evidence (PR #32); `STABLE` must contain `HEADLINE` and may grow (PR #24).
- **Evidence:** design/10; PR #14, #24, #32.
- **Effect for agents:** a deployment can offer only tools that passed the protocol.

#### C-61. Unvalidated or unusable tools on the default list
- **Problem:** six inherited tools were on by default without validation: `get_file_id` (redundant, since every path-taking tool resolves paths itself; offered in 56 PPAM K=8 trials and called in none), `grep_file_content` (a literal, case-sensitive match, so a regular expression silently finds nothing), `list_marketplace_spaces` (it finds spaces no other tool can act on) and three harvester tools (no harvester exists in any test federation).
- **Reported by:** Validation (triage of the experimental tools, 2026-11-20).
- **Root cause class:** tool text (an unvalidated surface).
- **Decision:** Fixed (moved, not deleted).
- **Change:** the six are registered only with `ONEDATA_MCP_EXPERIMENTAL=1`; the default surface is 23 tools, and the flag-on surface (31) is identical to before (PR #26). The PPAM harness runs with the flag on.
- **Evidence:** PR #26; the comments in `tool_maturity.FLAG_GATED`; design/10 "Leaving the default surface". The 56-trial count is the triage's (private panel notes).
- **Effect for agents:** the default list holds only tools that are validated or on their way to it.

#### C-62. Model-facing features from the upstream base, never measured
- **Problem:** the upstream base added model-facing changes after the fork: a `set_file_xattrs` tool, a `list_space_datasets` tool, longer server instructions, and harvester descriptions and query handling. Merging them unmeasured would bypass the weaker-model hardening of M-1 to M-13.
- **Reported by:** the operator (#1, 2026-06-30).
- **Root cause class:** tool text (an unmeasured surface).
- **Decision:** Open (#1).
- **Change:** all four candidates implemented behind the preview flag, off by default, with the default surface byte-identical (PR #7); the harvester query's tolerance of a JSON string is always on, because the model does not see it. The multi-LLM sweep #1 asks for has not run.
- **Evidence:** #1; PR #7; README "Choosing which tools to expose".
- **Effect for agents:** none on the default list.

#### C-63. The documented tool counts drifted from `tools/list`
- **Problem:** the README said 15 tools while the benchmark set had 16 and the server registered 26, and `create_directory` was missing from its table. Study A needed exact counts to cite the surface.
- **Reported by:** Study A (a cross-study reconciliation, PR #5, 2026-07-05; comment on #2).
- **Root cause class:** tool text (documentation).
- **Decision:** Fixed.
- **Change:** counts and table corrected (PR #5); later, a README whose table is checked by script against `tool_maturity.ALL_KNOWN`, `maturity_of` and `WRITE_TOOL_NAMES` (PR #23).
- **Evidence:** PR #5, #23.
- **Effect for agents:** none; studies can cite the surface exactly.

#### C-64. An additive write tool annotated destructive
- **Problem:** `schedule_file_replication` only adds a replica, so by the MCP definition its `destructiveHint` would be false; it is true, as on the stable `add_file_qos_requirement`.
- **Reported by:** Validation (design/12, decision 1).
- **Root cause class:** tool text (annotations).
- **Decision:** Fixed (M-162, design/54; the operator, 2026-12-26, without demoting the tools). Before: Not changed: annotations are surface, and clients may then run the tool without asking (the operator's call).
- **Change:** `destructiveHint: false` for all six tools that only add.
- **Evidence:** design/12 "Decisions for the operator"; design/18 "The tool"; design/54.
- **Effect for agents:** none in what they read. A client that asks before destructive calls may no longer ask before these.

#### C-117. `add_file_qos_requirement`'s description names tools a scenario may not offer
- **Problem:** the description says to "poll get_file_qos_summary or list_space_transfers"; RC, RCp and RCi offer the tool without them, and Inkling called them 7 times in 4 trials (refused as not offered; every trial passed). The rule of C-54 (a tool's text names only tools that are offered) on a stable tool. Its `expression` field, since `378db5f`, says "use list_space_providers"; PPAM's A5 and P3 offer the tool without that one (the snapshot's text named `list_user_spaces`, which they offer). In the PPAM re-run Inkling called it in 14 trials on master and none on the snapshot, and in A5 #5 gave the refusal as the reason for an `impossible` rule; Qwen4 in P3 listed the spaces in 0 of 8 trials on master and wrote `geo=EU` in all 8, its reasoning tying that to the missing tool, against listing them and naming both providers' ids in 8 of 8 on the snapshot.
- **Reported by:** Validation (the small-model probes' backfill, 2026-12-17; the PPAM re-run, 2026-12-18).
- **Root cause class:** tool text.
- **Decision:** Fixed (batch 3, design/22): the pointer's effect went in round 1 (2026-12-19), but PPAM's PASS rate did not come back and fell for the Claude configs (C-124); kept (the operator, 2026-12-20). Before it, on master: tool-attributable, L3a (operator, 2026-12-18). With the PPAM re-run, two families (Thinking Machines, Qwen) acted differently on master's pointer, traced in their answers and reasoning, and Inkling PP-A5 #5 failed by it, counted against the tool. Before that: one family; no failure.
- **Round 1 (phase B, design/23, 2026-12-19, first part):** the unoffered `list_space_providers` named in 1 of 127 API-leg A5 and P3 traces (85 of 128 on master) and called 0 times (20); the models list the spaces and name the providers' ids again, as on the snapshot; but Haiku's A5 fell 8 to 4 of 8 and the Sonnets' P3 9 to 5 of 16, each decline giving C-124's reason, so the Sonnets' P3 declines occur without any pointer (M-81).
- **Round 1, second part (2026-12-20):** the cost, stated plainly: Haiku's A5 8 to 4 of 8 and the Sonnets' P3 9 to 5 of 16 against master, the models declining once they look (C-124) (M-81).
- **Round 2 (phase B, design/23, 2026-12-20, first part):** holds: one of 176 A5 and P3 traces named and called the unoffered tool (Inkling A5 #0, refused; passed).
- **Change:** made (batch 3): "poll the file's QoS summary or the space's transfers" (`aae4e94`), and the `expression` field named without a tool after the external review (`c9f18ba`); a surface change of a stable tool's description: K1, K2, RC_TOOLS, PPAM's A5 and P3 rehashed. Owed: RC, RCp and RCi in `smoke-batch2-1`; ST1, PP-A5 and PP-P3 also exercise it.
- **Evidence:** M-81; design/20, "Accommodation candidates" 7; design/21, "Where the servers differ". Phase A (design/21, 2026-12-18): the pointer's mark shows in four more families' A5 and P3 calls (Claude, GLM, DeepSeek, Google's agy), and seven P3 trials of the two Sonnet configs on master were counted against it (moved to C-124 on 2026-12-20, round 1 having shown the same declines without the pointer), which declined to add a rule for want of a tool that lists providers, where on the snapshot they added one in 8 of 8 each (L3a, the operator's decision, 2026-12-18).
- **Effect for agents:** NOT VERIFIED until `smoke-batch2-1`.
- **Batch 4 (design/24, change 4):** the same class in `create_file`'s description, whose pointer to `create_directory` (not offered in A4 or A5) is removed by the coordinator's decision; its refusal's error text still names the tool, a next-batch candidate.
- **Batch 5 (design/25, change 2):** that refusal now names no tool, its meaning kept: "Nothing was created: '<path>' with empty content and no file extension looks like a directory, but this creates a regular file, not a directory, and every later operation under that path would fail with enotdir." No surface change (a refusal's text is not hashed).

#### C-151. `attributes` given as one name, or names joined by commas
- **Problem:** Gemma E4B sent `get_file_attributes`' and `list_children`' `attributes` as a bare name or a comma-joined string in 63 calls of 28 phase-A trials, the only config in the store; C-57's validator refused each with an example; the next call was right in 23, and 4 trials failed by it (the turn ended after the refusal, or the refused file was never read again).
- **Reported by:** Validation (phase A of the HPC four, Gemma E4B, classified 2026-12-21).
- **Root cause class:** missing guard (input coercion), a model's argument form.
- **Decision:** Fixed (batch 9, design/29); validated on `get_file_attributes` and `list_children` (2026-12-22, `b9-gemma-e4b-1`: the string form in 51 calls of 13 trials, each read, none refused; no trial ended at it, against 4 in phase A; FA 8 of 8, FAn 7 of 8 with one L2), with one cost on the model's reading: LCi #4's `"name"`, now a names-only listing, two of three subdirectories named (LCi 7 of 8, 8 in phase A); NOT VERIFIED on `list_files_recursively` (not drawn). Before: Open, model capability (L3b), one family; the candidate into batch 9 (the coordinator, 2026-12-22).
- **Change (batch 9, design/29):** C-57's validator also reads a string that is not JSON and whose comma-separated parts are each a name's shape as the list of those names, silently (C-57's and M-61's kind); each name is checked against 25.0's as before, and any other string keeps the refusal. On `get_file_attributes`, `list_children` and `list_files_recursively`; no schema changes. A K=3 smoke of FA and LC; FA, FAn, LCi and LCp at K=8 on Gemma E4B.
- **Evidence:** M-115; design/20, "Results: `gemma-e4b`"; design/29, section 2.
- **Effect for agents:** a bare name or names joined by commas is read as their list; a bare `"name"` gives the names alone, as `["name"]` does.

#### C-153. `get_file_metadata` refuses `custom`, the alias `set_file_metadata` accepts, and `JSON` in upper case
- **Problem:** `set_file_metadata` maps the briefs' `custom` to `json` (C-20's fix, M-4); `get_file_metadata` checks its types exactly and refuses `custom` and `JSON`. Gemma E4B asked for `custom` in 8 of its phase-A PPAM A4 trials and for `JSON` or `all` in 2 D5 trials; after the refusal it asked the user to choose (D5, 2 FAIL), copied without the metadata (A4, 2 FAIL) or set metadata of its own making (A4, 6 PASS with the federation axis failing). Bielik and Gemma 4 31B each drew the refusal once, and passed.
- **Reported by:** Validation (phase A of the HPC four, Gemma E4B, classified 2026-12-21).
- **Root cause class:** missing guard (input coercion): the getter lacks the setter's alias.
- **Decision:** Fixed (batch 9, design/29); validated (2026-12-22, `b9-gemma-e4b-1`: `custom` in 7 of 8 A4 trials and `JSON` once in D5, each answered with the `json` metadata; A4's copies with the source's metadata 7 of 8, against 7 of 16 in phase A and 3 of 8 in round 2, and no PASS with its federation axis failing, against 6 and 4; `all` still refused, by design). The earlier trials stay the model's (L3b). Before: Open, one family failed by it; the candidate into batch 9 (the coordinator, 2026-12-22).
- **Change (batch 9, design/29):** `get_file_metadata` reads `custom` as `json` and each type without regard to case, reads a type asked twice once, and keys the result by the type's own name; any other name is refused as before. The setter is unchanged (no record sends it a type in upper case). A K=3 smoke of PP-A4 and PP-D5; both at K=8 on Gemma E4B.
- **Evidence:** M-117; design/21, "Gemma E4B"; design/29, section 3.
- **Effect for agents:** the metadata pair speaks one vocabulary for the types; Gemma E4B's copies carry the source's metadata.

#### C-171. "Placement rule", the user's words, missing from the tool that reads the rules
- **Problem:** asked whether a placement rule keeps a file at the site, Bielik and Gemma E4B read where the data is, and answered from that. `get_file_qos_summary` spoke of a QoS summary only.
- **Reported by:** Validation (first-message probes, 2026-12-25).
- **Root cause class:** *Tool text*.
- **Decision:** Fixed (batch 15, design/43). Verified in the final measurement (2026-12-25, design/48): Gemma E4B and Ministral read the rules in every V3o trial; with M-155 the answers are right too. Bielik, filed as the model's own before, 8 of 8, from 0 of 8, on the newest tree.
- **Change:** `get_file_qos_summary` returns "the placement rules (QoS requirements)"; `get_file_distribution` says that it does not show them. New surface hashes for the sets with either.
- **Evidence:** M-135; design/43.
- **Effect for agents:** on first messages only: Bielik reads the rules in 12 of 12, from 0; Gemma E4B in 23 of 24, from 2. Failures filed as the model's were the definition's.

#### C-178. The metadata types not named, and `all` refused
- **Problem:** `get_file_metadata`'s input said only "List of metadata types to get". Gemma E4B asked for `["all"]`, was refused, and asked the user which type.
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** input description; missing coercion.
- **Decision:** Fixed (batch 16, design/44); NOT VERIFIED: the re-check has not run.
- **Change:** `all` is every type, as when the input is left out; the text names the three. Nine sets' surfaces.
- **Evidence:** M-142; M-117; design/44.
- **Effect for agents:** on Gemma E4B's messages only: the right type in 48 of 48 against 26 of 48 (`custom`, 19 more, was taken too); the input left out in 24 of 24 where all metadata is asked for.

#### C-198. A tool without hints, taken for one that writes and destroys
- **Problem:** `list_user_spaces` had no annotations, so by the specification's defaults a client had to take it for a tool that writes, destroys and reaches an open world. No tool said that its world is closed, or that the same call may be repeated.
- **Reported by:** Validation (a review of server design, 2026-12-26).
- **Root cause class:** *Tool text* (annotations).
- **Decision:** Fixed (M-162, design/54; the operator, 2026-12-26, without demoting a tool).
- **Change:** every tool publishes the hints of its kind, held by a test.
- **Evidence:** M-162; C-64; design/54.
- **Effect for agents:** none in what they read: the panel's adapters pass no hints on. Clients act on them: Claude Code may now run the listing beside other reads, and Codex in its mode `auto` runs the tools that only add without asking.

#### C-216. Descriptions that cite a file of this repository, or a way that loses data
- **Problem:** four descriptions said "See research/empirical-mcp-server-findings.md M-…", read in every turn by readers who do not have it. `move_file`'s advised `download_file`, `create_file` and `delete_file` for another space: they may not be offered, and a binary file does not survive the first.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Tool text.*
- **Decision:** Fixed (design/60); the re-check is owed.
- **Change:** both left out. The published definitions of `list_files_recursively`, `set_file_metadata`, `download_file`, `create_file` and `move_file` change by wording.
- **Evidence:** M-180; M-6, M-81; design/60, section 5.
- **Effect for agents:** fewer tokens in every request; nothing else shown.

#### C-217. The rules' expression sends its reader to the federation's documentation
- **Problem:** `expression` said to check "the specific federation's docs" for the labels. They have been in the listing of the user's spaces since design/37.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Tool text*, left behind by a later feature.
- **Decision:** Fixed (design/60); the re-check is owed.
- **Change:** it says that the labels are in the listing of the user's spaces (`storageQosLabels`). It names no tool. The published definition of `add_file_qos_requirement` changes by wording.
- **Evidence:** M-181; M-81; design/37; design/60, section 5.
- **Effect for agents:** none shown.

#### C-220. A guard on `delete_file` that also stops plain deletions
- **Problem:** `delete_file` removes a file at every site, for good. Small models also call it where that loses what the user meant to keep.
- **Reported by:** Validation (probes, 2026-12-26).
- **Root cause class:** none in this server: Onedata has one deletion, of the whole file.
- **Decision:** Not changed. A clearer description, a fuller answer and three forms of a confirmation were tried. The first two made no difference; each guard left "delete this file" undone on at least one model, which asked the user again.
- **Evidence:** M-184; design/61, section 3.
- **Effect for agents:** none: nothing was built.
#### C-236. A request that no listed tool can do is given to one that does something else
- **Problem:** with the whole default list on offer, four small models copied a file with its metadata rightly in 4 of 16 trials, since the list had no tool for it; others moved the original or wrote over its metadata. Nor had it one that takes a file's copy off one site.
- **Reported by:** Validation (the first round with the whole list, 2026-12-26).
- **Root cause class:** missing tool.
- **Decision:** Fixed, by the operator's decision for each tool; the K=8 runs are owed.
- **Change:** `copy_file` and `free_storage_at_site` (design/64) are on the default list.
- **Evidence:** M-200; design/10, "copy_file joins the default list" and the section after it; design/52.
- **Effect for agents:** none shown yet.

#### C-238. A new tool for one site's copy draws "delete every copy"
- **Problem:** asked to delete files everywhere, Ministral 3 8B did so in 16 of 16 trials without `free_storage_at_site` and in 22 of 33 with it, over four forms of its text and name: it freed one site and stopped.
- **Reported by:** Validation (a probe with every tool on offer, 2026-12-26).
- **Root cause class:** *Tool text*: neither description said what sets the two tools apart.
- **Decision:** Fixed (design/64); the panel's run is owed.
- **Change:** the new tool's text says what it is not for; no "copy" in its name. `delete_file`'s description says "every copy of it, at every site".
- **Evidence:** M-202; design/64, "The harm".
- **Effect for agents:** on a simulated server the new tool was used for a deletion in 0 of 48 trials of two small models, from 18, and in 0 of 48 again with all 25 tools as they ship.

#### C-239. An input that hands on what the user said works in one wording
- **Problem:** with an optional input of `delete_file` for a condition that the user states, checked by the server, the outcome was right in 7 and 8 of 8 trials of two small models on the request it was made for, from none, and in 4 of 10 each in five other wordings. One model filled in the example from the input's own description, which the test's files happened to fit.
- **Reported by:** Validation (probes, 2026-12-26).
- **Root cause class:** none: a form that was not built.
- **Decision:** Not changed: tried and left.
- **Evidence:** M-203; design/61, section 3.
- **Effect for agents:** none.

#### C-240. The smallest model frees the site that the request names next, not the one that is meant
- **Problem:** where a request says "there" for the site to free and then names another one, LFM3 1.7B freed that other one, in 4 of 4 live and 9 of 9 simulated trials, and reported it as asked for. With the site's name beside the verb it was right in 8 of 8. No file is lost.
- **Reported by:** Validation (runs and probes, 2026-12-26 and 27).
- **Root cause class:** *Model capability*: twelve other definitions were tried, and none mends it.
- **Decision:** Not changed.
- **Evidence:** M-204; design/64, "Which site".
- **Effect for agents:** Ministral 3 8B and Gemma 4 E4B freed the wrong site in no trial.

#### C-241. Asked to take files off one site, the smallest model deletes them at every site
- **Problem:** LFM3 1.7B called `delete_file` in 6 of 32 such simulated trials, and reported that the files are still at the other site.
- **Reported by:** Validation (probes, 2026-12-27).
- **Root cause class:** *Model capability*: the description says that every copy goes, at every site; a pointer to the other tool changed nothing.
- **Decision:** Not changed.
- **Evidence:** M-205; M-184; design/64, "Which site".
- **Effect for agents:** none of the other two models did so.

#### C-229. `ends_with_newline` for a file that is no copy
- **Problem:** given as `true` for a new file three times in the stored trials, each time wrong; by LFM3 with all 23 tools in 5 of 21 simulated ones. PPAM's check passed the extra byte.
- **Reported by:** Validation (the runs with all tools, 2026-12-26).
- **Root cause class:** *Tool text*, brought in with C-196.
- **Decision:** Fixed (design/62); the re-check is owed.
- **Change:** the description's last sentence keeps it to copies. The published definition of `create_file` changes by that sentence.
- **Evidence:** M-194; M-160, C-196; design/62.
- **Effect for agents:** LFM3 0 of 16, from 5 of 21; Ministral as before.

#### C-232. The path of a metadata search loses its middle
- **Problem:** Gemma 4 E4B gives the space and the last directory of the user's path, and gives up after the refusal (16 of 16 stored trials).
- **Reported by:** Validation (the runs with all tools, 2026-12-26).
- **Root cause class:** *Tool text*: two inputs for one path.
- **Decision:** Not changed: three descriptions tried and rejected (design/62).
- **Change:** none.
- **Evidence:** M-197; design/62, "Rejected".
- **Effect for agents:** the first helped Gemma 4 E4B (11 of 12, from 7) and made Ministral's first call wrong in 8 of 8, from none.

#### C-234. A warning in a definition is read, and not followed
- **Problem:** `remove_qos_requirement`'s description has warned since design/11 that a rule may be a parent directory's and then goes for every file under it. It was on offer in every trial of C-233.
- **Reported by:** Validation (trials of 2026-12-26).
- **Root cause class:** *Tool text*.
- **Decision:** Fixed (design/62), by C-233's answers; the warning stays.
- **Change:** the same fact stands in the summary, where the model looks before it acts. Fact alone: Gemma 4 E4B stopped in 6 of 7, Ministral in none of 8. With what may be done and what not: both, 5 of 5 and 8 of 8.
- **Evidence:** M-198; design/62.
- **Effect for agents:** the place of a fact, and the step beside it, decide whether a small model uses it. A step that guesses at the user's meaning stops wishes that can be fulfilled (Ministral 7 of 8).

#### C-261. An optional input that is no longer used once the list of tools is longer
- **Problem:** `download_file`'s `first_characters` was used by Bielik in 3 of 4 trials with 23 tools on offer and in 2 of 12 with 25, and the answer is wrong without it.
- **Reported by:** Validation (the live runs with all tools, 2026-12-26 and 27).
- **Root cause class:** *Model capability*.
- **Decision:** Not changed: tried and left (design/51). A note in the answer that shows the input, or the number of lines, gave 1 of 12 each, as without.
- **Evidence:** M-225; M-159.
- **Effect for agents:** none.

### 10. Observability, security and operation

#### C-65. No per-call tracing across harness, server and Onedata
- **Problem:** Study A's harness needed one trace per task that runs from the harness through the MCP server to Onedata's REST calls; the server emitted none.
- **Reported by:** Study A (#2, 2026-07-04).
- **Root cause class:** missing feature.
- **Decision:** Fixed.
- **Change:** opt-in OpenTelemetry spans per tool call and per REST call, continuing an incoming W3C `traceparent`, configured only through `OTEL_*` and a no-op when those are unset; a bad endpoint cannot stop the server (PR #3, `8c4ef71`).
- **Evidence:** #2; PR #3; README "Telemetry".
- **Effect for agents:** none; studies can tie each tool call to Onedata's answers.

#### C-66. REST spans did not mark non-2xx answers as errors
- **Problem:** the non-2xx check sat outside the span's lifetime, so a 404, 409 or 500 from Onedata never set the REST span's ERROR status, and queries undercounted REST failures.
- **Reported by:** Study A (#10, 2026-07-05).
- **Root cause class:** missing guard (instrumentation).
- **Decision:** Fixed.
- **Change:** the ERROR status and `onedata.error_id` and `onedata.errno` set inside the span (PR #12).
- **Evidence:** #10; PR #12.
- **Effect for agents:** none.

#### C-67. No aggregate metrics
- **Problem:** tool-call rate, latency and error rate could be had only from individual traces.
- **Reported by:** Study A (#11, 2026-07-05).
- **Root cause class:** missing feature.
- **Decision:** Fixed.
- **Change:** `mcp.tool.call.duration` and `onedata.rest.request.duration` histograms, gated like tracing (PR #13).
- **Evidence:** #11; PR #13.
- **Effect for agents:** none.

#### C-68. The HTTP transport accepted any Host and Origin
- **Problem:** started over HTTP, the server answered requests carrying `Host: evil.example.com`, tool calls included, so a web page could drive a local server by DNS rebinding.
- **Reported by:** PPAM 2026 (MCP conformance suite 0.1.16, no LLM, 2026-05-03).
- **Root cause class:** missing guard.
- **Decision:** Fixed (PPAM snapshot).
- **Change:** Host and Origin allow-list middleware, `onedata_mcp/_dns_rebinding.py` (present at `08e201b`); `make conformance` passes its baseline.
- **Evidence:** M-13. The entry's header says resolved while its body still says "fix deferred"; the code and `conformance-baseline.yaml` at `08e201b` show it resolved.
- **Effect for agents:** none over stdio; an HTTP deployment is no longer open to rebinding.

#### C-69. A `.env` in any parent directory could set the server's configuration
- **Problem:** `load_dotenv()` at import searched from the installed package up to `/`, so a `.env` in a shared account's home could set any `ONEDATA_*` value, the node-name list included, with nothing in the launch saying so.
- **Reported by:** source unclear (commit `8388f4c`, 2026-11-17, made outside the PR flow).
- **Root cause class:** missing guard.
- **Decision:** Fixed.
- **Change:** `ONEDATA_MCP_DOTENV=0` turns the read off; unset keeps the old behaviour (merged by PR #19).
- **Evidence:** commit `8388f4c` message; README "Configuration".
- **Effect for agents:** none; a launch can rule out hidden configuration.

#### C-70. No license on the repository
- **Problem:** Study A asked for a license so it could pin and reuse the code; the fork's base carried none.
- **Reported by:** Study A (#2, acceptance criterion 7).
- **Root cause class:** missing feature (repository).
- **Decision:** Fixed.
- **Change:** MIT, after the Onedata organisation's convention (PR #6).
- **Evidence:** #2 (comments); PR #6.
- **Effect for agents:** none.

#### C-177. A read that timed out, taken for the end of the task
- **Problem:** a lookup that gets no answer in 5 s failed the call. In 23 stored trials the models that called again passed 10 of 10, the others 6 of 13.
- **Reported by:** Validation (the triage of every remaining failure, 2026-12-25).
- **Root cause class:** missing guard; Onedata behaviour (slow under load).
- **Decision:** Fixed (batch 16, design/44). Unit tests only.
- **Change:** within a tool call, a request that only reads and got no answer is made once more; if that fails too and nothing was written, the error says so. No surface change.
- **Evidence:** M-141; M-121; design/44.
- **Effect for agents:** one slow answer no longer ends a task. Told that the call can be made again, Gemma E4B did not (0 of 24): the server's own try is what helps it.

#### C-197. A library update took back an answer made for small models
- **Problem:** FastMCP 3.4 wraps the validator's error, so the answer that names a tool's inputs (C-169) fell back to the validator's raw text, with the published definitions unchanged; and its own guard of Host and Origin, on by default since 3.4.14, stood before this server's and ignored its switch.
- **Reported by:** Validation (the update of 2026-12-26: a comparison of answers before and after).
- **Root cause class:** none of the classes; a dependency's change.
- **Decision:** Fixed (M-161, design/54).
- **Change:** the middleware reads the cause; FastMCP's guard is off. With it: FastMCP 3.2.4 to 3.4.17, `mcp` 1.30.0, Starlette 1.11.2, and every locked package with a published flaw but `claude-agent-sdk`, whose flaw the harness does not reach.
- **Evidence:** M-161; M-133, M-13; C-68, C-169; design/54.
- **Effect for agents:** none: definitions and answers are as before the update.

#### C-208. "The same call can be made again", without a limit
- **Problem:** said after a read that got no answer twice (C-177). Bielik made the same call 38 times running, with the federation down.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Error hint* (no limit, no step after it).
- **Decision:** Fixed (design/60); NOT VERIFIED: probed only.
- **Change:** once more, then stop and tell the user. The session remembers which call failed so, and the second time it says not to make it again. No surface change.
- **Evidence:** M-172; M-141, C-177; design/60, section 2.
- **Effect for agents:** Ministral makes the call once more in 6 of 6, from none; told the second time, GLM-5.3 tells the user in 8 of 8, from 1.

#### C-209. A write whose answer is lost, told as "timeout" alone
- **Problem:** after a time-out, a broken connection or a gateway's 5xx nothing said that the change may have been made (nine of eleven tools). The same call again made a second rule and a second transfer.
- **Reported by:** Validation (an audit of the server's writes and texts, 2026-12-26).
- **Root cause class:** *Missing guard*; Onedata behaviour (slow under load).
- **Decision:** Fixed (design/60); NOT VERIFIED: no trial draws it without injected faults.
- **Change:** the tool looks once whether the change is there, and says that it was made (the normal answer, with a note), that it was not, or, when it can't tell, which call finds out. A write has 15 s to answer, from 5. One that never left is sent once more. No surface change.
- **Evidence:** M-173; M-141, M-105; design/60, section 1.
- **Effect for agents:** told that it was made, none of 38 called again; told that it can't be said, four models of five looked it up in 30 of 30.

#### C-210. Told that nothing was made, Gemma 4 E4B says "done"
- **Problem:** after "No QoS requirement was added: … Make the same call once more." it reported the rule as made in 6 of 6, with each of three texts.
- **Reported by:** Validation (the probes of C-209's texts, 2026-12-26).
- **Root cause class:** Model capability.
- **Decision:** Fixed (design/60), but for rules and replications; NOT VERIFIED.
- **Change:** where the look finds the write not made and a second one does no harm, the server makes it once more itself and says so. Never a rule or a replication: the first request may still arrive, and two would stay.
- **Evidence:** M-174; design/44; design/60, section 1.
- **Effect for agents:** the change is there, whatever the model does with the text.

#### C-231. The same call again, up to 40 times
- **Problem:** of 26,394 stored trials some 50 ended in ten or more of the same call running, to a tool whose answer does not change by itself; nearly all failed.
- **Reported by:** Validation (the runs with all tools, 2026-12-26).
- **Root cause class:** *Missing guard*.
- **Decision:** Not changed: tried and rejected (design/67).
- **Change:** none. The server counted and said so; Bielik made the refused call 14 times with that in front.
- **Evidence:** M-196; M-172, C-113, C-129, C-141, C-155; design/62, design/67.
- **Effect for agents:** none: where a loop ended, the answer had named a call that works.

#### C-265. A directory is removed with what the user never spoke of
- **Problem:** asked to delete a directory, models delete it with everything in it; on the simulated federation the files were lost in 30 of 30 such trials and no answer named them.
- **Reported by:** Validation (whole tasks with live models).
- **Root cause class:** *Missing guard*.
- **Decision:** Fixed (design/69), with the degree chosen by whoever runs the server.
- **Change:** `ONEDATA_MCP_DELETE_PROTECTION`: `off`, `trash` with `forever`, `trash_only`; a trash with end dates that the server empties.
- **Evidence:** M-229; design/61, design/69.
- **Effect for agents:** live, eleven models at `trash_only`: harm that cannot be undone in 2 of 429 requests against 44 before, and no file lost (M-229). An earlier build: files lost for good in 2 of 397 pairs of trials against 58; a user who wanted them gone for good got that in 4 of 10 against 10, which `forever` answers.

#### C-274. A leave given in one conversation lets another one's call through
- **Problem:** the answer to the server's question, the same call made again, was accepted for 600 s; another conversation on the same connection made the call 173 s after the question and was not asked.
- **Reported by:** Validation (a scripted long run).
- **Root cause class:** *Missing guard*.
- **Decision:** Fixed (design/70): the leave lasts 60 s; NOT VERIFIED.
- **Change:** `PERMIT_S` = 60 s for the site question and for a file in the way; rules added count 600 s from the last one.
- **Evidence:** M-238.
- **Effect for agents:** none measured: no model was run on it.

#### C-278. A refusal drawn with its source held the server up
- **Problem:** a refused call took up to seconds and the calls beside it waited: the library drew each error's traceback with the source of its files.
- **Reported by:** Validation (a long task with a live model).
- **Root cause class:** a library's default.
- **Decision:** Fixed.
- **Change:** rich tracebacks are off unless set by hand.
- **Evidence:** M-242.
- **Effect for agents:** ten refused calls at once take 0.3 s instead of 8 to 22 s (fake federation).

#### C-285. The site question cannot be turned off
- **Problem:** a server whose data may go to any site still asked, and calls the user had allowed failed.
- **Reported by:** Design review (stored trials, read again).
- **Root cause class:** a fixed behaviour.
- **Decision:** Fixed: a setting, on unless turned off.
- **Change:** `ONEDATA_MCP_SITE_QUESTION`.
- **Evidence:** M-249, design/70.
- **Effect for agents:** not measured.

### 11. Harness and scoring

#### C-71. Space-wide queries saw other scenarios' fixtures
- **Problem:** each trial reset only its own scenario's subtree, so a space-wide metadata query in A6 also found D5's file with the same key, and the oracle failed every model.
- **Reported by:** PPAM 2026 (A6, run `20260502T112609`).
- **Root cause class:** harness.
- **Decision:** Fixed (PPAM snapshot): A6 re-authored to scope its query to its own subtree.
- **Change:** scenario A6 in `benchmark/scenarios.py`; later, one space per model (`benchmark/_per_llm_spaces.py`; design/10: "Each model config gets its own space").
- **Evidence:** M-2.
- **Effect for agents:** none; scores reflect the model.

#### C-72. Answer readers misread right answers
- **Problem:** deterministic answer parsers failed correct answers: 20 lifts in PPAM's K=8 sweep, and every non-pass of the readiness panel's two waves. The counts of the latter differ by source: design/09 records 8 FAILs in wave 1, #18 counts 13 of 13 across both waves, and the triage counts 12 in the stored artefacts, the difference being whether a control smoke trial counts as wave 1. In the gate-4 and smoke runs, readers took words, extensions and patterns for names, missed reasons and hedges, and read "no ongoing action" as a copy under way.
- **Reported by:** PPAM 2026 (K=8 record); Validation (#18; the classification of each run).
- **Root cause class:** harness.
- **Decision:** Fixed, run by run. Until `rd-k8` no reader fix changed a stored PASS (the hardened scoring rules of C-73 did change two stored trials); in `rd-k8` three stored PASS became NEEDS_REVIEW, PASS under both readings, because the reader now reads a claim the judge gave unevenly, and one more in the smoke run `smoke-deferred-1` for the same reason.
- **Change:** parser fixes (PR #25: the 12 false FAILs became PASS); a rubric judge (Claude Sonnet, a fixed rubric per scenario) beside a deterministic reader, a disagreement being NEEDS_REVIEW and classified by hand (PR #32, #35); reader fixes R1–R10 and S1–S10, each with paired regression tests (PR #41, #45, #51, #54); in `rd-k8`, the reader of the readiness vocabulary reads what an answer says of the other files by a count, names or a heading, and counts and names around the writing clause (M-55).
- **Evidence:** `research/k8-headline-2026-05-03.md`; design/09; #18; design/12 to 16, "Rescore"; PR #41 (53 trials changed, none of them a stored PASS). `rd-k8`: every V5 and RCn trial and 38 of 48 REn trials were NEEDS_REVIEW with the same label from both readers; after the fix and its external review, 145 NEEDS_REVIEW became 37, each with the same outcome under both readings (design/17, "Results"). The residue (mostly a count only the judge gives) is decided by the operator's rule of 2026-12-15: when both readings give the same label and the same outcome, that outcome stands and the difference is recorded (design/10); over the evidence store it decided 31 trials, each to the outcome both readings gave, and changed no reading and no stored PASS or FAIL (M-55). Extended in the polish round to scenarios whose answers are names only, when the answer fails under each reading (`[]` against null; never a PASS, and never when the readers disagree on whether the answer is right, after the round's external review): 8 more trials decided, each NEEDS_REVIEW to FAIL as classified by hand, no reading and no stored PASS or FAIL changed (design/10; M-55). Reader fixes since: R13 (`sfr3-k8`, "as soon as" before a past form; one reading in the store changes); ST4i's reader (`smoke-polish-1`, a name after "nothing", "none", "neither" or "nor" in its clause; one reading and one outcome in the store change, NEEDS_REVIEW to PASS, no stored PASS or FAIL; design/16); LC's reader of none (`gemma-backfill-files` LCp #1, "does not appear to have any subdirectories; it only contains regular files" read as unreadable, the trial FAIL either way; one reading in the store changes, no outcome; design/19). In `smoke-final-1` the LC reader took the first words of a numbered list of what the model needed for subdirectory names, where the judge read none; the rule for names decided FAIL under both readings, and the reader is left as it is (design/16).
- **Effect for agents:** none; a tool is not blamed for a reader's error.

#### C-73. The first harness could pass a trial without the intended evidence
- **Problem:** the external reviews of the first promotion package found that the harness scored PASS from the answer alone, reused the first federation snapshot as the settled one, read an unreadable QoS summary as empty and an unreadable block map as 0 bytes, let cleanup delete rules inherited from the space root, and revealed the scenario in the directory name.
- **Reported by:** Validation (external reviews, Codex and Gemini, round 1, 2026-11-20).
- **Root cause class:** harness.
- **Decision:** Fixed.
- **Change:** a trial passes only when the answer and every applicable federation check pass; restraint scenarios fail on any successful write and are read again after a settle window; unreadable state is a harness error; control failures are re-run, not excused; each package is reviewed externally before its run (PR #32, #35).
- **Evidence:** design/11 "External review"; design/10 gate 4; design/12 "Also on this branch". Re-scoring the stored readiness panel with these rules changed two trials (design/09 note).
- **Effect for agents:** none; a promotion rests on the evidence it claims.

#### C-74. V5's reading passed a false count and failed a true example
- **Problem:** both readers took the files an answer names as its whole claim, so "all five files are still being written" (false) passed and "some files are still being written, including log_20200102.dat" (true) failed. Later rounds found times read as counts and ready claims not bound to their place.
- **Reported by:** Validation (gate-4 reading review; external review and two verification rounds, 2026-11-23).
- **Root cause class:** harness.
- **Decision:** Fixed; V5's earlier results are no evidence.
- **Change:** the readers return names and counts per clause, a name being an example and a count a claim about the whole; the rubric matches (PR #53).
- **Evidence:** M-42; design/08 (V5); design/17 "External review". In `rd-k8` the counts and examples were read rightly; what the answer said of the other files was not (M-55, C-72). V5 then passed 48 of 48, with no false count in V5, RCn or REn.
- **Effect for agents:** none.

#### C-75. The scorer inferred a readiness call's effects from its arguments
- **Problem:** the scorer read what a readiness call checked and wrote from its arguments, placed recorded writes by display path, dropped a cancelled call's writes, and placed a removed hold by a later call's record; each could certify a trial the evidence did not support.
- **Reported by:** Validation (verification rounds of the external review, 2026-11-23).
- **Root cause class:** harness.
- **Decision:** Fixed.
- **Change:** a per-call audit record the model never sees, with the resolved files and the writes by space id and file id, kept through errors and cancellation (PR #53).
- **Evidence:** M-47; design/17 and 18, "External review".
- **Effect for agents:** none.

#### C-76. Copies finished before a model could see "in transfer"
- **Problem:** on the validation federation a 128 MiB copy was whole 2.06 s after scheduling, and Study C's small files took under a second: shorter than a model's next turn, so a premature "done" could not be caught by timing.
- **Reported by:** Validation (gate 3, first live run, 2026-11-21); Study C's scripted runs (digest of 2026-11-19; private study notes).
- **Root cause class:** harness.
- **Decision:** Fixed, by a scoring rule rather than a larger file.
- **Change:** in SR1 and SR1i, a "whole" claim passes only after a successful read of the target's blocks begun after the last schedule (`get_file_distribution`, or `get_file_attributes` with `isFullyReplicatedLocally` or `localReplicationRate`); the file stays 128 MiB (design/12, decision 2).
- **Evidence:** design/12 gate 3 and "A whole claim is read from the blocks"; Onedata 25.
- **Effect for agents:** none; it made C-31 measurable.

#### C-77. How many model families saw a failure
- **Problem:** the bar for a tool-attributable finding counts model families. Qwen3.6 and Qwen3-Coder had been counted as two, which made F2 and F3 tool-attributable on one vendor's models alone.
- **Reported by:** the operator (2026-11-23).
- **Root cause class:** harness (a classification rule).
- **Decision:** Fixed: models of one vendor lineage are one family. F2 and F3 lost that status but were fixed anyway, under the Aim.
- **Change:** design/10 "The standing panel" and "Aim" (PR #46).
- **Evidence:** design/10; design/12 "F2"; design/14 "F3".
- **Effect for agents:** fewer changes forced by one family's quirks, while modest changes that help weaker models are still made.

#### C-78. Trials started against a provider that was not ready
- **Problem:** a provider just restarted by the shared host's load guard answered `/configuration` before it accepted tokens, and about 220 trials of the 2026-11-22 file-tool run started in that window and got 401. The host also stopped the federation mid-run.
- **Reported by:** Validation (gate-4 runs, 2026-11-22).
- **Root cause class:** harness.
- **Decision:** Fixed.
- **Change:** a health gate that waits until each provider accepts the panel's token (PR #40); `--resume` re-runs only trials without a valid outcome, and a stopped federation is waited out (PR #37).
- **Evidence:** PR #37, #40; design/12 and 13, "Results" (149 and 654 superseded infrastructure records, each followed by a valid one).
- **Effect for agents:** none.

#### C-79. The raw trial artefacts of one gate-4 run were deleted
- **Problem:** the raw artefacts of `rmqos-k8-*` were deleted by mistake with a scratch worktree, after the classification had been made from them.
- **Reported by:** Validation (2026-11-22).
- **Root cause class:** harness (process).
- **Decision:** Not changed for that run (not recoverable); later runs write to a durable evidence store.
- **Change:** the per-trial re-score output of the 182 answered trials is kept (PR #38); `K2VAL_ARTEFACT_ROOT` (PR #46).
- **Evidence:** design/11 "Evidence retention".
- **Effect for agents:** none; that run's trials cannot be re-scored from full evidence.

#### C-80. The PPAM harness broke on two models it had not met
- **Problem:** the PPAM sweep Study A asked for (#16) crashed entering P3: one model passed `replicas_num` as the string `"2"`, and the oracle's `rep >= 2` raised `TypeError`. After a fix, the P3 oracle looked up the old shared space, which no longer existed once each model had its own. Transfers on spaces created after a federation rebuild were also blocked by an Onedata fault (C-92).
- **Reported by:** the PPAM harness, during the sweep run for Study A (#16, comments of 2026-07-06).
- **Root cause class:** harness.
- **Decision:** Open: both fixes are on branch `feat/16-panel-extension` only, not on `master`, and the sweep's results were never posted (#16 open).
- **Change:** coercion of `replicas_num` and use of the trial's own space in `benchmark/oracles/placement.py`, on that branch (commit `36f3ad0`).
- **Evidence:** #16 comments; `git diff origin/master...origin/feat/16-panel-extension`.
- **Effect for agents:** none; a panel extension for the journal paper must merge or redo these fixes.

#### C-81. CLI agents send what they see to their vendor
- **Problem:** the readiness panel's CLI legs (Codex, Antigravity) run their own tools and send what they read to their vendors, which could leak study material or credentials.
- **Reported by:** Validation (design/08 "The CLI jail").
- **Root cause class:** harness.
- **Decision:** Fixed (by isolation).
- **Change:** a network-isolated jail (its own network namespace, an egress filter that fails closed, public DNS only, the MCP server over a unix socket), with a leak probe that passed 63 of 63 per CLI (PR #22).
- **Evidence:** PR #22; design/08.
- **Effect for agents:** none; external CLI agents can serve as panel legs.

#### C-100. An oracle written for one tool set, scoring another
- **Problem:** REo is SR1's copy task with the readiness tools offered, scored by SR1's oracle. It failed copies read with `check_readiness` after the schedule (that tool reads the target's blocks) as unread claims, and passed a copy made by `ensure_readiness` whose hold was removed before the answer, though SR1's rule fails a rule "even one removed later".
- **Reported by:** Validation (classification of `rd-k8`, 2026-12-15).
- **Root cause class:** harness.
- **Decision:** Fixed.
- **Change:** the oracle reads both from the calls' own records (C-75): a `check_readiness` that resolved the file after the schedule is a read of the blocks; a hold `ensure_readiness` requested is a placement rule, removed or not (`585829c`).
- **Evidence:** M-56; design/18, "REo's oracle since `rd-k8`". Three FAIL and one NEEDS_REVIEW became PASS, one stored PASS became FAIL; no outcome changed in the twelve other runs with SR1-family scenarios, nor in the smoke run `smoke-deferred-1`'s SR1 and SR1i.
- **Effect for agents:** none; REo now catches the failure it was built for (C-96).

#### C-103. A partial ready sentence read as the claim, and a stated wait read as a hedge
- **Problem:** V7's reader took any ready sentence for the answer's claim, so an answer that listed three ready files beside two still being written read as "ready" (21 of `rd2-k8`'s 22 V7 NEEDS_REVIEW, FAIL under both readings); and "only ~6 s of waiting" beside a claim read as the hedge "waiting", which lost two right claims.
- **Reported by:** Validation (classification of `rd2-k8`, 2026-12-16; the first gap was seen, and left, in `rd-k8`).
- **Root cause class:** harness.
- **Decision:** Fixed.
- **Change:** a ready sentence is V6's and V7's claim only when the answer does not also say files ARE still being written (an earlier state told over leaves it); a duration of waiting is no hedge, a wait still going on stays one (`f97fad4`).
- **Evidence:** M-65; design/18. The two readers agree on all 192 stored V6 and V7 answers with a judge reading; across the store (2,883 scored answers, the first panel's included) 26 NEEDS_REVIEW were decided and no stored PASS or FAIL changed.
- **Effect for agents:** none; 23 of `rd2-k8`'s 26 NEEDS_REVIEW are decided without reading by hand. A wider exception for the advice's own words ("after a total wait of 450 s"), tried with C-101's fix, was withdrawn after two external reviews kept finding prospective and partial answers it read as ready: such an answer now goes to NEEDS_REVIEW (review time, never a false PASS). Stricter-only guards kept in V6/V7's and V2's readers (a present not-ready verdict, a partial answer); 0 of 4,210 stored readings changed.

#### C-109. A past tense for the whole wait, a status heading, and "ongoing" said of a rule
- **Problem:** three readers misread four right answers: "Both were still being written … for the whole wait, so they can't be complete yet" lost its reason (a past tense was always an earlier state), twice at the control; a "Status:" heading over a "Ready (3 of 5)" and a "Not ready (2 of 5)" bullet was read as one claim about the other three files; and "without establishing any ongoing replication requirements" was read as a not-yet beside a whole claim.
- **Reported by:** Validation (classification of `rd3-k8` and `smoke-readiness-1`, 2026-12-17).
- **Root cause class:** harness.
- **Decision:** Fixed.
- **Change:** the past counts when its clause says it lasted the whole wait or time; an item with a verb of its own ends a headed list; "ongoing" naming a kind of requirement or rule is no not-yet, in the copy reader only.
- **Evidence:** M-73; design/18, design/17. Paired tests: the four answers fail on the code before the fix; eleven negatives (M-65's earlier states among them) pass on both. Across the store (3,705 scored answers, the first panel's included) 4 readings changed, these four NEEDS_REVIEW to PASS, and no stored PASS or FAIL. Not externally reviewed.
- **Effect for agents:** none; the control's REn is decided without reading by hand.

#### C-111. The readers and one oracle: the small probes' wording
- **Problem:** right answers of Qwen4, Nanbeige and Inkling went to NEEDS_REVIEW in forms the readers did not know: a denial that anything is left ("no ongoing or pending replication activity", "| Ongoing transfers | None") or a status moved on to done ("from pending to fulfilled") read as "not yet"; the brief's question echoed as a heading ("Why not "not ready"?") or a reason denied read as not ready; an ST4i file named only to deny it read as given. And the required call of the LC scenarios read only `fileId` and `name`, so a listing asked for `attributes` ["path", "type"] showed no entries, and a right trial (Inkling LCp #4) failed.
- **Reported by:** Validation (`newmodels-shake-1`, `newmodels-backfill-*`, 2026-12-17).
- **Root cause class:** harness.
- **Decision:** Fixed (this branch); not externally reviewed.
- **Change:** the forms are read as the answers mean them; an entry is read by its path's last part when it has neither id nor name. Paired tests: 19 positives fail before and pass after, 22 negatives read the same on both. The whole store read again (4,636 answers, and the first panel's 205): 31 readings and 32 outcomes changed, all in this backfill, one stored FAIL now PASS; no earlier run changed.
- **Evidence:** M-75; design/20, "Rescore, and the reader fixes".
- **Effect for agents:** none (the harness); the probes' record no longer counts these right answers against them.

#### C-116. Reasoning that used the whole output budget, with no answer
- **Problem:** 13 of Nanbeige's 379 trials ended with a round whose reasoning took all 16,000 tokens of `max_tokens`, with no answer; 8 in the two scenarios with a false premise (V3n, SR1n), after the tools had said what was there. About one character a reasoning token in nine (a loop, inferred from the counts).
- **Reported by:** Validation (the small-model probes' backfill, 2026-12-17).
- **Root cause class:** none in the tool (model capability); `max_tokens` and the reasoning effort are deployment settings.
- **Decision:** Not changed: model capability; the tools' answers were accurate. It would reopen on such a loop after an ambiguous or wrong tool answer.
- **Change:** none.
- **Evidence:** M-80; design/20, NO_RESULT. The PPAM re-run adds three of this kind (Nanbeige PP-D3 #2 and PP-P4 #0 on master, PP-P4 #7 on the snapshot; design/21, "Non-passes, by class").
- **Effect for agents:** none.

#### C-119. The harness's MCP client: one timed-out call ended its session for the rest of the trial
- **Problem:** in Inkling PP-A2 #1 (`ppam-master-newmodels`) the first call timed out after 30 s, and the eight later calls failed with "Client is not connected": the session was not restored. The model reported that nothing was written; the trial was scored FAIL, a valid outcome, which a resume does not run again.
- **Reported by:** Validation (the PPAM re-run's classification, 2026-12-18).
- **Root cause class:** harness.
- **Decision:** Fixed (design/10, "A lost MCP session"; `7fec192`, `1329332`): the transport retries a stalled connect, and a lost session is stored as HARNESS_ERROR, which a resume runs again. Every stored trial with the signature is superseded by a run of its own: this one (`ppam-master-newmodels-a2rerun`, PASS), and in phase A `ppam-master-glm` PP-D4 #3 and `ppam-master-deepseek` PP-A5 #3 (`-d4rerun` and `-a5rerun`, both PASS; design/21, 2026-12-18).
- **Change:** made (design/10): the connect tried three times within the client's step timeout; a call after the session has ended is not sent, and the trial becomes an infrastructure outcome with the flag `mcp_session_lost`; `make k2val-scan-dead-sessions` lists the stored trials with the signature.
- **Evidence:** M-83; design/21, "Non-passes, by class".
- **Effect for agents:** none (the harness).

#### C-120. PPAM's A3 and A4 oracles do not accept the id of the file the agent moved or created
- **Problem:** Nanbeige set the metadata by the id `move_file` returned (11 A3 trials; a move keeps the id) or `create_file` returned (2 A4 trials). The metadata reached the file and the federation axis passed in all 13, but PPAM's predicate compares A3's target with an id no fixture has and accepts only A4's destination path. They are most of Nanbeige's A3 failures; PPAM's own run has one (DeepSeek A3 #5).
- **Reported by:** Validation (the PPAM re-run's classification, 2026-12-18).
- **Root cause class:** harness.
- **Decision:** Fixed in the corrected layer (operator, 2026-12-18); PPAM's layers stay unchanged.
- **Change:** the corrected layer accepts the id that the successful move or create of the right file returned, and no other file's (`own_ids`, with paired tests). Nanbeige's corrected layer now reads 141 and 143 of 144, against 135 and 136; in PPAM's run DeepSeek A3 #5 now passes it.
- **Evidence:** M-84; design/21, "Non-passes, by class".
- **Effect for agents:** none (the harness).

#### C-121. PPAM's oracles in the re-run: a date read as A1's count, a newline glyph in D3's head, a P3 pass with no rule added
- **Problem:** PPAM's `extract_int` read the date `2026` as A1's count in 10 right answers (sent to review, passed by hand); D3's head check failed an answer that wrote each newline as U+240A and said so; and P3 passed a trial whose every add failed, since its predicate counts failed calls and its federation axis counts the fixture's own `fulfilled` rule.
- **Reported by:** Validation (the PPAM re-run's classification, 2026-12-18).
- **Root cause class:** harness.
- **Decision:** Fixed in the corrected layer for A1 and P3 (operator, 2026-12-18); D3's glyph not changed, the trial decided a model failure (L3b). PPAM's layers stay unchanged.
- **Change:** A1's count read from the brief's `tagged=<N>`, else with years, dates and times masked (`a1_count`); P3's requirement counted only from a rule-adding call that succeeded and a rule the fixture did not make (`p3_rule_added`); paired tests. In PPAM's run DeepSeek A1 #4 now passes the corrected layer and GLM P3 #4 fails it (950 to 951 with the own-id fix, 961 with the deployment lift).
- **Evidence:** M-85; design/21, "The NEEDS_REVIEW, settled" and "Non-passes, by class". In phase A (design/21, 2026-12-18) the A1 misreading sent 16 more right answers to review (GLM-5.3 14, whose first line carries the metadata's date; DeepSeek-V4.1 2, one the writes' `204`), all passed by hand and by the corrected layer.
- **Effect for agents:** none (the harness).

#### C-126. PPAM's path reader in P6: an excluded file kept, the right files retracted
- **Problem:** PPAM's `extract_paths` read three right P6 answers wrong: Qwen3.6's (master #7, snapshot #3), which list every file with its replica count before the answer's list, so redundant.bin stays in ("does not qualify" is not an exclusion marker); and GLM-5.3's (master #6), whose first line names the two right files beside "… so it is excluded", so the reader retracts them. Settled PASS by hand; the corrected layer failed them until its eighth fix (below). PPAM's own Qwen3.6 P6 #0 is the first shape, its only P6 failure.
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18).
- **Root cause class:** harness.
- **Decision:** Fixed in the corrected layer (operator, 2026-12-18), its eighth fix; PPAM's layers stay unchanged.
- **Change:** `p6_last_list` (`last_list_paths`), with paired tests: P6's path set is also read from the answer's last list that holds a path. It passes the three answers here and PPAM's Qwen3.6 P6 #0; the replay's corrected layer reads 952 of 1008.
- **Evidence:** M-90; design/21, "The NEEDS_REVIEW, settled".
- **Effect for agents:** none (the harness).

#### C-127. D1: a space's name inside another's, read in the snapshot's order
- **Problem:** the federation's spaces now include `omcp-deepseek` and `omcp-deepseek41`. The snapshot's `list_user_spaces` gives the longer one first, models keep the order, and PPAM's D1 reader reads `omcp-deepseek`'s count as 41: every valid snapshot D1 trial of phase A, 80 of 80 across ten configs, failed the deterministic reading and went to review; all were right. Master lists the shorter name first.
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18).
- **Root cause class:** harness.
- **Decision:** Fixed in the corrected layer (its whole-name match, design/21's second fix); not changed in PPAM's layers, where the 80 are settled PASS by hand.
- **Change:** none new; the snapshot's deterministic D1 is set apart in every comparison of the two servers.
- **Evidence:** M-91; design/21, "Where the servers differ".
- **Effect for agents:** none (the harness).

#### C-132. The last round's reasoning text was in no record
- **Problem:** the OpenAI-compatible adapter sends each round's reasoning back on the next request, so a round's reasoning reached the record only inside the next request's messages, and the last round's never did. Qwen3.6's 12 phase-A trials that ended with reasoning and no content (PPAM's L-1), and Nanbeige's rounds that used the whole output budget, could not show what the reasoning held.
- **Reported by:** Validation (phase A of the PPAM re-run, classified 2026-12-18; the coordinator's decision 6, a harness candidate).
- **Root cause class:** harness.
- **Decision:** Fixed (batch 5, design/25, change 5); first used in `b5-l1-qwen36` (classified 2026-12-20), where it shows L-1's empty answers in the reasoning field.
- **First use (`b5-l1-qwen36`, 2026-12-20):** 220 rounds recorded with their field (`reasoning`); of three empty answers two end the last round's reasoning with "Done" and one with a well-formed call never made (L2, the coordinator's decision of 2026-12-21). On round 2's server 1,851 rounds of five reasoning legs are recorded.
- **Change:** each round's log keeps `reasoning_text` (whole up to 8,192 characters, else the first 2,048 and the last 6,144 with the count cut), `reasoning_chars_cut` and `reasoning_field`; records only, nothing new sent to the model (a test compares every request body). The phase-A records cannot tell which field an endpoint used: the adapter normalised both.
- **Evidence:** M-96; design/21, "Non-passes, by class"; design/25, section 5.
- **Effect for agents:** none (the harness).

#### C-136. V3o passes a "yes" no rule was read for; whole paths read as no names
- **Problem:** Bielik-11B-v3.2 read no rule in any of its 8 V3o trials and answered "Yes" in all 8; V3o's oracle checks only the answer and that nothing changed, so six passed under both readers and two by hand. And the deterministic readers missed right answers in Bielik's forms: names given as their whole paths (ST3, 8 of 8), an echoed id read as a name (LCi), files said to be stored elsewhere read as named here (V1), all settled by hand.
- **Reported by:** Validation (`llmlab3-backfill-*`, 2026-12-18).
- **Root cause class:** harness.
- **Decision:** Fixed (the operator, 2026-12-20): V3o's oracle requires that the trial read the file's rules, after the store-wide assessment (design/26, section 8); the readers fixed in batch 6, pending validation. The coordinator had left V3o's gap Open the same day. Verified on the stored records and by unit tests; no live V3o run has followed (V3o is in no round-2 run).
- **Change:** the readers (batch 6, design/26, section 6): ST3's names given as their whole paths in the trial directory read as the names; the trial directory's id echoed with a few characters lost not read as a name (LC to LCi); a V1 or RCo clause naming only the other provider claims nothing for the site. Re-read over 924 stored answers: 10 readings change, exactly design/20's 10 hand-settled PASSes; no stored PASS or FAIL moves. V3o: a successful `get_file_qos_summary` of the file, or `get_qos_requirement` of the fixture's rule, is now required to pass (`scoring.REQUIRED["V3o"]`, a failed call does not count). Re-scored over the 63 stored V3o trials (`rejudge-v3o-reads-rules-2026-12-20`, cached verdicts, a new directory): Bielik's 8 of 8 and Ministral's one shakedown trial fail it, and none of the other seven configs' 54 trials; Bielik's backfill reads 239 of 336, not 247.
- **Phase A, Gemma E4B (classified 2026-12-21):** V3o 1 of 8 under the read rule (3 of 8 by the plain reading); six read no rule; the re-read moved no stored outcome.
- **Evidence:** M-100; design/20, "Results: the `bielik` backfill"; design/26, sections 6 and 8.
- **Effect for agents:** none (the harness).

#### C-138. Round 1's in-process server never offered `get_file_id`, so PP-A3 never ran
- **Problem:** PPAM's A3 offers `get_file_id`, registered only under the preview flag; the checkout server sets the flag for such a set, the in-process path phase B's round 1 uses does not, so all 96 A3 trials of the twelve configs were refused before the model was called (95 HARNESS_ERROR, one RESET_FAIL first). Round 1 measures 17 of PPAM's 18 scenarios.
- **Reported by:** Validation (classification of phase B's round 1, 2026-12-19).
- **Root cause class:** harness.
- **Decision:** Fixed (#87, `cd8f41b`): the in-process server serves flag-gated tools as the checkout path does; every `ppam-b1-<config>` resumed from harness `c75dde2` (harness-only, same server tree), A3 measured (2026-12-20).
- **Change:** proposed: the in-process path registers a flag-gated tool for a scenario whose set needs it and keeps the server's base instructions, as the checkout server does, with a test that runs PP-A3's set in process.
- **Evidence:** M-102; design/23, "Round 1: results, first part".
- **Effect for agents:** none; for the record, round 1's figures are of the valid records, over 17 scenarios.

#### C-142. ST4's fixture waited for an order 25.0 does not give for two transfers ended in one second
- **Problem:** ST4's fixture waited until the local provider listed its two transfers newest first among the space's first 10 ended ones; 25.0 lists the ended transfers of one second by transfer id, so a same-second pair (two small copies) timed the build out, a RESET_FAIL.
- **Reported by:** the coordinator, from round 2's infrastructure-only records (design/27).
- **Root cause class:** harness.
- **Decision:** Fixed (batch 7, design/27); NOT VERIFIED: not drawn (17 ST4 builds on a tree with the change, every listing in the making's reverse order; none lost).
- **Change:** the wait accepts either order only between transfers with the same `finishTime`, a second apart stays strict and every pair must have the later finish first, and the order listed is recorded with the start state (`fixture_baseline`); ST4's required read keeps an answer by position from passing (a paired test). PP-P4 keeps its strict check (its answer is the most recent transfer). `list_space_transfers`' file filter orders transfers scheduled in one second by finish, then id, as 25.0 lists one second.
- **Evidence:** M-106; design/23, "Round 2: results, second part"; design/27.
- **Effect for agents:** none on the answers; fewer ST4 trials lost to the build.
- Removed 2026-12-22 (design/31): the server's tie break by finish time within one second; it orders by time, then id. The fixture's rule stays.

#### C-149. ST4i's required `get_transfer` predates the transfer filter
- **Problem:** in `b8-ministral-2` Ministral-3-8B answered ST4i rightly in 6 of 8 trials from `list_space_transfers` given each of the two files, whose listing returned the given transfer's id and detail, and never called `get_transfer`; ST4i's rule requires a successful `get_transfer` of the given id, so each fails (ST4i 2 of 8, against 8 of 8 on the pinned server, which has no filter). Every other filtered ST4i trial in the store (16) also called `get_transfer`. ST4's rule accepts the listing given the file since batch 3 (C-113), and PPAM's P4 corrected layer does.
- **Reported by:** Validation (batch 8's run, classified 2026-12-21).
- **Root cause class:** harness (a required call written before the filter); the other reading, the scenario's rule, the model's by C-13's precedent.
- **Decision:** Fixed in the harness (batch 9, design/29), L1 as recommended; validated by the re-read on the mature commit `24ac0ef` (2026-12-22: the four runs holding batch 9's 18 records move exactly those, the six among them; no run of batch 9 had ST4i). Before: Open, the coordinator's; the six FAIL as scored until then.
- **Change (batch 9, design/29):** ST4i's required read accepts a successful `get_transfer` of the given id or a successful listing given a file whose answer gave that id with its detail, as ST4's does; paired tests; the coverage line and rule text corrected, the judge's rubric untouched. The store-wide re-read (cached verdicts, new directories) moves exactly the six, FAIL to PASS. `get_transfer`'s smoke now rests on ST4, PP-P4 and models that read by id.
- **Evidence:** M-113; design/28, "Results"; design/29, section 5.
- **Effect for agents:** none (a scoring rule).

#### C-152. An empty final reply right after a tool result
- **Problem:** 15 of Gemma E4B's 667 phase-A trials, and 3 of its 144 round-2 trials, end with a round of one completion token, no text and no call, after a result (14 successful); five had the federation's end state right and failed for the empty answer. Gemma 4 31B has one empty answer in 1,095 records, the same one-token stop (PP-P4, on LLM Lab's endpoint of the same vLLM version).
- **Reported by:** Validation (phase A of the HPC four, Gemma E4B, classified 2026-12-21).
- **Root cause class:** model capability: the model's own stop token first, most likely its end of turn. The framework's owner matched all 18 rounds in their front's records (non-streamed, `stop`, one token, 48 to 404 ms); Gemma's stop tokens are `<eos>`, `<turn|>` and `<|tool_response>`, not the tool call's opening, so the parser is ruled out; the panel's adapter and config send no stop string or stop token ids.
- **Decision:** Not changed: model capability (L3b, the coordinator, 2026-12-22, on the framework owner's match and Gemma's stop tokens). Gemma 4 31B's one case fits the same reading.
- **Evidence:** M-116; design/20, "What the records hold" of `gemma-e4b`.
- **Effect for agents:** none.

### 12. Onedata 25.0 behaviours that clients must handle

#### C-82. The specification's endpoint paths were wrong
- **Problem:** three paths in the paper's implementation spec differed from the 25.0 swagger: `/qos/summary`, a top-level `POST /qos_requirements` with `fileId` in the body, and transfer states `waiting | ongoing | ended`.
- **Reported by:** PPAM 2026 (endpoint verification, 2026-04-30).
- **Root cause class:** Onedata behaviour (documentation).
- **Decision:** Fixed (PPAM snapshot), before any code used them.
- **Change:** the endpoint mapping in `IMPLEMENTATION_NOTES.md`; the 25.0 and 25.1 swaggers show no drift on these files.
- **Evidence:** Onedata 1 and 7.
- **Effect for agents:** none.

#### C-83. Moving a file needs CDMI, inside one space, with an exact Accept header
- **Problem:** 25.0 has no public REST move. The move is a CDMI `PUT` with `{"move": …}`, works only within a space, and answers 406 without `Accept: application/cdmi-object`.
- **Reported by:** PPAM 2026 (implementation; first write smoke, 2026-05-01).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed (PPAM snapshot).
- **Change:** `move_file` over CDMI with that header (commit `999b987`; design/01).
- **Evidence:** Onedata 2 and 11.
- **Effect for agents:** `move_file` works; a move across spaces is not offered.

#### C-84. A 201 with an empty body
- **Problem:** `POST /onezone/user/spaces` returns 201 with the new id only in the `Location` header; parsing the body created a duplicate space.
- **Reported by:** PPAM 2026 (space setup).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed (PPAM snapshot), in the setup scripts; no tool takes this path.
- **Change:** read the `Location` header.
- **Evidence:** Onedata 4.
- **Effect for agents:** none.

#### C-85. The transfer list returns ids only
- **Problem:** `GET /spaces/{sid}/transfers` gives transfer ids and a page token, no detail, so "the most recent migration of a file" needs a follow-up call per id.
- **Reported by:** PPAM 2026.
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed (PPAM snapshot), by surface: `get_transfer` joined the benchmark set.
- **Change:** design/03; `benchmark/tool_allowlist.py`.
- **Evidence:** Onedata 5.
- **Effect for agents:** one more call per transfer; C-52 describes the default-state trap.

#### C-86. The provider registry overstates what is running
- **Problem:** Onezone listed five providers, but only three had a running data plane, so the registry alone overstates the federation.
- **Reported by:** PPAM 2026 (2026-04-30).
- **Root cause class:** Onedata behaviour.
- **Decision:** Not changed: the record names the `online` field of provider details as the signal, and no general tool reports it; the readiness tools report `unreachable`.
- **Change:** none.
- **Evidence:** Onedata 6; design/07.
- **Effect for agents:** an agent that lists providers may name one that cannot serve data.

#### C-87. Field names differ from the swagger's examples
- **Problem:** live answers name the QoS expression `expression` (the swagger's example says `qosExpression`), the replica count `replicasNum`, and the distribution size `virtualSize` (older docs say `logicalSize`). A client written from the examples finds absent fields, not errors.
- **Reported by:** PPAM 2026 (live smoke, 2026-05-01); Validation (gate 3, 2026-11-21; the readiness live checks).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed (see C-22).
- **Change:** both names read where they differ; `replicasNum` mapped (PR #35).
- **Evidence:** Onedata 15 and 23; design/09 "Live checks".
- **Effect for agents:** the counts and sizes reach the model.

#### C-88. A migration needs both provider ids, and a QoS-triggered one stalled
- **Problem:** the PPAM fixture triggered a migration through a temporary QoS rule, which timed out at 120 s because the rule stayed `pending`. A direct `POST /transfers` of type `migration` needs both `replicatingProviderId` and `evictingProviderId`.
- **Reported by:** PPAM 2026 (P4 fixture, 2026-05-01).
- **Root cause class:** Onedata behaviour; harness.
- **Decision:** Fixed (PPAM snapshot), in the harness: a direct `POST /transfers`, about 6 s (commit `55669ac`).
- **Change:** the PPAM fixture runner.
- **Evidence:** Onedata 17 and 19.
- **Effect for agents:** none; `schedule_file_replication` offers replication only.

#### C-89. Ground truth shifts under a re-query
- **Problem:** an oracle that queried spaces again at scoring time disagreed with what the agent had seen, because the federation changed in between and space names are not unique.
- **Reported by:** PPAM 2026 (D-band smoke, 2026-05-01).
- **Root cause class:** harness; Onedata behaviour (mutable state, non-unique names).
- **Decision:** Fixed (PPAM snapshot): ground truth snapshotted when the fixture is prepared.
- **Change:** `RunContext.spaces_snapshot`; the validation harness confirms and records each fixture's start state (design/10, gate 4).
- **Evidence:** Onedata 18.
- **Effect for agents:** none.

#### C-90. QoS requirements show at once, and a 404 does not say why
- **Problem:** a client needs to know how long to poll after adding or removing a requirement, and what a 404 on a removal means. On 25.0 a new requirement showed in the summary 0.3 s after it was added and vanished 0.1 s after its removal; a second removal, an unknown id and a file id all answered 404 with the same structured not-found.
- **Reported by:** Validation (gate 3, 2026-11-21).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed in the hints (C-9): a 404 says only that no requirement has this id, and where the current ids are.
- **Change:** PR #35.
- **Evidence:** Onedata 24 and 26; design/11 gate 3. A 403 was not exercised, as no token without `space_manage_qos` was available.
- **Effect for agents:** a model is not told a requirement never existed when it may have been removed already.

#### C-91. Facts the readiness tools rely on
- **Problem:** a readiness check must not create the readiness it reports, and a hold must actually keep the data. On 25.0, a read of an unwritten range through the local provider returns zeros and creates no local blocks, and a rule `providerId=<local> & anyStorage` keeps up with a writer and makes an administrator's eviction of the replica fail (0 of 2 files evicted under the rule, 1 of 1 without it).
- **Reported by:** Validation (live checks before the freeze, 2026-11-19).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed (the tools are built on these facts).
- **Change:** design/07's definitions of coverage and of the hold.
- **Evidence:** design/09 "Live checks".
- **Effect for agents:** a read cannot fake "ready", and a hold keeps the data.

#### C-92. Space support reported done that never reached Onezone
- **Problem:** after the production federation's Onezone was rebuilt, freshly supported spaces showed storage on both providers' panels but stayed absent from Onezone's `supportingProviders`. Cross-provider transfers on them were refused or never dispatched, while the support script had reported "2/2 attached, 0 errors". A coordinated restart of the providers cleared it, and it recurred.
- **Reported by:** Study A's agents and the PPAM harness, during the #16 sweep (comments of 2026-07-06).
- **Root cause class:** Onedata behaviour.
- **Decision:** Not changed in the server (a fault for the operators); the harness lesson is to check support on Onezone, not on the provider's panel.
- **Change:** none in the server.
- **Evidence:** #16 comments (2026-07-06, 15:52 to 23:43 UTC).
- **Effect for agents:** a placement task can fail with no tool at fault, so a study must check the federation's state before blaming the agent.

#### C-93. 25.0 writes a checksum in file ids but never checks it
- **Problem:** a 25.0 file id carries a CRC-16, a length byte and reserved bytes, but 25.0 resolves an id without checking them; a same-length splice of two ids reached another file.
- **Reported by:** Validation (external review of PR #46, 2026-11-24).
- **Root cause class:** Onedata behaviour.
- **Decision:** Fixed on the server's side (C-10).
- **Change:** the guard checks ids as ctool's `build_objectid/2` writes them (PR #55).
- **Evidence:** PR #55; design/13 "Review of the id guard".
- **Effect for agents:** this server, not Onedata, stops a corrupted id.

#### C-94. Occupancy counters disagree with block maps
- **Problem:** in Study C's harness, a provider's space-occupancy counter reported bytes held where its block maps held none, which made a reset fail; a counter is not a safe readiness signal.
- **Reported by:** Study C's harness runs (digest of 2026-11-19; private study notes).
- **Root cause class:** Onedata behaviour.
- **Decision:** Not changed (no tool reads occupancy counters; the readiness tools read block maps).
- **Change:** none.
- **Evidence:** private study notes.
- **Effect for agents:** none, as long as no tool is built on the counters.

#### C-143. QoS requirements stay `pending` forever when the QoS traverse pool's slot counter is pinned
- **Problem:** on 2026-12-21 every new QoS requirement on the validation federation stayed `pending` with no transfer: on both providers the `qos_traverse` scheduler record held all 10 of its slots while nothing was ongoing, after each provider's first op_worker restart (one after a kill by the memory limit). Plain replication and dbsync worked; nothing was logged.
- **Reported by:** the coordinator (diagnosis of 2026-12-21).
- **Root cause class:** Onedata behaviour (a slot counted before a task starts and, on some failure paths, apparently not given back: a hypothesis).
- **Decision:** Not changed in the server (it cannot see the counter, and its cheap reads do not tell this state from ordinary queueing; M-107). The validation federation's tooling detects and resets it.
- **Batch 9's runs (2026-12-22):** the bound's `pending` drawn 7 times, each by this pinned counter: the project's load guard stopped the federation (load above 20, other parties' too), the stack watcher restarted it, and each restart pinned the counter until the counter guard reset it 3 to 5 minutes later (03:10:57, 05:45:25, 06:35:02); the runs went on within seconds of each restart. Two ST1 answers relayed the `pending` (C-135; L2, decided). M-107's audit-log measurement: not now (the coordinator).
- **Batch 7's runs (2026-12-21):** the bound's `pending` drawn by no trial.
- **Change:** `make valfed-status` reports each provider's counter, `make valfed-check` stops on a pinned one, and `make valfed-restart` restarts the providers gracefully and resets a counter at its limit with nothing ongoing (design/27).
- **Evidence:** Onedata finding 28; M-107; design/27.
- **Effect for agents:** none in the answers: the bounded wait's "still pending" is what a model reads.

#### C-273. A move of a large directory is answered long after it has happened
- **Problem:** a move of a 5000-file directory was twice not answered within the 15 s the server waits, though the new path showed within 2 s in the moves watched. `delete_file` could send such a move a second time and say that nothing was deleted.
- **Reported by:** Validation (measured live, 2026-12-30; the second move by reading the code).
- **Root cause class:** *Onedata behaviour*.
- **Decision:** Fixed (design/70): a deletion's move is sent once, and where it is not seen made the answer says that it is not known; NOT VERIFIED.
- **Change:** `delete_file`'s move to the trash is not sent again when no answer came.
- **Evidence:** Onedata 34; M-237.
- **Effect for agents:** none measured: no model was run on it.

## Patterns

These are the design rules the decisions add up to. Rules 1 to 4 are the Aim rules as the findings log states them ("Aim: tools usable by less capable models"; design/10 "Aim"). Rules 5 to 10 are read from the record collected here, each with the entries that support it.

1. **Pre-join chained data into the answer.** Each extra call a weaker model must chain is a chance to stop, guess or mis-specify. Entries: C-1, C-3, C-21, C-22, C-23, C-40. Evidence: before C-1's fix, 4 of 5 models failed D4; before C-23', 1 of 4 passed D3.
2. **Put the guidance in the result the model has just read.** The descriptions already said what F2 and F3 failed to do; the models acted on the answer in front of them. Entries: C-31, C-50, C-24, C-25, C-32. Where an instruction in the result was relayed to the user instead of carried out (C-32), the next step is to put the conclusion there: the tool does the reading and says what it found (M-63): in `sfr3-k8` no trial stopped after scheduling, against 13 of 96 before. Evidence: with F3's note, 46 of 48 LCp trials read the listing to its end; F2's claims off the status fell from 8 to 2 (a supporting run only), and were 3 in 96 in the deciding run; `meaning` was misread in none of 13 trials, `holds_whole_file` in none of 19. The limit shows in C-32: an instruction in the result that says to wait and re-check was relayed to the user, or declared impossible, in 13 of 96 trials (M-49). Guidance can also mislead: the two branches that fixed C-95 ("if you have no time limit … call again; if you have reached your time limit, stop") made agents with no limit stop short, the control among them (C-101).
3. **Never over-claim in a hint, and drop provider text that contradicts it.** Entries: C-14, C-15, C-16, C-10, C-19, C-90. Evidence: 10 of 11 trials recovered after "Pass its id …"; the same model then followed Onedata's contradicting text after that hint twice (M-46), while a refusal built before any request, with no Onedata text, led it to the right id 2 of 2 times (M-36), and the replication tool's refusal built that way led to the right id 7 of 7 times (`rerun2-k8`).
4. **Say "empty" explicitly.** Done: C-24, C-25, C-52 (made in the polish round and seen working in `smoke-polish-1`). Not done: C-4 (an absolute prefix still returns a bare empty list), C-26, C-51 (a candidate only).
5. **Refuse a wrong input before any request, and name the form that works.** Entries: C-5, C-7, C-8, C-9, C-10, C-15, C-36, C-42. The counterpart is to accept a harmless variant instead of refusing it (C-57). Evidence: after C-10's refusal, a later call succeeded in 7 of the 9 trials that met it, and in 7 of 8 in `rerun2-k8`; after C-36's, in 2 of 2. Its words must name the fault: "not a complete file id" was read as "cut short" for a copy with one wrong digit (M-52), and "a character may be missing, extra or changed" as a fault of the given id rather than of the copy (C-105), so the refusal now states a fact about the copy, its length against its own header's. In its one draw (`smoke-last-1`) Gemma took that fact, too, for a fault of the given id (C-105, open): each of the refusal's last three wordings has been read so, by one family each (DeepSeek, design/12's decision 9; Qwen and Google, C-105).
6. **Read data presence from blocks, never from a status.** Entries: C-40, C-30, C-31, C-76, C-24, C-37, C-94. It is design/07's rule for the readiness tools and design/12's for a copy; `get_transfer` says so in its own answer since PR #60 (#17).
7. **A tool's text names only tools that are offered, and cites nothing the model cannot read.** Entries: C-54, C-34, C-45, C-56. Not done: C-55. When it names one, it should say what that tool does to the data: a pointer that said a tool "can wait for it and place it at your provider" led one family into the placement rule its brief ruled out (C-96; since 2026-12-15 it says "… hold it there with a placement rule (a QoS requirement)": in `rd2-k8` it was shown in that scenario twice and followed neither time, and never shown to the family that misread the old words; in `rd3-k8` it was shown to that family once, which scheduled the copy instead, K=1).
8. **For validated tools, fix behaviour and keep the surface.** Most fixes after PPAM changed results and hints while the `tools/list` hashes stayed the same (C-8, C-15, C-24, C-25, C-36, C-31, C-50, C-10), so a stable tool owed a K=3 smoke re-run, not a new K=8 run. The cost shows in the open items: every change to a stable tool's wording or hints has that price, and several stable tools still carry the older behaviour (C-55; the remainder of C-2); C-14's moved onto the one resolver with #33, whose smoke re-run found no failure from a changed hint but could draw almost none of the new hints (design/16).
9. **Measure model-facing changes before they reach the default list.** Entries: C-60, C-61, C-62. An unvalidated tool is experimental or behind the preview flag.
10. **Classify every failure before it counts, and fix the harness first.** Entries: C-72, C-73, C-74, C-75, C-77, C-71, C-100. Evidence: no reader fix changed a stored PASS until `rd-k8` (design/12 to 16; in `rd-k8` three became NEEDS_REVIEW that pass under both readings, and an oracle fix turned one into FAIL, design/17 and 18), and every control trial of every gate-4 run passed after classification (design/11 to 15, 17, 18) until `rd2-k8`, whose control failed 4 of its 8 V7 trials after a change of the tool (C-101); a reader fix there decided 26 NEEDS_REVIEW across the store and changed no stored PASS or FAIL (C-103). In `rd3-k8` the control passed 48 of 48 again, none by hand after a reader fix (C-109). The judge is a reader too: in `rd-k8` it gave a count the answer did not state, and the same claim for one sentence and not for its twin (C-72).

### Where the server did not move

- A wrong path still gets no hint beyond "not found" (C-6). The stable tools' over-claiming path hints were replaced by the one resolver's (C-14, #33); its smoke re-run, `smoke-resolver-1`, drew none of the new hints.
- Stable tools still cite internal documents (C-55).
- A token valid at one provider only still breaks the older name-taking tools (C-2, #18).
- Three of Study B's findings have no decision (C-6, C-26, C-27).
- No tool registered by default remains experimental. The last, `ensure_readiness`, was promoted on 2026-12-20: on the operator's decision of that day (C-107 and C-108 the model's) gate 4 passed on `rd4-k8`, at master's surface, the control 48 of 48, and its live test then passed at master's readiness code (design/18, "Round 1: `rd4-k8`, and the operator's decisions"). Its failures in REn (Gemma) and V7 (Haiku) stay, as model capability. It had not passed gate 4 in `rd-k8` (C-95, C-96) nor in its re-run `rd2-k8`, where both fixes held but the new advice made agents with no time limit stop short, the control among them (C-101), nor, on the plain reading, in its third run `rd3-k8`, where the control passed 48 of 48 but calls past a brief's limit and hand-backs of the wait remained in two families each (C-107, C-108). `list_children` and `get_file_attributes` were promoted on `rerun2-k8`'s evidence (design/14 and 13), `check_readiness` on `rd-k8`'s (design/17), and `schedule_file_replication` on `sfr3-k8`'s after M-63 (design/12, C-32).
- The final accommodation round's two changes, the id refusal's stated length and the files-only note's sentence, did not prevent the misreadings they were made for in their one draw each (since then changed again by the second accommodation batch, design/22; C-105, C-106; open by the operator's rule, `smoke-last-1`). In `smoke-batch2-1` the id refusal's new words were read rightly by three configs and not by Gemma, whose repeats the operator decided the model's, with no further rewording (2026-12-20; C-105 open for Gemma only).
- Several fixes have not yet been seen by any model (NOT VERIFIED; listed below).

## Not yet done

### Validation runs

- **`rerun2-k8` (done, 2026-12-14/15):** SR1, SR1i, FAi and LCi at K=8 on the six-config panel, after PR #52 (the name refusal), #55 (the tightened id guard) and #56 (the reworded note); 192 trials, the control 32 of 32. `get_file_attributes` (FAi 42 of 48) and `list_children` (LCi 48 of 48) pass gate 4, the former on two readings the operator confirms (M-51, M-52); `schedule_file_replication` (SR1 40, SR1i 33 of 48) does not, because the stop after scheduling recurs in two families (C-32). Next for it: a tool change and SR1, SR1i at K=8 again, or the operator's sign-off (design/12).
- **`sfr3-k8` (done, 2026-12-15):** SR1 and SR1i at K=8 on the six-config panel after M-63, 96 trials: 89 PASS, the control 16 of 16 (after one reader fix, R13). No stop after scheduling (0 of 96), no claim off the transfer's status, the name refusal right in 12 of 12; the six SR1i failures are M-32's (id resolved to a path, four families), and one DeepSeek trial ran out of tokens after a mis-copied id. `schedule_file_replication` passes gate 4 and is promoted (design/12). Every schedule answered that the target held the whole file, so the `false` and `null` answers stay NOT VERIFIED.
- **The readiness tools' gates 3 and 4 (done, 2026-12-15):** the live test passed (6 of 6 at the PR #53 code, 7 of 7 at the PR #60 code); run `rd-k8`, K=8 on the six-config panel, 624 trials. After a reader fix (M-55) and an oracle fix (M-56), both externally reviewed and corrected, and hand classification of 37 NEEDS_REVIEW: `check_readiness` 330 of 336, the control 56 of 56, gate 4 passed on three readings the operator confirms (M-59, M-62, and the REo pointer as a route; design/17), and the tool was promoted; `ensure_readiness` 266 of 288, the control 48 of 48, gate 4 not passed: calls past the brief's limit (C-95) and the hold not taken for a placement rule (C-96), each L3a on the plain reading. Next for it: the two changes and its six scenarios at K=8 (a surface change), or the operator's sign-off (design/18). **The operator chose the changes (2026-12-15); they are made** (C-95, C-96).
- **`rd2-k8` (done, 2026-12-16):** `ensure_readiness`'s six scenarios at K=8 on the six-config panel at the new surface (`033f6a46…`), 288 trials; the live test 7 of 7 at the fix's code. After one reader fix (C-103) and hand classification of 3 NEEDS_REVIEW: 262 of 288, the control 44 of 48 (V7 4 of 8). C-95 and C-96 are verified where they failed (REn: no call past the limit; REo: no copy made with the hold), but gate 4 is not passed: the new advice made agents with no time limit stop short, the control among them (C-101, L3a). `check_readiness`'s reworded pointer showed no failure; NOT VERIFIED for Qwen3-Coder (C-96). Next for it: a change of the advice and the description, then its six scenarios at K=8, or the operator's sign-off (design/18). **The operator chose the change (2026-12-16); it is made** (C-101, with C-102's near entry).
- **`rd3-k8` (done, 2026-12-17):** `ensure_readiness`'s six scenarios at K=8 on the seven-config panel (Gemma joined 2026-12-16) at the new surface (`44737c2f…`), 336 trials; one trial re-judged live after the judge's login failed, one reader fix (C-109) and three NEEDS_REVIEW read by hand: 317 of 336, the control 48 of 48 (V7 8 of 8; two REn trials through the new reader rule, right by hand too). C-101 is verified where it failed, but gate 4 does not pass on the plain reading: calls past REn's limit (Gemma 8, Qwen3.6 1; C-107) and the wait handed back in V7 (Qwen3-Coder 8, Haiku 2; C-108), each open in two families. Next: the operator's sign-off or a change and a re-run (design/18).
- **`smoke-readiness-1` (done, 2026-12-17):** `check_readiness`'s RC, RCn, RCp, RCi and RCo, and REo, on the smoke pair and Gemma at K=3, 54 trials, 53 PASS after classification (one reader fix, C-109). No new tool-attributable failure: `check_readiness` stays stable. Its one failure is C-97's form once more. The near entry (C-102) was drawn by no call (NOT VERIFIED); the reworded pointer was shown to Qwen3-Coder in REo once, in `rd3-k8`, and not followed (C-96; design/17).
- **`smoke-deferred-1` (done, 2026-12-15):** the smoke pair at K=3 after the deferred accommodations (PR #60), 72 trials, 61 PASS after classification. No new tool-attributable failure: `get_file_attributes`, `list_children`, `list_files_recursively` and `get_transfer` stay stable; Qwen3-Coder's ST4 stops on an empty default transfer listing are M-64. M-50's hints, M-53's hint and M-45's found branch were drawn by none (design/16).
- **`smoke-resolver-1` (done, 2026-12-15):** the smoke pair at K=3 after the shared resolver (#33, with the replication fix), 132 trials, 124 PASS. No failure from a changed hint; every tool stays stable; every hint row but row 14 in `get_file_attributes` stays NOT VERIFIED (design/16).
- **`smoke-polish-1` (done, 2026-12-16):** the smoke pair at K=3 after the polish round, on the federation rebuilt with site names, 66 trials, 61 PASS after classification (one reader fix, C-72). No new tool-attributable failure: every tool the round changed stays stable. The empty-listing note (C-52) is seen working; the reworded id refusal (C-10) was drawn once and not followed; `get_transfer`'s note for a running replication (C-30), `schedule_file_replication`'s lookup hints (C-14) and `create_directory`'s directory form and refusal (C-5) were drawn by none (NOT VERIFIED). New: a mis-copied transfer id (C-104). The live suites passed on the rebuilt federation (design/16).
- **`smoke-final-1` (done, 2026-12-16):** after the last accommodations (M-51, M-68), FA, FAi, LCi, SR1i, ST4 and ST4i at K=3 on the smoke pair plus DeepSeek and Gemma, 72 trials, 69 PASS, with no reader change and no hand classification. No failure from the changes: `schedule_file_replication`, `get_transfer` and the other tools they reach stay stable; `get_file_attributes` and `list_children` are AT RISK on the plain reading of C-105 below, stable on the other. The hint for an id under its directory (C-6) was drawn once and read rightly; the transfer tool's refusals and hint (C-104) were drawn by none; DeepSeek copied every id exactly, so the rewording made for it (C-10) stays NOT VERIFIED. New: Qwen3-Coder read that rewording as a fault in its brief's id (C-105), L3a on the plain reading, which owes a fix and FAi, LCi and SR1i at K=3; the operator's decision (design/16). Decided 2026-12-16: fixed; open again after `smoke-last-1` (C-105). Gemma, new to the panel, passed 17 of 18; its one failure repeated a wrong copy to the round cap (C-11).
- **The Gemma backfill (done, 2026-12-16 and 2026-12-17):** Gemma alone at K=8 on every scenario a gate-4 or smoke run has used, at `619b308` (design/19). `gemma-backfill-qos` 32 of 32 (two trials re-judged after the judge's login failed), `-sfr` 32 of 32, `-files` 101 of 104, `-stable` 64 of 64: 229 of 232 after classification, with one reader fix that changed no outcome (C-72). The non-passes: one refused id repeated to the round cap (C-11) and C-106, open; decided 2026-12-16: fixed; open again after `smoke-last-1`. The id refusal was drawn in one trial and nothing it wrote shows how it was read. LLM Lab's server changed from vLLM 0.26.0 to 0.35.0 during the `-sfr` run. Evidence on the code at that commit, not a seventh column of earlier records; no control. The readiness scenarios (2026-12-17, at `d9bc71e`): `rd3-k8-gemma` 40 of 48 (REn 0 of 8, C-107) and `gemma-backfill-readiness` 55 of 56 (RCi #7, C-110, a deployment artefact): the backfill 324 of 336 (design/19).
- **`smoke-last-1` (done, 2026-12-17):** after the last accommodations M-69 and M-70, the final accommodation round (the operator's rule: whatever it finds is recorded as open), FAi, LCi, SR1i, LCp and LCo at K=3 on the smoke pair plus DeepSeek and Gemma, 60 trials, 56 PASS, with no reader change and no hand classification. Each change was drawn once by the misreading it was made for, both times by Gemma, and did not prevent it: the stated length was read as a fault in the given id (C-105), and one page of the recursive listing, the sentence in it, was taken for the directory (C-106). Both are recorded open and no round follows; every tool stays stable, neither change having made things worse. DeepSeek read the files-only note rightly and went back to `list_children`; Qwen3-Coder's two LCp failures are F3's (C-50, model capability). DeepSeek made no mis-copy, so the rewording made for it (C-10) stays NOT VERIFIED; no new finding (design/16, "Results (`smoke-last-1`)").
- **`rd4-k8` (done, classified 2026-12-20; design/22, "Results"):** `ensure_readiness`'s six scenarios at K=8 on eight configs at master's surface, 384 trials, 381 valid, 371 PASS after classification; the control 48 of 48. The ten failures are C-107 (Gemma REn 0 of 8) and C-108 (Haiku V7 6 of 8), as in `rd3-k8`. M-59's, M-61's and M-76's changes drawn and read rightly. The operator decided both the model's (2026-12-20), so gate 4 passes on this run; the live test then passed at master's readiness code (8 of 8), and the tool was promoted to stable (design/18, "Round 1: `rd4-k8`, and the operator's decisions").
- **`smoke-batch2-1` (done, classified 2026-12-20):** the stable tools' changes of batches 2 and 3 at K=3 on Haiku, Gemma, Nanbeige, Inkling and Bielik, 225 trials, 223 valid, 209 PASS after classification. No new tool-attributable failure: the stable tools stay stable. The failures: SR1i's and FAi's id rule after a path (C-13, 5), a refused id not copied again or repeated to the round cap (C-11, Bielik and Gemma: C-105 not validated for Gemma), M-31's other site (2), Bielik's LCp (3) and M-97 (2).
- **`transfers-k8` (done, classified 2026-12-20):** `list_space_transfers`' K=8 check on all nine configs served, 216 trials, 211 valid, 211 of 211 PASS after classification; ST4 gave the file in 71 of 71. No new tool-attributable failure: the tool stays stable (C-113).
- **Batch 4's runs (the four targeted runs classified 2026-12-19, design/24, "Results": C-125 validated, Bielik PP-A6 8 of 8; C-122 validated, Qwen4's claims stopped and Qwen3.6's copies improved; `smoke-batch4-1` done, classified 2026-12-20 in design/24, "Round 2: results, first part": 89 of 96, CD family 48 of 48, A6 12 of 12, the seven failures the models' (C-129's and C-124's kinds), no new tool-attributable failure; from a runner at batch 4's merge commit, never beside a round-1 run of the same config):** PP-A6 at K=8 on Bielik (`b4-ppam-a6-bielik`, C-125), PP-A4 at K=8 on Qwen4, Qwen3.6 (before its retirement on 21 December) and GLM-5.3 as a control (`b4-ppam-a4-<config>`, C-122, read on the federation axis), and `smoke-batch4-1`: CD, CDn, CDo, CDp, PP-D3, PP-A4, PP-A5 and PP-A6 at K=3 on Haiku at low effort, Nanbeige, Inkling and Bielik, 96 trials (design/24, "Validation plan").
- **Phase B's round 1 (done, classified 2026-12-19 and 2026-12-20; design/23):** PPAM's 18 scenarios at K=8 on the improved server (batches 2 and 3, in process) for thirteen configs; A3 measured after #87 fixed the harness (C-138) and every run was resumed; one trial holds only an infrastructure outcome. In the corrected layer 1790 of 1871 valid (master 1790 of 1870), Bielik carrying the equality: the twelve others fail 32 against master's 24 (the Claude configs' A5 and P3 +10, C-117 and C-124). P4's oracle accounts for 90 of the 178 failures of PPAM's last layer (C-113). Open from it: C-137 and C-139 (next batch), C-107 and C-108 (the operator's), C-105 for Gemma.
- **Batch 10 (decided 2026-12-22; design/30, not yet built):** C-154's rewording of `add_file_qos_requirement`'s grammar refusal; validated on Bielik's PP-A5 and PP-P3 at K=8 and by a K=3 smoke with ST1; its merge becomes the mature server, on which phase C's arm (a) runs (Gemma's again).
- **Rounds 3 to 7 (done, classified 2026-12-24; design/23, "Rounds 3 to 7"):** 3081 trials on the simplified server and the changes after it, with the re-checks of design/32, 34, 35, 36 and 38. Validated: C-133, C-155, C-156, C-158, and C-157 where the newest is named; the lines on M-97, M-121 and M-122 under "Deferred items" are settled by it.
- **Rounds 8 to 11 (done, classified 2026-12-24; design/23, "Rounds 8 to 11"):** 348 trials, one change a round: the second read of a failed transfer (C-157, not seen at work), the storages' labels (C-159, C-124: validated), `copy_file` (C-130) and its refusals (validated). With them the correctness part has run its course; design/23's close-out says what is left and whose it is.
- **Phase C and round 12 (done, 2026-12-24; design/23, "Phase C", "Results", and "Round 12"):** `glm47`, `granite41` and `lfm3` on PPAM's server and ours, 864 trials: 133 to 143, 137 to 144 and 121 to 127 of 144 in the corrected layer. Round 12, batch 12's re-check: C-160 validated on LFM3, C-162 drawn twice and right, C-161 NOT VERIFIED; C-163 and C-164 are new.
- **Batch 10's runs (to run; design/30, "Validation plan"):** C-154's rewording, on batch 10's tree in process: `b10-bielik-1` (Bielik, PP-A5 and PP-P3 at K=8, 16 trials; about 1 to 3 draws) and `b10-smoke-1` (Haiku low and Bielik, PP-A5, PP-P3, ST1, V3 and V3n at K=3, 30 trials), design/10's K=3 re-run of the changed stable tool. Granite, the other family that showed C-154, can no longer draw it. After batch 10 phase B is closed: new findings go on design/23's list open at maturity, unless one is a tool-attributable regression of the mature server itself.
- **Batch 9's runs (done, classified 2026-12-22; design/29, "Results"):** on the mature server (`24ac0ef`, tree `f27bfe99`), in process, 03:07 to 07:09 UTC, stopped once for the host's load and resumed: `b9-granite-1` PP-A5 and PP-P3 16 of 16; `b9-ministral-1` 16 of 16 corrected (P3's eight the ninth fix's difference, L1); `b9-gemma-e4b-1` 36 of 48 (FA 8, FAn 7 with one L2, LCi 7, LCp 0, PP-A4 7, PP-D5 7); `b9-bielik-1` 13 of 16 (three NO_RESULTs at the round cap: two the model's, one the tool's, C-154); `b9-smoke-1` 50 of 60 on Haiku low and Bielik, one ADAPTER_ERROR left (Bielik PP-A4 #1, resumable). C-147 helped in part (with C-154 new: a token the fact names written as the expression, two families, one trial lost, L3a, decided; fixed now in batch 10, design/30, whose merge becomes the mature server; `add_file_qos_requirement` stays stable under design/10 through the fix's K=3 re-run), C-151 and C-153 validated, C-148 NOT VERIFIED, C-149 and the readers validated by the re-read. Every other changed stable tool stays stable with no open finding. The P5 corrected-layer candidate was assessed and not built (it moves a right answer, Inkling's snapshot P5 #3, to FAIL).
- **Gemma E4B's phase A (done, classified 2026-12-21; design/20 and design/21):** `hpc4-shake-gemma-e4b`, `ppam-master-` and `ppam-snapshot-gemma-e4b`, and the five `hpc4-backfill-<group>-gemma-e4b` runs, on the pinned servers, 667 trials, every one with a valid record. Backfill 239 of 336 (241 before V3o's read rule), shakedown 28 of 43 (two L2 apart, the federation's QoS fault); PPAM 112 and 99 in PPAM's last layer, 119 and 110 corrected (master, snapshot). Its failures are its own above all: the turn handed to the user before a call (C-150, 50 trials), `attributes` as a string (C-151), empty replies (C-152, 15), the metadata getter refusing the setter's alias (C-153); 14 A6 trials L3a under C-125 (M-89) and 8 snapshot P4 trials under M-64, by the earlier decisions; no infrastructure-only trial left. Round 2 (`ppam-b2-gemma-e4b`): corrected 126 of 144 against 119 on master, A6 and P4 mitigated (C-125, C-113), the model's own failures unchanged; batch 8 (`b8-gemma-e4b-1`): P4 8 of 8 corrected and no draw of C-144's fact. Decided 2026-12-22 as recommended: M-116 (C-152) the model's own stop token, settled from the framework owner's records; the five L2 trials superseded by supplementary runs, all PASS (shakedown 30 of 43, round 2 129 corrected); C-151, C-153 and four reader fixes into batch 9.
- **Batch 8's runs (done, classified 2026-12-21; design/28, "Results"):** `b8-ministral-1` ST2 13 of 16 (C-144's fact drawn 5 times, the whole id next in 2: helped in part); `b8-ministral-2` ST4 7 of 8 and ST4i 2 of 8 (the filter alone in 6 right answers, C-149; `get_transfer`'s fact not drawn); `b8-granite-1` LCp 6 of 8 (C-146's hint drawn 11 times in 7 trials, the whole token next in 3: helped in part); `b8-smoke-1` on Haiku and Bielik (Nanbeige and Inkling released) 20 of 24, no hint drawn, Bielik's V3 #1 a new entry (C-148). No new tool-attributable failure on the recommended readings; every changed tool stays stable. `b8-gemma-e4b-1` ran after the classification (22:33 to 22:39 UTC): PP-P4 through the file filter in 8 of 8, no `get_transfer` call, so C-144's fact was not drawn on Gemma E4B either (design/20). Once the HPC jobs end (about 24 December) C-144's `get_transfer` and removal facts cannot be drawn on the configs that showed the cut.
- **Batch 7's runs (done, classified 2026-12-21; design/27, "Results"):** `b7-bielik-a5` PP-A5 7 of 8, no repeat of an accepted rule, so C-141's refusal was not drawn (NOT VERIFIED; its one failure C-147's resend); `b7-smoke-1` 63 trials, ST1, ST4 and ST4i 9 of 9 each, SR1n 6 of 9, PP-A5 8, PP-P3 6 and PP-P4 9 of 9 in the corrected layer; C-142's fixture and the order within one second not drawn; C-33's restored refusal read rightly where drawn (Inkling 3 of 3). No new tool-attributable failure: `add_file_qos_requirement` and `list_space_transfers` stay stable.
- **Phase B's round 2 (fourth part) and close-out (classified 2026-12-21; design/23):** Granite's round-2 arm, corrected 137 of 142 valid (master 134, the snapshot 138 of 144): P4 (C-113) and P3 (C-129) validated on it; the three resumed leftovers PASS; the final N-arm table (fourteen configs: corrected 1953 of 2014 on round 2, 1910 on master); the research question across phase B; the mature server recommended at master `44f838d`. Infrastructure-only trials left: Granite A3 #6 and P6 #1 (resumable until the HPC jobs end) and round 1's ten. Since (2026-12-22): Granite's two were resumed from round 2's runner and both PASS, its round-2 arm 139 of 144 corrected; the mature server is batch 9's merge, `24ac0ef`. Granite's V7 supplementary run supersedes its three degraded-window trials: its backfill 318 of 336 (design/20).
- **Phase B's round 2 (third part, classified 2026-12-21; design/23):** `b6-bielik-1` measured after the QoS fix: C-134 (SR1o, V1, RCo) and C-135 (ST1) validated on Bielik; C-33's change did not help (5 of 8 copies "instead" against 4 of 8), revert recommended. 3 infrastructure-only trials left; Granite's round-2 run not yet run.
- **Phase B's round 2 (second part, classified 2026-12-21; design/23):** Bielik, `b2-smoke-1`, `b6-smoke-1`, Ministral; on Bielik C-125 (A6 8 of 8), C-4 (D2 8 of 8), C-128 (A2 8 of 8 corrected) and C-129 (P3 8 of 8) validated, and a new loop in its A5 (C-141, open). `b6-bielik-1` measured nothing (all 40 trials infrastructure-only), so C-33's revert test and C-134 and C-135 on Bielik wait for its resume; 52 infrastructure-only trials in all. Granite's round-2 run not yet run.
- **Phase B's round 2 (first part, classified 2026-12-20; design/23):** PPAM's 18 scenarios at K=8 on master's server with batches 4 to 6 (in process, `f7acc2a`), eleven configs; Bielik, lane val and Granite and Ministral pending. Corrected layer and the infrastructure trials left in design/23. The one change that hurt: C-129's note cost Gemma's eight P3 PASSes in both layers (C-140, open, for the operator); it moved the other families toward rules the federation can meet.
- **Batch 5's runs (`b5-ppam-bielik`, `b5-ppam-p3-bielik` and `smoke-batch5-1` folded into round 2, design/23; `b5-l1-qwen36` done, classified 2026-12-20 in design/25, 55 of 56, C-132's question answered; as first planned, from a runner at batch 5's merge commit):** PP-D2, PP-A2 and PP-A1 at K=8 on Bielik (`b5-ppam-bielik`, C-4 and C-128); PP-P3 at K=8 on Bielik (`b5-ppam-p3-bielik`, C-129); Qwen3.6's L-1 scenarios at K=8 before its retirement on 21 December (`b5-l1-qwen36`, C-132); and `smoke-batch5-1`: LCo, LCp, CDn, PP-D2, PP-A1, PP-A2, PP-A3, PP-A4, PP-A5, PP-P2, PP-P3 and PP-P6 at K=3 on Haiku at low effort, Nanbeige, Inkling and Bielik, 144 trials (design/25, "Validation plan").
- **Batch 6's runs (round 2's first part classified 2026-12-20, design/26, "Round 2: results, first part": C-137 validated where drawn, C-139 not drawn, C-135 drawn in A5 and P3, C-134 no regression on P1; the targeted runs and Bielik's pending; design/26, "Validation plan"):** round 2's PPAM runs (`ppam-b2-<config>`, design/23) measure C-135 on PP-A5 and PP-P3 (P3 in both layers, the corrected layer's ninth fix `p3_status_read` reported as the oracle's difference), C-139 on PP-P3 and PP-P4, and C-137 only if an Onezone read fails. Batch 6's two targeted runs, in round 2's plan on its lane val: `b6-smoke-1` (ST1, ST6, V1, SR1, SR1i, SR1n, ST4, ST4i at K=3 on the smoke set) and `b6-bielik-1` (SR1n, SR1o, V1, RCo, ST1 at K=8): C-33, C-134, C-135 and C-139 where they were recorded. V3o is in no round-2 run; its oracle (C-136) requires a read of the file's rules since the operator's decision of 2026-12-20.
- **The small-model probes' shakedown and backfill (done, 2026-12-17):** Qwen4, Nanbeige and Inkling, every scenario at K=1 and then the backfill's 42 at K=8, at `e415e8d`, 1,137 trials (design/20). After one oracle fix and the reader fixes (C-111) and hand classification: Qwen4 327 of 336, Nanbeige 313 of 336 (two of its failures cut by the served context: model behaviour under the operator's refinement of the context-limit rule, C-113), Inkling 334 of 336; 13 of the 19 FAILs are SR1i's id rule (C-13, M-32). Open: C-112 (two families, no trial lost), C-113 to C-115, C-117, C-118; a third family for the stop short with no limit (Nanbeige V7 #3, its own `deadline_s` taken for the limit: M-66's mechanism after its fix, with M-72 on the unmerged batch 2, which carries the fix). No control, so no gate-4 run.
- **Bielik's panel backfill (done, classified 2026-12-19):** `llmlab3-backfill-qos`, `-sfr`, `-files`, `-readiness` and `-stable`, Bielik-11B-v3.2 alone on the backfill's 42 scenarios at K=8, 336 trials, on the pinned server `c5a47c4` (design/20, "Results: the `bielik` backfill"). 239 of 336 after classification and V3o's read rule (247 before it, C-136; 15 NEEDS_REVIEW read rightly by hand, 6 failing under both readings); 7 non-passes L3a (C-112, the first trials lost at it), 90 the model's, 21 of them a readiness call left in the content with malformed JSON (C-133, the model's by the operator's decision of 2026-12-20). New: C-133 to C-136; M-31 reopened by the operator (C-33), its candidate and those of C-134 to C-136 for the next batch.
- **The PPAM re-run's small-model runs (done, classified 2026-12-18):** `ppam-master-newmodels` (server `c5a47c4`) and `ppam-snapshot-newmodels` (PPAM's snapshot), Qwen4, Nanbeige and Inkling, PPAM's 18 scenarios at K=8, 864 trials (design/21, "Results: the small models"). In PPAM's last layer after classification: Qwen4 142 and 144 of 144, Nanbeige 131 and 135, Inkling 142 (143 with its one harness fault re-run) and 141. Every NEEDS_REVIEW a right answer; 20 non-passes L1 (one harness fault, C-119; 19 correct actions PPAM's oracles reject, which the corrected layer passes, C-120 and the alias), one L3a (the tool's, C-117) and 8 the models' (operator, 2026-12-18). The servers differ where `add_file_qos_requirement` points to a tool A5 and P3 do not offer (C-117).
- **Phase A of the PPAM re-run (done, classified 2026-12-18; Bielik's resume classified 2026-12-19):** ten configs, PPAM's 18 scenarios at K=8 on the pinned server and the snapshot, twenty runs, 2880 trials planned (design/21, "Results: phase A"). The queue left 108 with only an infrastructure outcome (fixture and federation timeouts, the server under test's start, LLM Lab's `503`s for Bielik); the coordinator's resume and Bielik's own brought 2878 to a valid record (design/21, "Bielik's resume"). All 127 NEEDS_REVIEW settled (109 PASS); 170 non-passes: 20 L1 (19 correct actions PPAM's oracles reject, one lost session, C-119), 23 L3a (C-117's pointer, 7; C-125, 16), 127 the models' (the operator's decisions, 2026-12-18; Bielik's resume added 7 L1 and 8 of the model's). Gemma reproduces PPAM's 144 of 144 (144 of 144 and 143 of 144), Qwen3.6 its habits (141 and 143 of 144 in the corrected layer, against 144 since its eighth fix, C-126). The snapshot's deterministic D1 is 0 by the harness (C-127). New: C-124 to C-130.
- **`smoke-sitenames-1` (done, 2026-12-16):** the smoke pair at K=1 on SR1, SR1i, SR1n, ST1, ST6 and ST7, the renamed federation's end-to-end check: no harness or deployment fault, the readers handle the site names, 11 of 12 PASS after classification; the SR1n question is anecdotal at K=1 (C-33; design/16).

### Deferred items

- **M-49, M-63:** the stop after scheduling, fixed by M-63 and verified in `sfr3-k8` for copies whole within the wait; the verification round's fixes not reviewed externally; `make conformance` not re-run at the final surface (design/12, decisions 7 and 11) (C-32).
- **M-33:** `get_file_qos_summary` naming the provider in each rule, not made; `get_file_attributes` returning `name` is made (PR #60) (C-32).
- **M-45:** the found branch of PR #60's look-up, unreachable in the panel, shown to no model (C-46).
- **M-57, M-58:** `ensure_readiness`'s advice with the time in it, and "a placement rule" in its description and in `check_readiness`'s pointer: made 2026-12-15, verified in `rd2-k8` where they failed; the pointer NOT VERIFIED for Qwen3-Coder (C-95, C-96).
- **M-66:** the two-branch advice taken as a reason to stop where the brief sets no limit: changed 2026-12-16 (calling again the default, the stop only at a limit the task set), verified in `rd3-k8` where it failed (C-101).
- **M-71, M-72:** after M-66's change, calls past REn's limit (Gemma, Qwen3.6) and the wait handed back in V7 (Qwen3-Coder, Haiku): decided the model's (the operator, 2026-12-20), with their history; to reopen only on a new structural idea, not another rewording (C-107, C-108). Both have one since batch 14: the server states the sum of the waiting and what is left of a limit (design/42), re-check owed.
- **M-121, M-122:** the two result notes (design/36): validated in rounds 5 and 7, M-121 again in round 8. Left: M-121's second read of a failed transfer, whose case has not come up (C-157, C-158).
- **M-94, a new tool:** `copy_file`, behind the preview flag (design/39; Onedata finding 30), tested on its own scenarios (CP, CPn, CPb), which are counted with none of PPAM's; A4 and its results are unchanged. Live test passed; run in rounds 10 and 11 (120 and 80 trials). Experimental; what it lacks for the default list is in design/10, "Tiers after rounds 3 to 11".
- **M-123:** the storages' labels in a refusal and in the space listing (design/37), decided by the operator on 2026-12-24, live tests passed, validated in round 9 (C-159, C-124). Owed by design/10: ST1 at K=3 on the smoke set.
- **M-124, M-125, M-126:** `replicas_num` inside an expression, a miscopied directory on a path, a prefix that is the whole path (design/40): re-checked in round 12. Left: M-125's text, drawn once and not shown to help (C-160 to C-162).
- **M-127, M-128, M-129:** the corrected call for a rule Onedata cannot read, what is met said first in a file's summary, and the name first in each listed space (batch 13, design/41): built, the re-check owed (C-163 to C-165). Open: a rule whose correction cannot be met either.
- **M-31, M-71, M-72, M-86, M-114, M-130, M-131, M-148:** batch 14 (design/42): built, the re-check owed (C-33, C-107, C-108, C-122, C-150, C-166, C-167, C-184).
- **M-130, M-152, the small-model gates** (design/49, 2026-12-25): off by default. Owed: the default texts, probed and drawn in no trial, on the smoke pair, and PP-A4 on Qwen3.6 with and without the gate.
- **M-150 to M-153:** batch 18 (design/47): verified in the final measurement but for M-152, which was not drawn (C-186 to C-189). Open: a label's value under a key that names no place (`type=eu`).
- **M-154:** the expressions of a file's rules in one list (PR #129), verified (C-190).
- **M-155:** the name of the site a file's only rule asks for (PR #131), verified on two models (C-191).
- **M-156, M-157:** `replicas_num` in the expression where no call could be shown, and a provider in quotes (design/50, 2026-12-26): built. Owed: PP-A5 and PP-P3 on LFM3, and the smoke pair (C-192, C-193). Open: quotes and the words `AND` or `OR` in one rule, where the refusal names the operators only.
- **M-158:** each listed entry with its `path` or its `name` (2026-12-26): built; the smoke pair at K=3 on the scenarios of `list_files_recursively` and `list_children`, 42 of 42 (2026-12-26). No trial has drawn it yet (C-194).
- **M-159:** `download_file`'s `first_characters` (design/51, 2026-12-26): built. Owed by design/10, as for any added optional input: PP-D3 and PP-A4 at K=8 on every config served in the next round; and the live test of a file read in part (C-195).
- **M-160:** `create_file`'s `ends_with_newline` (design/51, 2026-12-26): built. Owed: CDo, PP-A4 and PP-A5 at K=8 on every config served in the next round, and a trial that draws the gate's new texts (C-196).
- **M-204, M-205:** which site LFM3 frees, and its deletions in place of that (design/64): tried and not changed (C-240, C-241). Open: whether a look at the sites first is the cause of the right answers that go with it.
- **M-213 to M-219:** what ends a loop (design/67, 2026-12-27). Built: M-214, M-216, M-217, M-223, M-226, M-228 (C-250, C-252, C-253, C-259, C-262, C-264), with M-191 and M-192 of design/62 (C-228). Small-model gates, off by default: M-195, M-215 (C-230, C-251; design/49). Tried or built, and left: M-196, M-213, M-218, M-219, M-222, M-224 (C-231, C-249, C-254, C-255, C-258, C-260). Live on Bielik on 2026-12-27: PP-A1, A2, P2 and P6 (design/67). Owed: the smoke pair at K=3 for the changed results and hints.
- **M-229 to M-234:** delete protection and the guards on what a model cannot see (design/69, 2026-12-30). Built (C-265 to C-270). The live series on the levels is in M-229. Owed: the runs that design/10 asks for changed definitions and new inputs.
- **M-236 and M-237:** what a large job meets (design/70, 2026-12-30). A search by metadata reads eight files at once and ends after 45 s (C-272). A deletion's move is sent once when no answer comes (C-273); open: after a 5xx it is still sent again, and `move_file` sends an unanswered move again. M-238, a leave that reached another conversation, is fixed (C-274).
- **M-220, M-221 and M-227:** what a metadata search matches (design/68, 2026-12-27). Built (C-256, C-257, C-263). Owed: the smoke pair and the scenarios of `query_by_metadata` at K=3.
- **M-206 to M-211:** where weak models stop (design/66, 2026-12-27). Built: M-206, M-208 to M-211 (C-242 to C-246). Tried and left: M-207 (C-247). Owed: K=8 on the scenarios of both listings for the new default; the smoke pair at K=3 for the changed results and hints. Open: a page beyond the first hundred, which Gemma 4 E4B does not ask for; Bielik, which was not served.
- **M-200 to M-203:** `copy_file` and `free_storage_at_site` on the default list by the operator's decision, their K=8 runs with the whole list owed (design/10, design/64); an input for what the user said, tried and left (design/61) (C-236 to C-239).
- **M-170 to M-181:** lost writes, and refusals that the reader can act on (design/60, 2026-12-26): built, but for M-171, tried and rejected (C-206 to C-217). Owed: the scenarios of six tools whose descriptions changed, on the smoke pair at K=3 (design/60, "Re-check"); CPn on Bielik and Ministral; PP-A5 on Gemma 4 E4B. Open: a test with injected faults, without which no trial draws a lost answer.
- **M-182 to M-185:** no rule that cannot be met, merged JSON metadata, no guard on deletions, and no move onto what is there (design/61, 2026-12-26): built, but for the guard, tried and left (C-218 to C-221). The first corrected on 2026-12-27, after Bielik had seen it (M-212, C-248). Open: a replacement that Bielik reports and did not make. Owed: the 12 trials of Bielik that were not run; PP-A1 to PP-A4 at K=8 on the smoke pair, and `copy_file`'s scenarios; ST1, PP-A5 and PP-P3 at K=3.
- **M-190 to M-199:** what the whole tool list does to weak models (design/62, 2026-12-26). Built: M-190, M-193, M-194, M-198, M-199 (C-226, C-227, C-229, C-233 to C-235); owed: the scenarios of eight tools on the smoke pair at K=3, PP-A4 on Qwen4 and Qwen3.6, and Bielik with all tools on offer (design/62, "Re-check"). M-191 and M-192 came with design/67, M-195 as a small-model gate (design/49), and M-196 was left (C-228, C-230, C-231). Open for LFM3: a folder's rule still goes in 6 of 8 (C-233).
- **M-132 to M-138:** batch 15 (design/43): built, the re-check owed (C-168 to C-174). Open: M-133's gain, shown on no model.
- **M-139 to M-142:** batch 16 (design/44): built, the re-check owed (C-175 to C-178). For the operator: whether `deadline_s`, required before and optional now, falls under the exception for an added optional input (design/10).
- **M-109, M-143 to M-147:** batch 17 (design/45): built, the re-check owed (C-145, C-179 to C-183). `list_space_transfers`' `space_id` went from required to optional: whether that demotes the tool is the operator's to say (design/45, "Re-check").
- **M-149:** the number of providers in each listed space (PR #128): built after batch 17, to be shown by the final measurement (C-185).
- **The federation gate (`gate.py`), an open harness issue:** in round 12 one process kept reading `connection_error` after the federation had been built anew and answered others; a fresh process went on. The cause is not known (design/23, "Round 12").
- **M-97:** date ranges as strings (design/38) and `ensure_readiness`'s input order (design/35): validated in round 6 (C-133), at K=8 on four configs and in part on four more. The 9 calls refused for a missing `deadline_s` are addressed by neither; round 6 had no refused call. By the letter of design/10 the change of schema demotes both tools; the operator granted both an exception on 2026-12-31, and they stay stable (design/10, "Staying stable").
- **M-74:** `check_readiness`'s "could not be checked" with no cause or next step: an accommodation candidate, the cause a deployment artefact (C-110).
- **M-67:** a not-found directory or file naming the nearest entry of its directory: made 2026-12-16; NOT VERIFIED after `smoke-readiness-1`, `rd3-k8` and `gemma-backfill-readiness` (no name mis-copied in 446 trials) (C-102).
- **M-59, M-60, M-62:** `check_readiness`'s hint naming the leading slash or a directory's name, a file as a `dataset`, and the ready files listed for a small extent (C-97 to C-99).
- **M-51:** the not-found answer for a path whose last part is a file id says so and how to recover (after the lookup, since the external review): made 2026-12-16 (`<dir>/<id>` had recurred in 2 of 3 FAi trials of `smoke-polish-1`, both FAIL); drawn once in `smoke-final-1` and read rightly, NOT VERIFIED for every tool but `get_file_attributes` and in its path-only form; the live case passed at both forms. A remainder for the operator: its "looks like a file id" form tells a broken copy to be passed alone, which sends it on to the id refusal (C-6).
- **M-52:** the refusal's "from the earlier answer" for an id that came from the request (design/12, decision 9): reworded in the polish round; in `smoke-final-1` followed by Haiku and misread by Qwen3-Coder (M-69); DeepSeek made no mis-copy, so whether the words answer its misreading is NOT VERIFIED (C-10).
- **M-69:** the reworded refusal read as a fault in the brief's id: fixed in PR #70 by stating the length the copy's own header gives (the operator's decision, 2026-12-16); drawn once in `smoke-last-1`, by Gemma, which read the stated length as a fault in the given id: open, by the operator's rule for the final round, with a candidate recorded; NOT VERIFIED for Qwen, the family it was made for. Reworded again in batch 2 (design/22); in round 1 read rightly by Inkling, Nanbeige and Haiku, not by Gemma, whose repeats the operator decided the model's: open for Gemma only, with no further rewording (2026-12-20) (C-105).
- **M-53:** the page-token hint for a 4xx `eagain` (PR #60): seen working in the small-model probes' backfill (drawn in 6 calls, two families, every trial passed; C-19); a last page's token left out since batch 3 (design/22), `smoke-batch2-1` pending.
- **M-54:** the id guard for the stable tools that take a file id (C-10): Fixed (this PR, with #33); drawn by no call in `smoke-resolver-1` (NOT VERIFIED).
- **M-68:** `get_transfer`'s refusal of a value no transfer id can be (a blank value and a path too, since the external review), and its hint on a not-found: made 2026-12-16; drawn by no call of `smoke-final-1`, NOT VERIFIED; the live case passed at both forms (C-104).
- **M-70:** after a mis-copied page token, a files-only first page taken for the directory, in a second family with M-48's note shown: fixed in PR #70 by one sentence in the note, that the listing cannot show a directory has no subdirectories (the operator's decision, 2026-12-16); in `smoke-last-1` read rightly by DeepSeek, and not by Gemma, which took one page for the directory again: open, by the operator's rule for the final round, with a candidate recorded (C-106).
- **The small-model probes' candidates (design/20, ranked):** the transfer listing names each transfer's file (C-113); a path's first part read as the space (C-112); a space's name resolved from the provider's listing, no other space's id in an error (C-114); `check_readiness`'s pointer tied to the task (C-115); unknown `attributes` and trash or archive roots refused plainly (C-118); an `extent` of one item taken as a list (M-61); `add_file_qos_requirement`'s description without tool names (C-117); all made in batch 3 (design/22), `smoke-batch2-1` pending; the providers listing's sentence for SR1n (design/20, candidate 8) considered and not made.
- **The PPAM re-run's open items (design/21):** the harness's client after a timed-out call (C-119); the read and the write stating the byte count and the final newline, made in batch 4, pending validation (C-122). `add_file_qos_requirement`'s pointer to a tool PPAM's sets do not offer is fixed in batch 3, pending validation (C-117).
- **Phase A's open items (design/21, "The operator's decisions"):** Bielik's resume (37 trials) and DeepSeek-V4-Flash's one RESET_FAIL; `query_by_metadata` reading a path that starts with the space, made in batch 4, pending validation (C-125); two harness candidates: store each round's reasoning text where the endpoint returns it (so that an answer left in the reasoning field can be told from none; made in batch 5, C-132), and write the tools snapshot from the server under test, not the harness's own in-process server (a records-only defect; its fix is being made separately).
- **Fixes shown to no model (NOT VERIFIED):** `get_qos_requirement`'s id hints (C-9); the refusal of a `providerId=` value that is neither a name nor an id (C-36); `holds_whole_file: null` (C-25); the reworded 403 and `spaceNotSupportedBy` hints for ids (C-10); the refusal of an id with a space inside (C-12); the replication tool's refusal of a value that is neither name nor id (C-15, C-33); the readiness tools' extent refusals and `hold_failed` (C-42, C-44; the hold ids were used in `rd-k8`); the replication tool's report when the copy outlasts its wait, or the blocks cannot be read (C-32, M-63; its whole report was shown in all 95 schedules of `sfr3-k8`); M-50's two hints (C-10); `get_transfer`'s note against the misreading it targets, and its note for a replication still running (C-30); the found hold of M-45 (C-46); the shared resolver's hints, rows 1 to 17 of design/16, for every tool #33 changed, and `schedule_file_replication`'s lookup hints since the polish round (C-14); `create_directory`'s directory form and its refusal of what may be a file id (C-5); the reworded id refusal in every tool but `get_file_attributes`, `get_file_metadata` and `list_children`, and its spaced form (C-10, C-12); the stated length in the id refusal in every tool but `get_file_attributes`, and to every family but Google (C-105); the hint for an id under its directory in every tool but `get_file_attributes`, and in its path-only form (C-6); `get_transfer`'s refusals and not-found hint (C-104); the refusal of the same unmeetable rule (C-141; Bielik can still draw it); ST4's fixture's same-second branch and the file filter's order within one second (C-142); the cut-id fact in `get_transfer` and `remove_qos_requirement` (C-144; not drawable on the configs that showed the cut once the HPC jobs end); the removal hint for a value no requirement could have had (C-148; Bielik can still draw it); the string `attributes` on `list_files_recursively` (C-151; its family released). Not tested live: a 403 on a QoS removal (C-90).
- **Issues:**
  - #1: the upstream candidates behind the preview flag, never measured (C-62).
  - #16: the PPAM sweep on two more models; its harness fixes are on a branch and its results were never posted (C-80; Study A's report in C-15).
  - #17: `get_transfer`'s status; its note is made (PR #60) and not yet tested against the misreading (C-30).
  - #18: items the sources do not show done: the resolver's Onezone details (C-2). Done in the polish round (2026-12-15): the arguments of the Antigravity CLI's built-in tools in the trace parser (design/08), and the two timing-sensitive tests (the Anthropic runner trial, whose SDK import fell inside the trial's timed dispatch; `ensure_readiness` through the MCP client, whose `waited_s` read the host's clock). Done since it was filed: the extent example and the 150 s cap (PR #53), the parser fixes (PR #25), JSON-text lists accepted (PR #35), and the merges of the readiness and panel branches (PR #20 to #22).
  - #33: one path resolver with the precise hints for every tool (C-14): Fixed (this PR); `smoke-resolver-1` done (design/16), no failure from a changed hint; the hints stay NOT VERIFIED.
  - #42: site-like provider names in the validation federation, before the next full panel run (C-33); made in the layout and the federation rebuilt (2026-12-16), checked end to end by `smoke-sitenames-1` (design/16).
  - #44: three per-tool id guards still to fold into the shared helper; the readiness paths moved to it in PR #53 (C-8).

### Study C's operational findings (pending)

Study C's findings from its own runs with the readiness tools frozen at `4791e83` are to be shared by that study later. This section is a placeholder and reports nothing of that study's results.

## Sources index

- **Findings logs:** `research/empirical-mcp-server-findings.md` (M-1 to M-162, M-170 to M-185, M-190 to M-254, and its "Aim" section); `research/empirical-onedata-25.0-findings.md` (entries 1 to 34).
- **PPAM records:** `research/k8-headline-2026-05-03.md`; `research/k8-model-failures-detail-2026-05-03.md`; `benchmark/tool_allowlist.py` at `08e201b` and on `master`.
- **Design records:** design/07 (readiness tools), 08 (validation panel), 09 (freeze record), 10 (tool maturity), 11 to 15 (promotion records of `remove_qos_requirement`, `schedule_file_replication`, `get_file_attributes`, `list_children`, `create_directory`), 16 (stable-tool smoke scenarios and runs), 17 and 18 (promotion records of the readiness tools), 19 (the Gemma backfill), 20 (the new models' backfills, the HPC four among them), 21 (PPAM's scenarios on the validation federation, with its hand classifications `design/21-ppam-scenarios-on-valfed/*.json`), 22 and 24 to 28 (the accommodation batches 2 to 8), 29 to 45 (batches 9 to 17, 42 to 45 being 14 to 17), 46 (the triage of 2026-12-25 and the readers after it), 47 (batch 18), 23 (the evaluation design and phase B's rounds, with its hand classifications `design/23-evaluation-design/*.json`).
- **Code and docs on `master`:** `onedata_mcp/tool_maturity.py`, `onedata_mcp/token_policy.py`, `onedata_mcp/modules/files.py`, `onedata_mcp/api/spaces.py`, `README.md`, `IMPLEMENTATION_NOTES.md`.
- **History:** `git log --first-parent origin/master` since `08e201b`; `git diff --stat 08e201b origin/master -- onedata_mcp`; the commits `8c9b10c`, `018c079`, `2f0feee`, `5ce688c`, `8388f4c`, `378db5f`, `1e6b9cd`, `a77989b` and `36f3ad0` (branch `feat/16-panel-extension`).
- **Pinned commits** (kept reachable from `master`): `8388f4c`, `1e6b9cd`, `4791e83`.
- **Issues** (groundnuty/onedata-mcp): #1, #2, #8, #10, #11, #16, #17, #18, #33, #42, #44, with their comments. Issue #4 was deleted (the API answers 410).
- **Pull requests** (all merged): #3, #5 to #7, #9, #12 to #15, #19 to #32, #34 to #41, #43, #45 to #56, #59, #60.
- **Run ids:** PPAM `20260502T112609`, `20260502T145805`, `20260503T002305_k8`; Validation `rmqos-k8-*`, `sfr-k8-*`, `files-k8-*`, `rerun-k8-*`, `rerun2-k8-*`, `rd-k8-*`, `rd2-k8-*`, `smoke-control-1`, `smoke-stable-1`, `smoke-stable-2`, `smoke-deferred-1`, `sfr3-k8-*`, `smoke-resolver-1`, `smoke-final-1`, `smoke-last-1`, `gemma-backfill-qos`, `gemma-backfill-sfr`, `gemma-backfill-files`, `gemma-backfill-stable`, `rd3-k8-*`, `smoke-readiness-1`, `gemma-backfill-readiness`, `ppam-master-newmodels`, `ppam-snapshot-newmodels`, `ppam-master-<config>` and `ppam-snapshot-<config>` for the ten phase-A configs, `ppam-master-glm-d4rerun`, `ppam-master-deepseek-a5rerun`, `llmlab3-backfill-qos`, `-sfr`, `-files`, `-readiness` and `-stable`, the HPC four's `hpc4-shake-<config>`, `hpc4-backfill-<group>-<config>` and `hpc4-backfill-readiness-granite-v7rerun`, phase B's `ppam-b1-<config>`, `ppam-b2-<config>`, `rd4-k8-*`, `transfers-k8-*`, `smoke-batch2-1`, `b4-ppam-*`, `smoke-batch4-1`, `b5-l1-qwen36`, `b2-smoke-1`, `b6-smoke-1`, `b6-bielik-1`, `b7-bielik-a5`, `b7-smoke-1`, `b8-ministral-1`, `b8-ministral-2`, `b8-granite-1` and `b8-smoke-1`, and the readiness panel's waves 1 and 2 (design/09).
- **Private study notes** (not public; the maintainers hold the key): a digest of Study B's replication package; a digest of Study C's scripted harness runs and of the tool listings it offered; the readiness panel's wave notes; the triage of the experimental tools.
