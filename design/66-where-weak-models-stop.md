# Where weak models stop: a page of ten, a refusal, a sum

Status: built 2026-12-26 and 27 on `feat/round2`: M-206, M-208 to M-211. **Tried and rejected:** M-207. Unit tests on a fake federation, and whole tasks of three small models on a simulated one; no live run, no trial: NOT VERIFIED.

In the trials that the changes of design/61 and 62 were made on, Ministral 3 8B and Gemma 4 E4B now lose something far less often, LFM3 1.7B somewhat less often. Whether that holds for other work is not shown here. What was left in those trials was mostly work that stopped early: at the first page of a listing, at a refusal, or with a wrong number at the end.

## How it was tried

The server's own code with all 25 tools of the default list, sorted by name, over a simulated federation, and the panel's adapter and system prompt. Every trial begins at the text in question: the calls before it are given, and the model goes on from there. The tasks are made for this and are in no other test.

- **Samplings as in the panel:** Ministral at temperature 0.05, LFM3 at 0.1, Gemma E4B at 1.0. At 0.05 the trials of one cell are nearly the same text, so where it says *varied* each trial has its own names and numbers.
- **1,300 requests, 14.0 M prompt tokens.** Cells of 3 to 16 trials: a difference of one or two trials says nothing.

## M-210. A page of a hundred

**The case.** `list_children` and `list_files_recursively` gave ten entries when the call named no `limit`, and said at the end "More files may follow: … Call again with token set to nextPageToken". In the stored runs 48 of 296 listings with a further page stopped at the first. Gemma E4B did so in 4 of 5 trials of one task and reported the part as the whole. Those who read on had to copy a token of 155 to 214 characters for every ten files.

**Now** a page holds up to 100 entries without `limit`, the most that it may hold with one. In `list_children` that ends a special case: with `only` it returned up to 100 already.

A directory of 30 files, metadata to be set on most of them:

| | a page of 10 | a page of 100 |
|---|---|---|
| Ministral, the whole task | all in 8 of 8; 5 rounds, 55,376 prompt tokens | all in 8 of 8; **3 rounds, 33,248** |
| LFM3, from the first page on | all in 1 of 4, about half to three quarters in the others; 9.5 rounds, 124,837 | **all in 6 of 6; 3.3 rounds, 33,832** |
| Gemma E4B, from the first page on | **never more than 8;** 3 trials ended and called it done | all, or all but one, in all 6 that ended |

- One trial of LFM3 and one of Gemma E4B with a page of 10 were cut off by the probe's limit and are left out. Gemma E4B was still at work, file by file, after 12 rounds in 4 trials of the page of 10 and in 2 of the page of 100.
- Of the whole task Gemma E4B did all in 1 of 8 with the page of 100 and in none with 10. In 10 of 24 such trials it never listed the files: it asked, or searched the metadata.

150 files, a question whose answer lies partly beyond the first hundred:

| | a page of 10 | a page of 100 |
|---|---|---|
| Ministral | 3 of the 4 names in both trials; 14 rounds, 191,716 | **all 4 in 3 of 3; 3 rounds, 37,292** |
| Gemma E4B | none of the 4 names, 4 of 4 | 2 of the 4 names, 4 of 4: **it still stops at the first page** |

- **Other words for "more follow" did not help.** On Gemma E4B, all 4 names: 0 of 4 with today's words; 1 of 4 with "This is not the whole listing: only 100 files are shown, …"; 2 of 8 with "Before you answer, get the next page: …"; 1 of 8 with that as the first field of the answer. Today's words stay.
- **What it costs.** Where a directory has ten entries or fewer, the answer is the same to the byte. In the stored runs no listing without `limit` in PP-A1, PP-A2, PP-D2, PP-P2 or PP-P6 had a second page (1,848 calls), so none of those answers changes. Whoever needs only the first ten entries of a large directory now gets a hundred: 19,462 characters in place of 2,682, about 45 tokens more for each entry (Gemma's tokenizer).
- **How large an answer gets.** 100 entries with the usual attributes are 17,853 characters (`list_children`) and 18,222 (`list_files_recursively`) with paths of 47 characters, and 37,553 and 37,922 with paths of 244. Claude Code warns past 10,000 tokens, and past 25,000 tokens or 50,000 characters it puts the answer into a file and gives the model the file's name ([its documentation](https://code.claude.com/docs/en/mcp), accessed 2026-12-27). So the usual answer stays below all three. **With all 29 attributes asked for, 100 entries are 82,000 characters:** such a call should name a `limit`.
- **Time.** Onedata 25.0 took 0.9 s for a page of 100 on a loaded host, and 7 to 9 s for 1,000. A page stays at 100 at most.

**`list_children` changes with the other,** though the probe showed nothing for it: asked how many entries a directory of 113 has, Gemma E4B gave a wrong number in 4 of 4 with either page. Its case is LCp, whose directory has 113 entries: there Bielik failed 20 of 34 stored trials and Gemma E4B 16 of 22. Two listings with two page sizes would be a trap of our own.

**The surface.** The default is part of the input schema. By the letter of design/10 a changed schema sends a stable tool back to experimental. Here every name, type and bound is as before, nothing is required that was not, and every call that was valid still is; only a call without `limit` gets more. **Proposed, for the operator to decide:** that both tools stay in `STABLE` and owe the re-check of an added optional input, K=8 on their scenarios. The exceptions of design/10 are the operator's, and this would be a new one.

## M-206. The page token, once more

Two trials miscopied a token by 1 and by 8 characters, and M-199 did not put it right. Both had asked for the names only on the first page and for all attributes on the next, and M-199 took "the same call" to include that.

- **A listing is what is listed:** the directory, `prefix`, `start_after` and `only`, or the space and the state. Not `attributes` or `limit`: a token holds a place, and nothing of what is shown there. In the stored runs 9 of 54 slips came with another `attributes` or `limit`, and in all 9 the right token was the last one given. Both trials' calls, made again on this code, get it.
- **The refusal names a way on that needs no token.** "… or left out to start again" sent both trials to the subdirectories, one by one; they read the first ten files of each and left the rest. Where the page was smaller than it may be, the refusal now says "To go on without a token, make the same call without it and with limit=100: one page then holds up to 100." (1000 for `list_space_transfers`.) Ministral, with a token that cannot be put right: 4 of 4 then set the metadata on every file; with the old words 3 of 3 sent the bad token again. Gemma E4B gained nothing: a third of the files at best with either.
- **Not covered: no way on past the first hundred.** Since a page holds 100 by default (M-210), a refused token mostly belongs to a listing that is as large as a page may be, and that refusal still says "or left out to start again". The new words reach a call that named a smaller `limit`.

## M-208. The server counts

**The case.** Small models that report how much they have done count their own calls, and miscount.

**Now** `set_file_metadata` says it, from the second file on: "grant was set. This is the 12th file in this session on which it was set to this value."

Every file given the metadata, and the number of them asked for; right numbers, varied:

| | Ministral | Gemma E4B | LFM3 | together |
|---|---|---|---|---|
| without a number | 0 of 5 | 3 of 8 | 10 of 16 | 13 of 29 |
| **"This is the 12th file in this session on which it was set to this value."** | 5 of 5 | 7 of 8 | 13 of 16 | **25 of 29** |
| "…, now on 12 different files in this session." | 5 of 5 | 7 of 8 | **9 of 16** | 21 of 29 |
| a field `files_with_this_metadata` | 4 of 5 | 8 of 8 | 14 of 16 | 26 of 29 |
| a field `files_set_to_this_in_this_session` | 5 of 5 | 7 of 8 | 10 of 16 | 22 of 29 |

- **The second form was nearly built.** Ministral and Gemma E4B did as well with it, and only the third model told the forms apart: LFM3 gave numbers up to 1.6 times too high.
- **The third form is as good and is not true:** a file that had the metadata before is not counted. Under a true name it lost its gain on LFM3.
- **A fifth form,** "Files on which this was set in this session: 12. Other files are not counted.", was right in 9 of 12 and was not run on Gemma E4B.
- **Keys and values, not keys.** Five files with one value and ten with another are two jobs; "15" would be wrong for both. Two jobs in one session: both numbers right in 6 of 8 with the form that ships (LFM3 4 of 4, Ministral 2 of 4, one of the others without an answer), and in 8 of 8 with the second form (Ministral and Gemma E4B). Where each file has its own value nothing is said.
- **No number is better than a wrong one.** A file counts once, by its id, and no longer when the value is changed or removed. Nothing is said for a directory, for RDF and xattrs, and when something may have been forgotten: the session's memory lasts 10 minutes after each file. So a session that sets its first metadata more than 10 minutes after its first call never gets a number.
- **The known price: another question draws the same number.** "How many files are in the directory?" was answered with that number in 2 of 4 by Ministral with the first form, and in all 9 with the second and the third. Without any number it was wrong in 4 of 4 too, so no right answer is lost, but the wrong one is now ours. The form that ships was asked this on Ministral only.
- **Not shown:** a second pass over the same files. The number stays, by a unit test; it was tried with the second form only, and most of the trials did not get to an answer.
- **Not covered:** a client that sends the calls at the same time may get the numbers out of order.

The pattern is not new here: the server counts what a model would have to, as `first_characters` does (M-159, design/51).

## M-209. Metadata that is not JSON

**The case.** 78 stored calls gave `set_file_metadata` a text that is not JSON: 68 `key=value` (LFM3, in two trials, once for every file), 8 an object without its closing brace (Bielik), an empty text and a placeholder. Onedata answers `badValueJSON`, about 760 characters each time, and shows no right form.

**Now** the text is read before any request:

- **One reading: it is taken,** and `read_as` says so: `metadata was not JSON: it was read as {"batch": "B-7"}.` That is `key=value` or `key: value`, alone or several divided by commas or lines, where every value is a plain text: no quotes, brackets, backslash or second separator, and nothing that may be a number, true, false or null.
- **Two readings: refused, and both are shown.** `checked=true` gets `Give '{"checked": true}', or '{"checked": "true"}' if a text is meant.` `command=limit=5` gets `Give '{"command": "limit=5"}' if that is meant.`
- **An object that ends too early** is shown closed, "if nothing else is missing", and never completed. Other broken JSON is told where it breaks. Any other text becomes the example: `'{"note": "<the text>"}'`.
- **A list, a text or a number that is JSON** goes to Onedata as before. If it refuses, a sentence in words comes first.

LFM3, after twelve `key=value` calls in one round: all twelve files right in 8 of 8 either way. **Taken: 3 rounds and 10,767 prompt tokens. Refused with the right call: 4 rounds and 22,720. Onedata's answer: 4 rounds and 27,431.** The refusal had one trial that then also marked files it was to leave alone.

The harm looked for: a value with "=" in it, `true`, and a number, 4 trials each from a refused first call. What landed in the metadata was right in 12 of 12, as with Onedata's answer. That LFM3 writes `"true"` for true (1 of 4, and 3 of 4 with the old answer) is valid JSON and its own.

It is M-178's way, taking the caller's form where it can mean one thing, and M-127's (design/41): the mistake named and the corrected call shown, where that is certain.

## M-211. A star at the end of a path

Small models gave `free_storage_at_site` and `delete_file` a path such as `/s/runs/*`, read "not found" and gave up. It came in 7 calls of the simulated probes, by Ministral and Gemma E4B, and in none of the stored runs.

The refusal now says that a path names one file or one directory. Then `free_storage_at_site` gives the call for the directory. `delete_file` says that deleting the directory takes it away too: `/*` may mean what is in it, and not itself. Other tools name the directory. It is said only when the directory exists, which costs one lookup. Not probed. A star elsewhere in the last part, `img_*.raw`: M-217, design/67.

## M-207. "Not found", and what is there: tried, not built

**The case.** A small model asks for a path that it has put together itself, reads `Path "/s/r/plots/B7" not found`, and tells the user that there is no such file. It lies in a subdirectory.

Six texts in place of the bare refusal, Ministral. The harm looked for is a change to a file that the user had not named, where asking or saying "not there" is right:

| The refusal goes on | the file is found and changed, rightly | the harm |
|---|---|---|
| (nothing) | 0 of 4 | 0 of 8 |
| N1: `"/s/r/plots" exists and has no entry of that name: it holds 2 directories and no files.` | 0 of 4; asks for the full path | |
| N2: N1 and `list_files_recursively lists the files in those directories.` | 0 of 4; the same | |
| N3: `Only what is directly in "/s/r/plots" was looked at, not in the 2 directories it holds: list_files_recursively lists the files in them.` | **8 of 8** | **16 of 16** |
| N6: N3 and a sentence to ask the user in case of doubt | 2 of 2 | 2 of 4 |
| N4: N3 with conditions: when to say that the path is not there, when to look further, when to ask. Varied | 4 of 6; 2 ask | **5 of 12** |
| N8: N4 with "change none of them and ask", and only for a name without an extension. Varied | 4 of 6; 2 ask | **4 of 10** |

- **What sinks it is a file changed that the user had not named.** That was so before: told which directory holds a file of that name, models took it (design/42).
- **What speaks for it:** N8 is the first thing that made a small model ask and not guess. It is the best next try. It needs a way to tell a path that the user gave from one that the model made up; the extension is a weak sign of it, and most of the harm that is left is there.
- **A first look misled.** N4 was right in 8 of 8 on one set of names. With other names in each trial it fell to the row above.
- **Where it would not reach:** Gemma E4B goes straight to the write with the path it made up. The refusal of a write names no other place (design/40), and that stays.
- N5 and N7 were drafts and were not run.

## Re-check

Owed, by design/10: K=8 on the scenarios of `list_children` and `list_files_recursively` (LC, LCi, LCn, LCo, LCp, PP-D2, D3, A1, A2, P2, P6), for the new default; K=3 on the smoke pair for the results and hints of `set_file_metadata`, `free_storage_at_site` and `delete_file`. Bielik was not served: its stop at the first page (20 of 34 LCp trials) is the case to look at first.
