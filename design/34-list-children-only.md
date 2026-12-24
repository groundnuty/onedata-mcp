# `list_children` answers "which subdirectories" in one call

Status: built 2026-12-22 on branch `feat/list-children-only`, in code, unit tests and records. No model was called, no federation was touched, and the live test was extended but not run. The decisions are the coordinator's.

## Finding

M-120: LCp asks for the subdirectories of a directory of 113 entries, three of them beyond any first page. A page holds 10 entries by default, so most of the listing is twelve calls and eleven copies of a page token, and several families stopped before the end.

## Change

1. `list_children` gains an optional `only`, `"directories"` or `"files"` (regular files). The server reads the directory's pages itself (200 entries a page) and answers:

   | Field | What it holds |
   |---|---|
   | `children` | the entries of that type, with the usual attributes, at most `limit` (100 by default with `only`) |
   | `count` | how many of the entries read are of that type |
   | `entriesRead` | how many entries were read |
   | `allEntriesRead` | whether that was the whole directory |
   | `note` | the same in words, with what is not listed or not read |

   It reads at most 10,000 entries for at most 30 s, each page request given only what is left of the time. A read that stops early, at either bound or because the provider gives no way to read on, says how many entries were read and that there may be matches among the rest. An entry that comes without a known type is counted in neither, and the note says so rather than leave "none" standing for it. A page that fails is an error that says how far the read got. No `token` and no non-zero `offset` is taken, and no token is returned.

2. Without `only`, a page that is not the last says what it holds, after the sentence it had: "This page holds 0 directories and 10 files." Symbolic links are named when there are any. Nothing is counted when an entry has no type.

3. The description gains one sentence: "To find the subdirectories (or the files) of a directory without paging through it, set `only` to "directories" (or "files")."

## Choices

Each can be reversed without the rest.

- **One pass.** The scan asks for the caller's attributes and `type`, not `type` alone followed by a read per match. The requested plan said "only the attributes it needs to tell the type"; matching entries have to come with the usual attributes, and one pass gives them with no further request and no second moment to disagree with.
- **`type` is always asked for**, with or without `only`, and dropped from the entries when the caller did not name it. Without it neither the filter nor the page's counts could be had from `attributes: ["name"]`.
- **Symbolic links are in neither** `directories` nor `files`, as with `find -type d` and `-type f`, whatever they point to. The answer counts them.
- **`only: "files"` is one level,** as a listing without `only` is. The note speaks of "this directory's entries" and adds nothing about what lies deeper; the re-check's LCo shows whether that is enough.
- **`limit` publishes as before** (integer, 1 to 100, default 10), so that `only` is the one input added. A `limit` left out is told from a 10 by an `IntEnum` member as the default: a page then holds up to 10, `only` returns up to 100. The published default is the page's; the description gives the other.
- **A wrong value of `only`** is refused by the schema, with no accommodation of near-misses.

## Surface

| Selection | Before | After |
|---|---|---|
| `list_children` alone | `726d5e587763b1e469ccf1932ae62c9be6a871a9c2f40a21113c2f215664aafa` | `f0e5988e1f04fce3119155230a04a14c61ddabac31a7b20521984e2fb9df6ae4` |
| FILE_TOOLS | `38b59e1ca75019da6d0cd4217c2f4cc229268fb2c286a5f3bbdcc973c0ebf496` | `114163cdf7819521116729a18a0b7d2be7ebba795b9b21c398543fbf460cdb5d` |

The other sets of `make k2val-surfaces PANEL=1` hash as before: K1, K2, RC_TOOLS, RE_TOOLS, ST7_TOOLS and all 17 PPAM sets. No PPAM scenario offers `list_children`, in PPAM's harness or in the port, so no PPAM surface or score moves. The pinned servers' tables are unchanged.

## Harness

The required call of LC, LCn, LCp and LCi was "every entry seen in a `children` list", which an `only` answer cannot meet. It now also accepts an `only="directories"` answer on the trial directory (by its id for LCi) that read the whole directory (`allEntriesRead`, and at least as many entries as the fixture holds) and listed every directory it found (`count` equal to the entries listed). Then only the directories have to have been seen. A cut read, a list cut by `limit`, `only="files"` and a refused call are not evidence. A call without `only` is judged as before.

## Not checked

- No live run. The live test (`test/live/test_files_live.py`) now reads LCp's shape through `only` with pages of 4, so that 25.0's tokens are followed.
- **Page size, measured on the validation federation (2026-12-22, a loaded host):** a directory of 1,000 empty files took 6.8 to 9.2 s for one page of 1,000 (three reads) and 0.9 s for a page of 100, about 7 to 9 ms an entry. The client cuts a request off after 5 s, so the first form, 1,000 a page, would have failed on any directory of some 600 entries or more. The read now takes 200 a page. At that speed 30 s covers about 3,000 to 4,000 entries; beyond it the answer says that the rest were not read.
- Both bounds are tested in unit tests only.

## Re-check

**Run in round 4, on eight configs** (design/23, "Rounds 3 to 7"): LCp 64 of 64, each in one call with `only`; LC, LCi, LCn and LCo all passed (320 trials). No read was cut short.

`only` is an added optional input, and no existing input changes its type, default or bounds (the descriptions of `limit`, `offset` and `token` are reworded), so design/10's rule for an added input applies to the schema. Omitting `only` leaves the entries returned as they were; a page that is not the last gains a sentence in `more`, which by itself is a result's change. Whether the two together stay within that rule was for the coordinator to say: they do, and the tool stays stable (design/10, "Tiers after rounds 3 to 11"). The re-check written for them: **K=8 on LC, LCi, LCn, LCo and LCp, on `bielik`, `gemma`, `deepseek` and `haiku-low`** (160 trials). design/10 names every config served then; these are the four chosen. To read there:

- whether `only` is used, `bielik` first: it made one call with the default arguments in all 20 trials so far;
- where `only` is not used, whether the page's counts stop the ten files being given as the subdirectories;
- LCo, where `only: "files"` would miss the file under `calib_runs`;
- `haiku-low`, which passed LCp in two calls, unchanged.
