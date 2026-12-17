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

The same runs against the server at a fixed current commit (`c5a47c4`, the same for every model) give a second point
on the server axis. The snapshot is complete when every available model has both runs classified.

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
