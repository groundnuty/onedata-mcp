# Accommodations, batch 10: the QoS grammar's refusal, reworded (M-118)

Status: built 2026-12-22 on branch `feat/accommodations-batch-10`, from master `0a0afc8` (#104), merged with master `145a485` (#105, batch 9 classified), in code, unit tests and records. No model was called, no federation was started or touched, and no live test was run: the change is the wording of one refusal, decided before any request, and pinned by unit tests on recorded expressions. The repository's live QoS test (`test/live/test_qos_live.py`, the local Compose federation) asserts no text of this refusal, so it was not run. One external review and its verification, recorded below ("External review"). After this batch phase B is closed ("The freeze rule").

**The finding** (design/29, "Results"; M-118, C-154). Batch 9's refusal of an expression 25.0's grammar refuses (M-111) said where the grammar stops by quoting the character there, and what it takes there with an example. In two families a token the fact named was written as the next expression, and neither form is in any call of the store before batch 9:
- **Bielik-11B-v3.2**, after "No QoS requirement was added. Onedata's QoS grammar stops at '=', character 65 of the expression, …" for `providerId=<id> AND providerId=<id>`, put `=` where `AND` had been in 2 of its 4 draws; in `b9-bielik-1` PP-P3 #4 it then sent `providerId=<id> = providerId=<id>` 36 times, to the round cap, each refused with "stops at '=', character 51 of the expression, where it takes one of the operators &, | and \, or the end of the expression" and no sentence on the word.
- **Granite-4.2-8B**, after "… stops at '|', character 52 of the expression, where it takes a comparison such as key=value, anyStorage, or '('" for `providerId=<id> \| providerId=<id>`, sent `anyStorage` alone (`b9-granite-1` PP-A5 #3), a rule of its own left on the file, then `(…) | (…)`; the trial passed.

The coordinator decided it the tool's (L3a, two families) and to fix it now, before phase C, whose arms would draw this refusal (design/29, "The coordinator's decisions", 1).

## The change

| # | Finding | Tool, tier | What changed | Kind | Surface |
|---|---|---|---|---|---|
| 1 | M-118 (C-154) | `add_file_qos_requirement`, stable | M-111's refusal reworded: the operators named first, each with its meaning; where the grammar stops given by its character number only; what it takes there in words; no quoted character, no part of the expression repeated, no example that is itself an expression | error hint (wording) | unchanged |

**What did not change** (#103's tests outside the facts' section of `test/unit/api/test_qos_grammar_refusal.py` pass unedited): what is refused (each of the 32 distinct expressions 25.0 refused in the store, at the token 25.0 named; none of the 81 accepted; 25.0's own valid and invalid cases); the order (the provider check first, so of the 32, 12 get the providers' answer first, 11 name only ids and 9 no provider); the requests (the providers' listing the one request for ids; none without a `providerId=` operand); the gating (the MCP tool only); and which token a word operator is looked for in, and what it is said to be read into (one token, a value or a key; `state=OR &` still blames no `OR`). The provider check's own answer ("'vistula-dc' is a provider's name; providerId= takes its id: providerId=<id>, here providerId=<id>") is not this refusal and is unchanged: the id it gives is the one to write.

**The code.** `onedata_mcp/api/qos_expression.py`: `_fact` writes the new texts from `_OPERATORS_FACT`, the `_TAKES_*` words and `_READ_INTO`; batch 9's choice of the token a word operator is looked for in, and its role, is moved as it was into `_word_operator`; `_quoted` and its 60-character cut are gone, since nothing is quoted. `onedata_mcp/api/qos.py`: the `check_expression` docstring only.

## The texts, before and after

Bielik's first expression (`b7-bielik-a5-2` PP-A5 #7, `b9-bielik-1` PP-P3 #4), `providerId=<id> AND providerId=<id>`:

    Before: No QoS requirement was added. Onedata's QoS grammar stops at '=', character 65 of the expression, where it takes one of the operators &, | and \, or the end of the expression. '<id> AND providerId' was read as one value, since a value may hold spaces, and AND is not an operator: the operators are the characters &, | and \.
    After:  No QoS requirement was added. AND is not an operator: Onedata's QoS operators are & for intersection, | for union and \ for exclusion. The QoS grammar read AND as part of a value, since a value may hold spaces, and stops at character 65 of the expression, where it takes an operator or the end of the expression.

Bielik's next expression, `providerId=<id> = providerId=<id>`:

    Before: No QoS requirement was added. Onedata's QoS grammar stops at '=', character 51 of the expression, where it takes one of the operators &, | and \, or the end of the expression.
    After:  No QoS requirement was added. Onedata's QoS operators are & for intersection, | for union and \ for exclusion. The QoS grammar stops at character 51 of the expression, where it takes an operator or the end of the expression.

Granite's, `providerId=<id> \| providerId=<id>`:

    Before: No QoS requirement was added. Onedata's QoS grammar stops at '|', character 52 of the expression, where it takes a comparison such as key=value, anyStorage, or '('.
    After:  No QoS requirement was added. Onedata's QoS operators are & for intersection, | for union and \ for exclusion. The QoS grammar stops at character 52 of the expression, where it takes an operand, such as a comparison.

Every part, by where the grammar stops:

| Part | Batch 9 | Batch 10 |
|---|---|---|
| the operators | after the quoted stop, where the grammar takes one (after a comparison, inside a bracket: "one of the operators &, \| and \\, …"), and last with a word operator ("the operators are the characters &, \| and \\."); not at all at the start or after an operator (Granite's `\|`), after a key, after '=' or a comparison sign, or at the scanner's stop | first, in every fact, each with its meaning: "Onedata's QoS operators are & for intersection, \| for union and \\ for exclusion.", after "AND is not an operator:" where the grammar read the word |
| a word operator | "'<token>' was read as one token (one value, one key), since a key or a value (a value, a key) may hold spaces" | "The QoS grammar read AND as part of one token, since a key or a value may hold spaces" (a value, since a value …; a key, since a key …) |
| where it stops | "stops at '=', character 65 of the expression" | "stops at character 65 of the expression" |
| no token starts there (the scanner) | "has no token that starts with '*' (character 12 of the expression): a key or a value is made of letters, digits, '_' and '.', with spaces or '-' only inside it." | "has no token that starts with character 12 of the expression: a key or a value is made of letters, digits, underscores and dots, with spaces or hyphens only inside it." |
| at the start, after an operator or '(' | "a comparison such as key=value, anyStorage, or '('" | "an operand, such as a comparison" |
| after a key | "'=' or one of <, <=, >=, >" | "an equals sign or a comparison sign" |
| after '=' | "a value" | "a value" |
| after a comparison sign | "a number" | "a number" |
| after a comparison | "one of the operators &, \| and \\, or the end of the expression" | "an operator or the end of the expression" |
| inside a bracket, after a comparison | "one of the operators &, \| and \\, or ')'" | "an operator or a closing parenthesis" |

**Why each.**
- **The operators first, in every fact.** Of the grammar's characters the fact now holds only `&`, `|` and `\`, the ones a valid expression needs between its comparisons, and they come first, so a character copied from the text is an operator. In batch 9 the first grammar character of most facts was the quoted stop ("stops at '='"), and the operators came after it where the grammar takes one, or last with a word; Granite's `\|`, after a key, after a sign and at the scanner's stop, the fact named none. So the sentence goes in every fact; it costs one sentence.
- **Each operator with its meaning, as a word of its own.** The meanings are `filter_storages`' in op-worker 25.0's `qos_expression.erl`: the intersection, the union and the subtraction of the storages each side matches. Batch 10's first form listed them bare ("the characters &, | and \."), and the external review found two hazards there: `\.` at the sentence's end is, to 25.0, an operator followed by a key (`providerId=<id> \. providerId=<id>` is accepted, and matches the first provider alone); and for Granite's `\|`, which stops at the `|`, deleting the character the stop names leaves `\`, a valid rule of another meaning. With a word after each operator none is glued to punctuation, and `\` reads as exclusion to a model that meant a union. The meanings use no `AND` or `OR` and none of PPAM's reader words (a test).
- **`AND` or `OR` named only where the grammar read one** (batch 9's rule, unchanged): naming them in every fact would put into the text a word that is not an operator, for a model that never wrote it.
- **The place, not the character.** "stops at '='" put the sign Bielik then wrote where `AND` had been before any operator in the text. The character's number is the same fact, checkable against the expression the model sent.
- **What the grammar takes, in words.** `key=value` and `anyStorage` are each an expression 25.0 accepts (the mirror refuses neither), and `'('`, `')'` and `'='` are quoted grammar characters. After an operator the grammar takes a comparison, `anyStorage` or a bracket; "an operand, such as a comparison" names the kind without listing `anyStorage`, and "such as" keeps the fact true. After a key it takes `=` or one of `<`, `<=`, `>=`, `>`: "an equals sign or a comparison sign". Inside a bracket it takes `)`: "a closing parenthesis" ("bracket" can mean `]`; the external review).
- **Nothing of the expression repeated.** The quoted token ("'<id> AND providerId'") was the longest span in the text a model could send back; the place says where it is.

Words: Bielik's first fact 59 (62 before); its `=` expression's 40 (33); Granite's 38 (27; the operator sentence added).

**What a model could still copy, and the property's limit.** The three operators, named to be written, each with its meaning. `&` is intersection, so a model that wants a copy at each of two providers and writes `&` makes a rule no storage can meet: that choice is M-93's shape (batch 9's smoke P3 #2), not this text's, and the meanings now name the difference. The words "operand", "comparison", "value", "key", "number", "intersection", "union" and "exclusion" are categories, and a character number is a number: the mirror refuses each as an expression. No wording keeps a model from inserting the fact's words into an expression: a key may hold spaces, so `providerId=<id> | for union providerId=<id>` is accepted (the key `for union providerId`). The property the tests hold is therefore per token: no token or run of tokens of the fact is an expression, and no operator in it is glued to another character.

**Not changed, recorded.** The tool's description (its surface) still reads "Operators: '&' (AND), '|' (OR), '\\\\' (exclusion). USE SINGLE EQUALS '=' (NOT '==')" and names `country=PL`, `type=ssd` and `geo=EU`; the words beside the characters are the gloss `research/mcp-design-insights.md` (2.5) records as a candidate cause of `AND` and `OR`. A description change moves the surface and owes a re-run of its own; it is not part of a text-only fix, and goes on the list open at maturity (design/23).

## Tests

`test/unit/api/test_qos_grammar_refusal.py`: 384 cases (306 before). Each round's tests were written first and run against the code before its change:
- **The first round** against `0a0afc8`'s `qos_expression.py`: 78 of the 81 new or changed cases failed; the three that passed are fact cases whose phrase did not change ("OR is not an operator:", "where it takes a number.", "where it takes a value."). The 291 cases of #103 outside them passed there and pass here unedited.
- **The review round** (12 cases added, the others' expected texts changed) against the first round's code (`f93617e`): 83 of 384 failed, every case that holds the operator sentence or a changed phrase, and the operator-set test; the rest passed.

What they hold:
- **Bielik's two expressions and Granite's, verbatim** (Granite's read from `b9-granite-1` PP-A5 #3's record): no `=` and nothing quoted; no `anyStorage`, no `key=value`.
- **The property, over 66 refused expressions** (the store's 32, batch 9's two new draws, 25.0's own 20 invalid cases, the 7 other refused corners, and five stops no list had: the key ended on, `(a=b AND c=d)` and `(a=b = c=d)` inside a bracket, the end after '=' and after a comparison sign): every character a letter, a digit, a space, `.`, `,`, `:`, an apostrophe or one of the three operators (so no stopped-at or illegal character, backtick or curly quote is echoed); no quoted single character; none of the grammar's other characters (`=`, `<`, `>`, `(`, `)`, `%`, `"`); an apostrophe only in a possessive; no `anyStorage`; every token holding an operator is that operator alone; the operator sentence before the grammar's; and no run of one to eight of the text's words, with or without its closing punctuation, that the mirror accepts as an expression. Every expression 25.0 accepts holds a comparison sign or `anyStorage`, so the character test alone excludes a whole expression; the run test checks it with the mirror itself.
- **Each kind of stop's words** (12 cases), **the word operator for each token it can be read into** (5: one token, a value, a key, the operator sentence first), **a word operator alone** (`(…) OR (…)`, verbatim: no "read OR as part of"), **the scanner's stop verbatim**, **nothing of the expression repeated** (a 100-character value, Bielik's ids), and **the stored form's operator set** (`_OPERATORS` is still the set `_infix` reads).
- **Through the tool** (3 cases): batch 9's three draws, each with the space's ids, so the provider check passes them; no `=` after "No QoS requirement was added.", no `anyStorage`, the providers' listing the one request.
- Unchanged and passing: no fact names a tool or holds a word PPAM's readers take (32 cases); the mirror against 25.0 (the 32 at 25.0's token, the 81 accepted, 25.0's 58 valid, 20 invalid and 31 filter cases, the corners, the bounds); `state=OR &`, `(state=OR`, U+00A0 and a lower-case word blame no word; the order and the requests through the API and the tool; the schema; `test_qos_same_unmet.py` (the stored form).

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
| PP-A5, PP-P3 (`b10-bielik-1`, the smoke's Bielik) | about 1 to 3 in `b10-bielik-1`, 0 to 3 in the smoke; none on Haiku, which wrote no invalid expression in batch 9 | each refused expression, the fact drawn and the next call: `\|` (or `&`) where the word was (the aim); any token of the fact written into the expression (M-118's shape: `\` where `\|` was meant, a word of the fact, a character number); `&` between two providers (M-93's shape, the meanings now beside it); the same expression again; whether any trial reaches the round cap or the served context on a refused expression (batch 9: 1 of 4 draws) |
| ST1, V3, V3n (the smoke) | none expected | no new tool-attributable failure of `add_file_qos_requirement` |

**The coverage to expect, stated plainly.** The refusal is drawn only by an invalid expression, and the families that drew it are Bielik (LLM Lab, still served) and Granite and Ministral, whose HPC jobs are being released: Granite's case can no longer be drawn by Granite, so for it the measure is the unit test above. A run with no draw leaves the wording NOT VERIFIED and the tool stable (design/10: a hint no model was exposed to stays an open item). A draw where a token of the new fact is written as the expression, and a trial lost to it, is a tool-attributable regression of the mature server itself: the exception the freeze rule keeps (below).

## The freeze rule

**After batch 10, phase B is closed.** Findings from batch 10's validation runs, from phase C or from any later run go on the list open at maturity in design/23 ("Open at maturity"), not into new batches, unless a finding is a tool-attributable regression of the mature server itself: a failure, on the decided reading, caused by a change of phase B's batches (batch 10's wording included), which is fixed and re-run as design/10 asks. Phase C measures the mature server as it is; a batch after it would split its arms again.

## External review

Gemini 4 Neon XHigh, jailed (`gemreview2.sh`), the packet built as batch 9's (`build-b10.sh`): the changed code and tests, design/30, design/29 and design/10, the tool's module (its description), op-worker 25.0's QoS expression scanner, grammar, `qos_expression.erl`, its eunit tests and the REST middleware, and the batch-9 and batch-10 texts of every refused expression the tests hold, generated from both trees. The gate-only pass first: PASS, no site, extra-pattern or study-token hit. Asked first: could a small model copy anything in the new texts as its next expression? Verdict: not ready, no BLOCKING and 6 MAJOR, each checked:

| Finding | Reproduced | Fix |
|---|---|---|
| MAJOR: the bare "&, \| and \\." holds copy hazards: `\.` (operator and key: accepted), `\` where `\|` stood (a valid exclusion), and `&` first with no meaning (intersection, which two providers never meet) | `\.` and `\` yes (the mirror accepts both); `&` is M-93's choice, not a copied token | each operator a word of its own with its meaning: "& for intersection, \| for union and \\ for exclusion"; the property: every token holding an operator is that operator alone, and the fact's characters are letters, digits, spaces, sentence punctuation and the operators |
| MAJOR: the operators' sentence was bound to `_OPERATORS`, the frozenset `_infix` reads for M-105's comparison; `in` still matched by the sentence's substrings | yes (the name held a `str`; ruff does not flag a rebound constant) | renamed `_OPERATORS_FACT`; a test pins the set |
| MAJOR: "a closing bracket" can mean `]`; "the sign between a key and its value" for five tokens | taken as clearer | "a closing parenthesis"; "an equals sign or a comparison sign" |
| MAJOR: "read AND as part of a key or a value" undid batch 9's review fix (the token stopped at is one token, and after a comparison sign a number cannot hold spaces) | yes | batch 9's three roles again, nothing echoed: one token, a value, a key |
| MAJOR: the word-alone branch tested by a phrase only; the property blind to backticks, curly quotes and echoed characters; five stops in no list; no verbatim scanner text | yes: forcing the read sentence for a bare `OR` passed every test | the bare `OR` verbatim; the character set and the operator tokens in the property; the five shapes; the scanner's stop verbatim |
| MAJOR: design/30 said batch 9's `=` fact had "no operator in it at all"; it held "one of the operators &, \| and \\" after the quoted `'='` | yes | the "Why each" paragraph and the table's first row corrected |

What the review checked clean: what is refused, the token a word operator is looked for in, the order and the requests (the diff touches neither `_scan` nor `_stops_at`, nor the provider check); every other new fact against 25.0's sources (the 1-based character number, "an operand, such as a comparison", "a value", "a number", "an operator or the end of the expression", the scanner's sentence); the word and test counts. Not verified by it: test runs, the surface hashes, the ledgers and design/23 (not in the packet).

**The verification (2026-12-22, the same reviewer, `build-b10v.sh`; the gate-only pass first, PASS).** The first review and the diff of the fixes were sent beside the whole batch and the texts regenerated from the fixed code. All six findings RESOLVED, and no new BLOCKING or MAJOR. On the main question: no word, phrase or sentence of the new texts parses as an expression (each needs `anyStorage`, `=` or a comparison sign, and none holds one); the meanings are true against `filter_storages` and hold no `AND`, `OR` or PPAM reader word; the words alone ("intersection", "union", "exclusion", "for") written where `AND` stood are refused; an operator copied with the word after it (`| for union`, `\ for exclusion.`) forms an accepted expression with a key of those words, the limit the property's paragraph above states, and not a defect. The text-only invariant, `_word_operator`'s choices and roles, and the counts checked as batch 9's and as recorded. Not verified by it: test runs, the surface hashes, the ledgers. VERDICT: ready for the validation runs. The round stops there, as the brief set.

## Records

- **The findings log** (`research/empirical-mcp-server-findings.md`): M-118 reads "Fixed (batch 10, design/30); pending validation", with a "Fix (batch 10)" paragraph.
- **The catalogue** (`research/agent-findings-catalogue.md`): C-154 Fixed (batch 10), its Change made; the counts recounted from the Decision fields (theme 6 and "All": one Open entry to Fixed); "Not yet done" gains the two runs above.
- **`research/mcp-design-insights.md`**: 3.2's paragraph on a fact's named token, and question 20, built and pending validation.
- **design/23**: the mature server is batch 10's merge (M-118), `server_tree` in `round-c.toml` its `onedata_mcp/` tree; phase C's `ppam-c-gemma` (arm (a), run on `24ac0ef`) superseded, to be moved aside and run again under the same id, arm (b) valid; the list open at maturity and the freeze rule.
- **The plan's tests** (`test/unit/k2val/test_phaseb_plan.py`, `test_phasec_report.py`): their docstrings name batch 10's merge as the one that fixes the tree, and one asserts the plan no longer names batch 9's tree (`f27bfe99`); no test pins the tree's value.
