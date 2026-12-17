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

## What it does not change

The port keeps PPAM's oracles as they are (design/21), so a run of the PP scenarios reproduces these behaviours on the validation federation. They are flagged in each trial: `ppam_metadata_alias_custom` and `ppam_typographic_hyphen`, and `space_name_overlap` in the fixture's facts. Whether any of them becomes a reader fix in the report's layer 2 is the operator's decision.
