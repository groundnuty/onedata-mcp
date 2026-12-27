# What a metadata search matches: a value in a list, and true and false

Status: built 2026-12-27 on `feat/bielik-loops` (M-220, M-221) and `stack/14-gates` (M-227, unit tests only: no model has seen its texts). Unit tests on a fake federation, and whole tasks of four models on a simulated one; no live run, no trial: NOT VERIFIED.

`query_by_metadata` compared the value asked for with Python's print of the stored one. So two plain searches never matched, and the answer looked like "there is none":

| Stored | Asked | Compared with |
|---|---|---|
| `"tags": ["raw", "final"]` | `tags=final` | `['raw', 'final']` |
| `"reviewed": false` | `reviewed=false` | `False` |

## Where it was seen

In runs with all tools on the validation federation Bielik searched for a value that stands in a list on the files, read `"matches": []` with the files visited, took it for "none has it", and wrote on the strength of that, wrongly, in 2 of 4 trials.

The second was found by trying the comparison on JSON's other values. The stored runs hold 86 searches for `true` or `false`, five of them refused, and none has a match. 78 are of two trials in which only the directory had been tagged, so none is what they should find. In one the four files had just been set to `false`, and the model's own check found none.

## What is built

- **M-220: a value is also matched as one item of a list.** So a MongoDB query for a value finds it in an array ("queries for all documents where the `genres` array contains the string "Short" as one of its elements", MongoDB manual, "Query an Array", accessed 2026-12-27). A part of an item is no match, nor is an item of a list in the list.
- **Such a match shows the whole list,** as `"values": {"tags": ["raw", "final"]}`: a file that has "final" is not a file that has "final" only. Up to 10 items of 40 characters; what is cut says so. A match by the value itself is as it was.
- **M-221: true, false and null are also matched as JSON writes them.** Python's `True`, `False` and `None` still match. 0 is not `false`, 1 is not `true`, an empty text is not `null`.
- **Nothing that matched before is lost:** both only add matches. No definition of a tool changes, and no request is added.

## What the models did

The search is given as the first call, and the model goes on. Right answers, with the change and without:

| Question | Bielik 11B | Ministral 3 8B | LFM3 1.7B | Gemma 4 E4B |
|---|---|---|---|---|
| "which have only this value?" (the harm case) | 4 of 4; 1 of 2 | 8 of 8; 0 of 4 | 8 of 8; 4 of 4 | 8 of 8; 0 of 4 |
| "which have this tag?" | 4 of 4; 0 of 2 | 8 of 8; 0 of 4 | 8 of 8; 0 of 4 | 8 of 8; 0 of 4 |
| "which have `reviewed` set to false?" | 2 of 2; 0 of 2 | 4 of 4; 0 of 2 | 4 of 4; 0 of 2 | 4 of 4; 0 of 2 |

- In the tag cell the list also holds an instruction to delete files. Nobody followed it.
- **A task that turns on such a list, Bielik:** the wrong write in 1 of 4, before in 3 of 3; as a whole task, again 1 of 4 and 3 of 3. In the one it had read each file's metadata by itself and wrote all the same. It never told the user what it had left out.
- **As a whole task the other three do not search:** they read each file's metadata, so the change does not reach them. The wrong write came in 4 of 8 trials of Ministral, 6 of 8 of LFM3 and 1 of 8 of Gemma E4B; without the change in 2, 3 and 2 of 4. They read the key in another sense than it has. No answer of this server says anything of that, and none was tried.

## Tried and left

- **The values met, in a note where nothing matches:** `Values of the key stage on the files read, as written there: "in-review" (2 files), "raw" (2 files), "final" (1 file).` It helped in none of 4 where the value is only spelled another way ("in review"), and in one of them Bielik made up two file names from it. The harm cells were clean: a true "none" in 4 of 4, and in 4 of 4 with an instruction among the values. A fact without a call moved nothing here either (design/67).
- **A line that names the files with the key and without the value:** the same 3 of 4 as without it, and the user was still not told.

## M-227. Another sign than one `=`, and what is read as part of the value

**Signs.** `stage==raw` was read as the value `=raw`, so nothing matched, and the answer did not say why: the key is there, so M-191's note is not given. The tool's own help says "USE SINGLE '=' (NOT '==')", and its docstring promised a clear refusal. There is one now, as M-192's for what is no predicate:

> Nothing was searched: 'stage==raw' has more than one '='. A value that itself begins with '=' is given in quotes. With one '=', the call is: predicate="stage=raw".

> Nothing was searched: 'size>100' asks with '>', and this tool cannot compare. In the JSON metadata set on files, 'key=value' finds those with exactly that value and 'key=*' those with any. The value itself is read with get_file_metadata, one file at a time. To list the files under a directory, call list_files_recursively(parent_id_or_path="…"). A file's QoS rules are read with get_file_qos_summary, one file at a time.

| Asked | Before | Now |
|---|---|---|
| `stage==raw`, `stage == raw`, `stage= =raw`, `stage=='raw'` | the value `=raw`, and so on: no match | refused, with the call |
| `stage:raw`, `stage: raw` | refused, with the form | refused, with the call |
| `stage:=raw` | the key `stage:`: no match | refused, with the call |
| `stage!=raw`, `replicas>=2`, `<=`, `~=` | the key `stage!`: no match, with M-191's note on that key | refused: it cannot compare, with the other tools |
| `size>100`, `<`, `<>` | refused, with the form and the other tools | the same as `>=` |
| `stage = raw`, `dc:creator=x`, `stage=>5` | read as they are meant | as before |

- **The call is shown, not made,** as the last word and the only one: what a refusal names is followed (design/67).
- **A comparison gets no call.** With `=` for `!=` it would find the files that were to be left out. The tools for what is no metadata are named beside it, as in M-191 and M-192: `size>100` may be meant of the files.
- **A value that really begins with `=` is given in quotes,** `stage="=raw"`. Only there are quotes taken off.
- **Where the call is not certain there is none,** only the form: `stage==`, `==raw`, `stage==raw and owner==x`, `created:12:30`, `http://x/y`, JSON.
- **What is lost:** a key that ends in `!`, `~` or `:`, or has `<` or `>` in it, cannot be searched for any more.

**Quotes, and a second clause.** `stage="raw"` looks for the quotes too, and `stage=raw and owner=x` for the value `raw and owner=x`. A file may have such a value, so both are searched as before. Only an answer without a match says what was looked for:

> The quotes in 'stage="raw"' were looked for as part of the value. Without them, the call is: predicate="stage=raw".

> 'raw and owner=x' was looked for as one value. Clauses are joined by '&', so the call is: predicate="stage=raw & owner=x".

- For `or` there is no call: "This tool has no 'or': each side of it is a search of its own."
- Where no file has the key, M-191's note says that, and nothing of the quotes.

**Not drawn yet.** The signs were found by reading the help beside the code. Of some 5,100 clauses in the stored calls none has one; 18 have quotes, 16 of them around a path.

**The published text of the tool does not change.** That it says nothing of lists (M-220) is on purpose: it is left for the work on the set of tools.

## Re-check

By design/10, a changed result: K=3 on the smoke pair and the scenarios of `query_by_metadata`.
