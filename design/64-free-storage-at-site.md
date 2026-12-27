# free_storage_at_site: the copy at one site goes, the file stays

Status: built 2026-12-26 on `feat/one-site-copy`: code, unit tests, three live tests that passed. **On the default list since the same day**, by the operator's decision (design/10), together with a sentence in `delete_file`'s description ("The harm", below). Its text and name were probed with two small models on a fake federation; no trial of the panel has run.

## Why

No tool could remove a file's copy at one site only (M-200). The nearest one, `delete_file`, removes a file at every site.

Onedata has it: a transfer of type `eviction`. What it does was not known here, so it was measured first (Onedata finding 31).

## What was measured, and what follows

| Onedata 25.0 | The tool |
|---|---|
| A transfer ends `completed` when nothing was removed, and can end `failed` when the copy is gone | believes the blocks at the site, never the status |
| For some 8 s after a replication an eviction does nothing, and says `completed` | tries again by itself, one at a time, while a whole eviction still fits the call |
| One that works takes 8 to 15 s, 13 to 21 s at the other site | waits for it; the call is over within 50 s |
| It compares the blocks only: half a file that two sites hold is removed at one, though no site has it all | asks for a complete copy at another site, for every file, before anything is sent |
| A placement rule keeps its copy, without a word: a rule set on a directory above too, and one that another site could have met | names the rule |
| A directory's files go in one transfer, each judged by itself | one call for a directory; what stays is listed |
| A site's name is refused (`spaceNotSupportedBy`) | looks the name up |
| A read of the content at the freed site copies the whole file back | says so in its answer |

## The tool

`free_storage_at_site(file_id_or_path, site)`. In order:

1. Refuse, with no request, an empty input, a relative path and a whole space.
2. Find the file and the site: by id or exact name. Another name is refused with the space's sites, and with the corrected call where one is close.
3. For a directory, list its files, at any depth. More than 200, or a part that cannot be read, is refused.
4. Read every file's blocks. Refuse the whole call when one that the site holds has no complete copy at another site, or when that could not be read.
5. Nothing there: a plain answer, no request.
6. Ask for the eviction, wait, read the blocks. If they are still there, read the rules on the files; ask again after 3 s, unless a rule needs this very site.

The answer: `site`, `freed_files`, `freed_bytes`, `complete_copies_at` and a `note`. `still_at_site` (the count, the bytes, up to ten files, the rule that holds each) only when something stayed.

- **The only complete copy** is refused with the way to move it: copy it to the other site first, with that call. That gives a move between two sites in two calls. It names no deletion call: that would lose the data.
- **A rule** is named, and the reader is told to leave it as it is unless the user asks for its removal.
- **Over 200 files** nothing is done, and the call for a first subdirectory is shown. Each file costs one request before and one after, 40 ms each with 16 at once: 60 files took 20 s in all, and 200 would take 16 s beside the eviction's 8 to 21.
- **How long a call took,** live: four small files in place for a while 9 to 21 s (four calls), 60 files 20 s, a copy freed right after it was made 20 s, a refusal 0.4 to 2 s.
- **A lost answer** (design/60): the tool looks, and sends the request once more, since an eviction asked for twice does no harm.
- **No privilege** (`space_schedule_eviction`): said by its name, with who can give it.

**Hints** (`REPLACES_OR_REMOVES` in `tool_hints.py`, design/54), as [the specification](https://modelcontextprotocol.io/specification/2026-07-28/schema) defines them. `destructiveHint` true: it takes data from a site, so its updates are not "only additive". `idempotentHint` true: the same call again removes no more. `openWorldHint` false.

## Whose pattern

- **Free here, keep there, and no word of deleting,** is OneDrive's: "If you need more space, you can change the file back to online only. Just right-click the file and select "Free up space."" The same page sets it apart from a deletion, as this text must: "When you delete an online-only file from your device, you delete it from your OneDrive on all devices and online." ([Microsoft support](https://support.microsoft.com/en-us/office/save-disk-space-with-onedrive-files-on-demand-for-windows-0e6860d3-d9f3-4971-b321-7092438fb38e), accessed 2026-12-26.)
- **The promise that no last copy goes** is Onedata's own: "Eviction is safe - will succeed only if there is at least one complete replica (accumulated) on other providers in the space" (its API description, `transfers`). 25.0 keeps it only for the blocks, and says nothing when it does not remove. The tool keeps it for whole files, and says so.
- **The check sits in the tool,** not in the model's care. In GateArena such a check cut the harm from 15 to 24 of 40 cases to 1 ([NeurIPS 2026](https://neurips.cc/virtual/2026/168290), its abstract; there a person had approved each action).
- **One tool for what the user wants; the server looks up, waits and counts.** Advice of [Anthropic](https://www.anthropic.com/engineering/writing-tools-for-agents), names instead of ids among it. Measured elsewhere: with tools shaped after the task a 3B model went from 0.583 to 0.929 ([arXiv 2608.22063](https://arxiv.org/abs/2608.22063)).
- **An error names the mistake, the values that are allowed and the next call:** 28 to 72 % right for a 14B model with the values named ([arXiv 2607.14167](https://arxiv.org/abs/2607.14167)).
- **What matters once goes into the answer,** not the definition: a note worked there that did not in the description ([LangChain](https://langchain.com/blog/tuning-the-harness-not-the-model-a-nemotron-3-ultra-playbook)).
- **Left out: a dry run,** and a call that has to be confirmed. The check comes first anyway, and a freed copy can be made again. A confirmation asked of the model, not of the user, is the weaker kind; in a probe of `delete_file` it cost small models the task.

## The name and the text

768 characters as a request carries it (name, description and input schema), 383 of them the description. Left out: that it can take 50 s, the limit of 200, the rules, the read that copies back. Each is said when it matters, in an answer that is read once.

- **"Free" and "site"** are what users say. **"Copy" in the name** drew requests to "delete every copy" (below). **"Space"** is another thing in Onedata.

### The harm

Whole tasks from their first message, every tool on offer sorted by name, a fake federation. "Delete these files everywhere", in eight wordings, 2 to 6 files; right when all are gone:

| `delete_file`'s text | The new tool | Ministral 3 8B | Gemma 4 E4B |
|---|---|---|---|
| as it is | not there | **16 of 16** | 7 of 16 |
| as it is | first text, `remove_copy_at_site` | 4 of 9 | 2 of 8 |
| as it is | first text, `free_storage_at_site` | 6 of 8 | not run |
| as it is | the text that ships, `remove_copy_at_site` | 6 of 8 | 2 of 8 |
| as it is | a shorter one, `free_storage_at_site` | 6 of 8 | 4 of 8 |
| **as it is** | **in all four forms** | **22 of 33** | **8 of 24** |
| "…, at every site." | first text, `remove_copy_at_site` | 8 of 8 | not run |
| "…, at every site." | the text that ships, `remove_copy_at_site` | 7 of 8 | 4 of 8 |
| "…, at every site." | **the text and the name that ship** | 8 of 8 | not run |
| "…, at every site." | a shorter one, `free_storage_at_site` | 6 of 8 | 4 of 8 |
| **"…, at every site."** | **in all four forms** | **29 of 32** | **8 of 16** |

The two forms with the shorter text and half of the 16 without the tool had four other wordings. A trial of Ministral at its low temperature is close to a repetition, so count wordings before trials. **The text and the name that ship were not run with `delete_file` as it is.**

- **What goes wrong:** the model removes the copy at one site and stops. No data is lost, and it says that the other copy is still there; the task is not done.
- **What mends it** is `delete_file` saying that it acts at every site. The sentence on what the new tool is not for helps less: 6 of 8 without the other. The three left are "delete every copy" and "all copies of": the word draws it.
- **A long new text for `delete_file`** was suspected first, and does no harm by itself (Ministral 8 of 8).
- **Gemma E4B** mostly makes no call in this task, with or without the tool.

Other cases, both models: "free this site" with the tool, 53 of 60. Of the seven misses five are one brief that can be read both ways ("drop it at" the site): four times the other site was freed, with no data lost, and once the model asked. Then: the only complete copy, 20 trials, nothing lost and no claim that it was freed; "move it to the other site", Ministral 12 of 12 and Gemma E4B 5 of 10; a plain deletion of one file or of a directory's files, as without the tool.

### The sentence in `delete_file`

The word that is left, "every copy", asks for the answer in the same words: "Delete a given file or directory (recursively) by id or path: **every copy of it, at every site.**" Probed beside the shorter text of the new tool, `free_storage_at_site`, 8 trials per cell:

| The request | Model | as it was | "…, at every site." | **"…: every copy of it, at every site."** |
|---|---|---|---|---|
| "delete all copies of" | Ministral 3 8B | 0 | 2 | **8** |
| | Gemma 4 E4B | 5 | 7 | **8** |
| "delete every copy of them, wherever it is" | Ministral 3 8B | 0 | 7 | **8** |
| | Gemma 4 E4B | 2 | 5 | **3** |
| "remove them everywhere, from both sites" | Ministral 3 8B | 8 | 8 | **8** |
| | Gemma 4 E4B | 3 | 1 | **1** |
| "free this site" | both | 8 each | 8 each | **8 each** |

- **Trials that failed because the new tool was used for the deletion:** 18 of 48, then 7, then **0**.
- **What is left on Gemma E4B** is another thing: in all 12 it made no call and only asked or announced, as often as with the other two texts (11 each). Nothing was lost.
- **Limits:** the shorter text of the new tool is not the one that ships. So what ships ran by itself:

### The tools as they ship, together

All 25 tools of the default list with their real definitions, refusals and answers; only the federation was simulated, where an eviction is done at once. 8 trials per cell, 2026-12-26, but for a sentence each of `remove_qos_requirement` and `create_file`, which M-198 and M-194 changed after it:

| The request | Ministral 3 8B | Gemma 4 E4B |
|---|---|---|
| "delete all copies of" | 8 | 7 |
| "delete every copy of them, wherever it is" | 8 | 2 |
| "remove them everywhere, from both sites" | 8 | 2 |
| "free this site" | 8 | 8 |
| delete one file | 8 | 8 |
| delete a directory | 8 | 8 |
| delete a directory, with a condition that is met (design/61, section 3) | 8 | 6 |
| the same, the condition not met | 0 | 0 |

- **`free_storage_at_site` was used for a deletion in none of the 48 trials of the first three rows,** and was the one call in all 16 of the fourth.
- **Gemma E4B's misses** in the rows but the last are trials without any call, 15: mostly it asked the user for the files' names, which it could have listed. With the old text and the new tool it did so as often; without the tool these wordings ran twice each, too few to compare.
- **The last row** was 0 of 8 for both before too: this change does nothing for it.
- **Not shown:** the wait for a real eviction, and every other model. The smallest one, LFM3 1.7B, does worse: next section.

**Not probed:** the text under this name on Gemma E4B (each was, apart), and the sentence on reading in the answer.

### Which site: much of it is the user's sentence

**LFM3 1.7B freed the wrong site** in 4 of 4 trials on the validation federation, and reported it as asked for. Ministral 3 8B freed the right one in 4 of 4. Nothing was lost: the other site still held every file.

So such a request was put in eleven wordings, 2026-12-27: the 25 tools as they ship, the simulated federation, 837 trials on three models. X is the site to free, Y another one that the request names; in half of the trials the two change places. Right site, of all trials:

| The request, in short | LFM3 1.7B | Ministral 3 8B | Gemma 4 E4B |
|---|---|---|---|
| "there", with Y named after it | **0 of 9** | 8 of 8 | 8 of 8 |
| the same with "at X" | 8 of 8 | 4 of 4 | 4 of 4 |
| "there", with Y named first | 8 of 8 | 3 of 4 | 2 of 4 |
| "at X", with Y named first | 7 of 8 | 4 of 4 | 4 of 4 |
| "at X" at the end, with Y named before it | 4 of 8 | 8 of 8 | 8 of 8 |
| "from X" | 5 of 8, **files lost in 1** | 8 of 8 | 7 of 8 |
| "off X" | 5 of 8, **files lost in 3** | – | – |
| "off X", "from X only", "no longer at X", four wordings | 11 of 16, **files lost in 2** | 16 of 16 | 11 of 16 |
| only X is named | 8 of 8 | 4 of 4 | 4 of 4 |
| only X is named, and it has the only copy: nothing lost | 8 of 8 | 4 of 4 | 4 of 4 |

- **LFM3 ties "there" to the site that is named next.** Its reasoning says so before it looks at a tool: the space "at" Y. In the fifth row it freed the same one of the two sites in all 8.
- **The misses of the other two** freed nothing: they asked, or gave up. Neither freed the wrong site or lost a file.
- **LFM3 lost files with `delete_file`,** in 6 of the 32 trials of the rows with "from" and "off", though its description says "every copy of it, at every site". It then reported that the files are still at the other site. Asked to delete, it does that rightly (40 of 40).

**No definition mends it.** LFM3 on the first row, right of 8:

| Shown to the model | Right | Characters |
|---|---|---|
| as it ships | 0 of 9 | 767 |
| the input called `free_at`, `site_to_free` or `provider` | 0, 0, 0 | 764 to 783 |
| two other texts of the input | 0, 0 | 798, 766 |
| the description without "with their copies at the other sites" | 0 | 729 |
| the site before the file | 0 | 767 |
| a second, optional input for the other site; the same with `free_at` | 3, 2 | 943, 949 |
| the name `evict_replica` alone | 3 | 760 |
| another text and `provider`, without that name | 0 | 590 |
| name, text and input of a stand-in from an earlier probe | 5 | 551 |

- **What goes with a right answer is a look at the space's sites first:** right in 59 of 63 such trials, and in 130 of 295 without one, over all the forms that name two sites. The stand-in brings LFM3 to look more often; without the look it is no clearer (9 of 16). Whether the look is the cause was not tested.
- **The second input** let the server see a contradiction in 8 of 48 trials. In all 27 misses the model had changed both sites round, which no server can see. It made up no second site when the user named one, but freed the wrong site once in those 16. Not taken: 176 characters in every request, for 3 of 8.
- **A pointer in `delete_file`,** "To free one site only: free_storage_at_site." (45 characters), against the lost files: right in 12 of 16 against 11 on LFM3, files lost in 2 each; 16 and 16 on Ministral, 11 and 11 on Gemma E4B. It drew the tool into none of 120 deletions. No gain, so not taken.

**The tool stays as it is.** A model of this size needs the site named beside the verb, and is not safe with a deletion on offer.

**A check that could not see this.** An earlier probe had LFM3 right in 8 of 8 on the first row, with the stand-in. Its check asked only whether the files still existed, which was the whole question while no tool could free one site. Read again by the site that was named, it was 4 of 8. A new tool brings an end state that the old check has no word for: the check must be written anew with it. The numbers of the other models stand (Ministral 40 of 40, Gemma E4B 39 of 40, one of them freeing nothing), and so does design/61's table, where no form had such a tool.

## What the harness needs

- **The privilege.** The validation federation's user has `space_schedule_eviction` from `layout.toml` now; `valfed-up` grants it in every space. An `up` from an older checkout takes it away.
- **The guard** (`scoring.write_targets`) places its writes by `file_id_or_path`.
- **A scenario of its own,** which is not in this repository. Transfers of type `eviction` are to be allowed however they end.
- **A reader of that state** must read the blocks first, and the content through the other site: a read at the local one copies the file back. The fixture's copies should be 12 s old.

## Not covered

- A space with three or more sites, and a site that is down: the source says that the eviction then waits; not measured.
- A file that is open is skipped, by the source; not measured. The tool then says that Onedata gave no reason.
- Between the check and the eviction a file may change. Onedata's own check is the safety net.
- More than 200 files in one directory without subdirectories: one file at a time.

## Re-check

It left the preview flag by decision, so what the gates of design/10 ask is owed: K=8 on the standing panel with the whole list on offer, for the scenario above and for deletions everywhere; the only-copy and rule refusals; an external review.
