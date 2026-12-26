# `replicas_num` in the expression, and a provider in quotes

Status: built 2026-12-26 on `fix/replicas-in-the-expression`: M-156 and M-157, both `add_file_qos_requirement`'s (stable). Unit tests; no live run, no trial: NOT VERIFIED. No published definition changes.

## M-156. The tool's own input in the expression

A rule that holds `replicas_num` is never sent (M-124, design/40). Where the call without it is certain, the refusal shows it (M-127, design/41 and 43), and that stays: `replicas_num=2 & geo=EU`. Otherwise it said to leave the input out and give the number of copies as `replicas_num`.

LFM3 is the only model in the store that has drawn the refusal: 136 times in 63 trials of PP-A5 and PP-P3. **101 of these, in 38 trials, had no call,** up to 39 in one trial, mostly the same call sent again. What it wrote beside the input was mostly a label's value under another key (`providerId=EU`, `providerCountry=EU`), or nothing. The refusal said nothing of either.

Now, where M-127 has no call, the refusal lists the labels, and:

| What stands beside the input | The refusal |
|---|---|
| a value that is one label's: `providerId=EU AND replicas_num>=2` | "No QoS requirement was added. replicas_num is an input of this tool, not part of the expression. The labels the storages of the file's space carry are: country=DK, country=PL, geo=EU. Corrected, the call is: expression="geo=EU", replicas_num=2." |
| a rule that can be met: `geo=EU\|replicas_num=2` | the same, with that rule |
| nothing: `replicas_num>=2` | "No QoS requirement was added. replicas_num is an input of this tool, not part of the expression. The expression names the storages for the copies, by a label. The labels the storages of the file's space carry are: country=DK, country=PL, geo=EU. The call is: expression="\<the label your task asks for>", replicas_num=2." |
| anything else | the first sentence and the labels, no call |
| any of these, and the labels cannot be read, or there is none | as before: "… leave it out of the expression and give the number of copies as replicas_num." |

**The next message of LFM3** in its stored conversations, 16 per case; right is `geo=EU` for two copies:

| | before | the corrected call without the labels | **the texts above** | the call before the fact |
|---|---|---|---|---|
| something left | 1 | 1 | **15** | 8 |
| nothing left | 0 | 7 | **16** | 9 |
| after three refusals | 0 | 2 | **14** | 6 |

"Without the labels" shows what is left as it was written (`providerId=EU`), and with nothing left the list alone. "After three refusals" was run with `geo=EU` as an example where nothing was left, not with the open place. Other forms for "nothing left": `geo=EU` as the example 16, `country=DK` as the example 16, a sentence that says to write the label, without a call, 13. The open place was taken because it names no label for the user: which one is meant, the server cannot know.

**When a call is shown.**

- **The label:** as in M-150 (design/47). The value is, in any case of its letters, the value of exactly one label. The key given is `providerId` or `storageId`, or names a place as the label's own does. Two copies or more, no `\`, and no value that may be a provider's name or id with a slip (M-137, design/43). With one copy the rule could put the file at a site that was not meant.
- **But for the open place,** the rule shown is one that Onedata, asked to evaluate it, matched to storages enough. A provider's name is written as its id.
- **The number of copies** is the input, or the one in the expression when the input is 1, which is also what a call without it has. Two different numbers, or a comparison such as `replicas_num>2`, are not chosen between: the labels alone.
- **The input is taken out** with the `&`, `|` or comma that joins it, and brackets of its own. Never with `\`: `replicas_num=2 \ country=EU` keeps a site out.
- **Quotes around a value** are left out of the call, and named: "…, not part of the expression, and a value is written without quotes." Two stored calls have both slips, with the providers' ids in quotes.

**Requests.** The refusal without a call cost at most the path's lookup, the space's providers and one evaluation; with nothing left, none. It now looks the path up in every case and reads the labels (cut off after 5 s); when something is left, it asks for the providers, if the rule names one, and for one to three evaluations. When the path cannot be resolved the refusal is as before, and still comes first.

## M-157. A provider's id or name in quotes

`providerId='<id>'` was refused with "'…' is neither the id nor the name of a provider that supports the file's space". That is false: only the quotes are wrong. Now it is as with a label's value (M-152, design/49):

- **`UnquoteRuleValues` on:** the rule is made without them, and `read_as` says so.
- **Off, the default:** "No QoS requirement was added. Onedata could not read this QoS expression: a value is written without quotes. Corrected, the call is: expression="providerId=\<id>", replicas_num=1."
- **Both under M-152's conditions:** the quotes are all that is wrong, and the storages can meet the rule. Otherwise the refusal that names the operators, as with labels.
- **A quoted value that names no provider** is refused as the same value without quotes is, with M-137's call where there is one.

**What the stored calls would get.** LFM3 wrote a provider in quotes in 7 calls of 5 trials, and in 6 of them the quotes were not alone:

| Stored calls | Now |
|---|---|
| 1: `(providerId='A' \| providerId='B')` | the quotes named, and the call (with the gate, the rule) |
| 2: with `replicas_num=2 && …` | M-156, with the call |
| 4: joined by `OR` or `AND` | the operators named; the quotes are not |

The four would need both slips corrected in one refusal, which M-152 decided against for labels. Not probed.

## Limits

- **Next messages of one model, one kind of task:** all from PP-A5 and PP-P3, where `geo=EU` for two copies is right, and "nothing left" from three conversations. No other model has drawn the refusal.
- **The server is stricter than the probe** in 2 of the 16 "something left" conversations: `providerId=EU_PROVIDERS|storageId=checkpoint.bin&replicas_num=2`, right in the probe with `geo=EU` shown, and `providerId=<id>|<id>, replicas_num=2`, the one that was not right. Both now get the labels alone.
- **Not probed:** the labels alone; a rule that can be met as it stands; the two slips together; one copy, where the open place asks for a label although the task may name a site; M-157's texts.
- **More labels than 20** are cut as in M-123's refusal, those that share a key or a value with the expression first.

## Re-check

By design/10 ("Staying stable") the wording of a stable tool's refusal changed: ST1, PP-A5 and PP-P3 at K=3 on `haiku-low` and `bielik`, neither of which is known to draw it. What would show it is PP-A5 and PP-P3 on `lfm3` at K=8. Watch for the open place sent as it stands, and for `geo=EU` where the task named a site.
