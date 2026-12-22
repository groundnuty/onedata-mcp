# Simplification: taking out what had no measured benefit

Status: built 2026-12-22 on branch `refactor/simplify-accommodations`, in code, unit tests and records. No model was called, no federation was touched and no live test was run. The decisions are the coordinator's.

The accommodation batches added about 2,600 lines to `onedata_mcp/` since `c5a47c4`. An audit found that some 43% of them had no measured benefit or were never used by any trial. `onedata_mcp/` goes from 12,032 lines to 10,618: code from 7,514 to 6,768, comments and docstrings from 3,140 to 2,588. Its tree is `788cb3d3c67950707f00453591f655d5d4190872`. No tool's name, description, input schema or annotations change, and none of the surface hashes moved.

## What went

"Lines" is the net change in `onedata_mcp/`.

| What went | Lines | Why | What replaces it |
|---|---|---|---|
| M-105: refusing a rule identical to an unmeetable one, with the mirror of 25.0's stored form | -285 | never drawn; a request per rule | nothing: the rule is added |
| M-103: reading the filter's `file` under the space | -112 | never drawn | a plain lookup of the file as given |
| M-59: reading a declared path in its other form, its hints and `read_as` | -170 | drawn once | the path is matched as declared; the directory hint stays |
| M-82: the trash and archives root hint | -33 | never drawn | Onedata's answer |
| M-108 in `get_transfer` and `remove_qos_requirement` | -18 | never drawn there | the earlier hints; `get_qos_requirement` keeps the fact |
| M-110: the page-token decoder (`api/page_tokens.py`) | -174 | an Erlang-term reader for a partial gain (3 of 11 next tokens whole) | one sentence on a 5xx to a call with a page token |
| A second assignment of the transfers module's timer | -1 | no caller | nothing |
| M-111: the mirror of 25.0's scanner and grammar (`api/qos_expression.py`), M-118's wording with it | -233 | a copy of Onedata's rules | the expression goes to Onedata; on `400 invalidQosExpression` the tool says it could not be read and names the operator characters |
| M-82: the copy of the attribute names and the check before the request | -49 | a copy of Onedata's rules | the allowed list of Onedata's own 400 |
| M-112: the id-shape test and "it may have been removed already" | -21 | never drawn | "no requirement with this id exists now", and where the ids are |
| M-77: the resume token past 1,000 transfers | -72 | the audit: no measured benefit | the read stops at the bound and says older transfers were not read |
| The same-second tie break of the filtered order | -13 | the audit: no measured benefit | time, then id |
| The two near copies of the bounded wait (M-63, M-99) | -15 | duplication | `api/waiting.py`; same limits, texts and environment variables |
| Rationale and history in comments and docstrings | -218 | it is in the design notes | one or two lines with the finding id |

Kept: the transfer filter (M-77) and M-76, M-78, M-89, M-95, M-86, M-81, M-12, M-92, M-93, M-98, M-99, M-101, M-53, M-70, M-69, M-74, M-79, M-61, M-115 and M-117. M-12's code and comments are untouched.

## Choices made on the way

- **M-59.** The other form's guards and hints went with it: the check that a path names a space, the hint that such a path is outside the dataset, and the hint for a path read inside the dataset. A path in the other form is now answered "not found", as before M-59.
- **M-111.** Onedata's own message is not appended: it quotes a single token, which models copied into their next expression (M-118). Only the MCP tool rewords the refusal; the API's other callers get Onedata's answer.
- **M-115.** A string is split only when every part is shaped like an attribute name (letters, digits, `_`, `.`, or `xattr.<key>`). Any other string keeps the earlier refusal, which asks for a list.
- **M-82, attribute names.** The reworded error needs `details.key` to be `attributes` and a non-empty `details.allowed`; any other body passes on as Onedata gave it. The key and the list are as design/22 records them from stored answers; no live test was run.
- **M-77.** `page_token` stays in the schema for the unfiltered listing. Given with `file`, it is refused. Matches read before a cut are listed.

The harness needed no change to load or score old records. Its tests changed where they imported or expected what went, and its phase C plan changed for design/23's new decisions.

## The re-check

- Bielik on PP-A5, PP-P3 and PP-D2, 8 runs each.
- A 3-run smoke on `haiku-low` and `bielik` over FA, LCp, ST4, ST7, RC, RE and V3.

Not run: the live tests edited here (`test/live/test_qos_live.py`, `test/live/test_files_live.py`).
