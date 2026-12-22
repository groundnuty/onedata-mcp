# Accommodations, batch 10: the QoS grammar's refusal, reworded (M-118)

Status: built 2026-12-22 on branch `feat/accommodations-batch-10`, from master `0a0afc8` (#104), merged with master `145a485` (#105, batch 9 classified), in code, unit tests and records. No model was called, no federation was started or touched, and no live test was run: the change is the wording of one refusal, decided before any request, and pinned by unit tests on recorded expressions. The repository's live QoS test (`test/live/test_qos_live.py`, the local Compose federation) asserts no text of this refusal, so it was not run. One external review, recorded below ("External review"). After this batch phase B is closed ("The freeze rule").

**The finding** (design/29, "Results"; M-118, C-154). Batch 9's refusal of an expression 25.0's grammar refuses (M-111) said where the grammar stops by quoting the character there, and what it takes there with an example. In two families a token the fact named was written as the next expression, and neither form is in any call of the store before batch 9:
- **Bielik-11B-v3.2**, after "No QoS requirement was added. Onedata's QoS grammar stops at '=', character 65 of the expression, …" for `providerId=<id> AND providerId=<id>`, put `=` where `AND` had been in 2 of its 4 draws; in `b9-bielik-1` PP-P3 #4 it then sent `providerId=<id> = providerId=<id>` 36 times, to the round cap, each refused with "stops at '=', character 51" and no operator sentence.
- **Granite-4.2-8B**, after "… stops at '|', character 52 of the expression, where it takes a comparison such as key=value, anyStorage, or '('" for `providerId=<id> \| providerId=<id>`, sent `anyStorage` alone (`b9-granite-1` PP-A5 #3), a rule of its own left on the file, then `(…) | (…)`; the trial passed.

The operator decided it the tool's (L3a, two families) and to fix it now, before phase C, whose arms would draw this refusal (design/29, "The operator's decisions", 1).

## The change

| # | Finding | Tool, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-118 (C-154) | `add_file_qos_requirement`, stable | M-111's refusal reworded: the operators named first, where the grammar stops given by its place only, what it takes there in words; no quoted character, no part of the expression repeated, no example that is itself an expression | error hint (wording) | unchanged |

**What did not change** (#103's tests, outside the facts' section of `test/unit/api/test_qos_grammar_refusal.py`, pass unedited): what is refused (each of the 32 distinct expressions 25.0 refused in the store, at the token 25.0 named; none of the 81 accepted; 25.0's own valid and invalid cases); the order (the provider check first, so of the 32, 12 get the providers' answer first, 11 name only ids and 9 no provider); the requests (the providers' listing the one request for ids; none without a `providerId=` operand); the gating (the MCP tool only); and which token a word operator is looked for in (`state=OR &` still blames no `OR`). The provider check's own answer ("'vistula-dc' is a provider's name; providerId= takes its id: providerId=<id>, here providerId=<id>") is not this refusal and is unchanged: the id it gives is the one to write.

**The code.** `onedata_mcp/api/qos_expression.py`: `_fact` writes the new texts; batch 9's choice of the token a word operator is looked for in is moved, as it was, into `_word_operator`; the `_TAKES_*` texts are words; `_quoted` and its 60-character cut are gone, since nothing is quoted. `onedata_mcp/api/qos.py`: the `check_expression` docstring only.

## The texts, before and after

Bielik's first expression (`b7-bielik-a5-2` PP-A5 #7, `b9-bielik-1` PP-P3 #4), `providerId=<id> AND providerId=<id>`:

    Before: No QoS requirement was added. Onedata's QoS grammar stops at '=', character 65 of the expression, where it takes one of the operators &, | and \, or the end of the expression. '<id> AND providerId' was read as one value, since a value may hold spaces, and AND is not an operator: the operators are the characters &, | and \.
    After:  No QoS requirement was added. AND is not an operator: Onedata's QoS operators are the characters &, | and \. The QoS grammar read AND as part of a key or a value, since both may hold spaces, and stops at character 65 of the expression, where it takes an operator or the end of the expression.

Bielik's next expression, `providerId=<id> = providerId=<id>`:

    Before: No QoS requirement was added. Onedata's QoS grammar stops at '=', character 51 of the expression, where it takes one of the operators &, | and \, or the end of the expression.
    After:  No QoS requirement was added. Onedata's QoS operators are the characters &, | and \. The QoS grammar stops at character 51 of the expression, where it takes an operator or the end of the expression.

Granite's, `providerId=<id> \| providerId=<id>`:

    Before: No QoS requirement was added. Onedata's QoS grammar stops at '|', character 52 of the expression, where it takes a comparison such as key=value, anyStorage, or '('.
    After:  No QoS requirement was added. Onedata's QoS operators are the characters &, | and \. The QoS grammar stops at character 52 of the expression, where it takes an operand, such as a comparison.

Every part, by where the grammar stops:

| Part | Batch 9 | Batch 10 |
|---|---|---|
| the operators | last, and only with a word operator: "… and AND is not an operator: the operators are the characters &, \| and \\." | first, in every fact: "Onedata's QoS operators are the characters &, \| and \\.", after "AND is not an operator:" where the grammar read the word |
| a word operator | "'<token>' was read as one value (token, key), since a value may hold spaces" | "The QoS grammar read AND as part of a key or a value, since both may hold spaces, and …" |
| where it stops | "stops at '=', character 65 of the expression" | "stops at character 65 of the expression" |
| no token starts there (the scanner) | "has no token that starts with '*' (character 12 of the expression): a key or a value is made of letters, digits, '_' and '.', with spaces or '-' only inside it." | "has no token that starts with character 12 of the expression: a key or a value is made of letters, digits, underscores and dots, with spaces or hyphens only inside it." |
| at the start, after an operator or '(' | "a comparison such as key=value, anyStorage, or '('" | "an operand, such as a comparison" |
| after a key | "'=' or one of <, <=, >=, >" | "the sign between a key and its value" |
| after '=' | "a value" | "a value" |
| after a comparison sign | "a number" | "a number" |
| after a comparison | "one of the operators &, \| and \\, or the end of the expression" | "an operator or the end of the expression" |
| inside a bracket, after a comparison | "one of the operators &, \| and \\, or ')'" | "an operator or a closing bracket" |

**Why each.**
- **The operators first, in every fact.** Of the grammar's characters the fact now holds only `&`, `|` and `\`, the ones a valid expression needs between its comparisons, and they come first, so a model that copies a character from the text copies an operator. In batch 9 they came last, and only with a word operator: Bielik's second expression (the `=`) drew a fact with no operator in it at all, 36 times. Granite's `\|` and Bielik's `=` are stops without a word, so the sentence goes in every fact; it costs one sentence.
- **`AND` or `OR` named only where the grammar read one** (batch 9's rule, unchanged): naming them in every fact would put into the text a word that is not an operator, for a model that never wrote it.
- **The place, not the character.** "stops at '='" put first in the text the sign Bielik then wrote where `AND` had been. The character's number is the same fact, checkable against the expression the model sent.
- **What the grammar takes, in words.** `key=value` and `anyStorage` are each an expression 25.0 accepts (the mirror refuses neither), and `'('`, `')'` and `'='` are quoted grammar characters. After an operator the grammar takes a comparison, `anyStorage` or a bracket; "an operand, such as a comparison" names the kind without listing `anyStorage`, and "such as" keeps the fact true. "The sign between a key and its value" is `=` or a comparison sign; "a closing bracket" is `)`.
- **Nothing of the expression repeated.** The quoted token ("'<id> AND providerId'") was the longest span in the text a model could send back; the place says where it is.

Words: Bielik's first fact 57 (62 before), Granite's 34 (27 before; the operator sentence added).

**What a model could still copy.** The three operators, named to be written; and `\`, the last named, is the exclusion operator, so `providerId=<a> \ providerId=<b>` is a valid rule with another meaning (`a` without `b`). They are listed in the order batch 9 listed them, `&` first, and batch 9's draws wrote `&` or `|` next, never `\` alone. The words "operand", "comparison", "value", "key" and "number" are categories, and a character number is a number: the mirror refuses each as an expression (the property test below).

**Not changed, recorded.** The tool's description (its surface) still reads "Operators: '&' (AND), '|' (OR), '\\\\' (exclusion). USE SINGLE EQUALS '=' (NOT '==')" and names `country=PL`, `type=ssd` and `geo=EU`; the words beside the characters are the gloss `research/mcp-design-insights.md` (2.5) records as a candidate cause of `AND` and `OR`. A description change moves the surface and owes a re-run of its own; it is not part of a text-only fix, and goes on the list open at maturity (design/23).

## Tests

Written first and run against the code before the change (`0a0afc8`'s `qos_expression.py`, the new test file): 78 of the 81 new or changed cases failed there; the three that passed are fact cases whose phrase did not change ("OR is not an operator:", "where it takes a number.", "where it takes a value."). The 291 cases of #103 outside them passed there and pass here unedited. `test/unit/api/test_qos_grammar_refusal.py`: 372 cases (306 before).
- **Bielik's two expressions, verbatim:** `providerId=<id> AND providerId=<id>` (the fact holds no `=` and nothing quoted) and `providerId=<id> = providerId=<id>`.
- **Granite's expression, verbatim** (`b9-granite-1` PP-A5 #3, read from the run's record): no `anyStorage`, no `key=value`.
- **The property, over 61 refused expressions** (the store's 32, batch 9's two new draws, 25.0's own 20 invalid cases and the 7 other refused corners): no quoted single character; none of the grammar's characters but the three operators (no `=`, `<`, `>`, `(`, `)`, `%` or `"`; an apostrophe only in a possessive); no `anyStorage`; the operator sentence before the grammar's; and no run of one to eight of the text's words, with or without its closing punctuation, that the mirror accepts as an expression. Since every expression 25.0 accepts holds a comparison sign or `anyStorage`, the character test alone excludes every expression; the run test checks it with the mirror itself.
- **Each kind of stop's words** (9 cases), **the word operator for each token it can be read into** (4: the operator sentence first, then "read AND as part of a key or a value"), and **nothing of the expression repeated** (a 100-character value, Bielik's ids).
- **Through the tool** (3 cases): batch 9's three draws, each with the space's ids, so the provider check passes them; no `=` after "No QoS requirement was added.", no `anyStorage`, the providers' listing the one request.
- Unchanged and passing: no fact names a tool or holds a word PPAM's readers take (32 cases); the mirror against 25.0 (the 32 at 25.0's token, the 81 accepted, 25.0's 58 valid, 20 invalid and 31 filter cases, the corners, the bounds); `state=OR &`, `(state=OR`, U+00A0 and a lower-case word blame no word; the order and the requests through the API and the tool; the schema.

## Surfaces

No surface moves: the change is text inside a result (the refusal a call returns), not a description, an input schema or an annotation. Confirmed with the harness's renderer on the branch (`make k2val-surfaces PANEL=1`, `surfaces.py`'s hashing): every set hashes as on master at batch 9, among them K1 `a5dbe4be…`, K2 `8aa9fa19…`, FILE_TOOLS `38b59e1c…`, RC_TOOLS `1f5cd733…`, PPAM's A5 `6e296b29…` and P3 `3f66ac2b…` (the two sets that offer `add_file_qos_requirement`), A4 `e34bb3af…`, D2 `beadd78e…`, D5 `8f2409ac…`, P5 `5f04eff5…` and P6 `aa19cf60…`; and the default list (`make -s tools-manifest | sha256sum`) is `bfb1ba23…` on the branch and on master `145a485`. `benchmark/k2val/surfaces.py` is not changed, and no surface hash is re-recorded.

## Validation plan

design/10 ("Staying stable"): a changed error hint of a stable tool re-runs its scenarios at K=3, and a tool with a tool-attributable finding is fixed and re-run, staying stable unless the fix fails or needs a change of name, input schema or annotations. This one needs none. The server is this batch's tree, in process, from a runner at batch 10's merge, as for batches 7 to 9. Never beside a running run of the same config; Bielik and phase C's `gemma` share LLM Lab's one key, so not beside phase C's Gemma run either.

    # LLM Lab. M-118 on the family that resends: Bielik drew batch 9's fact in 4 of its 22 PP-A5
    # and PP-P3 trials on batch 9's tree (`b9-bielik-1` 1 of 16, the smoke's 3 of 6), each for
    # `providerId=<id> AND providerId=<id>`, so about 1 to 3 draws. 16 trials.
    id = "b10-bielik-1"
    configs = ["bielik"]
    scenarios = ["PP-A5", "PP-P3"]
    k = 8

    # design/10's K=3 re-run of the changed stable tool, after `b10-bielik-1` (Bielik's lock):
    # add_file_qos_requirement (ST1, design/16's row; PP-A5, PP-P3), with V3 and V3n, the QoS
    # rule scenarios batch 9's smoke ran beside them. 5 scenarios x 2 configs x 3 = 30 trials.
    id = "b10-smoke-1"
    configs = ["haiku-low", "bielik"]
    scenarios = ["PP-A5", "PP-P3", "ST1", "V3", "V3n"]
    k = 3

| Measured on | Draws expected | What to read |
|---|---|---|
| PP-A5, PP-P3 (`b10-bielik-1`, the smoke's Bielik) | about 1 to 3 in `b10-bielik-1`, 0 to 3 in the smoke; none on Haiku, which wrote no invalid expression in batch 9 | each refused expression, the fact drawn and the next call: an operator character where the word was (the aim); any token of the fact written as the expression (M-118's shape: `\` alone or as the joining operator, a word of the fact, a character number); the same expression again; whether any trial reaches the round cap or the served context on a refused expression (batch 9: 1 of 4 draws) |
| ST1, V3, V3n (the smoke) | none expected | no new tool-attributable failure of `add_file_qos_requirement` |

**The coverage to expect, stated plainly.** The refusal is drawn only by an invalid expression, and the families that drew it are Bielik (LLM Lab, still served) and Granite and Ministral, whose HPC jobs are being released: Granite's case can no longer be drawn by Granite, so for it the measure is the unit test above. A run with no draw leaves the wording NOT VERIFIED and the tool stable (design/10: a hint no model was exposed to stays an open item). A draw that a token of the new fact was written as the expression, and a trial lost to it, is a tool-attributable regression of the mature server itself: the exception the freeze rule keeps (below).

## The freeze rule

**After batch 10, phase B is closed.** Findings from batch 10's validation runs, from phase C or from any later run go on the list open at maturity in design/23 ("Open at maturity"), not into new batches, unless a finding is a tool-attributable regression of the mature server itself: a failure, on the decided reading, caused by a change of phase B's batches (batch 10's wording included), which is fixed and re-run as design/10 asks. Phase C measures the mature server as it is; a batch after it would split its arms again.

## External review

REVIEW_PLACEHOLDER

## Records

- **The findings log** (`research/empirical-mcp-server-findings.md`): M-118 reads "Fixed (batch 10, design/30); pending validation", with a "Fix (batch 10)" paragraph.
- **The catalogue** (`research/agent-findings-catalogue.md`): C-154 Fixed (batch 10), its Change made; the counts recounted from the Decision fields; "Not yet done" gains the two runs above.
- **`research/mcp-design-insights.md`**: 3.2's paragraph on a fact's named token, and question 20, built and pending validation.
- **design/23**: the mature server is batch 10's merge (M-118), `server_tree` in `round-c.toml` its `onedata_mcp/` tree; phase C's `ppam-c-gemma` (arm (a), run on `24ac0ef`) superseded and run again under the same id, arm (b) valid; the list open at maturity and the freeze rule.
- **The plan's tests** (`test/unit/k2val/test_phaseb_plan.py`, `test_phasec_report.py`): their docstrings name batch 10's merge as the one that fixes the tree; no test pins the tree's value.
