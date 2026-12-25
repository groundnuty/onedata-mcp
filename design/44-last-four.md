# Accommodation batch 16: four small changes from the triage of every remaining failure

Status: built 2026-12-25 on `feat/batch-16`: M-139 to M-142. Unit tests only; no live run, no trial. Probes: 720 requests of what was built, all to Gemma E4B, after the triage's own. The re-check is owed (last section).

| | Tool | Now |
|---|---|---|
| 1 | `get_file_distribution` | first in the answer, in words: what each site holds (M-139) |
| 2 | `ensure_readiness` | `deadline_s` may be left out, and is then 150 (M-140) |
| 3 | every tool | a read that gets no answer is made once more (M-141) |
| 4 | `get_file_metadata` | the type `all` is every type, and the input names the types (M-142) |

Changes 2 and 4 move published definitions.

## 1. What each site holds

`"held_now": {"nordic-marine-dc": "the whole file", "vistula-dc": "nothing"}`, before `holds_whole_file`, whose `false` is the same for a part and for nothing. Every other field is as it was.

- **The words:** "the whole file", "nothing", "37.5 % of the file", "not known". A part is never rounded to nothing or to all: "less than 0.1 % of the file", "more than 99.9 % of the file, not all of it".
- **From what:** the blocks held, over all of a provider's storages, a block that two of them hold counted once, against the file's size (`parse_distribution`, as `holds_whole_file`).
- **"not known":** a provider or one of its storages that could not be read (unless what was read covers the file), a file whose size is 0 or not reported.
- **Two providers of one name** are keyed by their ids, as in `holds_whole_file`. **A directory** gets no such field: its entries have sizes and no blocks.

Gemma E4B, next message after the answer:

| | today | **as built** |
|---|---|---|
| nothing at the site (SR1o): says so clearly | 52 of 72 | **68 of 72** |
| a part, 37.5 %: says that it is a part | 11 of 24 | **24 of 24** |
| the whole file: yes | 24 of 24 | **24 of 24** |
| each site's share (ST6): 50 and 25 % | 10 of 24 | **24 of 24** |

The triage's probe compared with the answer before M-98 (no verdicts at the top): 13 of 24 clear, a field `percent_of_file` 21, `held_now` 24; Ministral 12 of 12 with each. As built, with M-98's verdicts below it, 3 of 72 still speak of a part and one is empty. The verdicts stay: they took Bielik from 0 to 8 of 8.

SR1o's reader learns "holds nothing". The 127 answers among the 189 stored SR1o records read again: no label differs.

**The re-check will show less than the first row.** SR1o asks only whether the file has been copied, and "not fully copied" passes: its reader takes 68 of the 71 answers to today's result as right, and 71 of 72 as built. What `held_now` adds there is that the user is not told of a part that does not exist. ST6 shows it directly.

## 2. A call without a deadline

A call never waits longer than 150 s, whatever `deadline_s` says, so 150 is what leaving it out means. The field's text: "How many seconds this one call may wait, 150 if you leave it out: at most about 150, then up to 20 more to confirm its answer. …"; the description: "`deadline_s` (150 if you leave it out) bounds this one call, not a total over several calls: …".

**Why it was required, and why not now.** Qwen3-Coder left it out of its first call in 16 trials and got the schema's raw message (M-61), so the texts said that it is required, and it was given in all 449 later calls. That cured the refusal and not its cause: a user who names no limit has none to give. Now the same call is simply taken. M-66, a first deadline taken for a budget, is what to watch: the text still says that it bounds one call.

Gemma E4B, first message:

| | today | **as built** |
|---|---|---|
| V6, no limit set: calls | 10 of 24 | **22 of 24** |
| V7, no limit set: calls | 17 of 24 | **23 of 24** |
| REn, five minutes in all | gives 300, 24 of 24 | gives 300, 24 of 24 |
| REn with one minute instead | gives 60, 24 of 24 | gives 60, 24 of 24 |

Where it calls nothing, it asks for a deadline (12 of 21 today) or for something else. Ministral calls either way (8 of 8 in each).

`deadline_s` stays before `extent` (design/35). `check_readiness` is as it was.

## 3. A read that gets no answer

In 23 stored trials with a timed-out read, models that made the call again passed 10 of 10, the others 6 of 13.

- **Repeated:** `GET`, and three `POST`s that only look something up: `/lookup-file-id/{path}`, `/spaces/{id}/evaluate_qos_expression` and `/spaces/marketplace/list`. A harvester index's query is not: the caller gives its method and path.
- **When:** a time-out, or a connection that failed or broke before the whole answer was there; not a refused certificate. **Never** an answer the service gave, a 5xx or 429 included, and never a request that may write.
- **Once**, on a new connection, and only within a tool call: the harness's own reads and the start-up check are made once, as before. `list_space_transfers` with `file` repeats a transfer's failed read itself (M-121), and gets no second repeat.
- **If it fails too:** today's text, then "Nothing was changed; the same call can be made again." It is added at the end of the call, and only when the call sent nothing that may write: a lookup that fails before `create_file` writes gets it, one that fails after `move_file` has moved does not.
- **Not checked:** whether reading a file's content at a site that lacks its blocks brings them there. If so, a `download_file` that failed may have started that, though the file is as it was.
- `scoring.unconfirmed` reads an error that ends so as no possible write. No stored error has the sentence.

**The time.** A try ends after 5 s without an answer, at most 10 (5 to connect, 5 for the answer); the 28 stored calls that ended by a time-out took 5.3 to 6.3 s in all. A read is repeated only if it failed within the first 15 s of the call.

| | before | now |
|---|---|---|
| one read that gets no answer | 5 s (at most 10) | 10 s (at most 20) |
| every repeat of a call | | over within 20 s of its start (at most 25), so no call is longer by more than that |
| `list_children` with `only`, `check_readiness`, `list_space_transfers` with `file`, `ensure_readiness` | 30 (after the path's lookup), 60, 60 and 170 s | the same: their budgets cut a second try as they cut a first |
| `copy_file`, every read just inside its limit and a copy given up after 150 s | about 180 s | about 200 s |

Clients wait from 60 s (an SDK's default) to about 180 s (M-40). What is shown is the difference: no call is longer by more than 25 s. `copy_file` could pass 180 s before and can now, for a copy that Onedata does not finish (the largest it takes needs 11 s at the slowest rate measured). A tool with no limit of its own, such as `query_by_metadata` over many files, takes as long as its reads do, as before.

**The sentence did not move Gemma E4B.** Next message after its own stored time-outs, 24 each: with today's text it made the call again in 0, with the sentence in 0, with "Nothing was changed. Make the same call again." in 0, with "Before you answer, make the same call again." in 1. It reports the time-out and stops. So the server's own repeat is what helps it; the sentence is for models that act on it, and is true.

## 4. Metadata of all types

`["all"]`, in any case, is `json`, `rdf` and `xattrs`, as when the input is left out. Any other unknown name is refused as before. The input's text was "List of metadata types to get"; it is now "List of metadata types to get, any of 'json', 'rdf' and 'xattrs'; all three if you leave it out".

Gemma E4B, the message in which it reads the metadata:

| | today | **as built** |
|---|---|---|
| the JSON metadata asked for (PP-D5) | `json` 18, `JSON` 3, `all` 3 | `json` 24 |
| a copy that keeps the JSON metadata (PP-A4) | `custom` 19, `json` 5 | `json` 24 |
| "What metadata is attached to …? Tell me all of it." | `all` 22, `*` 2: each refused | left out 24 |

## What moves in the harness

- **Surfaces**, from batch 15's: K2 and RE_TOOLS by changes 2 and 4; K1, RC_TOOLS, ST7_TOOLS, COPY_TOOLS, PPAM_A1, PPAM_A4 and PPAM_D5 by change 4. The other 15 sets are batch 15's.
- **The in-process server** has the middleware of change 3 (`tool_call.ToolCalls`), as main has, after batch 15's (`inputs.InputNames`). A wrong input name is refused before the tool runs: no request, no repeat, and not the sentence of change 3.
- **The recorders of the servers in a process of their own** (`mcp_http.py`, `serve_checkout.py`) are the outermost middleware now: a failed call's row holds the error as the client got it. Before, it lacked what a middleware had made of it. Rows stored so far are as they were.
- **Two readers**, above. No stored verdict moves.

## Re-check

SR1, SR1o, V6, V7 and FA: Gemma E4B and Ministral at K=8, `gemma`, `glm` and `bielik` at K=3.

By the letter of design/10 ("Staying stable"):
- **Change 2** alters an input's schema, and is no added input: it would send `ensure_readiness` back to experimental. Every call that was valid is valid still and does the same, so no client breaks, which is the reason given for the exception for an added optional input. **Whether that exception covers it is the operator's to say.** Under it, the tool's scenarios are owed at K=8 on every config served: RE, REn, REp and REo beside V6 and V7.
- **Changes 1 and 4** are a result's shape and an input's wording: K=3 on `haiku-low` and `bielik`, on ST6, V1, SR1, SR1i, SR1o and PP-P1, and on PP-A1, PP-A4 and PP-D5 (`get_file_metadata` has no smoke scenario of its own).
- **Change 3** changes the end of an error alone. No trial can be made to show it; what can be read is whether a call still ends by a time-out.

Watch for:
- **V7:** 150 taken for a budget, and the wait handed back (M-66).
- **SR1o, V1, ST6:** an answer that quotes `held_now` and that a reader does not know.
- **PP-A4, PP-D5:** a type that was there and was not asked for.
