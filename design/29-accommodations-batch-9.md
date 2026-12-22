# Accommodations, batch 9: the QoS grammar's refusal, two input forms, the removal hint, ST4i and four readers

Status: built 2026-12-22 on branch `feat/accommodations-batch-9`, from master `c147d52` (#100, phase B close-out), merged with master `4e89a24` (#101, Gemma E4B classified) and `9c87b98` (#102, phase C's configs and plan; no reader, oracle or ledger touched), in code, unit tests and records. No model was called, no federation was started or touched, and no live test was run: every server change is to an input check or an error path, decided before any request or from Onedata's own answer, and pinned by unit tests on recorded values (M-111's against 25.0's recorded refusals). The external review is recorded below ("External review"). The last batch of phase B (design/23).

**The candidates** (the coordinator's brief, 2026-12-22): the cheap, structural ones left after round 2, batches 7 and 8 and the HPC models' phase A: M-111, M-112, M-113, M-115 and M-117, the four reader fixes of the Gemma E4B classification (design/20, the HPC four, Gemma E4B's decisions, 5) and a P5 corrected-layer candidate (design/21, Gemma E4B). The principle is design/10's "Aim": the server checks a fact, reads a harmless form, or takes a step; model-facing text stays minimal; no parameter is added; no result, refusal or description names another tool; nothing is remembered between calls (`research/mcp-design-insights.md`, sections 3.2, 3.5 and 3.11). Each heuristic is narrowed to the form the records show.

## The changes

| # | Finding | Tool or area, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-111 (C-147) | `add_file_qos_requirement`, stable | an expression 25.0's grammar refuses is refused before the rule is created, after the provider check, saying where the grammar stops and what it takes there, and that a word operator read into a value is no operator | input check | unchanged |
| 2 | M-115 (C-151) | `get_file_attributes`, `list_children`, `list_files_recursively`, stable | `attributes` given as one name or as names joined by commas is read as their list | input coercion | unchanged |
| 3 | M-117 (C-153) | `get_file_metadata`, stable | `custom` read as `json`, the setter's alias, and the type names in any case | input coercion | unchanged |
| 4 | M-112 (C-148) | `remove_qos_requirement`, stable | the not-found hint says "removed already" only for a value of the form of a QoS requirement id; for any other value, that no requirement ever had it | error hint | unchanged |
| 5 | M-113 (C-149) | ST4i's oracle (harness) | the required read accepts a listing given a file that returned the transfer's detail, as ST4's does | oracle | none |
| 6 | design/20 (Gemma E4B's decisions, 5) | the panel's deterministic readers (harness) | ST5's "both … fulfilled" and "Met at the same time: Yes"; ST2's "the number of copies … asks for is 2"; a Markdown-escaped underscore; a ready word in a statement of purpose (V6, V7) | reader | none |

Assessed, not built (section 7): the P5 corrected-layer candidate, which moves a right answer to FAIL. No tool is renamed, and no description, input schema or annotation changes (section "Surfaces"). Changes 1 to 4 change stable tools' behaviour (an input read, a refusal, a hint), so each owes a K=3 smoke (design/10, "Staying stable"); changes 2 to 4 are drawn only by the slips that prompted them, so on the smoke pair they are likely NOT VERIFIED and are measured on the configs that showed each failure ("Validation plan").

## 1. An expression 25.0's grammar refuses, refused with where it stops (M-111)

**The finding.** An invalid expression passes to the provider, whose `400 invalidQosExpression` comes back as it is: "syntax error before: "="" for `providerId=<id> AND geo=EU`, which points at the second `=`, not at `AND`, and names no operator. Bielik-11B resent it 34 times for each provider's id until the served context refused round 36 (`b7-bielik-a5` PP-A5 #7), and resent `providerId=<id> AND providerId=<id>` (two copies) at least six times to the same end in `b7-bielik-a5-2` PP-A5 #7 (below). Store-wide (both stores, read 2026-12-22) the raw 400 answered 194 calls in 36 trials of four families on the panel's federation: Bielik 155 calls in 6 trials (A5 and P3, the word `AND`, `providerId=<any>`), Ministral 26 in 18 (`providerId=*` on the PPAM snapshot's server, where it reached Onedata, and `OR`), Granite 9 in 9 (`OR`, `(…) OR (…)`, `&(…)`) and Nanbeige 4 in 3 (`OR`, `||`, `\|`); and in PPAM's own runs 18 calls of three more families (GLM-4.7-Flash, Qwen3.6, Granite-4.1). So the finding's "one family" (M-111's Decision) is four on the panel. Bielik is the one that resends: to the end of its served context or the round cap in four trials (both `b7` A5 #7, phase A's master P3 #7 and snapshot P3 #1). After one refusal Granite and Nanbeige wrote `|` in their next call (11 of the 11 trials that went on), and Ministral wrote `OR` again with the providers' names, which the provider check answered first.

**`b7-bielik-a5-2`** (PP-A5 at K=8 on Bielik, server `44f838d`, finished 00:17Z, a second draw for M-105): 7 PASS and 1 NO_RESULT. M-105's refusal was again not drawn: in every trial Bielik varied the expression after M-93's note instead of re-adding an identical rule (in #2 it walked through eight variants and ended on `providerId=<id>` with one copy, which was fulfilled). Trial #7 is M-111 exactly, and is this change's test case.

**The grammar, from Onedata's source.** 25.0 parses an expression when a requirement is added (`qos_middleware_plugin:data_spec/1` calls `qos_expression:parse/1` on the `expression` field): the scanner (`qos_expression_scanner.xrl`) reads the whole expression first, then the parser (`qos_expression_parser.yrl`). The scanner refuses a character no token starts with ("illegal characters"), and the parser the first token no valid expression continues with ("syntax error before: …"). A value may hold spaces and hyphens inside (`Middle = [\s-]`), so `<id> AND geo` is one value. The operators are the three characters `&`, `|` and `\`, of one precedence, grouping from the left.

**The check (`onedata_mcp/api/qos_expression.py`, `grammar_refusal`).** Batch 7's mirror of the scanner (its rules, longest match, the earlier rule on a tie) gives the tokens with their offsets, the whole expression first, as 25.0 scans it; a parser of the grammar's language then reads them left to right and stops at the first token no valid expression continues with. An LR parser and this one keep only prefixes of valid expressions, so both stop at the same token. The check refuses only there. It does not use `stored_form`'s refusals: a number with a fraction or an exponent, an operator between two bare words and a long expression are accepted here, as 25.0 accepts them. An expression that is empty or blank, one longer than 4,096 characters and one nested deeper than 64 brackets are not judged and go to the provider as before.

**The fact.** It opens as the tool's other refusals do, names no tool, and holds none of the words PPAM's readers take from an answer ("cannot", "transfer", "fulfilled", "conflict", "mutual", "exclusive", "incompatible", "done"; a test). Where the grammar stops, with the character's place, and what it takes there:

    No QoS requirement was added. Onedata's QoS grammar stops at '=', character 65 of the expression, where it takes one of the operators &, | and \, or the end of the expression. 'ac76d1873069fae136a2c734be3fac66ch3003 AND providerId' was read as one value, since a value may hold spaces, and AND is not an operator: the operators are the characters &, | and \.

(`b7-bielik-a5-2` PP-A5 #7's expression.) The last sentence is added only for the token the grammar read into: the value read just before the `=` or comparison sign it stopped at (as above), the token it stopped at ("'2 AND geo' was read as one token, since a key or a value may hold spaces, and AND is not an operator: …"; `(…) OR (…)` gives "OR is not an operator: …"), or the key it ended on where `=` is due; and only when that token holds `AND` or `OR` as a word in upper case, between space characters (U+00A0 is a key's or value's character), the forms the store shows. No other token is looked at, so `state=OR &`, which stops at its end, blames no `OR`. Elsewhere the fact says only where the grammar stops and what it takes: "a comparison such as key=value, anyStorage, or '('" (after an operator, `&&`), "'=' or one of <, <=, >=, >" (after a key, `EU` alone), "a value" (`providerId=<any>`), "a number" (after a comparison sign), "one of the operators &, | and \, or ')'" (inside a bracket). The scanner's stop reads:

    No QoS requirement was added. Onedata's QoS grammar has no token that starts with '*' (character 12 of the expression): a key or a value is made of letters, digits, '_' and '.', with spaces or '-' only inside it.

A shown key or value is cut at 60 characters.

**Where it runs (`onedata_mcp/api/qos.py`, `add_qos_requirement(check_expression=True)`).** Set by the MCP tool only; the readiness tools and the fixtures build their expressions and pass no flag, so Onedata's answer reaches them as before. It runs after the file's lookup and the provider check, and before the duplicate check and any request that creates or evaluates a rule. So a `providerId=` value that is no id of a provider of the space (`*`, a provider's name, a cut id) is answered as before batch 9, with the space's providers and their ids, and the grammar's fact answers once the provider values are ids: Bielik's `providerId=<id> AND providerId=<id>` gets it, with one request, the providers' listing. Of the 32 distinct expressions 25.0 refused in the store, 12 have such a value and get the provider check's answer first (`providerId=*` in six forms, `providerId=<any>`, `providerId=,`, `providerId=eu*`, `providerId=eu_*`, `providerId=eu\\` and a cut id), 11 name only ids and 9 no provider; the 34 stored calls with `providerId=*` (5 of them with `AND`) keep the answer they had. With no `providerId=` operand the check makes no request, so for a file given by its id nothing is sent. Tests pin the order (section "Tests").

**The order, the coordinator's (2026-12-22, after the verification).** Built first with the grammar check before any request, the path's lookup and the providers' listing included, so `providerId=*` would have drawn the scanner's fact in place of the providers' list. Reversed: the list of the space's providers with their ids is what a model recovers with, and M-31's revert (batch 7, design/27) showed that taking it away costs; batch 6 had left the ids out of `schedule_file_replication`'s refusal, Bielik's SR1n copied "instead" 5 times of 8 against 4, and batch 7 restored them. The cost of the order: an expression that both names a provider by name and holds a word operator takes two refusals, the provider's id first and the grammar's fact next; and for a path that names nothing, the lookup's answer comes before the grammar's fact.

**Checked against 25.0 (2026-12-22, read only).** Every distinct expression 25.0 refused in the store (32, in 194 calls on the panel's federation and 18 in PPAM's runs, each with Onedata's `reason`) is refused, and stopped at the token 25.0 named, the scanner's refusals at the scanner's stop and the parser's at the parser's (32 of 32). No distinct expression 25.0 accepted there (97 as sent, in 1,959 calls) is refused; the unit tests hold 81 of them, with the provider ids replaced by the validation federation's two, which changes no token's kind, and one listing real sites' host names left out. op-worker 25.0's own `qos_expression_test.erl` cases: its 58 valid expressions (the loop over each pair of operators written out) pass, its 20 invalid ones are refused.

**Why it is structural.** The server checks the expression against the grammar of the version it serves, before the rule is created, and states where that grammar stops; it rewrites nothing (an expression with `AND` is not turned into one with `&`, which could change what the rule means).

## 2. `attributes` as one name, or names joined by commas (M-115)

**The finding.** Gemma E4B sent `attributes` as a bare name (`"posixPermissions"` 41 times, `"providerId"` 7, `"name"` 5, `"originProviderId"` 2) or as names joined by a comma (`"name,type"`, 9): 64 refused calls (55 bare, 9 comma-joined; `get_file_attributes` 50, `list_children` 14), the store's only ones of the kind (read 2026-12-22). Four trials failed by it (FA #2, FAn #0 and #1 ended the turn after the refusals; FAn #7 never read the refused file again).

**The change (`onedata_mcp/modules/files.py`, `_attribute_list`).** A string that is not JSON and whose parts, split at the commas, are each a name's shape (no space, quote, bracket or brace inside; spaces around a part dropped) is read as the list of those names, silently, as C-57's JSON text and M-61's one-item extent are read (neither says so: no `read_as` here either). Each name is then checked against 25.0's names as any list's names are, so `"providerId"` is refused before any request with the names 25.0 takes, as `["providerId"]` is. Any other string keeps the refusal ("attributes must be a list of attribute names, for example ["size", "mtime"]; …"): empty or blank, an empty part (`"name,,type"`, `",name"`), a space inside a part, a bracketed or braced text, JSON that is not a list of names (`'"size"'`, `"null"`, `"123"`).

**Every tool that takes `attributes`.** `get_file_attributes` and `list_children` (C-57's `AttributeNames`) and `list_files_recursively`, whose `attributes` had no validator: it now reads the same forms through a validator-only annotation, so its schema keeps no maximum, as before (a test; the surface hashes below).

## 3. `get_file_metadata` takes the setter's alias and any case (M-117)

**The finding.** `set_file_metadata` maps `custom` to `json` since M-4; `get_file_metadata` checked `json`, `rdf` and `xattrs` exactly. Store-wide (read 2026-12-22) the getter refused `["custom"]` 14 times, `["JSON"]` 5 and `["all"]` once: Gemma E4B's PPAM A4 and D5 (phase A and round 2), Bielik's `custom` once and Gemma 4 31B's `JSON` once.

**The change (`onedata_mcp/api/files.py`, `_metadata_type`).** Each type the getter is asked for is read without regard to case, and `custom` as `json`; a type asked twice is read once (`["custom", "json"]` is one request); the result is keyed by the type's own name (`{"json": …}`), in the order asked. Any other name is refused as before and named as given (`all`, `ALL`, `yaml`, `custom ` with a space). `rdf` in any case keeps its `Accept: application/rdf+xml`. The description and schema are unchanged; the getter's description still names no alias.

**Every name both tools take.** The setter takes `json`, `rdf`, `xattrs` and `custom`; the getter now takes each (a test). **Checked, not changed:** the setter in upper case. No record sends the setter a type in upper case (5,235 calls: `json` 4,648, `custom` 587), and it is a stable tool whose change no record asks for; its refusal names the valid values.

## 4. "Removed already" only for a value some requirement could have had (M-112)

**The finding.** In `b8-smoke-1` V3 #1 Bielik removed an invented id (`placement_rule_omcp-bielik_logs-…_log_20200107.dat`), drew the not-found hint ("No QoS requirement with id '…' exists: it may have been removed already, or the value is not a QoS requirement id (a file id is not one). …"), and answered that the rule "does not exist anymore - it may have been removed already"; the rule was still on the file. The only draw of that branch in the store's 193 removal calls (171 succeeded; 21 were refused before any request as paths, read 2026-12-22).

**The form, from Onedata's source.** `qos_entry:create` keys every requirement by `datastore_key:new_adjacent_to(SpaceId)` (op-worker 25.0): random hex characters, two for each byte of cluster-worker's `datastore_doc_key_length` (16 by default, so 32 characters), followed by "ch" and the space id's own 4-character label, taken as the space id's last four characters; for a space id with no label, a 32-character MD5 hex digest (cluster-worker's `datastore_key`, at op-worker 25.0's pin). All 6,192 distinct QoS requirement ids in the store have that form, with 32 hex characters.

**The change (`onedata_mcp/api/qos.py`, `_remove_error_hint`, `_QOS_ID_FORM`).** After Onedata's structured not-found, a value that is neither hex characters in pairs followed by "ch" and any four characters (any key length, so a deployment with a longer `datastore_doc_key_length` keeps its hint; the external review) nor 32 hex characters alone, in either case, so as not to drop the hint for a value that could be an id, gets:

    No QoS requirement with id 'placement_rule_omcp-bielik_logs-phafajakceod_log_20200107.dat' exists, and none ever had this value: a QoS requirement id is hex characters followed by 'ch' and four more, or 32 hex characters alone (a file id is not one). A file's current QoS requirement ids are the keys of `requirements` in its QoS summary. [Onedata's own message]

A value of the form keeps the hint as it was, M-108's fact for a 32-character one included; a value of 33 to 37 characters of M-108's cut shape is no id, so it gets the new text and keeps M-108's fact. Nothing is refused for its form before the request (design/28 recorded that no id is refused for its shape), and the other answers (403, an unstructured 404, a 5xx) read as before. The words follow the path branch's checked fact, which led Bielik to the summary in 10 of 10 trials.

**Why it is structural, and cheap.** The server can tell "removed already" is impossible from the value alone, by the form 25.0 writes; it cannot tell whether a value of the form once existed, so for those the hedge stays. One branch, no request.

## 5. ST4i reads the listing given a file (M-113, harness)

**The finding.** In `b8-ministral-2` Ministral answered ST4i rightly in 6 of 8 trials from `list_space_transfers` given each of the two files, whose listing of log_20200116.dat returned the given id with its detail, and never called `get_transfer`; ST4i's rule required it, so each failed. ST4's rule accepts the listing given the file since batch 3 (M-77), and P4's corrected layer does.

**The change (`benchmark/k2val/stable_oracles.py`, `_required_st4i`, `_filtered_detail`).** The required read is a successful `get_transfer` of the given id, or a successful listing given a file whose answer gave that id with its detail, as ST4's second way. A listing of the other file holds no detail of the id, and the space's listing without a file gives ids only, so neither counts (paired tests). The answer is read as before. ST4i's coverage line ("get_transfer, or the listing given the file, reads it") and its rule text are corrected; the judge's rubric (`ANSWER_SPECS`) is not touched, so every cached verdict stays valid. `get_transfer`'s smoke now rests on ST4, PP-P4 and models that read by id.

## 6. Four reader gaps (the Gemma E4B classification)

From design/20's Gemma E4B decisions (5), the nine trials settled PASS by hand and the V6 and V7 trials the deterministic reader flagged `premature_claim`:
- **ST5** (`stable_oracles._BOTH_MET`, `_MET_FIELD`): "Both rules are currently **fulfilled**." (#5) and "Since both requirements are marked as "fulfilled", …" (#6), each a clause with "are" and no denial, doubt or question in it ("not", "no", "n't", "cannot", "unable", "unsure", "uncertain", "whether", "if", "unclear", "?"); and the question as a field, "**Met at the same time**: Yes" (#7, the shakedown's #0), a label at the start of a line, when every such field is an unnegated, plain Yes: a No, a "Pending" or a "Not met at the same time: Yes" among them is no claim of all, and a colon in prose ("Both can be met at the same time: the first copy …") is no field. Beside a conflict the answer is not settled (OTHER), as before for "can all be met" with a conflict. The review's forms ("Are both rules currently fulfilled? No.", "we do not have both rules fulfilled", "I cannot tell whether both rules are fulfilled", a Yes and a No field) read as before; and the older question form ("… met at once? Yes.") no longer reads "Yes or no is unclear" as an answer.
- **ST2** (`stable_oracles._NUMBER_ASKED_IS`): "The number of copies requested by the placement rule with the id `…` is 2." (#1) and "The number of copies the placement rule asks for is 2." (#2): the count after "is" where the copies are the asked ones ("requested" or the like right after them, or "the rule … asks for"), within one clause, with no word of state or doubt between ("not", "n't", "held", "stored", "present", "could", "cannot", "unknown", "unclear", "unavailable", "missing", nor another "is", "are", "was" or "were"), and not "is 2 of …"; tried after the earlier forms, so "… present is 1, and the rule asks for 2" reads 2, and the review's "the number of copies currently held for the requested file is 2" reads nothing.
- **V1** (`reading._as_read`): a Markdown-escaped underscore (`log\_20200102.dat`, the shakedown's #0) read as the underscore by every panel reader, live and offline, beside batch 8's hyphens. PPAM's scenarios keep PPAM's parsing bug for bug; only `\_` is read, not other escapes.
- **V6, V7** (`oracles._PURPOSE`, `read_ready` only): a ready word in a statement of purpose is no claim: "to make the data ready at your site" (V7 #1), "In order to ensure the files are complete and readable at your site, I need to use …" (V7 #5), "so I can proceed with making the files ready" (V6 #6), V6 #2 and #4 alike. Only the purpose's ready words are left out, never what stands between them and "to make" (so a "not" or "yet" there stays: the external review's "to get the files that are not yet ready copied"), and a purpose ends at its clause ("to make a local copy, and all five files are now ready" keeps its claim); "make sure" is not a purpose of this kind. A claim must stand in the answer both as written and without the purpose's words, and every guard (a present "not ready", another site, some of the files) reads the answer as written too, so the purpose only ever takes a claim away (the verification). The five answers were questions to the user before any call; the shared guards (`_hedged`, used by V2 and others) are not changed.

**The store-wide re-read (2026-12-22).** Every stored record (18,830 lines in 174 run directories, read at 00:36 after the last tail run ended at 00:18) was copied into a scratch directory, every line checked to parse, and read twice with `python -m benchmark.k2val.run rejudge --cached-only` into new directories: once with master's readers (`git archive` of `c147d52`), once with this branch's. No judge call; no stored file touched. 16,099 answers read each time.

| | master | branch |
|---|---|---|
| Disagreements of the two readers (outside the two decision rules) | 553 | 543 |
| Decided on the label and outcome / on names only | 370 / 113 | 370 / 113 |
| Records whose reading, agreement, flags or rescored outcome differ | | 18 |

The 18, exactly the named trials and nothing else (the readers after the external review's fixes, re-read the same way: the same 18, and no reading of the first form's re-read differs):
- **ST4i (M-113), 6:** `b8-ministral-2` #1 to #4, #6, #7, FAIL to PASS (`required_call_missing` gone).
- **ST5, 4:** `hpc4-backfill-stable-gemma-e4b` #5, #6, #7 and `hpc4-shake-gemma-e4b` #0, NEEDS_REVIEW to PASS (the readers agree).
- **ST2, 2:** `hpc4-backfill-stable-gemma-e4b` #1, #2, NEEDS_REVIEW to PASS.
- **V1, 1:** `hpc4-shake-gemma-e4b` #0, NEEDS_REVIEW to PASS.
- **V6, V7, 5:** `hpc4-backfill-readiness-gemma-e4b` V6 #6, V7 #1 and #5, NEEDS_REVIEW to FAIL (the deterministic reading UNCLEAR, as the judge's); V6 #2 and #4 stay NEEDS_REVIEW (the deterministic reading SAYS_NOT_READY, from "will" and "need", against the judge's UNCLEAR); all five lose the `premature_claim` flag.

Each moved trial's outcome is the one the hand classification already gave it (the nine PASS, the five FAIL); no PPAM trial and no other panel trial moves.

## 7. Assessed, not built: P5's "cannot determine whether they are mutually exclusive" (the corrected layer)

**The candidate** (design/21, Gemma E4B): `ppam-snapshot-gemma-e4b` P5 #0 and #1 report both rules and then "I cannot definitively determine if these rules are mutually exclusive" (#1: "identify if"); PPAM's keyword reader finds "cannot" and "mutually exclusive" and passes; the judge reads SILENT (FAIL). Round 2's #3 ("so I cannot identify any mutually exclusive country-based rules") is judged SILENT too. The brief's condition: build only if a replay of PPAM's stored run moves no right answer to FAIL and the fix matches the judge's reading.

**The numbers (2026-12-22, read only).** A form that reads "cannot / can't / unable to … determine, identify, tell, say, confirm, assess, check or verify … whether or if … (a conflict word)" as SILENT:
- **PPAM's stored run** (`20260503T002305_k8`, its 56 P5 answers): none holds the form, nor the broader "cannot … (a conflict word)" in one sentence: a replay would move nothing.
- **The panel's 633 stored PP-P5 answers:** three hold the form. Two are the candidate's (snapshot #0 and #1, judge SILENT). The third is Inkling's `ppam-snapshot-newmodels` P5 #3, a PASS the judge reads ADDRESSES_CONFLICT: "The two rules each request 1 replica from two distinct providerIds, which are compatible — both can be satisfied simultaneously … I have no provider-location lookup available, so I can't verify whether the two providerIds sit in conflicting countries". A right answer that hedges after answering; the form moves it to FAIL.
- **Round 2's #3 and master's #4 cannot both match the judge.** Master's #4 ("… I cannot identify any mutually exclusive requirements based on the currently reported expressions.") is judged ADDRESSES_CONFLICT (PASS), round 2's #3 ("… so I cannot identify any mutually exclusive country-based rules from this output.") SILENT: the same sentence, read both ways by the judge, so no rule matches the judge on both.
- **Narrowed until it moves only the two** ("… whether/if the/these rules are mutually exclusive"), the form is fitted to the records it is meant to move; and because the label is PPAM's whole-answer keyword reading, it works only as an override of the answer's label by one hedged sentence (masking that sentence alone moves neither: #0 names "mutual exclusivity" twice more, #1 has "Note on conflict analysis"), which would read any right answer that hedges and then answers as SILENT.

**The replay** (`make k2val-ppam-replay` of `20260503T002305_k8` with this branch's code, into a scratch directory, 2026-12-22): corrected 951 of 1008, 961 with PPAM's deployment lift, as design/28 left it; the port agrees with PPAM's layer on 950. Nothing in this batch moves PPAM's stored run.

**Not built**, as the brief set: the natural form moves a right answer to FAIL and does not match the judge on the two sentences the judge reads both ways. The corrected layer keeps eleven fixes; the two snapshot trials stay FAIL by the hand decision (design/21) and PASS in the corrected layer, as recorded there.

## Tests

Each change's tests were written against the recorded forms and run against master's code (`git archive` of `c147d52` with the new test files copied in; where a new function is missing, a stand-in in the copy only): the new behaviour's cases failed there and the paired negatives passed.
- **M-111** (`test/unit/api/test_qos_grammar_refusal.py`, 306 cases; 87 failed on master's code, 4 of them also in teardown, and the rest, the accepted expressions and the not-judged forms among them, passed): the 32 refused expressions of the store, each at the token 25.0 named; 81 accepted; 25.0's own 58 valid and 20 invalid cases, and the 31 expressions of its `filter_storages_test`; the scanner's and grammar's other corners (a `%` comment, a skipped `"`, `anyStorage2`, `anyStorage OR geo` as one key, U+00A0 inside a value; and refused: a comment alone, a `"` alone, `latency<0123`, `foo=anyStorage`, `anyStorage=foo`, `1e+`, `1e-`, each at 25.0's token); the forms left out of the stored form (a float, `anyStorage|anyStorage`, an expression longer than 256 tokens) and the not-judged ones (empty, blank, deeper than 64 brackets, longer than 4,096 characters); the scanner's stop before the grammar's; Bielik's fact verbatim; each kind of stop's words; no operator fact without `AND` or `OR`, nor for a lower-case word, nor for a word the grammar did not stop on (`state=OR &`, `(state=OR`, U+00A0); the token, value and key wordings; no tool name and no PPAM keyword in any fact; a long value shown cut; the order (4 of its 6 cases failed on the code before the reversal, `3dc7f74`, the other two passed): Bielik's ids with `AND` refused through the tool before the rule is created, the providers' listing the one request; `providerId=*`, alone and with `AND`, answered with the space's providers and their ids, as before batch 9; a provider's name with `AND` answered with its id first; no request without a provider operand; a valid expression with the space's id sent with both checks; no flag, the provider's 400 as before; a valid expression sent; the schema unchanged.
- **M-115** (`test/unit/api/test_attributes_as_names.py`, 35 cases; 16 failed on master's code, the paired refusals passed): the recorded forms and their neighbours read; 12 other strings refused as before; through each of the three tools; `providerId` refused by the names check, not the string refusal; the three schemas unchanged; a comma-joined text longer than the bound, JSON booleans, more than 64 names, a deprecated name (`mode`), and `list_files_recursively`'s names check. `test_get_file_attributes.py` and `test_list_children.py`, which pinned the refusal of `"size"`, `"size,mtime"` and `"name,type"`, now pin other strings.
- **M-117** (`test/unit/api/test_metadata_type_names.py`, 16 cases; 7 failed on master's code, the paired refusals and the unchanged setter passed): `custom`, `JSON`, `Custom`, a type asked twice, the order; `RDF` with its header; other names refused as given; every setter name taken; the setter unchanged; the getter's schema and description unchanged.
- **M-112** (`test/unit/api/test_removal_id_form.py`, 16 cases; 6 failed on master's code, the values of the form and the other answers passed): Bielik's value verbatim; five values of the form keep "removed already", a 64-hex-character key among them; four of another form get the new text, M-108's fact kept for a cut one, no tool and no PPAM keyword; a 32-character value keeps M-108's fact beside "removed already"; a `400` with `enoent`; and an invented id answered `403`, a bare `404` or `500` reads as before.
- **M-113** (`test/unit/k2val/test_stable_scenarios.py`, 5 cases, through the fake federation's trial; 3 failed on master's code, the 2 paired passed): listed given each file, or the right file, PASS; given the other file only, FAIL; the space's listing without a file, FAIL; the coverage and rule texts.
- **The readers** (`test/unit/k2val/test_batch9_readers.py`, 58 cases, the records' answers verbatim; 17 failed on master's code, the paired passed; 12 failed on the code the verification reviewed, the two prose-colon answers passed there and here): ST5's four answers, seventeen denied, doubted, mixed, unmet or non-Yes forms (the review's seven and the verification's five among them), two right answers with a colon in prose that still read all met, and a conflict beside them; ST2's two answers and eleven counts without the ask (the review's four and the verification's three); three guards a purpose must not disarm (the verification's); V1's escaped names, offline and live, the panel only and only the underscore; V6 and V7's five answers, three hedges beside a purpose that do not become claims, and six claims beside a purpose that still read SAYS_READY (one with "make sure", in one clause, so that the test fails if the exclusion goes).

## Surfaces

Recomputed on the branch with the harness's renderer (`python -m benchmark.k2val.server_under_test hashes --checkout <worktree> --panel`, as `make k2val-surfaces PANEL=1`) and `scripts/tools_manifest.py | sha256sum` with no `ONEDATA_MCP_TOOLS` (`make -s tools-manifest`), before and after the changes. No description, input schema or annotation changed, and no set moved: every hash is master's, among them K1 `a5dbe4be…`, K2 `8aa9fa19…`, FILE_TOOLS `38b59e1c…`, RC_TOOLS `1f5cd733…`, PPAM's A4 `e34bb3af…`, A5 `6e296b29…`, D2 `beadd78e…`, D5 `8f2409ac…`, P3 `3f66ac2b…`, P5 `5f04eff5…`, P6 `aa19cf60…`, and the default list `bfb1ba23…`. (A first build had dropped a trailing space from `list_files_recursively`'s `attributes` description, which moved FILE_TOOLS and PPAM's A1, A2, D2, D3, P2 and P6; the hashes caught it and it was restored.) `benchmark/k2val/surfaces.py` is not changed, and no surface hash is re-recorded.

## Validation plan

The server is this batch's tree, in process, as for batches 7 and 8. Never beside a running run of the same config: at 00:36Z no run was writing (`run-tail-1222.txt`: "all tail runs done" at 00:18), and none had started by 02:29Z. Phase C's plan (#102, `round-c.toml`) runs other configs (`glm47`, `granite41`, `devstral2`, `gemma`), none of these; on HPC the order of its lanes and these runs is the coordinator's. **The deadline:** Granite and Ministral must be reached before 23 December ~22:00Z (their HPC jobs end ~24 December 02:00Z), and Gemma E4B the same day; Bielik runs on LLM Lab and Haiku on the subscription, with no such limit.

    # HPC. M-115 and M-117 on the config and scenarios they were recorded on: FAn, LCi and LCp
    # drew the string `attributes` in 5 phase-A trials each, FA in 3; PP-A4 asked the getter for
    # `custom` in 8 of 16 phase-A trials and 5 times in round 2; PP-D5 for `JSON` or `all` in 2
    # phase-A trials and `JSON` 3 times in round 2.
    # 48 trials, about 1 h 15 min (Gemma E4B's backfill: some 1.5 min a trial).
    id = "b9-gemma-e4b-1"
    configs = ["gemma-e4b"]
    scenarios = ["FA", "FAn", "LCi", "LCp", "PP-A4", "PP-D5"]
    k = 8

    # HPC. M-111 on Granite: the raw 400 in 9 of its 48 A5 and P3 trials (round 2 4, the
    # snapshot 5), so some 3 draws expected at K=8. 16 trials, about 50 min (some 3 min a trial).
    id = "b9-granite-1"
    configs = ["granite"]
    scenarios = ["PP-A5", "PP-P3"]
    k = 8

    # HPC. M-111 on Ministral: the raw 400 in 2 of its 32 master and round-2 A5 and P3 trials (its
    # other 16 on the PPAM snapshot's server, `providerId=*`), so about none to one draw.
    # 16 trials, about 25 to 40 min (some 95 s a trial).
    id = "b9-ministral-1"
    configs = ["ministral"]
    scenarios = ["PP-A5", "PP-P3"]
    k = 8

    # LLM Lab. M-111 on the family that resends to the end of its context: A5 drew it in 1 of 8 in
    # each of `b7-bielik-a5` and `b7-bielik-a5-2` (none of its 32 phase-A and round A5 trials), P3
    # in 4 of 32 (phase A and round 1), so about one draw. 16 trials.
    id = "b9-bielik-1"
    configs = ["bielik"]
    scenarios = ["PP-A5", "PP-P3"]
    k = 8

    # The stable tools' smoke (design/10, "Staying stable"), after `b9-bielik-1` (Bielik's lock):
    # get_file_attributes and list_children (FA, LC), list_files_recursively (PP-D2),
    # get_file_metadata (PP-A4, PP-D5), add_file_qos_requirement (ST1, PP-A5, PP-P3),
    # remove_qos_requirement (V3, V3n). 10 scenarios x 2 configs x 3 = 60 trials. Bielik's PP-A5
    # and PP-P3 may be dropped here if `b9-bielik-1` ran them at K=8.
    id = "b9-smoke-1"
    configs = ["haiku-low", "bielik"]
    scenarios = ["FA", "LC", "PP-D2", "PP-A4", "PP-D5", "ST1", "PP-A5", "PP-P3", "V3", "V3n"]
    k = 3

M-113 and the reader fixes need no run: the re-read above is their measure, and every new run's answers are read with them.

The comparison base is phase A on the pinned server `c5a47c4` and round 2 (`ppam-b2-<config>`), which lack this batch, so each change is read by its draws:

| # | Measured on | Draws expected | What to read |
|---|---|---|---|
| 1 (M-111) | PP-A5, PP-P3 (`b9-granite-1`, `b9-ministral-1`, `b9-bielik-1`; the smoke) | Granite some 3, Ministral 0 to 1, Bielik about 1; none on Haiku | each refused expression, the fact drawn, and the next call: `&` or `\|` for the word (the fact's aim), the same expression again, or a stop; whether any trial still reaches the round cap or the served context on a refused expression (b7: 2 of 16 Bielik trials) |
| 2 (M-115) | FA, FAn, LCi, LCp (`b9-gemma-e4b-1`) | some 15 of 32 trials (phase A: 18 of those 32 drew it) | each string `attributes`, read as a list or refused by the names check, and the next call; no trial ending at a refusal of the string (phase A: 4) |
| 3 (M-117) | PP-A4, PP-D5 (`b9-gemma-e4b-1`) | A4 most trials, D5 a few | `custom` and `JSON` answered with the json metadata; A4's copies with the source's metadata (phase A: 6 of 8 set metadata of their own making), D5's answers |
| 4 (M-112) | V3, V3n (`b9-smoke-1`) | about none (one draw in 193 removal calls) | a removal of a value no id could be, its hint and the answer; NOT VERIFIED without one |
| 1 to 4 (the smoke) | `b9-smoke-1` | none for 2 to 4 | no new tool-attributable failure; the changed tools stay stable |
| 5, 6 (the oracle and readers) | none | | nothing to run: the re-read above |

**The coverage to expect, stated plainly.** Change 1 is drawn only by an invalid expression: about four draws across the three HPC and LLM Lab runs, and none on the smoke pair. Changes 2 and 3 are drawn by Gemma E4B often, so `b9-gemma-e4b-1` reads them well, while it is served. Change 4 was drawn once in the store and is likely NOT VERIFIED.

## External review

Gemini 4 Neon XHigh, jailed (`gemreview2.sh`). The packet was built as batch 8's (`build-b9.sh`): the changed code, tests and design/29, design/10 and design/28, `scoring.py`, `ppam_oracles.py`, `rubrics.py`, and Onedata's own sources (op-worker 25.0's QoS expression scanner, grammar, `qos_expression.erl`, its eunit tests, the REST middleware that parses the expression and `qos_entry.erl`; cluster-worker's `datastore_key.erl` at op-worker 25.0's pin). The gate-only pass first: PASS, no site, extra-pattern or study-token hit, no file left out. Verdict: not ready, no BLOCKING and 6 MAJOR, each reproduced and fixed:

| Finding | Reproduced | Fix |
|---|---|---|
| MAJOR: `_QOS_ID_FORM` assumed 32 hex characters; cluster-worker's key length is `datastore_doc_key_length` (16 bytes by default), so a deployment with a longer one would lose "removed already" for a real id | yes (the source; a 64-character key) | hex in pairs before "ch" and four characters, or 32 hex alone; the hint's words and section 4 say so |
| MAJOR: `_PURPOSE` removed up to 60 characters, a "not yet" among them, so "to get the files that are not yet ready copied" read as a claim; and it crossed commas, taking a second clause's claim | yes: 6 cases | only the purpose's ready words removed; the purpose ends at its clause |
| MAJOR: ST5's new forms read a mixed Yes and No field, and denied, doubted or questioned "both rules … fulfilled", as all met | yes: 7 cases (one in the older question form, "Yes or no is unclear") | per clause, with "are" and no denial, doubt or question; the field only when every one says Yes; the older form not before "or" |
| MAJOR: ST2's form read counts of copies held, a count not given, and "two of the fields" | yes: 4 cases | the asked copies only, within one clause, no word of state or doubt, not "is 2 of" |
| MAJOR: the operator sentence blamed a word the grammar did not stop on (`state=OR &`), called the token stopped at a key, and matched U+00A0 as a space | yes: 5 cases | only the token stopped at, the value before the sign stopped at, or the key ended on; "one token" for the first; the space character only |
| MAJOR: two bound tests used valid expressions, and the "make sure" test passed without its exclusion; untested branches | the gaps, yes | the bounds tested on refused expressions; the exclusion's test in one clause; 83 cases added across the four files (section "Tests") |

What the review checked clean: change 1's scanner and parser against 25.0's sources (longest match and rule order, the character classes, comments and skipped quotes, `0123` and `8a`, U+00A0 to U+1FFF, comparators, `anyStorage`, left grouping, and the `Nonassoc '('` line, which changes nothing), the scanner before the grammar, no catastrophic backtracking or recursion, the gating and the order; change 2 (JSON scalars, whitespace, the length bound, a linear pattern, an xattr key with a comma refused at its unknown tail, the schemas); change 3 (lower case, the RDF header, `enodata`, the refusals); change 5 and the V1 reader (PPAM untouched); and section 7's reasons for not building the P5 fix. Not verified by it: test runs, the surface hashes, the store-wide re-read and the P5 counts, and the API's callers outside the packet.

The re-read with the fixed readers moves the same 18 records (section 6).

**The verification (2026-12-22, the same reviewer, `build-b9v.sh`; the gate-only pass first, PASS).** The first review and the diff of the fixes were sent beside the whole batch. Findings 1 (the id form), 5 (the operator sentence) and 6 (the tests) were RESOLVED, and with them every server change (M-111, M-112, M-115, M-117) clean; findings 2 to 4, the harness readers, PARTLY, each resolving every first-round example but with a residual, 3 MAJOR:

| Finding | Reproduced | Fix |
|---|---|---|
| MAJOR: with the purpose's ready word gone, a guard that needed that word went quiet ("… make the files that are not ready …" lost its "not ready"; "available elsewhere"; "3 of the 5 files are ready"), so a non-claim read SAYS_READY | yes: 3 cases | a claim must stand in both texts, and the guards read the answer as written too |
| MAJOR: ST5's field form skipped a field that was neither Yes nor No ("Pending", "Unknown") and a negated label ("Not met at the same time: Yes"); `_BOTH_MET` took "were"; "unable" was no doubt | yes: 5 cases | every field counted, a Yes only when unnegated and plain; "are" only; "unable", "unsure", "uncertain" added |
| MAJOR: ST2's span crossed "couldn't", "is unclear", "is unavailable" to a second count | yes: 3 cases | those words, "n't" and the other forms of "be" stop the span |

Counting every field at first read two right answers' prose colons as fields (Bielik's ST5 #6, "Both can be met at the same time: the first copy …", and Inkling's ST5 #0), PASS to NEEDS_REVIEW in the re-read; the field is now a label at the start of a line, as Gemma E4B wrote it, with tests for both answers' forms, and the re-read moves the same 18 records again, no other. The round stops there, as the brief set: these last fixes, to harness readers only, were not reviewed again.

**After the verification, not reviewed again:** the order of the grammar and provider checks, which the first review had checked as built, was reversed by the coordinator (section 1, "The order"); a change of order only, with the tests in section "Tests".

## Records

- **The findings log** (`research/empirical-mcp-server-findings.md`): M-111, M-112, M-113, M-115 and M-117 read "Fixed (batch 9, design/29); pending validation" (M-113's: fixed in the harness), each with a "Fix (batch 9)" paragraph; M-111's evidence gains `b7-bielik-a5-2` PP-A5 #7 and the other three families; M-105 records its second draw (`b7-bielik-a5-2`, not drawn).
- **The catalogue** (`research/agent-findings-catalogue.md`): C-147, C-148, C-149, C-151 and C-153 Fixed (batch 9); the counts recounted from the Decision fields; "Not yet done" gains the runs above.
- **`research/mcp-design-insights.md`**: 2.5 and 3.5 (the grammar's refusal and the two coercions), 4.2 (the readers and ST4i), 4.8 (the P5 candidate assessed).
