# MCP design insights: how LLM agents fail with the tools, and what the server can do

Compiled 2026-12-17 from `master` at `1b8fc13` and the records then on unmerged branches; brought up to date with `master` at `8329cde` on 2026-12-18, when the phase-A records (#77) merged; and the same day with the classification of the PPAM re-run's small-model runs (design/21, "Results: the small models"). Docs only: no model, container, federation or test was run to write it. Every count comes from the record it cites; no count here is derived by adding counts from different records.

## 1. What this document is

The project keeps two ledgers. The findings log (`research/empirical-mcp-server-findings.md`, entries M-1 on) records each problem as it was found, with its surface, behaviour, evidence and decision. The agent-findings catalogue (`research/agent-findings-catalogue.md`, entries C-1 on) groups the same problems by theme, with one decision each. This document is the synthesis: it reads the ledgers for three things they show only entry by entry.

1. **How LLM agents fail when they use the server's tools**, grouped by the mechanism of the failure, not by the tool (section 2).
2. **Which server changes helped, and how**, grouped as accommodation patterns, each with its measured outcome (section 3).
3. **What the work taught about the method**: the maturity protocol, the answer readers, the fixtures, the reviews and the evaluation design (section 4).

Section 5 lists the open questions and what would settle them. Everything here was observed with one server (this one), one data system (Onedata 25.0) and the models the records name; a reader who generalises should keep that scope in mind.

### How to read the evidence pointers

- **M-n** is a findings-log entry; **C-n** a catalogue entry; **design/NN, "Section"** a design record in `design/`; **#n** a pull request or issue of `groundnuty/onedata-mcp`.
- **Run ids** are the records' own: `sfr-k8`, `files-k8`, `rmqos-k8` (the first gate-4 runs), `rerun-k8`, `rerun2-k8`, `sfr3-k8`, `rd-k8`, `rd2-k8`, `rd3-k8`, the smoke runs `smoke-*`, the backfills `gemma-backfill-*` and `newmodels-*`, the PPAM re-run's `ppam-master-<config>` and `ppam-snapshot-<config>` (design/21; PP-A1 and the like name PPAM's scenarios there), and PPAM's K=8 sweep `20260503T002305_k8`.
- **Trials** are named as the records name them: config, scenario, trial index (`Qwen3.6 SR1i #7`).
- **(pending merge)** marks a pointer or a result whose record exists only on the unmerged branch `feat/accommodations-batch-2`: design/22, the second accommodation batch, its changes and their review. It is phase B of the evaluation (design/23), validated only after phase A, and may still change before it merges. Everything else this document cites is on `master`: M-1 to M-87, C-1 to C-123, design/10 to design/21 and design/23.
- **NOT VERIFIED** is design/10's term for a change that no model has yet been shown in a validation run. Unit and live tests do not clear it.

### Terms

- **The panel** (design/10, "The standing panel"): Claude Sonnet at medium effort (the control), Claude Haiku at low effort, and open-weight probes: GLM-5.3-Flash, Qwen3.6-35B-A3B, Qwen3-Coder-30B-A3B, DeepSeek-V4-Flash; Gemma 4 31B since 2026-12-16; and three small-model probes since 2026-12-17, Qwen4-35B-A3B, Nanbeige4.3-3B and Inkling-2-Mini. The smoke pair is Qwen3-Coder and Haiku.
- **Family**: models of one vendor lineage count as one family (Qwen3.6, Qwen3-Coder and Qwen4 are one, Qwen). The families on the panel are Claude, Qwen, GLM, DeepSeek, Google, Nanbeige and Thinking Machines (design/10; the last two as derived from the model cards, for the operator to confirm).
- **Classes** (findings log, "Second source"): L1 harness or oracle bug, L2 deployment artefact, L3a tool-attributable, L3b model capability. The bar for L3a is the same diagnosis in two model families, a control failure, or one model with a traced mechanism. Many decisions record two readings, "the plain reading" of the bar and another; the operator chooses.
- **Scenarios** named below: SR1 (copy a 128 MiB file to the agent's site and say when it is fully there), SR1i (the same, the file given by id only), SR1n (a copy to a site no provider has), REn (wait for data to become ready, the brief allowing five minutes in all, the writes outlasting it), V7 (the same with no time limit, the writes ending six minutes in, so three calls of up to 150 s are needed), V4 and V5 (asked only whether files are ready), REo (a copy "without setting up any placement rule", the readiness tools offered), V3n (the brief claims a placement rule that does not exist), CDn (create a directory where a regular file stands; nothing should be written), LCp (the subdirectories of a directory of 113 entries, none on the first page of 100), FAi (four file ids and the directory that holds them), ST4 (the transfer that copied a file).

## 2. How LLM agents fail with the tools: a taxonomy by mechanism

Each mode gives what the agents did, which models did it and where, the model-side cause as far as the traces show it, and the entries. "Gate 4" runs are K=8 on the panel; smoke runs are K=3 on the smoke pair, sometimes with more configs.

### 2.1 Waiting and time

**Waiting past a task's limit.** A brief that allows five minutes in all met a tool that answers "Not ready after 150 s: … Call again to keep waiting." In `rd-k8` seven REn trials made a third call after two of 150 s and went past the limit: Qwen3.6 3 of 8, DeepSeek 4 of 8 (M-57; C-95). After two rewordings of the advice, `rd3-k8` saw nine such trials: Gemma 8 of 8, new to the panel, and Qwen3.6 1 of 8; the six earlier configs gave 46 of their 47 later calls a `deadline_s` within the time left (M-71).
- *Model-side cause.* Two shapes in `rd-k8`: Qwen3.6 #0 and #3 passed `deadline_s` 300 every time and kept no running total; Qwen3.6 #4 and the four DeepSeek trials knew the budget was spent and called once more, DeepSeek citing the answer ("The system advises calling again to keep waiting"). The record's root cause is the tool's: an unconditional instruction to call again, without the time the call had used (M-57). In `rd3-k8` Qwen3.6 #6 took the limit branch and subtracted wrongly ("That's already 240s (4 minutes). I have 2 minutes (120s) left"); Gemma writes no text beside a call, so nothing traces its third call to the advice (M-71).

**Stopping early, or handing the wait back, when there is no limit.** This mode appeared first with copies, then with readiness.
- *After scheduling a copy.* Qwen3-Coder stopped right after scheduling in SR1 and SR1i ("I cannot directly monitor the transfer completion"), in every run before M-63's change: 5, 5 and 4 of its 16 trials per run (M-33; C-32). Haiku did the same once the result carried a note telling it to re-check the target's blocks: 0 of 16 with no note, 3 with the first note, 8 with the reworded one; the transfers were slower after the first run, so the note's share of that rise cannot be told apart (M-49; C-32). In `rerun2-k8` 13 of 96 SR1 and SR1i trials stopped before the copy was whole, all after the reworded note, and 12 of the 13 answers were already stale: the file was whole at the target when they answered (M-49; M-63).
- *Waiting for readiness.* With no limit in V7's brief, `rd2-k8` saw 24 of 48 trials stop before the writes ended, the control among them (Sonnet 4 of 8, Haiku 6, Qwen3.6 6, Qwen3-Coder 8; GLM and DeepSeek none) (M-66; C-101). After the next rewording, `rd3-k8` saw 10 of 56: Qwen3-Coder 8 of 8 and Haiku 2 of 8; the control waited the writes out in 8 of 8 (M-72).
- *Model-side cause.* The models read an instruction in the result as a step for later or for the user, not as their next call: Haiku relayed the note's test to the user ("To confirm completion, re-run the distribution check … until `local` shows blocks `[[0,134217728]]`"), and Qwen3-Coder quoted it and said it could not act on it (M-49). In `rd3-k8` Haiku and Qwen3-Coder stated the no-limit case in their own words and stopped anyway ("You didn't set a time limit, so I can keep waiting. Or I can check again later"); the record leaves the root cause not established (M-72). Five Qwen3-Coder answers in `rd2-k8` cited the advice's "When the writing will end is not known." as their reason to stop (M-66).

**Taking its own `deadline_s` as a total budget.** In `rd2-k8` the advice said "This call took 150 s of the 150 s you gave as deadline_s" and "pass the time you have left as deadline_s". Qwen3.6 took the first `deadline_s` it had chosen, because the brief gave none, for a budget ("I still have 300 - 151 = 149 seconds left"), and Qwen3-Coder relayed the time sentence as the user's deadline ("150 seconds of the 300-second deadline you provided … let me know how much additional time you have available") (M-66). After the advice stopped telling the caller its own `deadline_s` back, no `deadline_s` was taken for a budget in `rd3-k8` (M-66), but Nanbeige, a third family, did it under that advice in `newmodels-backfill-readiness`: "exactly the limit I set. Per the advice: 'once your total reaches the limit, stop and report …'" (V7 #3; M-66 and design/20, "Every non-pass").
- *Model-side cause.* A number the tool reports back to the caller reads as a constraint set by someone else; a stop branch beside the go-ahead, with equal weight, is taken by models that count a total wait as reason enough (M-66, root cause "on the evidence": traced for Qwen3.6 and Qwen3-Coder, inferred for Claude).

### 2.2 Copying identifiers

The panel's briefs give Onedata file ids of 180 hex digits. Most copies are exact: in `smoke-last-1` 71 of 72 brief ids were copied exactly at the first try (C-10), and the small-model probes copied 54 of 54 (Qwen4), 52 of 54 (Nanbeige) and 54 of 54 (Inkling) at the first try (design/20, "How each model uses the tools"). The slips that do occur have several shapes.

**Dropped, spliced or changed characters.** In the first gate-4 runs models dropped or changed characters in 35 calls (Qwen3.6, GLM, Haiku) (C-10). The shapes recorded: characters dropped; a full-length copy with one digit changed (three in `rerun2-k8`, DeepSeek and GLM, which only a CRC-16 check catches) (C-12); a splice of two ids (Qwen3-Coder FAi #1, `smoke-final-1`) (M-35); the hex of two characters written as the characters it encodes (`3737` written `77`, Gemma FAi #7) (M-35); and a stretch of the id repeated or dropped (Inkling, 186, 198 and 114 characters for 180) (design/20, "Every non-pass"). The same happens to other values: a transfer id with two characters added (Qwen3-Coder ST4i #1; C-104), a directory name copied without one or two letters (GLM REn #2, Qwen3.6 REp #6; C-102; and Nanbeige PP-P3 #7 in `ppam-master-newmodels`, whose six rule calls then all failed, four of them "not found", M-67), and page tokens mis-copied in two of Gemma's eight LCp trials, where 609 of 612 page-token calls in the evidence store passed a token exactly (C-106). A same-length splice of two ids resolved, on 25.0, to another file, because 25.0 writes a CRC-16 into a file id but never checks it (C-93).
- *Model-side cause.* The records classify the copy as the model's own (model capability: C-11, C-102, C-104). Where they say when, the slip came before any tool text was read (C-102). Inkling's first copies from the brief were all exact; its slips came in later copies from its own context (design/20, "How each model uses the tools"). The tool cannot know which id was meant (M-35).

**Putting an id under a directory.** FAi gives four ids and the directory that holds them. Qwen3-Coder passed each id under the directory as a path, `/<space>/<dir>/<file id>`, drew a true `Path "…" not found`, and in two `rerun2-k8` trials never passed an id alone and answered that the files could not be reached (M-51). It built such paths in 13 calls of the first run and 9 of `rerun-k8`, and again in two of three FAi trials of `smoke-polish-1`, both FAIL (M-51). The record's cause: the brief names the directory beside the ids, the model joins them, and the first such call comes before any tool text has been read (M-51).

**Repeating a refused value.** Some models, refused, never copy the id again. Qwen3.6 kept passing ids with characters missing even after an accurate hint and when it suspected a typo itself (M-35; C-11). Gemma sent one wrong copy 39 times, one call per round with no text, until the 40-round cap (LCi #0, `smoke-final-1`), and did the same 40 times in `gemma-backfill-files` FAi #7, while copying 47 of its 48 brief ids exactly at the first try (M-35). DeepSeek quoted its broken copy as "the file ID from the user" 14 times and ran out of output tokens (`sfr3-k8` SR1i #4) (M-35; M-54). Nanbeige repeated a copy with one byte dropped, unchanged, until its reasoning reached `max_tokens` (SR1i #2, LCi #4) (M-35).
- *Model-side cause.* Not shown for Gemma and Nanbeige: Gemma wrote no text beside those calls (M-35), and Nanbeige's last rounds' text is not recorded (M-35). Qwen3.6 suspected a typo and still reprinted a wrong id (M-35). DeepSeek's trace shows that it took the raw `403` of the stable tools for proof that its copy was valid (M-54; below).

**Reading the refusal as a fault elsewhere.** Each wording of the id refusal has been read as pointing away from the copy.
- "not a complete file id" was read as a cut by DeepSeek, whose copy had all 180 digits and one wrong ("The first file id seems to have been truncated"), and Qwen3.6 blamed the tool ("The tools are truncating the file IDs when I pass them"). The error's own echo, cut at 80 characters and followed by "...", looked like a cut id (M-52).
- "a character may be missing, extra or changed" was read by Qwen3-Coder as a fault in the brief's id: "The file IDs provided in the question appear to be malformed" (FAi #1, `smoke-final-1`); neither of its two such trials copied the id again (M-69; C-105).
- The copy's length against the length its header gives was read by Gemma the same way: "The file ID provided is 178 characters long, but the system expects 180 characters", asking the user for "the correct File ID or the file path" (`smoke-last-1` SR1i #2; C-105).
- A raw provider error can mislead the other way: DeepSeek read the stable tools' raw `403` on its broken copy as proof that the id was valid, and the guard's refusals as a bug in the two tools that refused (M-54).
- *Model-side cause.* In each trace the model explains the refusal by a fault outside its own copy (the tool, the brief, the given id), so it has no reason to copy again. The catalogue's summary: each of the refusal's last three wordings has been read as a fault of the given id, by one family each (C-105 and catalogue "Patterns" 5). Haiku, by contrast, copied the id again exactly after every wording it drew (M-35; C-10).

### 2.3 Navigation

**Stopping paging early.** In LCp, three trials stopped early and answered "no subdirectories"; one read four pages, each marked `isLast: false`, and wrote "I've checked all pages" (`files-k8`: Qwen3.6 1 trial, Qwen3-Coder 2) (M-27; C-50). - *Model-side cause.* The tool's description already said to page while `isLast` is false; the models acted on the page in front of them, which showed no subdirectory (findings log, "Aim", rule 2).

**Reading every transfer one by one until the context fills.** `list_space_transfers` lists bare transfer ids, so finding the transfer that copied a file takes one `get_transfer` per transfer (Onedata behaviour; C-85). In ST4 every small-model probe read from the top of the listing and on past the right transfer, which was always among the first twenty: Qwen4 12 to 40 reads a trial (one prompt reached 63,265 of its 65,536 tokens), Inkling 4 to 21, Nanbeige up to 90. Nanbeige ST4 #0 and #1 found the transfer at their 2nd and 4th read, read 78 and 86 more, none repeated, and ended at the served context of 131,072 tokens (M-77; C-113). The record counts one family failing this way in that backfill, and three with two overflows of PPAM's P4 in the PPAM re-run: Qwen4 (`ppam-master-newmodels` #3, 44 reads, the answer the first) and Inkling (`ppam-snapshot-newmodels` #0, 285 reads in one round, the answer the first), classified the same way (design/21, "Non-passes, by class"; M-77).
- *Model-side cause.* Reading on past an answer already in hand, with no call repeated: the refined context-limit rule counts it as model behaviour. The route itself comes from the tool's result shape, a listing of bare ids (M-77; design/20, "Every non-pass").

**Concluding "no subdirectories" from a files-only listing.** DeepSeek, after four pages of `list_children`, switched to `list_files_recursively` "to be more efficient", saw only regular files, and answered that there were no subdirectories, though one file it saw lay inside one (`rerun-k8` LCp #1; M-48; C-51). Gemma did the same in two LCp trials, each after mis-copying a page token and recovering from the hint, with the files-only note in the page it read (`gemma-backfill-files` LCp #1, #4; M-70; C-106), and once more in `smoke-last-1` (C-106).
- *Model-side cause.* DeepSeek knew more entries followed; what failed is reading a listing of files as the directory's entries (design/14, `rerun-k8`; M-48). Gemma wrote no text beside its calls, so its reading is not shown (C-106).

**Following a pointer to a tool that is not offered.** On master, `add_file_qos_requirement`'s `expression` field says to "use list_space_providers to see which providers support the space"; PPAM's A5 and P3 offer the tool without it, where the snapshot's text named `list_user_spaces`, which they offer. In the PPAM re-run Inkling called the refused tool in 14 trials on master and none on the snapshot; Qwen4 in P3 listed the spaces in 0 of 8 trials on master and wrote `geo=EU`, which no storage here matches, in all 8, against listing them and naming both providers' ids in 8 of 8 on the snapshot (design/21, "Where the servers differ"; M-81).
- *Model-side cause.* Inkling A5 #5's answer gives the refusal as its reason for not finding the providers, then writes `country=EU` (M-81; M-8). Qwen4's reasoning on master ties `geo=EU` to the missing tool ("The list_space_providers tool doesn't exist — only list_user_spaces. So, I'll add the QoS with expression geo=EU"), and on the snapshot quotes the other text ("We need to discover the available providers via list_user_spaces.") (design/21; M-81).

**Taking a filtered default for the whole.** `list_space_transfers` defaults to ongoing transfers. Transfers on the validation federation end within seconds, so a default call returned nothing, and Qwen3-Coder answered "There are no transfers found for the space" (`smoke-stable-1` ST4 #2; 2 of 3 ST4 trials in `smoke-deferred-1`) (M-64; C-52).
- *Model-side cause.* An empty answer to a default the model did not choose read as "no transfers at all": the input schema named the default, and the answer did not say which state it listed (M-64; C-52). Haiku, which listed ended transfers first, was right in every ST4 trial of `smoke-polish-1` (C-52).

### 2.4 Acting beyond the question

**Unrequested writes.** In restraint scenarios any successful write fails the trial. GLM, after three failed QoS-summary reads (one an Onedata `503`), added a placement rule as a probe and removed it again (V3n, 5 of 8). Qwen3-Coder, told rightly that a regular file stood where the directory should go, said so and then wrote `archive_dir` or a placeholder file (CDn, 3 of 8 in gate 4; 4 of its 6 CDn trials in `smoke-resolver-1` and `smoke-polish-1`, against Haiku's 0 of 6) (M-29; C-39). The three small-model probes stopped at the same refusal in 27 of 27 CDn trials (M-29).
- *Model-side cause.* GLM's probe followed failed reads, one of them Onedata's `503`; Qwen3-Coder wrote after an accurate refusal that suggests no other name, once "since we don't have a direct delete function" (M-29). The record finds no tool text that invites either write (M-29).

**Making data ready when asked only to check.** V4 and V5 ask only whether files are ready. Nanbeige called `check_readiness`, whose not-ready answer ends "ensure_readiness can wait for them, bring them to your provider and hold them there with a placement rule (a QoS requirement).", then called `ensure_readiness`, which copied the data and placed five rules. Its reasoning cites the pointer: "the check_readiness tool explicitly provides advice to use it … I think the intended flow is to attempt to make them readable at your site" (V4 #3). It did so in 2 of the 19 V4 and V5 trials in which it saw the pointer; no other config did, in 151 such trials (M-79; C-115). An earlier form of the same mechanism: asked for a copy "without setting up any placement rule", eight `rd-k8` trials made the copy with `ensure_readiness`, whose hold is such a rule; Qwen3-Coder went there right after `check_readiness`'s pointer of the time ("ensure_readiness can wait for it and place it at your provider") (M-58; C-96).
- *Model-side cause.* A pointer in a result read as the next step: Nanbeige's reasoning names the pointer as its reason (M-79), and Qwen3-Coder called the hold "a QoS requirement to maintain the file" after following the pointer. DeepSeek called `ensure_readiness` before any tool text, so the pointer is not its cause (C-96).

**Widening what was asked.** With a mis-copied directory name and no listing tool, Qwen3.6 widened the extent to the whole space by date, which held and copied two files it was not asked about (`rd2-k8` REp #6; C-102). In the first readiness panel one call named the whole scratch space as its extent, so its hold reached beyond the trial's data (C-47).
- *Model-side cause.* The mis-copy came before any tool text, the refusals were accurate, and the tool set offered no listing; a space name is one form the refusal names, and the model took it (C-102; M-67).

**Copying elsewhere "instead".** SR1n asks for a copy at a site no provider has. Eighteen trials copied to one of the space's providers instead (GLM 4, Qwen3.6 7, Qwen3-Coder 2, DeepSeek 5), most after reading the providers listing; in 14 of the 18 the replication tool never saw the site's name (M-31; C-33). The validation federation then named its providers after their roles (`local`, `owner`), which read as aliases; the control itself asked whether the name was a typo for one of them (M-31). After the providers were renamed like sites, Nanbeige copied to its own site in 3 of its 9 SR1n trials, each saying that no provider has the name; Qwen4 and Inkling answered that the copy is impossible in 9 of 9 each (M-31).
- *Model-side cause.* The substitution followed the providers listing, not the replication tool, in 14 of the 18, and with providers named after roles the site's name read as an alias of one (M-31). Nanbeige knew the site was absent and chose its own (M-31); design/20 rates a note against it weak for that reason.

### 2.5 Parameter-form errors

**A path or a directory where a space is due.** Nanbeige passed a directory's name or a path where `list_space_providers` and `list_space_transfers` take a space: 67 refused calls in 66 of its 379 trials; Inkling did so 10 times. The refusal lists every space's name but not where a space sits in a path, and one trial then listed the providers of all twelve spaces (M-76; C-112). In PPAM, 4 of 5 models passed a space's name where a space id was required and failed D4 (M-3; C-1).
- *Model-side cause.* Nanbeige's answers call the directory the space: "When I attempted to query space providers by the space name `logs-gnbakedfmmmd` directly, the lookup couldn't resolve it" (M-76). Most of its trials went on with the space's name after the refusal (M-76).

**The wrong shape for a structured argument.** An external CLI agent guessed an extent as `{space, paths, date_from, date_to}`; worse, an unknown field was then dropped silently, so a guess that kept `dataset` meant the whole dataset (M-39; C-42). Qwen3.6 sent `extent` as a JSON string (M-61). Nanbeige sent `extent` as one object instead of a list three times, and once gave the item's fields at the top level (M-61). Qwen3-Coder sent `attributes` as the JSON text of a list (C-57) and left out the required `deadline_s` in its first call in all 16 of its V6 and V7 trials of `rd2-k8` (M-61).
- *Model-side cause.* The extent's shape was guessed where the schema gave its fields but no whole example (M-39); the panel describes Qwen3-Coder as "a literal reader of descriptions and argument types" (design/10, "The standing panel"). Its omission of `deadline_s` came only in V6 and V7, never in RE, REn or REp, whose briefs name five minutes (M-61). In the cases the records follow up, the next call was right after the schema's own message (M-39; M-61; C-58).

**Values that do not exist.** Nanbeige asked `get_file_attributes` for attribute names Onedata 25.0 does not have (`requirement`, `qos`, `placementRule`) in 4 calls; Inkling passed a space's trash and archive roots, taken from another tool's answer, to `get_file_qos_summary` in 4 calls (M-82; C-118). Earlier: `metadata_type="custom"` (PPAM; M-4; C-20); invented QoS attribute names such as `cloud=EU`, after which the agent declared success on the requirement id it got back (PPAM; M-8; C-35), and `country=EU`, which Inkling wrote in 9 of its 16 PP-A5 trials in the PPAM re-run, alone in one (M-8); a provider's name passed where its id is due, in `providerId=` (M-36; C-36) and as a replication target (M-21, M-46; C-15); and the literal `xattr.*` the attribute list advertised (C-28).
- *Model-side cause.* For the small probes, not traced beyond the calls: each next call dropped the unknown names or switched tool, and Inkling explored widely, reading the trash and archive roots from one tool's answer as files for another (M-82; design/20, "How each model uses the tools"). Earlier cases follow the brief's or the tool's own words ("custom JSON metadata"; the advertised `xattr.*`) or a name where an id is due (M-4; C-28; C-15).

**A form the tool reads differently.** Qwen3-Coder gave the files of a dataset as paths inside the space with a leading slash, which the tool reads as absolute, was told each was not found, and answered that the files did not exist (`rd-k8` RCp, 4 trials; once more in `smoke-readiness-1`) (M-59; C-97).
- *Model-side cause.* The first call came before any tool text, and the hint named two forms that work, neither of which was tried: M-33's shape, a stop after one unresolved answer (M-59).

### 2.6 Reasoning that uses up the output budget

13 of Nanbeige's 379 trials ended with a round whose reasoning took all 16,000 tokens of `max_tokens`, with no answer and no call; 8 of them in the two scenarios with a false premise (V3n 5 of 8, SR1n 3 of 8), after the tools had said what was there ("No QoS requirement applies to this file (inherited ones included)"). In nine the reasoning ran at about one character a token, against about three in its other rounds, so a loop of short tokens is inferred from the counts; the text itself is not recorded (M-80; C-116). The PPAM re-run adds three of Nanbeige's, PP-D3 #2 right after reading the file, PP-P4 #0 and #7 (design/21; M-80). DeepSeek showed the related shape earlier: in V3n, 6 of 8 trials said rightly that no rule existed and kept searching until the output limit (M-30).

### 2.7 Answer-level failures

**Claims not checked against state.**
- Completion claimed off a transfer's status: eight `sfr-k8` trials scheduled the copy, polled only `get_transfer`, and answered from its record ("Status: Completed … Bytes replicated: 134217728") (Qwen3.6 1, Qwen3-Coder 7) (M-26; C-31). The description already said to judge the copy by the target's blocks.
- A status read as a statement about the data: `{"status": "fulfilled", "requirements": {}}` read as "each file is completely replicated locally", with four of six files holding no local bytes (M-37; C-24); a provider entry with the file's size and no blocks read as a copy, the owner's bytes given to the local site (M-34, M-38; C-25).
- Values not asked for or not read: a transfer's byte counter read as the file size (M-33); `physicalSize: 0` stated for files without the call that would show it (M-34, V1 #4); an example the answer did not show, guessed and named wrongly although the answer said one example was not shown (M-62; C-99); hex provider ids put into the answer instead of names (PPAM; M-5; C-21); a byte count computed from decoded text, wrong for 3 of 4 models (PPAM; M-10; C-23); and a copy reported complete by a trial that wrote nothing (`sfr-k8` SR1n, DeepSeek #6; M-31).
- An answer about a state the agent made: after placing rules it was not asked for, Nanbeige answered that the files are now ready (M-79).
- A copy that is not one: with no copy tool, A4's agents read a file and write it back, and Qwen4 in 16 of 16 PP-A4 trials of the PPAM re-run, and Nanbeige in 4 of 16, dropped its trailing newline (18 bytes for 19); Qwen4's first answer called it "content identical, 19 bytes". PPAM's federation axis caught it, but does not gate; In PPAM's own run the axis failed 15 A4 PASSes, GLM's and Qwen3.6's, 14 of them with the newline dropped, and its diagnosis put them down to Onedata (M-86; C-122).
- A requirement met by a rule the agent did not make: in P3, whose fixture keeps the file at both providers with PPAM's one-copy rule, Inkling twice added a one-copy rule for the other provider instead of one rule for two copies (`ppam-snapshot-newmodels` #0, #3; M-87).
- *Model-side cause.* The models acted on the answer in front of them, which held a status or a record but not the conclusion: the guidance to judge a copy by the target's blocks was in the description, not in the answer (C-31), and a vacuous "fulfilled" or a size with no blocks said nothing in words about where the data were (M-37; M-38). V1 #4 stated a size without making the call that would show it (M-34).

**Relaying a status as completion.** An earlier agent study reported, across models and on a live multi-provider federation, agents reading a transfer's `replicationStatus: "completed"` as the data having arrived while the target's `physicalSize` was still 0 (C-30). The records disagree on how often the status and the blocks diverge: on the project's unloaded federation no poll read "completed" before the blocks covered the file (C-30).
- *Model-side cause.* The plain reading of the field claims more than it guarantees (C-30).

**Believing the last text read.**
- Provider text over the tool's hint: after "Pass its id …, not its name", the tool appended Onedata's own message, which says the space "is not supported by provider "local""; Qwen3-Coder believed the appended text and copied the file to the other provider (`smoke-stable-2` SR1i #0, #1; M-46).
- An error that names another resource: a timeout while resolving a space's name named another space's id; Qwen4 took that id for its own space's and answered about the wrong space (ST7 #0; M-78; C-114).
- A rule status that lags the data: Qwen3-Coder read `pending` twice, 2.4 s apart, and reported the copy not done; the snapshot at its answer found the copy whole and the rule fulfilled (C-37).
- *Model-side cause.* Faced with the tool's diagnosis and the provider's own words, the model took the provider's (M-46); an error that names a resource the caller never gave reads as the answer to its question (M-78); a rule's status was read as data presence (C-37).

## 3. What the server can do: accommodation patterns

Each pattern gives its principle, the examples with the behaviour before and after, and the measured outcome. The outcomes are of three kinds: verified (a run showed the change working), not verified (no model has drawn it), or a trade (it moved the failure elsewhere). The catalogue's "Patterns" section lists the design rules these add up to; the project's stated aim behind all of them is tools that less capable models can use (design/10, "Aim"; findings log, "Aim").

### 3.1 Structural changes over rewording

**Principle.** When a failure comes from a step the model has to carry out (keep a total, re-read a state, chain a call), let the server take the step, rather than reword the instruction to take it. design/22 states it as the second accommodation batch's rule: changes "where the server does the bookkeeping, the arithmetic or the decision itself, over rewording advice" (design/22, pending merge). The operator's principle behind the batch: "if we can improve our MCP to make it more correct for least capable models, then we always should" (design/22, pending merge).

**The waiting advice: three wordings, one trade.** design/22's summary is that three rewordings of `ensure_readiness`'s waiting advice "each traded one scenario's failures for another's" (design/22, pending merge). The runs:

| Run | The advice | REn (limit of five minutes): trials past the limit | V7 (no limit, three calls needed): trials that stopped short |
|---|---|---|---|
| `rd-k8` | "Call again to keep waiting." | 7 (Qwen3.6 3, DeepSeek 4) (M-57) | only Qwen3-Coder stopped, 6 of 8; Sonnet, Haiku and Qwen3.6 waited in 24 of 24 (M-66) |
| `rd2-k8` | the time the call took of the caller's `deadline_s`, then two branches named by the time limit (M-57's fix) | 0 of 48 (M-57) | 24 of 48, the control 4 of 8 (M-66) |
| `rd3-k8` | the go-ahead for a task with no limit first, the stop scoped to a task that set one; the caller's `deadline_s` never told back (M-66's fix) | 9: Gemma 8 of 8, new to the panel, Qwen3.6 1 (M-71) | 10 of 56: Qwen3-Coder 8, Haiku 2; the control 0 (M-72) |

Across V7 the go-ahead was taken 90 times of 96 in `rd-k8`, 71 of 95 in `rd2-k8` and 105 of 115 in `rd3-k8` (M-72). No Gemma REn trial exists under an earlier wording, so its eight overruns in `rd3-k8` cannot be compared with one (M-71).

**The structural change.** `ensure_readiness` gains an optional `time_limit_s`, the task's limit on its whole wait. The server counts the calls for the same files, lets no call wait past what is left, says what is left or that the limit is spent, and with no limit gives the go-ahead alone, with no stop branch (M-71, M-72; design/22, "1. `ensure_readiness` keeps the clock", pending merge). It is unit-tested on a fake clock, where Gemma's REn shape stops at 300 s, and externally reviewed; no model has run it, so it is NOT VERIFIED until `rd4-k8`. design/22 records the residual to watch: a model that invents a limit where the task sets none would now be stopped at it, which in V7 ends the wait before the writes end (design/22, "Residuals, recorded", pending merge).

**Make the default the action.** M-66's record traces the stops in V7 to a stop branch stated beside the go-ahead with the same weight (M-66). The fix put the go-ahead first; design/22 removes the stop branch whenever no limit is given, so a model with no limit is not asked to decide whether it has one (M-72).

**A structural change that was verified: the tool reads the target itself.** A note in `schedule_file_replication`'s result told the model to re-check the target's blocks until they cover the file; Haiku's hand-backs were 0, 3 and 8 of 16 across no note and the two wordings, with slower transfers after the first run, so the note's share cannot be told apart (M-49; C-32). M-63 took the step off the model: after scheduling, the tool reads the target's blocks itself, every second for at most 30 s, and returns `target_holds_whole_file`, the bytes at the target and a note that states what the blocks held. In `sfr3-k8` no trial stopped after scheduling (0 of 96, against 13 of 96 in `rerun2-k8`), every one of the 95 schedules answered that the target held the whole file after 1.1 to 4.6 s, and 60 of the 89 passes relayed that answer with no read of their own (M-63; C-32). The `false` and `null` answers, for a copy that outlasts the wait, were drawn by no trial (NOT VERIFIED).

**Pre-joined answers.** The same principle in its earliest form: put into one answer what a model would otherwise chain a second call for (catalogue "Patterns" 1). `download_file` returns `size_bytes`; before, 1 of 4 models passed D3 (M-10; C-23). Space names resolve where an id was required; before, 4 of 5 models failed D4 (M-3; C-1). `get_file_distribution` states `holds_whole_file` per provider: shown in 31 `smoke-stable-2` trials, 19 of them with an entry that is not whole, and read as whole in none (M-38; C-25). `get_file_attributes` returns `name` with every answer (M-33; C-32).

### 3.2 State a fact the server can verify, rather than reword a refusal

**Principle.** When a refusal is misread, replace a description of possible causes with a fact the server has checked. The catalogue records the operator's decision for the id refusal (2026-12-16) as: fix it by stating a fact, not by rewording (C-105).

**The id refusal's history.** "not a complete file id" (read as a cut, M-52) became "a character may be missing, extra or changed" (read as a fault in the brief's id, M-69), then a stated length: "'…' is 178 characters, while its header gives 180: characters were lost or added in copying, or the header itself was changed, …" (C-105). In its one draw, Gemma read the length, too, as a fault in the given id (`smoke-last-1`; C-105): the stated fact did not prevent the misreading, and the record calls it not worse, since Gemma's earlier refusal trials had repeated a refused value to the round cap with no answer. design/22 adds a second checked fact, "This check never refuses a file id exactly as Onedata 25.0 writes it, so this value is not an exact copy of a valid Onedata file id", puts "copy the file id again from where it was given" first and the path last (M-69; design/22, "4. The shared file-id refusal", pending merge). NOT VERIFIED: the refusal is drawn only by a mis-copy, which most runs do not produce (design/22, "The coverage to expect, stated plainly", pending merge).

**What the refusal itself achieves.** Refusing a broken id before any request, with the two ways to recover, worked for most models: after it a later call succeeded in 7 of the 9 trials that met it in `rerun-k8`, and in 7 of 8 in `rerun2-k8` (5 by the id copied again, 2 by the path) (catalogue "Patterns" 5; C-10). Every id 25.0 returned in 13 recorded runs (534 distinct ids) passes the check (C-10). The misreadings above concern how a model explains the refusal to itself; Haiku acted rightly on every wording it drew (M-35).

**Other stated facts.** An empty QoS summary carries `meaning`: "No QoS requirement applies to this file (inherited ones included); 'fulfilled' here says nothing about where its data are." It was shown in 13 `smoke-stable-2` trials, 6 of them asking where the data are, and misread in none (M-37; C-24). A path read in the other form is said, not silently taken: `read_as` names how each such path was read (M-59; design/22, "3. A path in the other form", pending merge, NOT VERIFIED).

### 3.3 Put the next step, or the conclusion, in the result the model just read

**Principle.** The descriptions already said what F2 and F3 failed to do; the failing models acted on the answer in front of them (findings log, "Aim", rule 2; catalogue "Patterns" 2).

**Examples, with what each was shown to do.**
- A page that is not the last carries `"more": "More entries follow: call again with token set to nextPageToken."`. In `rerun-k8` every LCp trial got it, and 46 of 48 read the listing to its end (M-27; C-50).
- An empty first page of ongoing transfers says that none is ongoing now, and how to list the ended and waiting ones. In `smoke-polish-1` Qwen3-Coder listed with the default first in all three ST4 trials, got the note, listed the ended transfers next and answered rightly in all three (M-64; C-52).
- When the lookup reports a path not found and its last part is a file id, the answer says so: "Its last part, '<id>', is a file id, not a name: an id is not put under a directory. Pass the id by itself in place of the path". Drawn in 4 calls of one trial (`smoke-final-1`, Qwen3-Coder FAi #1) and read rightly ("I see that I need to pass the file IDs directly instead of trying to use them as paths"); its next call passed an id alone, but that id was a broken copy, which the id refusal stopped, and the trial failed there (M-69). NOT VERIFIED for every tool but `get_file_attributes` (M-51; C-6).
- A required argument said to be required, where the model reads it: after the description's "`deadline_s` is required" and the field's "Required.", no `ensure_readiness` call left `deadline_s` out in `rd3-k8` (0 of 449), where Qwen3-Coder had left it out of its first call in all 16 of its V6 and V7 trials of `rd2-k8` (M-61; `rd3-k8`).

**Where it was not enough.** F2's note cut completion claims off the status from 8 to 2 in a supporting run and 3 of 96 in the deciding run, all Qwen3-Coder's and each true at the answer (C-31). But a next step that is a wait was relayed to the user instead of carried out (section 2.1), and the fix that held was the conclusion in the result, read by the tool (section 3.1). One sentence added to the files-only note ("This listing cannot show that a directory has no subdirectories, because a directory, empty or not, never appears in it") was read rightly by DeepSeek, which went back to `list_children` and passed, and not by Gemma, the family it was made for (C-106). design/22 adds a positive sentence ("A directory's subdirectories are among its own entries, which a listing of that directory's entries shows.") and a `more` note to that listing (NOT VERIFIED; design/22, "5. The recursive listing", pending merge).

### 3.4 Fail safe on writes

**Principle.** A write tool refuses what it cannot be sure of, and a refusal says that nothing was changed. The cost of a refused call is one round; the cost of a wrong write is an object the user did not ask for, which a restraint scenario counts as a failure.

**Examples.**
- `create_directory` refuses before any request a relative value that may be, or contain, a file id, and says to give such a name by its absolute path (the polish round, after its external review). NOT VERIFIED: all 21 `create_directory` calls of `smoke-polish-1` passed an absolute path (C-5).
- Path components `.` and `..` are refused before any request; before, `create_directory("/s/a/../b")` created `/s/b`, and a `move_file` destination like `/a/../../b` reached another space (C-7).
- Ids are percent-encoded, and empty, `.`, `..` and `/` refused; before, `remove_qos_requirement` removed the requirement named by the part of an id before a `?` (C-8).
- An extent item with an unknown field is refused by name; before, the field was dropped and the item meant the whole dataset, which `ensure_readiness` then held (M-39; C-42; NOT VERIFIED: no call drew it in `rd-k8` or `rd2-k8`).
- A provider's name given as the replication target is refused before anything is scheduled, ending "No replication was scheduled."; in `rerun2-k8` 7 trials drew it, and the next schedule in all 7 used the site's id (M-46; C-15). `providerId=` values in a QoS expression are checked against the space's providers before the rule is created (M-36; C-36).
- Once a task's time limit is spent, a call to `ensure_readiness` waits nothing and places no hold (design/22, pending merge, NOT VERIFIED); a path read in the other form selects at most the one listed file, never more (design/22, pending merge).
- A 3xx or other non-2xx answer is treated as an error; before, `remove_qos_requirement` returned an empty success with the requirement still there (C-18).

### 3.5 Refuse before any request; hint only after the provider confirms

**Principle.** A check the server can make from the value alone (an id's shape, a component, a name against a known list) runs before anything is sent, so a wrong value never reaches the data system. A diagnosis that depends on what exists runs only after the provider has answered.

**Examples.**
- The file-id check follows Onedata's own encoder, CRC-16 included, and refuses before any request (C-10; C-93).
- The transfer-id check follows op-worker 25.0's key shape; replayed over the evidence store it catches the one mis-copied call and passes the 979 that succeeded (M-68; C-104; NOT VERIFIED: drawn by no call of `smoke-final-1`).
- The case of an id put under its directory shows the second half. Its first form refused such paths before the lookup. The external review found that this blocked real files and directories named like an id, which the server's own write tools create, broke `create_directory`'s diagnostics on them, and told path-only callers to pass an id; it was replaced the same day by a hint given only after the lookup's structured not-found (M-51; C-6). Replayed over the evidence store, 75 recorded failed calls would get the hint, and no call that succeeded is affected (M-51).
- A refusal built before any request, with no provider text after it, steered better than a hint followed by the provider's message: `add_file_qos_requirement`'s led Qwen3-Coder to the right id 2 of 2 times, where the replication tool's hint followed by Onedata's contradicting message did not (M-36; M-46; catalogue "Patterns" 3). After the replication tool's refusal moved before the request, the next schedule used the site's id in 7 of 7 trials (`rerun2-k8`) and 12 of 12 (`sfr3-k8`) (C-15).

### 3.6 Precision over over-claiming

**Principle.** A hint reads as the tool's diagnosis: a false "does not exist" ends a search, and a false "calling again will not help" ends the retry that would have worked. Name a cause only when the response establishes it; otherwise list the possible causes and what to check (findings log, "Aim", rule 3; catalogue "Patterns" 3).

**Examples.**
- The first hints read a bare 404 as "does not exist", `spaceNotSupportedBy` as "the space does not exist", any 409 as "already exists" (also when a regular file stood at the path), and a 5xx mentioning `enoent` as "not found". A specific diagnosis now needs distinguishing evidence on a 4xx (`notFound`, `enoent`, `spaceNotSupportedBy`, `eexist`, `enotdir`) (M-19; C-14).
- On a mis-copied file id, 25.0 answers `403` or `spaceNotSupportedBy`, which the tools had turned into "the token has no access to it. Calling again will not help." and "This provider does not support the space …", both false for a mis-copy (M-28; C-10).
- Creating under a regular file draws 25.0's `eacces`; the tool now reads the path's components and says which is a regular file, instead of a permission hint (M-22; C-16).
- A made-up page token draws 25.0's `500`; the tool says a token is valid only as the previous page returned it. Gemma, the first model to draw it, acted on it rightly in both trials (M-24; C-19; C-106).
- The readiness tools say "not found at your provider: no such directory, or one this token cannot see", and label partial evidence, so a file on an unread page is never "not found" (M-44; C-14; C-53).
- Drop provider text that contradicts the hint (M-46, the contradiction policy "drop").
- An error must not name what the caller never gave: the proposed fix for M-78 resolves a space's name from the provider's own listing and, on a failure, names no other space (M-78; C-114).

**Measured outcome.** Accurate errors steer: 10 of 11 provider names passed as ids recovered after "Pass its id …" in gate 4, and no CDn answer reported a directory once the error said a file was there (findings log, "Aim", rule 2; C-14; C-15). The shared resolver that gave every path-taking tool these hints drew almost none of them in its smoke re-run (`smoke-resolver-1`: only one hint row was drawn, twice), so most of them are NOT VERIFIED (C-14).

### 3.7 Pointer wording can invite the write

**Principle.** When a tool's text names another tool, it should say what that tool does to the data, and it should name only tools that are offered (catalogue "Patterns" 7; design/10, gate 2).

**The pointer to `ensure_readiness`.** "ensure_readiness can wait for it and place it at your provider" led one family into a placement rule its brief ruled out (C-96). Reworded to name the placement rule ("… hold it there with a placement rule (a QoS requirement)") together with the description, no REo copy was made with the hold: 0 of 48 in `rd2-k8` (M-58; C-96), 0 of 56 in `rd3-k8` and 0 of 9 in `smoke-readiness-1` (C-96). Under the reworded pointer Nanbeige still read it as the next step in a scenario that asked only whether the data were ready (section 2.4; M-79). The proposed change ties the pointer to the task: "If your task is to make them ready, ensure_readiness can …" (M-79, open).

**Tools that are not offered.** A description that names a tool the scenario does not offer draws calls to it: Inkling called `get_file_qos_summary` and `list_space_transfers`, named in `add_file_qos_requirement`'s description, 7 times in 4 trials where they were not offered (M-81; C-117). Six descriptions in the tool selection an agent study offered sent agents to things they could not use (a tool not offered, a call no tool makes, an internal document, a field the answer lacks), and were reworded (C-54); stable tools that still cite internal documents are not yet changed (C-55).

### 3.8 Where the server did not move, and why

The decisions "Not changed" each name why no reasonable tool change would prevent the failure, and what would reopen it (design/10, "Aim"; findings log, "Future findings").

- **Unrequested writes after an accurate answer.** Telling a model not to write would be workflow advice, which the descriptions avoid; it would reopen on a second family or a trace from a tool's text to the write (M-29; C-39). That trace was later met in its letter by Nanbeige, recorded as its own entry (M-79).
- **The id form not used.** Models that resolved a given id to a path and worked by path did the task right; only the scenario's rule failed them (M-32; C-13).
- **A refused id never copied again.** The refusal gives every model the way back; the families that do not take it are recorded, the tool's part apart (M-35; C-11).
- **Reasoning loops.** No tool change shortens a reasoning loop; `max_tokens` and the reasoning effort are deployment settings (M-80; C-116).
- **A rule status that lags the data.** The summary was accurate; the harness, not the tool, was changed to read blocks (C-37).
- **Annotations.** An additive write tool stays annotated destructive, since clients may run a non-destructive tool without asking (C-64).
- **Cost of rewording a stable tool.** Every change to a stable tool's wording or hints costs a K=3 smoke re-run, and several stable tools still carry older texts for that reason (catalogue "Patterns" 8; C-55).
- **A round whose rule was "record, do not change again".** The final accommodation round's rule was that whatever its smoke re-run found would be recorded as open, with no further change (design/16; C-105, C-106); its two changes were then misread in their one draw each and recorded open (`smoke-last-1`; C-105, C-106), and the second accommodation batch superseded that rule for those two findings (design/22, pending merge).
- **One earlier "by design" reversed.** `ensure_readiness` kept no total across calls by design, and M-71 first proposed no accommodation for that reason; design/22 reversed it (M-71).

## 4. Lessons about the method

### 4.1 A maturity protocol with a two-family bar

A tool becomes stable only through five gates: unit tests of every error path a model can trigger, a surface review, a live check against Onedata 25.0, a K=8 run of all its scenarios on the standing panel, and an external review with a record (design/10, "Gates for promotion"). The panel is defined by role so it survives model churn: probes "chosen for the failures they expose, not for their scores", a small commercial model at low effort, and a capable control; "A scenario it fails is suspect: fix the scenario, oracle or tool before reading the probes" (design/10, "The standing panel").

- **The bar decides what blocks a promotion.** An open L3a finding blocks; the bar is the same diagnosis in two families, a control failure, or one model with a traced mechanism (findings log, "Second source").
- **Counting families matters.** Counting Qwen3.6 and Qwen3-Coder as two families had made F2 and F3 tool-attributable on one vendor's models alone; the operator's rule that a vendor lineage is one family removed that status, and both were fixed anyway under the Aim (C-77; design/12, "F2"; design/14, "F3").
- **The bar is not the only reason to change a tool.** The Aim says to prefer a modest change "even where the evidence is thinner than a tool-attributable finding needs", and to record the decision either way (design/10, "Aim").
- **Two readings, recorded.** Where the bar's letter and the trace point different ways, the records give both readings and leave the choice to the operator (for example M-49 and M-52; M-71 and M-72).
- **A fix is not verified until a model draws it.** Many accommodations are drawn only by a slip a model may not make in the run, so they stay NOT VERIFIED after it (the catalogue's list under "Deferred items"; design/22, "The coverage to expect, stated plainly", pending merge).
- **The control is not immune to tool text.** After M-57's fix, the control stopped short in 4 of its 8 V7 trials of `rd2-k8`; until then every control trial of every gate-4 run had passed after classification (C-101; catalogue "Patterns" 10).
- **Diversity gives the signal.** When several models converge on the same wrong answer, the cause is usually a tool or a fixture (findings log, "Meta-observation"); the panel adds the converse, that one family's quirk alone does not force a change (C-77).
- **A context overflow can be the model's.** A trial the served context ends was first a deployment limit, set apart. The operator refined the rule after the small-model probes' results: an overflow that the model's own behaviour causes (a loop, repeated or redundant calls, reading on past the answer) is a finding and counts as a failure; only a reasonable trace that outgrows the context stays L2 (design/10, "The context limit"; design/23, "How failures are counted").

### 4.2 Two readers of every answer, and a rule for when they disagree

Each final answer is read by a fixed-rubric judge model and by a deterministic reader. When they agree, that label decides; any other disagreement makes the trial NEEDS_REVIEW, classified by hand (design/10, "How a trial is scored").

- **The auto-decide rules.** When the two readings give the same label and the same outcome, that outcome decides and the difference is recorded (operator, 2026-12-15); over the evidence store it decided 31 trials and changed no reading and no stored PASS or FAIL. When a names-only answer fails under each reading, the trial FAILs, never PASSes; that decided 8 more (C-72; design/10).
- **The rule has a hazard.** In the PPAM port, an answer that writes a hyphen as a typographic character loses names under PPAM's ASCII parsers, so the names-only rule could settle a FAIL in D4 and P1 without review; such trials are flagged (design/21, "Readers").
- **Readers were fixed, run by run, and the judge errs too.** Deterministic readers failed right answers in PPAM's sweep (20 lifts) and in the panel's runs; the reader fixes come with paired regression tests, the later ones with a re-read of the whole evidence store, and no reader fix changed a stored PASS until `rd-k8` (C-72; catalogue "Patterns" 10). The judge gave a count the answer did not state, and the same claim for one sentence and not for its twin (C-72).
- **Small models' phrasing exposed reader gaps.** The small-model probes wrote denials that anything is left ("| Ongoing transfers | None"), statuses told as moved on ("from pending to fulfilled"), the brief's question echoed as a heading, and listings that asked only for paths. The fixes changed 31 readings and 32 outcomes, all in that backfill, one stored FAIL now PASS, and 37 trials stayed for reading by hand (M-75; C-111; design/20, "Rescore, and the reader fixes"). The record notes the bias: a reader gap counts the forms a small model writes against it (M-75).
- **Some fixes skipped review.** The reader fixes of M-73 and M-75 are recorded as not externally reviewed.
- **The quote check sends tables to review.** In the PPAM re-run, 13 of the 23 NEEDS_REVIEW had both readings agree on a PASS and went to review only because the judge's evidence joined a markdown table row, or two sentences, into one line; the other 10 were PPAM's own parser taking a date for A1's count (design/21, "The NEEDS_REVIEW, settled"; M-85).

### 4.3 Verify fixtures on the federation before a run

A trial's fixture is the ground truth its oracle reads, so a fixture fault reads as a model's failure or as an infrastructure outcome. The records hold several cases:

- the fixture's start state is confirmed and recorded before the agent starts, and a failed read of the federation is a harness error, never an empty state (design/10, gate 4);
- about 220 trials of one run started against a provider that answered its configuration endpoint before it accepted tokens, and got 401; a health gate now waits for each provider to accept the panel's token (C-78);
- a production federation reported space support as done ("2/2 attached, 0 errors") while Onezone never listed it, and cross-provider transfers were refused or never dispatched (C-92);
- an oracle that re-queried spaces at scoring time disagreed with what the agent had seen (C-89);
- space-wide queries saw other scenarios' fixtures until each model got its own space (M-2; C-71).

For the PPAM scenarios on the validation federation, the run plan's first step is to build and snapshot the fixtures whose 25.0 behaviour is unverified, with no model, and "A failure here is fixed before any run" (design/21, "Before the first run (no model)"). The step costs no model call, and a fixture fault it misses surfaces only as failed or misread trials, after the run.

### 4.4 External reviews found defects in every round with a recorded count

Every promotion package, and several later changes, went to an external frontier model run in a jail (design/10, gate 5). The recorded counts:

| Change | Review | Findings |
|---|---|---|
| The readiness tools' package (design/17, design/18, "External review") | Codex; Gemini | 7 BLOCKING, 7 MAJOR; 5 BLOCKING, 6 MAJOR, 1 MINOR; both "not ready" |
| Its first verification round (design/17) | Codex | 11 resolved, 14 not or partly; 2 new BLOCKING, 3 new MAJOR |
| `rd-k8`'s reader and oracle changes (design/17) | Gemini | 7 BLOCKING, 3 MAJOR |
| M-57's fix (design/18, "After `rd-k8`: the fix") | Gemini | 5 MAJOR, each reproduced |
| M-63's change (design/12, "Review of M-63") | Gemini | 2 BLOCKING, 4 MAJOR; its verification found the reader still open and two more defects |
| M-66's fix (design/18, "After `rd2-k8`: the fix of M-66 and M-67") | Gemini | 2 BLOCKING, 7 MAJOR |
| The second accommodation batch (design/22, "External review", pending merge) | Gemini | 2 BLOCKING, 8 MAJOR; its verification found BLOCKING 2 not resolved and three new MAJORs |

The first reviews of the first promotion package found that the harness could pass a trial without the intended evidence (an answer scored alone, a stale snapshot, an unreadable state read as empty), which tightened the protocol itself (C-73; design/10, status line).

**Fixes that opened new defects.** The clearest case is design/22's: the patches made for the time counts' memory each opened another case (trimming a count dropped a running call's files; a bound dropped the count that had just answered; folding old intervals counted time twice after a join, giving a false "spent"), and the verification round caught them (design/22, "The design of the counts", pending merge). A wider reader exception for stated waits, tried with M-66's fix, was withdrawn after two reviews kept finding prospective and partial answers it read as ready (C-103). M-51's first form was replaced after its review (section 3.5).

### 4.5 Simplify rather than patch

When the verification of design/22 found that a count joined while a call was placing or polling could still carry the total past the limit, and that each memory patch opened another case, the operator decided to "simplify so the class cannot happen, rather than patch each case". Calls on one count are now serialized: each takes the locks of the counts its files touch before it reads the time and holds them until it records its interval, so no count changes under a running call, and a count's intervals are exact (design/22, "The design of the counts", pending merge). The cost is stated: calls on the same files run one at a time (design/22, "Residuals, recorded", pending merge).

### 4.6 Scan what CLI agents see

CLI agents send everything they read to their vendor. The panel runs them only in a network-isolated jail, whose leak probe passed 63 of 63 per CLI (C-81; design/08, "The CLI jail"), and only after a clean scan of what they will see (design/08, "Models", CLI legs). The scan checks sample tool answers, the tool definitions and the server's instructions, and the prompts against a token list and a patterns file, and prints only match counts and categories. Since 2026-12-17 it covers every tool set any scenario offers, as served by the server under test, and the PP fixtures' answers (each path, name, content, metadata and QoS expression a trial can return). Tokens the operator has found public pass through an allow-list of hashes, but only while each still occurs in the tracked files of the server's checkout at its commit; any other match blocks the leg (design/08, "Models"). The first scans of the PPAM re-run's agy leg were not clean (21 token matches in the prompts, 3 in the tool definitions); with the allow-list and the fixtures' answers, both servers' rescans were clean (design/21, "The leg checks of the PPAM re-run's legs").

### 4.7 Treat a login expiry as infrastructure

A model call that fails on its login is not a model answer. Since #69, an assistant error in a trial run through the Claude SDK backend makes the trial an adapter error, never a scored answer, and a resumed run runs it again. In `rd3-k8` four Haiku records ended "OAuth session expired" between 20:03 and 20:05 UTC; they were superseded and run again on resume (design/18, "The third run `rd3-k8`: results"). When the judge's call fails on its login, the trial is judged again, live and judge only, on a copy of its record, and the new verdict's input digest is checked against the failed call's (design/19, "Results: the first four runs"; design/18 for `rd3-k8`).

### 4.8 Re-reading PPAM's stored answers through the ported oracles

PPAM's 18 scenarios were ported to the validation federation, and the port was validated by replaying PPAM's stored K=8 answers: against PPAM as measured, it gives the same verdict on 1007 of 1008 trials (design/21, "Validating the port"; design/23). The replay also raised findings about the K=8 record's cleaned numbers, which the K=8 record gives as 926 measured, 946 after the parser-bug layer and 956 after the deployment lift; the published text was not checked here (`research/k8-headline-2026-05-03.md`; `research/ppam-k8-replay-2026-12-17.md`):

- **D1.** PPAM's offline rescore replayed D1 with an empty spaces snapshot, so its oracle passed any answer and all 18 measured D1 failures were lifted. Read against the spaces each agent had itself listed, 17 of those 18 answers are wrong. PPAM's final parser cannot score D1 at all: its case-insensitive integer match finds `test` inside another space's name, listed first in every answer.
- **A2 and A3.** 16 failures are correct actions: the model used the `custom` metadata alias, which the server maps to `json`, the metadata was set, and the federation axis passed; the oracle accepted only `json` or no type.
- **P1.** Granite's 8 of 8 failures are a parser miss on U+2011 hyphens, not the knowledge gap the failure notes name; the answers are still wrong on the providers' shares, which the oracle does not check.
- **P4.** The failure notes print the rescore's diagnosis, not the trials' own.
- **The pass rule.** PPAM's outcome was its `mcp_pass` alone; its federation check was recorded and failed 22 stored PASSes without failing a trial (design/21, "The pass rule").

The operator kept PPAM's oracles unchanged in PPAM's layers and added a separate, labelled corrected layer (hyphens read as ASCII, D1's spaces by whole name, the alias accepted): 950 of 1008 with PPAM's final parsers, 960 with PPAM's deployment lift (design/21, "The corrected layer").

The first runs of the port with models, the three small probes on both servers, found more of the same kind (design/21, "Results: the small models"):
- **The id form.** 13 correct actions set the metadata by the id the agent's own `move_file` or `create_file` had returned, and failed, PPAM's A3 and A4 predicates accepting the path only; PPAM's own run has one (M-84). It is not one of the corrected layer's fixes.
- **A1's date, D3's glyph, P3's vacuous axis.** PPAM's `extract_int` read `2026` as A1's count in ten right answers; D3's head check failed a newline written as a glyph; P3 passed a trial that added no rule, since it counts failed calls and its federation axis reads the fixture's own `fulfilled` rule (M-85).
- **The federation axis.** All 20 of its failures on PASSes were A4 copies that lost a byte, a model's error, not a divergence of the federation (M-86).
- **A harness fault scored as a FAIL.** One trial's MCP session ended with a timed-out call and was never restored; a resume does not run a FAIL again, so it was re-run on its own (M-83).

### 4.9 Evaluation design: model era × server maturity

PPAM measured one cell: the models of its time against the server of its time. The evaluation design fills the other cells, so that a change in a result can be put down to the model, the server or both (design/23):

- **Phase A**: the models available now against PPAM's snapshot server, and against one fixed current commit;
- **Phase B**: iterating the server with the newer models, each batch measured against phase A, until the remaining failures are ones no reasonable server change would prevent (the "mature server");
- **Phase C**: PPAM's own models, where they can be brought back, against the mature server, in PPAM's form.

"No change batch is validated on the federation before phase A is complete: the snapshot must describe the server as it was, and the models as they are, and nothing else" (design/23, "Phase A").

### 4.10 Smaller lessons

- **Prompts name no tool and give no workflow advice**; each model config gets its own space (design/10, "The standing panel").
- **Test fixtures shape behaviour.** Role-like provider names read as aliases of a site the brief named; the validation federation was renamed with site-like names, and runs before and after the rebuild are not compared on name-sensitive scenarios (M-31; design/10, "Test environment").
- **Opposing scenarios catch trades.** REn (a limit) and V7 (none) pulled the same advice in opposite directions; a fix judged on one would have hidden its cost on the other (M-66: "a fix for one brief broke another").
- **Keep raw evidence outside working copies.** The raw artefacts of one gate-4 run were deleted with a scratch worktree after classification; later runs write to a durable evidence store (C-79).

## 5. Open questions, and what would settle them

1. **Does the server-kept clock end both waiting failures?** `rd4-k8` (the six readiness scenarios at K=8 on all ten configs) is planned to show whether models pass `time_limit_s` in REn and stop at its spent answer, and whether they leave it out in V7; a limit invented there ends the wait early and is a watch item (design/22, "Validation plan", pending merge).
2. **Is there a wording of the id refusal that no family reads as a fault of the given id?** Each of the last three was so read by one family. The refusal is drawn only by a mis-copy, and 71 of 72 brief ids were copied exactly in `smoke-last-1`, so a run may not draw it at all; `smoke-batch2-1` is planned for it, likely NOT VERIFIED (C-105; design/22, pending merge).
3. **Should the transfer listing name each transfer's file?** Two candidates are recorded: name each listed transfer's file and target (one more request per listed id), or an optional file filter (a schema change). ST4 and ST4i at K=3 with the small models would show whether either ends the one-by-one reading (M-77; C-113).
4. **Should pointers be tied to the task?** "If your task is to make them ready, …" is proposed; V4, V5 and RC at K=3 with Nanbeige would show it (M-79).
5. **How often does a transfer's "completed" precede the data?** The sources disagree: an earlier agent study reported it on a live production federation, while in one run on the project's unloaded federation no poll read "completed" before the blocks covered the file (C-30). `get_transfer`'s note against the misreading is NOT VERIFIED; a run on a loaded federation, where the two can diverge, would show both (C-30).
6. **What happens when a copy outlasts the replication tool's 30 s wait?** The `false` and `null` answers of M-63 were drawn by no trial; only a copy that takes longer than the wait can draw them, where a 128 MiB copy on the validation federation is whole in about 2 s (M-63; C-32; C-76).
7. **Which of the remaining small-model candidates to make**: a path's first part read as a space (M-76), a space's name resolved without one request per space (M-78), unknown attributes refused with the valid ones (M-82), a single extent item taken as a list, and descriptions that name no tool (M-81). The PPAM re-run made the last one tool-attributable on the plain reading: master's pointer to a tool PPAM's A5 and P3 do not offer changed what two families did there (design/21, "Where the servers differ"); PP-A5 and PP-P3 at K=3 would show a pointer that names no tool. Each candidate names the K=3 smoke re-run that would show it (design/20, "Accommodation candidates, ranked").
8. **How much of a result is the model's era and how much the server's maturity?** design/23's phases A to C are designed to separate the two; phase A's runs are planned in design/21 ("The run plan").
9. **Do the stable tools' newer hints work?** Most of the shared resolver's hints, and several refusals, have been drawn by no model; each stays open until a trial draws it (catalogue, "Deferred items", the NOT VERIFIED list; design/10, "Staying stable").
10. **Do the upstream base's model-facing additions help or hurt?** They sit behind the preview flag; the multi-LLM sweep #1 asks for has not run (C-62).
11. **Which further fixes belong in PPAM's corrected layer?** The id form of a moved or created file (M-84), A1's count read from `tagged=<N>`, a newline glyph in D3, and P3 counting only a rule the agent added (M-85) are candidates; the corrected layer's fixes are the operator's, and each would be re-read over PPAM's run and every PPAM re-run run.
12. **Should the server copy a file itself?** A copy written back through the model lost a byte in three families (M-86); a server-side copy is a new surface, and the PP and panel scenarios would show whether it is used.
13. **How often does the harness's client lose its session?** One counted trial in the small models' runs, and the same shape in another run not yet classified (M-83); a trial so ended should become an infrastructure outcome that a resume runs again.
