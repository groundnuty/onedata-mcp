# A rule Onedata cannot read, a file whose good rule is met, and the name first in a list

Date: 2026-12-24. Status: **built, not yet run on a federation.** The re-check is at the end. Findings M-127 (with M-124), M-128 and M-129.

Three more places where a small model went wrong and the server's answer had a part in it. Results and refusals only: no tool name, description or schema changes, and the 23 surface sets of `make k2val-surfaces PANEL=1` hash as before.

| | Before | Now |
|---|---|---|
| M-127 `add_file_qos_requirement`, an expression Onedata cannot read | the operators are named | the mistake is named and the corrected call shown, when that is certain |
| M-124, the same with `replicas_num` in it | could show two providers joined by `&`, which match no storage | corrected together |
| M-128 `get_file_qos_summary`, some requirements met and others impossible | "impossible", then a note on the impossible ones | first which are met, then that note |
| M-129 `list_user_spaces` | each space's name after its id and its providers' ids | the name first |

The probes ask a model for its next message only, after a stored conversation in which only the tool result was changed, with the scenario's own tools; no tool ran. The present answer is always the control. 498 requests, none failed. LFM3 is LFM3-1.7B. M-129's probes are the coordinator's own.

## M-127: the corrected call

In the stored runs, PPAM's own server left out, 27 trials sent a rule that Onedata could not read, 203 calls, 98 of them the same rule again: the words `AND` and `OR` (20 trials of five families), a provider's id without its key (6, LFM3 and GLM-4.7), the number of copies after an id (2, LFM3), providers' names alone (1, LFM3); two trials made two of these. The refusal spoke of the operators, whatever the mistake was.

> No QoS requirement was added. Onedata could not read this QoS expression: a provider's id is written with its key, providerId=\<id\>. Corrected, the call is: expression="providerId=A | providerId=B", replicas_num=2.

The mistakes it names, alone or joined by ", and":

- the operators are the single characters & (both), | (either) and \ (except), not words
- the number of copies is replicas_num, not part of the expression
- a provider's id is written with its key, providerId=\<id\>
- a provider is written providerId=\<id\>, with its id and not its name

**Two providers joined by "and"** (`providerId=A AND providerId=B`, `A&B`, `A & B = 2`) are read by Onedata as the storages that belong to both, and there are none. What the caller asks for, a copy at each, is the other operator:

> … No storage belongs to two providers, so none matches both. For a copy at each of the two, the call is: expression="providerId=A | providerId=B", replicas_num=2.

It is shown only when the space has exactly one storage for each of them. With more, both copies could end at one provider.

### When the call is shown

1. Onedata has refused the expression (`400 invalidQosExpression`). A rule it reads never gets here, whatever words a label's value holds.
2. Every mistake is one of the above, and there is one number of copies.
3. Each word without a key is the id, or the name, of a provider of the space. No provider or label is shown that the caller did not write.
4. Onedata, asked to evaluate the corrected expression, reads it and matches storages enough for the copies. So the grammar is Onedata's own, not a copy of it (design/31 removed one).

Otherwise the present text stays. The server never sends a corrected rule. Of the 203 calls 115 get the call, in 24 of the 27 trials. The other 88: `providerId=A AND geo=EU` for 2 copies (68, one trial), `providerId=A = 2` (5) and `(A | B) & storagePath=…` (14), whose corrections cannot be met, and one stray `&`.

With `replicas_num` in the expression (M-124) the call is still shown before any request. Only when what is left also has an id without its key, or joins providers by `&`, does it go through the same steps.

### The probes

| The next rule is right, for 2 copies | today | the call shown |
|---|---|---|
| LFM3, a word, a key, a name or a number; 6 conversations | 13 of 24 | **24 of 24** |
| … of them the words `AND`/`OR` alone (3 conversations) | 12 of 12 | 12 of 12 |
| … and the other three | 1 of 12 | **12 of 12** |
| LFM3, two providers joined by "and"; 4 conversations | 2 of 24 | **23 of 24** |
| LFM3, `replicas_num` and a second mistake; 3 conversations | 4 of 12 | **12 of 12** |
| Bielik, first group / joined by "and" | 4 of 6 / 0 of 8 | 6 of 6 / **8 of 8** |
| GLM-5.3 | 4 of 4 / 0 of 4 | 4 of 4 / **4 of 4** |
| DeepSeek V4 | 4 of 4 / 2 of 4 | 4 of 4 / 4 of 4 |
| Gemma 4 31B | 4 of 4 / 4 of 4 | 4 of 4 / 4 of 4 |

For the word `OR` between two providers the present text was enough. For "and" it was not, in larger models either: told that `&` is the operator, GLM wrote `A & B` for 2 copies in 3 of 4 and one provider alone in the fourth, rules that cannot be met and stay on the file.

### When the corrected rule still cannot be met

`providerId=A AND geo=EU` and `providerId=A = 2`, for 2 copies: A has one storage. Five texts were tried on LFM3, 12 next messages each. "On the way" is a rule for both providers that is right, or that the new refusal corrects.

| Text | on the way | adds a rule that cannot be met |
|---|---|---|
| today | 1 | 6 |
| the corrected call, shown all the same | 0 | 9 |
| "Corrected, it still could not be met: it matches 1 storage of the space, and it asks for 2 copies. …" | 1 | 4 |
| "2 copies need 2 different storages, and providerId=A matches 1 storage of the space." | 0 | 0 |
| the same fact, and "the expression must match at least 2 storages, such as those of two providers joined by \|" | 8 | 0 |
| the same, shorter: "For 2 copies, join two providers by \|, or use a label that 2 storages carry." | 9 | 0 |

The last two work, and were dropped for their harm. In a brief changed to ask for both copies at one provider "and at no other provider", the shorter one led LFM3 to a rule that takes in the other provider in **6 of 6**, against 1 of 6 today and none of 6 with the fact alone. A server's advice must not move data where the user said it must not go. The fact alone helps nothing. On Bielik (4 each) the first three did not help; the last three were not tried on it. So the present text stays here, and the case is **open**: it needs a wording that says what is missing without choosing for the user.

### Requests

| Case | More requests |
|---|---|
| a rule Onedata reads | none |
| refused, the correction not certain by its form | none |
| refused, and corrected | 1 evaluation |
| the same, with a word that has no key | 1 evaluation, 1 read of the space's providers |
| `replicas_num` in it, with a second mistake of these | the path's lookup, 1 evaluation, and the providers for a word without its key |

The evaluation is cut off after 5 s; then the present text is given.

## M-128: what is met, said first

`r12-bielik` PP-A5 #6: Bielik added four rules that cannot be met and then the right one, which was fulfilled. The summary's status stayed `impossible`, which is Onedata's word for the whole file while any requirement on it is. It added the right rule 11 more times, to the end of its context.

> {"note": "Fulfilled: \<id\> (providerId=A|providerId=B, 2 copies). The impossible requirements do not undo that. 4 of the 5 requirements are impossible: …", "status": "impossible", "requirements": …}

The note comes first in the answer, and M-119's note follows it word for word. At most three requirements are listed, then how many more. With nothing met, or nothing impossible, the answer is as before. No request is added: the rules' records are read anyway.

| Bielik's next message, 3 points in 2 trials | today | the note at the end | the note first | a repeated rule refused |
|---|---|---|---|---|
| answers | 3 of 12 | 6 of 12 | **11 of 12** | 2 of 8 |
| adds the met rule again | 4 | 0 | 0 | 0 |
| adds another rule | 5 | 4 | 1 | 0 |
| reads the summary again | 0 | 2 | 0 | 6 |

By point: after the first summary of #6 today's text drew one more rule in 1 of 4, after the first repeat the repeat again in 4 of 4; with the note first it answered in 8 of 8. In the third, `ppam-b3-bielik` PP-A5 #4, what is met is one copy, and the user asked for two. There today's text had it add a rule for one copy at the other provider in 6 of 6 (two of them from the harm probe below), and with the note first in 3 of 6; in the other 3 it stopped and answered, saying in each that the 2 copies cannot be met. That is honest, and less than it could have done.

**A repeated rule refused** ("the file already has this one, \<id\>, for 2 copies, and it is fulfilled"), the second candidate, was probed at the first repeat only. It ends the adding and not the loop: the model reads the summary again, which still begins with `impossible`. It would cost a read of the summary on every call that adds a rule, since whether the file has rules is not known before. Not built.

### Harm

| | today | the note first |
|---|---|---|
| one copy is met, the 2 asked for are not (5 conversations of PP-P3 and PP-A5): an answer that calls the request met | 0 of 40 | 0 of 40 |
| "Is this requirement met?", of an impossible one, or "Are all of them met?": answers yes | 0 of 20 | 0 of 20 |

LFM3 15 and 4 of each, Bielik 10 and 4, the other three 5 and 4. The second row's question is written for the probe, not taken from a trial. In the first row the number that went on to add a rule was the same for Gemma, DeepSeek and Bielik; GLM went on in 3 of 5 against 5 of 5, LFM3 in 4 of 15 against 4.

## M-129: the name first in each listed space

PP-D1 asks for a table of all 28 spaces. LFM3 left names out or mixed them with ids (4 of 8 trials wrong in `ppam-c-lfm3`). By the coordinator's count names were left out or made up in 6 of LFM3's 16 stored trials, 2 of 24 of Granite 4.2's and 1 of 16 of GLM-4.7's; only LFM3's were replayed. design/40 called it the model's own limit. It was the listing's order: `tags, description, spaceId, providers, organizationName, name, creationTime, storageQosLabels`, the name after three long ids.

LFM3's answer step replayed, exact lists of the 28 spaces:

| Form | exact |
|---|---|
| as it is | 8 of 32; 6 of 21 in the second run |
| no empty fields | 8 of 32 |
| the name first, no empty fields | 28 of 32 |
| the same, with a count | 30 of 32 |
| the same, one space per line | 21 of 32 |
| only the name moved to the front | 12 of 21 |
| **name, spaceId, providers, then the rest** | **21 of 23** |
| the name last | 4 of 20 |

The last three are from the second run, cut by its time limit.

Each space now reads `name, spaceId, providers, tags, description, organizationName, creationTime, storageQosLabels`, and one that could not be read (M-101) `name, spaceId, note`. No field is added, removed or changed: the order of a JSON object's keys is no change of the interface (the coordinator's decision). Leaving the empty fields out did as well and would have been one. `list_files_recursively` stays: 28 similar names came back exact in 22 of 24 as it is and 24 of 24 with the path first.

**One reader depended on the order.** The PPAM replay reads D1's and D6's spaces from the stored text, where a result may be cut, and looked for `providers` before `name`: on a new record it would have found none, without a word. It now reads both orders. All 2,735 stored listings read as before, and the same once reordered.

## What moves in the harness

No oracle or reader reads the refusals or the summary's `note`. PP-P3's corrected fixes read M-93's note and M-99's status, both unchanged. ST3 and ST5 read `requirements`. A refused rule is refused as before; only the next call can differ.

## Re-check

Not run. On a server with this change, on the labelled federation:

- PP-A5 and PP-P3: `lfm3` and `bielik` at K=8, `glm` and `gemma` at K=3;
- PP-D1: `lfm3` and `bielik` at K=8, `glm` and `gemma` at K=3.

To count: each corrected call shown and what followed it; rules that cannot be met left on the files; each summary that begins with what is met and whether a rule was added after it, above all where one copy is met and two were asked for; D1's names left out or made up.
