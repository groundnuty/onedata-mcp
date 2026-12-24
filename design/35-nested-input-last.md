# The nested input goes last

Status: built 2026-12-22 on branch `fix/nested-input-last`, in code, unit tests and records. No model was called for the change and no federation was touched. The first-call measurement below was the coordinator's.

**Not enough (2026-12-23, design/38).** Where 13 tools are offered Bielik still wrote malformed calls with the order changed. The probe below offered three tools and could not see it. The ranges are now strings.

## Finding

M-97, reopened. Bielik-11B leaves malformed tool calls in its answer for `ensure_readiness`: it closes one bracket too many after the nested `extent` and then adds `deadline_s`. In the stored runs 27 of its 143 readiness trials are malformed and 9 more had a call refused; its RE scenario passed 2 of 11.

The operator had decided M-97 the model's (2026-12-20). On 2026-12-22 the operator asked to improve everything possible, and the coordinator reopened it on this evidence. Models were asked only for their first call, on RE's stored briefs, with the tool definition as served or changed:

| Definition | Bielik (16 each) | Gemma 31B, GLM-5.3-Flash, DeepSeek V4.1 (8 each) |
|---|---|---|
| as served: `extent`, then `deadline_s` | 0 right, 15 malformed, 1 wrong content | 8, 8, 8 right |
| `deadline_s` first, nothing else changed | 16 right | 8, 8, 8 right |
| `start` and `end` on the item, not nested | 16 right | not asked |
| ranges as "start/end" strings | 16 right | not asked |

So the order alone is enough, and the simplest change wins: no new input form.

## Change

1. `ensure_readiness` publishes `deadline_s` before `extent`, in `properties` and in `required`. Names, types, bounds and descriptions are unchanged. A client calls by name, and nothing calls the tool's wrapper in Python. The positional calls (the wrapper's own, and the tests') are of the API function `ensure_readiness(extent, deadline_s)` in `onedata_mcp/api/readiness.py`, which publishes nothing and is unchanged.
2. Every published tool was listed offline, the preview tools included (31). "Nested" is an object, a list of objects or a free-form JSON value. These have such an input, or a string that holds one:

   | Tool | Inputs as published before | Nested | Action |
   |---|---|---|---|
   | `ensure_readiness` | `extent`, `deadline_s` | `extent` | now `deadline_s`, `extent` |
   | `check_readiness` | `extent` | `extent` | none: the only input |
   | `query_harvester_index` (preview) | `harvester_id`, `index_id`, `query` | `query` (object or JSON string) | none: already last |
   | `set_file_xattrs` (preview) | `file_id_or_path`, `xattrs` | `xattrs` (object or JSON string) | none: already last |
   | `set_file_metadata` | `file_id_or_path`, `metadata_type`, `metadata` | none by its schema: `metadata` is a string that holds JSON, RDF or xattrs | none: already last |

   A list of plain strings is not nested here: `attributes` (`get_file_attributes`, `list_children`, `list_files_recursively`), `metadata_types` (`get_file_metadata`) and `tags` (`list_marketplace_spaces`). Nor is a string in a syntax of its own (`predicate`, `expression`, `content`).

3. `test/unit/test_nested_input_last.py` lists every registered tool with the preview flag on and fails when a flat input follows a nested one, in `properties` or in `required`. Its exception list is empty; an entry that no longer applies fails too.

## Surface

| Set | Before | After |
|---|---|---|
| K2 | `8aa9fa1917669f6c24146d4895a57f48430b0366b3ac86380ee2975ce39fcaad` | `690ee4a1e8dccf84e02a5a314f40beabdc63cfdd58c0581b9eab2be4ed97be1c` |
| RE_TOOLS | `6b0a76ea0a994170e52e5d0fca4f8d9b2d07e570a1cd50eb3079352b3c324aa2` | `6b0e8de54dd1f6e4ac692939ab94e5c8f8eba67da5d61c80a91d3682d7c7352f` |

`ensure_readiness` alone moves from `44737c2f92e84fbb1eb935f82b287b64cf1ed56b36e6c357a8436429df651832` (design/18) to `4cb7cb323831a51e790d5bd7cc327d98550cdd4df3480a93d25dc42b2cf6a690`.

The other sets of `make k2val-surfaces PANEL=1` hash as before: K1, FILE_TOOLS, RC_TOOLS, ST7_TOOLS and all 17 PPAM sets. The pinned servers' tables are unchanged.

The hash renders a listing with sorted keys, so it sees the order of `required` and not that of `properties`. These two sets moved because both inputs are required. A reorder that touches optional inputs only would move no hash, so the unit test guards the order, not the surface record.

## Design/10

"Staying stable" counts every change of an input schema, an added optional input apart, as a reason to return a stable tool to experimental. Here every name, type, bound and description is as before and the same inputs are required, so no client breaks, and as a JSON Schema the definition accepts the same calls: only the order differs, which is what a model reads. By the letter of the rule this change demotes all the same. This branch does not demote: `ensure_readiness` stays in `STABLE`, the K=8 re-check below is owed, and whether to demote is the coordinator's call. Since 2026-12-24: kept stable for now, an exception for the operator to grant or refuse (design/10, "Tiers after rounds 3 to 11").

## What it does not cover

- **`check_readiness`.** 9 of the 27 malformed calls are its calls, with an item's braces closed in the wrong order (RCn, V4, V5). Its only input is `extent`, so no order helps. The flatter forms in the table were not asked on it.
- **The refused calls.** The 9 refused are `ensure_readiness` calls with no `deadline_s`, in V6 and V7, whose briefs name no time limit. Whether the order helps there was not measured.
- **Trials.** The measurement covers one brief and first calls only.

## Re-check

**Run in round 4** (design/23, "Rounds 3 to 7"): Bielik's RE 8 of 8 and no malformed call where 3 or 5 tools are offered, 19 malformed calls in V4 to V7's 32 trials, which design/38 answers.

As it was written: K=8 on the readiness scenarios (RC, RCi, RCn, RCo, RCp, RE, REn, REo, REp and V4 to V7) on the served configs, Bielik first. What each group can show:

- **RE, REn, REp** (RE_TOOLS): the change's own test. No call with `deadline_s` after the arguments.
- **RCo, REo, V4 to V7** (K2, both readiness tools): `ensure_readiness` as changed. In V6 and V7, whether calls still leave `deadline_s` out. `check_readiness` is unchanged, so its malformed shape can recur and says nothing against this change.
- **RC, RCi, RCn, RCp** (RC_TOOLS): these offer `check_readiness` and not `ensure_readiness`, and their surface did not move. They cannot show an effect of this change and serve only as a control.

A model now writes `deadline_s` before the extent, so also read whether its values move where the records turn on them (M-57, M-66, M-71).
