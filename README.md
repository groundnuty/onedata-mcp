# Onedata MCP Server

An [MCP](https://modelcontextprotocol.io/) server that gives AI agents access to an [Onedata](https://onedata.org/) data federation. An agent can:

- find spaces, providers and files, and read and write data and metadata;
- see which provider physically holds which blocks of a file;
- place data with QoS requirements, and schedule and follow transfers;
- check, or make sure, that the data an analysis needs are complete and readable at its provider.

It talks to the Onezone and Oneprovider REST APIs of **Onedata 25.0**. One thing goes outside them: the storages' QoS labels, read over Graph Sync (`/graph_sync/gui`, the WebSocket channel Oneprovider's web interface uses). `list_user_spaces` shows them for each space, and `add_file_qos_requirement` may refuse, with them, a rule that names a label and matches no storage ([design/37](design/37-refusal-lists-labels.md)). Where they cannot be read, both answer without them.

## Tools

The server registers 25 tools by default. **Access** `W` marks the 11 tools that change state in the federation. **Maturity** is explained [below](#maturity).

| Tool | What it does | Access | Maturity |
|---|---|---|---|
| **Spaces and providers** | | | |
| `list_user_spaces` | List the spaces the user belongs to | R | stable |
| `list_space_providers` | List the providers supporting a space (by name or id) | R | stable |
| **Files and directories** | | | |
| `list_files_recursively` | List all files under a directory | R | stable |
| `list_children` | List the direct children of a directory | R | stable |
| `get_file_attributes` | Read a file's attributes (size, type, replication state, …) | R | stable |
| `download_file` | Read a file's content | R | stable |
| `create_file` | Create a file with given content | W | stable |
| `create_directory` | Create a directory | W | stable |
| `copy_file` | Copy a file within a space, with its permissions and custom metadata; Onedata makes the copy itself | W | stable ([by decision](design/10-tool-maturity.md#copy_file-joins-the-default-list-2026-12-26)) |
| `move_file` | Move or rename a file or directory within a space | W | stable |
| `delete_file` | Delete a file, or a directory recursively, at every site | W | stable |
| **Metadata** | | | |
| `get_file_metadata` | Read JSON, RDF or extended-attribute metadata | R | stable |
| `set_file_metadata` | Write JSON, RDF or extended-attribute metadata | W | stable |
| `query_by_metadata` | Find files whose JSON metadata matches a predicate (no harvester needed) | R | stable |
| **Distribution, QoS and transfers** | | | |
| `get_file_distribution` | Show which blocks of a file each provider and storage holds | R | stable |
| `get_file_qos_summary` | Show the QoS requirements on a file and whether they are met | R | stable |
| `add_file_qos_requirement` | Add a QoS requirement, e.g. "keep a replica at provider X", then say its status (it reads it for up to 30 s; `ONEDATA_MCP_QOS_WAIT_S` may lower that) | W | stable |
| `get_qos_requirement` | Read one QoS requirement | R | stable |
| `remove_qos_requirement` | Remove a QoS requirement | W | stable |
| `schedule_file_replication` | Copy a file's data to a given provider, then say how much of it the provider holds (it reads the provider's blocks for up to 30 s; `ONEDATA_MCP_REPLICATION_WAIT_S` may lower that) | W | stable |
| `free_storage_at_site` | Remove the copy that one site holds of a file, or of all files in a directory, so that its space there is free; the files stay, whole at another site | W | stable ([by decision](design/10-tool-maturity.md#free_storage_at_site-joins-the-default-list-2026-12-26)) |
| `list_space_transfers` | List the transfers in a space; given a file, only that file's, newest first, read by the server | R | stable |
| `get_transfer` | Read one transfer: type, destination, bytes moved, timing | R | stable |
| **Data readiness** | | | |
| `check_readiness` | Are the declared data complete and readable at this provider, and if not, why | R | stable |
| `ensure_readiness` | Bring the declared data here, wait, and keep them here | W | stable |

The live list is whatever `tools/list` returns; `make tools-manifest` prints it as JSON. Eight more tools are available as [preview features](#choosing-which-tools-to-expose).

### Maturity

- **stable**: validated with several LLMs against a live Onedata deployment.
- **experimental**: implemented and unit-tested, but not yet validated that way; it may still change.

The classification lives in [`onedata_mcp/tool_maturity.py`](onedata_mcp/tool_maturity.py). How a tool moves from experimental to stable, and when it moves back, is set out in [`design/10-tool-maturity.md`](design/10-tool-maturity.md).

### Copying a file

`copy_file` asks Onedata for the copy, so no content passes through this server and a binary file is copied as well as a text. Files over 100 MB are refused; `ONEDATA_MCP_COPY_MAX_MB` sets another limit. A copy must end within 150 s, and one cut short leaves an unfinished file, so raise the limit only for a provider known to be fast enough ([`design/39-copy-file.md`](design/39-copy-file.md)).

### Freeing storage at one site

`free_storage_at_site` checks first that another site holds all of every file, and refuses the call when one would be lost. It takes up to 200 files in one directory, waits until the copies are gone and answers within 50 s. The token's user needs the space privilege `space_schedule_eviction` ([`design/64-free-storage-at-site.md`](design/64-free-storage-at-site.md)). `delete_file` is the other thing: it removes a file at every site.

### Delete protection

A model that deletes may delete what you did not mean. Whoever runs the server chooses how much is kept:

| `ONEDATA_MCP_DELETE_PROTECTION` | What `delete_file` does |
|---|---|
| `off` (default) | removes for good, at every site; there is no trash |
| `trash` | moves to `/<space>/.mcp-trash`, from where one `move_file` call puts it back; with `forever` it removes for good |
| `trash_only` | moves to the trash; no call removes anything for good on request |

With a trash, `copy_file` can also replace a file at its target when the user's words ask for that: the old file goes to the trash.

`ONEDATA_MCP_TRASH_KEEP` says how long the trash keeps something: `<n>h` or `<n>d` from `1h` on, or `never`; `30d` by default. The server has no daemon: after a later deletion in the same space it removes what is past its date, and only folders that it made itself and that hold nothing but what was deleted, unchanged since. With `never` it removes nothing. What lies in the trash takes up its storage until then, or until the user removes it in Onedata.

Both settings are read as the server starts, and an unknown value stops it. **The protection is a setting of this server, not of the space:** another server on the same space, or one at `off`, removes whatever its token allows ([`design/69-the-users-own-words.md`](design/69-the-users-own-words.md)).

**Which level.**

- `trash_only` when a model's mistake must not cost data. Storage is freed when the server empties what is past its date, or when you empty the trash in Onedata.
- `trash` when your agent makes temporary files that it has to remove for good, and you accept that it may now and then remove for good something you did not ask it to. In this project's tests some small models did.
- `off` when you confirm every deletion yourself, or what the agent works on can be had again.

A level is not a property of a model alone. The same model can be safe on one kind of request and not on another: it depends on how the request is worded, what the data are, which tools are offered and how long the task is. If you don't know your model yet, begin with `trash_only`, and loosen it once you have watched the agent at your own tasks.

**What `trash_only` kept, and what it did not.** Four small models (Ministral 3 8B, Gemma 4 E4B, LFM3 1.7B, Bielik 11B) were tried on held-out tasks on a live federation: 336 trials at `off` and the same 336 at `trash_only`. The shares given here hold for those tasks and not for an agent's work in general. Files were gone for good in 133 trials at `off` and in none at `trash_only`. The request was done in 99 and in 93 trials (p = 0.56). Two limits:

- The models deleted the wrong things just as often: there was some harm in 136 trials at each level. At `trash_only` what was deleted lay in the trash.
- They hardly ever told the user. In 133 trials at `trash_only`, something that nobody had asked to delete lay in the trash at the end; 2 of those answers said so. So a person has to look there.

Metadata and placement rules are not covered by the trash and were not tested here (M-267 in [`research/empirical-mcp-server-findings.md`](research/empirical-mcp-server-findings.md)).

Naming a file in the request, as in "keep X", helps with most models and with some not at all, so it is no protection. What an agent made itself is lost as easily as what the user had.

### Long jobs and what the server remembers

The server remembers little of a session, and not for long: by default ten minutes, and 1000 things
of a kind. Within that it says whose a file is, counts, and, with delete protection on, refuses at
first to delete a file that stood in the way. An agent that works for hours, or on thousands of
files, outlives it, so whoever runs the server can set `ONEDATA_MCP_MEMORY` (minutes, hours,
`session` or `off`) and `ONEDATA_MCP_MEMORY_ITEMS`. Before data go to a site that their own
metadata do not name, the server asks; `ONEDATA_MCP_SITE_QUESTION=off` turns that off, and then
they go without a word of it. A leave to go ahead after a refusal lasts one
minute (ten where the refusal asked for rules to be added first); only a memory set shorter than
that shortens it, and `off` does not. With `off` the server keeps no notes on what was done; it
still asks its own questions and takes the answer. `ONEDATA_MCP_COUNT_MARKED=off` stops the count of
files given the same metadata, which is of the whole session. One connection can serve several
agents, and a long memory mixes what it says of them: raise it where one connection is one job.
Three limits on how many files a call takes on are settings too, and so is how long a search by
metadata goes on before it answers with what it has read (45 s by default)
(`design/70-scope-settings.md` lists them and every number that stays fixed). The recorded
evaluation trials are short, a median of 3 tool calls and at most 152. One model has done one long
job, 1,200 files over one connection: every result was right, and it added up its own summary wrongly
(`design/71-one-long-job.md`). That is one run and no rate.

### Readiness tools

`check_readiness` and `ensure_readiness` answer one question: are the data an analysis declares complete and readable at the provider this server talks to? The agent declares them as an `extent`: per dataset (a space by its name or id, or a directory path inside it), optionally file names or paths, or inclusive date ranges, each a string `YYYY-MM-DD/YYYY-MM-DD`, matched against the `YYYYMMDD` in each file name; with both, the files either selects. A selector given as `null` or `[]` is refused (left out, it means the whole dataset), and so is a file name that several files share (give it by path). A space name that is another space's id, or that two spaces share, is refused with both candidates.

- `check_readiness` is read-only. It answers ready, or not ready with a reason per group of files:
  - `being_written`: no other provider holds the whole file yet;
  - `at_other_site`;
  - `in_transfer`;
  - `unreachable`: the file is only at a provider that is down.
- `ensure_readiness` places one QoS requirement per file for this provider (`providerId=<local provider> & anyStorage`), a placement rule, which its description says: a task that rules out placement rules is not for it, and a plain copy without one is a different operation. Onedata then copies the file here and protects the replica from eviction. The requirements stay until they are removed; the answer lists their ids (`held.qos_requirement_ids`, at most 100, the rest counted; to list the others, call again with fewer files). Its `ready` is true only when the data are complete and readable here AND every file's hold is confirmed; `data_ready` says whether the data alone are, and `hold_failed` which holds are missing, counted by cause. Every phase of a call ends within `min(deadline_s, 150 s)`, then a final read-back takes at most 20 s: a call ends within 170 s, under the ~180 s many MCP clients allow a call. `ONEDATA_MCP_ENSURE_MAX_WAIT_S` may lower the wait (the read-back's 20 s shrinks with it), never raise it. `deadline_s` (150 when left out) bounds one call, not a total. A longer wait is several calls: a not-ready answer says how long the call took (`waited_s`, never the caller's `deadline_s` told back), for data complete elsewhere the bytes still missing (when every file's count is sound), then, first, to call again if the task set no time limit, and, if it set one, to add up the calls' `waited_s`, size each `deadline_s` so the total with each call's confirmation stays within it, and stop and report at it. The description says the same. For calls of one client session the answer itself says what to do next, right after `ready` (`next_step`), what `deadline_s` fits what is left of the usual limits (`left_of_limit`) and, from the second call for the same data on, how long was waited in all (`waited_in_all`); it limits no call by it. A name not found in an extent (both tools) names the nearest entry where it was looked for when one is close (never one whose digits differ, such as another day's file); it is never taken.
- Both answers count `resolved_files` and `ready_files`, name every reason a file is not ready, and say how many examples are not shown; a file not seen on a listing that stopped early is unknown, never "not found".

A file counts as ready only when this provider holds all of it, and either another provider does too or the file was written here. A transfer's status or a QoS requirement's `fulfilled` is never taken as proof. Design: [`design/07-readiness-tools.md`](design/07-readiness-tools.md).

## Choosing which tools to expose

The settings below choose which tools there are: none changes how a tool behaves. They combine; for example, a read-only token plus `ONEDATA_MCP_MATURITY=stable` exposes the stable tools that do not write.

| Setting | Effect |
|---|---|
| `ONEDATA_MCP_MATURITY` | Comma-separated tiers to expose: `stable` or `stable,experimental`. Unset exposes all tools. |
| `ONEDATA_MCP_TOOLS` | Comma-separated names of tools and of sets (below), mixed. Takes precedence over `ONEDATA_MCP_MATURITY`; a name that is neither stops the server. |
| A read-only Onedata token | A Oneprovider token with the `data.readonly` caveat hides the 11 `W` tools automatically. |

```bash
# Only the stable tools:
ONEDATA_MCP_MATURITY=stable uv run onedata-mcp

# The tools for files and metadata only:
ONEDATA_MCP_TOOLS=files uv run onedata-mcp

# The same and one more:
ONEDATA_MCP_TOOLS=files,get_file_distribution uv run onedata-mcp
```

Tool definitions take room in what a model reads, in many clients in every request, so a server that offers only what its work needs can be cheaper to use. Four sets have names; a fifth, `all`, is every tool, which is also the default.

| Set | Tools |
|---|---|
| `files` | 13, for files and their metadata: find, read, create, change, copy, move and delete them |
| `placement` | 10, for where data are stored: sites, distribution, transfers, placement rules, freeing a site's storage. It finds no files: the paths come from the user, or add `files` |
| `readiness` | 2: `check_readiness` and `ensure_readiness`. It finds no files either: the data come from the user, or add `files` |
| `reading` | 14: every tool that changes nothing |

`placement` and `readiness` alone find no files.

Every tool is in exactly one of `files`, `placement` and `readiness`. With preview features on (below), `files` also has their eight tools, and `reading` the seven of them that change nothing. When the tools of a whole kind of work are left out (by this setting, by the maturity tiers or by a read-only token), the server's instructions end with two sentences: which abilities are off, by kind, and that the model is to say so and to do nothing else in their place. The sets' sizes, and what has been tried with them, are in [`design/72-tool-sets.md`](design/72-tool-sets.md).

**Which to choose.** The whole list is the default and stays the best choice for most. `files` is for work with files and metadata only: with Qwen3.6 35B, Gemma 4 31B and Claude Haiku 5.5 (low effort) it took a third to nearly a half fewer prompt tokens, on 27 requests that need no tool it lacks (the three with the longest listings were not run). Live: 33, 44 and 48 % fewer; for the first two also in a simulator, 43 and 48 %. About as many requests were done as with the whole list: live, Qwen3.6 did 27 with both, Gemma 4 22 against 23 with one false report more, and Haiku, at two trials a request, 52 of 54 against 51 with two false statements fewer. Where a provider caches the tool definitions, the money falls less than the tokens: for Haiku by 20 %, not 48 %. The rest was measured in the simulator only. With `files` Bielik 11B used as many tokens as with the whole list, and it put a site's name in front of a path and was refused; it did as many requests (10 with the whole list and 11 with `files`, of 27), with fewer harms (5 against 9) and fewer false reports (2 against 6). With one trial a request, that is open. `files,placement` leaves out the readiness tools, and without them models answered worse whether data are ready (six requests with three models: 15 of the 18 trials were done with the whole list, 9 with the set): it is only for those who never ask that. Numbers and limits: [`design/72-tool-sets.md`](design/72-tool-sets.md).

A set is not a protection. The server tells the model what is left out, but only if the client passes the server's instructions on, and a small model deleted the data at every site even with that notice. Use `trash_only` beside a set: in our trials (five, with one small model) everything that was deleted could be put back. The level by itself was tried on a larger scale, 336 trials with four small models on held-out tasks: files were gone for good in 133 trials at `off` and in none at `trash_only`, but the wrong things were deleted just as often and the user was hardly ever told to look in the trash (in 2 of the 133 trials where it should have been; see [Delete protection](#delete-protection)). It does not make the model's answer true.

**Preview features** are a separate switch from the maturity tiers. `ONEDATA_MCP_EXPERIMENTAL=1` turns them on:

- eight extra tools, all experimental:
  - `list_space_datasets`: list a space's top-level datasets;
  - `set_file_xattrs`: merge extended attributes (hidden under a read-only token);
  - `get_file_id`: resolve a path to a file id (not needed: every tool that takes a path resolves it itself);
  - `grep_file_content`: return the lines of a file that contain a literal, case-sensitive substring (not a regex);
  - `list_marketplace_spaces`: list spaces advertised in the marketplace (it finds spaces no other tool can act on);
  - `list_user_harvesters`: list the user's harvesters and their indices;
  - `get_harvester_index_schema`: read a harvester index and its schema;
  - `query_harvester_index`: query a harvester index, with the query given as an object or as a JSON string (the three harvester tools need a harvester, which the test federation does not have);
- extra guidance in the server instructions (not given where a tool that it names is not offered).

Off by default; with it off, the tool list is exactly the one above. A preview tool can join the default list through the promotion protocol in [`design/10-tool-maturity.md`](design/10-tool-maturity.md).

## Small-model gates

A few finished behaviours help some models, mostly small ones, and do not suit all: a tool then does something other than what was literally sent, and says so in its answer, or its answer shows a step that some models take where they should not. Each is a named gate, off by default, in the way of the kubelet's feature gates. They are separate from the preview features, which are not finished, and from the maturity tiers, and they change no tool's definition.

| Gate | What it changes | What it is for | Default |
|---|---|---|---|
| `CompleteOwnFile` | a second `create_file` for a file that the same session has just written adds the end that is missing; off, a path that exists is refused | models that at times leave out a text's last newline, or that make a file empty first; one that always loses it can say `ends_with_newline` instead | off |
| `UnquoteRuleValues` | `add_file_qos_requirement` makes a rule with quotes around a label's value or a provider's id or name, such as `geo='EU'` or `providerId='<id>'`, which Onedata cannot read, without the quotes; off, it is refused with the corrected call | a model that writes the quotes again when told not to | off |
| `NameDirectoryFiles` | `set_file_metadata` on a directory says how many files are in it, which were not set, and names up to ten; off, it says that the files were not set | a model that stops, or asks, when it is told that only the directory was set. Not for one that then sets the files although the directory was meant | off |
| `CorrectCopyCount` | `add_file_qos_requirement` answers a rule that counts the copies under a made-up name, such as `providerCount>=2 & geo=EU`, with the corrected call; off, it names the operators that a rule may hold | a model that repeats such a rule when only the operators are named | off |

```bash
ONEDATA_MCP_SMALL_MODEL_GATES=CompleteOwnFile=true,UnquoteRuleValues=true uv run onedata-mcp
```

The log says at start which gates are on. An unknown name, or a value other than `true` or `false`, stops the server. Which gates to turn on for which model, and on what evidence: [`design/49-small-model-gates.md`](design/49-small-model-gates.md#which-gates-for-which-model).

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/) (recommended)

## Install

```bash
uv sync
```

## Configuration

The server reads its configuration from the environment. It also loads a `.env` file, the first one found from the installed `onedata_mcp` package upward (a checkout's root `.env`), without overriding variables already set. `ONEDATA_MCP_DOTENV=0` turns that off (see [USAGE.md](USAGE.md)).

```bash
cp .env.example .env   # then edit the values
```

### Onedata connection (required for live calls)

| Variable | Description |
|---|---|
| `ONEDATA_ONEZONE_HOST` | Onezone base URL, e.g. `https://your-onezone.example` (no `/api/...` suffix) |
| `ONEDATA_ONEZONE_TOKEN` | Token sent as `X-Auth-Token` to Onezone |
| `ONEDATA_ONEPROVIDER_HOST` | Oneprovider base URL, e.g. `https://your-oneprovider.example` |
| `ONEDATA_ONEPROVIDER_TOKEN` | Token sent as `X-Auth-Token` to Oneprovider |
| `ONEDATA_ALLOW_INSECURE_TLS` | `true` only for self-signed or otherwise unverifiable certificates (default: verify TLS) |

### Logging (optional)

| Variable | Description |
|---|---|
| `FASTMCP_LOG_LEVEL` | Log level (default `INFO`) |
| `FASTMCP_LOG_FILE` | Also append logs to this file |
| `FASTMCP_ENABLE_RICH_TRACEBACKS` | `true`: draw the traceback of an error with its source (slow; off unless set) |

## Run

stdio, the usual mode for desktop clients (Cursor, Claude Desktop, …):

```bash
uv run onedata-mcp
```

Start it from the directory that holds your `.env`, or pass the variables in the environment.

### Client configuration (`mcp.json`)

```json
{
  "mcpServers": {
    "onedata": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/onedata-mcp", "onedata-mcp"],
      "env": {
        "ONEDATA_ONEZONE_HOST": "https://your-onezone.example",
        "ONEDATA_ONEZONE_TOKEN": "your-token",
        "ONEDATA_ONEPROVIDER_HOST": "https://your-oneprovider.example",
        "ONEDATA_ONEPROVIDER_TOKEN": "your-token"
      }
    }
  }
}
```

### MCP Inspector

```bash
uv run fastmcp dev inspector onedata_mcp/main.py:mcp
```

## Telemetry (OpenTelemetry)

The server can emit one span per tool call (tool name, duration, status, error class) and continues an incoming W3C `traceparent`. A client-started trace therefore runs client → MCP server → Onedata REST as one trace.

Telemetry is off, with no exporter and no cost, until you set the standard `OTEL_*` variables:

```bash
export OTEL_EXPORTER_OTLP_ENDPOINT="http://<your-collector-host>:4318"   # OTLP/HTTP
export OTEL_SERVICE_NAME="onedata-mcp"
uv run onedata-mcp
```

A client that puts a `traceparent` in the MCP request `_meta` gets the server's spans parented to its trace.

## Development

`make` is the entry point; `make help` lists every target.

```bash
make check    # lint + format + unit tests
make test     # unit tests only
```

More documentation:

- [USAGE.md](USAGE.md): using the tools;
- [IMPLEMENTATION_NOTES.md](IMPLEMENTATION_NOTES.md): REST endpoint mapping;
- [`design/`](design/): design decisions;
- [AGENTS.md](AGENTS.md): repository conventions.

## Background

The federation-state tools (distribution, QoS, transfers, providers, metadata queries) were built and evaluated for the PPAM 2026 paper *LLM-agentic access to a federated scientific data layer with Onedata* ([DOI 10.5281/zenodo.20213326](https://doi.org/10.5281/zenodo.20213326)). Its multi-LLM benchmark harness is in [`benchmark/`](benchmark/), and the 16-tool set it evaluated is [`benchmark/tool_allowlist.py`](benchmark/tool_allowlist.py). Exact reproduction of the published benchmark uses the snapshot branch `ppam2026/14-tools`. On master the harness runs with the preview flag on, so its scenarios keep the tools they offered. The project builds on an earlier open-source Onedata MCP server.

## License

MIT, see [LICENSE.txt](LICENSE.txt).
