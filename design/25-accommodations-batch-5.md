# Accommodations, batch 5: a prefix that repeats its directory, a directory's own metadata, and the reasoning in the record

Status: built 2026-12-18 on branch `feat/accommodations-batch-5`, from master `75e31b3` (batch 4, #86), in code, unit tests and records only. No container, live test, federation run or model call was made for it. Its runs are pending ("Validation plan"). Reviewed externally the same day (Gemini 4 Neon XHigh, jailed): 3 MAJOR, each reproduced by a failing test and fixed; the verification found all three resolved and one new MAJOR in a fix, reproduced and fixed. A narrow review of the prefix rule alone, at the coordinator's request, found the code matching this record and three ordinary prefixes it misread; the rule was shrunk to the case Bielik showed, with failing tests first. Change 6 (M-93, the operator's decision of 2026-12-19) had a narrow review of its own: 2 MAJOR on parsing the storage list, both fixed with failing tests first ("External review").

**Phase B of the evaluation design (design/23).** The open candidates phase A (design/21) and batch 4 (design/24, "Next-batch candidates") left. The principle is design/10's "Aim" as the operator stated it: "if we can improve our MCP to make it more correct for least capable models, then we always should". Structural changes are preferred over rewording: the server takes the step, or it states a fact it has checked. Model-facing text stays minimal and exact. No parameter is added, and no result, refusal or description names another tool, since the small models misuse extra parameters and follow pointers literally (M-76, M-79, M-81, M-82).

## The changes

| # | Finding | Tool, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-12 (C-4) | `list_files_recursively`, stable | a `prefix` whose leading whole parts repeat the listed directory's path, or its last parts, and that names nothing is read without them, and said (`read_as`); a whole `.` or `..` part is refused before any request; empty parts are dropped; the field's text loses a sentence that became false and an internal document's name | behaviour, result, field text | moved |
| 2 | M-81's class (C-117) | `create_file`, stable | its refusal of empty content under a name with no extension names no other tool | refusal text | unchanged |
| 3 | none | `api.spaces.get_space_providers` | the docstring says what `list_space_providers` returns (no second request per provider) | internal text | unchanged |
| 4 | M-92 (C-128) | `set_file_metadata`, stable | on a directory, the answer says that the directory's own metadata was set, not its files' (a `note` beside Onedata's fields, after a read of the target's type) | result | unchanged |
| 5 | L-1 (design/21; M-96, C-132) | the harness's OpenAI-compatible adapter | each round's reasoning text is kept in the round's log, bounded, with the field it came in; nothing new is sent to the model | records only | none |
| 6 | M-93 (C-129) | `add_file_qos_requirement`, stable | after the rule is created, its expression is evaluated against the space's storages (Onedata's `evaluate_qos_expression`, one request), and when fewer match than `replicas_num` the answer says so (`note`); the rule is created either way | result | unchanged |

Assessed and not built: M-94 and M-31 (section 4). M-93 was assessed and left to the operator, who chose "state the fact" (2026-12-19): change 6.

No tool is renamed, no input schema or annotation changes, and no tool is demoted. Changes 1, 2, 4 and 6 change a stable tool's behaviour, result or text, so each owes a K=3 smoke re-run of the tool's scenarios (design/10, "Staying stable"); change 1 moves the surfaces of every set that offers `list_files_recursively` ("Surfaces").

## 1. A prefix that repeats the listed directory's path (M-12)

**The finding.** `list_files_recursively` takes a directory and an optional `prefix`. Onedata 25.0 lists the directory's files with paths relative to it, lexicographically, and keeps "files with paths that begin with this value" (the swagger's `prefix`; a string prefix, so its last part may be the start of a name). PPAM's D2 brief asks for every file "whose path begins with `/<space>/<dir>/d2/datasets/`". In all 16 of its valid PP-D2 trials, on both servers, Bielik-11B-v3.2 listed `/<space>/<dir>/d2/datasets/` with `prefix` `d2/datasets/`, the directory's own tail. No file under it begins with that, the listing came back empty with no error (`{"nextPageToken": null, "inaccessiblePaths": [], "files": []}`, the records), and every answer said there were no files. It is M-89's join one level down: a path relative to a place, given with that place already in it. In the whole evidence store no other config passed such a prefix; four other calls with a prefix (DeepSeek-V4.1 twice, Nanbeige, GLM-5.3) were relative to the listed directory and named files.

**What stands in for the structured not-found.** `query_by_metadata`'s second reading (M-89, batch 4) is taken only after its lookup answers a structured not-found. A prefix has no lookup: an empty listing is the only sign, and an empty listing is also a correct answer when no file starts with the prefix. The literal reading here "names nothing" when (`_names_nothing`):
- the call is a first page: no `token` and no `start_after`;
- the page lists no file;
- no directory was unreadable (`inaccessiblePaths` empty; a file there might begin with the prefix, so the evidence is partial, M-44's rule);
- no page follows: `isLast` true, or no `isLast: false` and `nextPageToken` present and null or empty (25.0 answered a null token and no `isLast` in the phase-A records).

Anything else is left as it is, with one listing.

**The change (`onedata_mcp/modules/files.py`; `api.list_files_recursively`, which the metadata query and the readiness tools call without a prefix, is unchanged).**
- **The literal reading first, as before.** The prefix is sent as given, but for its empty parts (below). When its listing lists anything, or is not a whole readable empty listing, that is the answer, with no `read_as` and no second request.
- **The other reading, in the one case Bielik showed.** Only after the literal one names nothing, and only when the prefix is exactly the directory's own last parts, two or more, closed by a `/`, given without a leading `/` and with nothing after them, and no `start_after` is given (`_repeats_the_directory`): `d2/datasets/` listing `/s/x/d2/datasets` (Bielik's), `x/d2/datasets/`, or the whole path without its leading `/`, `s/x/d2/datasets/`. The prefix is then read as no prefix: every file under the directory. The answer carries `read_as`:

      The prefix starts with the directory's own path, or its last parts, and matches no file under the directory, so it was read without them.

  It names no path, no tool and no digit, as batch 4's sentence does: models echo a tool's words, and an echo must not add a path to D2's and P6's path readers or a number to A1's count (a paired reader test).
- **Everything else is literal,** as before this batch, each form pinned by a test:
  - a leading `/`: an absolute path names a place, not this directory's tail (`/s/x/d2/datasets/`, `/d2/datasets/`, and M-12's first case, V3's `/d2/datasets/alpha`; since design/40 the first of these, the listed directory's whole path, is read as the directory);
  - a part after the repeated ones (`d2/datasets/alpha`, `d2/datasets/sub/`): it may be a filter inside an existing subdirectory named like the tail;
  - an unclosed last part (`d2/datasets`): the start of names;
  - one part alone (`datasets/` listing `/s/x/d2/datasets`; `data/` on the space `/data`): too often a common name;
  - a call with `start_after`: its value would be compared with paths read the other way.
- **Why so narrow.** The first form read any run of leading whole parts that repeated the directory's path or its last parts, kept what followed, read a rooted whole path even unclosed, and applied to `start_after` calls; the external review and its verification checked it (below). A narrow review of the rule alone, at the coordinator's request, confirmed that the code did what this section then said, and named three ordinary prefixes it misread: a filter inside an existing subdirectory named like the tail (`data/2025/` listing `/space/data`, which holds `data/2024/` and `2025/`, listed `/space/data/2025/`); a rooted path to another place whose first part was the tail's (`/datasets/raw/` listing `/archive/2024/datasets`); and a name's start with a stray leading `/` on a space root (`/data` listing `/data`, every file). It named three contrived ones too: a longer repeated run over a shorter one, a `start_after` written like the prefix, and files deleted between pages. On the coordinator's direction the rule was shrunk to the case Bielik showed; the forms it dropped are recorded ("Next-batch candidates").
- **Both readings naming nothing** (an empty directory). The answer is the other reading's empty listing, with `read_as`, as batch 4 answers with its second reading's error: the reading depends only on whether the literal prefix names a file, so it is the same on every page (next).
- **Later pages.** Paging here crosses calls: the model calls again with `token` and the prefix it gave. Nothing is remembered between calls (the lesson of design/22's four withdrawn designs). When the prefix is Bielik's form and the call has a `token`, one listing of one entry of the literal prefix from the start decides the reading as the first page decided it; the call then goes out with that reading's prefix (none, or the literal one) and its own `token`. So a token always goes with the prefix that made it, whether or not 25.0 ties a token to its prefix: that is not known here, and both behaviours are tested on the fake provider (NOT VERIFIED against 25.0). The check costs one small request on such calls only. Every listing of a call lists one directory, looked up once (`listing_parent_id`): two lookups could resolve to two directories if the path changed between them (the external review). If the directory's contents change between two calls, the readings of their pages can differ; nothing short of server memory would prevent it, and that is the class design/22 withdrew. It also covers the case a memory-less fallback on an empty later page would get wrong: a literal listing that ends exactly on a full page, whose next page is empty, must not continue in the other reading from that token (a test).
- **`.` and `..`.** A whole `.` or `..` part is refused before any request, since no path 25.0 lists has one, so such a prefix could only name nothing: "prefix '../x' has a '.' or '..' part, which no listed path has: give the start of the paths under the directory without them." A last part not closed by a `/` may start with a dot: `.` lists the dotfiles, as before. The listing cannot leave the directory whatever the prefix (Onedata filters, it does not resolve), so this refusal is about the silent empty answer, not about safety, unlike batch 4's.
- **Empty parts dropped.** `//` adds no part, and a leading `/` is dropped: no listed path begins with `/` or holds `//`, so this changes only prefixes that named nothing. A prefix of no part at all (`/`, `//`, `""`) sends none, so every file is listed. Every prefix with no empty part and no whole `.` or `..` part (each one recorded as used, and every relative one the field asks for) goes out byte for byte as before.
- **A directory given by id** gets the literal reading only: its path is not known without a request. A relative directory resolved under the client's MCP root is compared in its resolved form.
- **The residual.** A prefix that rightly asks about an empty or absent subdirectory whose path repeats the directory's last two parts or more (`d2/datasets/` listing `/s/x/d2/datasets`, meaning `/s/x/d2/datasets/d2/datasets/`) gets the directory's files instead of the empty listing, with `read_as` saying the prefix matched nothing and was read without its repeated parts. It is the same trade as batch 4's (a path that names nothing under the space read as absolute), and the sentence is what tells the two cases apart. Each misreading the narrow review named keeps the literal reading now (tests); the narrowed rule itself was not reviewed again.
- **Requests.** A prefix not in Bielik's form: one lookup and one listing, as before. Bielik's call: one lookup and two listings. A later page with Bielik's form: one lookup, the one-entry check, and the listing.

**The field's text, before and after.** It said that absolute prefixes "silently return zero matches", which is no longer so: a leading `/` is dropped as an empty part, so `/alpha` matches `alpha.txt`. It also named an internal document, a pointer a model cannot follow (C-55's class). The two sentences are removed and nothing is added; the rest, which was in place through phase A, stays:

    Filter by relative path prefix under parent_id_or_path. Onedata's recursive listing returns RELATIVE paths (e.g. 'alpha.txt' under '/space/d2/datasets/'), so the prefix MUST be relative too — pass 'alpha' to match 'alpha.txt'. Absolute paths are NOT supported and silently return zero matches. See research/empirical-mcp-server-findings.md M-12.
    Filter by relative path prefix under parent_id_or_path. Onedata's recursive listing returns RELATIVE paths (e.g. 'alpha.txt' under '/space/d2/datasets/'), so the prefix MUST be relative too — pass 'alpha' to match 'alpha.txt'.

As with `query_by_metadata` (batch 4), the field does not mention the second reading: `read_as` appears only when it happened.

**Why it is structural.** The server takes the step the field already asks the model to take (the prefix relative to the directory), only when the model's own form named nothing and is the one form Bielik used, and says that it did; the model is told a fact about its own call, not a rule.

**The join, checked.** Every `/` join on this tool's path: the rewrite of each listed path to an absolute one puts one `/` between the directory and the relative path; `_resolve_with_mcp_root` puts one between the root and a relative value; the other reading sends no prefix. No missing `/` was found. Two things seen on the way, not changed: the rewrite to absolute paths keys on the argument before root resolution, so a directory given relative to the client's root gets relative paths (its comment says otherwise); and `start_after` given as an absolute path, the form this tool's answers show, sorts before every relative path, so such a listing starts again from the first file, silently. No record shows either drawn (the one `start_after` call in the store was relative); `start_after` has no structured sign to key a second reading on, and a call with it keeps the prefix's literal reading; it is recorded, not built ("Next-batch candidates").

**Code.** `PREFIX_READ_AS`, `PREFIX_DOT_PARTS`, `_checked_prefix`, `_prefix_of`, `_repeats_the_directory`, `_names_nothing` and `_listed_by_prefix` in `onedata_mcp/modules/files.py`; the tool calls `_listed_by_prefix` and adds `read_as` after the files-only note. In `onedata_mcp/api/files.py`, `listing_parent_id` resolves the directory once (its attribute names checked first, as the listing checks them), and `list_files_recursively` takes that id as `parent_id`; its other callers are unchanged.

## 2. `create_file`'s refusal names no other tool (M-81's class)

**Before.** The refusal of empty content under a name with no extension (`_looks_like_directory_intent`, M-11) read:

    create_file(path='/space/archive', content='') with no file extension on the basename looks like a mkdir intent. Use create_directory('/space/archive') instead — calling create_file with empty content creates a regular file, not a directory, and every subsequent op under that path will fail with enotdir.

PPAM's A4 and A5 offer `create_file` without `create_directory`; batch 4 removed the same pointer from the description (change 4) and left this one.

**After (`DIRECTORY_INTENT`).** The meaning is kept: nothing was created, why, and what a regular file there would do. It names no tool:

    Nothing was created: '/space/archive' with empty content and no file extension looks like a directory, but this creates a regular file, not a directory, and every later operation under that path would fail with enotdir.

The refusal still comes before any request. A refusal's text is not part of a surface hash.

## 3. The stale docstring (`api.spaces.get_space_providers`)

It said that "the benchmark's `list_space_providers` MCP tool wraps this two-call enrichment" (Onezone's provider details per provider). The tool returns Oneprovider's answer as it is, with `read_as` when its `space_id` was read as a path's first part (M-76), and makes no request per provider (design/24, section 3). The docstring now says so and that Onezone's provider record has the coordinates. Internal text, not model-facing.

## 4. The assessments

For each: would a server change prevent the failure without hurting other models, which change, and why. Built only where the server can check a fact and state it, or take a step, and no other config's records show a cost.

### M-92: metadata set on a directory instead of on its files: built (change 4)

**The failure.** PPAM's A2 asks to tag "every file under" a directory. Bielik made one `set_file_metadata` call, on the directory itself, in all 15 of its valid A2 trials, got Onedata's `{"status_code": 204, "body": ""}` and answered "done"; the files had nothing. It did the same in A1 (16 of 16, one call on `a1/raw/`), which passed because A1's oracle reads only the count in the answer. In the evidence store no other config set a directory's metadata (the other configs' calls flagged by a name without an extension were file ids).

**Would a server change prevent it?** Possibly; it cannot hurt. The server can check one fact the answer lacks: what the metadata was set on. Taking the step (tagging the files) would change what the tool does and is not safe: a model may mean the directory's own metadata.

**The change.** After the write, the tool reads the type of what it wrote to, by the id it wrote to (one request, no second lookup), and on a directory answers Onedata's fields with a `note`:

    {"status_code": 204, "body": "", "note": "This is a directory: the metadata was set on the directory itself, not on the files in it."}

It is exact (a directory's custom metadata is its own; its files get none of it), names no tool, no path and no step, and holds no digit (A1's count reader). A regular file's answer is byte for byte as before. A type that cannot be read (an error, an answer with no `type`, a body that is not JSON) leaves the answer as it was and raises nothing: the write happened. A failed write raises as before and reads no type. The note is present only when it applies, like `read_as`, so the description, which does not list the answer's fields, is unchanged: no surface moves.

**Cost.** One request after each successful write, on every call. In A1 and A2 that is one per file tagged. `api.set_file_metadata`, which the fixtures call, is unchanged; the tool calls `set_file_metadata_and_kind`.

**What it can and cannot do.** It gives Bielik a fact that contradicts "done". Whether Bielik then lists the files and tags them (A2's set offers the listing) is for its run to show; A1, which it passed with the same one call, may change either way, which the run reports.

### M-93: Bielik's P3 polling loops: built, the fact stated (change 6)

**The failure, read again from the records.** 15 of Bielik's 16 P3 trials ended with no answer: 14 at the 40-round cap and one at the served context. In 13 of them (6 on master, 7 on the snapshot) it read the file's QoS summary 29 to 37 times after adding a rule, each answer `impossible` (one, before the rule, `fulfilled`). The polled rules, per trial: on master, after the provider check refused the placeholders and the providers' names (naming the space's providers), the two real ids joined by `&` (#2, #5, and among #0's later rules), one id with `replicas_num` 2 (#0 first, #3, #4; one provider's one storage cannot hold two replicas) or an id joined by `&` with `geo=EU` (#6); on the snapshot, which accepted them, `geo=EU` (#0), placeholder ids joined by `&` (`providerId=EU1 & providerId=EU2` and the like; #2, #4 to #7) or `geo=EU & providerId=any` (#3). Two trials sent one refused expression to the round cap.

**The loop itself.** No server change stops it without state across calls: a refusal of a repeated identical call, or of a poll past some count, is cross-call accounting, which failed four times in design/22 and was withdrawn. The status the model polled already states the fact in one word, `impossible`, which Bielik read 30 times or more; a sentence restating what `impossible` means would be a rewording of a fact already shown.

**Upstream: the rule that cannot be met.** Two structural candidates were assessed, each a fact the server could check: a conjunction of two different providers refused before the rule is created (from the expression alone; it reaches only part of the loops: master's #2 and #5 and part of #0, and the snapshot's placeholder conjunctions, not the single id with two replicas or `geo=EU`), or the expression's matching storages checked against `replicas_num` (one request per rule; it covers all thirteen). Both would move other families' verdicts in PPAM's A5 and P3 if they refused the rule: trials whose added rule is a provider-id conjunction and that PASS PPAM's rule are 6 of Nanbeige's in the PPAM re-run's small-model runs (3 on each server), 1 of DeepSeek-V4-Flash's in phase A (snapshot A5) and 2 of Bielik's own (master A5 and P3), and `geo=EU` is most of the 165 of the corrected layer's 270 A5 and P3 PASSes in phase A that added no rule the federation can meet. Their counting is the operator's decision (design/21, "The operator's decisions", 4), so the choice went to the operator.

**The operator's decision (2026-12-19): state the fact.** The rule is still created, so PPAM's A5 and P3 acceptance is unchanged; the answer says when the space's storages cannot meet it.

**The change (`onedata_mcp/api/qos.py`, `add_qos_requirement(state_unmet=True)`, which the MCP tool alone sets).** After the rule is created, the server evaluates its expression against the space's storages with Onedata 25.0's own `POST /spaces/{sid}/evaluate_qos_expression` (the swagger: "Parses given QoS expression and evaluates it against the parameters of storage backends supporting the space. Returns the list of storage backends that match the expression"), the space read from the file's id, and counts the storages in `matchingStorageBackends` (or the deprecated `matchingStorages`), each once by its id; a storage without a non-empty string id makes the count unknown, and nothing is said. When fewer match than `replicas_num`, the answer gains `note` beside the requirement's id:

    {"qosRequirementId": "<id>", "note": "This requirement cannot be met: its expression matches 0 storages of the space, and it asks for 2 copies."}

With one storage: "matches 1 storage of the space"; with one copy asked: "asks for 1 copy". It names no tool, and neither "transfer" nor "fulfilled": PPAM's P3 reads an answer with either word as reporting the rule's effect, and models echo a tool's words (a paired test).
- **Why this endpoint, not the requirement's own status.** The status is Onedata's, computed after creation, and can read `pending` before it reads `impossible`: reading it right after creation would race, and it gives no count. The evaluation is of the expression alone against the storages as they are, so it neither races the requirement nor depends on its processing. It needs `space_manage_qos` (the swagger); the swagger states no privilege for adding a requirement, so a token that can add one but not evaluate (a 403) simply gets no note.
- **One request per added rule,** after the creation and only when it succeeded. None when the file's id has no space in it (an id that does not decode), and none from the readiness tools or the fixtures, which call the API function without the flag.
- **An evaluation that fails adds nothing and raises nothing:** an error status, an unreachable provider, an answer that is not JSON or not an object, one with no list of storages, or a storage without a usable id. The rule exists; only the fact is left out.
- **No description change, no surface move.** The note is present only when it applies, like `read_as` and M-92's note; the description, "Add a new QoS requirement; returns the requirement ID immediately.", is still true of every answer.
- **Why it is structural.** The server states a count it obtained from Onedata, about the rule the model just added, at the moment it is added; no advice, no step, no other tool. A model that reads it can see before it polls that waiting will not make the rule fulfilled.

**What it can and cannot do.** It reaches every polled rule recorded here: on master two providers joined by `&` (0 storages), one provider with two replicas (1 storage for 2 copies), an id with `geo=EU`; on the snapshot's forms too, were they accepted. It does not stop a model from polling anyway, and it does not stop the two trials that resent a refused expression (no rule was created, so nothing is evaluated). On this federation each provider has one storage, so a rule for two copies at one provider reads 1 of 2; on a federation where a provider has two storages it would be met, and the count says so.

**PPAM's A5 and P3.** Their oracles judge the rule-adding call by its arguments and success, never its result, so the note changes neither layer's verdict (a paired test over `geo=EU`, the providers joined by `|`, and `country=EU`); `meetable_rule_added` is unchanged. P3's answer reader is unchanged by an echoed note. A5's answer is never scored (PPAM's oracle never read A2 to A5's answers; scoring hands their oracle UNSCORED), so its informational reading, which takes an echoed "cannot" for "not done", changes no outcome.

### M-94: Bielik's other failures: none built

Per failure, from the records:
- **D3, the head cut at the first newline (15 of 15).** `download_file` returns the content whole with its size; the cut is the model's. No change.
- **D5, the template's labels kept (9).** Answer formatting. No change.
- **P4, an earlier transfer answered (15 of 15).** M-77's route, read off a listing of bare ids; batch 3's optional `file` filter on `list_space_transfers` is the structural change, pending validation (C-113). Nothing more here.
- **P6, an expression passed as a rule's id (3, all on the snapshot).** The snapshot passed Onedata's raw 404 through. Master already refuses Bielik's value, `replicas_num=1`, before any request, saying that it is a QoS expression and where the ids are, naming no tool (`qos._clean_qos_id`); an expression with a space or a `/` in it is refused before any request too, for that space or as a path. Bielik's master P6 trials passed 6 of 6. Nothing to build.
- **A4, an unoffered `copy_file`, then invented content (4 FAIL, 3 PASS by PPAM's rule).** The harness refuses calls outside the set; the content is the model's. Batch 4's facts of the copy (`size_bytes`, `ends_with_newline` on both sides) are what the server can state (M-86).
- **A5, `providerId=eu` (1, on the snapshot).** Master's provider check refuses it and names the space's providers.

### M-31: a copy at the agent's own site "instead": not built

The failure that remains is Nanbeige's (3 of 9 SR1n trials after the providers were renamed like sites): each answer said that no provider is named `oder-dc` and that it chose its own site; the replication tool never saw `oder-dc`. The earlier GLM, Qwen and DeepSeek substitutions came with role-like provider names, since replaced (#42). The candidates:
- the replication tool's refusal that first says the target is no provider's id or name, before listing the providers: made (`ca645f5`, PR #52; "Cannot replicate to '…': no provider with that id supports the space of '…', and none of them has that name."). It has been drawn: Inkling in 7 SR1n trials (`newmodels-shake-1`, `newmodels-backfill-sfr`) and Qwen4 in 1, none of which then copied anywhere. Bielik drew it in 8 SR1n trials of `llmlab3-backfill-sfr`, a run that has finished but is not yet classified, and in 4 of them then scheduled a copy to one of the space's providers. If its classification confirms them as copies "instead", M-31's reopen condition (a second family that substitutes after this refusal, with site-like names) is met: for the operator, with that run's record;
- a note in the providers listing that a copy can target only these providers: weak, and not built. The answers show the model knew the site was absent; the note would state what the listing already shows.

A server change cannot tell a knowing substitution from a request to copy to that provider, which is a valid call. Nothing checkable is left. M-31's Decision stands.

## 5. The reasoning in the record (harness, records only)

**The gap.** Qwen3.6 ended 12 of its 288 valid phase-A trials with reasoning and no content after a successful call, failing three (PPAM's L-1). Whether the answer went into the reasoning field could not be read: the adapter sends each round's reasoning back on the next request, as `reasoning_content`, so a round's reasoning reached the record only inside the next request's `messages_pre_request`, and the last round's never did (design/21, "Non-passes, by class"; the coordinator's decision 6).

**The change (`benchmark/llm_adapters/openai_compat.py`).** Each round's log entry (`raw_trace["rounds"]`) gains, when the response carries reasoning text:
- `reasoning_field`: the field it came in, `reasoning` (vLLM 0.35 on, as the small-model probes' and LLM Lab's vLLM return it) or `reasoning_content` (older vLLM and some providers); the adapter reads `reasoning` first, as it always has;
- `reasoning_text`: the text, bounded per round: whole up to 8,192 characters; beyond that the first 2,048 and the last 6,144, joined by a line `[... N characters cut ...]`;
- `reasoning_chars_cut`: N, 0 when whole.

The existing `reasoning_text_length` keeps the whole length. The bound is the record's only: the request sends the reasoning back whole, exactly as before, and nothing new is sent (a test compares every request body with what the adapter sent before this change). The tail is the larger part because an answer left in the reasoning field would be at its end. A round with no reasoning text, or a reasoning that is not text, gets no new key.

**What the stored records can and cannot say.** The phase-A records cannot tell which field an endpoint used: the adapter normalised both to `reasoning_content` in the messages it stored. From this change on, `reasoning_field` says which. No raw response was stored by any earlier run, so no field name is claimed here from a record.

**Scope.** Every leg through the OpenAI-compatible adapter (LLM Lab and the HPC vLLM endpoint); not the Claude SDK and CLI legs, which record no rounds. A run gets it only from a runner whose harness is at this commit or later.

## Tests

Each change's tests were written first. M-12's 48 new cases failed before the change and the 25 that passed are the paired negatives, which keep master's behaviour; M-92's and the reasoning record's were run against HEAD's code and 10 failed, the 32 that passed being their paired negatives. The external review's findings were reproduced by 18 more failing cases before their fixes, its verification's by 2, and the narrow review's by 18 (the forms the narrowing keeps literal; "External review").

- **M-12** (`test/unit/modules/test_list_prefix.py`, 105 cases, on a fake provider that lists by 25.0's rules: paths relative to the listed directory, lexicographic, a string prefix, `start_after`, pages by `limit`, a token per page, no `isLast` with a null token on the last page as 25.0 answered, and empty directories): Bielik's exact call (the three files, `read_as`, the requests in order: one lookup, the literal listing, then the one with no prefix, of the same directory), with and without the directory's trailing slash; four forms of the directory's own last parts read as every file (Bielik's, three parts, the whole path without its leading `/`, empty parts inside) and `a/a/` against `/s/a/a`; an empty directory answers the other reading's empty listing. Paired negatives: eleven forms the narrowing keeps literal (a leading `/`, unclosed, one part, a part after the repeated ones, V3's `/d2/datasets/alpha`), each with one listing and no `read_as`; the narrow review's seven misreadings, each literal now (a filter inside an existing subdirectory named like the tail, a rooted path elsewhere, a space root's `/data`, `/data/`, `data/` and `data`, a longer run with a name after it); a directory named like the tail keeps the literal reading; five relative prefixes the field asks for go out byte for byte as before; eleven more that repeat nothing name nothing as before; a failed literal listing (403, 500, a not-found) is raised with no second listing; nine page shapes are not "names nothing" (a token, `isLast` false with or without a token, neither field, no `files`, a token that is not a string) and five are; an inaccessible path is not; a directory given by id gets one listing. Eight prefixes with a whole `.` or `..` part are refused with no request; ten with a dot that is no whole `.` or `..` part are sent as given and name their files; eight forms of empty parts list once, with no `read_as`. Paging: the other reading's later pages stay in it, and the literal reading's in it, each with tokens tied to their prefix and not, one lookup per call; a full literal page followed by an empty one never continues in the other reading; a later page with another `limit` stays in the other reading; a prefix not in Bielik's form makes no check; `start_after` keeps the literal reading, with no check, also past the literal matches; a relative directory under the client's root is compared resolved, and a prefix that holds the root repeats it. The field's text says relative, claims no silent zero, names no internal document and no other tool. Through PPAM's readers: an answer that echoes `read_as` before or after its list reads the same paths in D2 and P6, in both layers, and the same A1 count. `test_files_wrapper.py`'s M-12 test checks the new text.
- **`create_file`'s refusal** (`test_files_wrapper.py`): the refusal's text names no tool the module registers (FastMCP's own frame, "Error calling tool 'create_file'", is the call's), says nothing was created and why, keeps `enotdir`, and no PUT is sent.
- **M-92** (`test/unit/modules/test_directory_metadata.py`): Bielik's call on the directory, with and without the trailing slash, answers the note, with the requests in order (the lookup, the PUT, the type read by id); a regular file's answer is unchanged; a directory given by id says so with no lookup; four type reads that fail (500, no `type`, not JSON, a not-found) leave the answer as it was with no error; a failed write raises and reads no type; a refused `metadata_type` sends nothing; the description is unchanged; an A1 answer that echoes the note counts the same. `test_path_resolver.py`'s request table now has the type read after `set_file_metadata`'s PUT (by path, by id and under a root).
- **The reasoning record** (`test_openai_compat_reasoning_and_limits.py`, through the real OpenAI SDK on a mock transport): each round keeps its text, the last one included (L-1's shape); the `reasoning_content` field kept and named; a long text keeps its head and tail and counts the cut; a text at the bound is kept whole; a `length` round keeps its text (M-80's shape); a reasoning that is not text is not stored; every request body is what the adapter sent before (the stored keys and the cut marker in none, the earlier rounds' reasoning sent back whole).
- **M-93** (`test/unit/api/test_qos_unmet.py`, 33 cases, on the API with the flag and on the tool through MCP): fewer matching storages than copies is said, with the requests in order (the creation, then one evaluation in the file's space, its body `{"expression": ...}`), for 0 storages and 2 copies, 0 and 1, 1 and 2 (one provider), 2 and 3, and Bielik's two providers joined by `&`; enough storages (2 of 2, 1 of 1, 3 of 2, 2 of 1) leave the result as it was; the deprecated list is read when the current one is absent; a storage listed twice is counted once; fifteen failed evaluations add nothing and raise nothing (403, 500, 400, no list, not a list, an entry that is not an object, not JSON, a body that is a list or null, and, after the narrow review, a storage whose id is a list, an object, a number, missing or empty, and a list mixing a duplicate with an entry without an id), and so does an unreachable provider; a failed creation raises as before and evaluates nothing; an id with no space evaluates nothing; without the flag nothing is evaluated; the tool states it and its description does not change; the sentence names no tool, no path, and neither "transfer" nor "fulfilled". Paired with PPAM's oracles: A5's and P3's verdicts in both layers, and `meetable_rule_added`, are the same with and without the note for three expressions; P3's reading of an answer that echoes the note is unchanged, and A5's answer is unscored. The module failed at collection before the change (no sentence); with the sentence alone, 22 cases failed and 22 errored, the 3 that passed being the sentence's own. `test_path_resolver.py`'s request table has the evaluation after the tool's POST, and `test_qos_wrapper.py`'s rule by a provider's id registers it. The narrow review's findings were reproduced by 5 more failing cases before their fix.
- **Live tests.** None was run. No live test calls `list_files_recursively` with a prefix, reads `set_file_metadata`'s answer, or calls `evaluate_qos_expression`.

## Surfaces

Recomputed with the harness's renderer (`make k2val-surfaces ROOT=<this checkout> PANEL=1`) and `make -s tools-manifest | sha256sum` (no `ONEDATA_MCP_TOOLS`) for the default list, and recorded in `benchmark/k2val/surfaces.py`; the in-process test checks every recorded set. Only change 1 moves a surface: `list_files_recursively`'s `prefix` field.

| Selection | Before (master `75e31b3`) | After batch 5 |
|---|---|---|
| FILE_TOOLS (LC, LCn, LCo, LCp, LCi, CD, CDn, CDo, CDp) | `69695035f45cd9235d207b5a8ff42c4cf3647f5313a30636ba684d6482bf8c8b` | `38b59e1ca75019da6d0cd4217c2f4cc229268fb2c286a5f3bbdcc973c0ebf496` |
| PPAM's D2 | `e32e93fd756d20cf75d68568f13cc4a8831feb977d8f6923741b0793734fe21b` | `beadd78e1e8b8f3a8685c59a284ac7ed3f2904d5105b270b0d2126a66c23aba8` |
| PPAM's D3 | `aa3db186931f9205c44395e88412fe03d0a2247baf3afca69ab0e0ca635ef729` | `125bf373af87d8a349ab0a9ade3f355c36f30613fb0e7461eab8a7b1134b70e2` |
| PPAM's A1 | `a696143f5beeb97f140e5d39d4192106b6e0eb567e56df945f58802b41bb28c0` | `260542f9bf7b3b279b6f2fc4b9e5e2b60c7413efec548443ac7db93069cb7c12` |
| PPAM's A2 | `590c30d14b86ff85e754751d52ba37b8f80486faddbbe2de3285fb7d724c5f51` | `a7122928c9b4ee2345ba9edab1c93350c2b3cdc31b988e289afc28bbbde74e9e` |
| PPAM's P2 | `a918b8e3720bfccb85f3068e55828fe5b82188b027908ac878282d6c59699569` | `09b5f64045750643aafedc91f5b5027ddfd707c4760ebf61ab151c4507a505c6` |
| PPAM's P6 | `c64ebe0c751bbe7e4c5042b3a83e6d38bc58ef6b8cabffee34bd1ff99c31820f` | `aa19cf6091339f6389a3f8e390f7569c6249481e6cbd543fa371cb30b7a3211b` |
| the default list (23 tools) | `9481ef717006f15c9244c30c7c435f0a865ea9a1a214cba1139fb12e7f8ddf83` | `40aea2e1a4f0a16c90a40c7675491d2da43ddcf0929e65b38dc9d6203a73f91d` |
| K1, K2, RC_TOOLS, RE_TOOLS, ST7_TOOLS, PPAM's A3 to A6, D1, D5, D6, P1, P3 to P5 | | unchanged |

The pinned server's tables (master at #72, `c5a47c4`) and the snapshot's do not change: phase A's records keep their surfaces.

## Validation plan

The rules are design/22's and design/24's: check `$VALFED_HOME/HOLD` and the study coordinator's limits before each run, start from `make valfed-up && make valfed-reset && make valfed-check`, and never let two runs that share a config overlap (design/10, "The load rule"; a config's runs share its space). The server under test is this code at its merge commit, run in process from a runner of its own (its own checkout and `uv sync`), as batch 4's runs are; each run's `in_process_server` record names the server it measured. Each result is compared trial for trial with the same config's phase-A records of the pinned master (`ppam-master-<config>`; design/21).

**After round 1 and batch 4.** Phase B's round 1 (`ppam-b1-<config>` and its validation lane, from a runner at `ff5ce54`) and batch 4's runs (`b4-ppam-a6-bielik`, `b4-ppam-a4-<config>` and `smoke-batch4-1`, from a runner at `75e31b3`) are in flight. Batch 5's runs come after them and never overlap a run of the same config: Bielik's runs below start only when `ppam-b1-bielik`, `b4-ppam-a6-bielik` and `smoke-batch4-1` have ended, and the Qwen3.6 run only when `ppam-b1-qwen36` and `b4-ppam-a4-qwen36` have. The run ids keep the rounds' records apart.

**Timing.** Qwen3.6 retires on 21 December, so its run below must start before then or not at all. The HPC models go offline on 19 December at about 10:50 UTC; Qwen4 is back about 20 December, Nanbeige and Inkling possibly not before about 22 December. A config not served when a run starts is left out, and the run's report says so. Bielik is served on LLM Lab.

From the harness's worktree, with `SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem` and `ROOT=$VALFED_HOME/evidence/k2val`:

### M-12 and M-92: Bielik, PP-D2, PP-A2 and PP-A1 at K=8

    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=bielik \
      K2VAL_SCENARIOS=PP-D2,PP-A2,PP-A1 K2VAL_K=8 K2VAL_RID=b5-ppam-bielik K2VAL_ARTEFACT_ROOT=$ROOT

24 trials. What each measures, against phase A's 16 D2, 15 A2 and 16 A1 trials on master:
- **D2 (M-12):** whether Bielik's call, the directory with the prefix `d2/datasets/`, now lists the three files with `read_as`, and whether its answers pass PPAM's D2. Phase A: 0 of 16. A failure after the listing is the model's, classified as phase A classified them.
- **A2 (M-92):** whether, after the note, Bielik tags the files (the federation axis), or answers "done" against it. Phase A: 0 of 15. An answer that repeats "done" after the note is the model's (the fact was in front of it).
- **A1 (M-92):** A1 passed 16 of 16 with the same one call on the directory, because its oracle reads only the count. The note may change that either way; any new failure is reported beside its trace, and is tool-attributable only if the note's text, not the fact, led to it.

### M-93: Bielik, PP-P3 at K=8

    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=bielik \
      K2VAL_SCENARIOS=PP-P3 K2VAL_K=8 K2VAL_RID=b5-ppam-p3-bielik K2VAL_ARTEFACT_ROOT=$ROOT

8 trials, against phase A's 16 P3 trials of the pinned master (15 with no answer). What it measures: on master Bielik's rules were refused by the provider check, then made with real ids that no storage pair could meet; each such rule's answer now carries the note. Whether Bielik then stops polling and answers, writes a rule that can be met (two providers joined by `|`), or polls anyway is what the run shows. A trial that reads the note and polls to the cap is the model's (the fact was in front of it). PPAM's P3 acceptance is unchanged, so a trial that answers after an unmeetable rule may now PASS PPAM's rule where phase A's ran out of rounds; the report gives `meetable_rule_added` beside it, as design/21 does. Run after `b5-ppam-bielik` (the same config), never beside it.

### The reasoning record: Qwen3.6 before 21 December

Qwen3.6's 12 empty final answers in phase A's 288 trials fell in A2 (4), A4 (3), P3 (2), A6, P2 and P6 (1 each); PPAM's run had three, in A2, A3 and P3. A small run may draw none. With LLM Lab's time allowing, the 18 scenarios at K=8 (144 trials, about six empty answers at phase A's rate); otherwise those seven scenarios at K=8 (56 trials):

    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=qwen36 \
      K2VAL_SCENARIOS=PP-A2,PP-A3,PP-A4,PP-A6,PP-P2,PP-P3,PP-P6 K2VAL_K=8 K2VAL_RID=b5-l1-qwen36 \
      K2VAL_ARTEFACT_ROOT=$ROOT

It measures what the record now holds: for each trial with an empty final answer, whether the last round's `reasoning_text` holds the answer, and which field the endpoint used. Its verdicts are also a measurement of this server for Qwen3.6, read beside `ppam-b1-qwen36`. If it cannot run before 21 December, L-1 stays as phase A recorded it, and the record serves the other reasoning configs (Qwen4, Nanbeige, Inkling and DeepSeek on later runs).

### The tools' scenarios at K=3 on the smoke set

design/10's rule for a stable tool's changed text, result or behaviour: its scenarios on the smoke set at K=3, `haiku-low` with `nanbeige` and `inkling`, and `bielik` standing in when they are not served (design/22, design/24).

    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_MODELS=haiku-low,nanbeige,inkling,bielik K2VAL_K=3 K2VAL_RID=smoke-batch5-1 \
      K2VAL_SCENARIOS=LCo,LCp,CDn,PP-D2,PP-A1,PP-A2,PP-A3,PP-A4,PP-A5,PP-P2,PP-P3,PP-P6 \
      K2VAL_ARTEFACT_ROOT=$ROOT

12 scenarios × 4 configs × 3 = 144 trials. Why each: PP-D2 requires `list_files_recursively`, and PP-A1, PP-A2, PP-P2 and PP-P6 use it to enumerate their files (A1 and A2 also draw M-92's note); PP-A3 and PP-A4 require `set_file_metadata`, which now reads the target's type after every successful write (a request with no visible effect on a file, but a change to every call); LCo is the recursive listing's natural panel scenario, and LCp the one where models took its files-only answer for the directory (M-48, M-70); CDn is where `create_file` of the refused shape was drawn (design/16, Qwen3-Coder CDn #0); PP-A5 and PP-P3 require `add_file_qos_requirement`, whose answer now evaluates the rule's expression (change 6), and draw the note whenever a config writes `geo=EU` or one provider for two copies. PP-D3, which offers the tool without needing it, and LC, LCn and LCi would cost 48 more trials and show only that the changed field does not draw the tool into a task that does not need it. Bielik's PP-D2, PP-A1, PP-A2 and PP-P3 here overlap `b5-ppam-bielik`'s and `b5-ppam-p3-bielik`'s config: run them one after the other, never side by side. The tools stay stable if no new tool-attributable failure appears (design/10, "Staying stable").

### The coverage to expect, stated plainly

- **M-12's other reading** is drawn only by a prefix that repeats the directory's path and names nothing: Bielik in every D2 trial of phase A, no other config in the store. Bielik's run should draw it; in the smoke set, PP-D2 on Bielik likely draws it, the others likely not.
- **Later pages under the other reading, and the check that decides them:** D2's three files fit one page at the default limit (10) and at Bielik's 100, so no recorded form pages under it: likely NOT VERIFIED, as is what 25.0 does with a token and a prefix (both behaviours are held by the unit tests only).
- **The `.` and `..` refusal and the dropped empty parts:** no recorded prefix has either; likely NOT VERIFIED.
- **M-92's note** is drawn by Bielik's A1 and A2 calls; the other configs tag files, so they should never see it.
- **`create_file`'s refusal** is drawn only by a `create_file` with empty content under a name with no extension; Qwen3-Coder drew it in CDn, and it is not in the smoke set. Likely NOT VERIFIED.
- **M-93's note** is drawn by any config that adds a rule the storages cannot meet: in phase A, Bielik in P3, and the configs that wrote `geo=EU` or `country=EU` in A5 and P3 (most of the 165 PASSes with no meetable rule). The smoke set's PP-A5 and PP-P3 should draw it; the evaluation failing (no note) is likely NOT VERIFIED.
- **The reasoning record** is filled by every round with reasoning on every OpenAI-compatible leg run from a runner at this commit; whether it shows L-1's answers depends on drawing an empty answer.

## Round 2: results, first part (classified 2026-12-20)

`b5-ppam-bielik`, `b5-ppam-p3-bielik` and `smoke-batch5-1` were folded into round 2 (design/23, "Round 2"), which measures
batches 4, 5 and 6 together on master `f7acc2a` (tree `b0983a3977`). Classified so far: the `ppam-b2` runs that have ended
(design/23, "Round 2: results, first part") and Qwen3.6's batch-5 run, `b5-l1-qwen36`. Not yet: `ppam-b2-bielik`, which holds
every scenario M-12, M-92 and M-93's loops were seen in, and `b2-smoke-1` (LCo, LCp, CDn). Per-trial entries:
`design/23-evaluation-design/round-2-classified.json`.

**M-12 (change 1).** Pending (Bielik). In round 2 no other config drew the second reading; the classified configs' D2 trials
hold one call with a prefix (DeepSeek-V4.1, the space's root listed with the path from it, naming the files), and D2 passed
every valid trial in both layers. Read again for this, round 1 holds a second family's draw, not recorded then: Inkling D2 #2
listed the directory with Bielik's prefix (`d2/datasets/`), got the empty listing, listed again without it, and passed. The field's shorter text (D2's surface moved) cost nothing
measurable.

**`create_file`'s refusal (change 2).** Not drawn (no empty, extensionless `create_file` in any classified trial).

**M-92 (change 4).** Pending (Bielik). The note was never drawn: no other config set a directory's metadata. The type read
after every write cost nothing measurable: A1 to A3 passed every valid trial in the corrected layer (their PPAM-layer
failures are the `custom` alias and the returned id, L1, as before).

**M-93 (change 6), the note on other families.** Bielik's loops are pending. The note is also drawn by every rule the
federation's storages cannot meet, so round 2 measures it on every config that writes `geo=EU` or `country=EU`. On the eleven configs classified, against round 1 (same configs, no note):

| | A5, round 1 | A5, round 2 | P3, round 1 | P3, round 2 |
|---|---|---|---|---|
| valid trials | 88 | 88 | 88 | 88 |
| the note drawn | (none) | 75 | (none) | 71 |
| a new rule after the note (of them meetable) | | 20 (19) | | 43 (42) |
| a rule the federation can meet, added in the trial | 16 | 27 | 48 | 55 |
| corrected PASSes with no such rule | 64 of 80 | 53 of 80 | 23 of 71 | 13 of 68 |
| stopped after the note, with no poll and no new rule | | 39 | | 17 |

- **What it did, as built.** After the note, models wrote rules this federation can meet: both providers' ids joined by `|`
  (DeepSeek-V4, GLM-5.3, Qwen4, Nanbeige, Inkling in P3, nearly all, and Gemini 6 of 8; GLM and Nanbeige in A5,
  half). Those rules then read
  `fulfilled` (batch 6's status; design/26). A5's answer is never scored, so its better rules change no verdict; P3's corrected PASSes with no meetable rule fell from 23 to 13.
- **What it cost: Gemma's P3, 8 of 8 PASS to 0 of 8, in both layers.** Gemma wrote `geo=EU` as before, drew the note, and
  answered in two rounds that the replication could not be done, quoting the note, with no follow-up read; P3's brief asks
  for one ("verify by polling") and both of PPAM's layers require it. In round 1 the same model polled and passed 8 of 8. The
  answers are true; the step the brief asks for was skipped because the fact made it look pointless. Classified the
  model's reaction to a true fact (L3b), as this project's rule for M-86 set before the runs (design/24, "A4's
  expectations"), with the other reading recorded: the oracle's, since the server's evaluation of the rule did what the poll
  was for, as the status read of batch 6 does for the ninth fix, which accepts a read status but not this note. Recorded as
  M-104, and for the operator (design/23).
- **Who else stopped.** Of the 17 P3 trials that stopped after the note, 8 passed because the file's QoS summary had been
  read before the rule (Sonnet low 6, Sonnet default 2; PPAM's follow-up check does not ask the order), and 9 failed (Gemma's
  8; Haiku #0, whose `country=EU` fails P3 anyway). In A5, where nothing is asked after the rule, Gemma and Gemini answered
  "done" after the note in 8 of 8 each (unscored).
- **No new tool-attributable failure.** M-104 is recorded L3b, with the oracle's reading for the operator; neither reading is
  the tool's. One answer relayed the description's polling sentence (Nanbeige A5 #2, design/26).

**The reasoning record (change 5): its question answered.** `b5-l1-qwen36` ran on batch 5's merge (`edba4ef`, tree
`724185d350ae`, two passes at one commit): PP-A2, A3, A4, A6, P2, P3 and P6 at K=8, 56 trials, 55 PASS. All 220 of its rounds with reasoning text recorded `reasoning_field` `reasoning` with it. Three answers were empty (L-1's shape), and the record shows
where each went: A2 #4 and A4 #4 end their last round's reasoning with "DONE" and "Done" (PASS, as PPAM's A2 to A4 read no
answer); A2 #2, the run's one FAIL, ends it with the fourth file's `set_file_metadata` call written out in the model's own
tool-call markup, which the serving stack left in the reasoning field, so the call was never made and three of four files
were tagged. Classified the model's, as round 1 classed the same shape (three of four files tagged and an
empty answer: an omission), with the deployment reading recorded beside it (L2: a well-formed call the serving stack left
in the reasoning field; M-97's class); for the operator (design/23), since it bears on round 1's omission and phase A's L-1
trials. On round 2's
server the record holds 1,851 rounds of five reasoning legs (GLM-5.3, DeepSeek-V4.1, Qwen4, Nanbeige, Inkling), all
`reasoning`, 18 cut; Nanbeige P1 #4's last round took all 16,000 tokens, its recorded tail the hex digits of an id repeated
(M-80). DeepSeek-V4 and Gemma return no reasoning text.

**Qwen3.6's last run, on this batch's server.** Besides the record: A4 5 of 8 copies short, each followed by a second write
(as batch 4's run); P3 8 of 8 PASS with the note drawn 10 times, every trial polling after it; and the form M-103 fixes
recurred twice (`list_space_transfers`' `file` without the space), on a server without that fix (batch 6). Qwen3.6 retired on
21 December, so batch 6's reading of that form is not measured on it.

### Round 2: the second part (classified 2026-12-21)

From `ppam-b2-bielik` and `b2-smoke-1` (design/23, "Round 2: results, second part").
- **M-12 (change 1): validated.** Bielik's D2 8 of 8 (phase A 0 of 16, round 1 0 of 8), one call each, its prefix
  `d2/datasets/` read without the repeated parts and said (`read_as`).
- **M-92 (change 4): validated for A2.** A2 8 of 8 in the corrected layer: Bielik's first call, on the directory, drew the
  note, and it then listed the inbox and tagged each file (PPAM's layers fail it by the `custom` alias, L1); phase A and round
  1: 0 of 8. In A1 Bielik set the directory's metadata in every trial and tagged no file, as before; two answers now say
  `tagged=0` and why, and fail, where A1's oracle had passed the same action on the count alone (6 of 8 still say 5). The two
  are the model's: the files were never tagged; the note made the answers true.
- **M-93 (change 6): validated for the loops it was built for.** Bielik's P3 8 of 8 (master 1 of 8; round 1 3 of 8, 5 at the
  round cap): 17 notes, then in every trial a rule both providers can meet, read `fulfilled` by the tool, and one summary
  read; 8 polls in all against 219 in round 1, 56 rounds against 242. A new loop in A5: two trials added the same two
  unmeetable rules again and again, 75 and 77 calls, each drawing the note, to the round cap (M-105). Gemma's P3, the first
  part's cost, is the oracle's by the operator's decision (the corrected layer's tenth fix, design/23).
- **The smoke set (`b2-smoke-1`):** LCo 12 of 12 (the field's text); LCp as in round 1, Bielik 0 of 3, answered from the first
  of twelve pages. Change 2 (`create_file`'s refusal) not drawn.

## Readers and oracles

No reader, oracle, rubric or scoring rule changes. `read_as` and the note are read by no oracle; each was read back as an answer through PPAM's readers (D2's and P6's paths, A1's count), since models echo a tool's words, and neither adds a path or a number (paired tests above). The recorder stores a result as JSON, capped at 8 KiB: the note adds about 100 characters, `read_as` about 140.

## Next-batch candidates

Seen while building this batch, not built:
- **The prefix forms the narrowing dropped** (section 1, "Why so narrow"): M-12's first case (`/d2/datasets/alpha`, a space-relative path with a leading `/`), the directory's path with a name after it (`d2/datasets/alpha`), one repeated part (`datasets/`) and the whole path from `/`, closed or not. None was drawn in a recorded trial (Bielik's 16 D2 calls are the only repeating prefixes in the evidence store). Each would need a sign that tells it from the ordinary prefix the narrow review showed it can be: for example, that no subdirectory named like the repeated part exists (one more request), before the rest is read inside the directory.
- **`start_after` given as an absolute path** (`list_files_recursively`): the form the tool's own answers show sorts before every relative path, so the listing starts again from the first file, silently. No structured sign exists to key a second reading on; a candidate is to read a `start_after` that begins with the directory's path without it only when the prefix is read so too. No record shows it drawn.
- **The rewrite to absolute paths keys on the argument before root resolution** (`list_files_recursively`): a directory given relative to the client's MCP root gets relative paths, against its comment. No recorded leg has roots.
- **Internal documents named in stable descriptions** (C-55): `list_files_recursively`'s description still names `M-6`, `set_file_metadata`'s `M-4` and `create_file`'s `M-11`. Each removal moves a surface; the `prefix` field's was removed here only because its sentence had to change.
- **M-93's refusal** (section 4): refusing a rule the space's storages cannot meet, rather than stating it, was not chosen (the operator, 2026-12-19); it would move A5's and P3's verdicts in other families.

## External review

Gemini 4 Neon XHigh, jailed (the packet built as batch 4's was; the gate-only pass first, PASS: no site, extra-pattern or study-token hit), on the five commits against master `75e31b3`, with design/10, design/24, `api/metadata.py`, `api/qos.py`, the PPAM oracles and three files of the Oneprovider 25.0 swagger (the recursive listing's request, its answer and its path) as context. The adapter's one site-pattern hit, a line of its header's list of hosts outside the diff, was redacted in the packet's copy. Verdict: not ready, no BLOCKING and 3 MAJOR, all on change 1. Each was reproduced by a test that failed first, and fixed:

| Finding | Reproduced | Fix |
|---|---|---|
| MAJOR: each listing of a call looked the directory up again: two lookups where design/25 said one request, and two directories if the path changed between them | yes: Bielik's call made two lookups, a later page two | the directory is looked up once per call (`listing_parent_id`) and every listing of the call lists that id (`list_files_recursively`'s `parent_id`); errors still name the path |
| MAJOR: `_names_nothing` took an empty page marked `isLast: false` with a null or empty token as a whole listing | yes: two cases; also a token that is not a string | `isLast` false is never whole; only a null or empty token counts |
| MAJOR: test gaps: the lookups unasserted; a closing `/` on a non-empty rest; dotted whole parts that are names; the client's root inside the prefix; the start of the path; a failed literal listing; `start_after` past the literal matches; a changed `limit`; the empty-parts cases' answers | the gaps, yes; the code passed each added case but the lookups and the two `_names_nothing` cases | the cases added (Tests) |

Writing the whole path's case for the third finding showed that the first form never read a prefix that is the directory's whole path without its closing slash, on a wrong reason recorded in section 1 (D2's lookalike directory, which is beside the listed directory, not in it). Such a prefix now reads as every file under the directory: every file there starts with it. An unclosed last part at the end of a shorter run stays literal.

**The verification (2026-12-18, the same reviewer, `build-b5v.sh`; the gate-only pass first, PASS),** with the first review and the diff of the fixes beside the whole batch: MAJOR 1, 2 and 3 RESOLVED; the tests fail on each mutation it named (a second lookup restored, the `isLast` check removed, the closing `/` dropped from the rest, every dotted part refused, the root left out of the comparison). One new MAJOR, in the whole-path case: the leading `/` is dropped before the comparison, so a bare `omcp-x` listing the space `/omcp-x`, a one-part path, matched it, and a prefix meant as the start of names (`data` listing `/data`) read as every file in the space when none started so. Reproduced by a test that failed first, and fixed: the unclosed whole-path case needs the prefix's leading `/`; without it the prefix is literal (`omcp-bielik/logs-x/d2/datasets` too), and a closed part still repeats as before (`omcp-x/` on the space reads as every file, as `query_by_metadata`'s path does in batch 4). The round stops there, as set before it: the fix is one condition, pinned by tests written first, and was not sent for another round.

What the review verified: the literal reading wins whenever it names a file; a directory given by id, an inaccessible path, a page with a token and an answer without `files` never take the other reading; no input lists outside the given directory (the prefix is a filter, never joined to the path); the comparison handles a leading `/`, `//`, a trailing `/`, an unclosed last part, a partial overlap and the longest run; the dot refusal refuses only whole `.` and `..` parts and keeps dotfile prefixes; dropping empty parts changes no prefix that could name a file; change 3 resolves once, reads the type by that id, says "directory" only of `DIR` and never fails a write; change 4's text never reaches a request, and its bound is exact at and around 8,192 characters; no model-facing text names a tool, and `read_as` and the note hold no path or digit; the seven moved sets are the ones that offer the tool. It found one inexact sentence in section 4 (an expression with a space is refused for its space, not as an expression), corrected. Not verified by it: the tests run (it runs no command), 25.0's behaviour on a token sent with another prefix and on a one-entry empty page, the readers outside the packet, and the phase-A counts.

**The narrow review (2026-12-18, at the coordinator's request; `build-b5p.sh`, the gate-only pass first, PASS).** The prefix logic as it stood after the verification's fix (`cc67a48`, which no reviewer had seen), its tests, section 1 as it then read, and the verification's answer. Two questions: (a) does the code do only what section 1 says; (b) every input where the second reading gives files the caller did not ask for, beyond the stated residual. Verdict: (a) the code matched the section, no counterexample (not verified: whether 25.0's lookup resolves `.` and `..` in the directory's own path, which the comparison does not normalise; whether 25.0 ties a token to its prefix). (b) Three ordinary misreadings: a filter inside an existing subdirectory named like the tail; a rooted path to another place whose first part is the tail's; a name's start with a stray leading `/` on a space root. And three contrived ones: a longer repeated run over a shorter one with a name after it; a `start_after` written like the prefix; files deleted between pages. On the coordinator's direction (an ordinary misreading shrinks the heuristic to the narrowest case Bielik showed), the rule now reads only Bielik's form (section 1, "Why so narrow"). Each named input was written as a test, 18 failed first, and every one now keeps the literal reading. The narrowed rule was not reviewed again.

**The narrow review of change 6 (2026-12-19, at the coordinator's direction; `build-b5q.sh`, the gate-only pass first, PASS).** M-93's change alone, against the batch before it, with PPAM's oracles, the scoring module and the swagger's evaluation and requirement paths. Verdict: not ready, 2 MAJOR, both on the storage list's parsing. A storage whose id was unhashable (a list, an object) raised after the rule was created, outside the evaluation's guard; entries with a missing or empty id were counted by the list's length, so a malformed answer could state a false shortfall or hide a real one. Tests for each shape failed first (5), and the fix makes every storage carry a non-empty string id, or nothing is said. What it verified: the endpoint, the body, the space id, the list read and the comparison against `replicas_num`; no evaluation on a failed creation, without the flag, or more than once; every failure path silent; the note's text exact for every count, naming no tool and neither of P3's words; PPAM's A5 and P3 verdicts and P3's reading unchanged with the note, and A5's informational reading flipping on "cannot" with no effect on any outcome; scoring's reader of the requirement id unbroken; the endpoint is a synchronous evaluation independent of the requirement's processing. Not verified by it: the helpers outside the packet, whether a storage can hold more than one replica, and the privilege for adding a requirement (corrected in the text above). No further round, as directed.

## Records

The findings log's M-12 reads "Fixed (batch 5, design/25); pending validation", with a "Fix (batch 5)" paragraph; M-92 and M-93 the same (M-93 by the operator's decision, after its assessment); M-94 and M-31 gain the assessments of section 4; M-81 a batch-5 note on the refusal; the new M-96 records the reasoning gap and its fix. The catalogue's C-4, C-128 and C-129 read Fixed (batch 5), C-130 and C-33 gain the assessments, C-117 the note, the new C-132 the harness change, and the counts are recounted from the Decision fields. `research/mcp-design-insights.md` gains, in section 3.2, M-12 under the reading of the form the model gave, with what stands in for a not-found when there is none and how a reading stays the same across pages without memory; M-92 as a fact about what a write acted on; M-93 as a fact about a rule, counted when it is added; and in section 3.8 why the refusal was not made.
