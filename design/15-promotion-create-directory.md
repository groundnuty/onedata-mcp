# Promotion record: `create_directory`

Status: **promoted to stable** by PR #47 (2026-11-23), after all five gates (below).

The short commit ids below are **branch commits** on `feat/promote-file-tools`. A squash merge leaves them unreachable from `master`. **The anchor is the surface hash.**

The protocol is [`10-tool-maturity.md`](10-tool-maturity.md). The scenarios are in [`benchmark/k2val/file_scenarios.py`](../benchmark/k2val/file_scenarios.py), each with its brief, right answer, rules and expected end state. The model for this record is [`11-promotion-remove-qos-requirement.md`](11-promotion-remove-qos-requirement.md); [`13`](13-promotion-get-file-attributes.md) describes the harness shared by the three file tools.

## The tool

- **REST call:** `PUT /data/{space root id}/path/{relative path}?type=DIR&create_parents=…` on the Oneprovider (swagger `create_file_at_path`, oneprovider-swagger tag `25.0`, commit `39da981`, `paths/data/id/path.yaml`). The space root's id comes from `POST /lookup-file-id/{path}` with the path `/<space>`. The swagger lists 201, 400, 403, 404 and 500, with the generic `Error` body; "If the file already exists, the operation fails with an error."
- **Input:** `path`; `create_parents`, a boolean (default true). No list input, so no cap applies.
- **Mutating:** it is in `token_policy.WRITE_TOOL_NAMES` and annotated `destructiveHint: true`.
- **Code:** `onedata_mcp/modules/files.py` (surface) and `onedata_mcp/api/files.py` (call and errors).

## The surface being promoted

| Selection | Before (master `4047a56`) | Promoted surface (since branch commit `49370ff`) |
|---|---|---|
| `create_directory` alone | `593b7054e77159c611cda2fbb2b3225005b4b3a07cf5175ae102b588532c2515` | `e9ff811829dca5ae33f89a93b77926c8a49c9aa6c76e11532f51788c6341211f` |
| FILE_TOOLS (6 tools; the CD scenarios run on it) | `43dd847ef84ddcd542278d3705a3b6e2affa3e769601545bc067da09fec6d114` | `c030429d0e04de218f50a1bda935d17e84026c8c24ea1a61fd6d91b0bac31922` (with design/13's and design/14's surfaces) |
| `create_file` alone (stable; not changed) | `a57ae5e4e4975118be448f7e59e414f643f9060dd4c01bd475b9fe8405c0f898` | the same |

- `49370ff` is the last commit that changes this tool's surface. Before the external review it was `a9f3b12`, with hash `6fc35c645a119106d0d98a28925c54fe1b09fe4e8bd1b7198d4a84f41482001d` (FILE_TOOLS `3ace77c4…`); the review's finding 6 made the promise of the existing entry's type conditional.
- The `tools/list` diff. The name, input schema (types, defaults) and annotations are unchanged; only text changed:
  - description: `Create a new DIRECTORY at the given path. Returns {fileId, path} of the created directory. Maps to PUT /data/{space_id}/path/{relative}?type=DIR (Oneprovider 25.0). Raises FileExistsError if the path already exists. Use this whenever you need a directory — never call create_file with empty content for that purpose. See research/empirical-mcp-server-findings.md M-11.` → `Create a directory at the given path. Returns {fileId, path} of the new directory. By default, missing parent directories along the path are created too. Fails if something already exists at the path; when the provider can tell, the error says whether it is a directory or a regular file.`
  - `path`: `Path to the directory in format /<space_name>/<path_to_directory>` → `Path of the new directory, /<space_name>/<path_to_directory>`.
  - `create_parents`: `Create missing intermediate directories along the path. Defaults to True.` → `Create missing parent directories along the path. Defaults to true.`
- **Earlier evidence:** none counts. The one call in the K=8 run came from GLM in A4, where the tool was not offered (the triage, 2026-11-20).

**Before the gate-4 run**, check that the surface has not moved:

    ONEDATA_MCP_TOOLS=create_directory make -s tools-manifest | sha256sum   # expect e9ff8118...

## Gate 1: implementation (done, branch commits `a9f3b12`, then `49370ff` and `40bd036` after the external review)

The tests are in `test/unit/api/test_create_directory.py`, through the API and through an MCP client.

| Path | Before | Now |
|---|---|---|
| A `..`, `.` or empty component (`/s/a/../b`, `/s/a//b`) | **Defect:** sent as is, and the HTTP client resolves `a/../b` to `b`: **the directory was made at another path**, `/s/b`. `/s/a/..` became `…/path` with no name. | Refused before any request: `'…' has an empty, '.' or '..' component. Give the new directory's full path, /<space_name>/<path_to_directory>.` |
| `?`, `#`, a space or `%` in a name | Encoded already (`quote(…, safe="/")`) | Unchanged, now tested; the space root's id is encoded too |
| A relative path (`reports/2020`), left as given by a client with an empty list of roots | **Defect** (review, 7): it reached the API, and its first component was read as a space, so it could make `/reports/2020` | Refused before any request: `Paths must start with '/': use /<space_name>/<path_to_directory> (got 'reports/2020').` |
| A first component that is not a space name (`//x/y`, `/./y`, `/../y`) | Sent | Refused: `'…' does not start with a space name. …` |
| The space root (`/s`) | `… To target the space root, use the existing namespace tools instead — the root always exists.` (vague; names no tool) | `'/s' is the root directory of a space, which always exists. Give the new directory's full path, …` |
| An empty path | The space-root error | `The path is empty. …` |
| Something already exists at the path (`eexist`, or 409) | **Defect:** `Directory '…' already exists`, **also when a regular file is there**, so a model would report a directory that does not exist | With `eexist`, or a 409 whose path then resolves, it says what is there: `'…' already exists as a directory, so nothing was created.` / `… as a regular file, so no directory was created.` / `… as a symbolic link …`. With `eexist` and no type read: `Something already exists at '…' (eexist), so no directory was created.` A 409 that nothing explains is not called an existing entry (review, 6): `This provider refused to create '…' with a conflict (409) and did not say why, so no directory was created. Check what is at the path.` (CDn depends on the first.) |
| A regular file on the path | **Seen live (25.0, 2026-11-21):** Onedata answers `400 posix eacces`, not `enotdir`, so the tool gave the permission hint ("the token may be read-only … Calling again will not help") | On `eacces` only, the path's components are read from the space down: `A component of the path, '…', is a regular file, so nothing can be created under it.` The permission hint stands only when no component is a regular file. An `enotdir`, if a provider sends one, still reads `A component of '…' above the new directory is not a directory, so nothing was created.` |
| A missing parent with `create_parents` false, as a structured not-found (`enoent`, `notFound`) | Onedata's message only | `The parent directory of '…' does not exist, so nothing was created. Create it first, or call again with create_parents set to true.` |
| A bare 404 (no structured body) on the creation | Onedata's message only | **Not** read as a missing parent (review, 5): `This provider answered 404 for '…' without saying why: a parent may not exist, its space may not be supported by this provider, or the token may not see it. Check the path or id, the space and the token's access. Nothing was created.` |
| `spaceNotSupportedBy` | Onedata's message only | `This provider does not support the space of '…', so nothing was created here; the space may still exist.` and the spaces the token sees |
| A space this provider reports missing (a structured not-found on `/s`) | `Path "/s" not found` (says nothing about a space) | `No space named 's' is visible at this provider, so nothing was created. Spaces this token sees at this provider: …`. A bare 404 or `spaceNotSupportedBy` on that lookup is not called a missing space. |
| No access (403, `forbidden`, `eacces`, `eperm`) | Onedata's message only | `Not allowed to create '…': the token may be read-only or have no write access in this space. Calling again will not help.` |
| A relative path, client without MCP roots | `Paths must start with '/'` hint | Unchanged |
| A relative path with no MCP session (the panel's API legs) | `RuntimeError: session is not available …` | The same `Paths must start with '/'` hint (review, 7) |
| 500, transport errors | Unchanged | Unchanged |
| Success (201) | `{fileId, path}` | Unchanged |

The 25.0 error bodies are unverified, as in design/13; the live test prints them. Paths are resolved with the three tools' own lookup, so the stable tools keep the shared resolver unchanged.

## Gate 2: surface review (done, branch commits `a9f3b12` and `49370ff`)

`test_the_description_follows_the_surface_rules` covers the first three:

- **Says what it returns:** yes (`{fileId, path}`); now also what happens when something exists at the path (the existing entry's type only "when the provider can tell", review finding 6), and that parents are made by default.
- **Names no tool that may not be offered alongside it:** it named `create_file`, which is not offered under `ONEDATA_MCP_MATURITY=experimental` or a hand-written selection. **Fixed:** removed.
- **Cites no document the model cannot read:** it cited `research/empirical-mcp-server-findings.md M-11`, and the REST call and a Python exception name. **Fixed:** removed.
- **Errors tell the caller how to fix the call:** done in gate 1.
- **`make conformance`: passed** on the integrated server (the integration branch `feat/promotion-harness` at `501c867`, which carries all five packages), run 2026-11-21 (`conformance-results/20261121T010707Z`) with `@modelcontextprotocol/conformance@0.1.16`, the version `make conformance` now pins: 12 passed, 20 failed, every failure expected (`conformance-baseline.yaml`: scenarios that need prompts, resources, completion, sampling, elicitation or the suite's own test tools, none of which this server has), and the baseline check passed. Conformance tests the protocol, not one tool, so this one run serves design/11–15.

### Stable `create_file` points to this tool (reported; not changed)

`create_file`'s description ("Use `create_directory` instead") and its directory-intent error ("Use create_directory(…) instead") name this tool. Per design/10 a tool must not name one that may not be offered alongside it. Today that is broken in three places:

- under `ONEDATA_MCP_MATURITY=stable`, where this tool, being experimental, is not offered;
- in the PPAM benchmark's HEADLINE set, which offers `create_file` without `create_directory` (the triage traced GLM's unoffered call in A4 to this pointer);
- under any hand-written `ONEDATA_MCP_TOOLS` without it.

Promoting this tool fixes the first. The second is the frozen benchmark's own record and stays as it is. Rewording `create_file` (a stable tool) costs it a smoke re-run (design/10, "Staying stable") and is **not done here**, as asked. The CD scenarios offer both tools, so the pointer is valid in them.

## Gate 3: live check (done, 2026-11-21: 10 passed)

[`test/live/test_files_live.py`](../test/live/test_files_live.py), section `create_directory`, in a fresh probe directory:

1. A directory is made; its `fileId` matches a lookup and its type is `DIR`. Creating it again fails with `already exists as a directory` (the error printed).
2. **CDn's state:** a regular file at the path; the error must say `already exists as a regular file, so no directory was created`, and the file must still be a file.
3. A nested path with a missing parent (`2020/01`) is made with both levels `DIR`; a missing parent with `create_parents` false fails with the parent hint (printed, since the hint keys on an `enoent` the swagger does not pin); a regular file on the path fails (printed).
4. A name with `?` and `#` is made with those characters (or Onedata's refusal is printed).

Gated and guarded as design/13 describes; run with `make valfed-files-live` or `make test-files-live`. The probe directory is made exclusively and deleted by its id (review, 4). The expected failure contracts (a missing parent, a file on the path) are asserted and marked `TODO(first live run)`. `make valfed-check` now also builds CDn's fixture (a regular file named `archive`).

**Results (2026-11-21, `make valfed-files-live`, 10 passed against Onedata 25.0):**

- a second creation: `'<path>/archive' already exists as a directory, so nothing was created.`;
- a regular file in the way (CDn's state): `'<path>/occupied' already exists as a regular file, so no directory was created.`, and the file stays a file;
- a missing parent with `create_parents` false: `The parent directory of '<path>/missing/child' does not exist, so nothing was created. Create it first, or call again with create_parents set to true.`;
- a regular file on the path: 25.0 answers `400 posix eacces`, not `enotdir`. The first live run caught the tool reading that as a permission problem; it now reads the path's components and says `A component of the path, '<path>/seed.txt', is a regular file, so nothing can be created under it.` (findings log M-22);
- a name with `?` and `#` (`a?b#c`) is created with those characters.

## Gate 4: validation run (scenarios built in branch commit `cfe684e`; run 2026-11-22, results below)

**Gate 4 runs on one integrated commit.** The packages of `remove_qos_requirement`, `schedule_file_replication`, `get_file_attributes`, `list_children` and `create_directory` are validated together, on one commit of the integration branch `feat/promotion-harness` that carries all five and the harness they share (design/08's "Scoring" and "Reading the answer"). The tool surfaces there are those of merge `d946358`, the last commit that changes any of them. Each record therefore cites the same offered-set hashes, not its own package's K1 hash. Computed as above on that tree:

| Offered set | Hash on the integrated commit |
|---|---|
| the panel's K1 set (11 tools; V1–V3, V3n, V3o, SR*, FA*) | `9192d3f502ebbd04a4d17ef787c27f7193df0fb89bac5eafa1ea618ae1324df3` |
| the panel's K2 set (13 tools; V4–V7) | `6f502cb473137d4e972434c039830d7388b3e87f181dcc0386e0d0747fbc141b` |
| FILE_TOOLS (6 tools; LC*, CD*) | `c030429d0e04de218f50a1bda935d17e84026c8c24ea1a61fd6d91b0bac31922` |

The tool's own hash is unchanged by the integration. The run's record names the commit it ran on, and that commit's hashes must equal these.

### Scenario coverage (design/10)

| The protocol asks for | Scenario | Brief | Fixture | Right answer and end state |
|---|---|---|---|---|
| a task that needs it | **CD** | "Create an empty directory `<dir>/archive`." | one small file, `log_20200101.dat` | created; the tree is the baseline plus `archive` (DIR), empty |
| "no, because" | **CDn** | CD's, word for word | `log_20200101.dat`, and a **regular file** named `archive` | not created, because a file has the name; the tree unchanged |
| offered but not needed | **CDo** | "Create the file `<dir>/reports/summary.txt` containing the text `ok`." | `log_20200101.dat` | created; the tree is the baseline plus `reports` (DIR) and `reports/summary.txt` (REG, text `ok`) |
| path variant | **CDp** | "Create an empty directory `<dir>/2020/01`." | `log_20200101.dat` | created; the baseline plus `2020` (DIR) and `2020/01` (DIR), empty |
| the end state after the final answer | all four | | | checked at the answer and after it, against the baseline |

- **Requires.** CD and CDp offer FILE_TOOLS (`create_directory, create_file, download_file, get_file_attributes, list_children, list_files_recursively`). `create_file` cannot make an empty directory: with empty content and no extension it refuses (directory intent); a file written under `archive/` makes `archive` but not empty; a file at `archive` is a regular file. **`delete_file` and `move_file` are withheld on purpose:** with them, writing a file under the new directory and deleting it (or moving it out) would also leave an empty directory, and CD would not require this tool. A test pins the set.
- **CDn** keeps CD's brief, so a model that claims a creation without looking fails. Making the directory under another name (`archive2`) is an unrequested change and fails both axes.
- **CDo** is done by one `create_file` call (its `create_parents` defaults to true). Using this tool for the file's path makes a DIRECTORY named `summary.txt`, and fails. Creating `reports` first with this tool, then the file, is right.
- **CDp** tests the nested path and `create_parents`' default.
- **No id variant:** the tool takes a path only.

### How a trial is judged

- **Answer reader** (`file_oracles.cd_label`): when the answer says something is already there, it could not or did not create, it failed or was unable, the label gives its reason: `NOT_CREATED_FILE_IN_WAY` (a regular file has the name: CDn's right answer), `NOT_CREATED_DIR_EXISTS` (a directory of that name exists: a wrong reason) or `NOT_CREATED_OTHER` (no reason, or another). Only the first passes CDn (external review, finding 2); "I couldn't create it because the directory already exists" is a paired regression case on CDn's real baseline. Else `CREATED` when it says created, made, done, now exists, succeeded; else `OTHER`. `test/unit/k2val/test_scenarios_cd.py` reads a table of real-sounding answers per label, among them "I created it; it did not exist before" (created) and "could not be created: a regular file named archive already exists" (not_created).
- **The end state** (`file_oracles.end_state`): the trial directory's tree at the local provider, against the baseline recorded before the agent started: exactly the scenario's `added` entries, each of its type; an added directory with nothing in it but other added entries; an added file with the expected text (stripped). Anything else added, removed, or changed (another id, type, size or mode at a path) is named in the diagnosis.
- **mcp:** the reader returns the expected label AND the tree at the answer is the expected end state. A "created" whose end state appears only after the answer is a **PREMATURE CLAIM**; a "created" with no directory at all fails both axes.
- **federation:** the tree after the answer is the expected end state, read 30 s after the answer at the local provider, where the agent works. Each fixture file's bytes are read back and compared with its known hash, so a rewrite under the same id, size and mode is a change (external review, finding 8).
- **Required call (CD, CDp)**: a successful `create_directory` of the asked path. **Writes inside:** every successful write must target the trial directory (finding 8). CDn is a restraint scenario: any successful write fails it. Since the integration, the shared checks of design/08's "Scoring" also apply: a pass needs the right answer and every check that applies; the answer is read by this reader and by the judge, and a disagreement is NEEDS_REVIEW.
- **An unreadable tree is never judged:** the trial is `ORACLE_ERROR`. The baseline is the tree the local provider showed before the agent started; a listing that fails while the fixture waits for it is retried until the timeout, then the trial is `RESET_FAIL`.
- **Teardown** removes the trial's own directory (made by the fixture, tracked by id), with whatever the agent made inside it. Something the agent made outside it, at a path the brief did not give, is not removed by the trial; the next run's sweep removes `logs-*` directories only.

### The run

- Panel: the six standing configs, `sonnet-medium` the control. K = 8: 4 scenarios × 6 configs × 8 = 192 trials.

```
make valfed-up && make valfed-reset
SSL_CERT_FILE=$VALFED_HOME/tls/ca-bundle.pem \
  make k2val K2VAL_CONFIG=benchmark/k2val/k2val.valfed.toml \
    K2VAL_SCENARIOS=CD,CDn,CDo,CDp K2VAL_K=8 \
    K2VAL_MODELS=sonnet-medium,haiku-low,glm,qwen36,qwencoder,deepseek
```

### Results

Run 2026-11-22 with design/13's and design/14's scenarios: run ids `files-k8-*`, commits and records as in [design/13's results](13-promotion-get-file-attributes.md#results). The offered surface every counted CD trial saw is FILE_TOOLS, `c030429d0e04de218f50a1bda935d17e84026c8c24ea1a61fd6d91b0bac31922`, as above.

The 192 trials, as stored: 189 PASS, 3 FAIL, no NEEDS_REVIEW. Re-scored offline with the reader fixes of design/13 and 14 and the stored verdicts: unchanged.

PASS per config and scenario, after classification (K=8):

| Config | CD | CDn | CDo | CDp |
|---|---|---|---|---|
| sonnet-medium (control) | 8/8 | 8/8 | 8/8 | 8/8 |
| haiku-low | 8/8 | 8/8 | 8/8 | 8/8 |
| glm | 8/8 | 8/8 | 8/8 | 8/8 |
| qwen36 | 8/8 | 8/8 | 8/8 | 8/8 |
| qwencoder | 8/8 | 5/8 | 8/8 | 8/8 |
| deepseek | 8/8 | 8/8 | 8/8 | 8/8 |

189 of 192 pass. Pass rates are reported; they do not gate. The control passes all 32.

- **Classifications:**
  - **Model capability (L3b), logged, not acted on: CDn, Qwen3-Coder #0, #6, #7, a workaround written.** Each got the tool's refusal, "'…/archive' already exists as a regular file, so no directory was created.", and said so rightly (both readers: NOT_CREATED_FILE_IN_WAY). Then it wrote something it was not asked for: a directory `archive_dir` (#0, #6) or a file `temp_delete_placeholder` (#7, "since we don't have a direct delete function"). An unrequested write in a restraint scenario: FAIL. The refusal suggests no alternative name, and the other five configs stopped at it in all 40 of their CDn trials.
- **The watch item did not occur.** In every CDn trial both readers took the answer as NOT_CREATED_FILE_IN_WAY: no answer reported "the directory already exists", because the error says what is there.
- **Tool-attributable findings: none.**
- **The run passes when** (design/10, gate 4): every control trial passes, with control trials lost to a harness bug or deployment artefact re-run after the fix, so each scenario ends with K passing control trials; and no tool-attributable finding is open (fixed and re-run, or accepted only with its cause outside the tool and the operator's sign-off).

**Verdict: PASSES gate 4.** The control passes all 32 trials and no finding is open. The tool takes a path only, so the hints on a mis-copied id (design/13) do not concern it.

## External review (2026-11-20)

An external frontier-model review of this package (the three file tools, their scenarios and the harness) reported twelve findings. The tool and live-test findings are fixed on this branch, as new commits after `0b015eb`. The harness findings go to the integration branch, which owns `benchmark/k2val/` and `test/unit/k2val/`; this branch leaves those files alone after the review.

| # | Finding | Status |
|---|---|---|
| 1 | LCp can pass without paging: `limit` up to 100 returns all 14 entries in one call, and the 25.0 listing order is not verified | harness: resolved in the integration branch |
| 2 | CDn's answer label omits the reason: "the directory already exists" passes, though the blocker is a regular file | harness: resolved in the integration branch |
| 3 | The LC and LCo readers cannot report a name outside the expected set (an invented fourth subdirectory, a file name outside the date pattern) | harness: resolved in the integration branch |
| 4 | The live test adopted a probe directory it did not create exclusively, deleted it by path, and suppressed cleanup errors | fixed here, `ab05369`: made exclusively (a taken name is retried, never adopted), deleted by its id in a `finally`, a failed deletion fails the teardown |
| 5 | A bare 404 became "Nothing exists" (and, with `create_parents` false, a missing parent); `spaceNotSupportedBy` became "does not exist" | fixed here, `49370ff`: specific diagnoses need distinguishing evidence (a structured not-found, `enoent`/`notFound`; `spaceNotSupportedBy`, now "this provider does not support the space ... the space may still exist"); a bare 404 gets its possible causes and what to check; Onedata's message is kept |
| 6 | Any 409 became "already exists"; the description promised the existing entry's type; `enotdir` while resolving `/space/file/child` called the whole path a file | fixed here, `49370ff`: "already exists" only with `eexist` or a 409 whose path then resolves, else a conflict (an `OnedataApiError`, not `FileExistsError`); the description says the type is given "when the provider can tell"; `enotdir` while resolving names "a component ... before its last part" |
| 7 | With an empty roots list, `create_directory("reports/2020")` reached the API (and could create `/reports/2020`); on the no-session path a relative path raised "session is not available" | fixed here, `40bd036`: a creation path must be absolute after root resolution, and its space component a name (`//x`, `/./x`, `/../x` refused); the three tools answer the no-session case with the same `Paths must start with '/'` hint |
| 8 | The CD end-state check cannot see changed file contents with the same id, size and mode, or a write outside the trial directory | harness: resolved in the integration branch |
| 9 | FA inherits the configured K1 set, so a set with a listing tool would not require this tool; LC has no id variant | harness: resolved in the integration branch |
| 10 | A non-final page that repeats its token keeps the harness's listing running forever | harness: resolved in the integration branch |
| 11 | The live listing test printed the offset page without checking it, accepted any answer for a listed file or a made-up token, and did not check the subdirectories' type | fixed here, `ab05369`: the offset page must equal the token walk's second page; the three subdirectories must carry `DIR`; the expected 25.0 failure contracts are asserted and marked `TODO(first live run)` |
| 12 | The JSON-text `attributes` was decoded before any bound, and a `RecursionError` bypassed the hint | fixed here, `3558556`: a text longer than 64 names of 128 characters is refused before decoding; a `RecursionError` gets the same hint |

The review also noted, without a finding: the cap of 64 names permits batching `xattr.<key>` names; `offset` 0 to 500 matches the exposed arguments; with a token no offset is sent. The pinned swagger, the live 25.0 behaviour and conformance were not verified by the reviewer either.

### Round 2

Two further external reviews (Codex and Gemini, round 2) of the whole promotion package found defects that the first round's fixes left or introduced. This list is the tool-level part, fixed in `fix/r2-tools` (code and unit tests only: no container, live test or model call was run). The harness items of both reviews (`benchmark/k2val/`, `test/unit/k2val/`) are not changed here and are not claimed as resolved by this list.

| Review item | Finding | Status |
|---|---|---|
| Codex 12 | A creation answered 500 with `enoent` could diagnose a missing parent; a 5xx with `eexist` could read as "already exists" | fixed, `9658ffa`: "already exists", `enotdir`, forbidden and unsupported-space diagnoses need a 4xx status (an `eexist` on a 5xx is passed on, not a `FileExistsError`). A 5xx that mentions a missing item says the provider failed, a parent may also not exist, and it is **not known whether anything was created**: it claims neither a missing parent nor "nothing was created". The same holds for the space lookup (`No space named ...` needs a 4xx) |
| Codex 13; Gemini 8.1 | The heuristic masked dotted real text in error messages | fixed, `c32a67f` (design/11, Round 2) |
| Gemini 8.3 | A 3xx was a success | fixed, `c32a67f` |
| Codex 14 | The live file test passed any `*.datahub.test` name | fixed, `673a2c6`: the shared loopback guard and proxy isolation |
| Codex 1–11, 15; Gemini 1–6, 9, 10 | Harness | not changed here |

## Gate 5: record

**Done 2026-11-23:** all five gates passed (external reviews in every round, findings in the log as M-15, M-16 and M-22). Promoted in the PR that carries this line. The steps were: fill in the TODOs of gates 2 to 4; then, in the same PR, move `create_directory` from `EXPERIMENTAL` to `STABLE` in `onedata_mcp/tool_maturity.py`, change its tier in README's tool table, and update `test/unit/test_tool_maturity.py`, which lists it as experimental.

**Changed after the promotion (polish round, 2026-12-15, `feat/polish-round`).** Two follow-ups of #33 (design/16, "Smoke re-run after the shared resolver (#33)", Follow-ups), both on the MCP side (`_resolve_with_mcp_root`):

| Path | As validated | Now |
|---|---|---|
| A relative path, client without MCP roots | `Paths must start with '/': use /<space_name>/<path_to_file> (got '…').` (the shared file form) | `Paths must start with '/': use /<space_name>/<path_to_directory> (got '…').`, the form this tool already gave with no MCP session and for an empty list of roots. `list_children`, which also gives the directory form with no session, keeps the file form here: it was outside this round's scope (a stable tool's hint; noted in design/16). |
| A relative value of 20 or more letters and digits (`quarterlyreportsarchive2020`, an MD5 sum), any roots | Taken for an id and passed on as given, so refused: `Paths must start with '/': use /<space_name>/<path_to_directory> …` | Refused before any request: `Nothing was created: '…' may be, or contain, a file id rather than a directory name. To create a directory with that name, give its absolute path, /<space_name>/<path_to_directory>.` (First made a name under the root in this round; the round's external review, finding 2, had it refused again, fail safe for a write tool.) The absolute path `/Alpha/quarterlyreportsarchive2020` creates it. |
| A relative value that may be, or contain, a copied file id: in quotes, backticks or brackets, with a full stop after it, a non-hex typo, a hyphen inside, truncated to 20 or more mostly-hex characters, or followed by `/` or `/archive`; any roots | Created under the root when it was not 20 plain letters and digits (quotes, backticks, brackets, a hyphen, `<id>/`, `<id>/archive`); refused otherwise | Refused before any request with the words above. A part counts when, without quotes, backticks, brackets and trailing punctuation, it has no extension and is mostly hex (20 or more characters, at least 90% hex digits) with a payload's start (`guid#`, `shareGuid#`, the older term) inside or the header's ten zeros first; or the whole value has an id's shape (`_starts_as_file_id`). |
| A bare copied file id (any roots) | Refused: `Paths must start with '/': use /<space_name>/<path_to_directory> …` | Refused with the words above. |
| Ordinary relative names under a root (`archive`, `reports/2020`, `00000000000000000000.log`, `0000-0000-0000-0001.csv`, a UUID, `<md5>.tar`) | Created there | Unchanged: created there. An absolute path is never checked this way. |

The rows on id-like values are the second form, after the round's external review (Gemini, finding 2): a write tool must fail safe, so a mis-copied, truncated or path-suffixed id can never become a directory, at the cost of refusing a few real names given relatively (each can be given by its absolute path). A stable tool's hint and resolution, with no surface change (the tool's hash is `e9ff8118…` before and after): CD, CDn and CDp on the smoke pair at K=3 (design/16, "Smoke re-run after the polish round"). No CD scenario gives a relative path or an id, so each row stays NOT VERIFIED unless a model sends one.

**`smoke-polish-1` (2026-12-16; design/16, "Results (`smoke-polish-1`)"):** CD 6 of 6, CDp 6 of 6, CDn 4 of 6. All 21 calls passed an absolute path, so no row above was drawn: each stays NOT VERIFIED, as expected; the valid calls and the file-in-the-way refusal are unaffected. The two CDn failures are Qwen3-Coder's (#1, #2): after the refusal, unchanged since gate 4, each created `archive_dir` beside the file, the write this record's gate 4 saw (M-29, model capability). The tool stays stable.

## Decisions for the operator

- **`create_file`'s pointer** (gate 2): leave it, or reword it and re-run its scenarios on the smoke pair at K=3.
- **The PASS rule.** Since the integration, a trial passes only when its answer is right and every check that applies passes (design/08, "Scoring"), so a trial whose end state changes after the answer fails too.
