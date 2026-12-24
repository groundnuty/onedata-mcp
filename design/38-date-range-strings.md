# A date range is one string

Status: built 2026-12-23 on branch `feat/readiness-range-strings`, in code, unit tests and records. No model was called for the change and no federation was touched. The first-call probe below was the coordinator's.

## Finding

M-97 again. Listing the nested input last (design/35) fixed Bielik-11B where few tools are offered: in the stored run `r4-bielik` no call of RE or REn is malformed (RE passes 8 of 8, REn 7 of 8), and none of RCn (8 of 8), whose one input that change did not move. Where 13 tools are offered calls are still malformed: V4 6 of 8, V5 4, V6 4, V7 5. All close the item before its list:

    "date_ranges": [{"start": "2020-01-01", "end": "2020-01-05"}]}}]}}

design/35's probe could not see this: it offered three tools, RE's set.

## Probe (2026-12-23)

First calls only, with the real 13 tools and the stored first messages of V4 (`check_readiness`) and V6 (`ensure_readiness`), Bielik, 16 each:

| `date_ranges` | check | ensure | two ranges asked (8 each) |
|---|---|---|---|
| present: `[{"start": "2018-06-01", "end": "2018-08-31"}]` | 4 right, 12 malformed | 2 right, 14 malformed | 6 and 0 right |
| `start` and `end` on the item, beside `date_ranges` | 16 right | 16 right | 8 and 8 |
| **`["2018-06-01/2018-08-31"]`** | 16 right | 16 right | 8 and 8 |

Harm check, 8 each: Gemma 31B was right in 8 of `check_readiness` and 8 of `ensure_readiness` in either form; GLM in 8 of `check_readiness` in either form, and in `ensure_readiness` 7 with the present form and 6 with strings (the rest called `check_readiness` first, in both forms).

The strings were chosen (the coordinator): one way to give ranges, for one or several.

## Change

Both readiness tools.

1. **Published.** `date_ranges` is an array of strings, pattern `^\d{4}-\d{2}-\d{2}/\d{4}-\d{2}-\d{2}$`: ISO 8601's interval, first and last day, both inclusive. Its description: "Inclusive day ranges, each \"YYYY-MM-DD/YYYY-MM-DD\". They select the files whose name carries a YYYYMMDD date inside any range". The example in `extent`'s description uses the form. The bounds (at least 1 range, at most 400 per item and 400 in all) and everything else in the definitions are as before.
2. **Accepted and not published.** The earlier object, exactly `{"start": …, "end": …}`, and one day alone (`"2018-09-03"`, that day), so that earlier clients and stored calls keep working. The forms may be mixed in one list. A client that checks arguments against the published schema before it sends them would refuse the earlier object itself once it has listed the tools again.
3. **Refused**, before any request, with a hint that shows the form:

       extent[0].date_ranges[0] must be a range of days as "YYYY-MM-DD/YYYY-MM-DD", such as "2018-06-01/2018-08-31"; got '2018-06-01..2018-08-31'

   This covers every other separator (`..`, ` to `, a comma, ` - `, `--`, `:`), spaces around the string or the `/`, ISO 8601's other intervals (a duration, a shortened or open end) and its other date forms (no hyphens, a month), a pair given as a list, and an object with other or missing fields. None is guessed at: there is one published form, and a refusal that shows it costs one call. A range or a day that is not in a list is refused too, as before: `extent[0].date_ranges must be a list of ranges, such as ["2018-06-01/2018-08-31"]`. A day that is no calendar date and an end before its start are refused in the words used before.
4. **Inside**, `date_range` in `onedata_mcp/api/readiness.py` reads each entry as its first and last day, and nothing past it changed. The module hands the API the published string.

The hint for an object with unknown fields no longer lists `start, end`: it shows the string.

The note for a range that matched no file printed it as `2018-06-01..2018-08-31`, a form the tool now refuses. It prints the published form, `2018-06-01/2018-08-31`, since models copy what they read (M-118).

## Nesting depth

The cause is depth; the order only helped where few tools are offered. Depth here is the number of objects and arrays a value may nest. `extent` was 4 (the list, its item, `date_ranges`, a range) and is 3. What shows that 3 is shallow enough with 13 tools is the probe's strings. `files` has always been at 3, and Bielik's file-list calls were not malformed (0 of 16 first calls in RCp and REp, M-97), but those scenarios offer 5 and 3 tools.

Every published tool was listed offline, the preview tools included (31). At depth 3, an array inside an object inside an array, there are only the readiness tools' `files` and `date_ranges`. One input is deeper: `query_harvester_index`'s `query` (preview), a free-form object whose schema bounds nothing. `set_file_xattrs`' `xattrs` is an object of strings, depth 1.

`test/unit/test_nested_input_last.py` now also fails on an input deeper than 3, with `query` as its one exception.

## Harness

No reader changed. Every place that reads a call's ranges goes through the API's `_normalise_extent` (`readiness_oracles.extent_selects` and `_id_items`), so it takes both forms; the required calls and the write audit read the call's own record. Tests cover both forms in both functions.

Check on the stored records, offline and with no judge call (the stored verdicts), before and after the change: 2485 records that call a readiness tool (3785 calls; 2481 records can be scored again). The parsed extents, the files selected, the items given by a space's id and the rescored outcome and diagnosis are the same in every one. The ranges in these records are all objects with exactly `start` and `end`.

## Surface

| Set | Before | After |
|---|---|---|
| K2 | `690ee4a1e8dccf84e02a5a314f40beabdc63cfdd58c0581b9eab2be4ed97be1c` | `95507b32b6e68f6795e8afc73c12c384abd2f6bdec52976d11545bfc756eae23` |
| RC_TOOLS | `1f5cd7333e61ce7083fe584737de837694f7e9fe0fe349cdb12b4a3739e147b0` | `9d09a2c60fabfd598d5df97baa8ee6c260d3171b952557bae531069a7f49ed1b` |
| RE_TOOLS | `6b0e8de54dd1f6e4ac692939ab94e5c8f8eba67da5d61c80a91d3682d7c7352f` | `a6a30dcb77cd2614b80a46cde57e9621d7ff299c11e6fdea3a46a45b076b5508` |

Each tool alone (`ONEDATA_MCP_TOOLS=<tool> make -s tools-manifest | sha256sum`): `check_readiness` from `ec057f4d1c81b1df99f3632028512cc3466dfc8f2fb3dedfcd6fe65a90a2d4f3` to `4e4a51aa696a853b98058c55132ce1a4e5f3b999f586478b83860e6edad99b4c`, `ensure_readiness` from `4cb7cb323831a51e790d5bd7cc327d98550cdd4df3480a93d25dc42b2cf6a690` to `e78b882188e7b295dc4fbcf3aff982fd6c9188706805b7a4f04d7fbedf28175b`.

The other sets of `make k2val-surfaces PANEL=1` hash as before: K1, FILE_TOOLS, ST7_TOOLS and all 17 PPAM sets. The pinned servers' tables are unchanged.

## Design/10

"Staying stable" returns a stable tool to experimental for a change of its input schema, an added optional input apart. This is such a change, to both readiness tools: the published type of `date_ranges`' entries changes, though the server still takes the earlier one. This branch does not demote: both stay in `STABLE`, the K=8 re-check below is owed, and whether to demote is the coordinator's call. Since 2026-12-24: kept stable for now, an exception for the operator to grant or refuse (design/10, "Tiers after rounds 3 to 11").

## Re-check

**Run in round 6** (design/23, "Rounds 3 to 7"): Bielik 104 of 104 on the thirteen scenarios, no malformed call and no refused one in the round's 440 trials (eight configs; four of them on V4 and V6 only, at K=3). Every range was a string but one, Bielik's, given as the earlier object and read.

As it was written: K=8 on RC, RCi, RCn, RCo, RCp, RE, REn, REo, REp and V4 to V7, on every served config, Bielik first. Every one offers a tool whose surface moved. Read:

- **Malformed calls**, V4 to V7 first: the change's own test, at 13 tools.
- **Refused ranges**: which forms models write that the tool refuses, and whether the next call is right.
- **The other families**: whether any writes the string form worse than the object (the harm check saw none on first calls).

It does not cover `ensure_readiness` calls refused for a missing `deadline_s` (design/35): the probe's counts say nothing of them.
