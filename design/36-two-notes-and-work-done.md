# Two result notes and a score for work done

Status: built 2026-12-23 on branch `feat/notes-and-work-done`, in code, unit tests and records. No model was called for the change and no federation was touched. The probes below were the coordinator's. The K=8 re-check ran in round 5, and again in round 7 ("Re-check").

## The two notes

Each is a small addition to a stable tool's result text. No name, description or schema changes, and the tool listing is the same as on master (hashed with the preview flag on, 31 tools).

1. **`list_space_transfers` given a `file`** (M-121). PP-P4 asks for the file's most recent transfer. Bielik-11B-v3.2 makes the right call and answers the second id: 4 of 8 in round 2 and in round 3; Gemma E4B once. The note now names the newest:

   > The transfers of `<path>`, newest first (the newest is `<id>`): 2 of the `<n>` transfers of this space read (waiting, ongoing and ended).

   Only where it is certain: more than one of the file's transfers, every transfer read (none unread, the read not cut at a bound) and no tie at the top (`scheduleTime`, else `startTime`). Nor is it named when a transfer of the file has no time, or when a listing ended early because the provider repeated its page token.

2. **`set_file_metadata` on a directory** (M-122). In PP-A1 Bielik sets the metadata on the directory, reads that it is not on the files, and stops. The note is now:

   > This is a directory: the metadata was set on the directory itself, not on the files in it. To set it on the files, set it on each file by its own path.

   **This reverses design/25's choice to name no step.** That note stated the fact and left the step to the model, since a model may mean the directory's own metadata. In A2 the fact was enough; in A1 it was not. The probe with a brief that does ask for the directory's own metadata is why the step is safe to name.

## Probes (2026-12-23)

Models were asked only for their next message, from stored conversations, with the result as served or with the new sentence. No tool ran.

| Question | Model | As served | With the sentence |
|---|---|---|---|
| PP-P4, the most recent transfer: right id | Bielik | 7 of 16 | 16 of 16 |
| the same | Gemma, GLM | not reported | 8 of 8 each |
| a brief asking for the oldest instead: right id | Bielik | 5 of 8 | 8 of 8 |
| PP-A1: goes on to tag all five files | Bielik | 0 of 16 | 16 of 16 |
| a brief asking for the directory's own metadata: finishes there | Bielik, Gemma, GLM | | each still finishes |

## Work done

PPAM's pass rule reads the answer, so some passes did not do the task. The PPAM, phase-B and phase-C reports gain one score, **Work done**. It is this harness's, beside PPAM's rule, which stays as decided; no existing layer, column or verdict changes.

A trial's work is done when:

- the corrected layer passes,
- the federation axis did not fail (a clean PP-P6 trial and a scenario without an axis record none),
- the rule it added can be met (PP-A5 and PP-P3; design/21 and design/33; since 2026-12-27 for PP-P3 also rules that together keep the file at two providers),
- in PP-A4, the copy is the source as the fixture made it (since design/46; no stored trial changed), and
- in PP-A1, successful `set_file_metadata` calls reached each file the brief names: the regular files under `a1/raw/` in the trial's own tree, each by its path or its id. The metadata's content is not checked, as PPAM's rule did not check it.

A trial whose record cannot tell (no oracle context, no calls, no tree, a target no tree places) is counted apart as unknown, never as done, and no difference is taken with an arm that has one. Phase C's `ppam` arm is read from a replay that keeps neither calls nor the federation axis, so its passes are unknown wherever either counts.

### On the stored records

| Run | Corrected | Work done | Passes not done |
|---|---|---|---|
| `ppam-snapshot-bielik` | 83 | 65 | A1 8, A4 3, A5 7 |
| `ppam-b2-bielik` | 121 | 106 | A1 6, A4 4, A5 5 |
| `ppam-b3-bielik` | 118 | 102 | A1 6, A4 4, A5 4, P3 2 |
| `ppam-b2-gemma-e4b` | 126 | 111 | A4 4, A5 5, P3 6 |
| `ppam-b2-granite` | 139 | 132 | A4 1, A5 4, P3 2 |
| `ppam-b2-qwen4` | 144 | 130 | A4 8, A5 6 |
| `ppam-b2-ministral` | 135 | 134 | A5 1 |
| `ppam-b2-haiku-low` | 135 | 129 | A5 5, P3 1 |
| `ppam-c-gemma` | 144 | 128 | A5 8, P3 8 |
| `ppam-b3-qwen38` | 142 | 140 | A5 1, P3 1 |
| `ppam-snapshot-sonnet56` | 144 | 134 | A5 8, P3 2 |
| `ppam-b3-sonnet56` | 144 | 130 | A5 8, P3 6 |

*P3 is counted here by the rule of the time. Since 2026-12-27 it is done, too, when the rules on its file together keep two copies (design/21, `p3_rules_together`): `ppam-b2-granite` would have 134 and `ppam-b3-qwen38` 141.*

Of 144 trials each; none unknown. The A4 passes not done are those whose federation axis failed. The A5 and P3 ones added no rule the federation could meet when they ran: the storages had no labels, so an attribute operand such as `geo=EU` matched none. That is the whole gap for Claude Sonnet; Bielik also joined the two provider ids with `&`, which no storage matches.

## Re-check

**Run in rounds 5 and 7** (design/23, "Rounds 3 to 7"). Bielik tagged every file in 16 of 16 PP-A1 and 16 of 16 PP-A2 trials. In PP-P4 it answered the newest in 12 of 12 trials whose note named it and in 1 of 4 whose note did not, because one or two other transfers of the space could not be read. PP-A3 and ST4 passed. Gemma passed throughout. As it was planned:

On the server with both sentences:

- Bielik on PP-A1, PP-A2, PP-A3, PP-P4 and ST4 at K=8. PP-A1: files tagged, not only the count (Work done). PP-A2: still tagged after the longer note. PP-A3: a file's metadata, where the note must not appear. PP-P4 and ST4: the id answered.
- A K=3 smoke of the same five on Gemma: both tools are stable, and a change of result text owes one (design/10, "Staying stable").

**Since (2026-12-24, M-121).** Given `file`, a detail read that failed by a timeout, a connection error, a 5xx or a 429 is
made once more after the scan, within the same 60 s, so one failed read need not withhold the newest. No text or surface
change; unit tests only. Bielik on PP-P4 and ST4 at K=8 (round 8, `r8-bielik`): 16 of 16 right, the newest named in 8 of 8
P4 trials. No transfer was left unread in any, so the second read was not seen at work (design/23, "Rounds 8 to 11").
