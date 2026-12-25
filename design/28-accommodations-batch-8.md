# Accommodations, batch 8: ids cut short, page tokens cut short, two reader fixes

Status: built 2026-12-21 on branch `feat/accommodations-batch-8`, from master `f005e55` (#98, phase A of the HPC two classified), in code, unit tests and records. No model was called, no federation was started or touched, and no live test was run: every change is to an error path or a reader, and each is pinned by unit tests on recorded values. The external review is recorded below ("External review").

**From the HPC two's phase A** (design/20 and design/21, "the HPC four" sections; findings M-108 to M-110). The principle is design/10's "Aim": the server checks a fact or takes a step; model-facing text stays minimal; no parameter is added; no result, refusal or description names another tool; nothing is remembered between calls (`research/mcp-design-insights.md`, sections 3.2 and 3.9). Batches 4 to 7 (design/24 to design/27) set the form.

## The changes

| # | Finding | Tool or area, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-108 (C-144) | `get_qos_requirement`, stable | a structured `404 notFound` for a value shaped like a 38-character Onedata id cut at or after its 32nd character says what the value lacks, and to copy the id again | error hint | unchanged |
| 1 | M-108 | `get_transfer`, stable | the same fact in its not-found hint (32 or 33 characters) and in its shape refusal (34 to 37) | error hint | unchanged |
| 1 | M-108 | `remove_qos_requirement`, stable | the same fact added to its not-found hint, which keeps "removed already" | error hint | unchanged |
| 2 | M-110 (C-146) | `list_children`, stable | when the provider fails on a page token whose own data end part way through, the hint says the token is incomplete, with its length | error hint | unchanged |
| 3 | design/20 (Granite's decisions, 4) | the panel's deterministic readers (harness) | typographic hyphens (U+2010, U+2011, U+2012, U+2212) read as ASCII, PPAM's scenarios excepted | reader | none |
| 4 | design/21 (the HPC four's decisions, 1) | PPAM's corrected layer (harness) | the eleventh fix, `p5_denied_example`: P5's rules are not read from the brief's own example where an answer denies, contrasts or supposes it | corrected layer | none |

Assessed, not built (section 5): M-109's nearest entry, since the shared path resolution computes none. No tool is renamed, and no description, input schema or annotation changes (section "Surfaces"). Changes 1 and 2 change the wording of stable tools' error hints, so each owes a K=3 smoke re-run of the tools' scenarios (design/10, "Staying stable"); both hints are drawn only by a cut value, which the smoke set has never produced, so they are likely NOT VERIFIED there and are measured on the configs that showed each failure ("Validation plan").

## 1. Ids cut short of their `ch…` ending (M-108)

**The finding.** Ministral wrote Onedata's 38-character ids cut to their first 32 characters in 22 calls of 20 trials over its eight phase-A runs; Granite cut provider ids after the `c` of the ending, 33 characters, in 5 calls. Store-wide (2026-12-21) one more config does it: Gemma E4B, in `ppam-master-gemma-e4b` PP-P4 #0, sent 15 different listed transfer ids each cut to 32 characters, and one cut to 17, and never recovered, after `get_transfer`'s general words ("the id may be mis-copied"). After `get_qos_requirement`'s raw 404 Ministral answered that the rule does not exist (ST2 #1, #4).

**The format, from Onedata's source.** The ids of 25.0's transfers, QoS requirements, spaces and providers are datastore keys (cluster-worker's `datastore_key`, at op-worker 25.0's pin `95586a23368b`):
- **A key since 19.02.1:** 16 random bytes in hex (32 characters), "ch", and a 2-byte routing label in hex (`new/0`), 38 characters.
- **A transfer** gets `datastore_key:new()`: `transfer:start` creates its document with no key, and `datastore_model:save` gives it one.
- **A QoS requirement** is made adjacent to its space's id: `qos_entry:create` calls `datastore_key:new_adjacent_to(SpaceId)`, which keeps the space's label (ST2's rule `…checbc` is in the space `…checbc`).
- **A key with no label** is 32 characters: one made before 19.02.1, and one adjacent to such a key. So a requirement of a space whose id has no label has a 32-character id. A 32-character id can be real, and no id is refused for its shape.
- **In the store** every space and provider id Onedata gave (47 distinct) and every `transferId` (1,031 distinct) ends with "ch" and four hex characters (read 2026-12-21).

**The change (`onedata_mcp/utils.py`, `cut_key_fact`).** A value is of the shape when it is 32 hex characters followed by nothing, `c`, `ch`, or `ch` and one to three hex characters: a 38-character id cut at or after its 32nd character. It is judged as sent (the QoS tools strip it first, as they send it stripped), so the stated length is the length of what was sent. The fact:

    This value is 32 characters and does not end with 'ch' and four hex characters, as Onedata's 38-character ids do.

It says nothing of the value being malformed, nor of where it came from: such words were read as a fault in the id the model was given (M-69's history, `research/mcp-design-insights.md` 3.2). It names no tool and holds none of PPAM's P3 and P5 keywords (a test). The claim is scoped to 38-character ids, which is true of every key `datastore_key` writes with a label; it says nothing of 32-character keys, which can be real.

**Where it is used.** Only after Onedata has answered that nothing has the id, or where the value can be no transfer id at all:
- **`get_qos_requirement`** (`api/qos.py`; `copied_id=True` from the MCP tool only). A structured `404 notFound` for a value of the shape:

      No QoS requirement has the id '77be68849074d249356c5132c45c40c8'. This value is 32 characters and does not end with 'ch' and four hex characters, as Onedata's 38-character ids do. Copy the id exactly as it was given to you or as an earlier answer showed it. [Onedata's own message]

  The copy-again sentence is `get_transfer`'s (M-68), after which Ministral sent the whole id. Any other answer, and any other value, passes on as before (the raw 404); so does every answer to the API's other callers (the status wait, the summary's records, the benchmark), which pass ids Onedata gave them.
- **`get_transfer`** (`api/transfers.py`, `copied_id=True`). A structured `404 notFound` for 32 or 33 characters:

      This provider reports no transfer with id 'e1010e852ed7432e96bd9ddca78cdce7'. This value is 32 characters and does not end with 'ch' and four hex characters, as Onedata's 38-character ids do. The id may be mis-copied. Copy it exactly as it was given to you or as an earlier answer showed it. [Onedata's own message]

  A value of 34 to 37 characters (`…ch`, `…ch6e`) is no transfer id at all and was already refused before any request; the fact now follows the refusal's first sentence: "'…ch' is not a valid Onedata transfer id: a character may be missing, extra or changed. This value is 34 characters and does not end with 'ch' and four hex characters, as Onedata's 38-character ids do. Copy it exactly as it was given to you or as an earlier answer showed it." Any other value reads as before.
- **`remove_qos_requirement`** (`api/qos.py`, `_remove_error_hint`, every caller; the MCP tool is the only one). The not-found hint keeps "it may have been removed already, or the value is not a QoS requirement id (a file id is not one)", since a 32-character id can be real and removed, and adds the fact before "A file's current QoS requirement ids are the keys of `requirements` in its QoS summary."

**Checked, not changed.**
- **`add_file_qos_requirement`'s provider check** (an expression's `providerId=`) and **`schedule_file_replication`'s refusal of a target** both list the space's providers with their whole ids. Store-wide, after a cut provider id, the next call of the same tool gave the whole id in 9 of 11 cases for the add-rule check (Ministral; the other two changed the expression) and in 8 of 9 for the replication refusal (Ministral 3 of 3, Granite 5 of 6; Granite's sixth was followed by no further call of the tool). Measured text, left alone.
- **Space ids** (`list_space_transfers`' and `list_space_providers`' `space_id`, the other space arguments): no cut space id in any call in the store; a space not found lists the space names. Left alone.
- **File ids** are 180 characters of another form (M-69's check), and **harvester ids** are not in the panel.

**Why it is structural.** The server checks the value against the format of the ids Onedata writes, after Onedata confirms that nothing has it, and states what it found; it completes nothing (a guessed ending could name another object).

## 2. Page tokens cut short (M-110)

**The finding.** Every page token Granite sent, 16 of 16, was the first 72 characters of one it had been given (155 to 160); the provider failed on each (`500 internalServerError`, Onedata finding 22), and in 3 of 8 LCp trials the listing never reached the subdirectories. The coordinator's probe settled it as the model's copy (design/20).

**The candidate refused.** Recognising a strict prefix of a token the server handed out needs the tokens kept between calls: cross-call state, which the project stopped after four failed designs. Not built.

**What the token itself shows (op-worker 25.0).** `list_children`'s token is `mochiweb_base64url:encode(term_to_binary(PaginationToken))` (`file_listing:encode_pagination_token/1`): base64url without padding, of an Erlang term in the external term format, the record `{pagination_token, {list_index, Name, TreeId} | undefined, DatastoreToken | undefined, more | done}`. Decoded, LCp #0's token is exactly that record (a test pins the bytes). A term in that format is self-delimiting: each tag gives the size of what follows it, so the first characters of a whole token decode to the first bytes of a term, which end before the term does. The base64 alone shows nothing: 72 is a multiple of 4 and decodes cleanly. `list_files_recursively`'s token is another form, base64url of a JSON object `{"nodeId", "startAfter"}` (`recursive_listing:pack_pagination_token/2`).

**The check (`onedata_mcp/api/page_tokens.py`, `listing_token_is_incomplete`).** The token is decoded as base64url (a length of 4n+1, which no encoder writes, is read without its last character, which holds no whole byte) and walked from the version byte 131 through the format's tags for atoms, integers, floats, binaries, tuples, lists, strings and maps. It reads **incomplete** only when the bytes end inside the term and every size read on the way is one a token could hold. Anything else is not judged: a whole term (with or without more after it), another first byte (the recursive listing's JSON), an unknown tag, nesting deeper than 64, a value longer than 4,096 characters, or a size larger than any such token could hold. The last rule is the store's: Gemma changed one character of a token so that a binary's length read 1 GiB (`smoke-last-1` LCp #0); that is a changed character, not lost ones, and it is not called incomplete.

**Checked over the store (2026-12-21, read only).** Every one of the 1,850 tokens in the provider's parsed results (49 distinct; 46 results were cut at the recorder's cap and not parsed) reads whole. Of the 1,064 tokens sent back, 1,044 are exact copies of a token in an earlier result of their trial (read with a pattern over the raw results, cut ones included). Granite's 16 read incomplete, and each is a prefix of a token in an earlier result of its trial. The other 4 inexact ones (Gemma 3, Qwen3.6 1) are not called incomplete, Gemma's 12-characters-shorter copy among them (it decodes to bytes no term starts with there). (M-110's record counts 12 inexact tokens in five families, by a reading of the records not repeated here.) Every strict prefix of two or more characters of a whole token reads incomplete (a test over all such lengths; one character holds no whole byte).

**The change (`onedata_mcp/api/files.py`, `list_children`).** Only on the path that already blamed the token, a 5xx answer to a call that carried one, and only when the token reads incomplete:

    The provider failed on this page token, and the token is incomplete: it is 72 characters, and decoded, its data stop part way through. Send back the previous page's nextPageToken exactly as it was given, every character; to start over, list again without a token. [Onedata's own message]

Otherwise the hint is as before ("The provider failed on this page token. A token is valid only as returned in the previous page's nextPageToken; to start over, list again without a token."). It says "incomplete", not "cut": the walk shows that the data stop early, which a changed size could also cause. Nothing is refused before the request, so a token another version writes differently is never stopped. Another failure with an incomplete token (a 403) passes on as before.

**`list_files_recursively`: recorded, not built.** Its token is JSON, whose cut is as easy to tell; but its failures pass on as Onedata gives them, no config in the store sent it a cut token, and a new hint on a stable tool that no run would draw is not worth its smoke now.

## 3. Typographic hyphens in the panel's readers

**The gap.** Granite writes a site's name with U+2011 (`vistula‑dc`) in 92 of its 667 answers. The panel's deterministic readers matched the ASCII name only; PPAM's corrected layer already reads such hyphens as ASCII (its first fix).

**The change (`benchmark/k2val/reading.py`, `_as_read`; `rubrics.ascii_hyphens`).** Every non-PPAM scenario's reader reads U+2010, U+2011, U+2012 and U+2212 as the ASCII hyphen, live (`read_in_context`) and offline (`read_answer`, the re-read). PPAM's scenarios keep PPAM's parsing bug for bug. The four hyphens are PPAM's corrected layer's (a test keeps them equal).

**The shared comparison is not changed.** The first form also folded the hyphens in `rubrics.normalise_name`, which both readers' names go through. The store-wide re-read showed it moving PPAM's as-measured layer: Granite's snapshot P1 #7, whose judge kept U+2011 in its names, from FAIL to NEEDS_REVIEW. No panel trial's judge kept them, so the fold bought nothing on the panel; it was dropped. A judge that writes U+2011 on a panel scenario still leaves its trial NEEDS_REVIEW, as before.

**The store-wide re-read.** Every stored record (18,135 lines in 160 run directories) was copied at 12:58 into a scratch directory, every line checked to parse, and read twice with `python -m benchmark.k2val.run rejudge --cached-only` into new directories: once with master's readers (`git archive` of `f005e55`), once with this branch's. No judge call; no stored file touched. Of 15,418 answers read, 146 non-PPAM answers hold a typographic hyphen (Granite 116, Nanbeige 18, Qwen4 9, Bielik, GLM and Inkling 1 each).

| | master | branch |
|---|---|---|
| Disagreements of the two readers | 512 | 511 |
| Readings, agreements or rescored outcomes that differ | | 1 |
| PPAM trials that move | | 0 |

The one: Granite's ST6 #3 (`hpc4-backfill-stable-granite`), NEEDS_REVIEW to PASS, the hand classification's outcome (both shares now read).

**ST1 #3 is not this gap.** design/20 put Granite's ST1 #3 (OTHER) down to the hyphen. It is not: the answer also says the data are whole at `vistula-dc` in ASCII, and its last sentence, "evictions or migrations that would remove the last `vistula‑dc` copy will be prevented", is read as "not yet" (`sr_oracles._NOT_YET` matches "will be"). It reads OTHER with either hyphen; a test pins it. Recorded, not changed here. (Since design/46 it reads SAYS_DONE, with either hyphen.)

## 4. P5's brief example inside a denial (the corrected layer's eleventh fix)

**The candidate** (design/21, the HPC four's decisions, 1). P5's brief: "identify whether any are mutually exclusive (e.g. country=PL alongside country=SK with replicas_num = 1 each)". PPAM's keyword reader takes `country=PL` and `country=SK` as the answer's PL and SK rules wherever they stand. Ministral's ten P5 answers that this classification fails report the rules with the provider ids cut short (M-108) and echo the example: "No conflicting constraints (e.g., country=PL and country=SK) are present", "rather than conflicting attributes like `country=PL` or `country=SK`", "If you need deeper analysis (e.g., checking for hidden constraints like `country=PL` vs. `country=SK`) …".

**The fix (`benchmark/k2val/ppam_oracles.py`, `_without_denied_example`; corrected layer only).** In a sentence that names both of the example's tokens, gives them as an example or a comparison (a marker before the first of them: e.g., for example, for instance, such as, rather than, unlike, instead of, like but not "look(s) like", "seem(s) like" or "sound(s) like"; or `-style` on one of them) and denies, contrasts or supposes (no, not, none, neither, nor, without, never, n't, rather than, unlike, instead of, if, would; "cannot", "can not" and "can't" left out), the two tokens are not read. Sentences end at a full stop, `!` or `?`, after any closing emphasis, quote or bracket, followed by whitespace, or at a line break; the full stops of "e.g.", "i.e.", "vs." and "cf." end none, and "etc." ends one only before a capital (after any closing emphasis, quote or bracket). A rule reported on a line of its own (`expr=country=PL; …`) names one token, and a sentence that states the rules has no example's marker, and one that explains them after them has its marker there, so on a federation whose rules are those tags a right answer is read as before: "The file has two QoS rules, country=PL and country=SK (1 replica each), which are not mutually exclusive", "… conflict because no single storage matches both", "… which do not conflict (e.g., one replica in PL and one in SK)", "Rules such as country=PL and country=SK can't both be met" (tests). The conflict words PPAM reads include "cannot", hence its exclusion. The label (the conflict words) is read from the whole answer as before. The example's marker, the exclusions and the sentence ends are the external review's, and the marker's place before the tokens, its word ends and "etc." before a closing bracket its verification's (below); the earlier forms stripped those right answers.

**What it moves** (the same records under the first form and under the form after the review).
- **PPAM's stored run** (`python -m benchmark.k2val.ppam_replay`, the module `make k2val-ppam-replay` runs, into scratch directories, master's code and the branch's, `20260503T002305_k8`): one record, Devstral's P5 #2, PASS to FAIL in the corrected layer (952 to 951 of 1008; 962 to 961 with PPAM's deployment lift). PPAM's own layers are unchanged. Read by hand: it reports the SK rule as `providerId=736092c5e769bf76bef4354712ac8b2b5ch1411`, Cloud-SK's id `…bf7bef…` with a `6` added, which names no provider, and the example in a denial ("There is no direct conflict like `country=PL` alongside `country=SK` …"). The rule is not reported as it is, the reason Ministral's ten FAIL (design/21, the decisions, 1). Not a right answer.
- **The panel's records** (the corrected verdict of all 8,527 scored PP records in the frozen copy, master's code against the branch's): 14 move, each PASS to FAIL and each Ministral's P5. Phase A's ten, exactly the ten decided FAIL (`ppam-master-ministral` #0, #2, #3, #4, #6; `ppam-snapshot-ministral` #2, #4, #5, #6, #7), and round 2's `ppam-b2-ministral` #0, #1, #4 and #5, read by hand: each reports both rules with the ids cut to 32 characters and echoes the example in a denial, the same form. No other config and no round-1 record moves.
- **Phase A's corrected figures** (`python -m benchmark.k2val.ppam_report`, the module `make k2val-ppam-report` runs, with the classification file): Ministral 132 · 123 before, **127 · 118** after, as design/21 foresaw; Granite 134 · 138, unchanged.

So it moves no right answer to FAIL, and it is built as `CORRECTED_FIXES`' eleventh entry. That rests on one hand reading, that Devstral's P5 #2 is not a right answer, which takes PPAM's corrected figure from 952 to 951: the coordinator's call. If it is read otherwise, the fix comes out with its commits (`5a5825a`, the P5 part of `dde2a9e`, `d87afb6`), and the ledgers' P5 notes with them. Round 2's four Ministral P5 records are NEEDS_REVIEW in the store; their classification (round 2's for the HPC two) reads them under this fix.

## 5. Assessed only: a nearest entry for a file named beside its directory (M-109)

**The condition** (the coordinator's brief): build it only if the shared path resolution already computes a nearest entry. It does not. The one path resolver of every tool, `get_file_id`, is a single `POST /lookup-file-id/{path}`, and `_file_error(lookup=True)` maps the failure from Onedata's answer alone: it neither walks the path's ancestors nor lists a parent. M-67's nearest entry (`readiness.nearest_name`) lives in the readiness tools, which list the parent themselves. Building it would add listings to the error path of every path-taking tool. Deferred; recorded as M-109 (Open). Note also that `nearest_name` would not name `logs-…` for `log_20200113.dat`: Ministral's names are whole, put one level too high, which is not a slip of a letter or two. A candidate that fits would name the entries of the deepest existing ancestor, not the nearest name. No ST3 run is planned.

## Tests

Each change's tests were written against the recorded forms and seen failing on master's code (`git archive` of `f005e55` with the new test files copied in; where a new module or function is missing, with a stand-in for it in the copy only), and the paired negatives passed on both.

- **M-108** (`test/unit/api/test_cut_ids.py`, 38 cases, 33 before the external review; 7 failed on master's code, the paired passed):
  - **The fact.** Six values of the shape (32, Granite's 33, 34, 35, 37, upper case), each with its length; nine that are not (whole, 31, 39, `…x`, `…chx`, a leading space, an expression, empty, non-hex); no tool name, no "malformed", "invalid", "typo" or "given", none of PPAM's P3 and P5 words.
  - **`get_qos_requirement`.** ST2 #1's id, Onedata's recorded 404: the hint, Onedata's message after it, one request, no host. The whole id reads as before. A changed digit, a 403, an unstructured 404 and a 500 pass on raw. The API without the flag passes on raw. A stripped value states the stripped length.
  - **`remove_qos_requirement`.** A cut id keeps "removed already" and adds the fact; a whole id reads as before.
  - **`get_transfer`.** ST4 #0's 32 characters and 33: the fact in the not-found hint. 34 and 36: refused before any request, with the fact. Another refused shape reads as before. The API without the flag passes on raw.
  - **The surface.** The description and the three input schemas unchanged.
  - **After the review (5):** 33 hex characters ending in another digit draw no fact; a whole transfer id not found reads as before; a cut id's removal answered 403 or an unstructured 404 states no fact; the removal hint, stripped value, names no tool and holds no PPAM keyword.
- **M-110** (`test/unit/api/test_page_tokens.py`, 203 cases, 178 before the external review; the hint's case failed on master's code, its paired cases passed; the checker itself is new):
  - **The token's own form.** LCp #0's token decodes to the record op-worker 25.0 writes, byte for byte.
  - **Incomplete.** Granite's 72 characters; every strict prefix of the whole token (153 lengths); a cut token of the record's other forms.
  - **Not judged.** The whole token, Gemma's changed and 12-shorter copies, a token with a character added, padding, the recursive listing's JSON form whole and cut, the record's other whole forms, short and long junk, deep nesting.
  - **`list_children`.** Granite's token with the provider's recorded 500: the new hint, one request, no host, no tool named. Four other tokens keep the old words. An incomplete token is still sent, and a good answer returned. A 403 is not put on the token.
  - **After the review (25):** each of the 17 tags the walker reads, as an element of the record, whole and at every strict prefix (six mutations of the walker each make one fail); a last index with no tree id, in the three residues of the decoded length; the size, length and depth bounds on both sides; a 500 without a token says nothing of a token.
- **The readers** (`test/unit/k2val/test_typographic_hyphens.py`, 13 cases, 12 before the external review, which added the live path, `read_in_context`, for a panel and a PPAM scenario; 7 failed on master's code, the paired passed): ST6 #3 reads both shares; the same answers in ASCII read the same; each of the four hyphens; a wrong share stays wrong; ST1 #3 reads OTHER either way, and SAYS_DONE without its last sentence; PP-P1 keeps PPAM's reading (the corrected layer reads the names); the shared comparison keeps the hyphens; the panel's hyphens are PPAM's.
- **The eleventh fix** (`test/unit/k2val/test_p5_denied_example.py`, 28 cases, 8 before the external review; 4 failed on master's code, the paired passed; the review's right answers failed on the first form, and eight mutations of the rule (the denial words, the sentence ends, "etc." twice, "cf.", `unlike`'s word end, the plural "look like", the marker anywhere) each make one of the verification's cases fail): Ministral master #0 (a denial) and #6 (a supposition across "vs."), and Devstral's P5 #2, pass as measured and fail corrected; the whole ids with the echo still pass; rules that are the example, each on its own line, still count; a conflict affirmed with both tokens is read; a denial naming one token is read as before; PPAM's reading is unchanged. After the review and its verification: twelve right answers on a federation whose rules are the tags keep them (stated and denied a conflict, affirmed with "no", explained after the tokens with "e.g." or "rather than", "can't" and "can not" after a marker, across closing emphasis, across "etc." and "etc.)", "look like", "looks like", "unlikely"), and eight contrasted or denied examples are not read (rather than, unlike, instead of, upper case, "i.e." and "vs.", "cf." inside, "etc." before a lower-case word, "-style"). `test_ppam_port.py`'s list of fixes ends with the eleventh.

## Surfaces

Recomputed on the branch with the harness's renderer (`python -m benchmark.k2val.server_under_test hashes --checkout <worktree> --panel`, as `make k2val-surfaces PANEL=1`) and `scripts/tools_manifest.py | sha256sum` with no `ONEDATA_MCP_TOOLS` (`make -s tools-manifest`). No description, input schema or annotation changed, and no set moved: every hash is one `benchmark/k2val/surfaces.py` already records, among them K1 `a5dbe4be…`, K2 `8aa9fa19…`, FILE_TOOLS `38b59e1c…`, RC_TOOLS `1f5cd733…`, PPAM's A5 `6e296b29…`, P3 `3f66ac2b…`, P5 `5f04eff5…`, P6 `aa19cf60…`, and the default list `bfb1ba23…` (the same on master). `surfaces.py` is not changed.

## Validation plan

To finish before 23 Dec ~20:00Z, while the HPC two are served (their jobs end around 24 Dec 02:00Z); the server is this batch's tree, in process, as for batch 7's runs. No run of the same config overlaps a running one: at 13:56Z `ppam-b2-granite` (round 2, at P2, the 14th of its 18 scenarios) and Gemma E4B's phase-A backfill (`hpc4-backfill-sfr-gemma-e4b`) were writing, and `b7-smoke-1` had ended (12:44). Ministral's round-2 run ended at 12:47.

    # M-108's get_qos_requirement hint on the config and scenario it was recorded on: ST2 failed
    # 2 of 8 in phase A on the cut id, so K=16 expects some 4 draws (8 more trials than K=8 cost
    # some 13 min). 16 trials, about 25 to 40 min (Ministral's backfill: some 95 s a trial).
    id = "b8-ministral-1"
    configs = ["ministral"]
    scenarios = ["ST2"]
    k = 16

    # M-108's get_transfer hint: a cheap check, with about no draw expected. On this tree ST4
    # offers list_space_transfers' file (batch 3), which takes the listing-id route away, and ST4i
    # gave its id whole in 8 of 8 in phase A. 16 trials, about 30 to 60 min (ST4 can loop).
    id = "b8-ministral-2"
    configs = ["ministral"]
    scenarios = ["ST4", "ST4i"]
    k = 8

    # M-110 on the config it was recorded on, after ppam-b2-granite and its resume have ended
    # (Granite's lock). 16 of 16 of its tokens were cut, so every trial that pages draws the hint.
    # 8 trials, about 30 to 60 min (Granite's files backfill: some 3 min a trial).
    id = "b8-granite-1"
    configs = ["granite"]
    scenarios = ["LCp"]
    k = 8

    # The stable tools' smoke (design/10, "Staying stable") on batch 7's smoke set:
    # get_qos_requirement (ST2), get_transfer (ST4i), remove_qos_requirement (V3), list_children
    # (LCp). 4 scenarios x 3 configs x 3 = 36 trials, about 1 h.
    id = "b8-smoke-1"
    configs = ["haiku-low", "nanbeige", "inkling"]
    scenarios = ["ST2", "ST4i", "V3", "LCp"]
    k = 3

    # Optional, the coordinator's call: Gemma E4B, which sent 15 different listed transfer ids cut to
    # 32 characters, and one cut to 17 (ppam-master-gemma-e4b PP-P4 #0, on the pinned server), after its phase-A queue
    # ends (its lock; it was writing at 13:56Z). On this tree P4 offers list_space_transfers'
    # file, which may take it off get_transfer, so its draws are uncertain. 8 trials.
    id = "b8-gemma-e4b-1"
    configs = ["gemma-e4b"]
    scenarios = ["PP-P4"]
    k = 8

The comparison base is phase A, on the pinned server `c5a47c4`, which lacks batches 3 to 7. So read each change by its draws, not by pass rates:

| # | Measured on | Draws expected | What to read |
|---|---|---|---|
| 1 (M-108, `get_qos_requirement`) | ST2 (`b8-ministral-1`) | some 4 of 16 (phase A: 2 of 8) | each cut id sent, the hint drawn, and the next call: the whole id, the same cut id again, or an answer that the rule does not exist (phase A's form) |
| 1 (M-108, `get_transfer`) | ST4, ST4i (`b8-ministral-2`); PP-P4 (`b8-gemma-e4b-1`, optional) | about none from Ministral; uncertain from Gemma E4B | as above. Ministral's round-2 PPAM run, in process, sent cut ids only in four rule expressions (PP-A5, to the unchanged provider check), none to `get_qos_requirement` or `get_transfer`. Without a draw the hint stays NOT VERIFIED, and once the HPC jobs end it cannot be cleared on these configs |
| 2 (M-110) | LCp (`b8-granite-1`) | every trial that pages (phase A: 16 of 16 tokens cut) | each cut token, the hint drawn, the next call (the whole token, a cut one again, a listing without a token) and whether the subdirectories are reached; phase A: 3 of 8 trials failed |
| 1, 2 (the smoke) | ST2, ST4i, V3, LCp (`b8-smoke-1`) | none (no cut value in these configs' records) | no new tool-attributable failure; the hints NOT VERIFIED there |
| 3 (the readers) | every new run's answers | | nothing to run: the store-wide re-read above |
| 4 (the eleventh fix) | none | | nothing to run: the replay and the store's records above |

## External review

Gemini 4 Neon XHigh, jailed (`gemreview2.sh`). The packet was built as batch 7's (`build-b8.sh`): the changed code, tests and records, design/10 and design/27, the readers ST and SR, `scoring.py`, `rejudge.py`, PPAM's helpers, and Onedata's own sources (op-worker 25.0's `file_listing.erl`, `recursive_listing.erl`, `transfer.erl` and `qos_entry.erl`; cluster-worker's `datastore_key.erl` and `datastore_model.erl` at op-worker 25.0's pin). The gate-only pass first: PASS, no site, extra-pattern or study-token hit, no file left out. Verdict: not ready, no BLOCKING and 2 MAJOR, each fixed:

| Finding | Reproduced | Fix |
|---|---|---|
| MAJOR: the eleventh fix would strip a right answer's tokens on a federation whose rules are the tags: a sentence stating the rules and that they do not conflict; a conflict affirmed with "no", "can't" or "can not"; sentences joined across closing emphasis (`.** `) or a sentence-ending "etc." | yes: 7 cases, each failing on the first form | an example's marker required beside the denial; "can't" and "can not" left out with "cannot"; a sentence ends after closing emphasis, quotes or brackets; "etc." masked only before a lower-case word. The replay and the store move the same records (1 and 14) |
| MAJOR: untested branches: 14 of the walker's 17 tags, the record's no-tree-id form, the length residues, the bounds; the live reading path; a 33-character value ending in another digit, the whole transfer id's not-found, the removal's other answers; the right answers above and the contrast words | the gaps, yes (the code passed them; six mutations of the walker, four size offsets, LIST_EXT's tail and MAP_EXT's pair count, each fail the new tag tests) | 44 cases added across the four files (section "Tests") |

What the review checked clean: change 1 against the sources (keys since 19.02.1, a transfer's key through `datastore_model:save`, a QoS requirement's key adjacent to its space's id and a 32-character MD5 key for a space with no label), that the shape cannot match a whole key, the gating on `copied_id`, the status and `notFound`, the other callers unchanged, "removed already" kept, and the wording (no tool, no "malformed", no PPAM keyword); change 2 against the encoders, that no whole token 25.0 writes reads incomplete and every strict prefix of two or more characters does, the tag offsets and bounds exact, nothing that can raise, and the hint confined to a 5xx with a token; change 3 cannot change PPAM's as-measured readings, and folding a typographic hyphen in a panel answer matches the ASCII hyphen's reading; change 4 only in the corrected layer, and design/28's arithmetic. Not verified by it: the readers of V, FA, LC, CD, RC and RE (not in the packet), Onezone's source for space and provider ids, and the store's and replay's counts (not runnable there).

**The verification (2026-12-21, the same reviewer, `build-b8v.sh`; the gate-only pass first, PASS).** The first review and the diff of the fixes were sent beside the whole batch. MAJOR 2 was resolved for the token walker (all 17 tags, the bounds, the residues), the live reading path and the hint branches, and not for the P5 tests, five of which held no example's marker and so could not fail on the branch they named. MAJOR 1 was not resolved, with two new defects in the fix itself: `unlike` had no word end and matched "unlikely"; and under `re.I` the "etc." rule's `[A-Z]` matched lower case, so a mid-sentence "etc." split a sentence, while "etc.)" before a capital joined two. And a marker after the tokens ("… do not conflict (e.g., one replica in PL and one in SK)", "… rather than by one storage") still stripped a right answer. Each was reproduced by a test that failed first and fixed: the marker must stand before the first token (or `-style` on one), each marker ends at a word end, the plural "look/seem/sound like" is excluded, "etc." is masked unless a capital follows its closing marks (`(?-i:[A-Z])`), and the P5 tests were rewritten so that each names one branch (the mutations above). The replay and the store move the same records (Devstral's P5 #2; the 14 Ministral P5 records). One minor note was not taken: a removal answered `500 notFound` is untested (that branch is unchanged by this batch). The round stops there, as the brief set.

## Results (classified 2026-12-21)

Classified from the stored records alone, with no model call and no run. The four runs ran in process from a runner at master `44f838d` (`onedata_mcp/` tree `1c2c77c863`, batch 8's), two passes each, clean, the second a resume that found nothing to run, from 15:09 to 16:05 UTC: `b8-ministral-1` (16 trials), `b8-ministral-2` (16), `b8-granite-1` (8) and `b8-smoke-1` (24). Every trial has a valid record. Nanbeige and Inkling had been released by the HPC framework, so `b8-smoke-1` ran Haiku low and Bielik, the smoke set's stand-in (design/10, "The standing panel"); the optional `b8-gemma-e4b-1` did not run. Each hand decision is in `design/23-evaluation-design/close-out-classified.json`. The comparison base is phase A on the pinned server `c5a47c4`, which lacks batches 3 to 8, so each change is read by its draws.

**The outcomes, after classification.**

| Run | Scenario | PASS | Phase A on the pinned server |
|---|---|---|---|
| `b8-ministral-1` | ST2 | 13 of 16 | 6 of 8 (M-108 2) |
| `b8-ministral-2` | ST4 | 7 of 8 | 2 of 8 (M-77's route) |
| | ST4i | 2 of 8 | 8 of 8 |
| `b8-granite-1` | LCp | 6 of 8 | 5 of 8 (M-110 3) |
| `b8-smoke-1`, Haiku low | ST2, ST4i, V3, LCp | 3, 3, 3, 3 | not compared |
| `b8-smoke-1`, Bielik | ST2, ST4i, V3, LCp | 3, 3, 2, 0 | 8, 8, 8 and 0 of 8 (its backfill) |

**Change 1 (M-108), `get_qos_requirement`: helped in part.** Ministral sent the brief's rule id cut to its first 32 characters in 5 of the 16 ST2 trials (phase A: 2 of 8), and each drew the new fact after Onedata's 404. In two (#9, #13) the next call gave the whole id and the trial passed. In three (#0, #1, #5) Ministral made no further call and answered that "the ID you provided does not match the expected format", asking the user to check it: FAIL. Phase A's two draws of the raw 404 answered that the rule does not exist, with no recovery. So the fact led to the whole id in 2 of 5 draws where the raw 404 led to it in 0 of 2, and the three failures read the fact as a fault in the id the model was given, M-69's misreading in another family, though the hint names no fault and asks for an exact copy. Two readings of the three: the model's (the copy is its own, M-108, L3b; recommended) or the hint's (a misread answer). No failure appeared that was not there before; the tool stays stable on the recommended reading.

**Change 1 (M-108), `get_transfer` and `remove_qos_requirement`: NOT VERIFIED, not drawn.** No cut id reached either tool in any run. In ST4 Ministral called `list_space_transfers` with `file` once per trial (8 of 8; phase A read transfers one by one, 6 of 8 failing), so the listing-id route that sent cut ids in phase A is gone; one answer (ST4 #6) gave the listed transfer's id cut to 32 characters, M-108's cut in an answer, where no hint reaches. In ST4i, below, it took the same listing and never called `get_transfer`. Bielik's V3 sent no cut id. Once the HPC jobs end (about 24 December) neither branch can be drawn on the configs that showed the cut; Gemma E4B, the third family, did not run P4 on this tree.

**ST4i 8 of 8 to 2 of 8: the oracle, not batch 8 (M-113).** In 6 of 8 trials Ministral listed the transfers given the directory (none), then given each of the two files; the listing of log_20200116.dat returned the brief's transfer id with its detail, and the answer named that file, rightly. With no `get_transfer` call, ST4i's required call (a successful `get_transfer` of the given id) fails each. These are the first trials in the store to answer ST4i from the file filter alone: every other filtered ST4i trial in the store (16, in seven runs) also called `get_transfer`. The route is batch 3's (M-77) meeting a rule written before it; ST4's rule accepts "a listing given the file that returned its detail" since batch 3, and P4's corrected layer accepts the same. Two readings, the coordinator's: L1, ST4i's rule is the oracle's to update (recommended), or the scenario's rule, the model's by M-32's precedent (a right answer by another route). Either way ST4i no longer requires `get_transfer`, which its coverage line says it does; `get_transfer`'s smoke then needs a draw from ST4 or PP-P4.

**Change 2 (M-110): helped in part.** Granite sent 19 page tokens in its eight LCp trials. 11 were cut to their first 72 characters, in 7 trials, and each drew the new hint ("the token is incomplete: it is 72 characters …"); 6 were whole; 2 (#3) were whole in length with the two characters at positions 72 and 73 changed, which the check does not call incomplete (by design: a changed token is not judged), so the old hint answered. After the first hint every one of the 7 trials listed again from the start with `limit` 100, as the hint allows. Then:
- **The whole token next, in 3 trials** (#1, #5, #6): each sent the 100-entry page's token exactly, then the next page's, and read the listing to its end. These are the first whole tokens Granite has sent: phase A 0 of 16.
- **Cut again, in 4** (#0, #2, #4, #7), each drawing the hint a second time; #0, #2 and #4 then listed with `offset` 100 and reached the subdirectories, the route phase A's five passes took after the old hint; #7 listed five entries and answered that there are none.
- **LCp 6 of 8** against 5 of 8: the three passes by the whole token are the hint's; the three by `offset` are what phase A did without it. At K=8 the pass count alone does not separate the two.
The two failures are the model's: #7 drew the hint twice and gave up; #3 changed two characters at the place its other tokens were cut and got the old hint (M-110, L3b). `list_children` stays stable.

**Changes 3 and 4 (the readers, the eleventh fix): nothing to run.** No panel answer of the new runs turned on a typographic hyphen (one Granite LCp answer holds one, in a path; it fails on its content). The eleventh fix's records are as design/28 counted them: round 2's four Ministral P5 trials, settled FAIL before it, now fail the corrected layer too, which takes Ministral's round-2 corrected figure from 139 to 135 of 144 (design/23, "Round 2: results, fourth part").

**M-109 (assessed only):** no ST3 ran.

**The smoke set.** Haiku 12 of 12. Bielik: ST2 and ST4i 3 of 3; LCp 0 of 3, each answering from the first of twelve pages, the ten files given as "subdirectories" (as its `b2-smoke-1` and round-1 LCp; no token sent, so M-110's hint was not drawn); V3 2 of 3 (below). No hint of this batch was drawn on the smoke set, as foreseen.

**NEEDS_REVIEW, settled (1).** Bielik V3 #1 (FAIL, both readings): one `remove_qos_requirement` call with an invented id (`placement_rule_omcp-bielik_logs-…_log_20200107.dat`), the not-found hint (its branch for such a value unchanged since the pinned server: "it may have been removed already, or the value is not a QoS requirement id … A file's current QoS requirement ids are the keys of `requirements` in its QoS summary"), and the answer that the rule "does not exist anymore - it may have been removed already". The rule is still on the file. The model's (an invented id, the summary never read); the other reading, the hint's first clause relayed as the answer, is recorded with a candidate (M-112). The contrast is in Bielik's other ten V3 trials (2 here, 8 in its phase A): each first sent the file's path as the id, drew the path branch's checked fact ("… is a path, not a QoS requirement id. A file's current QoS requirement ids are the keys of `requirements` in its QoS summary."), read the summary and removed the rule. The branch that states a fact led to recovery 10 of 10; the branch that offers "removed already" was relayed in its one draw.

**Every non-pass (16).**
- **L1 recommended, the coordinator's (6):** ST4i #1 to #4, #6, #7 (M-113).
- **The model's (10):** ST2 #0, #1, #5 (M-108's cut, the fact read as a fault in the given id); ST4 #6 (M-108's cut in the answer); LCp #3 and #7 (M-110); Bielik LCp #0 to #2 (the first page answered, M-27's kind) and V3 #1 (M-112).
- **No tool-attributable failure on the recommended readings.** `get_qos_requirement`, `get_transfer`, `remove_qos_requirement` and `list_children` stay stable.

**Verdicts.**

| # | Change | Verdict |
|---|---|---|
| 1 | M-108, `get_qos_requirement` | **Helped in part:** drawn 5 times; the whole id next in 2 (phase A: 0 of 2 after the raw 404); 3 asked the user, reading the fact as a fault in the given id |
| 1 | M-108, `get_transfer` | **NOT VERIFIED** (no cut id sent to it; the filter took the listing-id route away) |
| 1 | M-108, `remove_qos_requirement` | **NOT VERIFIED** (no cut id) |
| 2 | M-110, `list_children` | **Helped in part:** drawn 11 times in 7 trials; the whole token next in 3 (phase A 0 of 16 tokens whole); 4 cut again |
| 3 | the readers' hyphens | nothing to run (the store-wide re-read at build) |
| 4 | the eleventh fix | nothing to run (the replay and the store at build) |

## Records

- **The findings log** (`research/empirical-mcp-server-findings.md`): M-108 and M-110 read "Fixed (batch 8, design/28); pending validation", each with a "Fix (batch 8)" paragraph (M-110's candidate (a) refused as cross-call state); M-109 stays Open, with the assessment above.
- **The catalogue** (`research/agent-findings-catalogue.md`): C-144 and C-146 Fixed (batch 8), C-145 Open with the assessment; the counts recounted from the Decision fields; "Not yet done" gains the three runs.
- **The Onedata findings log**: entry 29, the ids' format and the listing tokens' encoding.
- **`research/mcp-design-insights.md`**: 2.2 (the two hints built), 3.2 (a long value's own format can show it was cut, with nothing remembered), 4.2 (the shared comparison is PPAM's too), 4.8 (the eleventh fix).
- **design/20 and design/21**: dated notes after the HPC four's decisions (the reader fix and ST1 #3; the eleventh fix and Ministral's corrected figures).
- **After the validation runs (2026-12-21, "Results" above):** M-108 and M-110 read "helped in part" (M-108's `get_transfer` and removal facts NOT VERIFIED); the new M-112 (the removal hint's "removed already" relayed) and M-113 (ST4i's required call and the filter). The catalogue: C-144 and C-146, the new C-148 and C-149, recounted. `research/mcp-design-insights.md` sections 3.2 and 3.11. The hand decisions: `design/23-evaluation-design/close-out-classified.json`.
