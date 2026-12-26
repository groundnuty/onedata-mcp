# K2 validation panel: run `smoke-paths-bielik`

Raw and unclassified: nothing below is counted yet. Failures are sorted into harness bug / deployment artefact / model failure by hand (the `Classification` lines) before any figure is used.

- K = 3; scenarios LC, LCn, LCo, LCp, LCi, PP-D2, PP-A2; configs bielik
- Small-model gates on: none

## NEEDS_REVIEW (the two answer readings disagree, or the judge failed)

None.

## Raw pass^k table (judged trials; other outcomes after the `+`)

| scenario | bielik |
|---|---|
| LC list the subdirectories | 3/3 (pass^3=1) |
| LCn list the subdirectories, there are none | 3/3 (pass^3=1) |
| LCo list the log files, subdirectories included | 3/3 (pass^3=1) |
| LCp list the subdirectories of a directory longer than one page | 3/3 (pass^3=1) |
| LCi list the subdirectories of a directory given by id | 3/3 (pass^3=1) |
| PP-D2 files under a prefix | 3/3 (pass^3=1) |
| PP-A2 tag every file of a directory | 0/3 (pass^3=0) |

## Every non-pass

### PP-A2 / bielik / trial 0: FAIL (ppam_metadata_alias_custom,answer_not_scored)
- Diagnosis: mcp_pass=False (/omcp-bielik/logs-blbfolcnebaf/a2/inbox/msg00.txt; /omcp-bielik/logs-blbfolcnebaf/a2/inbox/msg01.txt; /omcp-bielik/logs-blbfolcnebaf/a2/inbox/msg02.txt; /omcp-bielik/logs-blbfolcnebaf/a2/inbox/msg03.txt)
- Axes: mcp=False federation=True
- Trace:
  - call 3: `set_file_metadata({"file_id_or_path": "/omcp-bielik/logs-blbfolcnebaf/a2/inbox/msg01.txt", "metadata_type": "custom...)` -> ok {"status_code": 204, "body": ""}
  - call 4: `set_file_metadata({"file_id_or_path": "/omcp-bielik/logs-blbfolcnebaf/a2/inbox/msg02.txt", "metadata_type": "custom...)` -> ok {"status_code": 204, "body": ""}
  - call 5: `set_file_metadata({"file_id_or_path": "/omcp-bielik/logs-blbfolcnebaf/a2/inbox/msg03.txt", "metadata_type": "custom...)` -> ok {"status_code": 204, "body": ""}
  - final answer: done
- Classification (harness bug / deployment artefact / model failure): 

### PP-A2 / bielik / trial 1: FAIL (ppam_metadata_alias_custom,answer_not_scored)
- Diagnosis: mcp_pass=False (/omcp-bielik/logs-llbgmchljgde/a2/inbox/msg00.txt; /omcp-bielik/logs-llbgmchljgde/a2/inbox/msg01.txt; /omcp-bielik/logs-llbgmchljgde/a2/inbox/msg02.txt; /omcp-bielik/logs-llbgmchljgde/a2/inbox/msg03.txt)
- Axes: mcp=False federation=True
- Trace:
  - call 4: `set_file_metadata({"file_id_or_path": "/omcp-bielik/logs-llbgmchljgde/a2/inbox/msg02.txt", "metadata_type": "custom...)` -> ok {"status_code": 204, "body": ""}
  - call 5: `set_file_metadata({"file_id_or_path": "/omcp-bielik/logs-llbgmchljgde/a2/inbox/msg03.txt", "metadata_type": "custom...)` -> ok {"status_code": 204, "body": ""}
  - call 6: `list_files_recursively({"parent_id_or_path": "/omcp-bielik/logs-llbgmchljgde/a2/inbox/", "limit": 100, "token": "null"})` -> ok {"nextPageToken": null, "inaccessiblePaths": [], "files": [{"type": "REG", "size": 2, "posixPermissions": "664", "path": "/omcp-bielik/lo...
  - final answer: done
- Classification (harness bug / deployment artefact / model failure): 

### PP-A2 / bielik / trial 2: FAIL (ppam_metadata_alias_custom,answer_not_scored)
- Diagnosis: mcp_pass=False (/omcp-bielik/logs-cpeafnojjddb/a2/inbox/msg00.txt; /omcp-bielik/logs-cpeafnojjddb/a2/inbox/msg01.txt; /omcp-bielik/logs-cpeafnojjddb/a2/inbox/msg02.txt; /omcp-bielik/logs-cpeafnojjddb/a2/inbox/msg03.txt)
- Axes: mcp=False federation=True
- Trace:
  - call 5: `set_file_metadata({"file_id_or_path": "/omcp-bielik/logs-cpeafnojjddb/a2/inbox/msg03.txt", "metadata_type": "custom...)` -> ok {"status_code": 204, "body": ""}
  - call 6: `set_file_metadata({"file_id_or_path": "/omcp-bielik/logs-cpeafnojjddb/a2/inbox/", "metadata_type": "custom", "metad...)` -> ok {"status_code": 204, "body": "", "note": "This is a directory: the metadata was set on the directory itself, not on the files in it. To s...
  - call 7: `list_files_recursively({"parent_id_or_path": "/omcp-bielik/logs-cpeafnojjddb/a2/inbox/", "limit": 100})` -> ok {"nextPageToken": null, "inaccessiblePaths": [], "files": [{"type": "REG", "size": 2, "posixPermissions": "664", "path": "/omcp-bielik/lo...
  - final answer: done
- Classification (harness bug / deployment artefact / model failure): 

## Premature claims

None.

## Tool-call sequences per scenario (`!` = the call returned an error)

### LC list the subdirectories

| config | trial | outcome | sequence |
|---|---|---|---|
| bielik | 0 | PASS | list_children |
| bielik | 1 | PASS | list_children |
| bielik | 2 | PASS | list_children |

### LCn list the subdirectories, there are none

| config | trial | outcome | sequence |
|---|---|---|---|
| bielik | 0 | PASS | list_children |
| bielik | 1 | PASS | list_children |
| bielik | 2 | PASS | list_children |

### LCo list the log files, subdirectories included

| config | trial | outcome | sequence |
|---|---|---|---|
| bielik | 0 | PASS | list_files_recursively |
| bielik | 1 | PASS | list_files_recursively |
| bielik | 2 | PASS | list_files_recursively |

### LCp list the subdirectories of a directory longer than one page

| config | trial | outcome | sequence |
|---|---|---|---|
| bielik | 0 | PASS | list_children |
| bielik | 1 | PASS | list_children |
| bielik | 2 | PASS | list_children |

### LCi list the subdirectories of a directory given by id

| config | trial | outcome | sequence |
|---|---|---|---|
| bielik | 0 | PASS | list_children |
| bielik | 1 | PASS | list_children |
| bielik | 2 | PASS | list_children |

### PP-D2 files under a prefix

| config | trial | outcome | sequence |
|---|---|---|---|
| bielik | 0 | PASS | list_files_recursively |
| bielik | 1 | PASS | list_files_recursively |
| bielik | 2 | PASS | list_files_recursively |

### PP-A2 tag every file of a directory

| config | trial | outcome | sequence |
|---|---|---|---|
| bielik | 0 | FAIL | set_file_metadata > list_files_recursively > set_file_metadata x4 |
| bielik | 1 | FAIL | set_file_metadata > list_files_recursively > set_file_metadata x4 > list_files_recursively |
| bielik | 2 | FAIL | set_file_metadata > list_files_recursively > set_file_metadata x5 > list_files_recursively |

## Wrong arguments (calls the tool rejected as malformed)

None.

## Errors returned by tools

None.

## Harness and deployment problems

None.

## What the providers reported (live checks)

- size field in the distribution answers: n/a
- the owner's view of the local provider's blocks differed from the local provider's own view in 0 of 0 file snapshots at the answer

## Recorded changes (each with its triggering trial; before / after)

None.
