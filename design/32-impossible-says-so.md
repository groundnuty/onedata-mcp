# An `impossible` requirement says that waiting does not change it

Status: built 2026-12-22 on branch `feat/impossible-says-so`, in code, unit tests and records. No model was called, no federation was touched and no live test was run. The decisions are the coordinator's.

## Finding

M-119: in `s31-bielik-1` PP-P3, Bielik added only rules for 2 copies that could not be met and then read the file's QoS summary 31, 36 and 33 times, to the round cap (3 of 8 trials). The summary said `impossible` and not whether that would change.

## Change

1. `get_file_qos_summary` gains `note` when at least one listed requirement is `impossible`. With one of two:

   > 1 of the 2 requirements is impossible: too few of the space's storages match its expression for the copies it asks for. Waiting does not change this. A different requirement is evaluated on its own; this one stays impossible, and so does the file's status, until the space's storages change or it is removed.

   A single listed requirement reads "The requirement is impossible: …"; several impossible ones read "… requirements are impossible: for each, … these stay impossible, … or they are removed."

2. `add_file_qos_requirement`'s note on a rule that cannot be met (M-93) keeps its text and gains one sentence: "Each copy needs a different storage, and a storage counts only if it matches the whole expression."

Neither text names a tool, quotes an operator or gives an expression (M-118). No request is added: the count is taken from the summary's own statuses. The API functions the fixtures call are unchanged. No tool's name, description, input schema or annotations change, and the 23 surface sets of `make k2val-surfaces PANEL=1` hash as before. `onedata_mcp/` is tree `64b1f6759eb9d97042869338b2d2c8bf5ac24b69`.

## A correction to the planned text

The plan had the summary say that only a different requirement, or a change to the space's storages, changes this. A different requirement does not change an `impossible` one: each is evaluated on its own, and the file's status is `impossible` while any listed requirement is. The records show it: in trials #1, #2, #4 and #5 the summary read after the good rule still said `impossible`. As planned, the note would also have gone on asking for another rule after the good one was in place.

## What was checked

By reading op-worker at tag 25.0 and the Oneprovider swagger; none of it by a live test here.

- **`impossible`:** the swagger's `QosStatus`: "there are not enough storage backends matching the expression to meet the required number of replicas". op-worker: `qos_req:add_qos_entry_insecure` creates it so when `qos_expression:try_assigning_storages` finds fewer matching storages than `replicasNum`.
- **When it is evaluated again:** `qos_logic:reevaluate_all_impossible_qos_in_space`, called by `storage:set_qos_parameters` and `space_logic:on_space_supported`; and `qos_logic:handle_qos_entry_change`, when the requirement's record reaches another provider. No timer does: `qos_worker`'s periodic task retries failed files.
- **The file's status:** `qos_status:aggregate`, `impossible` over `pending` over `fulfilled`.
- **Distinct storages:** `try_assigning_storages` takes `replicasNum` of the matching storages, which hold no duplicate (ctool `14eb9ce`, `lists_utils`).
- **Per storage:** `qos_expression:filter_storages` applies each comparison to each storage's parameters and combines the sets. That `providerId` and `storageId` are such parameters was not read in source; it rests on Onedata finding 14 and on M-93's counts (one provider matches 1 storage, two joined by `&` match 0).

## Who reads these texts

`benchmark/k2val` reads M-93's note by its opening only (`ppam_oracles.UNMET_NOTE_OPENING`), which is unchanged. No oracle or reader reads the summary's `note`: ST3's and ST5's checks read `requirements`, and PPAM's oracles read the calls' arguments, the answer and the federation's state.

## Re-check

**Run in rounds 3, 4 and 7** (design/23, "Rounds 3 to 7"): Bielik read no summary again after the note in any of its 22 PP-P3 trials that saw it. Four of them had added no rule that can be met, as the three that looped had. This design's two texts were on together and are not told apart.

Bielik PP-P3 and PP-A5 in round 3's run. To read there:

- the summary reads in a trial after an `impossible` answer (31, 36 and 33 before), and whether another rule follows;
- whether rules are added again and again (M-105's loop), which "a different requirement" could invite;
- the rules on the file, not only the verdict: PP-P3 can pass with no rule that can be met (#0).

design/10 ("Staying stable") asks, for a change to a stable tool's result, for its scenarios on the smoke pair at K=3. Round 3 stands for it (the coordinator, 2026-12-22): its three configs run PP-P2, PP-P3 and PP-A5 at K=8, where the summary or the note is read.
