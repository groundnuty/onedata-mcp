# Two things the server does better than the model: cut a text, and end it with a newline

Status: built 2026-12-26 on `feat/first-characters`: M-159, `download_file`'s `first_characters`, and M-160, `create_file`'s `ends_with_newline`. Both tools are stable, and the published definition of each changes by one optional input. Unit tests; the inputs were probed on a simulated server; no live run, no trial: NOT VERIFIED.

# M-159. `first_characters`

## The finding

PPAM's D3 asks for a file's size and "the first 50 characters of its content". The file has 57, in 3 lines. `download_file` gives the content whole, and the model has to count.

- **Bielik** stops at the first line break: 0 of 8 in the closing table, and 66 of its 67 D3 trials that ran, in the store, have the wrong start.
- **Granite 4.2 8B** counts in its reasoning until its 16,000 tokens are gone: 2 of 8 without an answer.
- **Gemma 4 31B** gave exactly 50 characters in 7 of 12 replays, and more in 5.

Other forms of the same content did not help (C-130, batch 14).

## The probe

A simulated server, from the task's first message, 12 trials each. Right means the 50 characters and no more:

| | today | the input | the input, the content also on one line | **the input and the note** |
|---|---|---|---|---|
| Bielik | 0 | 1 | 0 | **10** |
| Gemma 4 31B | 7 | 12 | 12 | **12** |

Both used the input in 12 of 12. So the cut alone is enough for Gemma and not for Bielik, which stops at a line break of the cut text, too, until it is told that there are three lines and that all of it is to be given.

## With a longer list on offer: tried, and left (M-225, 2026-12-27)

With 23 tools on offer Bielik used the input in 3 of 4 live trials of D3, with 25 in 2 of 12. Each time it was right with it and gave the first line without it. LFM3 went from 2 of 4 to none of 8, and is right all the same. Ministral and Gemma E4B use it every time. The definition is the same, so it is taken for one more case of what a longer list does to weak models (design/62).

So the answer without the input was made to point to it, where a text has several lines. From that first call, with other texts, names and numbers in each trial, 12 each on Bielik:

| The answer | exactly the characters asked for | tokens a trial |
|---|---|---|
| as it is | 1 of 12 | 11,300 |
| and `"note": "The text has 57 characters in 3 lines. Its first n characters: first_characters=n."` | 1 of 12 | 11,300 |
| and `"lines": 3` before the content | 1 of 12 | 11,300 |

**It is the same trial each time, and the only one that called again.** The others count for themselves, and give the first line, the first two, or all of it. Here the shown call ends nothing, since nothing has failed: the model has the text, and takes the task for done. No harm cells were run, and nothing was built.

## What was built

`first_characters`, an optional integer: "(Optional) Return only this many characters from the start of the text. The server counts them, line breaks included." The property is published as it was probed: no null, no default, no bound. The tool's description is unchanged, as in the probe.

The answer is `size_bytes`, `content`, `note`, in this order. `size_bytes` is the whole file's. `ends_with_newline` is left out, since beside a cut it would be read of the cut, and so is `content_type`. For D3's file:

| `first_characters` | `note` |
|---|---|
| 50 | content is exactly the first 50 characters of the text, in 3 lines. Give all of it. |
| 5 | content is exactly the first 5 characters of the text. Give all of it. |
| 12 | content is exactly the first 12 characters of the text, the line break at the end included. Give all of it. |
| 1 | content is exactly the first character of the text. |
| 57 | The text has exactly 57 characters; content is all of it, in 3 lines, the line break at the end included. Give all of it. |
| 100 | The text has only 57 characters; content is all of it, in 3 lines, the line break at the end included. Give all of it. |

Only the first form was probed. An empty file: "The file is empty: it has no characters."

- **Characters** are Unicode's, as Python counts them, never half of one. A CRLF is two. Lines are counted by the line feed; a break at the end begins no further line.
- **What is not text.** Without the input the tool decodes any bytes as UTF-8 and puts U+FFFD where that fails, and says nothing of it. With the input, bytes that are not UTF-8, or hold a NUL, are said to be none: "The file is not text, or not in UTF-8, so its first 50 characters cannot be told. content shows its bytes from the start as if they were UTF-8 text: do not give it as the file's text." The content is the start of what the tool gives today, so the head of a file in Latin-1 can still be read.
- **Values.** A number given as text is read as one, as everywhere here; null, or the text `null`, is no input (M-134). Zero, a negative number, a fraction, a word or a truth value is refused before any request, with the call: "first_characters must be a whole number, 1 or more (got 0). For the whole text leave it out: file_id_or_path="…"." With a number in the value (`-50`, `50 characters`): "For the first 50 characters, the call is: file_id_or_path="…", first_characters=50." No number is made up.

## What is read

At most four bytes for each character asked for, and at least 8 KiB. A file no larger than that is read whole, with the request the tool always made. Of a larger one the start is asked for by `Range`, which the Oneprovider API documents for this request, and the file's size is taken from the answer (`Content-Range`), not from the attributes. An answer with the whole file is taken as that; one that is no such part, or does not tell the size, is followed by a plain read. A character cut in two by the end of the part is left out.

- **The 5 MB limit stays,** with its refusal. The part would allow larger files; that is another change.
- **Of a file read in part, only the part is known to be text.** A file whose first 8 KiB are text and whose rest is not is cut like a text.
- **NOT VERIFIED:** `Range` against a provider. `test/live/test_files_live.py` has a test of it, which has not been run.

## What the session remembers

M-86's `differs` compares what `create_file` writes with the size and hash of what `download_file` gave. With the input these are kept only when the content given is the whole file. A cut one kept would do harm both ways: a copy that lost its last newline would count as exact, since a cut just before it has the same bytes; and the first line of a file, written elsewhere without its line break, would be called a copy that lost it.

# M-160. `ends_with_newline`

## The finding

In the tool-call format of several models a content's last newline is lost before the call arrives (M-148). `create_file` says so in `differs`, and with the gate `CompleteOwnFile` on (design/49) it asked for "the content with one more newline at its end". Qwen4-35B-A3B cannot send that: the newline is lost again, however often it is asked for.

| PP-A4 on Qwen4, 8 trials each | exact copies | writes per trial |
|---|---|---|
| gate off (`table-qwen4`) | 0 | 1, once 2 |
| gate on (`table-qwen4-gates`) | 1 | 4 to 11; the longest took 109,000 input tokens |

## The probe

The whole task on a simulated server, 10 trials each, copies whose content is exact:

| | today, gate off | with the input, gate off | with the input, gate on |
|---|---|---|---|
| Qwen4 | 0 | **10** | 10 |
| Qwen3.6 | 8 | 8 | 10 |
| GLM-5.3 | 10 | 10 | 10 |
| Gemma 4 31B | 10 | 10 | 10 |
| Bielik | 0 | 0 | 0 |

- **Qwen4** said it in its first write in every trial with the input, and wrote once. Qwen3.6 said it there in 7 and 9 of 10, GLM-5.3 in 8 and 8, Gemma in none, Bielik in all.
- **Bielik** writes made-up content before it reads the source; that is another problem (C-130).
- **The gate's new text was not tested by this.** In the last column no trial of any model made a second write, so no model was shown the note that asks for one. Qwen3.6's 10 are the input's, in 9 first writes, and a content that came whole.

## What was built

`create_file` takes `ends_with_newline`, an optional boolean: "(Optional) true: the file must end with a newline. The server adds it if the content came without it, as the last newline is easily lost in a tool call. For a copy: as download_file gives it." It is published as it was probed, with no null and no default. The tool's description is unchanged.

**Since design/62** the last sentence is "Only for a copy: as download_file gives it. Leave it out for a new file.": models gave the input for new files too (M-194).

- **`true`, and the content does not end with a newline:** one is added. `size_bytes` and `ends_with_newline` are of what was written, and the answer ends with `note`: "The content came without its last newline; it was added, as ends_with_newline asked."
- **`true`, and it ends with one; `false`; or left out:** the content is written as it came, and the answer is as before. No newline is ever removed.
- **Which newline.** A line feed. Where every line break in the content is a CRLF, a CRLF: a copy of such a file is exact only then. A content that ends in a lone carriage return gets the line feed, which makes the CRLF whole that lost its second half.
- **An empty content stays empty,** and `note` says: "The content is empty, so no newline was added." A file made empty first is filled by a later call, for which it must be a beginning of what is sent then. An empty content that looks like a directory is refused as before.
- **Not behind a gate.** By design/49's line a gate is for what the call did not say, and this it says.
- **`differs` compares what was written,** the added newline included.

## With the gate `CompleteOwnFile`

**On,** `differs` ends: "… To make the copy exact, call create_file again with the same path and content and ends_with_newline=true: the server adds it." That call adds the one byte, and its answer has the `note` above. The content sent with its newline completes the file as before.

- **Asked for once.** When the same content comes again without its newline: "… the copy is not exact. The last newline does not get through in the content, so do not send it again. Go on with the rest of the task; in your final answer, tell the user that the copy lacks the last newline of the original." The call with the input still mends it afterwards.
- **An original that ends with two newlines,** copied with one: the input adds nothing to a content that ends with a newline, so there the note asks for one more in the content, as before.
- **`unchanged`** (the same short content again, where the server does not know the original) now says "make the same call with ends_with_newline=true, and the server adds it" in place of "send the content with one more newline at its end". It has no memory of having said so.

**Off, the default,** the texts are as they were, and a path that exists is refused with the input too.

# Both

## What moves

| Set | before | after |
|---|---|---|
| FILE_TOOLS (both inputs) | `114163cdf7819521116729a18a0b7d2be7ebba795b9b21c398543fbf460cdb5d` | `6107bc635d0c96c99695829b63a07faac863a26ace6c5bdbd7c71d10562bc681` |
| PPAM's D3 (`first_characters`) | `125bf373af87d8a349ab0a9ade3f355c36f30613fb0e7461eab8a7b1134b70e2` | `319b08bb33d91f24bb162a052023f5a9b8553c0d63ce3fb243138df3b703addf` |
| PPAM's A4 (both) | `6fafd978a99bc17f2994ee19664ee9a6c9656e8262e5f3d6f5769083a6695116` | `b86436f20a66fca542af3ebf61529014cae7e11f21777ac4cb004232a40d0103` |
| PPAM's A5 (`ends_with_newline`) | `33ab0d11f52840c7217f8a2cb9b4fb3ce00844cd1c0316766fe6a050fdfcabdf` | `4340c49dbc81b096a4e38150f2559094b1a47710b7f9e4388ebe912af942f8ff` |
| COPY_TOOLS (both) | `f4441c8ed9cc5fe5eee5a6fee33f0018d4f8deb8483cc8862bbf4ead5ee2441a` | `0e0281b8fc383d929ae38d374b3dcaa0b809bd9423bea9470b018859ad4fe1a8` |
| the default list (both) | `abc69b89456478126761160cd1f5179eac77b3228462f34a0d08610bf9d4de27` | `4cb295e4b10130c1bd464dc8d91e9fc6155e4cb9ec5a7da2b29ae73cc49807f2` |

K1, K2, RC_TOOLS, RE_TOOLS, ST7_TOOLS and PPAM's other sets offer neither tool and are unchanged.

## Re-check

Each is an optional input whose omission keeps the old behaviour exactly, so both tools stay stable, and design/10 ("Staying stable", the operator's decision of 2026-12-17) asks for the scenarios that exercise them at K=8, on every config served then, in the next round:

- `download_file`: PP-D3 and PP-A4;
- `create_file`: CDo (its scenario by design/16), PP-A4 and PP-A5.

The gate's changed texts are no part of a tool's tier (design/10), and are owed a trial that draws them: PP-A4 with the gate on, on a model that does not use the input in its first write.

Watch for:
- **PP-D3:** the note given as part of the answer, and Granite, which was not probed.
- **PP-A4, `first_characters` used in a copy.** The model then has a part of the file, and `create_file` says nothing of it.
- **PP-A4, `ends_with_newline` true for an original without one.** The server does what the call says. The original of PP-A4 has one, so that scenario cannot show it.
- **PP-A5:** `true` for the content `placeholder`, which would make another file than the brief asks for.
- **A number the task did not give,** set where the whole content was wanted.
