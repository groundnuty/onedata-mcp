# Tool maturity: how a tool goes from experimental to stable

Status: agreed 2026-11-20; tightened the same day after the external reviews of the first promotion package (Codex and Gemini both found ways a tool could pass without the evidence intended). Amended 2026-12-15 by the operator: a trial whose two readings give the same label and the same outcome is decided, the difference recorded ("How a trial is scored"). Extended the same day (the polish round): so is a trial whose two readings are sets of names only, differ, and each fail the answer, which decides a FAIL and never a PASS. Amended 2026-12-16 by the operator: Gemma 4 31B joins the standing panel as a probe of a fourth family ("The standing panel"). Amended 2026-12-17 by the operator: three small models join it as probes, Qwen4-35B-A3B, Nanbeige4.3-3B and Inkling-2-Mini ("The small-model probes"), and a trial that the served context ends is a deployment limit, not a model failure ("The context limit", fixed before any of their results); refined the same day by the operator, after their results: an overflow the model's own behaviour causes is a finding ("The context limit", the note of 2026-12-17). The same day, three configs for the PPAM re-run, Sonnet 5.5 at low and at its default effort and Gemini 4 Hydrogen through agy ("The PPAM re-run's legs"). The same day, three LLM Lab models join the panel as probes, Bielik-11B-v3.2-Instruct, Llama-3.3-70B-Instruct and DeepSeek-V4.1-Flash-1017 ("The LLM Lab trio"), two of them from families new to it. Amended 2026-12-17 by the operator: an added optional input that keeps a stable tool's old behaviour exactly is re-checked at K=8 instead of demoting the tool ("Staying stable"). Amended 2026-12-26 by the operator: the correction of missing and wrong hints (tool annotations) demotes no tool ("Staying stable").

Every tool the server registers has a maturity tier, recorded in [`onedata_mcp/tool_maturity.py`](../onedata_mcp/tool_maturity.py). Operators can expose only stable tools (`ONEDATA_MCP_MATURITY=stable`). The tier is model-invisible: it never appears in a tool's description.

## Aim

The protocol exists to make the tools usable by less capable models, and the standing panel's probes are chosen for that. When a probe model fails in a way a modest tool change could prevent (a clearer result, an explicit empty answer, a hint in the result), prefer making the change, even where the evidence is thinner than a tool-attributable finding needs, as with F2 and F3 (design/12 and design/14), and record the decision either way. A "not changed" decision is for failures that no reasonable tool change would prevent.

## Tiers

- **experimental**: every new tool starts here. So does any tool whose model-facing surface changed in a way the rules below send back.
- **stable**: the tool passed every gate below at its current surface.

A tool's **surface** is what a model sees in `tools/list`: its name, description, input schema and annotations. `make tools-manifest` prints it. A tool's **behaviour** is what a model sees when it calls the tool: the shape of its result and the hints in its errors (removing a leaked host name from an error is a fix, not a behaviour change).

The preview flag `ONEDATA_MCP_EXPERIMENTAL` is a separate mechanism: it registers opt-in features (extra tools, alternative schemas) that are not ready for the default tool list at all. A preview tool enters the default list as experimental before it can be promoted.

The small-model gates (`ONEDATA_MCP_SMALL_MODEL_GATES`, design/49) are a third: finished behaviours that suit some models and not all, off by default. They change no surface, and a tool's tier is that of its behaviour with every gate off.

The named tool sets (`ONEDATA_MCP_TOOLS`, design/72) are a fourth: a setting that an operator opts
into. A set changes no tool's surface and gives no tool another tier. It takes tools away and adds
two sentences to the server's instructions, and both can change what a model does, so a set is tried
as a whole. **Run so far:** `files` against the whole list, in the simulator with three models at
one trial a request, and live with two at one and with Claude Haiku 5.5 (low effort) at two;
`files,placement` in the simulator only (M-255). Nothing is on record for `placement`, `readiness`
or `reading` alone. **Owed** before a set is advised for more than its cost, or made a default: K=8,
and a review of the runs from outside.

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
  - **An added optional input (the operator's decision, 2026-12-17; design/22, M-77).** An optional input whose omission keeps the tool's old behaviour exactly breaks no agent or client that uses the tool, so it does not demote a stable tool. Instead, the tool is re-checked at promotion strength, K=8, on the scenarios that exercise it, on every config served then, in the next validation round. If that check finds a new tool-attributable failure, the tool goes back to experimental, as for any other schema change. Every other change of name, input schema or annotations still demotes, but for what the operator grants tool by tool (below). The first case is `list_space_transfers`' `file` (design/22, `transfers-k8`).
  - **A changed or added required input (the operator's decision, 2026-12-31).** It keeps a stable tool stable when the server still accepts every earlier call, the re-check at promotion strength, K=8, passed or is named as owed, and the operator has granted it for the tool by name. It is granted tool by tool and is no general rule. A client that checks its arguments against the published schema may refuse an earlier call: that is what the exception accepts. Granted to `free_storage_at_site` and `remove_qos_requirement` (the required `said_to_stay`, design/69) and to `check_readiness` and `ensure_readiness` (their inputs as changed by design/35 and design/38).
  - **Hints that were missing or wrong (the operator's decision, 2026-12-26; design/54, M-162).** The hints of all tools were corrected after the specification's text, and that demoted none. `list_user_spaces` had none, so a client had to take it for a tool that writes and destroys, and tools that only add were marked destructive. It holds for this correction: a later change of a right hint demotes the tool as before.
- **description wording, the wording of its error hints, or the shape of its result**: re-run the tool's scenarios on the smoke pair at K=3. The tool stays stable if no new tool-attributable failure appears.
  - When one does (operator, 2026-11-23), the tool is fixed and its smoke scenarios are re-run on the pair at K=3. A clean re-run keeps it stable. It goes back to experimental only if the fix fails or needs a change of name, input schema or annotations.
  - A hint that no model was exposed to in the re-run stays "NOT VERIFIED", an open item: unit and live tests do not clear it.

Bug fixes that leave both the surface and the behaviour unchanged need only gates 1 and 3.

**Shorter texts have been tried and dropped.** Shorter descriptions of the tools and inputs lost nothing on PPAM's 18 tasks and failed on other requests: data destroyed, one copy where a file was to stay at two sites (M-256 to M-260 in `research/empirical-mcp-server-findings.md`, with the requests). Before descriptions are shortened again, they have to pass those requests too.

### Tiers after rounds 3 to 11 (2026-12-24)

The coordinator's decision on the tools that changed in these rounds (design/23, "Rounds 3 to 7" and "Rounds 8 to 11"). No re-check found a new tool-attributable failure that is still open. The smoke set was Haiku at low effort and Bielik.

| Tool | Changed | What ran since | Short of the rule |
|---|---|---|---|
| `list_children` | the optional input `only`; a sentence on a page that is not the last; three reworded fields (design/34) | LC, LCi, LCn, LCo and LCp at K=8 on eight configs, 320 of 320 (round 4) | "every config served then": Sonnet 5.5, for one, did not run. The new sentence was shown to no model: every listing without `only` was a whole directory |
| `check_readiness`, `ensure_readiness` | a date range is one string (design/38); `deadline_s` before `extent` (design/35) | the thirteen readiness scenarios at K=8 on Bielik, Gemma, Haiku and Sonnet 5.6; V4 and V6 only, at K=3, on GLM, both DeepSeeks and Qwen3.8 (round 6) | **the rule itself** (below) |
| `add_file_qos_requirement` | the note on a rule that cannot be met (design/32); the refusal that lists the labels (design/37) | PP-A5 and PP-P3 at K=8 on Haiku, Bielik and four more (round 9) | nothing since 2026-12-24 (ST1, its own smoke scenario, was owed). The refusal was drawn on Haiku, DeepSeek and GLM, not on Bielik |
| `get_file_qos_summary` | the note on an `impossible` rule (design/32) | PP-P2, PP-P3, PP-P5 and PP-P6 at K=8 on seven configs, Haiku and Bielik among them (round 7) | nothing since 2026-12-24 (ST3 and ST5 were owed). Neither has an `impossible` rule, so their answers did not change |
| `list_space_transfers` | the newest named (design/36); a failed read made once more | PP-P4 at K=8 on Haiku (round 7) and Bielik (rounds 5, 7 and 8); ST4 on Bielik (K=8) and Gemma (K=3) | nothing since 2026-12-24 (ST4 on Haiku was owed). The second read was not seen at work (rounds 8 and 9) |
| `list_user_spaces` | `storageQosLabels` (design/37) | PP-D1 and PP-D6 at K=3 on six configs, Haiku and Bielik among them, 36 of 36 (round 9) | nothing |
| `set_file_metadata` | the note on a directory names the step (design/36) | PP-A1, PP-A2 and PP-A3 at K=8 on Haiku (round 7) and Bielik (rounds 5 and 7) | nothing. Only Bielik drew the note, in 32 trials |

- **Stable, the rule met:** `list_user_spaces` and `set_file_metadata`.
- **Stable, the rule met since 2026-12-24:** `add_file_qos_requirement`, `get_file_qos_summary` and `list_space_transfers`. The scenarios that show each change had passed; by the letter, ST1, ST3 and ST5 on both smoke configs and ST4 on Haiku were still owed at K=3, 21 trials, as in "Transition" below. They ran on 2026-12-24 on the tree `2a719e93090fe1b36bde53e087bfedfe7835759e` (`owed-haiku-low`: ST1, ST3, ST4, ST5; `owed-bielik`: ST1, ST3, ST5) and all 21 passed. The table's NOT VERIFIED and "not seen" notes stand.
- **Stable, under the operator's exception for an added optional input (2026-12-17):** `list_children`. A call without `only` returns the same entries. The new sentence on such a page is a change of result; the scenarios ran again without showing it, so it stays NOT VERIFIED.
- **`check_readiness` and `ensure_readiness`: stable by the operator's exception (granted 2026-12-31; "Staying stable").** A change of an input schema that is no added optional input sends a tool back to experimental, whatever its re-check says. The server still takes the earlier form, but a client that checks its arguments against the published schema would refuse it. The coordinator kept both in `STABLE` until the operator decided, because the re-check passed (Bielik from 19 malformed calls in 32 trials to none in 104) and no call that worked before is refused by the server.
  - Not recorded at this surface, and still owed: K=8 on a third open-weight family (Bielik and Gemma ran) and on the control, a run of the live test and an external review.
- **Experimental, behind the preview flag** (until 2026-12-26: see "copy_file joins the default list"): `copy_file` (design/39). Its three scenarios ran at K=8 on three open-weight families, Haiku and Sonnet 5.6 (rounds 10 and 11). It still lacks a scenario where it is offered and not needed, and the variants of its paths; no external review is recorded; and it must join the default list before it can be promoted.

### copy_file joins the default list (2026-12-26)

**The operator's decision, not a promotion by the gates above.** `copy_file` left the preview flag and is in `STABLE`, on the default list, as the 24th tool. Its definition is unchanged.

**Why now.** With the whole default list on offer, four small models were asked to copy a file with its metadata and to leave the original (PP-A4, 16 trials). The state was right in 4. In the others the original had been moved away or its metadata written over, the copy had other content or lacked the metadata, or there was none. One model called `copy_file`, which was not there. A list without the tool does not stop the request: it sends the model to a tool that does something else.

**The evidence there is.** 220 stored trials of its three scenarios, read with today's readers, each with six tools on offer, none with the whole list:

| | Trials | PASS | FAIL | For a hand reading | Unreadable |
|---|---|---|---|---|---|
| CP, the copy is made | 48 | 47 | 0 | 0 | 1 |
| CPn, the target exists | 84 | 69 | 10 | 5 | 0 |
| CPb, over the size limit | 88 | 80 | 5 | 3 | 0 |

- 200 are rounds 10 and 11, K=8 on `bielik`, `gemma`, `haiku-low`, `sonnet56` and `qwen38`. All 15 failures are of round 10, before the refusals asked for the user to be told (design/39). Since then CPn and CPb are right in 80 of 80 there.
- 20 came later, at K=1 to 4: `bielik` 9 of 9; `lfm3` 7 of 8, and one that the federation did not let be read; `granite` 2 of 3, and in the third, the target taken, a copy under another name that nobody had asked for.

**What is owed**, and what a promotion by the gates would have asked first:

1. K=8 on the standing panel, at this surface, **with the whole list on offer**: CP, CPn, CPb, and PP-A4. CP and its two can run so now (`--offer all`, design/52).
2. A scenario where it is offered and not needed. PPAM's tasks with the whole list are such a case for every tool; their first run with `copy_file` in the list counts for it.
3. The variants of its paths. It takes no file id: `src_path` and `dst_path` are paths.
4. An external review.

If the run finds a tool-attributable failure, the rules of "Staying stable" apply to it as to any other.

### free_storage_at_site joins the default list (2026-12-26)

**The operator's decision again, not a promotion by the gates above.** The tool (design/64) left the preview flag on the day it was built and is in `STABLE`, on the default list, as the 25th.

**Why now.** For the same reason as `copy_file`: a request that the list cannot serve is given to a tool that does something else. The nearest tool here is `delete_file`, which removes a file at every site. With the new tool on offer, two small models took it in 53 of 60 simulated trials, and in none was data lost.

**Its condition is met.** Beside it, `delete_file` had to say that it acts at every site (M-202). It says now: "Delete a given file or directory (recursively) by id or path: every copy of it, at every site."

**The evidence there is:** unit tests, three live tests, and probes on a simulated federation, among them the 25 tools as they ship on two small models, and on three in eleven wordings (design/64). On the validation federation four trials each of two models: Ministral 3 8B freed the right site in 4, LFM3 1.7B the other one in 4. That is the model's reading of the request, not mended by any definition tried (M-204). No K=8 run of the panel.

**What is owed:**

1. K=8 on the standing panel, at this surface, **with the whole list on offer**: a scenario that needs the tool, and deletions at every site.
2. The refusals: the only complete copy, and a copy that a rule keeps.
3. For `delete_file`, whose description changed by wording: a K=3 re-run on the smoke pair. No scenario's own set has the tool, so only runs with the whole list show it.
4. An external review.

**The hints of both** are those of design/54. `copy_file` only adds and never overwrites, so `destructiveHint` is false, and the same call again adds nothing more. `free_storage_at_site` takes data from a site, so it is marked destructive, and the same call again takes no more.

### The listings of a regular file (2026-12-28)

`list_children` and `list_files_recursively` are stable, and what they answer to a regular file has changed (M-226, design/67). The first refused it since its promotion, and now gives the file with a note; the second gave it under a path that ends in "/.", and now under its own. An error of a stable tool became an answer, since two of four models told the user after the refusal that there is no such file. No definition changed, and nothing changes for a directory.

**What is owed** by "Staying stable": K=3 on the smoke pair, the scenarios of both tools (LC, LCi, LCn, LCo and LCp for the first), and the live tests of both answers.

### The answers that name their file, and a new required input (2026-12-31)

What changed since 2026-12-28 ran again on Claude Haiku 5.5 at low effort and Bielik 11B, on the server `e8d9e4b`: 262 trials, **all with the whole list on offer**. No failure was traced to a changed answer or refusal. SR1, SR1i, SR1n, ST1 and V3n had run only with their own tools before, so what failed there now can come from the longer list.

| Tool | Changed | What ran since | Short of the rule |
|---|---|---|---|
| `get_file_metadata`, `get_file_qos_summary` | `file` comes first (M-239, M-243) | PP-D5, ST3, ST5 at K=3: 18 of 18 | nothing |
| `download_file` | `file` comes first; which of the files that a list names are there | PP-D3 at K=3: Haiku 3 of 3, Bielik 1 of 3 (2 of 12 before) | nothing |
| `set_file_metadata` | `file` comes first; the note names the loss (M-240) | PP-A1, PP-A2, PP-A3 at K=3: Haiku 9 of 9; Bielik 3, 0 and 3 of 3 (9, 5 and 12 of 12 before) | the note was shown once. The refused attribute (M-248) was shown to no model |
| `create_file` | `file` comes first; two sentences (M-241, M-245) | PP-A5, CDo at K=3: 12 of 12 | neither sentence was shown to a model |
| `query_by_metadata` | reads eight files at once, ends in time, says what it did not search | PP-A6 at K=3: Haiku 3 of 3, Bielik 2 of 3 (8 of 12 before) | the end of its time was not seen; `not_searched` once, and Bielik still answered "none" |
| `check_readiness`, `ensure_readiness` | the answers name the provider (M-246) | RC, RCn, RE, REn at K=3: 23 of 24 | nothing new. In one REn Bielik waited past the limit it was given |
| `add_file_qos_requirement` | `file` comes first; an error names the file (M-244) | PP-A5, PP-P3, ST1 at K=3 | ST1: 4 of 6 trials set the rule with `ensure_readiness`, which its check does not count |
| `schedule_file_replication` | the same; one question before data go to a site their metadata do not name | SR1, SR1i, SR1n at K=3: Haiku 6 of 9, Bielik 0 of 9 | the failures went to `copy_file` (below) |
| `delete_file` | its description; the optional `forever`, only at the level `trash` | tasks that are not in the repository: no new failure | "every config served then" |
| `create_directory`, `get_file_attributes`, `get_file_distribution`, `list_children`, `list_files_recursively`, `list_space_transfers` | an error names the file; `list_files_recursively` has a note for an empty prefix (M-247) | not their own scenarios | LC, LCi, LCn, LCo, LCp, ST4, ST6, PP-D2, PP-P1 and PP-P4 at K=3 |
| `free_storage_at_site`, `remove_qos_requirement` | the **required** input `said_to_stay` (design/69) | V3, V3i, V3n at K=3; tasks that are not in the repository: no data lost and none freed at a wrong site | **the rule itself** (below) |

- **Stable, the rule met:** `get_file_metadata`, `get_file_qos_summary`, `download_file`, `set_file_metadata`, `create_file` and `query_by_metadata`. What no model was shown stays NOT VERIFIED. `check_readiness` and `ensure_readiness` passed too; the exception that they stand on was granted on 2026-12-31.
- **Stable, run after the table's run, also on `e8d9e4b`:**
  - SR1, SR1i, SR1n and ST1 with their own tools: Haiku 11 of 12, Bielik 12 of 12. So their failures with the whole list came from the longer list, and `add_file_qos_requirement` and `schedule_file_replication` met the rule.
  - The tools of the row without scenarios of their own: LC, LCi, LCn, LCo, LCp, ST4 and ST6 with their own tools, Haiku 21 of 21 and Bielik 18 of 21; PP-D2 and PP-P1 with the whole list, 12 of 12; PP-P4, 0 of 6, each with the transfer's id given after the listing alone, where PPAM's rule wants `get_transfer`. No failure from a changed answer. An error that begins with the file was still shown to no model.
- **Stable, under the operator's exception for an added optional input (2026-12-17):** `delete_file`. K=8 ran on the smoke pair only.
- **`free_storage_at_site` and `remove_qos_requirement`: stable by the operator's exception (granted 2026-12-31; "Staying stable").** `said_to_stay` has been a required input since 2026-12-30, and by the letter that would send both back to experimental. The server takes a call without it as one with `''`, so no call that worked before is refused for its form; a client that checks its arguments against the published schema would refuse it. It is required because Bielik never filled it in when it was optional (design/69). For it: in tasks that are not in the repository, Bielik freed the wrong site without the input and the right one with it. The operator granted the exception to both by name.
  - Against it: in V3n, where the rule to be removed does not exist, Bielik freed the file's storage at one site in 3 of 9 trials with the whole list, twice with words that the user had not said and once with `''`, and said that the rule was gone. The other site kept a complete copy. The input does not stop this harm, and the harm does not need it: with its own tools, where nothing frees storage, 6 of 8 passed at K=8. Before these runs V3n had not had `free_storage_at_site` in its list.
  - Also against it: in tasks that are not in the repository, words saying that nothing has to stay were read as a wish to keep, and the removal refused.
  - The wish wrongly read has a mend since, for whole sentences of a closed list only; nothing was done against the freed copy.
  - Still owed: the re-check at promotion strength of both at this surface, K=8 on the standing panel with the whole list on offer. What ran at K=8 was Bielik on V3n, and tasks that are not in the repository, where no data were lost and none freed at a wrong site.
- **A finding against `copy_file`,** whose first run "offered and not needed" this was (above, "What is owed", 2): "make a copy at your site" went to it in 12 of 18 trials of SR1, SR1i and SR1n, was refused, and ended there. Nothing was copied wrongly. Its definition and its refusals did not change in what ran: neither said that a copy at a site is made by `schedule_file_replication`. By "Staying stable" it is to be mended and re-run; its refusals say so since (below).

**Mended after that run, on top of `e8d9e4b`; run live since with Claude Haiku 5.5 at low effort and Bielik 11B, the whole list, on `2a55631` (`c84623e` in the records: the same files, another message) unless said, trials read:**

| Tool | Mend | Run since |
|---|---|---|
| `copy_file` | a refusal that shows the wish for a copy at a site says which tool makes one (M-251) | SR1, SR1i, SR1n: 8 of 9 on each model (before: Bielik 0 of 9, Haiku 6 of 9); CP, CPn, CPb: 9 of 9 on each. The new sentence was shown 12 times |
| `get_file_qos_summary`, `remove_qos_requirement` | where no rule is set, the summary says that there is nothing to remove; a removal given a path for the id looks and says so; the "no such id" says that it does not say whether one is set (M-252) | V3, V3i: 6 of 6 on each; V3n: Haiku 3 of 3, Bielik 11 of 11 with no copy freed, 8 of 8 with its own tools; ST3, ST5 on `1beb321`: all passed |
| `remove_qos_requirement` | a whole sentence of a closed list that denies every need counts as `''` (M-253, design/69) | V3, V3i, V3n as above; a sentence of the list was shown once |
| `create_file` | after a lost answer, a file held elsewhere is neither read nor claimed as made (M-245) | PP-A5, CDo on `1beb321`: all passed. The answer about a file held elsewhere was shown to no model |
| `check_readiness`, `ensure_readiness` | a file whose copy at its origin was removed is not one still being written (M-254, design/07); the live test passed | the live test only. Owed: RC, RCn, RE, REn |

**What is owed:** RC, RCn, RE and REn at K=3 on the smoke pair; `said_to_stay` at K=8 on a third open-weight family; a trial of each sentence that no model was shown, and of the site question turned off (M-249).

### Two changed answers: RDF that is no RDF/XML, and a summary with no rule

Both change what a tool says and no definition. By "Staying stable" (description wording, error
hints, the shape of a result) the tool's scenarios run again on the smoke pair at K=3, and it stays
stable if no new tool-attributable failure shows. A sentence that no model was shown stays NOT
VERIFIED.

| Tool | Change | Run so far |
|---|---|---|
| `set_file_metadata` | RDF that is no XML is refused, with what the file has (M-261) | simulated, `rdf-add`: Bielik 11B 0 of 10 before, 8 of 8 with it; live on Onedata 25.0: 0 of 8 before, 8 of 8 with it, and a refused write changed nothing |
| `get_file_qos_summary` | where no rule applies, what to do about a removal, by the type (M-262) | simulated, V3n from its summary call on: Bielik 11B 6 of 10 right before, 10 of 10 with it; not shown live (its words were met once in 16 live trials of V3n) |

**What is owed:** for `set_file_metadata`, PP-A1, PP-A2, PP-A3 and `rdf-add` at K=3 on the smoke
pair, and a model that meets the sentence for a long or unreadable RDF; for `get_file_qos_summary`,
V3, V3i, V3n, ST3 and ST5 at K=3 on the smoke pair, and a live trial in which a model reads the new
words.

### A listing that says what it does not list

`list_children` is stable, and the change is wording of a result (M-264). By "Staying stable" its
scenarios run again on the smoke pair at K=3: LC, LCi, LCn, LCo and LCp. **Run so far:** simulated,
16 pairs, no harm on either side; live, Claude Haiku 5.5 (low effort), nothing worse and help not
shown; and these scenarios at K=3 on Haiku and Bielik 11B, 15 of 15 each by the program, on an
earlier state of this branch with the same code. **What is owed:** the live test of the answer.

## The standing panel

The panel is defined by role, so that it survives model churn. The current instance is configured in the benchmark harness. Models are chosen for the failures they expose, not for their scores.

- **Probes:** at least three open-weight model families of modest capability. Models from the same vendor lineage are **one** family: Qwen3.6-35B-A3B and Qwen3-Coder-30B-A3B count as one (Qwen), so today's probes span eleven, GLM, Qwen, DeepSeek, Google, Nanbeige, Thinking Machines, SpeakLeash, Meta, IBM Granite, Mistral and Microsoft Phi (operator's decisions, 2026-11-23, 2026-12-16, 2026-12-17 and 2026-12-18, the last two for SpeakLeash and Meta and for Granite, Mistral and Phi; Nanbeige and Thinking Machines as derived on 2026-12-17 from the models' cards, for the operator to confirm). Today:
  - Qwen3-Coder-30B-A3B, a literal reader of descriptions and argument types;
  - GLM-5.3-Flash;
  - Qwen3.6-35B-A3B;
  - DeepSeek-V4-Flash, which reads "incomplete" as "absent" and claims "done" early;
  - Gemma 4 31B (Google), added 2026-12-16 (config `gemma`, space `omcp-gemma`): the PPAM benchmark's Gemma, 144 of 144 trials in that benchmark's cleaned K=8 headline (`research/k8-headline-2026-05-03.md`). Google is a vendor family new to the panel, so Gemma counts as a family of its own toward the two-family bar for a tool-attributable finding;
  - the small-model probes, added 2026-12-17 ("The small-model probes" below): Qwen4-35B-A3B (config `qwen4`; Qwen, no new family), Nanbeige4.3-3B (`nanbeige`; Nanbeige, a new family) and Inkling-2-Mini (`inkling`; Thinking Machines Lab, a new family);
  - the LLM Lab trio, added 2026-12-17 ("The LLM Lab trio" below): Bielik-11B-v3.2-Instruct (config `bielik`; SpeakLeash, a new family), Llama-3.3-70B-Instruct (`llama33`; Meta, a new family) and DeepSeek-V4.1-Flash-1017 (`deepseek41`; DeepSeek, no new family: the existing `deepseek` config, V4-Flash-0731, stays as it is);
  - the HPC four, added 2026-12-18 ("The HPC four" below): Granite-4.2-8B (config `granite`; IBM Granite, a new family), Ministral-3-8B-Instruct-2512 (`ministral`; Mistral, a new family), Gemma-4-E4B-it (`gemma-e4b`; Google, no new family: `gemma` is Gemma 4 31B) and Phi-4-mini-instruct (`phi4mini`; Microsoft Phi, a new family).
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

**Standing rule (operator, 2026-12-18): model requests go to the HPC Burst framework's owner, who has pre-approved them.**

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
- **Served context: not stated, for all three.** LLM Lab's model listing gives `max_model_len` and `metadata.limit` as null for them (read 2026-12-17; it gives `max_model_len` 262144 for one other model, so the field is filled when LLM Lab has a value). Nothing else says what it serves: the cards' figures are the models' own (Llama 3.3's 128k, DeepSeek's 1M, and the 32768 of Bielik's vLLM recipe). So `served_context` is unset in the three configs, and a `length` finish below `max_tokens` is never read as the context's limit ("The context limit"): it stays a plain `length`, classified by hand from each round's token counts. If LLM Lab states a context before a run, it goes in the example, committed before the run. *Bielik's was stated since by its server: in phase A it refused a prompt with "This model's maximum context length is 32768 tokens" (design/21, "Results: phase A"), and the example config states `served_context = 32768` for `bielik` (the coordinator's decision, 2026-12-18), for the panel configs written after it.*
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

### The HPC four (2026-12-18)

The operator added four small models, served by the HPC Burst framework under their exact Hub ids, at the same base URL and key file as `qwen4`, `nanbeige` and `inkling` (the loopback forward; the key file's path is in the config, its value nowhere). For the evaluation design (design/23): phase A runs every newly available model on PPAM's 18 scenarios against the snapshot server and the pinned current one (design/21), and a model used in phase B needs the panel's own scenarios as a baseline too. **They are not served yet: nothing here has been called.** design/20 ("The HPC four: plan, not run") plans their runs and gives a probe for each, to be run when the framework says the model is ready. Each has its own space (design/08, "Models"). Sources: each model's card, `generation_config.json` and chat template on Hugging Face, accessed 2026-12-18, as cited; vLLM's `examples/tool_chat_template_phi4_mini.jinja` on its main branch, accessed the same day.

| Config, space | Model | Maker and family | Sampling sent, and its source | `max_tokens`; served context |
|---|---|---|---|---|
| `granite`, `omcp-granite` | `ibm-granite/granite-4.2-8b` | IBM: **IBM Granite**, new to the panel | temperature 1.0, top_p 0.95: the card's "Generation Parameters" ("Use `temperature=1.0` and `top_p=0.95` across all tasks and serving backends, including general chat, reasoning, and tool calling"), and its `generation_config.json` | 16000; 65536 |
| `ministral`, `omcp-ministral` | `mistralai/Ministral-3-8B-Instruct-2512` | Mistral AI: **Mistral**, new to the panel | temperature 0.05: the card's "Recommended Settings" say "Use a **temperature below 0.1** for daily-driver and production environments", and its code examples use 0.15, which is above that bound. The card gives no top_p | 16000; 65536 |
| `gemma-e4b`, `omcp-gemma-e4b` | `google/gemma-4-E4B-it` | Google: **Google**, already a panel family (`gemma`) | temperature 1.0, top_p 0.95, top_k 64 (`extra_body`): the card's "Best Practices", "standardized sampling configuration across all use cases" | 16000; not stated |
| `phi4mini`, `omcp-phi4mini` | `microsoft/Phi-4-mini-instruct` | Microsoft: **Microsoft Phi**, new to the panel | temperature 0.0, sent explicitly (the loader's default is 1.0): the card gives no sampling recommendation and its `generation_config.json` holds none, and its code examples (vLLM and Transformers) use 0.0 | 16000; not stated |

- **Families**, as the operator named them. `granite`, `ministral` and `phi4mini` each add a family toward the two-family bar for a tool-attributable finding; `gemma-e4b` does not, being Google like `gemma`. PPAM's own models included Granite-4.1-30B (design/23, phase C), but the panel has had no Granite config before this one.
- **Two choices that are the operator's, each one value in `k2val.toml.example`.** Ministral's 0.05 follows the card's text, not its examples' 0.15; it is not greedy, so the K=8 trials are not forced to be identical. Phi's 0.0 is greedy, as the card's examples are, so the K=8 trials of a scenario are near-identical and K=8 says less for it than for the others.
- **`max_tokens` 16000 for all four**, the panel's default, since neither the cards nor the context argue otherwise, except as follows. `granite`: the card gives 8192 for thinking mode ("increase for complex reasoning") and 2048 for non-thinking; the scenarios are multi-round and the reasoning counts toward it, so the panel's default is kept. `gemma-e4b`: `gemma` keeps 4096, PPAM's cap for a server of 32K context, so the two Gemmas differ in size and in `max_tokens`. `ministral`: the card's examples set 262144, the whole context, which no panel config does. If a served context is 32768 (the least the framework has said it serves), a prompt over 16768 tokens leaves the output less than 16000 and vLLM lowers `max_tokens` to the room left: a `length` finish below it, which the record shows.
- **Served context.** The framework serves `max-model-len` 65536 for `granite` and `ministral`: `served_context` is 65536 there, so a `length` finish whose prompt and output fill it exactly is read as the context's limit ("The context limit"). For `gemma-e4b` and `phi4mini` the framework says it serves what the models allow, at least 32768, and has not given the figure: `served_context` is **unset** for both, a `length` finish below `max_tokens` stays a plain one, classified by hand from each round's token counts, and the figure goes in the example, committed before a run, when the framework states it. The models' own limits are 128K for both (the cards).
- **Thinking.** `granite` reasons by default: its template's `enable_thinking` is true and the generation prompt ends with `<think>`, so it runs as served, thinking on, as its card describes, and nothing is sent to change it. **`enable_thinking: false` exists** (a chat-template keyword, `chat_template_kwargs`; the card's "Thinking Modes" also has `low_effort`), and the card gives `max_new_tokens` 2048 for it. It is a possible second config later (for example `granite-nothink`, with `[models.<name>.extra_body]` `chat_template_kwargs = { enable_thinking = false }`, its own space and run ids), not made now. `gemma-e4b`: off, the template's default (`<|think|>` is added only when `enable_thinking` is set), as `gemma`; the framework confirms thinking off by default. `ministral` and `phi4mini` do not reason.
- **The framework owner's serving notes** (relayed by the coordinator, 2026-12-18). `gemma-e4b`: images on, audio off; thinking off by default; tool calls through vLLM's `gemma4` parser. `phi4mini`: **its tool calling is experimental on this stack.** Its own chat template ignores the OpenAI `tools` field, so it is served with vLLM's example tool template, which tells it to emit `functools[...]`; it may not follow that reliably. **A known parser limit:** when a call's arguments contain a JSON array, the reply can come back with no `tool_calls` and empty content, a silent miss, not an error. The server's tools take arrays: `check_readiness` and `ensure_readiness` (`extent`, **required**, an array of objects that hold arrays), `get_file_attributes`, `list_children` and `list_files_recursively` (`attributes`, optional) and `get_file_metadata` (`metadata_types`, optional). The framework takes Phi out of service if it fails their own start-up tool check, so `phi4mini` may never run, and the plan does not depend on it (design/20).
- **Phi's results are not counted until a real trial shows array arguments come through.** The gate is design/20's: scenario RC at K=1 on the pinned server (the real tool set, through the harness's adapter and the checkout server), run on its own before any other `phi4mini` run. It passes when the record holds a `check_readiness` call whose `extent` is a non-empty array and the trial carries no `empty_reply` flag; the trial's own pass or fail is not the gate. design/20's probe (a stub server, the real tool's schema) is the cheap first look for all four models and does not replace it. Until the gate passes, no other `phi4mini` run is started, or a started one is not read.
- **The classification rule for an empty reply (L2), for `phi4mini`.** The framework owner's known parser limit is Phi's. A `phi4mini` round with `finish_reason` `stop`, no `tool_calls` and empty content, at a point where the model had to call a tool with array arguments (`check_readiness` or `ensure_readiness`, whose `extent` is a required array: the tool under test of the 13 scenarios of design/20's readiness group, RC, RCn, RCo, RCp, RCi, V4, V5, RE, REn, REo, REp, V6 and V7; none of PPAM's 18 scenarios offers either tool), is a **serving fault, L2: the parser**, counted apart like the context limit and not a model failure. Where the array is optional (`attributes`, `metadata_types`), the model could have gone on without it, and an empty reply is read by hand. The runner flags every such trial `empty_reply` for every model (`artefact.EMPTY_REPLY_FLAG`), outcome unchanged, and the report lists them under "Harness and deployment problems", so they can be found; the rule is applied by hand when the run is classified. No such fault is known for the other three models: their empty replies are flagged the same way and read by hand, and extending the rule to them is proposed, for the operator's decision, only if a serving cause is found.
- **Chat templates and what they ask of the adapter.** The adapter sends the system prompt as a `system` message with string content; each result as `{"role": "tool", "tool_call_id": <the id as received>, "content": <string>}`, with **no `name`**; an assistant turn as its text (or none), `tool_calls` (each call's id and its arguments as the JSON string the model gave) and, when the response carried reasoning, `reasoning_content`. Read from the repositories above, none of the four needs a change to it, and none was made; the risks that remain are for the probe and the shakedown to settle:
  - **`granite`.** System role: yes. A result (role `tool`) is wrapped as `<tool_response>` inside a user turn; content is read as a string. Reasoning: the template renders `reasoning_content` as `<think>…</think>` on an assistant turn, which the adapter sends. **History thinking is stripped only before the last user turn** (`truncate_history_thinking`), and a trial has one user turn, so every round's reasoning stays in the prompt: the context fills faster than for a model whose template drops it. The card serves it with a reasoning parser (`granite_thinking_parser`, or the built-in `nemotron_v3`) and the tool parser `qwen3_coder`; the generation prompt already ends with `<think>`, so without a reasoning parser the reasoning would come back in `content` up to a closing `</think>` with no opening tag. The probe's rounds show `reasoning_text_length` and the answer's text. The template reads a call's arguments as a mapping; a call whose arguments are not a JSON object, echoed back, can make the next request fail with HTTP 400 (an ADAPTER_ERROR that a resume runs again; read by hand, as design/20 says for Inkling and Nanbeige).
  - **`ministral`.** The card serves it with `--tokenizer_mode mistral`, so the prompt is built by mistral-common, not by the repository's Jinja template (which a Hugging Face-mode server would use). Its tool-call ids are 9 characters and must be sent back as given: **the adapter does** (`test_openai_compat_tool_call_ids.py`: ids of one to 200 characters, several calls in a round, several rounds, each result under the id of its call; a truncating adapter fails it). No path in the harness rewrites or regenerates an id (`tool_call_id: tc.id` is the only place one is written). The card's own tool example also sends `name` on the result message; the adapter does not, and the repository's template renders neither id nor name. With a system message the template adds no default one, so the model runs with the scenario's own prompt; the card advises a system prompt that describes the environment and the tools, which the panel's neutral prompts do not do. A Jinja-path template rejects an assistant turn with neither text nor calls; the adapter never echoes one.
  - **`gemma-e4b`.** System role: native. A result's tool name is found by matching its `tool_call_id` to a call's `id` in the assistant turn, and an id that matches none gives the result the name `unknown`: ids must be exact (tested), since the adapter sends no `name`. The template raises when a call's arguments are a string, not an object (vLLM hands it a mapping; a malformed argument string is the same risk as for Granite). A call the server does not parse is left in the content as `<|tool_call>call:…<tool_call|>` and ends the trial as its answer, as for `gemma`; the framework serves the `gemma4` parser. With thinking off no thought block is expected for E4B (the card: the empty block is for the larger models).
  - **`phi4mini`, vLLM's example tool template** (read on its main branch; the framework serves "vLLM's example tool template", not necessarily this version of it). Four things are for the probe: (1) a result is rendered by the `role` it carries, and the template wraps results for the role `tools`, **not `tool`** (the adapter sends `tool`), so a result is rendered as a plain `<|tool|>` turn; (2) an assistant turn is rendered as its text, **or** its calls, never both, so a turn with text and a call loses the call from the history; (3) a call is rendered from the arguments as vLLM hands them over, and the marker the model is told to emit, `functools[`, is not part of the history it is shown; (4) the stock Hugging Face template renders no `tools` at all (it reads a `tools` key of the system message), so a server running it offers no tools. The risk of any of these is a model that loses the thread after its first call, or never calls: not an adapter fault, found by the probe's second request and the shakedown.
- **What is not checked.** Nothing was called: no model, no federation. The templates are read, not run; the framework's serving flags (parsers, template overrides, version) are the owner's, recorded in each trial's serving fingerprint when the endpoint returns one.
- **No like-for-like comparison with earlier runs.** As for the earlier probes, their runs are evidence on the code at the runs' commit (design/23 pins the server for them); no pass rate is compared with an earlier record.
- **Concurrency.** Each is one config with its own space, and the load rule of the small-model probes holds: one request in flight per model on the shared key, no two runs that include the same config at once.

### PPAM's own models (2026-12-22)

For phase C (design/23, "Phase C") the coordinator added three of the models PPAM's K=8 run measured, which the HPC Burst framework's owner may serve (from about 23 December, about a day each): `glm47` (`zai-org/GLM-4.7-Flash`), `granite41` (`ibm-granite/granite-4.1-30b`, BF16 instruct) and `devstral2` (`mistralai/Devstral-2-123B-Instruct-2512`, the official FP8). Same loopback endpoint and key file as the HPC four, each in its own space (`omcp-<config>`). **They are not served yet: nothing here has been called.** Unlike every other config, their sampling is **PPAM's, not the card's**, so that a run differs from PPAM's only in the server and the federation: temperature 1.0 and no other setting, where a card says otherwise (Devstral's 0.15) PPAM's stays. The settings, their sources and the two caps that PPAM's code and settings leave open (`glm47`'s `max_tokens`, which is not PPAM's 32768, and `devstral2`'s, which PPAM's run did not record) are in design/23, "The three configs", and as comments on each config in `k2val.toml.example`. They add no family to the panel (GLM, IBM Granite and Mistral are in it already), and are not probes: their runs are PPAM's 18 scenarios, in two arms, and nothing else. `devstral2` was dropped on 2026-12-22, to save GPUs.

### The newest models (2026-12-22)

For round 3 (design/23, "Round 3") the coordinator added `sonnet56` (`claude-sonnet-5-6` on the subscription, set as `sonnet-default`) and `qwen38` (`Qwen/Qwen3.8-27B` on LLM Lab, the card's thinking-mode sampling), each in its own space (`omcp-claude-sonnet56`, `omcp-qwen38`). The settings and their sources are comments on each config in `k2val.toml.example`. They add no family to the panel (Anthropic and Qwen are in it already). The coordinator reports that a tool-call probe had passed for both when they were added.

### LFM3 (2026-12-24)

The coordinator added `lfm3` (`LiquidAI/LFM3-1.7B`), served by the HPC team, in its own space (`omcp-lfm3`); design/23, "Phase C", has the settings and their sources. Its maker, Liquid AI, is new to the panel; whether it counts as a family toward the two-family bar is the operator's to say. Nothing has been called from here.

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

## A degraded federation (a deployment fault, L2; 2026-12-22)

**The defect.** The validation federation runs in Docker on a shared host. A guard stops its containers when the host's five-minute load passes 20, and a watcher starts them again below 15. After a provider restarts, Onedata's `qos_traverse` slot counter is pinned at its limit until it is reset, and every new QoS requirement stays `pending` (Onedata finding 28). The harness's health gate asked only whether the services answered. A trial during an outage failed as infrastructure, and a trial in the minutes after a restart gave a valid-looking record of a broken QoS pool, to be reclassified by hand from the project's logs (design/29, "Results").

**The gate** (`benchmark/k2val/gate.py`) is asked before each trial's fixture is built, and again after it, before the agent starts. The plain gate is as before: every service answers, polled every 60 s for at most `[run] federation_wait_s` (design/08, "Resuming a run"). Two options ask more. Both are off by default.

| Option | Make and queue variable | The federation is also unusable while |
|---|---|---|
| `--max-load5 <load>` | `K2VAL_MAX_LOAD5=<load>` | the host's five-minute load is above `<load>` |
| `--federation-gate` | `K2VAL_FEDERATION_GATE=1` | a provider's container is not running, or a provider's `qos_traverse` counter is at its limit with nothing ongoing, or cannot be read |

With either option the gate polls every 15 s and waits at most `[run] gate_wait_s` (default 1800, 30 minutes), which then replaces `federation_wait_s` for every reason, an unreachable service included. When the wait runs out the trial is a `RESET_FAIL` whose error begins `federation unreachable for N s` or `federation not usable for N s`; the model is not called. One outage is still one wait for every config of a run, so an outage longer than the maximum ends every remaining trial of the pass as `RESET_FAIL` within seconds, because the clock is the outage's and not the trial's: raise `gate_wait_s` for a run that should sit through a longer one, or resume it. The load limit shares the same bound.

`--federation-gate` is for the validation federation alone, whose containers it reads through Docker: it is refused at the start unless the config's providers have the layout's names, on the loopback at its ports. The counter probe is batch 7's (design/27): two `docker exec` per provider, so it is made at most once a minute per process, unless a container's start time changed since the last one. A value of `K2VAL_FEDERATION_GATE` other than `1`, `0` or empty is refused, never read as off.

**A restart during a trial** (with `--federation-gate`). Each provider container's `StartedAt` is read when the trial passes the gate and again when its record is written. If one changed, or a container was not running, or cannot be read at the end, the trial is flagged `federation_restarted` and is never a score, whatever the answer says. A scored, capped or budget-stopped trial becomes a `RESET_FAIL`, and its verdicts and `oracle_context` are removed, so that no rescore or report reads one back; the calls, the answer and the snapshots are kept. A trial that had an infrastructure outcome already keeps it. A restart seen after the fixture, before the agent, ends the trial without calling the model. A resume runs every such trial again.

**The record.** Each trial's `federation_gate` holds the waits (seconds, reason, before the fixture or the agent), the counters read, each provider's start time at the trial's start and end, and why it was flagged. A record from before has none.

**Provenance when a run is killed.** `run.json` was written only when a pass ended, so a killed run left records with no provenance. It is now written when the pass starts, with `finished_at` null, and completed at its end; each entry of `passes` keeps its own `finished_at`. A pass that never finished keeps null, `make k2val-phaseb-check` names it, and its trials are placed by its start time and server like any other's.

**In a queue run.** Set the variables on the queue's target or in its environment, for example `make k2val-phaseb-queue PHASEB_ROUND=<N> PHASEB_COMMIT=<sha> K2VAL_FEDERATION_GATE=1 K2VAL_MAX_LOAD5=18`. Both queues pass them to every run.

**What it does not see.** An `op_worker` restarted inside a running container leaves `StartedAt` as it was. A counter that is pinned without a restart is seen only at the next probe before a trial, up to a minute later, and never during a trial. The Onezone's start time is not read.

## A flag-gated tool in process (a harness fault, L1; 2026-12-19)

**The defect.** PPAM's A3 set offers `get_file_id`, which this code registers only under the preview flag (`ONEDATA_MCP_EXPERIMENTAL`; `tool_maturity.FLAG_GATED`). The checkout path serves such a set with the flag on and the instructions reset to main's base text (`serve_checkout.py --preview`, chosen by `server_under_test.needs_preview`), and A3's recorded surface (`13fcf309`…) was hashed that way. The in-process server did neither. `app.build_app` registered the modules without the flag, so the runner's check of the offered tools refused every A3 trial before the model was called, as HARNESS_ERROR "offered tools: the app does not offer ['get_file_id']". The Claude and CLI legs' server (`mcp_http`) would have refused A3 at its start for the same reason: it served main with the flag off, since its process is given no `ONEDATA_*` variable. Its trials never got that far.

**What it hit.** Of the panel's sets and PPAM's (every recorded surface, every scenario's offered set), only A3 holds a flag-gated tool. The defect hit PP-A3 in every in-process run, which means phase B round 1's `ppam-b1-<config>` runs. Read on 2026-12-19, the 13 runs (nanbeige's still writing) hold 103 such records: 8 each, and 7 for deepseek41, whose eighth A3 trial failed its fixture first (RESET_FAIL). No scored record is affected, since the refusal comes before the model call. The validation runs (`rd4-k8`, `transfers-k8`, `smoke-batch2-1`) offer no flag-gated tool. Phase A served each of its servers through the checkout path (`--server-checkout`, with the flag for A3) and was not affected.

**The fix.** `onedata_mcp/` is unchanged.

- **The API legs.** `build_app` registers the flag-gated tools: the modules main gives the flag to (files, harvesters, spaces) are registered with `experimental=True`. It takes main's base instructions, read from main's source rather than imported. Each scenario is offered its own set (`RecordingApp`), so a tool outside the set is never seen. The flag adds tools and changes no other tool's surface.
- **The Claude and CLI legs.** `mcp_http` sets the flag exactly when the set needs it, and otherwise drops any flag left in its environment. It then resets the instructions to the base text, as the shim does (`load_served_server`). Its info file records `preview`, `preview_reset` and `instructions_sha`, as the shim's does.
- **The tests.** For every recorded set, a test checks that the in-process listing equals the shim's offline listing of the same checkout and that both hash to the recorded surface. Another serves A3 through `mcp_http` end to end.

**The resume.** A3's records are HARNESS_ERROR, so `--resume` runs them again. Round 1 is pinned to `ff5ce54`, whose `onedata_mcp/` is tree `8406bc3c`. The round's runs resume from `c75dde2`, this change cherry-picked onto `ff5ce54` (branch `fix/k2val-in-process-preview-tools-r1`), a harness commit on that tree. It must stay reachable: every resumed pass records it, and the record check asks git about it. On master the change sits on batch 4's `onedata_mcp/` (tree `b6bc5b66`), so a checkout of master cannot resume round 1.

- **The queue.** It accepts a `HEAD` other than the pinned commit only when it is a harness-only change: it descends from the pinned commit, and `onedata_mcp/`, `pyproject.toml`, `uv.lock` and `.python-version` are unchanged (`run.SERVER_PATHS`). The pin file is not rewritten.
- **The run.** Each run is given the pinned commit (`run --harness-base`). It refuses to start unless its harness is clean and at that commit or at such a change, and it records the comparison in its pass of `run.json` (`harness_change`).
- **The check.** `phaseb check --base` accepts a pass at another commit only when the pass records the change and git confirms it.
- **The report.** It notes a recorded harness-only change between passes instead of flagging them as mixed.

A resume also runs every other trial without a valid record again, as it always has.

## Text and a call in one message (a serving fault; 2026-12-26)

**The defect.** Gemma 4's official chat template (published 2026-07-09, on the model's page) renders an assistant message that holds text and a tool call as call, tool response, text, `<turn|>`, and opens no new model turn. The model finds its own turn closed and ends with one token, so the trial has an empty answer. In the stored trials of Gemma 4 E4B this followed 18 of 81 such messages. When 18 of these conversations were sent again, 18 of 54 replies were empty. With the text left out it was 0 of 54, but the model then loses its plan and in some conversations stops early.

**The option.** `split_text_and_calls = true` in an `openai_compat` config sends such a message as two: the text, with its reasoning, then the calls with no content. The template renders these as text, call, response and leaves the turn open. It mends the serving, not the model: no word is added or lost, and no text of the server changes. It is off by default, since a template that keeps the order needs nothing.

**The record.** The messages stay as the model gave them. Each trial and `run.json` say whether the option was on, the report names the configs that had it, and a resume with the other setting is refused. A record without the field ran without the option.

## The tool snapshot of a server under test (a harness record fault; 2026-12-18)

**The defect.** `tools_snapshot.json`, the run's one record of the tool definitions, was listed from the harness's own in-process server, also when the run served a checkout (`--server-checkout`, design/21). Once master's tools differ from a pinned checkout's, the snapshot of every such run describes the wrong server, and a resume warns that the definitions "differ" from the first snapshot though nothing the models saw changed. No trial record is affected: each carries `offered_surface_sha`, the hash of the listing its model was served, checked before the model is called against the surface recorded for that server.

**The fix.** With a server under test the snapshot is that checkout's own listing (`server_under_test.offline_rows`, which runs the shim with the checkout's Python and starts no server; the recorded surfaces were computed the same way). It records its `source`: the server's commit, or the harness's commit for an in-process run. A resume that finds only snapshots of the other kind, such as a run's first pass written before this change, says where they came from instead of calling it a difference, and writes the server's snapshot beside them (`tools_snapshot.corrected-<stamp>.json`). A checkout that cannot list the panel's tools (the PPAM snapshot has no readiness tools) gets a snapshot with the reason and no tools, and a warning. design/21's note on the snapshot of a resume describes the behaviour before this fix.

## Test environment

Validation runs use a two-provider Onedata 25.0 federation run locally with Docker Compose, owned by this project and reset between runs. It is never a shared or production deployment. Live tests refuse any host that is not local.

The federation is declared in [`benchmark/valfed/layout.toml`](../benchmark/valfed/layout.toml) and driven by [`benchmark/valfed/valfed.py`](../benchmark/valfed/valfed.py). The driver fetches the Compose federation tool of papers-experiments-core at a pinned commit, which brings the federation up, resets it and takes it down.

- **Layout.** One Onezone and two Oneproviders, published on `127.0.0.1` only. Every space is written through `nordic-marine-dc` (the *owner* role) and mirrored by `vistula-dc` (the *local* role, the agent's site). There is one space per panel config, plus `omcp-live` for the live tests and `omcp-smoke` for no-model checks. A new config's space is added to the running federation in place by `make valfed-up` ([`benchmark/valfed/README.md`](../benchmark/valfed/README.md), "Adding a space").
- **Provider names (#42, 2026-12-16).** Until this change the providers were named after their roles, `local` and `owner`. In SR1n, models took the site the brief names, which no provider has, for another name of one of them (design/12, "Results"). The providers are now named like sites, as design/08's briefs assume. The harness still works in the two roles; `valfed.py` reads which provider plays which from the layout. The names take effect when the federation is rebuilt, by the procedure in [`benchmark/valfed/README.md`](../benchmark/valfed/README.md) ("Rebuilding the federation"). Runs before and after the rebuild are **not compared** on the scenarios whose outcome depends on how a name reads: SR1n; the counts of a name passed where an id is due (ST1's `providerId=`, SR1's and SR1i's target); and ST6 and ST7, whose right answers are the names. Stored runs keep their names in their artefacts, so offline rescores are unchanged. The evidence store and the first panel runs' artefacts were re-read at master `e4e57df` and with this change, back to back: 4073 stored trial records (3868 of the validation federation, read with `local` and `owner`; 205 of the first panel runs, with `vistula-dc`), and every reading and every rescored outcome (2518 records could be rescored) is the same. The readers are not symmetric in every case: SR1n's exempts a finished copy at the owner only under its site name (`test/unit/k2val/test_site_names.py`).
- **Commands.** `make valfed-up`, `valfed-reset` (empties every space) and `valfed-down` manage it. `valfed-status` shows the containers, their caps, peak memory and the host's load, and each provider's QoS traverse slot counter (design/27).
- **Restarts between long runs (2026-12-21, design/27).** The providers' memory grows with uptime (one op_worker was killed by its container's memory limit), so restart them gracefully between long runs, never during one: `make valfed-restart` restarts the two providers one at a time, waits for each to report healthy, and then resets a provider's `qos_traverse` slot counter when it is at its limit with nothing ongoing. On 2026-12-21 that counter was pinned on both providers and every new QoS requirement stayed `pending` with no transfer (Onedata finding 28). `valfed-check` stops before its fixtures when a counter is pinned. The command is refused while `$VALFED_HOME/HOLD` exists and never creates it ([`benchmark/valfed/README.md`](../benchmark/valfed/README.md), "Restarting the providers between long runs").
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
