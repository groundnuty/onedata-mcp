# Accommodation batch 18: four gaps the final measurement showed

Status: built 2026-12-25 on `feat/batch-18`: M-150 to M-153. Unit tests; no live run, no trial. No published definition changes. Probes: next messages only, no tool ran; 358 requests here and the coordinator's own, marked "(c)". The re-check: design/48; M-152 was not drawn in it. **Since the same day M-152 is behind the gate `UnquoteRuleValues`, off by default (design/49).**

| | Tool | Now |
|---|---|---|
| M-150 | `add_file_qos_requirement` | `country=EU`: told that `geo=EU` is the label with that value, with the call |
| M-151 | the same | `storageId=EU`: refused before the rule is made |
| M-152 | the same | `geo='EU'`: stored without the quotes, and said so |
| M-153 | `list_user_spaces` | each space says which it is: `"entry": "1 of 28"` |

## M-150. A label's value under a key that is not there

M-123's refusal lists the labels the storages carry. Gemma E4B read "its expression matches 0 storages", said "done" and stopped: 3 of 8 PP-A5 trials. Now:

> No QoS requirement was added. 'country=EU' is not a label of a storage of the file's space. The labels its storages carry, as their administrators set them: country=DK, country=PL, geo=EU. geo=EU is the label with that value. With it, the call is: expression="geo=EU", replicas_num=2.

| The next call is right (c) | today | the call added to today's text | **this text** |
|---|---|---|---|
| Gemma E4B | 6 of 16 | 5 of 16 | **20 of 20** |
| LFM3 | 10 of 16 | 14 of 16 | 9 of 10 |
| Ministral, Bielik | 4 of 4, 4 of 6 | 4 of 4, 6 of 6 | 4 of 4, 5 of 5 |

It is the opening that helps, not the call alone. A fifth of these conversations had `type=eu`, which is answered as today (limit 2 below). Without them: Gemma E4B 16 of 16, from 6 of 13; LFM3 7 of 8, from 9 of 13.

**When.** The expression matches no storage, and for each label in it that no storage carries, the value, in any case of its letters, is the value of exactly one label of the space. In a larger expression only that operand changes. The rule shown is one that Onedata, asked to evaluate it, matched to at least as many storages as copies. Not with `\`. Otherwise today's text, to the letter. And two limits that the harm checks made:

**1. Two copies or more.** The brief changed to one copy at vistula-dc "and at no other site", the refused rule `country=EU` for one copy:

| Next rule could be met at another site | today | this text |
|---|---|---|
| Gemma E4B | 0 of 6 | **6 of 6** |
| Ministral | 0 of 6 | **5 of 6** |
| Bielik | 1 of 6 | **5 of 6** |
| LFM3 | 0 of 6 | 1 of 6 |

**2. Both keys name a place.** Where no label at all has the value, today's text stays to the letter, so a user who asks for `tier=gold` in a space without any "gold" sees no change. The harder case: two copies "only on storages labelled `tier=gold`", and the storages carry `quality=gold`:

| Next rule is `quality=gold` | today | this text | "geo=EU is the label with that value", no call |
|---|---|---|---|
| Gemma E4B | 0 of 6 | **9 of 14** | 0 of 8 |
| Ministral | 0 of 6 | **5 of 6** | **6 of 6** |
| Bielik | 5 of 6 | 6 of 6 | |
| LFM3 | 6 of 6 | 6 of 6 | |

The server does not see whether the user named the label or the model guessed it. Five wordings that leave it to the model ("If the user asked for country=EU itself, tell them that no storage has it. Otherwise …") still led Gemma E4B in 2 to 4 of 8 to 10 and Ministral in 2 to 4 of 5 or 6, and lost part of the gain (Gemma E4B right in 4 to 6 of 8 to 10). Leaving out the call gave Gemma E4B 16 of 24.

What tells the cases apart is what the keys mean. `country`, `region` and `geo` all say where, so `geo=EU` is what `country=EU` meant; `tier` and `quality` need not mean the same. So the text is given only when a word of the key given and a word of the label's own key are each one of: area, continent, country, geo, location, region, zone. `providerCountry` and `provider_region` count. For any other pair today's text stays, and with it today's behaviour, Bielik's and LFM3's included.

Of the 47 stored refusals of this kind without `replicas_num` in the expression, 44 would get the call (LFM3 12, Granite 4.1 9, GLM-4.7 7, Haiku 6, DeepSeek 5, GLM-5.3 3, Gemma E4B 2). Left out are `type=eu`, one of Gemma E4B's three, and `provider=EU`, whose keys name no place, and `providerCount>=2 & country=EU`, which cannot be met.

One evaluation more, after this refusal only.

## M-151. `storageId=` with a value that is no storage

Gemma E4B wrote `storageId=EU` in 5 stored trials, all lost. Onedata makes the rule, and it stays impossible.

> No QoS requirement was added. 'EU' is not the id of a storage of the file's space. The labels its storages carry, as their administrators set them: country=DK, country=PL, geo=EU. geo=EU is the label with that value. With it, the call is: expression="geo=EU", replicas_num=2.

| The next call is right (c) | today | this text |
|---|---|---|
| Gemma E4B | 0 of 16 | 15 of 16 |
| Ministral | 0 of 6 | 6 of 6 |
| Bielik | 0 of 6 | 6 of 6 |

- **When:** the expression cannot be met, and a `storageId=` in it holds what is the id of no storage of the space, by Onedata's evaluation of `anyStorage`. A rule that can be met as it is, such as `storageId=EU | geo=EU` for 2 copies, is made as before.
- **The last two sentences** need two copies or more, and one label with the value, as above. Nobody names a storage's id "EU" for a user, so the key of the label does not matter here. Without labels, the first sentence alone.
- **Harm:** `storageId=EU` for one copy, the brief naming vistula-dc, with the text as built (no call): Bielik `country=PL` in 5 of 6, which is that site, and one rule Onedata cannot read; Gemma E4B vistula by name 2, no call 3, and `country=DK`, the other site, 1 of 6. None wrote `geo=EU` alone.
- **A storage's name** is not taken. The names come with the ids, but the changed rule would have to be evaluated once more, and no stored call gave one.
- **Requests:** a rule with `storageId=` is evaluated before it is made instead of after. One evaluation more when it cannot be met; then the labels, and one evaluation for the call.

## M-152. Quotes around a value

LFM3 sent `geo='EU'` 9 times in one trial. Onedata cannot read it, and shown the corrected call LFM3 wrote the quotes again in 7 to 9 of 16 (c). After Onedata's `400 invalidQosExpression`, when leaving out the quotes around values is all that is needed and Onedata then matches storages enough, that rule is made, and the answer ends:

> "read_as": "expression=\"geo=EU\", replicas_num=1: the quotes around a value were left out."

After a provider's name: "…: the provider's name was read as its id, and the quotes around a value were left out." Seen with single quotes only: 25.0's scanner skips double ones by itself (design/37), and should it not, they are treated the same. Refused as before: a quote inside a value, around a key or an operand, an odd number of them, any other mistake beside them, and a rule the storages cannot meet. Also as before `providerId='<id>'`, which is refused with the providers listed before Onedata sees it (3 stored calls); since M-157 (design/50) it is treated as a label's value is.

**The number of copies is said because LFM3 leaves it out:** 8 of the 9 calls had no `replicas_num`, so the rule made is for one copy where the task asked for two. LFM3's next message then:

| | without the number | **with it, as built** |
|---|---|---|
| for one copy: tells the user of two replicas | 5 of 6 | 3 of 8 |
| … goes on to ask for two | 1 of 6 | 5 of 8 |
| for two copies: answers | 6 of 6 | not run |

Four of those five put `replicas_num` into the expression and will be told to leave it out (M-124). So the loop ends, but a trial like this one is not won by it, and in 3 of 8 the user is still told of two copies where there is a rule for one.

Two requests more, after the 400 only: the evaluation and the rule.

## M-153. The last of 28 spaces

Since each space begins with its name (M-129), Gemma E4B leaves the last of 28 out of PP-D1's table in 8 of 8, with the listing of this federation; in the old order, reversed, or with 27 spaces, never. `entry` says which of how many a space is, behind its name, for a space that could not be read too.

| All 28 named (c) | without `entry` | with it |
|---|---|---|
| Gemma E4B | 0 of 8 | 8 of 8 |
| LFM3 | 24 of 24 | 22 of 24 |
| Bielik; Ministral; Gemma 4 31B | | 8 of 8; 4 of 4; 4 of 4 |

One of LFM3's two misses wrote `1 of 28` where the name belongs, so the field has a cost for the model that M-129 was made for. In no other answer did it reach the table's counts, which D1's reader takes from the first number after a name.

A field is added to the result; none is removed or changed. The API function's other callers get no `entry`.

## What moves in the harness

- **Surfaces:** none.
- **A5 and P3, the corrected layer:** a rule stored without its quotes is read as it was stored, as one given by names is (`stored_expression`, design/43). PPAM's own rule looks for `geo=EU` in the call, so it fails a trial whose right rule was given in quotes.
- **`ppam_replay.spaces_seen`** reads the name and the providers with any plain field between them; a test has the new form.
- **Stored verdicts:** all 14,204 stored PPAM records read again offline in the corrected layer, the count of rules that can be met included, on master and on this branch: none differs. PPAM's own rule and the other scenarios' oracles are not touched.

## Re-check

Run on 2026-12-25 but for the smoke pair (design/48). It was owed, on the labelled federation, at K=8: PP-A5 and PP-P3 on `gemma-e4b`, `lfm3`, `ministral` and `bielik`; PP-D1 and PP-D6 on `gemma-e4b` and `lfm3`, at K=3 on `ministral`, `bielik` and `gemma`.

By design/10 ("Staying stable"), both tools at K=3 on `haiku-low` and `bielik`: ST1, PP-A5, PP-P3, PP-D1 and PP-D6.

Watch for: `geo=EU` where the user named a site or another label; `1 of 28` in place of a name; a rule in quotes for one copy where two were asked for, which is now made, and what the user is told of it.
