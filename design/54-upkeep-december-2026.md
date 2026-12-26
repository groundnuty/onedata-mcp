# Upkeep of December 2026

Status: section 1, the libraries (M-161), built 2026-12-26 on `chore/libraries`, agreed by the operator. Unit tests, the MCP conformance suite, and the server served over stdio and HTTP; no live run. No trial is owed: definitions and answers are what they were.

Section 2, the tools' hints (M-162), built the same day, on top of the libraries and of design/60, and approved by the operator ("The decisions"). Unit tests; no trial is owed.

# 1. Libraries (M-161)

## What moved, and why

`uv.lock` moves only where FastMCP 3.4.17 or a published flaw asks for it.

| | from | to | why |
|---|---|---|---|
| FastMCP | 3.2.4 | 3.4.17 | the newest 3.x (2026-12-22); its flaw GHSA-7xgj-8392-5q4r; needs Starlette 1.0.1 and certifi 2026.10.19 |
| `mcp` | 1.27.0 | 1.30.0 | the last 1.x; 8 flaws, 5 of them in 1.29.1 too. The HTTP server never dropped a session (CVE-2026-59951) |
| Starlette | 1.0.0 | 1.11.2 | 5 flaws: CVE-2026-48710 (fixed in 1.0.1), and others fixed in 1.1.0, 1.3.0 and 1.3.1 |
| certifi | 2026.4.22 | 2026.11.20 | it held root certificates withdrawn in October (PYSEC-2026-4320); every request to Onedata is checked against it |
| OpenTelemetry | 1.43.0 | 1.46.2 | 2 flaws in reading the caller's trace header, which this server does when telemetry is on |
| anyio, urllib3 | 4.13.0, 2.7.0 | 4.14.2, 2.8.1 | 2 and 3 flaws; they carry the requests to Onedata and to the telemetry collector |
| authlib, cryptography, dnspython, docutils, joserfc, pydantic-settings, PyJWT, python-multipart | | the newest | 42 flaws in all, none in code that this server runs: sign-in, forms, mail addresses, help texts |

- **Not FastMCP 4:** it drops the sessions that this server's memory rests on (`session_memory.py`).
- **CVE-2026-48710,** read in the advisory GHSA-86qp-5c8j-p5mr: a malformed `Host` made `request.url.path` differ from the path that was served, so a check of the path could be passed by. All versions up to 1.0.0. This server checks no path, and its guard refuses such a `Host`; the update is right all the same.
- **Bounds in `pyproject.toml`:** `fastmcp==3.4.17`; `mcp>=1.30.0,<2` and `starlette>=1.3.1` are new, since the code imports both and an installation without the lock file is not held by it.
- **Left: `claude-agent-sdk` 0.1.72,** CVE-2026-96620, fixed in 0.2.121. The flaw is in its option `resume`, which the panel does not use, and the server does not use the package. Another version brings another Claude Code, and so other results of the panel's Claude configs.
- **How it was looked up:** PyPI's own record of each locked name and version, 101 packages, this project's left out. 65 different flaws in 16 packages before; one, the above, now.

## What the update changed by itself

The published definitions did not move: `tools/list` is the same byte for byte over stdio, HTTP and in process, with the preview flag and without, and so is every surface hash. `initialize` differs in FastMCP's version alone. Two things did break, silently:

1. **A wrong input name got the validator's raw text again** (M-133). FastMCP 3.4 wraps the validator's error in one of its own, so the middleware `InputNames` no longer recognised it. 15 unit tests failed; it now reads the cause.
2. **FastMCP's own guard of Host and Origin stood before ours.** On by default since 3.4.14 for a server started on a loopback address, it answers 421 where this server's documented answer is 403, and it knows nothing of `MCP_DNS_REBINDING_PROTECTION=0`, so a host that had switched the check off was locked out. One test of the harness failed. It is switched off: one guard, ours, as before.

20 answers and refusals were compared after these two repairs, as a client reads them: the same bytes.

**New limits over HTTP,** from `mcp` 1.30, kept at their defaults: a session with nothing in flight and no open stream for 30 minutes ends, and the client begins a new one; at most 10,000 sessions; at most 4 MiB in one request, so `create_file` takes no larger content over HTTP. The session's memory lasts ten minutes, so it loses nothing by the first.

# 2. The tools' hints (M-162)

## What the specification says

The hints are MCP's `ToolAnnotations`. The texts of 2025-11-25 and 2026-07-28 are the same:

- `readOnlyHint`: "If true, the tool does not modify its environment." Default: false.
- `destructiveHint`: "If true, the tool may perform destructive updates to its environment. If false, the tool performs only additive updates." Default: true. "(… meaningful only when `readOnlyHint == false`)"
- `idempotentHint`: "If true, calling the tool repeatedly with the same arguments will have no additional effect on its environment." Default: false; the same limit.
- `openWorldHint`: "If true, this tool may interact with an "open world" of external entities. If false, the tool's domain of interaction is closed. For example, the world of a web search tool is open, whereas that of a memory tool is not." Default: true.

So a tool without hints is taken for one that writes, destroys and reaches anywhere. The specification's own file-system server gives a reading of the hard cases: `copy_file` "never overwrites; a repeat fails, changing nothing", so not destructive and idempotent; `delete_file` idempotent for the same reason; `move_file` destructive, "deletes source file"; and every tool closed.

## Each tool

`onedata_mcp/tool_hints.py` holds the five kinds, and a test holds every tool to its own.

| Tool | Before | Now | Why |
|---|---|---|---|
| `list_user_spaces` | none | reads | it only reads |
| `list_marketplace_spaces` (preview) | none | reads | the same |
| the 13 other default tools that read, and 6 preview ones | reads | reads | `query_harvester_index` among them: Onezone lets a query reach `_search` and `_mapping` only (read in its source) |
| `create_file` | destructive | adds; idempotent | an existing path is refused, whoever wrote it. With the gate `CompleteOwnFile` it adds the missing end to a file that this session made, and replaces no byte; a whole file is not written again |
| `create_directory` | destructive | adds; idempotent | an existing path is refused |
| `copy_file` (preview then; on the default list since, design/10) | destructive | adds; idempotent | an existing target is refused; the source stays |
| `ensure_readiness` | adds | adds; idempotent | it places a hold where there is none, and reads back the one that is there. After a restart, a file whose look-up does not end in time gets a second one |
| `add_file_qos_requirement` | destructive | adds | every call makes one more requirement (M-128) |
| `schedule_file_replication` | destructive | adds | every call schedules one more transfer |
| `set_file_metadata` | destructive | destructive; idempotent | a key given takes the place of its old value or, as `null`, removes it; with `replace`, and for RDF, all goes. JSON is merged since design/61, which adds only where the key is new, and a hint must be true of every input. The same call again leaves what the first left: JSON Merge Patch applied twice is as applied once |
| `set_file_xattrs` (preview) | none | destructive; idempotent | an attribute of the same name is replaced |
| `delete_file` | destructive | destructive; idempotent | a repeat finds nothing to delete and fails |
| `remove_qos_requirement` | destructive | destructive; idempotent | the same |
| `free_storage_at_site` (preview, design/64; later the same day) | | destructive; idempotent | it takes data from a site, though the file stays. The same call again takes no more |
| `move_file` | destructive | destructive | what was at the source path is gone. Since design/61 an existing target is refused; before, Onedata deleted it |

- **The world is closed for all.** No tool takes an address, and none reaches beyond the Onezone and the Oneprovider that the deploy configured. It says nothing of who wrote what a tool returns: a shared space holds other people's files.
- **A write that the server makes once more itself** (design/60) keeps the hints true: it does so only for writes that fail or do the same the second time, and never for a rule or a replication, the two tools that are not idempotent.
- **Reads that bring data here.** Onedata may copy the blocks that a `download_file` reads from another site. That changes no file, so the hint stays as it was.

## What it changes for clients

| Client | What it does with hints |
|---|---|
| Claude Code | runs reads side by side; after a connection to an HTTP server broke, makes a read or an idempotent call once more. For our idempotent writes the second call changes nothing, or finishes the first |
| Codex | in its mode `auto` asks before a call unless the tool reads, or is **neither destructive nor open**. So the six tools that only add now run there without a question; `ensure_readiness` was asked about too, its world being open by default. `prompt` and `writes` ask as before |

A host that wants to be asked before those six sets its client so, or gives the server a read-only token, which hides them. Hints enforce nothing.

**Does a model see them?** The panel's models do not: the adapters pass on the name, the description and the input schema. Codex gives its working model the same three; its automatic reviewer, a model too, is given `readOnlyHint`, `destructiveHint` and `openWorldHint`. For Claude Code nothing is documented.

## The decisions

**2026-12-26, the operator approved the hints as they stand here,** `openWorldHint: false` on the tools that only add included, with what clients make of them (above).

**The same day, the operator: a hint that was missing or wrong is corrected without sending a stable tool back to experimental.** design/10 counts hints as surface, and by its letter a change of them demotes the tool. It holds for this correction only. No trial is owed: no model on the panel reads them.

The surface hashes cover the hints, so all 24 recorded sets have new ones, by the hints alone (`surfaces.py`; the default list, which design/52 gives as `4cb295e4…` and which design/60 made `ca2f5087…`, is `75afedfa…`). The tables of pinned servers stay.
