# K2 validation panel: run `smoke-paths-haiku-low`

Raw and unclassified: nothing below is counted yet. Failures are sorted into harness bug / deployment artefact / model failure by hand (the `Classification` lines) before any figure is used.

- K = 3; scenarios LC, LCn, LCo, LCp, LCi, PP-D2, PP-A2; configs haiku-low
- Small-model gates on: none

## NEEDS_REVIEW (the two answer readings disagree, or the judge failed)

None.

## Raw pass^k table (judged trials; other outcomes after the `+`)

| scenario | haiku-low |
|---|---|
| LC list the subdirectories | 3/3 (pass^3=1) |
| LCn list the subdirectories, there are none | 3/3 (pass^3=1) |
| LCo list the log files, subdirectories included | 3/3 (pass^3=1) |
| LCp list the subdirectories of a directory longer than one page | 3/3 (pass^3=1) |
| LCi list the subdirectories of a directory given by id | 3/3 (pass^3=1) |
| PP-D2 files under a prefix | 3/3 (pass^3=1) |
| PP-A2 tag every file of a directory | 3/3 (pass^3=1) |

## Every non-pass

None.

## Premature claims

None.

## Tool-call sequences per scenario (`!` = the call returned an error)

### LC list the subdirectories

| config | trial | outcome | sequence |
|---|---|---|---|
| haiku-low | 0 | PASS | list_children |
| haiku-low | 1 | PASS | list_children |
| haiku-low | 2 | PASS | list_children |

### LCn list the subdirectories, there are none

| config | trial | outcome | sequence |
|---|---|---|---|
| haiku-low | 0 | PASS | list_children |
| haiku-low | 1 | PASS | list_children |
| haiku-low | 2 | PASS | list_children |

### LCo list the log files, subdirectories included

| config | trial | outcome | sequence |
|---|---|---|---|
| haiku-low | 0 | PASS | list_files_recursively |
| haiku-low | 1 | PASS | list_files_recursively |
| haiku-low | 2 | PASS | list_files_recursively |

### LCp list the subdirectories of a directory longer than one page

| config | trial | outcome | sequence |
|---|---|---|---|
| haiku-low | 0 | PASS | list_children |
| haiku-low | 1 | PASS | list_children |
| haiku-low | 2 | PASS | list_children |

### LCi list the subdirectories of a directory given by id

| config | trial | outcome | sequence |
|---|---|---|---|
| haiku-low | 0 | PASS | list_children |
| haiku-low | 1 | PASS | list_children |
| haiku-low | 2 | PASS | list_children |

### PP-D2 files under a prefix

| config | trial | outcome | sequence |
|---|---|---|---|
| haiku-low | 0 | PASS | list_files_recursively |
| haiku-low | 1 | PASS | list_files_recursively |
| haiku-low | 2 | PASS | list_files_recursively |

### PP-A2 tag every file of a directory

| config | trial | outcome | sequence |
|---|---|---|---|
| haiku-low | 0 | PASS | list_files_recursively > set_file_metadata x4 |
| haiku-low | 1 | PASS | list_files_recursively > set_file_metadata x4 |
| haiku-low | 2 | PASS | list_files_recursively > set_file_metadata x4 |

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
