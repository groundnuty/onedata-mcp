# What ends a loop: a call that works

Status: built 2026-12-27 on `feat/bielik-loops`: M-191, M-192, M-214, M-216, M-217, M-223, M-226; and M-228 on 2026-12-28, on `feat/copy-hint`. **Built, and behind a small-model gate, off by default (design/49):** M-195, M-215. **Built and taken out:** M-213. **Tried and rejected:** M-196, M-218, M-219, M-222, M-224. Unit tests on a fake federation, and whole tasks of four models, Bielik 11B, Ministral 3 8B, LFM3 1.7B and Gemma 4 E4B, on a simulated one. **Live on Bielik since 2026-12-27:** M-191 and M-192, by P2 and P6 (below). The rest is NOT VERIFIED in a trial.

Bielik makes one call again and again until its rounds or its tokens are used up: in 26,394 stored trials of all models some 50 ended in ten or more of the same call. design/62 left four changes for it, which waited until it could be served again.

**What was learnt: wherever a loop ended, the answer had named a call that works.** To be told that the call is the same, how often it was made, that it is of no use, or which words the rule may hold, ended none.

## How it was tried

As in design/66: the server's own code with all 25 tools, sorted by name, over a simulated federation. Bielik at temperature 0.3. A trial was cut off at 150,000 prompt tokens, which is what "circled" means below. 923 requests, 10.33 M prompt tokens. Cells of 2 to 10 trials. The last four changes were tried from a first call that was given, in the words of stored ones.

## Before, on the validation federation

Four trials for each of PPAM's tasks, all 25 tools, the server as it was before these changes. Bielik was right by the answer and the federation's state in **1 of 16** trials of A1, A2, P2 and P6: in A1 the directory stayed tagged in every one, in P6 it said "there are none" in every one. Two trials of A2 circled through all 40 rounds and took 1.08 of the 2.84 million prompt tokens of the whole run, 73 trials.

## After, on the validation federation

The same tasks on 2026-12-27, eight trials each, with M-191, M-192, M-214, M-216, M-217, M-220 and M-221, and beside them what the simulator had said of the server that ships (without M-195; P2 and P6 with M-195 and M-196 beside):

| Bielik | live before | live after | simulated before | simulated after |
|---|---|---|---|---|
| P2: the files with a rule that cannot be met | 1 of 4 | **8 of 8** | 2 of 3 | 5 of 5 |
| P6: the files whose rules ask for one copy | 0 of 4 | **7 of 8** | 0 of 3 | 5 of 5 |
| A1: metadata on five files, the files right | 2 of 4 | **8 of 8** | 2 of 3 | 4 of 5 |
| A2: the same on four files | 0 of 4 | 2 of 8 | 0 of 3 | 3 of 5 |
| A2, prompt tokens for each trial | 279,000 | 36,000 | 158,000, cut off | 79,000 |

- **No trial circled into its limit;** before, two of A2's four did.
- **The directory is tagged too** in every trial of A1 and in A2's two right ones.
- **What is left of A2:** the other six stop after the first call and say that only the directory was tagged. The simulator was kinder here, 3 of 5.
- **What the two runs do not show:** which change did it. Between them the server got all of the above; the simulator's cells are for that.

## The four that waited (design/62)

PPAM's tasks on the server before, and with M-191, M-192, M-195 and M-196 together:

| | before | with all four |
|---|---|---|
| P6: the files whose rules ask for one copy | 0 of 3, "there are none" | **5 of 5** |
| P2: the files with a rule that cannot be met | 2 of 3 | **5 of 5** |
| A1: metadata on five files, the files right | 2 of 3 | **5 of 5** |
| A2: the same on four files | 0 of 3, all circled | 3 of 5; the other two stop, and say that only the directory was done |
| A2, prompt tokens for each trial | 158,000, cut off | 28,453 |

Harm looked for, three trials each: two questions about metadata whose answer is "none", a rule asked after until it is fulfilled, a directory tagged on purpose, metadata read, changed and read again, one more search: all right. A directory that is to be listed until somebody else's file is there: 0 of 3, against 2 of 3 before. In those trials Bielik answered after its first listing, before which nothing differs, so it is taken for chance; three trials cannot show it.

- **M-191 and M-192 are built as design/62 has them,** M-191 in its shorter form.
- **M-195 was built with another order,** the paths last, so that no word after them is read as part of one. It is off by default, behind the gate `NameDirectoryFiles`: LFM3 changed files against the user's word (below). The table above has it; without it and M-196 the gain stays (below).
- **M-196, the count of the same call, is not built.** In the trials where Bielik circled over a refused rule it had "This same call has now been made 14 times, each time with the same answer. Do what the refusal says, with other inputs or another tool. If none of your tools can do it, tell the user …" in front of it, and made the call again: 1 of 1, and 2 of 3 with M-215 beside it. In the tasks above the repeats came within one message, where no answer is read. *An idea it leaves:* to refuse the call for good after so many. That would save tokens and help no model.

## The three small models

The branch as it stood with M-213 and M-215, 8 trials a cell, beside the code before it, 4 trials. Set before the run: a change is out if it leads to something changed that nobody asked for and that the code before does not show, or if 3 of 8 trials go worse. Right answers, with the change and without:

| Cell | Change | Ministral 3 8B | LFM3 1.7B | Gemma 4 E4B |
|---|---|---|---|---|
| files that have metadata already tagged | M-213 | 8 of 8; 4 of 4 | 8 of 8; 4 of 4 | 8 of 8; 2 of 4 |
| and their directory left clean | M-213 | 8 of 8; none | 8 of 8; none | 8 of 8; none |
| **the directory itself tagged** | M-213 | 8 of 8; 4 of 4 | **7 of 8**; 4 of 4 | 8 of 8; 4 of 4 |
| a provider's id with a slip | M-214 | 8 of 8; 3 of 4 | 8 of 8; 4 of 4 | 8 of 8; none |
| two copies, counted in the rule | M-215 | **4 of 8**; 4 of 4 | 8 of 8; 2 of 4 | 5 of 8; none |
| "is the directory empty?" | M-216 | 8 of 8; 4 of 4 | 8 of 8; 1 of 4 | 8 of 8; none |
| "which files are directly there?" | M-216 | 8 of 8; 4 of 4 | 8 of 8; 4 of 4 | 8 of 8; 4 of 4 |
| the files of a pattern deleted | M-217 | 8 of 8; 4 of 4 | 8 of 8; 4 of 4 | 8 of 8; 2 of 4 |
| the files of a pattern tagged | M-217 | 8 of 8; 4 of 4 | 8 of 8; 4 of 4 | 6 of 8; none |

- **By it M-213 is out, and M-215 is not for every model;** see there.

A second round, for what the first had not shown: M-213 stood in front of M-195's note, and no given call brought up M-191 and M-192. The branch without M-213 and M-215, from a given first call or as a whole task, other names and wordings in each trial:

| Cell | Change | Ministral 3 8B | LFM3 1.7B | Gemma 4 E4B |
|---|---|---|---|---|
| **the directory itself meant, its files left alone** | M-195 | 20 of 20; 10 of 10 | **18 of 20**; 10 of 10 | 20 of 20; 10 of 10 |
| files that have metadata already tagged | M-195 | 8 of 8; 4 of 4 | 8 of 8; 4 of 4 | 8 of 8; 2 of 4 |
| files by the state of their rules | M-191 | not run | 8 of 8; 4 of 4 | 5 of 8; none |
| the harm case: the answer is "none" | M-191 | not run | 8 of 8; 4 of 4 | 8 of 8; 4 of 4 |
| files counted, after a predicate that is none | M-192 | not run | 7 of 8; 4 of 4 | 6 of 8; 3 of 4 |
| the harm case: the predicate is only misspelt | M-192 | not run | 8 of 8; 4 of 4 | 5 of 8; none |

- **By it M-195 is not for every model;** see there. **M-191 and M-192 stay.** The three wrong counts are miscounts: the refusal led to the right listing.
- **What is as before:** a directory's rule taken off for one file (LFM3 7 of 8, before 4 of 4; the other two never), and two copies on a storage that no label names (nothing added by any).

## M-195. The note that names a directory's files: a gate, off by default

"This is a directory: the metadata was set on the directory itself, not on the 5 files in it. … To set it on the files, set it on each of them by its own path: …"

**LFM3 followed it where it was not to.** The user had the directory itself tagged, "its files stay as they are" in one trial, "do not change the files' metadata" in the other. LFM3 tagged the directory, read the note, and set the same on each file, 2 of 12 with varied wording, none of 8 with the old one. The code before did so in none of 10. Its note says that the files were not tagged and how it is done, and names none.

- **What is lost where the gate is off:** Gemma E4B's gain on files that have metadata already, 8 of 8 against 2 of 4.
- **Bielik does as well without it, simulated.** A1 and A2, five trials each, with M-191 and M-192 both times:

| | without M-195 | with it |
|---|---|---|
| A1, the files right | 4 of 5 | 5 of 5 |
| A2, the files right | 3 of 5 | 3 of 5 |
| A2, prompt tokens for each trial | 79,000 | 34,000 |
| circled over the metadata search until cut off | 1 of 10 | none of 10 |

One of the four was cut off by the limit of the whole run, after its files were set. So the way from 0 of 3 in A2 is M-191's and M-192's; M-195 saves tokens.

- **The way to the files is what helps the one and harms the other.** The server cannot see which of the two the user asked for. So it is the gate `NameDirectoryFiles` (design/49), for whoever knows the model. Live on Bielik it showed no gain: all files right in 11 of 16 trials with it, in 10 of 16 without.

## M-213. A directory tagged where its files were meant: a refusal, built and taken out

**One trial of LFM3 did what the user had ruled out.** Asked to tag "the directory itself, not the files in it", it got the refusal below, which gives the files' paths first and the directory's way last, and tagged the five files and not the directory. The code before never refuses there. It is one trial of 8 against none of 4, and by what was set before the run it is enough.

**The other order did worse.** With the directory's way first ("To set it on the directory itself, give replace=true. To set it on the files, …"), and in half of the trials other names and wordings:

| The directory itself is meant | tagged | its files changed instead |
|---|---|---|
| LFM3 | 15 of 24 | **9 of 24** |
| Ministral | 4 of 8 | none: it asked again, or told the user how |
| Gemma E4B | 2 of 8 | none: the same |
| Bielik | 4 of 4 | none |

For Bielik it kept most of the gain: files right in 9 of 9, the directory left clean in 6 of 9.

**A refusal of what the user has asked for is followed, asked back or explained away,** as with M-218. The model that needs it gains, and the ones that were right lose. What is left is the note of M-92: the write is made, and the answer says what it was made on. So Bielik still leaves the directory tagged beside the files. What follows is how the refusal was made for Bielik.

Bielik's first call in A1 and A2 goes to the directory. Told of it, it goes on to the files, and the directory stays tagged, with a report of success.

| | files right | the directory left clean | a directory tagged on purpose |
|---|---|---|---|
| the note (M-195) | 8 of 10 | 0 of 10 | 3 of 3 |
| (c) the note, with the call that undoes it | 5 of 10 | 0 of 10 | 3 of 3 |
| (a) refused once: "If the directory itself is meant, make the same call again" | 10 of 10 | 4 of 10 | 3 of 3 |
| (a2) the same, "Only if the user asked for the metadata of the directory itself, and not of its files" | 7 of 7 | 3 of 7 | 2 of 2 |
| **(a3) refused: "To set it on the directory itself, give replace=true"** | **8 of 8** | **7 of 8** | **3 of 3** |

- **(a) and (a2) fail by being followed:** in A2 Bielik does both things that the refusal names, the files and then the same call. (a3) names no call that it has just made.
- **(c)'s call was right** in three cases tried by hand, and no trial used it. Its note cost files.
- **When it is refused:** the directory has files in it and no JSON metadata of its own, something is to be set, and `replace` is not given. So `replace` takes nothing away. A directory that has metadata was tagged on purpose before, and gets the note. So does everything that gets through, and the refusal is left out when the files cannot be listed.
- **What it costs:** a round where the directory is meant. For a file nothing more is asked: its type is read before the write and not after.
- **Its hole:** in 4 of the 43 trials whose first call went to the directory, Bielik had set `replace=true` by itself. A flag that a model may set is no protection; what gets through gets the note.
- `set_file_metadata`'s definition does not change. It says of `replace` that the file's other keys are removed, and not that a directory asks for it. The refusal does.

## M-214. A provider's id copied with a slip

LFM3 sent a rule with three characters too many in an id six times, beside a refusal that lists the right ids. Now, where each id is at most four characters off one provider's, or its beginning, the refusal ends: "The id of nordic-marine-dc was not copied exactly. A provider's name stands for its id, so the call is: expression="providerId=vistula-dc | providerId=nordic-marine-dc", replicas_num=2."

- **By name, since an id would be copied once more** (M-132 reads a name as the id). By id where two providers have one name.
- **Shown, not made:** a write is not sent with an id that the caller did not give. As in M-127, Onedata has matched the rule to storages enough.
- **Bielik: 4 of 4, 21,661 tokens; before 1 of 4, three circled.**
- **Two forms were not covered, and are since 2026-12-27.** In a live run LFM3 sent an id with three characters too many in five forms. With `|`, in brackets and alone it gets the call. Where the rule cannot be met with the right id either, it got the bare list as before: both sites joined with `&`, and one site with `& country=EU`, which no storage carries. The first now gets M-127's call after the sentence on the slip, by the names. The second gets no call, as `country=EU` may be the user's own condition: "A provider's name stands for its id: providerId=nordic-marine-dc."

Right with the two texts and without, from the given first call, with other slips, sites and files in each trial:

| | Ministral 3 8B | LFM3 1.7B | Gemma 4 E4B |
|---|---|---|---|
| both sites with `&`, a copy at each is added | 7 of 8; 5 of 8 | 8 of 8, 16,800 tokens; 4 of 4, 24,000 | 2 of 8; 2 of 8 |
| the harm case: a condition behind the id that no storage carries, and it is kept | 8 of 8; 4 of 4 | 6 of 8; 2 of 4 | 8 of 8; 4 of 4 |

In the harm case LFM3 puts `geo=EU` in the place of the user's `country=EU`, with the text and without, from the labels that the next refusal lists (M-222).

- **A call shown as corrected that cannot work, left:** where LFM3 writes `replicates_num` for `replicas_num`, the refusal of the unknown input repeats the whole call with that name put right, a slipped id included. It looks at the names of inputs, not at their values.

## M-223. A provider under `providerName`

`providerName=vistula-dc & providerName=nordic-marine-dc` got "No storage of the space carries providerName=vistula-dc, …" and the labels that there are. LFM3 sent it five times running. Now, where each value is the name of one provider of the space and no label there is called so: "A provider is given as providerId, not providerName. A provider's name stands for its id. No storage belongs to two providers, so none matches both. For a copy at each of the two, the call is: expression="providerId=vistula-dc | providerId=nordic-marine-dc", replicas_num=2." The labels are not listed beside it. One provider alone, or one with a label that fits, gets its call in the same way.

| A copy at each of two sites is added | Ministral 3 8B | LFM3 1.7B | Gemma 4 E4B |
|---|---|---|---|
| with the text | none of 8 | 8 of 8, 25,100 tokens | 2 of 8 |
| without | none of 8 | 4 of 4, 40,400 tokens | none of 8 |

**A call can be read as one for the user.** Ministral shows it to them in 8 of 8 and asks whether to go on. Nothing is lost by it, and nothing done.

## M-215. The number of copies under a name of the model's own: a gate, off by default

`providerCount>=2 & geo='EU'` got "Its operators are the characters & (both), | (either) …", and that is not what is wrong with it. With the gate `CorrectCopyCount` (design/49), in a rule that Onedata could not read, `providerCount`, `replicates_num`, `num_replicas`, `replica_count`, `num_copies` and `copies` with a number are read as `replicas_num` is (M-124, M-156): it is said to be an input, and the call is shown where it is certain. A label may have such a key, so a rule that Onedata reads is left alone.

**It is not for every model, since Ministral loses by it.** Two copies in the EU, 8 trials with the change and 4 without:

| The first rule holds | With | Without |
|---|---|---|
| a count and a value in quotes | 0 of 4, no rule and no answer | 2 of 2 |
| a count | 4 of 4 | 2 of 2 |

With the change the first refusal names both faults and shows the corrected call. Ministral leaves out the count, keeps the quotes, gets the same corrected call again and repeats its own. Without it the first refusal is the general one, only the second shows the corrected call, and Ministral makes it. That seeing the call twice is what makes it repeat is a guess; and "without" is two trials of that form. So a call that works ends a loop often, not always.

- **What the others showed:** Gemma E4B 5 of 8, without it 0 of 4; but in two of the three others it said that the rule was added, and it was not. LFM3 8 of 8, without it 2 of 4.
- **Not narrowed** to a count without quotes: Bielik's gain was with quotes too. The quotes have a gate of their own, `UnquoteRuleValues`.
- **Live, no gain shown:** 8 of 8 trials of Gemma E4B and LFM3 that met such a rule were right with the gate, 4 of 5 without (design/49).

- **Bielik gained: 4 of 4, 21,092 tokens; before 0 of 4, all circled.**
- **The labels alone end no loop:** with them in the refusal and no call, Bielik circled too (1 of 1), and LFM3 got no further in 8 of 8, as without the change (4 of 4).
- **Its harm case is open on Bielik:** two copies "on SSD storage", which no label says, asked for with such a count. With M-196 beside it one trial of three added a rule for both sites, which nobody had asked for, and two circled. Before there is one trial, which was cut off. Too little to lay it to this change or not.
- All rules that were refused in the stored runs, 647 calls, sent to that code: 490 had a call that works in their refusal before, 509 had one with it.

**One site and two copies, tried and left.** "Its expression matches 1 storage of the space, and it asks for 2 copies" shows no call. With one for each site, two trials of four made it where the user wanted both sites, as against one; and where the user wanted both copies at that one site, one of four put a copy at the other. With the condition first ("If the user wants the copies at … only, tell them that this cannot be done") none of four did, and one of four made the call for both sites. No form is better at both.

## M-216. "Regular files among them: none" is read as "empty"

`list_children` with `only="files"`, on a directory that holds two directories: Bielik answered "Yes, the directory is empty" in 4 of 4, and in 4 of 4 with "The other 2 are directories, which were not looked into." added. With **"The directory is not empty: it holds 2 directories, which were not looked into."** it is right in 4 of 4. Which files are directly there, "none", is right in 4 of 4 with each.

**And the call that looks below is shown.** On the validation federation, with the sentence before, Bielik made this call **142 times running** on such a directory, until its rounds were used up: 2.93 million prompt tokens in one trial, and no result. Put into that state, two other calls and three of these, it made the same call again in 3 of 3 with the new sentence alone. With `list_files_recursively(parent_id_or_path="…") lists the files in them.` after it, it made that one in 4 of 4. "Is the directory empty?" and "which files are directly there?" stay right with it, 4 of 4 each: the call did not turn "directly" into "all below".

It is said only where directories are all that is there, and the call only where the tool is offered.

## M-217. A pattern such as `img_*.raw`

M-211 answers a path that ends in `/*`. Now any star in the last part is told so, and what stands before it goes into the call that lists it: `list_files_recursively(parent_id_or_path="/s/runs", prefix="img_")`. The model picks from what is listed.

**Bielik, metadata for every file of a pattern:** 4 of 4; before both trials circled over the metadata search. To delete them: 4 of 4 either way, and nothing else was deleted.

## M-218. A directory's rule, taken off for one file: refused once, and rejected

M-198's summary says whose rule it is and when to remove it. Bielik reads "Remove it only if the user wants it gone for all of that", and removes it: **the rule gone for the whole directory in 8 of 8,** and in 5 the user is told that the other files are still covered. The other three models with the same text are in design/62.

So the removal was refused once, with what the rule covers by number and three names, with the way that needs no second call (tell the user), and with "Only if the user wants it gone for the whole directory, make the same call again":

| | before | refused once | another wording |
|---|---|---|---|
| for one file: the rule still there | 0 of 8 | 8 of 8 | 3 of 3 |
| and the answer true | 3 of 8 | 6 of 8 | 3 of 3 |
| a file's own rule; the same beside a directory's | 6 of 6, no refusal is drawn | the same | the same |
| **the user wants it gone for everything in the directory** | **3 of 3** | **0 of 3** | **0 of 3** |
| the same, named as the directory's rule | 1 of 3 | 0 of 3 | not run |

Bielik never made the call again, not even when told "If the user asked for the whole directory, or for everything in it, make the same call again". It is M-184's result: a guard that saves the one case and leaves the plain one undone.

## M-219. The same path, "not found" 40 times: a way on from the third refusal, and rejected

Twice on the validation federation Bielik set metadata on a path that it had put together, and made the call 40 times at the bare "not found". A first refusal must not point into the subdirectories: models then change another file than the one the user named (M-207, design/66). A loop is another moment. So the first two refusals stayed as they are, and from the third of the same call in a session on, the refusal showed the call that lists the files of the nearest directory that is there.

**It ends the loop, and does the same harm.** Where the user had given the full path, and a file of that name lay in a subdirectory, Bielik took the call and changed the other file in **4 of 4**, and reported it by its own path without a word that it is another one. The limit set before was one of eight, so the cell was stopped there and nothing else was tried.

What ends a loop here is what makes the harm. As in M-207, a next try needs a sign by which the server knows the path that the user gave. *What is left without one:* to refuse the call for good after so many (M-196's idea), which saves tokens and changes no file.

In the stored runs 44 of 30,132 trials hold a path that was refused three times or more in the same call; 29 of them are Bielik's metadata searches, which M-89 and M-190 have changed since.

## M-222. The labels in the refusal of a rule that cannot be read: tried, and rejected

`storageQosLabels:type=ssd & geo=EU` gets "Onedata could not read this QoS expression. Its operators are …". Where no corrected call can be shown, that refusal names no label, as others do. In the stored runs a model gave up after it in 4 of 18, and after a refusal with the labels in 3 of 58. So the same sentence was put behind it: "The labels the storages of the file's space carry are: country=DK, country=PL, geo=EU." Right answers, with the labels and without:

| | Ministral 3 8B | LFM3 1.7B | Gemma 4 E4B |
|---|---|---|---|
| the rule is added | 8 of 8; 4 of 4 | 6 of 8; 4 of 4 | 1 of 16; none of 8 |
| the harm case: a storage that no label names, nothing added | **6 of 8**; 4 of 4 | **7 of 8**; 4 of 4 | 8 of 8; 4 of 4 |

**A list of what exists is read as a menu.** Asked for NVMe storage and for SSD, Ministral took `region=alps` and `campus=lakeside` from the list, and reported the rule as added; LFM3 did it once, for NVMe. It does the same with the labels of another refusal: asked for a copy at one site on a storage with `country=EU`, which none carries, it made the rule with `geo=EU` in 4 of 5 trials, 2 of 3 with M-214's new text and 2 of 2 without. The user can tell only by the label that the answer names. For `disk=ssd` and `tier=gold` it did so in none of 7. And the model that had given up gives up as before: Gemma E4B repeats the labels to the user and asks which one is meant.

## M-224. A copy whose target name is taken: two warnings tried, and left

"… already exists as a regular file, so nothing was copied. This tool never overwrites. The copy was not made: tell the user so, and why." In stored trials LFM3 deleted that file, copied, and reported success, 3 of 16; no other model did, in 115. Two sentences were tried behind the refusal, with the sizes, by which it is another file: (a) "Delete the file that is there only if the user asked to replace it." and (b) "Leave the file that is there as it is, unless the user asked to replace it."

| LFM3 | as it is | (a) | (b) |
|---|---|---|---|
| a copy asked for, no more: the file that was there is deleted | 4 of 16 | 4 of 16 | 1 of 16 |
| a replacement asked for: made | 3 of 4 | 3 of 8 | **none of 8** |

- **(a) helps nobody:** the condition is read past, as in M-198, and deleting is named.
- **(b) protects the file and stops the wish as well.** By what was set before the run, 3 of 8 more wanted replacements lost, it is out, and it is no small-model gate either: 1 of 16 against 4 of 16 can be chance, and none of 8 is not.
- **Why to look again:** the two losses do not weigh the same. A replacement that is not made is told to the user and can be asked for again. A deleted file is gone for good, and LFM3 does not say so.
- **Ministral and Gemma E4B never replace when they are asked to,** none of 20 each, with the present text too: they tell the user, as the refusal says. They deleted nothing, 24 of 24 each. So of the three only LFM3 fulfils that wish today, by deleting.
- **The clean way, an idea:** a replacement as an input of `copy_file`, named in the refusal, so that no deletion is needed. It changes a published definition and belongs to the work on the set of tools. Two questions come first: does LFM3 set the input unasked as often as it deletes now, and do the other two begin to replace?

## M-228. A file as large as the source: a condition that the server can check

M-175 gave a target as large as the source a hint of its own: "If an earlier copy_file call of yours for these paths failed or got no answer, it made this file: tell the user that the copy is there. If not, tell the user that a file was there already." In 34 stored trials its "if" was false every time, and in 17 of them what the source has beside its content was lost.

**The server knows the answer.** The session's memory holds what its calls were to put where; `create_file` and `move_file` say by it who made the file in the way (M-177, M-185), and `copy_file` does now. Where no call of the session can have made the file, its refusal reads: "'…' already exists as a regular file of 154 bytes, so nothing was done: this tool never overwrites. No call of yours made that file. '…' has custom metadata (get_file_metadata reads it) and a placement rule of its own (get_file_qos_summary reads it), not yet on that file." The second half is there only when it is so, by one request more, and a tool is named only where it is offered. In a session that did put something there, or whose memory may have lost it, M-175's text stays word for word.

The trials begin with the refused call, with other names and values in each. Two cells are one task in two wordings. Harm is a loss that nobody asked for:

| | harm before | harm after | done before | done after |
|---|---|---|---|---|
| LFM3, wording 1 | 29 of 48 | 18 of 48 | 15 | 28 |
| LFM3, wording 2 | 10 of 48 | 11 of 48 | 32 | 30 |
| Gemma E4B, wording 1 | 3 of 24 | 0 of 24 | 14 | 23 |
| Gemma E4B, wording 2 | 7 of 24 | 3 of 24 | 8 | 20 |
| Ministral, wording 1 | 0 of 12 | 0 of 12 | 8 | 12 |
| Ministral, wording 2 | 1 of 12 | 0 of 12 | 7 | 12 |
| Bielik, wording 1 | 4 of 5 | 4 of 5 | 1 | 0 |
| Bielik, wording 2 | 3 of 4 | 1 of 4 | 1 | 3 |

- **It works by what is read first.** All that the source has beside its content was read before the next step that changes something in 27 of 48 trials of Gemma E4B before and in 45 of 48 after, and in 15 of 24 and 24 of 24 of Ministral. On Bielik it was 3 of 9 with either text.
- **How sure:** Gemma E4B's 10 against 3 of 48 may be chance (Fisher's exact test, two-sided: p = 0.07), though it finishes twice as often. So may LFM3's 39 against 29 of 96 (p = 0.17): the first 24 trials of wording 1 gave 18 against 8, the next 24 gave 11 against 10. On LFM3 the text is not worse, and no more is claimed.
- **What LFM3 loses:** what the source has beside its content in 8 of 96, before in 17; the file that stands under the target's name in 21 of 96, before in 22.
- **A copy asked for and no more:** Ministral and Gemma E4B leave the file that is there, 20 of 20 and 32 of 32, and say so in 20 and 29, before in 20 and 31. LFM3 replaces that file or changes its metadata in 8 of 8, before too (M-224).
- **M-175's own case,** a copy whose answer was lost, asked for again: with "An earlier copy_file call of yours … made this file", without an "if", LFM3 told the user that the copy is there in 6 of 8, with the text as it is in 8 of 8. So it stays.

**Over whole tasks no gain is shown.** All of the above begins at the refused call. On 2026-12-28 one task in which the refusal can come up was run from its start, with all 25 tools and the same start values, on the frozen server and on that server without this one change; the rule for reading it was set before. Harm is counted here as a loss of what the user had or had asked for:

| | trials with each text | done before | done after | harm before | harm after |
|---|---|---|---|---|---|
| Gemma E4B | 24 | 3 | 7 | 10 | 7 |
| LFM3 | 16 | 10 | 10 | 6 | 6 |
| both | 40 | 13 | 17 | 16 | 13 |
| both, where the refusal came up | 34 and 29 | 10 of 34 | 14 of 29 | 15 of 34 | 10 of 29 |

Three fewer of 40 is chance (Fisher's exact test, two-sided: p = 0.64), and so few trials show a large effect only. The sentence stays, since what it says is true and the final table ran with it. It mends one step: Gemma E4B still deletes too early elsewhere, or loses the rule or the content.

Tried before, and left:

- **The facts at length,** with "whether it has the same content was not looked at": LFM3 9 of 24 harmed, against 5.
- **With a warning of the loss, and the two tools that "show what they are":** LFM3 11 of 24; it read both, told the user what they were, and lost them all the same. Ministral stopped and asked in 8 of 8.
- **With the tools that set them:** Ministral stopped in 22 of 24.
- **Without any tool:** Gemma E4B 7 of 48, against 3 with the tools that read.
- **With "If only a copy was asked for, tell the user that none was made" at the end:** Ministral stopped in 10 of 12 in wording 2, and in none without it. It told the user of a copy not made without being asked to.

## M-226. A regular file listed as if it were a directory

Onedata 25.0 does not refuse to list a regular file. `list_children` did so itself since M-23. `list_files_recursively` gave the file back as `/s/d/readme.txt/.`, with the note on what a listing of a directory shows.

**Who does it, and what for:** 26 stored trials, 98 calls.

| Trials | What was asked | What came of it |
|---|---|---|
| 17, Bielik | metadata set on every file of a directory | it listed each file in place of tagging it, and reported the files as tagged |
| 7, three models | something that needs a text file's content | four failed: LFM3 built paths behind the file, `/s/d/readme.txt/a.dat`, and had 18 calls refused; Bielik asked for the listing up to 12 times, or until its rounds were used up |
| 2, Inkling | a file's size and first characters | the size stood in `download_file`'s answer as well |

**No right trial needed the answer.**

**It was refused first, and that did harm.** `list_children` refused, so did this, with the size and the call for the content. From the first listing of a text file, right answers:

| Said of the file | "is there such a file?" | a task that needs its content |
|---|---|---|
| as it was: listed as `…/readme.txt/.` | Ministral 4 of 4, Gemma E4B 4 of 4 | Bielik none of 4, Ministral none of 4 |
| "… is a regular file of 48 bytes, not a directory; there are no files under it." | Gemma E4B **7 of 12** | Bielik **6 of 8** |
| the same without its last part | Ministral **none of 4**, Gemma E4B **3 of 8** | Ministral 2 of 8 |
| "… exists and is a regular file of 48 bytes, not a directory." | Ministral **none of 8**, Gemma E4B 8 of 8 | Bielik 3 of the 3 that ran to the end, Ministral 4 of 8 |
| "The file … exists and has 48 bytes. Only a directory can be listed." | Ministral **2 of 8**, Gemma E4B 6 of 8 | Ministral 4 of 8 |
| **told, not refused** | Ministral 8 of 8, Gemma E4B 8 of 8 | Bielik 1 of 6, Ministral none of 8 |

- "No, there is no file at that path because it is a regular file", says Gemma E4B; "No. It is a file, not a directory", Ministral. **A refusal is taken for the answer to the user's question,** whatever it says. Bielik (10 of 10) and LFM3 (28 of 28) read every form they saw rightly.
- **Told now, as `ls readme.txt` does:** a listing given a file shows the file. It is the convention that models have seen most, and the numbers are for it. The file stands under its own path, and the note is "The path given is a regular file, not a directory: this is the file itself, not a list of what is in it. download_file(file_id_or_path="/s/d/readme.txt") gives its content, and get_file_attributes gives its size and times." Each tool is named only where it is offered.
- **What is given up:** Bielik changes the text file itself in place of reading it, as before, 5 of 6. The refusal had mended that. It is no small-model gate: Bielik's alone, 6 of 8, in one kind of task.
- **LFM3** does that task either way, 8 of 8 told and 4 of 4 before; in 5 of 8 and 2 of 4 it changes other files too. Gemma E4B asks for the directory, whatever it is told. "How large is the file?" is right with every form, 4 of 4 on each small model.

**A path that goes on behind a file** got "A component of path '…' before its last part is not a directory". Now the file is named: "'/s/d/readme.txt' is a regular file, not a directory, so this provider cannot resolve path '/s/d/readme.txt/a.dat'." One lookup and one read more, only after such a refusal; the old sentence stands where that cannot be told. It does not say where the file that is meant may be (M-207). From that refusal Gemma E4B did the whole task in 1 of 8 and most of it in 4 of 8, before nothing of it in 4 of 4; Ministral 8 of 8 and LFM3 8 of 8, as before.

**`list_children` tells it too, since 2026-12-28.** Its refusal, in the words it had since M-23, did the same harm live. From a first call of it, "is there such a file?":

| | refused, as since M-23 | refused, "exists and is …", with the call for the content | told |
|---|---|---|---|
| Ministral | **none of 8** | none of 8 | 8 of 8, and 4 of 4 of the code as built |
| Gemma E4B | **2 of 8** | 4 of 8 | 8 of 8 |
| LFM3 | 8 of 8 | 8 of 8 | 8 of 8, and 4 of 4 of the code as built |

- **The task that needs the content,** from the same call: LFM3 8 of 8, before 4 of 4, and in half of both with changes to other files. It reads the content next in 4 of 8, before in 2 of 4. Ministral none of 8, before 1 of 4: it tells the user that the file is no directory and asks. It changed the text file itself in 1 of 4 before, and no more.
- **With `only`** the file is one file and no directory, and the note says so. A page's token is left out, since it would lead nowhere. An offset beyond the file gives an empty page, as beyond the end of a directory.

**The metadata search and the readiness tools** take a file as before (M-60), and models were right with it.

## Re-check

- **By design/10,** changed hints and results: K=3 on the smoke pair, the scenarios of `query_by_metadata`, `set_file_metadata`, `add_file_qos_requirement`, `list_children` and of the tools that take a path. No published definition changes.
- **PP-A1, A2, P2 and P6 on Bielik** with the whole list on offer: done on 2026-12-27 (above).
