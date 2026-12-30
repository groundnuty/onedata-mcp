# Small-model optimization gates

Status: built 2026-12-25 on `feat/small-model-gates`; `NameDirectoryFiles` and `CorrectCopyCount` on 2026-12-27 on `feat/loop-gates`, tried live on 2026-12-28: no gain shown, no harm. Unit tests; for the first two no live run, no trial. No published definition changes. The texts shown with the gates off, the default, were probed (below) and are NOT VERIFIED: no trial has drawn them.

## The decision

The operator, 2026-12-25, on `create_file` adding the missing end to a file that the same session wrote (M-130):

> I would allow for our MCP server to have a flag to add this missing ending behavior. It should not be default … I would like to call it small model optimization gates, like Kubernetes, Kubelet has. And then we will be … maybe this will be the first, simply naming the gates and the features that should be enabled when using this MCP server with this particular model. Adding missing ending might be useful for particular kinds of model.

On quotes in a placement rule being left out (M-152):

> agreed. Although again, maybe we could have a feature flag here to help the model with this, because this seems to be a very stupid error.

So a behaviour that does something other than what was literally sent, and that suits some models and not all, is finished work behind a named switch, off by default. Names read as ids stay on for every model (the operator).

**Not a gate:** how much is kept of what a model deletes changes published definitions, and is a setting of its own, `ONEDATA_MCP_DELETE_PROTECTION` ([design/69](69-the-users-own-words.md), section 1).

## The mechanism

`ONEDATA_MCP_SMALL_MODEL_GATES=CompleteOwnFile=true,UnquoteRuleValues=true`, the form of the kubelet's `--feature-gates`. The table is in `onedata_mcp/small_model_gates.py`:

| Gate | What it changes | What it is for | Default | Finding |
|---|---|---|---|---|
| `CompleteOwnFile` | a second `create_file` adds the missing end to a file the same session wrote | a tool-call format that loses a content's last newline; a file made empty first | off | M-130 |
| `UnquoteRuleValues` | `add_file_qos_requirement` leaves out the quotes around a label's value, or a provider's id or name, in a rule | a model that writes the quotes again when told not to | off | M-152, M-157 |
| `NameDirectoryFiles` | `set_file_metadata` on a directory counts the files in it, which were not set, and names up to ten by their paths | a model that stops or asks when told that only the directory was set | off | M-195 |
| `CorrectCopyCount` | `add_file_qos_requirement` answers a rule that counts the copies under a made-up name (`providerCount>=2`, `num_copies>=2`) with the corrected call | a model that repeats such a rule when the refusal names the operators | off | M-215 |

- **Read when a tool runs,** not at import, as the other settings are.
- **A mistake stops the server at start:** an unknown name, no value, a value other than `true` or `false`, a gate that is both. All mistakes at once, and the known gates: "ONEDATA_MCP_SMALL_MODEL_GATES: 'CompleteFile' is no gate. It is a comma-separated list of \<gate>=true or \<gate>=false, such as CompleteOwnFile=true. The gates are: CompleteOwnFile, UnquoteRuleValues, NameDirectoryFiles, CorrectCopyCount." `1` and `True` are refused too.
- **The start log says which are on:** "Small-model gates on: CompleteOwnFile, UnquoteRuleValues", or "none".
- **Not the preview flag,** whose features are not finished, **and not a maturity tier.** A tool's tier is that of its default behaviour, the gates off.
- **A model is never told of a gate.** What it reads of a tool is the same either way.

## Which gates for which model

"Full trials" are PPAM's A4 (a copy written back) and A5 and P3 (rules). In design/48's measurement, "the final one" below, both behaviours were always on: M-130 in every tree, M-152 from batch 18. On earlier servers, PPAM's included, more first writes were short: `download_file` stated the final newline after the content (M-131), or not at all.

`NameDirectoryFiles` and `CorrectCopyCount` have tables of their own, in the next section.

| Model | `CompleteOwnFile` | `UnquoteRuleValues` | Evidence |
|---|---|---|---|
| Qwen3.6-35B-A3B | **on** | off | Full trials: drawn in 2 of 3 A4 trials of the final measurement, both copies exact. Before it 34 of 40 first writes were short; in 10 of those trials the second write was refused, and the copy stayed short |
| LFM3-1.7B | on | may be tried | `CompleteOwnFile`: 1 of 8 A4 trials of the final measurement, a file made empty and then filled; the other seven first writes were whole. On earlier servers 13 of 16 were short. `UnquoteRuleValues`: **never seen to help in a full trial.** The only model of 23 configs that ever quoted a label's value, in one trial, before the behaviour existed; it quoted a provider's id or name in five, once with nothing else wrong (M-157, design/50). In next messages the loop ends, with a rule for one copy where two were asked for (design/47) |
| Qwen4-35B-A3B | off | off | **No help** (2026-12-26, `table-qwen4-gates`): 1 of 8 A4 copies exact, against 0 of 8 with the gate off, after 4 to 11 writes in each trial and up to 109,000 input tokens. The note asked for one more newline in the content, and this model's tool-call format never lets a last newline through. Since then the first write can say it (`ends_with_newline`, M-160, design/51), gate or no gate: 10 of 10 on a simulated server. Before the behaviour existed 40 of 40 first writes were short |
| Granite 4.2 8B | may be tried | off | **Never seen to help in a full trial:** 8 of 8 first writes were whole in the final measurement, though 15 of 24 were short on earlier servers. In next messages after a short copy it mends it in 22 of 48 |
| Bielik-11B v3.2 | off | off | **No help:** its second write is another content, refused either way (46 of the 48 stored ones of that kind are its), and it has written no copy that lacked only its newline |
| Ministral-3-8B, Gemma 4 E4B, Gemma 4 31B, GLM-5.3-Flash, DeepSeek V4.1-Flash | off | off | Nothing to mend in the final measurement: every first write of A4 was whole, no quotes. On earlier servers 3 of Ministral's 24 were short, and none of the others' |

No other config was measured with either; of those, Nanbeige (4 of 35) and GLM-4.7 (2 of 16) wrote short copies on earlier servers. Few trials stand behind each "on": 2 of 3 and 1 of 8.

## The two of 2026-12-27: help for some, harm for one

Both were built for every model first. One small model lost by each, so they are gates, off by default (design/67). The numbers in the two tables are of a simulated federation, with the behaviour on and off; the live trials are below them. No other model was measured.

**`NameDirectoryFiles`**

| Model | Gate | On, and off |
|---|---|---|
| Gemma 4 E4B | may be tried | **The only evidence for it:** files tagged that have metadata already, 8 of 8 against 2 of 4. The directory itself meant: its files left alone in 20 of 20 |
| Bielik-11B v3.2 | off, or to save tokens | Every file under a directory tagged: 8 of 10 against 7 of 10. One task of the two took 34,000 prompt tokens a trial against 79,000. The directory itself meant: 3 of 3. Live: below |
| Ministral-3-8B | off | Right either way: files 8 of 8 against 4 of 4, the directory 20 of 20 against 10 of 10 |
| **LFM3-1.7B** | **never** | Told to tag the directory and leave its files alone, it tagged them too in **2 of 20, against none of 10.** Files right either way |

**`CorrectCopyCount`**, two copies asked for by a label, the first rule with a made-up count:

| Model | Gate | The rule added, on and off |
|---|---|---|
| Bielik-11B v3.2 | may be tried | 4 of 4 against none of 4, all circled |
| LFM3-1.7B | may be tried | 8 of 8 against 2 of 4 |
| Gemma 4 E4B | may be tried | 5 of 8 against none of 4. In two of the other three it said that the rule was added, and it was not; without the gate it never said so |
| **Ministral-3-8B** | **never** | **4 of 8 against 4 of 4.** With a value in quotes beside the count it circled in 4 of 4 |

A storage that no label names, asked for in such a rule: no rule was added by Ministral, LFM3 or Gemma E4B, 24 of 24 with the behaviour on. Bielik added one in 1 of 3, a copy at each of two sites, with one more sentence (M-196) beside it.

**Live, on the validation federation, 2026-12-28: no gain shown, and no harm. Both stay off.**

| Gate | Trials | With it | Without it |
|---|---|---|---|
| `NameDirectoryFiles` | Bielik, metadata on every file of a directory: all files right | 11 of 16 | 10 of 16 |
| | of these PP-A1 | 6 of 8 | 8 of 8 |
| | of these PP-A2 | 5 of 8 | 2 of 8 |
| `CorrectCopyCount` | Gemma 4 E4B and LFM3, the trials that met such a rule: right | 8 of 8 | 4 of 5 |

- **PP-A2 gains three trials and PP-A1 loses two,** which eight trials each can do by chance.
- **Few trials meet a made-up count,** 13 in all, and most are right without the gate.

- **Off is what was there before:** the same text and the same requests. The files are looked at only with `NameDirectoryFiles` on, one listing more after the write, at most 5 seconds.
- **No gate changes another's answer.** Each is tested alone and with all on. `CorrectCopyCount` and `UnquoteRuleValues` meet in one rule, `providerCount>=2 & geo='EU'`: it is refused with the corrected call, both on, and `geo='EU'` alone is then made. That Ministral would get out of its loop so is likely and not tried.
- **What is no gate:** a refusal in front of a directory (M-213). LFM3 changed files against the user's word in 9 of 24, and it helped one model only.

## `CompleteOwnFile` off

**A second `create_file` for a path that exists is refused, whoever wrote the file,** in the words from before M-130: "File … already exists". (Since 2026-12-26 the refusal says who made the file: M-177, design/60.) Nothing is read back, and nothing is ever written to a file that exists. So a file made empty first stays empty, as one of LFM3's would have.

**The note on a copy that lost its last newline** keeps the fact and drops the instruction, which would now be refused:

| Gate | `differs` |
|---|---|
| on, until 2026-12-26 | "These 18 bytes are the content of /…/data.csv without its last newline (19 bytes). The last newline was lost, as it easily is in the tool-call format. To make the copy exact, call create_file again with the same path and the content with one more newline at its end: it adds what is missing." |
| on, since then (M-160, design/51) | "These 18 bytes are the content of /…/data.csv without its last newline (19 bytes): the copy is not exact. The last newline was lost, as it easily is in the tool-call format. To make the copy exact, call create_file again with the same path and content and ends_with_newline=true: the server adds it." When the same content comes again, it asks for the user to be told, as off |
| off | "These 18 bytes are the content of /…/data.csv without its last newline (19 bytes): the copy is not exact. The last newline was lost, as it easily is in the tool-call format. It cannot be added to this file. Go on with the rest of the task; in your final answer, tell the user that the copy lacks the last newline of the original." |

**Why it asks for the user to be told.** In 26 stored trials from before M-130 a model saw from the answer's size and final-newline field that its copy was short, sent the content again and was refused. Qwen4 then told the user in 16 of 16; Qwen3.6 said "done", or nothing, in 10 of 10. The first form of the text gave the fact alone, and "create_file only makes new files, and refuses a path where one exists." The coordinator probed it and others, from the short write to the final answer:

| The user is told, gate off | Qwen3.6 | Bielik | Gemma 4 31B |
|---|---|---|---|
| no note | 0 of 10 | 0 of 10 | 0 of 10 |
| the fact alone (the first form) | 0 of 10 | 0 of 10, 2 of them looped | 0 of 10 |
| … and "Say so when you report the copy." | 15 of 26 | 4 of 10 | 0 of 10 |
| the fact in short, and the instruction at the end | 5 of 10 | 7 of 10, but 4 lost the metadata | 0 of 10 |
| the note with "Say so …", and the refusal of a second write explains too | 8 of 10 | 1 of 10 | 0 of 10 |
| … and "Finish the task, and say in your final answer …" | 5 of 16 | 4 of 12 | 0 of 10 |
| **as built** | **10 of 16** | **5 of 12** | 0 of 10 |

- **Limits:** a simulated server, one brief, the first write given. "Told" is found by words in the answer, not read by hand. The brief asks to report 'done', and Gemma does so to the letter; it never lost the newline itself in a stored trial. "Say so …" and the text as built are too close to tell apart by these counts.
- **`delete_file` on offer,** which PP-A4 does not have. With "Finish the task" Qwen3.6 deleted its copy in 9 of 10: written again exactly in 7, short in 1, and in 1 not at all, so that no copy was left. As built it did so in 1 of 10, and told the user in 6; Bielik in none of 8. So it says "Go on with the rest of the task".
- **A second write,** which is refused: Qwen3.6 tried one in 8 of 10 with no note and in 2 of 16 as built.
- **With no note** GLM-5.3 sent the content again in 10 of 10, and wrote a file at another path in 5 of 10. Its runs with the texts, and Qwen3.8's, had not ended when this was written.

**The refusal of the second write stays plain.** Explaining it there cost Bielik more than it gave: 1 of 10 told, from 4.

**`unchanged` cannot arise.** It answers a second write of what the file holds already, and that is refused. Its facts, the size and whether there is a final newline, are in the first answer.

## `UnquoteRuleValues` off

After Onedata's `400 invalidQosExpression`, under the conditions M-152 has (the quotes around values are all that is wrong, and Onedata, asked to evaluate the rule without them, matches storages enough), the rule is not made and the refusal says:

> No QoS requirement was added. Onedata could not read this QoS expression: a value is written without quotes. Corrected, the call is: expression="geo=EU", replicas_num=2.

It is M-127's form. The number of copies is the call's own, 1 when it was left out. Where the conditions do not hold, both settings give the refusal they gave. **Since 2026-12-26 the same holds for a provider's id or name in quotes** (M-157, design/50), which was refused before as no provider. **Probed before M-152 was built,** in one conversation of LFM3, for two copies: the next call is right in 7 of 16 (from 0 of 16 with the refusal that names the operators), and has the quotes again in 8.

## The validation harness

- **A config names its gates:** `gates = ["CompleteOwnFile"]` under `[models.<name>]`. Without the key none is on, whatever the environment says. An unknown name is refused.
- **For that model's trials only.** The models of a run share one process, so `RecordingApp` sets the trial's gates around each call (`HOST_GATES`). A server in its own process (`mcp_http`, a checkout's) is started with `--gates`, refuses to serve unless its own reading is what was asked, and publishes it.
- **A checkout from before the gates** would ignore the variable: a config that names a gate is refused there before any trial.
- **Every trial's record** has `small_model_gates`: the gates that were on, `[]` for none, `null` for a server without gates. All records stored so far read as `null`: their server did what its commit did.
- **An `onedata_mcp/` tree no longer says alone what a server did.** The reports that put records together by tree (`phaseb`, `phasec`) do not look at the gates.
- **A resume is refused** when a config's valid records ran under other gates, a server without gates included: a run stored before this change is not resumed on this server, in process, but on its own checkout. `run.json` has each config's gates, for each pass.
- **To compare on and off,** use two configs, each with a name and a space of its own.
- **Readers:** none changed, so no stored verdict moves. PP-A4 is judged by what the file holds at the end; PP-A5 and PP-P3 count a rule only when a call made it. Both are tested with each setting.
- **Surfaces:** none moves.

## Other behaviours of batches 12 to 18

Looked at against the same idea, none changed. These act on the caller's behalf; the rest of those batches answer more fully or refuse.

| Behaviour | A gate? |
|---|---|
| a provider's name read as its id (M-114, M-132) | No: for all models (the operator). It is one provider's exact name, the definition says so, and the answer does |
| a miscopied file id read as the one it must be (M-143) | No: it carries its length and a checksum, only tools that read use it, a tool that writes names the file and does nothing; the answer says so. A caller that copies rightly never meets it |
| a requirement's id without its ending (M-145) | No, for the same reasons; the ending is that of one of the user's spaces. Not probed and not drawn in a trial |
| a `prefix` that is the listed directory's whole path read as none (M-126) | The nearest to one: a caller who meant it literally, asking whether a subdirectory of that very path is there, gets the directory's files. Not now: only a listing, `read_as` says it, and no trial has drawn the harm |
| a page token `"null"`, `"None"` or empty read as no token (M-134) | No: no page has such a token, so nothing else can be meant |
| `["all"]` read as every metadata type (M-142) | No: it has one meaning |
| the space taken from `file`'s path when `space_id` is left out (M-144) | No: the definition says so |
| a read that got no answer made once more (M-141) | No: it is about the network, not the model; the same request, and only one that reads |

**The line drawn:** a gate is for a behaviour that changes the federation in a way the call did not say, or that may be wrong for a model that meant what it sent. M-130 and M-152 are of the first kind. So is a name read as an id by a tool that writes, which is on for all by decision. Since 2026-12-27 it is also for an answer by which some models gain and one is shown to lose (M-195, M-215); what no model gains by, or what harms more than it helps, is left out.

## Still to probe

1. **`differs`, off,** on the other models whose copies were short, Granite 4.2 and LFM3, and on a strong one (GLM and Qwen3.8 are running).
2. **The same with another brief,** one that does not ask for the word 'done'.
3. **The quotes, off,** on another conversation of LFM3's: 8 of its 9 `geo='EU'` calls left `replicas_num` out, so the refusal shows them `replicas_num=1` where the task asks for two. A full trial on LFM3, the gate off and on, follows.

## Re-check

By design/10 ("Staying stable"): the default answers of two stable tools changed in the wording of a hint and the shape of a result, so their scenarios are owed at K=3 on `haiku-low` and `bielik`, with no gate:

- `create_file`: CDo (its scenario by design/16), PP-A4, PP-A5;
- `add_file_qos_requirement`: ST1, PP-A5, PP-P3.

Neither of the two models is known to draw the texts. Watch for a final answer about the newline where the rest of the task was left undone. What would show them is PP-A4 on `qwen36` at K=8, with the gate and without; and PP-A5 and PP-P3 on `lfm3` at K=8, each way. design/48's figures are for both behaviours on: without `CompleteOwnFile` its three completed copies would have stayed as they were first written.

`make valfed-files-live` has the live test of both settings of `CompleteOwnFile` (`test/live/test_files_live.py`).
