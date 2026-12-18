# PPAM's K=8 record, read again with ground truth (2026-12-17)

These findings concern the paper's cleaned numbers (`research/k8-headline-2026-05-03.md`: 926 measured, 946 after the parser-bug layer, 956 after the deployment lift). They are for the operator. They came up while validating the port of PPAM's scenarios to the validation federation (design/21, "Validating the port").

The source is the stored run `20260503T002305_k8` (1008 records with PPAM's rescore sidecars). The tools are `make k2val-ppam-replay` and direct reads of the records. Nothing was re-run.

## D1: 17 of its 18 parser-bug lifts are not right answers

- **The rescore never judged D1.** PPAM's offline rescore (`benchmark/rescore.py`) replays D1 with an empty spaces snapshot and stubs out the live listing. With no space to check, its D1 oracle passes any answer, so every measured D1 FAIL "lifted" (18 trials).
- **Read against ground truth, they fail.** Each answer was read against the spaces its agent had itself listed (`list_user_spaces`), matching each space by its whole name and then the first count on its line. Only GLM #4 is right. The other 17:
  - Devstral #1–#5, #7 leave spaces out;
  - Granite #0, #1, #6 and #7 leave out `ppam_2026_mcp_tests_qwq_32b`;
  - Granite #2–#5 write `ppam_20_26_…` for `ppam_2026_…`;
  - GLM #3 gives "Unknown" for several counts; GLM #5 leaves spaces out; GLM #7 gives `IagosSpace` and `MilosSpace` 5 providers where they have 3.
- **The cut listings only lean towards a pass.** 96 of the stored listings are cut at the 8 KiB result cap, so this check sees fewer spaces than PPAM's did, and can only be more lenient. D1 is then 39 of 56, not 56.
- **The cleaned headline loses those 17 trials:** 939 of 1008, not 956.
- **PPAM's final parser cannot score D1 at all.** Its case-insensitive `extract_int` (the "case-sensitivity" fix of 2026-05-03) finds `test` inside `CloudSKTest`, which every answer lists first. So every D1 answer fails under PPAM's own final oracle, the 38 measured passes too. The rescore hid this as well.

## A2 and A3: 16 failures are correct actions

The model set the metadata with `metadata_type: "custom"` in 16 trials: A2, Devstral 2, GLM 2 and Qwen3.6 2; A3, DeepSeek 2, Devstral 3 and Granite 5.

- **The server accepts it.** Its description, and its code at the snapshot, map that alias to `json`.
- **The metadata was set.** The federation axis passed in every one of the 16.
- **The oracle rejected the alias.** PPAM's `_has_metadata_set_with` accepts `metadata_type` `json` or none, so the oracle failed them.

`research/k8-model-failures-detail-2026-05-03.md` puts these down to the model leaving out the metadata step.

## P1: Granite's 8 of 8 failures are a parser miss

Each answer names both providers with U+2011 non-breaking hyphens (`Cloud‑SK`, `cloud‑pl`). PPAM's check is an ASCII substring match, which does not find them.

- **Not a geography gap.** The notes call it a "provider-geography knowledge gap", but the oracle never checked the EU claim, only the two names.
- **The answers are still wrong.** Seven of the eight give each provider 50% of the blocks, and one gives 100%. The oracle does not check percentages either.

## P4: the failure notes print the rescore's diagnosis

`research/k8-model-failures-detail-2026-05-03.md` prints `oracle_diagnosis_v2`. For GLM's and Granite's P4 failures that reads "captured_transfer_id missing — pre-stage failed", because the rescore had no transfer id. The trials themselves failed on the model: their original diagnoses read "answer doesn't contain captured transferId", with "no get_transfer call" in three of the four.

## The corrected layer

The operator decided on 2026-12-17 to keep PPAM's oracles unchanged in PPAM's layers, and to report fixes as a separate, labelled corrected layer (design/21, "The corrected layer"):

- hyphens read as ASCII;
- D1's spaces matched by whole name;
- the `custom` alias accepted.

On 2026-12-18, after the PPAM re-run's small-model runs, the operator added three more (design/21; findings log M-84, M-85):

- A3's and A4's metadata set by the id that the move or create of the right file returned;
- A1's count read from the brief's `tagged=<N>`, or else past years, dates and times;
- P3's requirement met only by a rule-adding call that succeeded, and a rule the fixture did not make.

`make k2val-ppam-replay` gives PPAM's run in that layer: 950 of 1008 with PPAM's final parsers, and 960 with PPAM's own deployment-artefact lift, against the paper's cleaned 956. Per scenario the fixes move:

- D1 from 0 to 39;
- A2 from 42 to 48;
- A3 from 46 to 55;
- P1 from 48 to 56.

With the first three fixes, DeepSeek's A1 #4 stayed a FAIL, the final parser's date misreading being none of them. Devstral's A2 #5 cannot be placed from the record.

**With the fixes of 2026-12-18** (`make k2val-ppam-replay`, run again 2026-12-18 from the branch that adds them): 951 of 1008, and 961 with PPAM's deployment-artefact lift. Three trials move. DeepSeek A1 #4 (the date) and DeepSeek A3 #5 (the id the move returned, with `custom`) now pass. GLM P3 #4 now fails: its one rule with PPAM's EU tokens was refused (`400`, an invalid expression), and the rule it then added named a third provider. Per scenario, A1 moves from 51 to 52 (54 to 55 with the lift), A3 from 55 to 56, and P3 from 49 to 48 (50 to 49 with the lift). PPAM's own layers do not move.

**With the fix of phase A** (operator, 2026-12-18; design/21, "The corrected layer"; M-90): P6's files are also read from the answer's last list that holds a path. The replay run again from the branch that adds it: 952 of 1008, and 962 with PPAM's deployment-artefact lift. One trial moves: Qwen3.6 P6 #0, whose first list gives every file with its replica count and whose final list is right; P6 from 53 to 54. Beside the corrected layer the replay now counts the A5 and P3 PASSes that added no rule the federation can meet (a rule with `geo=EU`, or with one provider, for two copies): 71 of the corrected layer's 97. PPAM's own layers do not move.

On the validation federation the port keeps PPAM's oracles in PPAM's layers. Each trial carries flags: `ppam_metadata_alias_custom` and `ppam_typographic_hyphen` on the trial, and `space_name_overlap` in the fixture's facts. The corrected layer is the report's second table.
