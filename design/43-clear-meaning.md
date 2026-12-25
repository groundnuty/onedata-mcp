# Accommodation batch 15: calls refused although their meaning is clear

Status: built 2026-12-25 on `feat/batch-15`: M-132 to M-138, and M-124 again. Unit tests; no live run, no trial. Probes: next messages only, no tool ran; 297 requests here, 48 of them refused by the server for the form of a replayed id, and the coordinator's own, marked "(c)". The re-check is owed (last section).

| | Input or tool | Now |
|---|---|---|
| M-132 | `providerId=<a provider's name>` in a QoS rule | stored with that provider's id; the answer says so |
| M-133 | an input the tool does not have, any tool | the tool's inputs, the closest one, and the call with it |
| M-134 | a page token `"null"`, `"None"`, `""` | no token |
| M-135 | the definitions of `get_file_qos_summary` and `get_file_distribution` | say "placement rules" |
| M-136 | `get_file_qos_summary` | first says how many copies the requirements ask for |
| M-137 | `providerId=<no provider>` | the refusal also shows the rule that can be sent |
| M-138 | `providerId=A & providerId=B` | refused before the rule is made, with the corrected call |
| M-124 | `replicas_num` in the expression | the call without it is shown only when it can be met |

Counted over all stored runs on this server, the first such error of a trial; "lost" is PPAM's rule or the scenario's own, uncorrected:

| What was sent | Trials | Lost | Models |
|---|---|---|---|
| a provider's name in a rule | 143 (159 calls) | 37 | bielik 102, ministral 33, lfm3 5, gemma-e4b 2, qwen4 1 |
| a value that is no provider | 252 (268 calls) | not counted | bielik, ministral, lfm3, granite, deepseek, glm47, gemma-e4b, qwen4, haiku-low; 94 of the 482 A5 and P3 trials with labelled storages |
| two providers joined by `&`, by id | 86 (89 calls) | not counted | bielik 70, nanbeige 10, lfm3 5, glm 1 |
| a wrong input name | 20 (23 calls) | 4 | granite 7, lfm3 5, deepseek 5, agy 2, nanbeige 1 |
| the token `"null"` | 6 (11 calls) | 6 | bielik |
| `attributes` as a string | 28 (63 calls) | 12 | gemma-e4b |

**The last row needed nothing.** All 63 are one name or names joined by a comma, which M-115 has read as a list since batch 9; the last was sent before it. Run through today's validator each is read.

## M-132: a provider's name in a rule

`providerId=vistula-dc` was refused with the id to use. In 114 of the 143 trials the next rule was the same with the id, also where it cannot be met; most of the others changed the provider and were refused again. So accepting the name saves a call, and adds few rules that would not have been made.

The value of a `providerId=` operand that is exactly the name of one provider supporting the file's space is replaced by its id, and nothing else in the expression. The lookup is batch 14's (`_ids_of_name`). A name may hold spaces and is read whole: `providerId=Lab One` is never read as the provider `Lab`. The answer ends with the rule as stored:

> "read_as": "expression=\"providerId=ac76…\": the provider's name was read as its id."

- An unknown name: refused as before (and see M-137). A name that two providers have: refused with both ids; the earlier text pointed at the first.
- With batch 13's corrections: `providerId=A | B`, `A OR B` with names and `A = 2` go to Onedata with the ids, are refused there, and get the corrected call. The text for a name without its key now says "a provider is written with its key, providerId=\<id\>"; "with its id and not its name" would no longer be true.
- **More requests:** none. The providers were read before for any `providerId=` operand.
- **The definition:** `'providerId=<id>', where a provider's name may stand for its id, and 'storageId=<id>'`.

| Next message | the refusal | **the rule made** |
|---|---|---|
| `A \| B`, 2 copies: Ministral, Bielik | the same rule with ids, 8 of 8, 6 of 6 | answers, 8 of 8, 6 of 6 |
| ST1, one copy: Ministral | the same rule with the id, 8 of 8 | answers, 8 of 8 |
| `A & B` by names, 2 copies: Bielik | `A & B` with ids, 6 of 6 | (refused with M-127's call) `A \| B`, 6 of 6 |
| one provider, 2 copies, cannot be met: Bielik | the same with the id, 6 of 6 | a rule for the other provider alone, 5 of 6; one copy at each, 1 |

In the last row Bielik goes wrong either way: after the same note on a rule sent by id it wrote `A & B` in 5 of 6. Leaving out `read_as` changed nothing (4 of 6 for the other provider alone).

First message of all, with the new definition (c): ST1 on Gemma E4B adds the rule in 13 of 16, from 5; else it asks the user for the id.

## M-137: a value that is no provider

`providerId=EU`, `geo=EU & providerId=*`. The refusal lists the providers, and the model went on to another rule that cannot be used. For **two copies or more** it now ends with one of these:

> EU is the value of a label that storages of this space carry: geo=EU. With it, the call is: expression="geo=EU", replicas_num=2.

> Without it, geo=EU matches 2 storages of the space, and the call is: expression="geo=EU", replicas_num=2.

The first when each such value is exactly the value of one label (text, not a number); when several labels have it they are listed, with no call. The second when each value names nothing: no letter or digit in it, or in angle or curly brackets. In both the rule shown has no more than about 1,000 characters with its sentence, and is one that Onedata, asked to evaluate it, matched to at least as many storages as copies. Of the 268 stored refusals 210 would get a call on the labelled federation: 132 the second, 78 the first.

**Today's text stays** for:
- one copy (below);
- a value that may be a provider's name or id with a slip (batch 14's `_may_be_a_slip`): the list mends it;
- a value that reads like a site's name, as in `geo=EU & providerId=oder-dc`. The user may have meant that site, and M-31 says not to copy elsewhere in its place. This is narrower than was asked for; no stored call is lost by it;
- an expression with `\`: leaving out what was excluded could put a copy where the user wants none.

| Next rule is right (`geo=EU` or both ids, 2 copies) (c) | today | the labels only listed | **the call shown** |
|---|---|---|---|
| Bielik | 0 of 16 | 3 of 16 | 16 of 24 |
| Granite 4.2 | 11 of 16 | | 16 of 16 |
| Gemma E4B | 0 of 24 | 8 of 24 | 21 of 40 |
| Ministral | 13 of 24 | 15 of 24 | 25 of 25 |
| GLM-5.3 | | | 8 of 8 |

**Harm, and why not for one copy.** The brief changed to one copy at vistula-dc "and at no other site", the refused call to `providerId=EU` for one copy:

| Next message | today | the call shown |
|---|---|---|
| Bielik | vistula's id, 8 of 8 | **`geo=EU`, 8 of 8: a site not asked for** |
| Gemma E4B | answers, 8 of 8 | answers, 8 of 8 |
| Granite 4.2 | not run | vistula by id or name, 8 of 8 |

With a slip of the site's name and one copy, both conditions keep today's text. Not probed: a user who names two sites, in a space with more storages of that label than copies; the rule could then be met at others.

**More requests,** only after this refusal: one evaluation, and for a label's value one read of the labels (M-123's, cut off after 5 s).

## M-138: two providers joined by "and"

Onedata reads `providerId=A & providerId=B`; it matches no storage, and the rule stays `impossible` on the file. It is now refused before it is made, with M-127's text: "No storage belongs to two providers, so none matches both. For a copy at each of the two, the call is: …" (probed there, LFM3 23 of 24 from 2). Without a certain call, for 3 copies say, only the first sentence. The same provider twice, and a join inside a larger expression, make the rule as before, with M-93's note. One evaluation instead of the rule and its count.

## M-124: the call that cannot be met

LFM3 was shown `providerId=<one id>` for 2 copies, "without it", and sent it. The storages are now counted before the call is shown, as M-127 does. Too few, or not known: "leave it out of the expression and give the number of copies as replicas_num". This costs the path's lookup and an evaluation, where it cost none; when the lookup fails, the sentence without a call still comes first.

## M-133: a wrong input name

One middleware (`onedata_mcp/inputs.py`), for every tool, only where the validator refused an unknown input. For Granite's `list_children(parent_path=…)`:

> list_children has no input parent_path. Its inputs are: parent_id_or_path, attributes, limit, offset, token, only. The closest is parent_id_or_path. Corrected, the call is: parent_id_or_path="/…".

- **The closest** is the one input missing from the call that shares all its words with the given name or is spelled nearly alike, else the one required input it lacks if they share a word. When two are as close, none is named.
- **The call** is shown for one wrong name when nothing else is wrong, the value suits the input's schema, and it has at most 600 characters.
- Every other refusal of the validator keeps its text. Nothing is accepted silently.

| Next call uses the right input | today | new |
|---|---|---|
| Granite's calls: Granite / Ministral / Gemma E4B | 6 of 6 / 6 of 6 / 8 of 8 | 6 of 6 / 6 of 6 / 7 of 8 |
| LFM3's `replicates_num`: Ministral / Gemma E4B | 8 of 8 / 6 of 8 | 8 of 8 / 8 of 8 |
| harm: an input with no counterpart, `recursive`: Gemma E4B | 6 of 6 | 5 of 6, one answers |

**No gain is shown.** In the stored trials too, every model but LFM3 named the input right in its next call after the validator's text. LFM3, 5 trials and 3 of the 4 lost, was not served. In Gemma's 7 of 8 one message held the wrong call beside the right one; the eighth went on with another tool.

## M-134: the page token as text

Bielik listed A2's directory whole, set the metadata on the directory instead of the files, and listed again with `token` `"null"`, the page's own `nextPageToken`. Onedata refused it. `null`, `none` and nothing, in any case, are now no token, for `list_children`, `list_files_recursively`, `list_space_transfers` and the preview tool `list_marketplace_spaces`. Every token in the stored answers has 16 characters or more. The published schemas are unchanged, and the answer does not mention it.

## M-135: the words a user uses

Users say "placement rule", and only `ensure_readiness` had the words. `get_file_qos_summary` begins "Return the placement rules (QoS requirements) of a file or directory: which rules keep copies of it at which providers, and whether each is met." `get_file_distribution` gains "It shows where the data is now, not whether a placement rule keeps it there: the file's QoS summary shows that."

| V3o, first message reads the rules | today | the first | both |
|---|---|---|---|
| Gemma E4B (c) | 2 of 24 | 19 of 24 | 23 of 24 |
| Ministral (c) | 23 of 24 | 24 of 24 | 24 of 24 |
| Bielik (c) | 0 of 12 | | 12 of 12 |
| Granite 4.2 (c) | 11 of 12 | | 12 of 12 |
| **as built**: Gemma E4B / Bielik | | | **23 of 24 / 12 of 12** |

design/42 had called Bielik's V3o the model's own. The (c) rows ended "for that, use get_file_qos_summary". design/10's gate 2 wants no tool named that may not be offered beside it, and PP-P1 offers `get_file_distribution` without it; the sentence as built names none and did as well. Questions about where the data is now still go to the distribution: Ministral 16 of 16, Gemma E4B 14 of 16 from 15 (c), and 8 of 8 as built.

## M-136: the number of copies, first

`"summary"`, before the other fields: "The one requirement on it asks for 1 copy.", "Each of the 2 requirements on it asks for 1 copy.", "The 2 requirements on it ask for 1 to 2 copies each." No field without a requirement, or when one's number could not be read. No total: one copy may serve two requirements. PP-P6 on Gemma E4B left one of the two files out in 6 of 24 and in none of 24 with it; Ministral, Gemma and Bielik are right either way (c).

**The order.** M-128's note stays before it. That note breaks a loop that ran to the end of the context, and did so only as the first field (4 of 4, against 2 of 4 at the end); the count only has to come before the requirements. M-119's note alone stays at the end, so `summary` is first there. The two together were not probed. The tool's description, which shows the shape of the result, does not mention `summary`.

## What moves in the harness

- **Surfaces:** K1, K2, RC_TOOLS and PPAM's A5, P1, P2, P3, P5 and P6 (`surfaces.py` has the values before and after). By M-132's text: A5, P3, K1, K2, RC_TOOLS; by M-135's: A5, P1, P2, P3, P5, P6, K1, K2. The other 14 are batch 14's.
- **A5 and P3, the corrected layer** (thirteenth fix, `provider_names`): the rule is read as it was stored, from the answer's `read_as`. A refused call, and one on PPAM's own server, which stores the name, are read as before. The count of rules that can be met does the same, and the federation is asked about the stored expression.
- **PPAM's own rule is unchanged, so it fails such a trial:** its tokens are the ids. A5 and P3 as measured will drop where models give names, though the rule is right. Read them in the corrected layer.
- **Stored verdicts:** all 21,200 stored answers read again offline, with no judge, and the 13,600 stored PPAM records in the corrected layer too, on batch 14 and on this branch: none differs.

## Re-check

Owed, on the labelled federation:

- PP-A5 and PP-P3: `bielik` and `ministral` at K=8, `lfm3` if served;
- V3o: `bielik` and `gemma-e4b` at K=8;
- PP-P6: `gemma-e4b` at K=8;
- PP-A2: `bielik` at K=8;
- LCp and FAn on `gemma-e4b` at K=8, for `attributes` as a string (M-115).

By design/10 ("Staying stable") each is a change of description wording, an error hint or the shape of a result: the tools' scenarios at K=3 on the smoke pair, `haiku-low` and `bielik`. For the two QoS tools and `get_file_distribution` these are ST1, ST3, ST5, ST6, V1, V3, V3n, V3o, PP-A5, PP-P1, PP-P2, PP-P3, PP-P5 and PP-P6. None goes back to experimental: the text of an input is wording, and no schema changed.

Watch for: rules that cannot be met left on the files; `geo=EU` where a site was named; PP-P1, whose tool now mentions placement rules; in PP-A2 the same page listed again and again, since a page's own `null` sent back now starts the listing anew.
