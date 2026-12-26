# The first characters of a text, cut by the server

Status: built 2026-12-26 on `feat/first-characters`: M-159, `download_file` (stable). Unit tests; the wording was probed; no live run, no trial: NOT VERIFIED. The tool's published definition changes by one optional input.

## The finding

PPAM's D3 asks for a file's size and "the first 50 characters of its content". The file has 57, in 3 lines. `download_file` gives the content whole, and the model has to count.

- **Bielik** stops at the first line break: 0 of 8 in the closing table, and 66 of its 67 judged D3 trials in the store have the wrong start.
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
- **NOT VERIFIED:** `Range` against a provider. A live test was added (`test/live/test_files_live.py`) and has not been run.

## What the session remembers

M-86's `differs` compares what `create_file` writes with the size and hash of what `download_file` gave. With the input these are kept only when the content given is the whole file. A cut one kept would do harm both ways: a copy that lost its last newline would count as exact, since a cut just before it has the same bytes; and the first line of a file, written elsewhere without its line break, would be called a copy that lost it.

## What moves

| Set | before | after |
|---|---|---|
| FILE_TOOLS | `114163cdf7819521116729a18a0b7d2be7ebba795b9b21c398543fbf460cdb5d` | `a651cf58059e622f42eb0f940f1c88f7790253991b3e0371f192694c8e04675b` |
| PPAM's D3 | `125bf373af87d8a349ab0a9ade3f355c36f30613fb0e7461eab8a7b1134b70e2` | `319b08bb33d91f24bb162a052023f5a9b8553c0d63ce3fb243138df3b703addf` |
| PPAM's A4 | `6fafd978a99bc17f2994ee19664ee9a6c9656e8262e5f3d6f5769083a6695116` | `673e483bf7b339f56f9d2d9066a5f842088a49babceb417db62cb65eaab52bc9` |
| COPY_TOOLS | `f4441c8ed9cc5fe5eee5a6fee33f0018d4f8deb8483cc8862bbf4ead5ee2441a` | `2b8d10215a580e9f6996b229245ac93c308ca0f7a90daa565d5243916c9621a1` |
| the default list | `abc69b89456478126761160cd1f5179eac77b3228462f34a0d08610bf9d4de27` | `49dfa9d291ec5b340a19d7b85137f9b516a8ebb924e2b98fdc2109acd9a05687` |

K1, K2, RC_TOOLS, RE_TOOLS, ST7_TOOLS and PPAM's other sets do not offer the tool and are unchanged.

## Re-check

An optional input whose omission keeps the old behaviour exactly: `download_file` stays stable, and design/10 ("Staying stable", the operator's decision of 2026-12-17) asks for the scenarios that exercise it at K=8, on every config served then, in the next round. These are PP-D3 and PP-A4. The scenarios of FILE_TOOLS and COPY_TOOLS offer it and do not ask for it.

Watch for:
- **PP-A4:** the input used in a copy. The model then has a part of the file, and `create_file` says nothing of it.
- **PP-D3:** the note given as part of the answer, and Granite, which was not probed.
- **A number the task did not give,** set where the whole content was wanted.
