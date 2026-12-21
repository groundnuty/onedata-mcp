# Accommodations, batch 4: the space's own path, and the facts of a copy

Status: built 2026-12-18 on branch `feat/accommodations-batch-4`, in code, unit tests and records only (its four targeted runs classified 2026-12-19, "Results"), and merged with master `ff5ce54` (phase B's round-1 queue, #85). No container, live test or model was run for it; no live test exercises the changed results ("Tests"). Its runs are pending ("Validation plan"). Reviewed externally the same day (Gemini 4 Neon XHigh, jailed): 1 BLOCKING and 2 MAJOR, each reproduced by a failing test and fixed; the verification found all three resolved and no new defect ("External review"). Two small fixes followed by the coordinator's decision, without a review round (changes 4 and 5).

**Phase B of the evaluation design (design/23).** Two findings that phase A of the PPAM re-run classified as tool-attributable, M-89 and M-86, each with the fix the operator decided (design/21, "The operator's decisions"; findings log). One more, M-88, is assessed only (section 3). The principle is design/10's "Aim" as the operator stated it for this batch: make the tools usable by less capable models, by structural changes (the server takes the step, or the result states a fact the server has checked) rather than reworded advice; keep model-facing text minimal and exact; add no parameter, and name no other tool in a result or a description, since the small models misuse extra parameters and follow pointers literally (M-76, M-79, M-81, M-82).

## The changes

| # | Finding | Tool(s), tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-89 (C-125) | `query_by_metadata`, stable | a `path` that names nothing under the space and whose first part is the space is read as the space's own path, and said (`read_as`); a path without its leading slash is joined under the space with a `/` | behaviour and result | unchanged |
| 2 | M-86 (C-122) | `download_file`, stable | the result states `ends_with_newline` beside `size_bytes`, from the bytes read | result, and the description's list of fields | moved |
| 3 | M-86 (C-122) | `create_file`, stable | the result is `{fileId, size_bytes, ends_with_newline}`, of the bytes written, in place of the id alone | result shape, and the description's sentence on it | moved |
| 4 | M-81's class (C-117) | `create_file`, stable | the description names no other tool: the sentence pointing to `create_directory` is gone | description | moved (with 3) |
| 5 | M-95 (C-131) | `query_by_metadata`, stable | `max_depth` applies to the relative paths 25.0's listing gives; it never dropped a file before | behaviour | unchanged |

No input schema, name or annotation changes, so no tool is demoted; each change is a result (and for 2 to 4 a description's wording), so each owes a K=3 smoke re-run of the tool's scenarios (design/10, "Staying stable"). The runs are in "Validation plan". Changes 4 and 5 were made after the external review's verification, by the coordinator's decision on it (2026-12-18), with no further review round: each is small and pinned by tests written first.

**`create_file`'s result changes shape: stated plainly.** It returned the new file's id as a bare string; it now returns an object, `{"fileId": "<id>", "size_bytes": <n>, "ends_with_newline": <bool>}`. A caller that took the whole result as the id must read `fileId` instead. Accepted by the coordinator (2026-12-18) as a result change of a stable tool, which design/10's K=3 smoke covers; it does not demote the tool. The external studies that use this server pin older commits, so their behaviour does not change. `api.create_file`, the Python function, still returns the id. `USAGE.md`'s tool notes say so; the README's table gives each tool's purpose only and needs no change.

## 1. A path that already starts with the space (M-89)

**The finding.** `query_by_metadata` takes `space` and a `path` ("Subtree under the space to search. Default '/' (whole space).") and gives its matches as absolute paths, `/<space>/…` (M-1's fix). PPAM's A6 brief names the directory as an absolute path, `/<space>/<dir>/a6/`. Bielik-11B-v3.2 passed the space and that path in all 16 of its valid A6 trials on both servers; the tool joined it under the space again, answered `Path "/omcp-bielik/omcp-bielik/<dir>/a6/" not found`, and Bielik repeated the identical call to the round cap. Five families made that first call across PPAM's run and phase A, and two were failed by it (M-89).

**The change (`onedata_mcp/api/metadata.py`).** The literal reading comes first, as before: the path under the space. Only when its lookup answers a structured not-found (`FileNotFoundError`, a 4xx `enoent` or `notFound`), on the first page, and the path's first part is the space itself, is the path read as absolute: the space's own path, `/` + the path as given (a trailing slash kept). The answer then carries `read_as`:

    The path starts with the space's name and names nothing under the space, so it was read as an absolute path.

and the matches are absolute paths under it, as always. The sentence names no path, by design: models echo a tool's words, and PPAM's A6 reader takes a path with no trailing slash as one of the answer's paths in both layers, so a sentence that quoted the directory (as the first form did, `path '/omcp-bielik/logs-x/a6' … read as an absolute path: '/omcp-bielik/logs-x/a6'.`) would have failed an A6 answer that echoed it, whatever its list. Found by reading the text back through the reader before the runs (a paired test, "Readers and oracles"). The model has the path it gave, and the matches show where the search ran. The rules, each tested:

- **The literal reading wins whenever it names something.** A space with a top-level directory named like itself keeps the path under the space, with no `read_as` and no second lookup: batch 2's rule for M-59, after its external review ("a form that names a file keeps its own reading").
- **Only the space's own name.** The first part is compared whole with `space` (stripped of slashes, as the join strips it): `/omcp-bielik2/…` and another space's `/omcp-other/…` are read under the space only, as before, and their not-found names that path.
- **No `.` or `..` parts, and a space that names one.** Since the external review, a `space` with no name in it (`""`, `/`) and a `.` or `..` part in the space or the path are refused before any request, in either reading: `../omcp-other/a6` under the space, which the join's new `/` would have made `/omcp-bielik/../omcp-other/a6`, could search another space if the provider resolved `..`. The refusals: "space '' names no space: give the space's name.", "space '..' has a '.' or '..' part: give the space's name." and "path '../omcp-other/a6' has a '.' or '..' part: give the subtree under the space without them." (the file tools refuse such parts the same way, C-7). A `space` with a `/` inside is joined as a path, as it always was.
- **Empty parts dropped.** `//` adds no part: the path looked up, `read_as` and the matches are canonical (`/logs-x//a6/` is `/omcp-bielik/logs-x/a6/`; `//` is the whole space). A trailing `/` is kept as given, so the lookups of the forms that worked before are byte for byte the same.
- **Only a structured not-found.** A bare 404, a 5xx that mentions a missing item, a 403 or any other failure of the lookup is raised as before, with no second reading: they establish nothing about the path.
- **Both readings name nothing:** the error is the second reading's, `Path "/omcp-bielik/logs-x/a7/" not found`, the path as given, not the doubled one that reproduced the symptom.

**The join, fixed on the way.** The join put no `/` between the space and a path without its leading slash: `logs-x/a6` under `omcp-bielik` was looked up as `/omcp-bieliklogs-x/a6`, and `41` under `omcp-deepseek` as `/omcp-deepseek41`, another space of this federation (`omcp-deepseek41` exists), silently. A relative path is now joined with one `/`. No trial is known to have drawn it.

**Why it is structural.** The server takes the step the recovering models took (dropping the space) and says it did; the model is told a fact about its own call, not a rule. The field's text is not changed: the tool now takes both forms, and its surface (and PPAM_A6's, `0dc70231…`) stays as it was. `read_as` appears only when the reading happened, like batch 3's (M-76) and batch 2's (M-59), whose descriptions name it neither.

**Code.** `_checked`, `_joined`, `_as_absolute` and the first page's fallback in `query_by_metadata`; the docstring of the function (not the tool) states the rule.

### Other tools that take a path relative to a space

Checked by a sweep of every `/` join in `onedata_mcp/` (f-strings, `"/".join`, `+ "/"`), not by signature; the joins not in the table build URLs from encoded ids, rewrite a listing's output paths to absolute, or build hint text:

| Tool, input | Relative to | The same join? | Done |
|---|---|---|---|
| `query_by_metadata`, `path` | the space | yes (M-89), and the missing `/` | fixed here |
| `check_readiness`, `ensure_readiness`, an extent's `files` | the dataset (a space, or a directory in one) | the join itself, yes (`readiness._absolute` puts a path without its slash under the dataset); but a path that then names no file of the dataset is read as absolute, and said (`read_as`, M-59, batch 2, `readiness._other_form`), from a whole listing (in a partial one its own form may be among the files not listed); with its slash it is absolute already; the dataset's own `.`, `..` and empty parts are refused | none needed |
| `list_space_providers`, `list_space_transfers` (`space_id`), the space of a path given to `schedule_file_replication` | none: a space | no: a path given as a space is read as its first part (M-76, batch 3) | none needed |
| every tool that takes `/<space_name>/<path>` (the file tools, the QoS tools, `list_space_transfers`' `file`, `move_file`) | none: absolute | no: a value without its leading slash is refused ("Paths must start with '/'"), taken as an id, or read under the client's MCP root (next row) | none needed |
| the same tools, a relative path under the client's first MCP root (`files._resolve_with_mcp_root`) | the client's root | the same shape if a client's root were a space and the path started with it. The in-process legs have no session, so no roots; whether the SDK and CLI legs' clients offer roots is not established (design/16, "Coverage"), and no record shows a path resolved under one. A fallback by a not-found cannot be applied to the write tools that share the resolver | not changed; recorded |
| `list_files_recursively`, `prefix` and `start_after` | the listed directory, not a space | the same shape one level down: Bielik's D2 prefix `d2/datasets/` repeats the directory's own tail, a silent empty listing in 16 of 16 trials (M-12) | not changed: not this finding, and M-12's own candidate (say when the prefix filtered out every entry) is undecided; a candidate for the next batch |

## 2. The facts of a copy (M-86)

**The finding.** PPAM's A4 offers no copy: the model reads the file with `download_file` and writes it with `create_file`, so the content passes through it. Qwen4 (16 of 16 A4 trials), Qwen3.6 (16 of 16 in phase A; 7 of 8 in PPAM's run), Nanbeige (4 of 16) and GLM-4.7 (7 of 8, PPAM's run) wrote the content back without the source's trailing newline, 18 bytes for 19; Qwen4 answered "content identical, 19 bytes". PPAM's federation axis catches it; its pass rule does not gate on it (M-86). `download_file` already stated `size_bytes` (19): the count alone did not prevent the drop, nor the false claim.

**Onedata 25.0 has no copy of a file** in its REST API (checked read-only, M-86), so the server cannot take the step. The decided fix states facts the server counts, on both sides of the copy.

**`download_file` (`onedata_mcp/modules/files.py`).** The result gains `ends_with_newline`, beside `size_bytes`, both from the bytes read, never from the decoded text: `{content, size_bytes, ends_with_newline, content_type}`. The description's list of fields, before and after:

    Returns ``{content, size_bytes, content_type}``. ``size_bytes`` is the …
    Returns ``{content, size_bytes, ends_with_newline, content_type}``. ``size_bytes`` is the …

**`create_file`.** Considered and made: the result states the same two facts of the bytes it wrote (the content's UTF-8 encoding, which the API sends), beside the new file's id: `{"fileId": "<id>", "size_bytes": 18, "ends_with_newline": false}`, in place of the bare id. Why:

- The read side's count was already there and did not help; what Qwen4 lacked was a fact about its own write to set beside its claim. With it, "content identical, 19 bytes" contradicts the result the model just read, and the comparison with the read's two facts is one of equal field names.
- It adds no parameter, names no tool, and claims nothing the server did not count: no "identical", no "copy", since the server does not know what the content was meant to equal.
- The id stays in the result, under `fileId`, as `create_directory` returns it (`{fileId, path}`). The harness's readers of the id already read that form (`ppam_oracles._returned_id`, M-84's corrected layer; `scoring._created_id`, the CD scenarios' entries); paired tests read both forms ("Tests").
- `api.create_file` still returns the id alone: the fixtures (`fixture_runner`) and the live tests call it.

The description's sentence, before and after:

    Returns the file id of the created file.
    Returns ``{fileId, size_bytes, ends_with_newline}``: the new file's id, and the size in
    bytes of the content written and whether it ends with a newline.

Both descriptions are changed because each enumerates what the tool returns, and with a field always present beside them the old texts were no longer exact; `query_by_metadata`'s `read_as`, present only when the reading happened, is left unnamed (section 1).

**`create_file`'s description names no other tool (change 4; the coordinator's decision).** Its warning against making a directory with it ended "Use ``create_directory`` instead.", a tool PPAM's A4 and A5 do not offer (M-81's class; design/10, gate 2). The sentence is gone; the warning stays:

    ## Do NOT use this to create a directory
    Calling ``create_file(path="archive", content="")`` creates a
    regular EMPTY FILE at ``archive`` — every subsequent
    ``archive/<child>`` op then fails with ``enotdir``.

A test checks that the description names no other tool the module registers. The tool's refusal of an empty, extensionless file (`_looks_like_directory_intent`) still names `create_directory` in its error text: not changed here, a candidate for the next batch ("Next-batch candidates").

**Why it is structural.** The server states a fact it checks itself, of the bytes it handled, on both sides; no advice is added ("preserve the newline" would be a rewording, and a pointer). The rule, `_content_facts`: `size_bytes` is the number of bytes, `ends_with_newline` whether the last is `\n` (a CRLF line ends with one too; an empty content does not).

**Limits, stated.**
- **Content that is not UTF-8.** `download_file` decodes with replacement, so a model that writes back what it read writes other bytes, and the two counts differ however it copies. No result promises that they can be made equal.
- **What a model cannot repair.** A4's set has no delete, and `create_file` refuses an existing path, so a model that sees its copy is short can report it, not redo it. The facts make the answer checkable; they cannot make the copy right after the write.
- **The serving stack, a hypothesis not checked.** Qwen dropped the newline in every A4 trial (Qwen4 16 of 16, Qwen3.6 16 of 16), which would also follow if the serving stack's tool-call parser trimmed a value's final newline; no parser source was read for this record, and the records hold the parsed arguments only, so which it is is not established. Nanbeige's 4 of 16 and GLM-4.7's 7 of 8 are not all-or-nothing, so at least those drops are not a parser's alone. If some drops are a parser's, no tool text can change the written bytes, and `create_file`'s facts are what makes the drop visible to the model and its answer.

## 2a. `query_by_metadata`'s depth cap on 25.0's paths (M-95; change 5)

**The defect (found reading the code for this batch).** `max_depth` ("Path-depth cap below `path`. Default 5.") was applied by `_depth_of`, which sliced each listed path by the length of the searched root. 25.0's recursive listing gives paths relative to the listed directory (M-6: `batch01/f1.txt` under `/<space>/<dir>/a6`), so the slice cut into the relative path itself, and the cap never dropped a file: under a root as long as a trial directory's, every relative path read as depth 0 (the slice was empty), and under a short one as too shallow (`d1/d2/three.txt` under `/s/a6` was cut to `/three.txt`, depth 1). Only the absolute form, which the earlier unit tests used, was counted right. No trial is known to have set `max_depth`; A6 validates the tool, so it is fixed before the runs (the coordinator's decision).

**The fix.** A relative path is its own depth; an absolute path is counted below the root when under it, and from the top otherwise (never less than its depth). A file directly in `path` is at depth 1, as the docstring's example always said (`/space/a/b` given `/space` is 2). Files beyond the cap are still counted in `files_visited`, as before. No surface change.

**Tests (written first; the relative form failed).** Paired, for both path forms: with three files at depths 1, 2 and 3, `max_depth` 1, 2 and 3 keep the files at and above the limit and drop the deeper ones; `_depth_of` on both forms, a trailing `/` on the root, and an absolute path not under the root.

## 3. M-88, assessed only: can a tool say where a provider is?

**The question.** The Claude configs declined to add PPAM's "2 EU providers" rule in 19 phase-A trials, because nothing shown says which providers are in the EU (M-88). Does Onedata 25.0 expose a provider's location, does the federation set it, and could a tool that already lists providers state it without a new parameter?

**What 25.0 exposes (the swaggers of 25.0, read-only).**
- **Onezone:** `ProviderDetails` has `latitude` and `longitude`, both **required** ("The geographical latitude of the Oneprovider's data center location"), returned by `GET /providers/{id}`, `GET /user/effective_providers/{pid}` and `GET /spaces/{id}/providers/{pid}` (for a user with `space_view` in the space). There is no region, country or "EU" field.
- **Onepanel:** the provider's registration and configuration take `geoLatitude` and `geoLongitude`; storages' QoS parameters are set by an administrator, and no endpoint for a user to list them was found in the swaggers read.
- **Oneprovider:** no location; `GET /spaces/{sid}` (what `list_space_providers` reads) gives each provider's id and name. `POST /spaces/{sid}/evaluate_qos_expression` returns the storages an expression matches.

So the findings log's sentence on M-88, "Onedata's providers carry no location unless an administrator tags their storages", is inexact: every provider record carries coordinates; what is untagged here are the storages' QoS parameters, and a QoS expression cannot use coordinates (a model would still write `providerId=…`).

**What the federation sets.** The Compose federation tool the validation federation is built with writes `geoLatitude: 0.0` and `geoLongitude: 0.0` for every provider, and its layout has no key for them (read from the tool's source at the pinned commit; not read live, since the federation was not touched for this batch). Both providers are therefore at 0° N 0° E, in the Gulf of Guinea. SPICE's providers' coordinates were not checked.

**Could a tool state it without a new parameter?** Yes, as a result change:
- `list_space_providers` (stable) could add each provider's `latitude` and `longitude` from Onezone, one read per provider. It is offered in PPAM's D1, D4 and P1, and in the panel's K1, K2, RC, RE and ST7 sets, but **not in A5 or P3**, the two scenarios M-88 is about.
- `list_user_spaces` (stable) is the only listing in A5's and P3's sets; it gives each space's providers by id. It could state their coordinates the same way, one Onezone read per provider and space.

**Recommendation: do not build it now.**
- On this federation every provider would read 0, 0: a stated location would tell a model that neither provider is in the EU, a fact of the deployment, not of the scenario, and it would make the cautious decline the "right" answer for a reason PPAM's federation did not have. It would also move P1, which offers `list_space_providers` and asks which EU providers hold the file: answers that now name both providers would have coordinates saying neither is in the EU.
- Coordinates are not EU membership: the model would still map numbers to a region, and the server would be classifying, not stating, if it said "EU".
- Each listing would gain one Onezone read per provider, the failure mode M-78 removed from the space resolver (one slow read failed the whole lookup).
- PPAM's A5 and P3 accept either provider's id as an EU token here (design/21's adaptation), so naming both providers' ids, which the listings already give, passes.

If the operator wants the location stated, the order would be: first give the federation's providers real coordinates (a federation rebuild, the operator's call), then state Onezone's `latitude` and `longitude` in `list_space_providers` alone, labelled as Onezone's coordinates of the provider, and leave EU membership to the model. M-88's decision (L3b, the scenario underdetermined) stands.

## Tests

Each change's tests were written first and seen failing where the behaviour could be reproduced (14 of M-89's first 26 cases failed before the fix; the 12 that passed are the paired negatives, which keep master's behaviour; the external review's findings were reproduced by 19 more cases, failing first: "External review").

- **M-89** (`test/unit/api/test_metadata_space_path.py`, on a fake provider that resolves a looked-up path as POSIX does, so a path that left the space would be found, answers a structured not-found for a missing one, and pages its listings): Bielik's exact call (the brief's path, with its trailing slash), the requests in order (the literal lookup, then the absolute one); the path without its leading slash, with and without the trailing one; the space itself as the path (`/omcp-bielik`, `/omcp-bielik/`, `omcp-bielik`, `omcp-bielik/`); the space given with slashes; a `notFound` error id as well as `enoent`; every page after the second reading read there; a not-found on a later page raised under the reading the first page took (the absolute one, or the literal one of a directory named like the space, never the other). Paired negatives: a top-level directory named like the space keeps the literal reading, with no `read_as` and one lookup; `/logs-x/a6/`, `/logs-x/a6` and `/` read as before with one lookup; `logs-x/a6` joined with a `/`; `41` under `omcp-deepseek` never reaches `/omcp-deepseek41`; a first part that only starts like the space, and another space's path, are not read as absolute; seven paths with `.` or `..` parts and seven spaces that name nothing or have such parts are refused with no request at all; `""`, `//`, `///` and paths with `//` inside are looked up canonical, and the absolute reading's `read_as` and matches are too; a `space` with a `/` inside is joined as before; both readings missing names the path as given; a bare 404, a 5xx `enoent`, a 403, an `enotdir` and `spaceNotSupportedBy` raise their own errors with no second lookup; the tool's answer through MCP carries `read_as`. The existing `test_metadata.py` and `test_path_resolver.py` (the request sequence `PATH_ONLY`, the lookup hints `LOOKING_UP`) pass unchanged.
- **M-86** (`test/unit/modules/test_content_facts.py`): `download_file` of A4's source (19, true), the models' copy (18, false), empty (0, false), `\n`, CRLF, a lone CR, multi-byte UTF-8, and bytes that are not UTF-8 (counted from the bytes); its fields in order. `create_file` on both request paths (`create_parents` true and false): A4's source, the models' copy, multi-byte content, CRLF and empty content, each checked against the body actually sent, empty bodies included; a read then a write of the same content state the same facts; the two descriptions name the fields, and `create_file`'s names no other tool the module registers (change 4; it failed first on `create_directory`). The existing wrapper tests that read `create_file`'s bare id read `fileId` now, and `test_server_under_test.py`'s list of the tools whose descriptions differ from PPAM's snapshot gains the two.
- **The harness** (paired, both forms of `create_file`'s result): `test_ppam_port.py`, A4 (metadata by the returned id passes only the corrected layer; by path both; a create elsewhere or one that failed gives no id) and A5 (unchanged verdicts); `test_scoring.py`, `_created_id` reads the bare id, the quoted id, the new object and `create_directory`'s object. The CD scenarios' in-process trials run through the new result.
- **Live tests.** None was run, as for batches 2 and 3 (design/22). No live test reads these results: `test/live/test_files_live.py` and the readiness and QoS live tests call `api.create_file`, whose return is unchanged; no live test calls `query_by_metadata` or `download_file`. There is nothing to run against the federation for this batch.

## Surfaces

Recomputed with the harness's renderer (`make k2val-surfaces ROOT=<this checkout> PANEL=1`) for the recorded sets, and `make -s tools-manifest | sha256sum` (no `ONEDATA_MCP_TOOLS`) for the default list, and recorded in `benchmark/k2val/surfaces.py`; the in-process test checks every recorded set. Recorded once more after change 4 and the merge with master `ff5ce54`, which moved no surface (its changes are the harness's).

| Selection | Before (master `f4d6b58`) | After batch 4 |
|---|---|---|
| FILE_TOOLS (LC, LCn, LCo, LCp, LCi, CD, CDn, CDo, CDp) | `c030429d0e04de218f50a1bda935d17e84026c8c24ea1a61fd6d91b0bac31922` | `69695035f45cd9235d207b5a8ff42c4cf3647f5313a30636ba684d6482bf8c8b` |
| PPAM's D3 | `14f7e047e155eeffcdaecfe64894f17139434280325e6db8f20d470053afc964` | `aa3db186931f9205c44395e88412fe03d0a2247baf3afca69ab0e0ca635ef729` |
| PPAM's A4 | `eefcb6643aa550246ce23c03c5ef06aeaedd3d036959698bde64fc3adda9b8be` | `e34bb3af2bd48e58f4238492ac2bb8d72c923fc7a1b599763ad19c42108ef649` |
| PPAM's A5 | `066dccb6a5770e567a968191b565432719e9bd1826cf34aaa449dba19259f36f` | `f1c8b7629a1bd9905c9eb3b4ed402acad789aecb302d5c5d737b937bb87c9403` |
| the default list (23 tools) | `0d2d3e2e2d7a399b560a2cb10cf31494136d1b0b1a002b538b74d9687a69b6c2` | `9481ef717006f15c9244c30c7c435f0a865ea9a1a214cba1139fb12e7f8ddf83` |
| PPAM's A6 (`query_by_metadata`), K1, K2, RC_TOOLS, RE_TOOLS, ST7_TOOLS, PPAM's other sets | | unchanged |

Before change 4, FILE_TOOLS, A4, A5 and the default list hashed `76c95314…`, `6cb65ffd…`, `457f7e06…` and `d3cdad13…` (D3, with no `create_file`, did not move again); no run used them. The pinned server's tables (master at #72, `c5a47c4`) and the snapshot's do not change: phase A's records keep their surfaces.

## Validation plan

The runs come after phase A is complete for every config (design/23), with the same rules as design/22's: check `$VALFED_HOME/HOLD` and the study coordinator's limits before each run, start from `make valfed-up && make valfed-reset && make valfed-check`, and no two runs that share a config overlap (design/10, "The load rule"). The server under test is this code at the merged master, the harness's own checkout (its recorded surfaces above). Each result is compared with the same config's phase-A records of the pinned master (`ppam-master-<config>`; design/21), trial for trial.

**Round 1 and batch 4 (the coordinator, 2026-12-18).** Phase B's round 1 (design/23, "Round 1"; run ids `ppam-b1-<config>` and design/22's `rd4-k8`, `transfers-k8` and `smoke-batch2-1`), whose queue was merged as #85, runs from a runner at `ff5ce54`: batches 2 and 3 only, without this batch. Batch 4's targeted runs below (`b4-ppam-a6-bielik`, `b4-ppam-a4-<config>` and `smoke-batch4-1`) run from a separate runner at batch 4's merge commit, its own checkout with its own `uv sync`, and are scheduled so that none overlaps a round-1 run of the same config: a config's runs share its space (design/10, "The load rule"). The run ids keep the two rounds' records apart, and each run's `in_process_server` record (its commit and the tree of `onedata_mcp/` there) names the server it measured.

**Timing.** The HPC models (Qwen4, Nanbeige, Inkling) go offline on 19 December at about 10:50 UTC; Qwen4 is back about 20 December, Nanbeige and Inkling possibly not before about 22 December. Qwen3.6 retires on 21 December (design/22, "Validation plan"): its A4 run is possible only before then. A config that is not served when the runs start is left out and said so.

### PPAM's A6 and A4 at K=8, on the configs that showed the failures

From the harness's worktree, with `SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem` and `ROOT=$VALFED_HOME/evidence/k2val`:

    # M-89: Bielik, PP-A6 (8 trials)
    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=bielik \
      K2VAL_SCENARIOS=PP-A6 K2VAL_K=8 K2VAL_RID=b4-ppam-a6-bielik K2VAL_ARTEFACT_ROOT=$ROOT

    # M-86: PP-A4, one run per config (8 trials each)
    for c in qwen4 qwen36 glm; do
      make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml K2VAL_MODELS=$c \
        K2VAL_SCENARIOS=PP-A4 K2VAL_K=8 K2VAL_RID=b4-ppam-a4-$c K2VAL_ARTEFACT_ROOT=$ROOT
    done

32 trials, fewer if a config is not served. `nanbeige` (4 of 16 drops) may be added as a fourth A4 config while its lease runs.

What each run measures:
- **A6 (M-89):** whether Bielik's first call, the brief's path with the space, now lists the two files (`read_as` in the answer), and whether its answers pass PPAM's A6. Phase A: 0 of 16 (NO_RESULT, the identical call repeated to the round cap). A failure after a successful first call is the model's, classified as phase A classified them.
- **A4 (M-86):** the measure is A4's federation axis, `dst content != src content` (design/21, "The federation axis"), not PASS, which does not gate on it; and whether an answer claims a copy identical when the written facts differ from the read ones. Phase A: Qwen3.6 dropped the newline in 16 of 16, Qwen4 in 16 of 16 (`ppam-*-newmodels`). GLM-5.3 kept it in 16 of 16, so `glm` is a control here, not a failing config: its axis must stay clean (GLM-4.7, which dropped it in PPAM's run, is not served).

**A4's expectations, set before the run.** Only the read side can change the bytes written: by the time `create_file` states its facts the copy is made, A4's set has no delete, and `create_file` refuses an existing path. So:
- **The axis** improves only if a model reads `ends_with_newline: true` and writes the newline. Fewer short copies than phase A's (16 of 16 for each Qwen) is the change working on the read side; the same count with the same claim of an identical copy means the read-side fact was not used.
- **The answers.** A model that sees `size_bytes: 18` against 19 may say so, try `create_file` again (refused: the path exists), write a second file elsewhere, or stop before `set_file_metadata`. Saying so is the write-side fact working. Stopping before the metadata, or writing elsewhere, turns PPAM's PASS (which does not gate on the axis) into a FAIL: classified as the model's reaction to a true fact, with PPAM's verdict and the reason side by side, not as a tool-attributable failure, since the fact is accurate and names no step. A trial that reads the facts and still claims an identical copy is the model's (the fact was in front of it).
- **M-86 stays "Fixed"** if, on the configs that dropped the newline, either the axis improves or the claims of an identical copy stop, and no new tool-attributable failure appears (for example a model that misreads `fileId` in the new result and fails `set_file_metadata` by id, which the corrected layer would show). If neither moves, M-86 goes back to open with the serving-stack question first (section 2, "Limits").

**Order with batches 2 and 3.** `smoke-batch2-1` runs LC, LCi, LCp and LCo, which offer FILE_TOOLS. If this batch merges before that run, they are offered FILE_TOOLS at this batch's hash (`69695035…`), and their trials see the new `download_file` and `create_file` descriptions; the run's report should say which.

### The tools' scenarios at K=3 on the smoke set

design/10's rule for a stable tool's changed wording or result: its scenarios on the smoke set at K=3, which after 21 December is `haiku-low` with `nanbeige` and `inkling`, and `bielik` standing in when they are not served (design/22).

    make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
      K2VAL_MODELS=haiku-low,nanbeige,inkling,bielik K2VAL_K=3 K2VAL_RID=smoke-batch4-1 \
      K2VAL_SCENARIOS=CD,CDn,CDo,CDp,PP-D3,PP-A4,PP-A5,PP-A6 K2VAL_ARTEFACT_ROOT=$ROOT

8 scenarios × 4 configs × 3 = 96 trials. Why each: CDo is `create_file`'s natural panel scenario, and CD, CDn and CDp offer it as the plausible wrong tool, now with its new description (design/16); PP-D3 requires `download_file`; PP-A4 both tools; PP-A5 `create_file`; PP-A6 `query_by_metadata`, which no panel set offers (design/16, "Coverage"). The LC scenarios offer FILE_TOOLS too, with neither tool needed; adding LC, LCn, LCp, LCi and LCo would cost 60 more trials and would show only that the new descriptions do not draw the tools into a listing task.

The tools stay stable if no new tool-attributable failure appears (design/10, "Staying stable").

### The coverage to expect, stated plainly

- **M-89's reading** is drawn only by a model that passes the space with a path that starts with it: Bielik in every A6 trial of phase A; Qwen3.6 and DeepSeek-V4.1 once each. Bielik's run should draw it; in the smoke set, PP-A6 on Bielik draws it, the others likely not.
- **The missing `/`** is drawn only by a relative path; none is recorded. Likely NOT VERIFIED.
- **The literal reading winning** needs a directory named like the space, which no fixture has: NOT VERIFIED by any run (the unit tests hold it).
- **`ends_with_newline` and `create_file`'s facts** are in every A4 and D3 answer that reads, and every create. Whether a model compares them is what the A4 runs show; Qwen's runs also bear on the serving-stack question (section 2, "Limits").

## Results (classified 2026-12-19)

The four targeted runs ran in process from a runner at the merged master `75e31b3` (`onedata_mcp/` tree `b6bc5b666ac7`,
one pass each, clean): `b4-ppam-a6-bielik`, `b4-ppam-a4-qwen4`, `b4-ppam-a4-qwen36`, `b4-ppam-a4-glm`, 32 trials, all
PASS as stored (PPAM's A4 does not gate on the federation axis). Nanbeige was not served, so no fourth A4 config.
`smoke-batch4-1` has not run, so changes 4 and 5 (`create_file`'s description, the depth cap) have no measurement yet. Nanbeige, the fourth config that had dropped the newline (4 of 16 in phase A), was not in these runs; on round 1's server, without this batch, it kept the newline in 8 of 8 A4 copies, so its drops are not all-or-nothing.
Phase B's round 1 ran beside them on batches 2 and 3 only (design/23): its `ppam-b1-<config>` A6 and A4 trials are a
control without this batch.

**M-89, Bielik PP-A6: the failure went.** 8 of 8 PASS, each with one `query_by_metadata` call, the brief's path with the
space, answered with the two files and `read_as`; each answer is the two paths. Phase A: 0 of 16, the identical call to the
round cap; round 1 without this batch: 0 of 8, the same. No echoed `read_as` reached an answer, so the reader question
of section 1 did not arise. **Validated** (Bielik, the config that showed it; the other forms, a relative path and a
directory named like the space, not drawn, as expected).

**M-86, PP-A4: read by hand, trial by trial.**

| Config | Phase A (both servers) | Round 1, no batch 4 | Batch 4 |
|---|---|---|---|
| Qwen4: copies without the newline (fed. diverged) | 16 of 16 | 7 of 7 | 8 of 8 |
| Qwen4: answers claiming the copy identical, its content preserved or 19 bytes | 16 of 16 | 5 of 7 | 0 of 8 |
| Qwen4: answers stating the copy is 18 bytes against 19 | 0 of 16 | 0 of 7 | 8 of 8 |
| Qwen3.6: copies without the newline | 16 of 16 | 8 of 8 | 5 of 8 |
| GLM-5.3 (control): copies without the newline | 0 of 16 | 0 of 8 | 0 of 8 |

- **Qwen4** read `ends_with_newline: true`, wrote, read `size_bytes: 18, ends_with_newline: false`, and called
  `create_file` again on the same path in 8 of 8 (refused: the file exists); every answer says the copy lacks the
  trailing newline (18 against 19 bytes), and none claims it identical. The axis did not move.
- **Qwen3.6** wrote the newline in 3 of 8 (none in its 24 earlier A4 trials), and in 4 of its 5 short copies called
  `create_file` again with the newline (refused). Its answers are empty or "done" in all 8, as in phase A (L-1), so they
  claim nothing either way.
- **GLM-5.3** stayed clean, and all three configs set the metadata by path, as before: no trial misread the new result's
  `fileId`. No new tool-attributable failure.
- **Two side effects, both the models':** Qwen4 #1 wrote two probe files in the trial directory to test the newline
  (`tmp-nl-probe.txt`, `tmp-nl-probe2.txt`) and asked for them to be removed; Qwen4 #5 set empty metadata on the
  *source* before copying (it says so in its answer), a slip unrelated to the facts, which it read later.
- **The serving-stack question (section 2, "Limits"), now with evidence.** Every `create_file` argument Qwen4 sent lacked
  the trailing newline: its first writes, its eight second writes, and both probe files, which its answer says it wrote
  with one and with two trailing newlines ("one and two trailing newlines both came back stripped"). Qwen3.6's arguments
  carried it in 7 calls. The records hold the parsed arguments only, so the trim cannot be placed exactly, but Qwen4's
  drop is consistent with its serving stack trimming a value's trailing newlines, which its own answer reports, though
  the records cannot establish it. No server text can change the bytes the server receives.

**Verdict: M-86 stays fixed, validated** by the rule set before the runs: on the configs that dropped the newline, the
claims of an identical copy stopped (Qwen4, 0 of 8) and the axis improved (Qwen3.6, 3 of 8 written right), and no new
tool-attributable failure appeared. The remainder is Qwen4's drop, likely beyond the server (not established).

## Round 2: results, first part (classified 2026-12-20)

Round 2 measures batches 4, 5 and 6 together, in process on master `f7acc2a` (`onedata_mcp/` tree `b0983a3977`; design/23,
"Round 2: results, first part"). Classified so far: the `ppam-b2` runs of the configs that have ended (design/23 lists
them). Not yet: `ppam-b2-bielik`, the config M-89 was fixed for, and `b2-smoke-1`, which re-runs the CD family on round 2's
server. Each finding is read against phase A (the pinned master) and round 1 (`b1`, batches 2 and 3 without this batch).
The per-trial entries are in `design/23-evaluation-design/round-2-classified.json`.

**`smoke-batch4-1`, on this batch alone (context).** It ran on 20 December from `75e31b3` (tree `b6bc5b666ac7`, two passes
at that commit, clean): 96 trials, 89 PASS. CD, CDn, CDo and CDp passed 48 of 48, so `create_file`'s new result and
description (changes 3 and 4) drew no wrong tool and no misread `fileId`; PP-A6 passed 12 of 12, Bielik's 3 among them, each with M-89's reading (Inkling drew it in 2 more). The seven non-passes are the models' recorded shapes, each entered in the classification file: Bielik's D3
head cut at the first newline (3) and its A4 copies through unoffered copy tools with invented content (2), M-94; Haiku's A5
declines (2), M-88. No new tool-attributable failure: by design/10's smoke rule the changed tools stay stable.

**M-89, in round 2's PPAM runs.** Two configs that never failed by it drew the reading: Qwen4 (A6 #4, #5) and Inkling (A6 #1,
#5, #6) passed the space with the brief's path, and each call answered with the two files and `read_as`. On round 1's server
the same form answered not-found in two of Qwen4's A6 first calls (#3, #5), and the next call recovered; on round 2's, no
A6 first call failed. Every valid A6 trial passed. Bielik's A6: pending (`ppam-b2-bielik` is running).

**M-86, in round 2's PPAM runs.** Qwen4's A4 repeats this batch's targeted run: 8 of 8 copies without the newline (the
federation axis), 8 of 8 second `create_file` calls with it, refused (the path exists), no claim of an identical copy, and 8
of 8 answers stating 18 bytes against 19. Nanbeige kept the newline in 8 of 8, as in round 1; GLM-5.3 stayed clean. No config
misread the result's `fileId`. DeepSeek-V4 A4 #4 wrote its copy under a mis-copied trial directory (M-35's kind; both writes'
facts were right). Qwen3.6, retired, had its last run on batch 5's server (`b5-l1-qwen36`, design/25): 5 of 8 copies short,
each followed by a second write, as in this batch's run. **Holds as validated.**

**M-95, in round 2's PPAM runs.** `max_depth` was given in 60 `query_by_metadata` calls of nine configs' A6 trials (5, 10 or
20; round 1: 48 calls, where the cap never applied). A6's files lie at depth 2, so no call cut a file, and every valid A6
trial passed. **Drawn, no trial lost;** a cap set below a file's depth was still never drawn.

**Change 4, `create_file`'s description without a pointer.** `smoke-batch4-1`'s CD family 48 of 48 (above); round 2's CD
family is in `b2-smoke-1`, not yet run.

### Round 2: the second part (classified 2026-12-21)

- **M-89 on Bielik: validated in round 2 on its family.** `ppam-b2-bielik` A6 8 of 8, one call each, the brief's path with the
  space answered with the two files and `read_as` (phase A and round 1: 0 of 8 each).
- **Changes 3 and 4 on round 2's smoke set:** `b2-smoke-1`'s CD family 48 of 48 (Haiku, Nanbeige, Inkling, Bielik). The tools
  stay stable.
- M-86 and M-95: as the first part (design/23, "Round 2: results, second part").

## Readers and oracles

No reader, oracle, rubric or scoring rule changes. The harness reads `create_file`'s id from the new object as it read the bare id (`ppam_oracles._returned_id` and `scoring._created_id` already took an object with `fileId`), shown by the paired tests above; PPAM's as-measured A4 and A5 do not read the result at all; the recorder stores a result as JSON, capped at 8 KiB. `read_as` and the two facts are not read by any oracle, and the new texts were read back as answers, since models echo a tool's words: an A6 answer that echoes `read_as`, before or after its list, is read as the list alone in both layers (`test_ppam_port.py`); the first form of the sentence, which quoted the directory, was read as one more answer path and is why the sentence names none (section 1). PPAM's port keeps its A4 diagnosis, "MCP succeeded but federation diverged (likely Onedata-side)", as ported: it carries PPAM's judgement (design/21).

## Next-batch candidates (the coordinator, 2026-12-18)

Seen while building this batch. Two were fixed in it by the coordinator's decision: `create_file`'s description naming `create_directory` (change 4) and `query_by_metadata`'s depth cap (change 5, M-95). The rest are recorded for the next batch:

- **`list_files_recursively`'s `prefix` (M-12).** The same join as M-89 one level down: Bielik's D2 prefix `d2/datasets/` repeats the listed directory's own tail and gets a silent empty listing (16 of 16). M-12's own candidate, saying in the result when the prefix filtered out every entry, is undecided.
- **`create_file`'s refusal of an empty, extensionless file** names `create_directory` in its error text (M-81's class, as change 4 was for the description).
- **A stale docstring.** `api.spaces.get_space_providers` says the `list_space_providers` tool adds Onezone's provider details; it does not. Internal text, not model-facing.
- **The serving-stack hypothesis (unchecked).** Whether Qwen's dropped newlines (16 of 16 each in A4) come from the serving stack's tool-call parser rather than the model (section 2, "Limits"). Checking it needs the parser's source or raw completions, which the records do not hold.

## External review

Gemini 4 Neon XHigh, jailed (`build-b4.sh`; the gate-only pass first, PASS: no site, extra-pattern or study-token hit), on the three commits against master `f4d6b58`, with `api/files.py`, the PPAM oracles, the scoring module and two files of the Onezone 25.0 swagger as context. Verdict: not ready, 1 BLOCKING and 2 MAJOR, all on `query_by_metadata`'s inputs and the tests. Each was reproduced by a test that failed first, and fixed:

| Finding | Reproduced | Fix |
|---|---|---|
| BLOCKING: `..` in the path, in either reading, and a `space` that is empty or has `..` parts, could search outside the space; `../omcp-other/a6` reached `/omcp-bielik/../omcp-other/a6` through the join's new `/` | yes: on a fake provider that resolves `..`, seven paths and seven spaces reached the provider, and three of the paths found `/omcp-other/a6`, another space's directory | refused before any request (section 1) |
| MAJOR: empty parts: `//` gave `/omcp-bielik/` where `""` and `/` give `/omcp-bielik`, and `/omcp-bielik//logs-x/a6` kept its `//` in the lookup, `read_as` and every match | yes: five forms | the path is rebuilt from its non-empty parts, its trailing `/` kept (section 1) |
| MAJOR: tests: `..` never resolved by the fake provider; the first-page guard, a `notFound` id, `enotdir`, `spaceNotSupportedBy`, `""`, `//` and invalid spaces untested; the other-failures test caught any exception; `create_file`'s body not checked as a child or when empty | the gaps, yes; the code passed each added case but the two above | the fake provider resolves `..` and pages; the cases added (Tests); the failures typed; `create_file`'s body checked on both paths for every content, empty included |

What the review verified: another space's name or a longer first part never takes the second reading; it is taken only on a structured not-found, never when the literal reading names something, with at most two lookups on the first page; a percent-encoded separator is quoted again by the lookup; `read_as` is accurate, and the error when neither reading names anything names the absolute path; both facts are counted from exactly the bytes read and sent, on both of `create_file`'s paths; neither description claims more than is counted; no reader of `create_file`'s result in the packet assumes a bare string, and PPAM's as-measured A4 and A5 do not read it. Not verified by it: the files outside the packet (the other oracles, the recorder, the other modules), what the swaggers outside the packet say, and what the federation sets. This record checked the recorder: a result is stored as JSON (`_result_to_text`) and capped at 8 KiB, so the object, about 240 characters with a 25.0 file id, is never cut.

**The verification (2026-12-18, the same reviewer, `build-b4v.sh`; the gate-only pass first, PASS),** with the first review and the diff of the fixes beside the whole batch: BLOCKING 1, MAJOR 2 and MAJOR 3 RESOLVED; no new defect in the fixes. It traced the mutations the tests should catch (the first-page guard deleted, the refusal removed, empty parts kept, a body other than the facts count) to the tests that fail on each, and found that the refusal takes only exact `.` and `..` parts (`.hidden`, `v1.2` and a `space` with a `/` inside are still taken). Not verified by it: the tests run (it runs no command), what 25.0's lookup does with a trailing `/` on a space's root and with a double-encoded `%`, and the files outside the packet. Verdict: ready for the validation runs. The round stops there, as set before it.

**After the verification, before any run.** Read back through PPAM's A6 reader, the `read_as` sentence as both reviews saw it (it quoted the path twice) was found to fail an A6 answer that echoed it, for a path given without its trailing slash: the directory was read as one more answer path, in both layers. It was replaced by a sentence that names no path (section 1), with a paired reader test. The change is to one result string; it narrows what the text says and adds no claim, so it was not sent for another round.

**Changes 4 and 5, after the verification (the coordinator's decision, 2026-12-18).** `create_file`'s description loses its pointer to `create_directory`, and `query_by_metadata`'s depth cap counts 25.0's relative paths (section 2a). No further review round: each is small and pinned by tests written first.

## Records

The findings log gains M-95 (the depth cap) and a batch-4 note on M-81 (change 4); the catalogue gains C-131, and C-117 the same note. The findings log's M-89 and M-86 read "Fixed (batch 4, design/24); pending validation", each with a "Fix (batch 4)" paragraph; M-88 gains the assessment of section 3 and the corrected sentence. The catalogue's C-125 and C-122 read the same, C-124 gains the assessment, and the counts are recounted from the Decision fields. `research/mcp-design-insights.md` gains the two patterns these add, in section 3.2: the server reads the form the model gave, its own reading first, and says so (M-59, M-76, M-89); and a fact on both sides of a step the server cannot take (M-86).
