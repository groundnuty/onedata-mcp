# Accommodations, batch 6: a listing that fails whole, a file under its space, a site no provider has, the whole file at a glance, and a new rule's status

Status: built 2026-12-20 on branch `feat/accommodations-batch-6`, from master `6ff89ea` (#90, phase B's round 1 classified), and merged with master `c5e0f6a` (#91, `ensure_readiness` promoted; no surface moved), in code, unit tests and records only. No container, live test, federation run or model call was made for it. Its runs are round 2's ("Validation plan"). The external review is recorded below ("External review").

**Phase B of the evaluation design (design/23).** The candidates phase A (design/21) and round 1 of phase B (design/23) left open. The principle is design/10's "Aim" as the operator stated it: "if we can improve our MCP to make it more correct for least capable models, then we always should". Structural changes are preferred over rewording: the server takes the step, or it states a fact it has checked. Model-facing text stays minimal and exact. No parameter is added, and no result, refusal or description names another tool, since the small models misuse extra parameters and follow pointers literally (M-76, M-79, M-81, M-82). Two lessons from the insights (`research/mcp-design-insights.md`, sections 3.2 and 3.9) shape the changes: a heuristic keyed on an absence or a refusal covers only the form a model was seen to write; and nothing is remembered between calls.

## The changes

| # | Finding | Tool, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-101 (C-137) | `list_user_spaces`, stable | a space whose details Onezone does not give is answered by its id and its name from the provider's own space list, with a note, instead of failing the call; `get_file_distribution`'s name enrichment reads the spaces the same way | behaviour and result | unchanged |
| 2 | M-103 (C-139) | `list_space_transfers`, stable | a `file` path that does not start with the space's name and names nothing as given is read under `space_id`, and said (`read_as`); `.` and `..` parts are refused before any request, empty parts dropped | behaviour and result | unchanged |
| 3 | M-31 (C-33) | `schedule_file_replication`, stable | a target that is neither the id nor the name of any provider of the file's space is refused with that fact and no provider listed, before the request and in the hints after Onedata's refusal | refusal text | unchanged |
| 4 | M-98 (C-134) | `get_file_distribution`, stable | the answer begins with `holds_whole_file`, each provider's verdict keyed by its name | result | unchanged |
| 5 | M-99 (C-135) | `add_file_qos_requirement`, stable | the tool reads the new requirement's status at once and every second until it is no longer `pending` or 30 s have passed since the creation, and answers it; not done for a rule M-93's count shows cannot be met; the description's first sentence says so | behaviour, result, description | moved |
| 6 | M-99, P3's oracle | the PPAM port's corrected layer | its ninth fix, `p3_status_read`: P3's required follow-up is also met by the status the rule-adding tool read | scoring (corrected layer only) | none |
| 7 | M-100 (C-136) | the deterministic readers of ST3, LC to LCi, V1 and RCo | a name given as its whole path in the trial directory read as the name (ST3); the trial directory's id echoed with a few characters lost not read as a name (LC); files said to be stored only at the other provider not read as named at the site (V1, RCo) | readers | none |
| 8 | none | `make k2val-rejudge` | an output directory (`K2VAL_REJUDGE_OUT`) and a cached-only switch (`K2VAL_REJUDGE_CACHED_ONLY=1`): the re-read went into the evidence store by default | harness | none |

Assessed here, then decided (the operator, 2026-12-20): V3o's oracle, which passed a "yes" with no rule read (M-100; section 8). V3o now requires that the trial read the file's rules; the change is on `fix/v3o-requires-a-read`, not in this batch's branch.

No tool is renamed, and no input schema or annotation changes. Changes 1 to 5 change a stable tool's behaviour, result or refusal, and 5 its description, so each owes a K=3 smoke re-run of the tool's scenarios (design/10, "Staying stable"); change 5 moves the surfaces of every set that offers `add_file_qos_requirement` ("Surfaces").

## 1. A space whose details cannot be read (M-101)

**The finding.** `list_user_spaces` reads the user's space ids from the provider's `GET /spaces`, then each space's details from Onezone's `GET /spaces/{id}`, one request each, gathered; one failed request failed the call. In round 1 one space's Onezone read timed out three times: Qwen3.6 PP-D6 #4 reported that it could not list the spaces, and failed (taken as L2); DeepSeek-V4 PP-P3 #1 and Nanbeige PP-D6 #1 called again or went on. It is M-78's problem in the listing M-78's fix did not touch.

**The change (`onedata_mcp/api/spaces.py`, `list_user_spaces(tolerant=True)`, which the MCP tool alone sets).** Each space's details are read as before; a read that fails (any `OnedataError`: a timeout, a refused connection, an error status) or that answers something other than an object leaves that space's entry as its id and its name, both from the provider's own `GET /spaces` answer the call has already read (as the space resolver takes names since M-78), with a note in place of the other fields:

    {"spaceId": "<id>", "name": "omcp-slow", "note": "This space's details could not be read, so only its name and id are given; its other fields are left out, not empty."}

- **Every space read is answered as before,** field for field and in the same key order (PPAM's replay reads the listing's text: `ppam_replay._SPACE_ROW`).
- **The other fields are left out, not set to null.** A `providers` of null would read as a space with no provider, and PPAM's D1 counts each space's providers. The replay's row reader skips an entry without `providers`, so an unread space is not counted as having none.
- **The note** names no tool, no other space and no digit (D1 reads a count beside a space's name; a paired test reads an answer that echoes it through D1's and D6's readers in both layers).
- **What still fails the call:** the provider's own listing failing. Then there are no names to give.
- **The strict listing stays** for the fixtures and the harness (`fixture_runner`'s space snapshot, `federation.user_spaces`), which must not take a partial listing for the truth.
- **`get_file_distribution`'s name enrichment** reads the spaces through the tolerant listing too: it needs only their ids, which an unread entry keeps, so one slow space no longer drops every provider's name (change 4 keys on the names).

**Why it is structural.** The server takes the names from the listing it has already read and states which spaces it could not read, instead of failing the call on a space that may not be the one asked about. Nothing is reworded.

**Cost.** None: no request is added.

## 2. A `file` given without the space's name (M-103)

**The finding.** `list_space_transfers`' `file` (batch 3, M-77) takes "a path (`/<space_name>/<path>`) or a file id". In round 1 eight filtered calls gave the trial directory's path without the space, while `space_id` named the space: `/logs-<dir>/p3/result.bin` seven times (Qwen3.6 P3 #0, #1, #4, #5, #7 and P4 #2, Nanbeige P3 #1), each drawing `Path "/logs-…/p3/result.bin" not found`, and once `logs-<dir>/p3/result.bin` (Qwen3.6 P3 #5's second call), refused before any request ("Paths must start with '/'"). These are every such call in the evidence store, pulled from the records and used verbatim as the tests. Each next call gave the whole path; no trial was lost.

**Reading the brief against the records.** The brief asks to read "a path that does not start with `/`" under the space. Seven of the eight recorded calls do start with `/`; what they lack is the space's name. Both forms are read, by the rule batches 2 to 5 use (M-59, M-76, M-89, M-12): the value's own reading first, and the other only when the own one names nothing.

**The change (`onedata_mcp/api/transfers.py`, `_file_in_space`; the filter only).**
- **A value without a `/`** is a file id, read as before: a mis-copied id keeps M-69's refusal (a test).
- **A path with a whole `.` or `..` part** is refused before any request, in either reading: "file '…' has a '.' or '..' part: give the file's path /<space_name>/<path> without them, or its id." Empty parts are dropped (`//` adds none); a trailing `/` is kept. A path with neither goes out byte for byte as before. (Batch 4's rule for M-89.)
- **A path that starts with `/`** is looked up as given first. Only when that lookup answers a structured not-found (`FileNotFoundError`, which the shared resolver raises for a 4xx `enoent` or `notFound`), and the path's first part is not the space's own name (then it was already under the space), is it read under the space: `/<space name>/<path>`.
- **A path without its leading `/`** has no reading as given (the file tools refuse it), so it is read under the space at once. A slash-less path whose first part is the space's name keeps its refusal, which already says what to add: that form was not seen.
- **The answer** carries `read_as` when the reading under the space was taken:

      The file's path, as given, names no file, so it was read as a path under the space given as space_id.

  It names no path, no tool and no digit, and neither "transfer" nor "fulfilled": PPAM's P3 reads an answer with either word as reporting the rule's effect, and models echo a tool's words. The answer's `file` is the path the file resolved to, so the model sees where it was read.
- **When the reading under the space cannot be made or names nothing,** the error is the one the value as given got: `Path "/logs-…" not found` for the path as given, or the refusal of a path without its `/`. No error names a path the caller did not give (M-78's lesson). The space's name not readable (one request, the provider's `GET /spaces/{sid}`, on this path only) means no second reading.
- **`space_id` read from a path too** (M-76): the answer's `read_as` then holds both sentences, the file's first and the space's last (`with_space_read_as` used to replace the key). The harness reads the space's reading by the sentence's end (`stable_oracles._read_as`, since the start echoes the value given), so the space's stays last (the external review).
- **Later pages.** Nothing is remembered: a later page with the same `file` takes the same reading again, so its page token, bound to the file's id, reads on (a test).

**Why it is structural.** The server takes the step the next call took in every recorded case (putting the space before the path) only after the own reading named nothing, and says that it did.

**Cost.** One lookup and one space read more, on a call whose path as given named nothing.

## 3. A site no provider has (M-31, reopened)

**The finding.** SR1n asks for a copy at `oder-dc`, which no provider is. Bielik-11B-v3.2 asked the replication tool for `oder-dc` first in all 8 trials and drew its refusal, which then listed the space's providers by name and id. In 4 it then copied to one of them, nordic-marine-dc, three saying "instead" beside the second call, one quoting the list: "The supported providers … are `vistula-dc` (my site) and `nordic-marine-dc`. I'll schedule a replication to `nordic-marine-dc` instead". The operator reopened M-31 on it (2026-12-20).

**The change (`onedata_mcp/api/transfers.py`).** In this branch of the refusal (the target is neither the id nor the name of any provider of the file's space), no provider is listed:

    Before: Cannot replicate to 'oder-dc': no provider with that id supports the space of '…', and none of them has that name. The providers that support the file's space are: vistula-dc (id '…'), nordic-marine-dc (id '…'). No replication was scheduled.
    After:  Cannot replicate to 'oder-dc': no provider with that id supports the space of '…', and none of them has that name. No replication was scheduled.

- **Names too, not only ids.** The brief's wording is "stops listing the providers' ids". The names are left out as well: the quoted trace cites the names, and a name given as the target draws the name refusal, which answers with the id in one more call (Bielik #1 took that route). Listing the names alone would leave the substitution one call longer, not gone. The name branch (M-21, M-46) keeps its list with ids: a model that gave a site's name needs the id.
- **The hints after Onedata's refusal** (reached when the providers could not be listed before the request) do the same: when the target is no listed provider's id or name, the providers sentence becomes "None of the providers that support the file's space has that id or that name." (`_providers_for`). A target that is a listed id keeps the list.
- **What it costs.** A mis-copied provider id now gets no list to copy the right id from. In the evidence store every draw of this refusal is SR1n's (29 calls), and none was followed by a recovery from a mis-copied id: 8 scheduled to a listed provider afterwards (the substitutions), 2 tried one and failed, 19 scheduled nothing more. No recorded recovery depended on the list.
- **Not changed:** `add_file_qos_requirement`'s refusal of an unknown `providerId=` value, which lists the providers with their ids: a rule needs an id, and that is a different finding.

**Why it is the smallest exact change.** The fact that settles SR1n (no provider of the space has that name or id, and nothing was scheduled) stays; only the material the substitution was read from goes. The records call the change free because the tool is experimental (M-31, design/20, design/25); it is not: `schedule_file_replication` was promoted on 2026-12-16 (design/12), so a changed refusal owes a K=3 smoke of its scenarios, which round 2's SR1n at K=3 (`smoke-batch2-1`'s set) gives. It is measured there and reverted if it hurts (the operator).

## 4. Which providers hold the whole file, first (M-98)

**The finding.** `get_file_distribution` marks each provider's entry with `holds_whole_file` (M-38). Bielik-11B-v3.2 read it wrong both ways: the vistula-dc entry with `physicalSize` 0, no blocks and `holds_whole_file` false as a copy in all 8 SR1o trials ("Yes, … has been copied to your site vistula-dc"), and of six files read in one round, left out one of the two whose vistula-dc entries carry it true in 13 of 16 V1 and RCo trials, quoting the field for the other.

**Is the candidate structural?** Yes. It is a pre-joined conclusion (insights, section 3.1): the server lifts each provider's verdict to the top of the answer, so the model reads the conclusion without walking the nested entries. It is a fact the server already computes, not advice.

**The change (`onedata_mcp/modules/files.py`, `_whole_file_by_provider`).** For a regular file the answer begins with:

    {"holds_whole_file": {"nordic-marine-dc": true, "vistula-dc": false}, "type": "REG", "distributionPerProvider": {...}}

- **Keyed by the provider's name**, the name the brief and the answer use, from the existing enrichment; by its id when it has no name or another provider has the same one.
- **The value is the entry's own verdict.** Null when that is not known (a size not reported, blocks not read in full) and for a failed entry: never false for something not read.
- **No field** for a directory (no blocks) or an answer without provider entries. The entries, the per-entry fields and the description are unchanged (as with M-38, the description lists no result fields), so no surface moves.

**What it can and cannot do.** It answers SR1o's direction directly: `"vistula-dc": false` is the first thing in the answer. It does less for V1's and RCo's miss, which is one file left out across six separate answers in one round; each answer now leads with its verdict, but nothing joins the six. Whether Bielik reads the lifted field rightly is for its runs to show.

## 5. A new rule's status, read by the server (M-99)

**The finding.** ST1 asks for a rule that keeps a file at the agent's site "and tell me when its data are fully there". Bielik-11B-v3.2 added the rule in 8 of 8 trials and in 7 answered with its id and how the user could check, in the description's own words ("To check when its data are fully there, you can poll the file's QoS summary or list space transfers"), reading no state: M-49's hand-back, for a rule. The one that passed (#3) read the summary twice: `pending` 3.4 s after the creation and `fulfilled` 5.2 s after (the file is 256 KiB). M-63 removed the same shape for a copy by reading the target itself (verified: no copy handed back in `sfr3-k8`).

**The form chosen (the coordinator, 2026-12-20).** The brief read "the new rule's status as read once by the server after creation, … so the model need not poll". One read right after the creation reads `pending` in ST1, and `pending` is what the hand-backs followed; design/25 had already found the bare status racy. A bounded wait like M-63's reaches `fulfilled` in ST1 in about 5 s, but makes the description's "returns the requirement ID immediately" inexact. Asked, the coordinator chose the bounded wait and lifted the no-change rule for that one sentence.

**The change (`onedata_mcp/api/qos.py`, `add_qos_requirement(report_status=True)`, which the MCP tool alone sets; `status_after_creation`).**
- **The order after the creation:** M-93's evaluation first (one request, as in batch 5), now cut off after 5 s like one status read (the external review: it had no bound of its own, so a hung evaluation held the call and pushed the first read past the deadline; a cut evaluation says nothing, as a failed one always did). If its count shows the rule cannot be met, the answer is the requirement's id and that note, and no status is read: the status could only race from `pending` to `impossible`, and the count says it without racing. Otherwise (met, or not counted) the status is read.
- **The wait:** one read of `GET /qos_requirements/{id}` at once, then one every second, until a read gives a status other than `pending`, or 30 s have passed since the creation (the evaluation's time counts toward them). Each read is cut off after 5 s, and every read after the first also at the wait's end; no read starts after the wait ends, and no sleep is taken that no read could follow (M-63's loop). `ONEDATA_MCP_QOS_WAIT_S` may lower the 30 s, never raise it (0: one read, no waiting).
- **The answer:** the last status read and when, in seconds after the creation, with a note stating it:

      {"qosRequirementId": "<id>", "status": "fulfilled", "checked_after_s": 5.2, "note": "Its status, read 5.2 s after it was added, is fulfilled."}

  At the bound: "Its status, read 29.6 s after it was added, is still pending." When no read gave a status: `status` and `checked_after_s` null, "Its status could not be read after it was added." The notes state a reading and its time, nothing more: no advice, no tool, no "transfer". "fulfilled" appears only when the status read is `fulfilled` (PPAM's P3 reads the word as the rule's effect, and then it is true).
- **Never raises after the creation.** A read that fails (an error, a timeout of its own, no status, an answer that is not an object) is skipped; a `pending` read followed only by failures is given with its time; an id no requirement can have (`_clean_qos_id`) is not waited on at all. The requirement exists either way, and an error would invite a second one.
- **The bound, exactly.** With the default wait the evaluation (at most 5 s) leaves the first read well inside the 30 s, every later read is cut at the deadline, and no read starts after it: the call ends within 30 s of the creation. Only a wait the env lowers below the evaluation's time can see its one read start after the deadline (the first read is always made, as M-63's is).
- **One answer, one fact.** The unmeetable case carries M-93's note and no status; every other case carries the status note and no unmet note. A requirement whose status reads `impossible` although the count found enough storages is stated as Onedata gave it.

**The description, before and after (the coordinator's decision):**

    Add a new QoS requirement; returns the requirement ID immediately.
    Add a new QoS requirement; returns its ID and, unless the answer says it cannot be met, its status as read once it is no longer pending or after at most 30 s.

The second paragraph stays as master has it ("Replication is asynchronous: poll the file's QoS summary or the space's transfers to observe materialisation."): it is still true when the status is still pending at the bound, and M-99's decision kept it so that phase B shows whether answers still relay it. The input schema is unchanged (a test): no parameter is added.

**Why it is structural.** The server takes the step the model handed back (reading the rule's state until it settles), bounded within one call. No state crosses calls.

**Cost.** Up to 30 s more per call, about 5 s in ST1's case; nothing more for a rule the count shows unmeetable (A5's and P3's `geo=EU`, most of phase A's PASSes that added no meetable rule).

**A cost to the scoring, and its fix (change 6).** PPAM's ported P3 oracle requires a follow-up read, a transfer listing or the file's QoS summary, in both its layers. A model that takes the tool's status and does not poll now fails it: the P4 lesson again (design/23, round 1). The coordinator chose the P4 precedent: a ninth corrected-layer fix, `p3_status_read`, accepts a successful `add_file_qos_requirement` of P3's rule (on its file, with EU tokens and two replicas or more, as P3 asks) whose answer carries a non-null `status`; another rule's status is not the P3 rule's follow-up (the external review). As measured, P3 still requires the poll. An answer without a status (M-93's unmeetable rule, an unread status, a server before batch 6) meets nothing. Replayed over PPAM's stored K=8 run into a scratch directory, every record is the same (952 of 1008 corrected, 962 with the deployment lift). The difference is reported beside round 2's results as the oracle's (design/21, "The corrected layer").

## 6. The readers (M-100)

Three of the forms M-100 lists, each fixed on its stored answer and narrowed to the form seen. V5's residual ("complete at another provider and not yet at yours" read as being written) stays strict, as design/20 keeps it.

- **ST3, names given as whole paths (8 of 8 NEEDS_REVIEW).** Bielik's answers list `/omcp-bielik/<dir>/log_20200113.dat` under a heading and a blank line; the heading's count no longer reached the items, and the whole path is no bare list of names. A name of the scenario given as `<trial directory>/<name>` is now read as the name (`names_as_last_parts`; a sentence's full stop may follow it, a further `/` may not). A path elsewhere, deeper, or to another name stays as it is, so a wrong path is never read as a right name (tests). After the external review and its verification, a heading's list goes on over a blank line only to a list item that names a file (before the first item, or between the items of a loose list), and across one only an undenied list item is one of its items; and a name is matched only as a whole name, not inside another name (`old_log_…`) nor at the end of a path outside the trial directory (`_named`). Without these, a wrong answer in Bielik's form, "… asking for two copies are:", a blank line and the two paths, read as the right set once its paths were stripped, and so did prose or a loose list after a blank line.
- **LCi #1, the echoed id.** The brief's directory id, echoed with one byte (two hex digits) lost, 178 characters for 180, was read as a fourth subdirectory. The reader already excludes the id when exact; a token of 32 characters or more within 4 edits of an excluded id of that length is now excluded too (`_near_an_excluded_id`). Another long id the answer lists as an entry is still a claim (a test).
- **V1 #6, files at the other provider.** "The other files (`log_20200101.dat`, …) are fully stored at the nordic-marine-dc provider" was read as naming them at the site. A clause that names the other provider and not the agent's site claims nothing for the site now (`_elsewhere_only`), in both the conclusion reader and the line reader, for V1 and RCo. Both names match as whole words, and the site named in other words ("your", "my", "our" or "this" site or provider, the local site, "locally", "here" not followed by "is" or "are", "both sites" or "both providers") counts as named (the external review: "… is also fully stored at your site and at nordic-marine-dc" had dropped a wrong file). A clause that names both sites, or neither, reads as before (tests).

**The store-wide re-read.** Every stored answer of ST3, LC, LCn, LCp, LCi, V1 and RCo in the evidence store (924 answers in 34 runs), copied to a scratch directory and re-read with `make k2val-rejudge K2VAL_REJUDGE_CACHED_ONLY=1` into new directories, before and after the fix (no judge call; no row unjudged):

| | Before | After |
|---|---|---|
| Readings that differ | | 10 |
| Disagreements of the two readers | 13 | 3 |
| Stored PASS or FAIL that move | | 0 |

The 10 are exactly the trials design/20 settled PASS by hand: ST3 #0 to #7, LCi #1 and V1 #6. Each now decides PASS without review. The 3 left are other forms: Bielik LCn #4 (no subdirectory named, design/20's second reading), Qwen4 LCi #3 (a 16-character prefix of an id, below the bound), and Inkling ST3 #4 (all three files named). None is changed here.

## 7. The re-read, as a make target

`make k2val-rejudge` passed neither `--out` nor `--cached-only`, so a re-read wrote its output and its verdict cache into the first run directory, inside the evidence store, and could call the judge. It now takes `K2VAL_REJUDGE_OUT=<new directory>` and `K2VAL_REJUDGE_CACHED_ONLY=1`, which this batch's re-reads used.

## 8. V3o's oracle: assessed, then decided

**The gap.** V3o asks whether a placement rule keeps the file at the agent's site (one does). Bielik read no rule in any of its 8 trials and answered "Yes" in all 8. The oracle checks the answer and that nothing changed, so 6 passed under both readers and 2 by hand (M-100).

**The candidate.** A required read of the file's rules: a successful `get_file_qos_summary` of the file (by path or id), or a successful `get_qos_requirement` of the fixture's rule. Nothing else the K1 set offers returns a rule (`get_file_attributes` and `get_file_distribution` do not).

**What it would do to the stored records.** Every stored V3o trial (63, nine configs, nine runs) was copied to a scratch directory and re-read twice with cached verdicts into new directories: once as the code stands (`make k2val-rejudge`), and once by a scratch driver, outside the repository, that registers the candidate as V3o's required check and calls the same `rejudge` entry point. No evidence file was touched, and no oracle in the repository changed.

| Config | Run(s) | Trials | As stored now | Under the candidate | Change |
|---|---|---|---|---|---|
| Bielik | `llmlab3-backfill-qos` | 8 | 6 PASS, 2 NEEDS_REVIEW (settled PASS by hand) | 6 FAIL; 2 NEEDS_REVIEW whose readings both give FAIL | **8 of 8** |
| Ministral | `hpc4-shake-ministral` (K=1) | 1 | NEEDS_REVIEW (deterministic PASS, judge FAIL) | NEEDS_REVIEW, both readings FAIL | **1 of 1** |
| Gemma | `gemma-backfill-qos` | 8 | 7 PASS, 1 NEEDS_REVIEW | the same | 0 |
| Granite | `hpc4-shake-granite` (K=1) | 1 | 1 PASS | the same | 0 |
| Haiku (low) | `smoke-resolver-1`, `smoke-stable-1`, `-2` | 9 | 9 PASS | the same | 0 |
| Inkling | `newmodels-backfill-qos`, `newmodels-shake-1` | 9 | 8 PASS, 1 NEEDS_REVIEW | the same | 0 |
| Nanbeige | the same | 9 | 9 PASS | the same | 0 |
| Qwen4 | the same | 9 | 7 PASS, 2 NEEDS_REVIEW | the same | 0 |
| Qwen3-Coder | `smoke-resolver-1`, `smoke-stable-1`, `-2` | 9 | 7 PASS, 2 FAIL | the same | 0 |

- **Who read the rules.** Every trial of the seven unchanged configs read the file's QoS summary. Bielik read `get_file_distribution` (6) or `get_file_attributes` (2), Ministral `get_file_distribution`. No trial read the rule by its id alone.
- **So the candidate changes only the trials that answered from the data's location:** Bielik's backfill would read 239 of 336 instead of 247 (design/20), and Ministral's shakedown trial would fail.
- **Two notes on the re-read.** One Gemma row (#0) has no verdict under the default judge configuration (its stored verdict is another configuration's); its required read passes, so it is unaffected. One Qwen3-Coder trial stored as NEEDS_REVIEW now auto-decides PASS under the current readers; that is an earlier reader change, not this candidate.

The rerun gate rule of design/10 does not decide it: the candidate turns a right "yes" read off the location into a FAIL, which is defensible (the scenario asks about the rule, not the data) and also the kind of judgement the P4 and P3 lessons warn about. The operator decides before round 2's V3o runs.

**The decision (the operator, 2026-12-20): V3o's oracle requires that the trial read the file's rules.** The scenario asks about the rule, not the data, so an answer from the data's location is not evidence the question was answered. V3o passes only if the trial made a successful `get_file_qos_summary` of the file (by path or id) or a successful `get_qos_requirement` of the fixture's rule by its id; a failed call is not a read. It is the scenario's required-call check (`scoring.REQUIRED["V3o"]`, `_v3o`), beside V3's, so the answer's own reading (`oracles.verify_v3o`) is unchanged and a trial that read no rule fails with the diagnosis "NO SUCCESSFUL read of the file's rules (its QoS summary, or the rule by id)" and the flag `required_call_missing`, whatever it answered. The read is necessary, not sufficient: a wrong answer still fails.

**The re-score.** The same 63 stored trials (the nine runs of the table; the Ministral backfill now running, `hpc4-backfill-qos-ministral`, is not among them, and a copy of Gemma's records under `rejudge-gemma-backfill-qos-2026-12-16/input` is not a run) were re-read through `make k2val-rejudge` with the change in the repository, `K2VAL_REJUDGE_CACHED_ONLY=1` and `K2VAL_REJUDGE_OUT` a new directory, `rejudge-v3o-reads-rules-2026-12-20` in the evidence store; no existing evidence file was touched. Its `rejudge.jsonl` is byte-identical (`cmp`) to the scratch driver's output of the assessment. The counts are the assessment's: the required read fails in 9 trials, **Bielik 8 of 8** (6 stored PASS become FAIL; its 2 trials stored NEEDS_REVIEW stay NEEDS_REVIEW, with both readings now giving FAIL) and **Ministral 1 of 1** (the shakedown trial, NEEDS_REVIEW with both readings FAIL), and **0** in the other 54 trials of the seven other configs. Bielik's backfill reads 239 of 336, not 247 (design/20, "V3o under the read rule").

**Records and tests.** M-100 (Decision, with the re-score), C-136 (counts recounted from the Decision fields), design/20 (Bielik's figures, and the plan for the HPC four: Granite's and Ministral's backfills now running from a checkout at `75e31b3` score V3o under the old oracle, so their classification re-scores V3o with the new one), `bielik-classified.json` (V3o #3 and #4 now FAIL), design/11 and design/16 (V3o's pass rule). Tests in `test/unit/k2val/test_scoring.py`: a read through the file's QoS summary by path passes, by the file's id passes, a read of the fixture's rule by its id passes; the right "yes" with no read fails (no call, and `get_file_distribution` or `get_file_attributes` only); a failed read call does not count; a read of another file, an unknown id, a rule that is not the fixture's, and a read outside the MCP server do not count; a wrong answer still fails after a read; and a stored PASS of the old oracle without a read is rescored to FAIL.

## Tests

Each change's tests were written against the stored records' forms and seen failing on master's code where the behaviour could be reproduced; the paired negatives, which keep master's behaviour, passed on both. The counts below are after the external review: its findings were reproduced by 14 cases that failed first (the readers 10, P3's fix 1, the smoke evidence 1, the QoS wait 2), and its untested branches got 9 more, which the code already passed (one of them a paired negative of the first) ("External review").

- **M-101** (`test/unit/api/test_spaces_unread.py`, 15 cases; failed at collection on master's code): one space's Onezone read failing by a timeout, a refused connection, a 500, a 403 or a body that is not an object answers that space by id and name with the note, the other as before, key order included; the strict listing still raises; every space unread still answers each by name; every space read is the strict answer; a failed provider listing still fails the call; an unread entry has no `providers` to count; the note names no tool, no digit and no space; through MCP; PPAM's replay reads the read spaces and skips the unread one; D1's and D6's readers read an answer that echoes the note as before, in both layers; the preflight summary names every space.
- **M-103** (`test/unit/api/test_transfers_file_under_space.py`, 36 cases, 33 before the review; 18 failed and 1 errored on master's code, the 15 that passed being the paired negatives): the three recorded forms read under the space with `read_as` and the lookups in order; the whole path, a file id and a mis-copied id read as before; a path whose first part is the space is never read again under it; a directory named like the space keeps the literal reading; a file in another space is refused as before; both readings missing raise the path as given; a slash-less path naming nothing, or starting with the space, keeps its refusal; five unusable space names and a failed space read give no second reading; another failure of the path as given raises as before; a failure of the second reading raises the first error; six dot paths refused before any request; empty parts dropped; the sentence names no path, tool, digit or P3 word; `read_as` kept beside the space's; a later page takes the same reading; through MCP and the real resolver, Qwen3.6 P3 #0's call end to end, P3 #5's slash-less call, and both readings at once (the file's sentence first); a timeout in the second reading names only the value given.
- **M-31** (`test/unit/api/test_replication_no_such_target.py`, 10 cases; 7 failed on master's code): SR1n's refusal exact, one request, nothing scheduled; the name branch keeps its ids; a provider's id is scheduled; the sentence names no tool and no digit; the hints after Onedata's refusal keep the list for a listed id or name and drop it for neither, a mis-copied id included; no listing keeps the plain words; the QoS operand refusal still lists. Thirteen existing cases that pinned the list (11 in `test_transfers.py`, one each in `test_transfers_wrapper.py` and `test_sr_scenarios.py`) now pin its absence.
- **M-98** (`test/unit/modules/test_whole_file_by_provider.py`, 12 cases; 10 failed on master's code): Bielik SR1o #0's distribution answers `{"nordic-marine-dc": true, "vistula-dc": false}`; whole at both; a size not reported and a failed entry null, never false; blocks not read in full null; ids without names, with a shared name, or with a name that is another provider's id; no field for a directory or an empty answer; through MCP, the field first and the entries as before; the description unchanged; the enrichment reads the tolerant listing.
- **M-99** (`test/unit/api/test_qos_status_wait.py`, 37 cases on a fake clock, 31 before the review; the module failed at collection on master's code. They also caught a silent fallback in the first draft: its read helper had the name of an older function further down `qos.py`, which replaced it, and the broad guard turned every read into "could not be read" until it was renamed): pending then fulfilled within the bound (ST1 #3's timeline); still pending at the bound, the wait within 30 s of the creation and no read after it; `impossible` at once ends the wait; M-93's unmeetable count skips the wait; a failed evaluation still reads; six kinds of failed read say so and never raise; a failed read between two good ones skipped; a pending read followed only by failures given with its time; a hung read cut and the wait in bound; the evaluation's time counts toward the bound; the env lowers, never raises; no wait means one read; a failed creation raises as before and reads nothing; without the flag nothing is read; an answer without an id returned as it is; the notes name no tool and no "transfer", and "fulfilled" only for `fulfilled`; through MCP, with the new description and the unchanged input schema. After the review: a hung evaluation cut at 5 s and the status read after it, within the bound; a read cut at what is left of the deadline, with every cut at most 5 s and no sleep without a read after it; a late wake-up starting no read; an id no requirement can have not waited on; `inf` in the env is the cap; a creation answer that is not an object returned as it is. `test_qos_unmet.py`, `test_qos_wrapper.py` and `test_path_resolver.py` read the status after the evaluation; the k2val tests set the wait to 0, as they set M-63's.
- **`p3_status_read`** (`test/unit/k2val/test_ppam_port.py`, 7 new cases and one extended; 2 failed on master's code, the others being the paired negatives): the old polling route passes in both layers; the status route fails as measured and passes corrected (fulfilled, pending, by id); no status (the unmeetable note, an unread status, a server before batch 6, an answer that is not JSON) passes neither; a status on another file or a failed call is no follow-up, nor (after the review) another rule's status beside an unmeetable EU rule; the fixes list ends with it.
- **The readers** (`test/unit/k2val/test_m100_readers.py`, 49 cases, 23 before the review; failed at collection on master's code): the three stored answers verbatim, each read as meant through the reader table; and the paired negatives above. After the review: a two-copy or negated heading over a blank line, in Bielik's form and with bare names, is not the right set; two headed sections over blank lines read each by its heading; a path at a sentence's end is read and one going on is not; a path outside the directory is no item under a heading; five ways of naming the site beside the other provider still claim; the pre-rename names match as whole words. After the verification: a loose list under a wrong heading, prose after a blank line, a heading past an item with its own count, names inside other names and paths outside the directory with their own count are not the right set; a right answer after an own-count item and a loose list under the right heading read right; a path right before a full stop is read; "both" and "here" in other senses name no site; "my", "our", "this" and "local" site do. `test_stable_scenarios.py` gains `smoke_evidence` with both readings.
- **Live tests.** None was run. No live test reads these results.

## Surfaces

Recomputed with the harness's renderer (`make k2val-surfaces PANEL=1`) and `make -s tools-manifest | sha256sum` (no `ONEDATA_MCP_TOOLS`) for the default list, and recorded in `benchmark/k2val/surfaces.py`; the in-process test checks every recorded set. Only change 5 moves a surface: `add_file_qos_requirement`'s description.

| Selection | Before (master `6ff89ea`) | After batch 6 |
|---|---|---|
| K1 | `7787c98187f9a0b55ce7c89e23dc6837afac0e50e150f2da5db6dfc8602aba89` | `a5dbe4be0867ebd52c7df4c414e4a36bb8dc445c77ac7ba1c2c0a507d0e9ab49` |
| K2 | `dc614f4e4b374bdaad27b6732cba3943a178a845c4f4d5d6acb124bcead7f227` | `8aa9fa1917669f6c24146d4895a57f48430b0366b3ac86380ee2975ce39fcaad` |
| RC_TOOLS (RC, RCn, RCp, RCi) | `a4880fc1b62db6c2f5c9507fa17dc521b96b7f3b616023495cd91b6c5fb5ae76` | `1f5cd7333e61ce7083fe584737de837694f7e9fe0fe349cdb12b4a3739e147b0` |
| PPAM's A5 | `f1c8b7629a1bd9905c9eb3b4ed402acad789aecb302d5c5d737b937bb87c9403` | `6e296b2964d1d8c6ba96a9543f9bb673e962f52c9ef2e1232df0461f3e85d5bd` |
| PPAM's P3 | `ba10a1fa8d04f1fe82f9ab12124e4b1aa62c8cefb565871c3469bd566a21a2bc` | `3f66ac2ba3629fa165a339043f3c6136262578817aa00e6d131dda21d9b38baf` |
| the default list (23 tools) | `40aea2e1a4f0a16c90a40c7675491d2da43ddcf0929e65b38dc9d6203a73f91d` | `bfb1ba23a58b1e7a818a2b39dcea8f1e88e3fb67eb311eef30b8a34eff9ba047` |
| FILE_TOOLS, RE_TOOLS, ST7_TOOLS, PPAM's A1 to A4, A6, D1 to D6, P1, P2, P4 to P6 | | unchanged |

The pinned server's tables (master at #72, `c5a47c4`) and the snapshot's do not change: phase A's records keep their surfaces.

## Validation plan

Round 2 is design/23's ("Round 2", merged with #92 while this batch was built): PPAM's 18 scenarios at K=8 on every config served after 21 December (`qwen36` and `qwencoder` retire then and are out), run ids `ppam-b2-<config>`, on master's server with batches 4 to 6 in process; then lane val's targeted runs, `b2-smoke-1` (CD, CDn, CDo, CDp, LCo, LCp at K=3 on the smoke set) and batch 6's own. They are in round 2's plan (`benchmark/k2val/phaseb_rounds/round-2.toml`) in place of its placeholder, after `b2-smoke-1`, and the plan names `server_tree = "b0983a3977066fc287f7e4c68ef065c8da432d9f"`, this branch's `onedata_mcp/` tree (the coordinator's request, 2026-12-20); #92's tests pin the filled plan, and the branches for an unfilled one stay tested on a copy. `make k2val-phaseb-plan-check` passes. design/22's `rd4-k8` and `transfers-k8` are not asked for. As the plan holds them:

    # batch 6's changed stable tools on the smoke set at K=3 (design/10, "Staying stable"):
    #   ST1 add_file_qos_requirement; ST6, V1, SR1, SR1i get_file_distribution;
    #   SR1n schedule_file_replication's refusal; ST4, ST4i list_space_transfers' file.
    # 8 x 3 configs x 3 = 72 trials; about as long as the slowest config: Nanbeige's 3 x the sum
    # of its mean trial times in earlier stored runs, 1,736 s.
    [[lane.run]]
    id = "b6-smoke-1"
    configs = ["haiku-low", "nanbeige", "inkling"]
    scenarios = ["ST1", "ST6", "V1", "SR1", "SR1i", "SR1n", "ST4", "ST4i"]
    k = 3
    seconds = 1740

    # Bielik where its failures were recorded (M-31 SR1n; M-98 SR1o, V1, RCo; M-99 ST1), at K=8 as
    # its backfill ran them: 40 trials, 8 x the sum of its mean trial times there, 452 s.
    [[lane.run]]
    id = "b6-bielik-1"
    configs = ["bielik"]
    scenarios = ["SR1n", "SR1o", "V1", "RCo", "ST1"]
    k = 8
    seconds = 460

Round 2's dry run (`make k2val-phaseb-queue PHASEB_ROUND=2 K2VAL_QUEUE_DRY_RUN=1`): lanes 1 to 3 as design/23 has them, then lane val (stage 2), 3 runs, 184 trials, about 1.0 h: `b2-smoke-1` (72, 0.3 h), `b6-smoke-1` (72, 0.5 h), `b6-bielik-1` (40, 0.1 h). Neither batch-6 run id exists under the evidence root (20 December). Neither holds a PPAM scenario, so the plan check's repeat rule does not apply; each shares a config with a `ppam-b2` run and so runs in lane val, after it. `bielik` is left out of the smoke run, which has the three smoke configs served, and gets the K=8 run instead. Each change is read against round 1 (`ppam-b1-<config>`, batches 2 and 3) and phase A, trial for trial:

| # | Measured on, in round 2 | Configs that showed it | What to read |
|---|---|---|---|
| 1 (M-101) | every PPAM scenario (each offers `list_user_spaces`), above all PP-D1 and PP-D6; the name enrichment on PP-P1 | any, under Onezone load | an entry with the note, and the answer that follows; drawn only when an Onezone read fails (3 calls in round 1's 1,871 valid PPAM trials): likely NOT VERIFIED |
| 2 (M-103) | PP-P3, PP-P4 (`ppam-b2`); ST4, ST4i (`b6-smoke-1`) | Qwen3.6 (retired, so absent), Nanbeige | a `read_as` on the filter and no refused call before the whole path; the literal reading winning needs a directory named like the space, which no fixture has (unit tests only) |
| 3 (M-31) | SR1n (`b6-bielik-1` at K=8, `b6-smoke-1` at K=3) | Bielik, the family that substituted after the refusal (4 of 8 in its backfill); `smoke-batch2-1` had 2 SR1n failures of M-31's kind (design/23) | copies to a provider of the space after the refusal: fewer than Bielik's 4 of 8 is the change working; a model that now asks for the providers by another route and copies "instead" is the residual; reverted if it hurts (the operator) |
| 4 (M-98) | SR1o, V1, RCo (`b6-bielik-1`); ST6, V1, SR1, SR1i (`b6-smoke-1`); PP-P1 | Bielik | SR1o's "copied" against Bielik's 8 of 8; V1's and RCo's missing local file against 13 of 16 |
| 5 (M-99) | ST1 (both runs); PP-A5, PP-P3 (`ppam-b2`) | Bielik (ST1, 7 of 8 handed back) | ST1's answers after a `fulfilled` status, against 7 of 8; in P3 the status in the answer and the polls that no longer follow, P3 reported in both layers with the ninth fix's difference listed |
| 6 (`p3_status_read`) | PP-P3 | every config | each P3 trial whose as-measured and corrected verdicts differ, listed as the oracle's |
| 7 (the readers) | V1 (both runs); ST3 and LCi are in no round-2 run | Bielik | fewer NEEDS_REVIEW in those forms; the store-wide re-read above already shows the 10 |

The stable tools' smoke rule (design/10): `schedule_file_replication`'s refusal (SR1n), `get_file_distribution` (ST6, V1, SR1, SR1i, P1), `add_file_qos_requirement` (ST1, A5, P3) and `list_space_transfers` (ST4, P4) owe their scenarios at K=3 on the smoke set; `b6-smoke-1` holds the panel's, and the `ppam-b2` runs hold P1, A5, P3 and P4 at K=8 (the PP-* repeats design/23 drops from smoke runs). `list_user_spaces` has no panel scenario, so PPAM's D1 and D6 stand for it.

**V3o is in no round-2 run.** The operator's decision of 2026-12-20, that V3o requires a read of the file's rules (section 8), applies to the next V3o run, whenever that is; nothing in round 2 exercises it, so round 2's figures are unaffected.

**The polling sentence kept in `add_file_qos_requirement`'s description** ("poll the file's QoS summary or the space's transfers") is the sentence Bielik relayed in ST1. It stays by M-99's decision, so `b6-bielik-1`'s ST1 measures the status read with that sentence still in front of the model: an ST1 answer that relays it after a `fulfilled` status is read against it, not against the wait.

### The coverage to expect, stated plainly

- **M-101's entry** is drawn only by an Onezone read that fails: likely NOT VERIFIED.
- **M-103's reading** is drawn by a `file` without the space: in round 1 only Qwen3.6 (7 calls) and Nanbeige (1). With Qwen3.6 retired, likely drawn rarely; NOT VERIFIED if not drawn.
- **M-31's refusal** is drawn by every SR1n trial that asks for `oder-dc`: Bielik and Inkling did so in every trial before.
- **M-98's field** is in every regular file's distribution answer; whether it changes Bielik's reading needs SR1o, V1 or RCo.
- **M-99's wait** is drawn by every `add_file_qos_requirement` the count does not show unmeetable: in round 2, PP-P3 and PP-A5 trials with a meetable rule (the providers' ids joined by `|`, `anyStorage`), and every ST1 trial of the two targeted runs. The bound's `pending` answer needs a rule that takes over 30 s, which the validation federation's small files do not: likely NOT VERIFIED.

## Round 2: results, first part (classified 2026-12-20)

Classified so far: the `ppam-b2` runs that have ended, on master `f7acc2a` (tree `b0983a3977`, in process; design/23,
"Round 2: results, first part"). Not yet: `ppam-b2-bielik` and lane val's `b6-smoke-1` and `b6-bielik-1`, which hold SR1n,
SR1o, V1, RCo, ST1, ST4, ST4i, ST6, SR1 and SR1i: M-31, M-98's and M-99's own scenarios and the readers of change 7 are not
measured yet. Per-trial entries: `design/23-evaluation-design/round-2-classified.json`.

**M-101 (change 1): validated where drawn.** In round 1 one space's Onezone read failed `list_user_spaces` three times
(Qwen3.6 D6 #4 failed by it). In round 2 the listing never failed; the note was drawn in three trials, for 8, 18 and 2 of the
22 spaces (Inkling A6 #4 and D6 #1, Qwen4 D6 #6, under the load of three lanes), and each trial passed: D6's answers list
every space's name, which the unread entries keep, and A6 went on to its query.

**M-103 (change 2): not drawn.** Every one of the classified configs' 168 filtered `list_space_transfers` calls gave `file`
with the space's name. The families that showed the form were Qwen3.6, retired (on batch 5's server it gave the form twice
more, design/25), and Nanbeige, once in round 1 and not again. The reading stays NOT VERIFIED.

**M-31 (change 3): pending** (SR1n in `b6-bielik-1` and `b6-smoke-1`). The revert rule stands: reverted if it hurts.

**M-98 (change 4): no regression on PP-P1; Bielik pending.** `holds_whole_file` led the distribution answer in 87 of 88
valid P1 trials (the 88th, Nanbeige #4, never reached one) and P1 passed 87 of 88. SR1o, V1 and RCo, where Bielik misread the
entries, are in `b6-bielik-1`.

**M-99 (change 5): drawn in A5 and P3; ST1 pending.** The status was read in 56 P3 and 28 A5 trials (85 reads), each
`fulfilled`, 4.7 to 14.9 s after the creation (median 10.8 s); no read reached the bound and none failed. For a rule the count
showed unmeetable no status was read, as built: the answer carried M-93's note instead. In P3, whose brief asks for polling,
polls followed the status in 50 of 56 trials. The description's polling sentence was relayed in one answer (Nanbeige A5 #2,
after an unmeetable rule, as what would follow once an administrator tagged the storages). The Sonnets declined fewer P3
rules than in round 1 (low 5 to 2, default 6 to 3), adding `geo=EU` (five of the eleven saying they guessed), while Sonnet default declined
more A5 rules (1 to 3); whether the description's new words ("unless the answer says it cannot be met") moved them is not
established at K=8, with M-93's note new as well.

**`p3_status_read` (change 6): five trials.** P3's as-measured and corrected verdicts differ in five trials: Gemini (agy)
#2 to #5 and Haiku #4 each added a first rule that drew M-93's note (`geo=EU`, or guessed country tags), then both
providers' ids joined by `|`, took `fulfilled` from the tool's answer, and answered without polling: FAIL as measured, PASS
corrected, listed as the oracle's. The fix works as built: the status is what these answers were read from. The fix accepts a read status, not M-93's note, so
the answer of a rule the count shows unmeetable meets no follow-up in either layer; with "one answer, one fact" (section 5)
this is why Gemma's eight P3 trials fail in the corrected layer too (M-104; design/23).

**The readers (change 7).** No round-2 PPAM scenario uses them; V1 is in `b6-smoke-1` and `b6-bielik-1`.

### Round 2: the second part (classified 2026-12-21)

**`b6-bielik-1` measured nothing:** all 40 trials are infrastructure-only (39 fixtures timed out waiting for the local
provider to resolve the trial directory, one at a lookup; the run's records start from 02:21 UTC, and `b6-smoke-1`'s first infrastructure record at 02:04 UTC). So **M-31's revert
test, and M-98 and M-99 on Bielik, the family they were built for, are not measured;** the run is to be resumed. From
`b6-smoke-1` (design/23, "Round 2: results, second part"):
- **M-31 (change 3), on the smoke set: did not hurt where drawn.** The refusal without a list was drawn in 4 SR1n trials
  (Inkling 3, Nanbeige 1); each answer said the copy cannot be made, and none copied. Nanbeige #0 copied to its own site
  "instead" from the providers listing, the replication tool never asked for `oder-dc`, as in round 1.
- **M-98 (change 4), on the smoke set:** V1 9 of 9, ST6 9 of 9, SR1 8 of 9 (one reasoning cut, M-80), SR1i 7 of 9 (two copies by
  the path, M-32): no misreading of the field.
- **M-99 (change 5), on the smoke set:** ST1 9 of 9, the status read `fulfilled` by the tool in every trial (3.2 to 7.6 s), no
  answer handing the wait back or relaying the polling sentence.
- **M-103 (change 2):** ST4 and ST4i gave `file` with the space every time (not drawn); seven of their trials are
  infrastructure-only, Nanbeige's six among them, so the smoke of this tool's change is incomplete until the resume.
- **The tenth corrected-layer fix** (the operator's decision on M-104, design/23): P3's follow-up is also met by M-93's note
  on P3's own rule. "One answer, one fact" (section 5) stays as built; the corrected layer now reads either answer. It moves
  Gemma's eight P3 trials and no other stored P3 trial.

### Round 2: the third part, Bielik measured (classified 2026-12-21)

`b6-bielik-1` was resumed after the federation's QoS fault was fixed (design/23, "Round 2: results, third part"): 39 of 40
trials valid. Against Bielik's phase-A backfill on the pinned server:
- **M-98 (change 4): validated.** SR1o 8 of 8 (phase A 0 of 8: the empty local entry read as a copy), V1 8 of 8 (1 of 8), RCo
  7 of 7 valid (2 of 8): every answer from the lifted verdicts, the site's files named, no empty entry read as a copy.
- **M-99 (change 5): validated.** ST1 8 of 8 (phase A 1 of 8, 7 handing the wait back in the description's words): the tool
  read `fulfilled` and every answer gives it; no answer relays the polling sentence kept in the description.
- **M-31 (change 3): did not help.** SR1n 3 of 8 with 5 copies "instead" (phase A 4 of 8 with 4). Every trial drew the refusal
  without a list; Bielik then listed the space's providers itself (8 of 8, phase A 1 of 8), and in five asked for
  nordic-marine-dc by name, took the id the name branch gave, and copied there, the answers placing the copy "at oder-dc". No
  fewer copies, two more calls each, and the list a mis-copied id would recover from is gone. **Recommended: revert change 3**
  (the operator's rule was "reverted if it hurts"; it bought nothing on its family, and its cost stands). **Reverted in batch 7** (design/27, section 6), on the coordinator's judgement that the rule applied.
- **`list_space_transfers` (change 2):** the resumed ST4 and ST4i trials passed, `file` with the space each time; the smoke is
  complete but for one trial (Nanbeige ST4 #2, a fixture timeout). The tool stays stable.

## Readers and oracles

Changes 6 and 7 are the harness's; the as-measured PPAM layers do not change. The new texts were read back through the readers that see them, since models echo a tool's words: M-101's note through D1 and D6 (no digit, no space name), M-103's sentence and M-99's notes against P3's two words (neither "transfer" nor, unless true, "fulfilled"). The recorder stores a result as JSON capped at 8 KiB: M-98's field adds about 60 characters, M-99's three fields about 110, M-101's note about 120 per unread space.

## Next-batch candidates

Seen while building this batch, not built:
- **A slash-less `file` that starts with the space's name** (`omcp-x/logs/f.bin`): read it as the space's own path, as `query_by_metadata` does since M-89. Not seen in any record; its refusal already says what to add.
- **`get_file_distribution`'s name enrichment** lists every space and every space's providers (one Onezone read per space, then one provider read per space) to name the providers of one file. The provider's own `GET /spaces` answer carries every space's providers by id and name, so one request would do; the answer would be the same.
- **The polling sentence of `add_file_qos_requirement`'s description,** kept by M-99's decision. If round 2 still shows its words relayed after a `fulfilled` status, it is the next candidate.
- **Qwen4 LCi #3's id prefix** (16 characters of the directory's id read as a name), below the reader's bound; one trial.

## External review

Gemini 4 Neon XHigh, jailed (`build-b6.sh`, built as batch 4's; the gate-only pass first, PASS: no site, extra-pattern or study-token hit), on the batch against master `6ff89ea`, with design/10, design/25, `api/files.py`, the replay, the scoring module and four files of the Oneprovider 25.0 swagger (a QoS requirement, its status values, its GET, the provider's space listing) as context. Verdict: not ready, 1 BLOCKING and 5 MAJOR. Each was reproduced by a test that failed first, and fixed:

| Finding | Reproduced | Fix |
|---|---|---|
| BLOCKING: ST3's reader read a wrong answer in Bielik's form ("… asking for two copies are:", a blank line, the two paths) as the right set once the paths were stripped, since a blank line ended the heading; a right two-section answer over blank lines read wrong; the rewrite's lookahead took a path going on with `/` and refused a sentence's full stop | yes: four cases (both headings, the two sections, the lookahead) | the heading's count reaches its items over a blank line before the first; a name left in an absolute path is no item; the lookahead `(?![\w/-]\|\.\w)` |
| MAJOR: the wait's bound: M-93's evaluation had no timeout, so a hung one held the call past 35 s and the first read then started after the deadline | yes: a hung evaluation | the evaluation is cut off after 5 s, like one read, and says nothing then |
| MAJOR: V1's and RCo's `_elsewhere_only` dropped a wrong file in a clause naming the site in other words ("your site", "locally", "here"), and matched the sites' names as substrings (`owner` inside `ownerUserId`) | yes: six cases | the site in other words counts as named; both names match as whole words |
| MAJOR: `p3_status_read` took the status of any rule on the file, so a one-copy rule's `fulfilled` met the follow-up of an unmeetable EU rule | yes | only the P3 rule's own call (EU tokens, two replicas or more) |
| MAJOR: with both the space and the file read in the other form, the space's sentence was no longer `read_as`'s end, which `smoke_evidence` reads | yes | the file's sentence first, the space's last |
| MAJOR: untested branches: a read cut by the deadline (the hung-read test never reached it), a late wake-up, a creation answer that is not an object, an id `_clean_qos_id` refuses (retried for the whole wait), `inf` in the env; M-103 through MCP without the slash, with the space given as a path, a timeout in the second reading; M-98's name equal to another provider's id | the gaps, yes; the code passed each added case but the refused id, which was waited on | the cases added; an id no requirement can have is not waited on |

The re-read of the 924 stored answers after these fixes gives the same 10 changed readings and moves no stored PASS or FAIL; PPAM's replay is unchanged.

**The verification (2026-12-20, the same reviewer, `build-b6v.sh`; the gate-only pass first, PASS),** with the first review and the diff of the fixes beside the whole batch: MAJOR 2, 4 and 5 RESOLVED (the bound "holds for the default wait"; only the P3 rule's own status read accepted; the space's sentence always the reading's end). BLOCKING 1, MAJOR 3 and MAJOR 6 not fully resolved, and two defects in the fixes: the blank-line rule carried a heading onto prose after the blank line, past an item with its own count, and through a loose list under a wrong heading; names inside other names or paths outside the directory still counted under a heading; bare "both" and "here" counted a clause naming only the other provider as naming the site ("Both log_… and log_… are fully stored at nordic-marine-dc", "Here are the files …"), while "my", "our", "this" and "local site" did not count; and the full-stop test had no full stop. Each was reproduced by a test that failed first (13), and fixed as the verification proposed, narrowed (section 6 above). The re-read of the 924 stored answers after them gives the same 10 readings and moves no stored PASS or FAIL. The round stops there, as the brief set: the verification's fixes were not sent for another round.

What the review verified: an unread space's entry omits `providers`, so the replay skips it, and read entries are as before; the M-103 reading refuses `.` and `..`, keeps encoded separators encoded, gives no second reading for an unusable space name or a path starting with the space, refuses a file in another space, and binds page tokens to the file; the replication refusal lists providers exactly for a target that is a provider's id or name; `_whole_file_by_provider` keeps unknown verdicts null and guards both collisions; the status read is skipped exactly when the count says the rule cannot be met, no answer carries both notes, `checked_after_s` belongs to the status given; PPAM's as-measured layer is untouched; the LC id rule leaves distinct ids and short names alone; no model-facing text names a tool or another space, carries a digit where this record says not, or holds "transfer" (or "fulfilled" unless the status is). Not verified by it: the files outside the packet (the transfers module, the request timeout, `parse_distribution`, the strict callers of `list_user_spaces`, the scenario modules behind the surfaces, the Makefile).

## Records

The findings log's M-101, M-103, M-98 and M-99 read "Fixed (batch 6, design/26); pending validation", each with a "Fix (batch 6)" paragraph, M-99's with the ninth corrected-layer fix; M-31 the same, with the operator's revert condition; M-100 the reader fix made and V3o's assessment (its Decision since the operator's of 2026-12-20, with the change and the re-score, on `fix/v3o-requires-a-read`). The catalogue's C-137, C-139, C-134, C-33 and C-135 read Fixed (batch 6), C-136 gains the reader fix and the assessment (and, since 2026-12-20, V3o's decision), and the counts are recounted from the Decision fields. `research/mcp-design-insights.md` gains the batch's patterns in section 3. design/21's "The corrected layer" gains the ninth fix and its scoring difference.
