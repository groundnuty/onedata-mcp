# Tool maturity: how a tool goes from experimental to stable

Status: agreed 2026-11-20; tightened the same day after the external reviews of the first promotion package (Codex and Gemini both found ways a tool could pass without the evidence intended). Amended 2026-12-15 by the operator: a trial whose two readings give the same label and the same outcome is decided, the difference recorded ("How a trial is scored"). Extended the same day (the polish round): so is a trial whose two readings are sets of names only, differ, and each fail the answer, which decides a FAIL and never a PASS. Amended 2026-12-16 by the operator: Gemma 4 31B joins the standing panel as a probe of a fourth family ("The standing panel"). Amended 2026-12-17 by the operator: three small models join it as probes, Qwen4-35B-A3B, Nanbeige4.3-3B and Inkling-2-Mini ("The small-model probes"), and a trial that the served context ends is a deployment limit, not a model failure ("The context limit", fixed before any of their results); refined the same day by the operator, after their results: an overflow the model's own behaviour causes is a finding ("The context limit", the note of 2026-12-17). The same day, three configs for the PPAM re-run, Sonnet 5.5 at low and at its default effort and Gemini 4 Hydrogen through agy ("The PPAM re-run's legs"). The same day, three LLM Lab models join the panel as probes, Bielik-11B-v3.2-Instruct, Llama-3.3-70B-Instruct and DeepSeek-V4.1-Flash-1017 ("The LLM Lab trio"), two of them from families new to it.

Every tool the server registers has a maturity tier, recorded in [`onedata_mcp/tool_maturity.py`](../onedata_mcp/tool_maturity.py). Operators can expose only stable tools (`ONEDATA_MCP_MATURITY=stable`). The tier is model-invisible: it never appears in a tool's description.

## Aim

The protocol exists to make the tools usable by less capable models, and the standing panel's probes are chosen for that. When a probe model fails in a way a modest tool change could prevent (a clearer result, an explicit empty answer, a hint in the result), prefer making the change, even where the evidence is thinner than a tool-attributable finding needs, as with F2 and F3 (design/12 and design/14), and record the decision either way. A "not changed" decision is for failures that no reasonable tool change would prevent.

## Tiers

- **experimental**: every new tool starts here. So does any tool whose model-facing surface changed in a way the rules below send back.
- **stable**: the tool passed every gate below at its current surface.

A tool's **surface** is what a model sees in `tools/list`: its name, description, input schema and annotations. `make tools-manifest` prints it. A tool's **behaviour** is what a model sees when it calls the tool: the shape of its result and the hints in its errors (removing a leaked host name from an error is a fix, not a behaviour change).

The preview flag `ONEDATA_MCP_EXPERIMENTAL` is a separate mechanism: it registers opt-in features (extra tools, alternative schemas) that are not ready for the default tool list at all. A preview tool enters the default list as experimental before it can be promoted.

## Gates for promotion

A tool is promoted by a PR that moves it into `STABLE` and adds its validation record. The PR must show all five gates.

1. **Implementation.**
   - Unit tests cover success and the error paths a model can trigger: bad id, wrong path form, missing permission, empty result.
   - A mutating tool is in `token_policy.WRITE_TOOL_NAMES` and annotated as such.
   - List-valued inputs have size caps.
2. **Surface review.**
   - The description says what the tool does and what it returns, in the terms a model needs.
   - It names no tool that might not be offered alongside it, and cites no document the model cannot read.
   - Errors tell the caller how to fix the call.
   - `make conformance` passes, and the `tools/list` diff is reviewed.
3. **Live check.** A gated test in `test/live/` exercises the tool against a real Onedata 25.0 deployment, including at least one failure path.
4. **Validation run.** The standing panel (below) runs **all** the tool's scenarios, at **K=8** repetitions, at the surface being promoted. A scenario *requires* a tool when no other tool it offers can do the job; usage in a scenario where another tool would also do is supporting evidence only. The scenarios for a tool cover:
   - a task that requires it; its oracle also checks that the tool was called successfully on the right target;
   - a state where the right answer is "no, because …";
   - a task where it is offered but not needed;
   - id, name and path variants of its arguments; a form that cannot apply (e.g. an argument that is only ever an opaque id) is named in the record with the reason;
   - for a mutating tool, a check of the federation's state at the moment of the final answer, so that a premature "done" is caught.

   How a trial is scored:
   - It **passes** only when its answer is right **and** every federation check that applies to it passes.
   - In a scenario where nothing should change, any successful mutating call fails the trial, and the federation is read again after a bounded settle window, even if the first read already matched.
   - A failed or malformed read of the federation is a harness error, never an empty state. The fixture's starting state is confirmed before the agent starts, and recorded.
   - Each final answer is read twice: by a fixed-rubric judge model and by a deterministic reader. When they agree, that label decides. When they give the same label and differ only in its side detail (the names given with it), and the trial's outcome (PASS or FAIL) is the same under either reading, that outcome decides, and the difference is recorded in the trial's scoring record (operator, 2026-12-15). A scenario whose answer is a set of names alone (V1, FA, LC, ST3, ST4 and the like) has no label, so a difference there is not a side detail; but when its two readings differ and the answer fails under each of them (not only the trial, which another check can fail; `[]` against null where some file is the right answer), the trial FAILs, and both readings are recorded (the polish round, 2026-12-15, narrowed after its external review). This never decides a PASS, and readers that disagree on whether the answer is right always leave the trial NEEDS_REVIEW. Any other disagreement, one of label or one that changes the outcome, makes the trial **NEEDS_REVIEW**, classified by hand; no record is complete while one remains. So do a judge failure and a judge evidence that is not a quote of the answer.
   - Paths and names in a brief do not reveal which scenario variant it is.

   Every non-pass is classified before anything counts:
   - harness or oracle bug: fix and rescore;
   - deployment artefact;
   - **tool-attributable**: a misread description, a wrong argument the schema or error text could have prevented, or a misread answer;
   - model capability.

   The run passes when:
   - every control trial passes. A control trial lost to a harness bug or deployment artefact is re-run after the fix, so each scenario ends with K passing control trials;
   - no tool-attributable finding is open: each is fixed and the affected scenarios re-run. A finding may be accepted unfixed only when its cause lies outside the tool, with the reason and the operator's sign-off in the record.

   Pass rates are reported but do not gate.
5. **External review and record.** Before the validation run, the package (code, tests, scenarios and oracles) is reviewed by at least one external frontier model, run only through a jailed wrapper. Each BLOCKING or MAJOR finding is fixed, or answered in the record. A validation record in `design/` names:
   - the commit and the surface (a `tools/list` hash);
   - the panel and K;
   - the per-model results and each classification;
   - the external review(s) and how each BLOCKING or MAJOR finding was resolved.

   The record must also add every finding the run produced to `research/empirical-mcp-server-findings.md`, as an M-n entry in that file's existing shape (Surface, Behaviour, Why this matters, Evidence, Fix) plus a **Decision** field: *Fixed* (with the change and the re-run that validated it); *Not changed, model capability* (why the tool is not at fault, and what evidence would change that); or *Open*. That covers a deliberate decision not to change a tool as much as a fix.

## Staying stable

A change to a stable tool's surface:

- **name, input schema or annotations**: the tool goes back to experimental. These changes break agents and clients that already use it.
- **description wording, the wording of its error hints, or the shape of its result**: re-run the tool's scenarios on the smoke pair at K=3. The tool stays stable if no new tool-attributable failure appears.
  - When one does (operator, 2026-11-23), the tool is fixed and its smoke scenarios are re-run on the pair at K=3. A clean re-run keeps it stable. It goes back to experimental only if the fix fails or needs a change of name, input schema or annotations.
  - A hint that no model was exposed to in the re-run stays "NOT VERIFIED", an open item: unit and live tests do not clear it.

Bug fixes that leave both the surface and the behaviour unchanged need only gates 1 and 3.

## The standing panel

The panel is defined by role, so that it survives model churn. The current instance is configured in the benchmark harness. Models are chosen for the failures they expose, not for their scores.

- **Probes:** at least three open-weight model families of modest capability. Models from the same vendor lineage are **one** family: Qwen3.6-35B-A3B and Qwen3-Coder-30B-A3B count as one (Qwen), so today's probes span eight, GLM, Qwen, DeepSeek, Google, Nanbeige, Thinking Machines, SpeakLeash and Meta (operator's decisions, 2026-11-23, 2026-12-16 and 2026-12-17, the last for SpeakLeash and Meta; Nanbeige and Thinking Machines as derived on 2026-12-17 from the models' cards, for the operator to confirm). Today:
  - Qwen3-Coder-30B-A3B, a literal reader of descriptions and argument types;
  - GLM-5.3-Flash;
  - Qwen3.6-35B-A3B;
  - DeepSeek-V4-Flash, which reads "incomplete" as "absent" and claims "done" early;
  - Gemma 4 31B (Google), added 2026-12-16 (config `gemma`, space `omcp-gemma`): the PPAM benchmark's Gemma, 144 of 144 trials in that benchmark's cleaned K=8 headline (`research/k8-headline-2026-05-03.md`). Google is a vendor family new to the panel, so Gemma counts as a family of its own toward the two-family bar for a tool-attributable finding;
  - the small-model probes, added 2026-12-17 ("The small-model probes" below): Qwen4-35B-A3B (config `qwen4`; Qwen, no new family), Nanbeige4.3-3B (`nanbeige`; Nanbeige, a new family) and Inkling-2-Mini (`inkling`; Thinking Machines Lab, a new family);
  - the LLM Lab trio, added 2026-12-17 ("The LLM Lab trio" below): Bielik-11B-v3.2-Instruct (config `bielik`; SpeakLeash, a new family), Llama-3.3-70B-Instruct (`llama33`; Meta, a new family) and DeepSeek-V4.1-Flash-1017 (`deepseek41`; DeepSeek, no new family: the existing `deepseek` config, V4-Flash-0731, stays as it is).
- **A small commercial model at low effort:** Claude Haiku at effort low.
- **A capable control:** Claude Sonnet at medium effort. A scenario it fails is suspect: fix the scenario, oracle or tool before reading the probes.

The Claude configs run on the operator's subscription through `claude-agent-sdk` (backend `claude_sdk`), so the standing panel needs no Anthropic API key.
- **The judge**, the second reader of every final answer, is Claude Sonnet 5.5 at medium effort on the same subscription, with no tools and a fixed rubric per scenario (design/08, "Reading the answer"; `[judge]` in the panel's config).
- **Smoke pair**, for re-validation after wording changes: Qwen3-Coder plus Haiku at effort low, until 2026-12-21.
  - **From 2026-12-21 (operator, 2026-12-17):** LLM Lab retires Qwen3-Coder that day, and it is an older model the
    operator does not want kept on. The smoke set becomes Haiku at effort low plus the two newer, much smaller
    models, Nanbeige 4.3 3B and Inkling 2 Mini (two families), while their lease runs; when it does not, Bielik 11B
    (LLM Lab) takes their place. Runs before that date keep their recorded pair.

Prompts are neutral: they name no tool and give no workflow advice. Each model config gets its own space, so trials cannot interfere.

### Gemma, the seventh config (2026-12-16)

The operator added Gemma to every validation run from 2026-12-16 on, and asked for a backfill run of the earlier scenarios (design/19).

- **The same model and sampling as PPAM's Gemma; only the server differs.** PPAM ran `gemma-4-31b-it` on a local vLLM. Its request carried temperature 1.0 and `max_tokens` 4096 and no other sampling field (`benchmark/panel.py`'s local vLLM leg: `LLMConfig`'s temperature, and its 4096 default, which no setting overrode for Gemma). Its top_p and top_k were the server's defaults. No `vllm serve` line of PPAM's was kept, so these are inferred: vLLM's default, `--generation-config auto`, takes them from the model's `generation_config.json`, top_p 0.95 and top_k 64. The panel's `gemma` config sends temperature 1.0, top_p 0.95, top_k 64 and `max_tokens` 4096, pinning what PPAM's server supplied, so that LLM Lab's server settings cannot change them. The three values are also Google's recommendation ("temperature=1.0, top_p=0.95, top_k=64", the Gemma 4 31B-it model card, "Best Practices", accessed 2026-12-16). Thinking is off, as in PPAM: the system prompt has no `<|think|>`.
- **By its behaviour, LLM Lab serves the instruction-tuned model, as PPAM did.** This was checked by behaviour only, since the name `google/gemma-4-31B` is the pre-trained repository's and LLM Lab's metadata names no weights (it lists `tool_call: true`, `reasoning: false`). Checked 2026-12-16 at LLM Lab's server `vllm-0.26.0-tp2-c541ae6c`:
  - asked to reply with exactly two words, it did so 3 times in 3, stopping after 3 tokens at the end of the turn;
  - given a tool, it returned a structured `tool_calls` entry, so the server parsed Gemma 4's own call tokens. A tool result then gave a plain answer, with no thought-channel markup in the content.

  Both are post-training behaviours. The instruction-tuned model's `generation_config.json` lists three end-token ids, where the pre-trained model's lists one, and its tokenizer closes an answer at `<turn|>`, `<|tool_response>` or `<eos>`. This is evidence from behaviour, not a check of the weights; LLM Lab can confirm the served checkpoint.
- **A tool call the server does not parse.** The adapter parses no tool call out of text, for any config. A call left in the content (Gemma 4's `<|tool_call>…<tool_call|>`, or Qwen's `<tool_call>`) ends the trial as its final answer, read like any other. Proposed, for the operator's decision: classify such a trial as a deployment artefact when the answer is the unparsed call, as the PPAM benchmark did with leaked tool-call and channel markup (`research/k8-headline-2026-05-03.md`), and do the same for thought-channel markup (`<|channel>`) left in an answer. None was seen in the probes above.
- **No like-for-like comparison with earlier runs.** Every validation run before 2026-12-16 has six configs. Gemma's backfill runs at a later commit than those runs, so its results are evidence on the code as it is then, not a seventh column of the earlier records.
- **Concurrency.** Gemma is one config like the others: its trials never overlap, and its trials share `omcp-gemma`, so no two runs that both include `gemma` may run at once. The six configs ran in three batches of two (the host's load limit). Gemma joins one of them or runs as a fourth, as the load allows. It is an LLM Lab config, so the `[spend]` ledger, which counts the `anthropic` backend only, does not apply.

### The small-model probes (2026-12-17)

The operator added three small models, configs 8 to 10, to see how such models fare and whether the tools can be made to work for them. Their failures are data first: each is classified as in gate 4, and a tool change that would help them is weighed as "Aim" says. design/20 plans their shakedown and their backfill of the earlier scenarios.

They are served by an OpenAI-compatible vLLM endpoint (0.35.0 or a nightly build; Qwen4 on a 0.36.0rc1 nightly, a build whose source was not read here: 0.36.0rc0 and main were), reached through a loopback forward on the panel's host with a key file of its own (`<loopback key dir>` in `k2val.toml.example`, filled in by `make valfed-up` from `VALFED_LOOPBACK_KEY_DIR`). Each runs with a reasoning parser, its tool parser and auto tool choice. Sources: each model's card on Hugging Face, accessed 2026-12-17.

| Config, space | Model | Maker and family | Size (the card) | Sampling sent | `max_tokens`; served context |
|---|---|---|---|---|---|
| `qwen4`, `omcp-qwen4` | `Qwen/Qwen4-35B-A3B` | the Qwen Team, Alibaba Group (the card's citation): **Qwen**, already a panel family | 35B, 3B active | temperature 1.0, top_p 0.95, top_k 20, min_p 0.0, presence_penalty 0.0, repetition_penalty 1.0: the card's thinking-mode set ("Best Practices"), all six pinned | 8192; 65536 (raised from 32768 on 2026-12-17) |
| `nanbeige`, `omcp-nanbeige` | `Nanbeige/Nanbeige4.3-3B` | the Nanbeige Team (the card's author; its chat template names BOSS Zhipin as the developer): **Nanbeige**, new to the panel | 3B non-embedding, a looped transformer | temperature 1.0, top_p 0.95: the card's row for agentic and tool-use tasks ("Quickstart"); top_k 20, the model's `generation_config.json` and the card's Transformers example, pinned | 16000; 131072 |
| `inkling`, `omcp-inkling` | `thinkingmachines/Inkling-2-Mini` | Thinking Machines Lab ("Model provider: Thinking Machines Lab, Inc."): **Thinking Machines**, new to the panel | 26.4B, 3.4B active (5.4B with its three passes) | temperature 1.0 only: the card gives no sampling (nor does its vLLM recipe); 1.0 is its `generation_config.json`'s | 16000; 262144 |

- **Families**, derived from the cards, for the operator to confirm. `nanbeige` and `inkling` each add a family toward the two-family bar for a tool-attributable finding; `qwen4` does not, being Qwen like Qwen3.6 and Qwen3-Coder.
- **Nanbeige's temperature.** Its `generation_config.json` says 0.6 (with top_k 20 and top_p 0.95), which is the card's setting for reasoning and chat; a vLLM server would apply it by default. The config sends 1.0, the card's agentic value.
- **Thinking: on, as the cards and the deployment intend.** No chat-template switch is sent, so each model thinks at its card's default: Qwen4 at reasoning effort high with `preserve_thinking` on; Nanbeige with `enable_thinking` on (the card recommends `preserve_thinking` for tool use, and its template keeps the reasoning unless that switch is set false); Inkling at its template's default effort, high (0.9). No card says that tool use needs thinking off.
- **The reasoning in the conversation.** The response carries the reasoning in its `reasoning` field. The adapter sends it back on the next request as the assistant message's `reasoning_content`, never inside `content` (as it already did for every config). vLLM 0.35 renames that field to `reasoning` on input and gives the chat template both names, "for interleaved thinking" (`vllm/entrypoints/openai/chat_completion/protocol.py`, `vllm/renderers/chat_utils/chat_message.py`). The templates use it as their cards intend for tool use: Nanbeige's and Inkling's render `reasoning_content` on each assistant turn of the trial's one user turn (so does vLLM's own Rust renderer for Inkling, by its round-trip fixture), and Qwen4's card appends `reasoning_content` to the assistant message in its own example, with `preserve_thinking` on.
- **Reasoning counts toward `max_tokens`.** vLLM counts the reasoning tokens in the completion tokens. A response cut at `max_tokens` (finish_reason `length`) ends the trial at once as NO_RESULT, `max_tokens reached (finish_reason length)`: no call in that response is run, since a call cut there may be incomplete. Each round's record now gives its reasoning length and its prompt, completion and reasoning token counts, so what used the budget is visible. Before this change a `length` round's calls were run and the loop went on; no stored trial had such a round (4210 records read 2026-12-17: 3 ended on `length`, none with a call).
- **A tool call the server does not parse**, left in the content, is read as the trial's answer, as for Gemma ("Gemma, the seventh config"); the same proposal for its classification applies.
- **No like-for-like comparison with earlier runs.** Like Gemma's, their runs start at a later commit than the earlier runs, so their results are evidence on the code as it is then, not new columns of the earlier records.
- **The load rule.** The key is shared, with at most one request in flight per model. One trial at a time per config gives that within a run, so the three may run together in one run, one request each. No two runs that include the same model may overlap: that would break the rule, and the two would share the model's space.

### The PPAM re-run's legs (2026-12-17)

The operator added three configs for the re-run of PPAM's 18 scenarios (design/21). Each has its own space; their settings are in design/08 ("Models").

| Config, space | Model | Family | Setting |
|---|---|---|---|
| `sonnet-low`, `omcp-sonnet-low` | Claude Sonnet 5.5, Claude Code on the subscription (`claude_sdk`) | **Claude**, already a panel family (Haiku, and Sonnet as the control) | effort low, the lowest |
| `sonnet-default`, `omcp-sonnet-default` | the same | **Claude** | no effort set: the CLI's own default for the model, as PPAM's Claude leg (Sonnet 4.5, no effort set; the subscription no longer serves 4.5) |
| `agy-gemini-low`, `omcp-agy-gemini-low` | Gemini 4 Hydrogen, through the Antigravity CLI (`agy`, 1.5.27), in the jail only | **Google**, already a panel family (Gemma) | Low, its lowest; the cheapest Google model agy offers this sign-in (design/08, "Models", for the evidence) |

- **No new family.** By the rule above (one vendor lineage, one family), Sonnet is Claude like Haiku, and Gemini 4 Hydrogen is Google like Gemma, though a commercial model behind a CLI agent where Gemma is open weights on vLLM.
- **No change to the panel's roles.** Haiku at effort low stays the small commercial model and Sonnet at medium effort the control; these legs serve the re-run. Whether any of them joins later gate runs is the operator's decision.
- **The agy leg is a CLI leg** (design/08, "CLI legs"): jailed, and run only with a clean, current scan. Its trace's MCP half is the server's own record of the calls, as for the Claude configs.

### The LLM Lab trio (2026-12-17)

The operator added three LLM Lab models as configs 14 to 16, for the evaluation design (design/23): phase A runs every newly available model on PPAM's 18 scenarios against the snapshot server and the pinned current one (design/21), and phase B iterates the server's design with the newer models, each of which needs a phase-A baseline (design/20 plans it for two of them). The operator had checked that each returns structured `tool_calls` on LLM Lab. They use the same base URL and key file as the other LLM Lab configs, and each has its own space (design/08, "Models"). Sources: each model's card and files on Hugging Face, accessed 2026-12-17, as cited.

| Config, space | Model | Maker and family | Sampling sent, and its source | `max_tokens`; served context |
|---|---|---|---|---|
| `bielik`, `omcp-bielik` | `speakleash/Bielik-11B-v3.2-Instruct` | SpeakLeash and ACC Cyfronet AGH (the card's "Developed by"): **SpeakLeash**, new to the panel | temperature 0.3 only. The card's metadata gives it (`inference.parameters.temperature`, read through the Hugging Face API's `cardData`), and so does the `generation_config.json` of SpeakLeash's FP8-Dynamic and NVFP4 repositories of the model. The card's text gives no top_p or other sampling. The original repository is gated: its own `generation_config.json` was not read | 16000; not stated |
| `llama33`, `omcp-llama33` | `meta-llama/Llama-3.3-70B-Instruct` | Meta: **Meta**, new to the panel | temperature 0.6, top_p 0.9, pinned. The card gives no sampling; these are the model's `generation_config.json`, which a vLLM server applies by default. Read in an ungated copy of the repository (`unsloth/Llama-3.3-70B-Instruct`), and stated for Meta's repository by Together AI's parameter reference ("Llama 3.3 70B Instruct lists temperature: 0.6 and top_p: 0.9"). The gated original was not read | 16000; not stated (the card: 128k) |
| `deepseek41`, `omcp-deepseek41` | `deepseek-ai/DeepSeek-V4.1-Flash-1017` | DeepSeek-AI: **DeepSeek**, already a panel family (`deepseek`) | temperature 1.0, top_p 1.0: the card's "Recommended sampling parameters" | 16000; not stated (the card: a 1M-token window) |

- **Families**, as the operator named them. `bielik` and `llama33` each add a family toward the two-family bar for a tool-attributable finding; `deepseek41` does not, being DeepSeek like `deepseek`. The existing `deepseek` config (V4-Flash-0731) stays as it is, for continuity; it sends top_p 0.95 where V4.1-Flash-1017's card says 1.0, so the two differ in the model and in top_p.
- **Served context: not stated, for all three.** LLM Lab's model listing gives `max_model_len` and `metadata.limit` as null for them (read 2026-12-17; it gives `max_model_len` 262144 for one other model, so the field is filled when LLM Lab has a value). Nothing else says what it serves: the cards' figures are the models' own (Llama 3.3's 128k, DeepSeek's 1M, and the 32768 of Bielik's vLLM recipe). So `served_context` is unset in the three configs, and a `length` finish below `max_tokens` is never read as the context's limit ("The context limit"): it stays a plain `length`, classified by hand from each round's token counts. If LLM Lab states a context before a run, it goes in the example, committed before the run.
- **`max_tokens` 16000 for all three**, the panel's default, since neither the cards nor a known context argue otherwise, except as follows.
  - `bielik`: its reasoning is off by default (`reasoning_effort` "none", and nothing is sent to change it), and the card's examples use 64 and 4096. Its vLLM recipe serves 32768 tokens; what LLM Lab serves is not known. If it is 32768, a prompt over 16768 tokens would have its output cut short of 16000 by the server, a `length` finish that the record would show.
  - `llama33`: not a reasoning model; the card's context is 128k.
  - `deepseek41`: **the card recommends `max_tokens` of at least 256K** (with a 1M-token window), which this config does not follow. It keeps 16000 so that the version is the one difference from `deepseek`, whose trials run at 16000; and a figure above what LLM Lab serves would be refused by the server for every request (read as a context limit, "The context limit"), with no stated context to check it against. This is the operator's to decide: one value, `max_tokens`, in the example.
- **Thinking: off, as each model comes.** Nothing is sent to switch it. Bielik's template defaults to no reasoning; Llama 3.3 does not reason; DeepSeek's is left at the server's default, as for `deepseek`, and the probe's response carried none.
- **The listing's other flags.** The listing gives Bielik v3.2 `tool_call: false` (v3.0's is true) and `reasoning: false` for all three. The probe below got a structured call from v3.2, so that flag does not match what the endpoint did. The listing also has `deepseek-ai/DeepSeek-V4.1-Flash-1214`, with `owned_by` `none` and `tool_call: false`: newer by its name than 1017, and not used here, the operator having named 1017 the newest on LLM Lab.
- **Llama 3.3's shutdown.** The listing gives `meta-llama/Llama-3.3-70B-Instruct` a `shutdown_date` of 2026-12-21 (read 2026-12-17), as it does the models of `qwen36` and `qwencoder`. If that means the model is not served after that day (inferred, not confirmed with LLM Lab), `llama33`'s runs must be done before it: design/21's queue puts it first in its lane, and design/20 says what that does to its backfill.
- **The probe (2026-12-17), one tool-call request per config,** through the harness's own adapter: the panel's factory, from the committed example config, so each request carried the config's model id, sampling and `max_tokens`. The tool was a local stub, `get_current_temperature(city)`, never the Onedata server; one request each, with the adapter's and the SDK's retries off. Prompt: "What is the temperature in Krakow right now?"

  | Config | finish_reason | Tool call | Prompt / completion tokens | Content beside the call | Serving fingerprint |
  |---|---|---|---|---|---|
  | `bielik` | `tool_calls` | structured: `get_current_temperature(city="Krakow")` | 1451 / 27 | none | `vllm-0.32.0-6bb2ae69` |
  | `llama33` | `tool_calls` | structured, the same | 217 / 26 | none | none returned |
  | `deepseek41` | `tool_calls` | structured, the same | 330 / 49 | 26 characters | `vllm-0.29.1rc1.dev59+g79f0be21f-tp8-da5b1830` |

  Each took 1.3 to 1.7 s, and none left a call in text or carried reasoning. Bielik's prompt was 1451 tokens against 217 and 330 for the same request to the others: its template's built-in system prompt, which the card puts at about 1000 tokens. The probe checks the path; it says nothing of a model's scores.
- **No like-for-like comparison with earlier runs.** As for Gemma and the small models, their runs start at a later commit than the earlier runs, so their results are evidence on the code as it is then.
- **Concurrency.** Each is one config like the others, with its own space: no two runs that include the same config may run at once. They share LLM Lab's one key with the other LLM Lab configs.

### The context limit (2026-12-17, before any result)

A trial that ends because the conversation no longer fits the served context is a **deployment limit, class L2**: the served context is a deployment setting, and a larger one would have let the trial go on. Such a trial is NO_RESULT with a `no_result_reason` that begins `context limit` and the flag `context_overflow`. It is counted and reported separately, and it is excluded from the model-failure counts (never L3a or L3b), as the PPAM benchmark's deployment-artefact layer lifted such trials out of the model's (`research/k8-headline-2026-05-03.md`, "Layer 2"). It is never an ADAPTER_ERROR, which a resumed run would run again to the same end, and never the model's FAIL. The report shows it as `NO_RESULT (context limit)` in the table and lists it under "Harness and deployment problems".

**Refined by the operator (2026-12-17, after the small-model probes' results; design/20).** "If we are hitting context window because of genuine model problems, I mean loop, this is a finding." The rule above was written before any of their results; this note refines it. A trial the served context ends is classified by what filled the context, read from its calls and each round's prompt tokens:

- **The model's own behaviour filled it** (a loop; calls repeated or redundant; reading on past the answer it needed): a **model-behaviour finding**. The outcome stays NO_RESULT with `context limit …` and the flag, but the trial is **not** excluded from the model-failure counts: it counts as a failure, and its record gives the mechanism and an accommodation candidate, as for any finding. Nanbeige ST4 #0 and #1 (design/20) are the first: each read the space's ended transfers one by one, the right one second and fourth, and read on past it, 80 and 90 calls.
- **A reasonable, non-repetitive trace exceeded the served context**: a deployment limit (L2), counted apart and excluded from the model-failure counts, as above.

The runner's record is unchanged (`context limit`, `context_overflow`); which of the two a trial is, is decided by hand when its run is classified. A trial the rule's first form had already set apart is classified again under this note.

It shows in one of two ways, as vLLM handles it (read 2026-12-17 at 0.35.0, 0.36.0rc0 and the main branch, Python and Rust front ends):

- **Refused (HTTP 400).** vLLM refuses a request whose prompt alone does not fit: "This model's maximum context length is N tokens. However, your prompt contains M input tokens, which exceeds this limit even without any output tokens." (or "fills it with N input tokens, leaving no room for output tokens"), "Input length (M) exceeds model's maximum context length (N).", and "max_tokens must be at least 1, got 0." for a prompt exactly the context's length. "max_tokens=X cannot be greater than max_model_len=N" (a config whose `max_tokens` alone exceeds the context) is read the same way. The server's message is kept in the record. Every other 400 (a chat template's own exception, a bad field) and a 503 stay ADAPTER_ERRORs.
- **Cut short (finish_reason `length`, the context full).** vLLM does not refuse a prompt that fits when the prompt plus `max_tokens` does not: it lowers `max_tokens` to the room left (`get_max_tokens`, `min(max_tokens, max_model_len - prompt)`), and the output stops there with finish_reason `length`, the prompt and the output together exactly the context. Such a finish is read as the context's limit only when the config states the served context (`served_context`, the deployment's `max_model_len`) and the prompt tokens plus the completion tokens equal it, below `max_tokens`. A cap on `max_tokens` in front of the model (a gateway, a server's own output cap) also stops the output below `max_tokens`, but not at the context's end, so it is not mistaken for one. A config that states no context, or a stale one, gets no such reading: its `length` finishes stay plain ones. The record keeps the counts either way.

Any other `length` finish (at `max_tokens`, the panel's own cap, or below it short of the context) stays NO_RESULT `max_tokens reached (finish_reason length)`, outside this rule, and is classified by hand like any other NO_RESULT, from each round's token counts. Whether many context limits in one scenario come from one tool's long results can be read from each round's prompt tokens. That is a question about the tool, asked separately; it does not change how the trials are counted.

## A lost MCP session (a harness fault, L1; 2026-12-18)

**The defect.** On a server under test (design/21), the API legs call the tools through the harness's MCP client, `server_under_test.RemoteApp`, which is fastmcp's streamable-HTTP client (fastmcp 3.2.4, mcp 1.27.0). That client runs each request as a task in the session's task group, so a transport error on one request ends the whole session: a connect that does not complete, a server that is gone, an HTTP error status. Every later call then fails at once with "Client is not connected. Use the 'async with client:' context manager first." The trial went on with a model whose tools were gone, and it was scored as usual. Two stored PPAM trials ended so, both FAIL:

- `pp-a2-inkling-k1-2ddc7e` (run `ppam-master-newmodels`, PP-A2). The first `set_file_metadata` failed after 30.0 s with "Timed out while waiting for response.", and the next eight calls with "Client is not connected". fastmcp gives that text to an httpx connect timeout only, and its transport fixes the connect timeout at 30 s. So a new TCP connection to the loopback server did not complete in 30 s.
- `pp-d4-glm-k3-b76c1f` (run `ppam-master-glm`, PP-D4). The first call failed after 30.0 s with an empty error, and the next two with "Client is not connected". The empty error was the client's own 30 s step timeout, on a tool listing that `RecordingApp` made inside the model's first call. The same 30 s connect timeout ended the session a moment later.

Both shapes reproduce exactly when new connects to a loopback server are made to stall, as a dropped SYN would: the stored errors and durations, then "Client is not connected". Why the connects stalled is not known. The server's log and its own call record lived in the trial's scratch directory, which the runner removes when the trial ends, and nothing in the store or the run logs dates it. The model's behaviour played no part. Neither trial came near the read timeout that bounds a tool's run (330 s).

**The fix.** The stall's cause is unknown, so the transport change below is a mitigation; the guarantee is the outcome rule.

- **The transport.** `RemoteApp` gives fastmcp its own HTTP client. A connect is tried three times, 5 s each; httpcore retries a connect only, before any byte of the request is sent, so a request is never sent twice. Writing a request and waiting for a pooled connection end after 15 s. Reading an answer is bounded by the call's timeout, the per-call cap plus 30 s (330 s). No environment proxy is used. The whole connect budget (15.5 s) ends before the client's 30 s step timeout, so the transport's own error is the one recorded. A connect that stalls once no longer ends the session. The two trials' connects went unanswered for 30 s, through the kernel's own SYN retransmits; the retries help only where a stall is particular to one connection attempt, which the evidence cannot tell.
- **No empty errors.** A step timeout of the client says what did not answer and for how long. The runner's listing is the offered set, so a call no longer lists the tools again.
- **The outcome.** A session lost anyway is reported by the client: `session_lost()` gives the transport's error, for example `McpError: Timed out while waiting for response. [httpx.ConnectTimeout, httpcore.ConnectTimeout]`. A call after the loss is not sent. A server process that exits during the trial is a lost session too, read by the runner before its own stop: a server gone during the model's last call leaves the client's session open, since the per-call cap ends that call and no later call finds the session ended. The runner then stores the trial as **HARNESS_ERROR**, before any scoring and whatever the answer says. Its error begins `MCP session lost` and adds the server process's state and the end of its log, read before the server is stopped; its flag is `mcp_session_lost`. A resume runs it again. The client does not reconnect: after a transport error other than a failed connect it is not known whether a write reached the server, and the model has seen an error the harness caused, so the trial is not a measurement either way.

**30 s was never a limit on Onedata calls.** The 30 s were the transport's connect, write and pool timeouts: how long reaching the loopback server may take, never how long a tool may run. A tool's whole run is one open response. It is bounded by the read timeout (the call's, 330 s) and by the per-call cap (300 s, `RecordingApp`), which ends that call alone and leaves the session usable; so does the MCP library's own read timeout. The readiness tools' waits of up to 150 s sit inside that, as before. Only a transport error ends the session.

**The rule.** A trial whose harness MCP session died is a harness fault, **L1**: never the model's failure, nor the tool's. Records written from this fix on are HARNESS_ERROR, and `--resume` runs them again. A stored record from before with a scored outcome stays as it is. It is superseded only by a supplementary run of that trial, decided when its run is classified. `make k2val-scan-dead-sessions K2VAL_ARTEFACT_ROOT=<root> [RID=<run id>,..]` lists the stored records with the signature, read from the calls' errors only, with whether each is scored and the call that ended its session. Over the whole evidence store on 2026-12-18 (over 10,000 trial records, a PPAM queue still writing) it listed the two trials above and no other, both scored.

**Scope.** The fix covers trials on a server under test. The in-process path (no server under test) has no session to lose. The transport, the client's report and the scan are the API legs'. The Claude and CLI legs reach the server with their own MCP clients: a server process that exits during one of their trials makes it HARNESS_ERROR as above, but a session their client loses while the server runs shows only in the server's own record, and this fix does not detect it. Neither does it detect a pre-fix trial whose only symptom is an empty error with no later call; the scan names every trial with a failed call whose error is empty, for a reading by hand (over the store, the GLM trial alone).

## Test environment

Validation runs use a two-provider Onedata 25.0 federation run locally with Docker Compose, owned by this project and reset between runs. It is never a shared or production deployment. Live tests refuse any host that is not local.

The federation is declared in [`benchmark/valfed/layout.toml`](../benchmark/valfed/layout.toml) and driven by [`benchmark/valfed/valfed.py`](../benchmark/valfed/valfed.py). The driver fetches the Compose federation tool of papers-experiments-core at a pinned commit, which brings the federation up, resets it and takes it down.

- **Layout.** One Onezone and two Oneproviders, published on `127.0.0.1` only. Every space is written through `nordic-marine-dc` (the *owner* role) and mirrored by `vistula-dc` (the *local* role, the agent's site). There is one space per panel config, plus `omcp-live` for the live tests and `omcp-smoke` for no-model checks. A new config's space is added to the running federation in place by `make valfed-up` ([`benchmark/valfed/README.md`](../benchmark/valfed/README.md), "Adding a space").
- **Provider names (#42, 2026-12-16).** Until this change the providers were named after their roles, `local` and `owner`. In SR1n, models took the site the brief names, which no provider has, for another name of one of them (design/12, "Results"). The providers are now named like sites, as design/08's briefs assume. The harness still works in the two roles; `valfed.py` reads which provider plays which from the layout. The names take effect when the federation is rebuilt, by the procedure in [`benchmark/valfed/README.md`](../benchmark/valfed/README.md) ("Rebuilding the federation"). Runs before and after the rebuild are **not compared** on the scenarios whose outcome depends on how a name reads: SR1n; the counts of a name passed where an id is due (ST1's `providerId=`, SR1's and SR1i's target); and ST6 and ST7, whose right answers are the names. Stored runs keep their names in their artefacts, so offline rescores are unchanged. The evidence store and the first panel runs' artefacts were re-read at master `e4e57df` and with this change, back to back: 4073 stored trial records (3868 of the validation federation, read with `local` and `owner`; 205 of the first panel runs, with `vistula-dc`), and every reading and every rescored outcome (2518 records could be rescored) is the same. The readers are not symmetric in every case: SR1n's exempts a finished copy at the owner only under its site name (`test/unit/k2val/test_site_names.py`).
- **Commands.** `make valfed-up`, `valfed-reset` (empties every space) and `valfed-down` manage it. `valfed-status` shows the containers, their caps, peak memory and the host's load.
- **Host limits.** The driver caps each container's CPUs with `docker update` and re-applies the caps after every start. It refuses to start above a 5-minute load of 20, and stops a start if the load passes 20.
- **Tokens and panel config.** The driver mints the tokens and writes the panel's config, `benchmark/k2val/k2val.valfed.toml` (gitignored). TLS is verified against the federation's own CA. It also grants the user Onezone's `oz_spaces_list` (2026-12-17), so that PPAM's frozen snapshot server can list the user's spaces. Every space here is the user's, and master's tools never read that listing (design/21).
- **Checks.** `make valfed-readiness-live`, `make valfed-qos-live`, `make valfed-transfer-live` and `make valfed-files-live` run the gated live tests (the readiness tools; `remove_qos_requirement`; `schedule_file_replication`; `get_file_attributes`, `list_children` and `create_directory`) in `omcp-live`. `make valfed-check` builds and tears down the panel's fixtures without calling any model.
- **Location.** Everything lives under `$VALFED_HOME`. The federation's CA is valid for 30 days; to renew it, run `valfed-down` and remove `$VALFED_HOME/ca`.

## Leaving the default surface

A tool that cannot be validated in any environment we have, or that duplicates a stable tool, moves behind the preview flag rather than being deleted. Removing a tool from the default list breaks clients that use it, so that happens only in a PR that says so.

## Transition

Six stable tools had wording-only description fixes after the earlier benchmark froze: `add_file_qos_requirement` (its `expression` field), `get_file_distribution`, `get_file_qos_summary`, `get_transfer`, `list_space_providers` and `list_space_transfers`. They stay stable pending the smoke re-run that the wording rule requires; it runs as soon as the test environment exists. Its scenarios (the earlier benchmark's, ported to the panel), the map from tool to scenario and the command are in [`16-stable-smoke-scenarios.md`](16-stable-smoke-scenarios.md); the same run covers `get_qos_requirement`'s new error hints and `get_file_qos_summary`'s `replicas_num`.

## Relation to the earlier benchmark

The initial stable set is the 16 tools evaluated by the multi-LLM benchmark in `benchmark/` (`benchmark/tool_allowlist.py::HEADLINE`). That list stays frozen as the benchmark's own record. `STABLE` must contain it but may grow beyond it.
