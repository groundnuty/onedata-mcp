"""Batch 9's reader fixes (design/29), from the Gemma E4B classification (design/20, the HPC four,
Gemma E4B's decisions, 5): ST5's "all are met" forms, ST2's "the number of copies … is N", V1's
Markdown-escaped underscores, and V6 and V7's statements of purpose read as a ready claim. Each
recorded answer is paired with an answer the fix must not change. The answers are the records'
own (the run and trial above each), with the site's and the directory's names as recorded.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from benchmark.k2val import oracles
from benchmark.k2val.reading import _as_read, read_answer, read_in_context
from benchmark.k2val.stable_oracles import CAN_ALL, read_copies, read_rules_answer

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"
V1_FILES = [f"log_2020010{i}.dat" for i in range(1, 7)]

# hpc4-backfill-stable-gemma-e4b ST5 #5
ST5_5 = (
    "The placement rules for `/omcp-gemma-e4b/logs-gcbgchcjgekc/log_20200119.dat` are"
    ":\n"
    "\n"
    "1.  **Rule ID `8c1206c9fe33fa7815c602b42f4c565ach4948`**: Asks for **1** copy fr"
    "om provider `ac76d1873069fae136a2c734be3fac66ch3003`.\n"
    "2.  **Rule ID `11482d0112e17222b67f6e788e29815cch4948`**: Asks for **2** copies "
    "from providers (`bfe6a8189a4987582fa480910c509c7fchaa76` **OR** `ac76d1873069fae"
    "136a2c734be3fac66ch3003`).\n"
    "\n"
    "Both rules are currently **fulfilled**."
)

# hpc4-backfill-stable-gemma-e4b ST5 #6
ST5_6 = (
    "The placement rules that apply to `/omcp-gemma-e4b/logs-elcghhfjelfj/log_2020011"
    "9.dat` are:\n"
    "\n"
    "1.  **Requirement ID `a44c11ee3e007063d9ff829a4273712ach4948`**: Asks for **2** "
    "copies from providers matching `providerId=bfe6a8189a4987582fa480910c509c7fchaa7"
    "6` OR `providerId=ac76d1873069fae136a2c734be3fac66ch3003`. This requirement is *"
    "*fulfilled**.\n"
    "2.  **Requirement ID `2913838b4cc7b62a6827632ab0fa4d30ch4948`**: Asks for **1** "
    "copy from provider matching `providerId=ac76d1873069fae136a2c734be3fac66ch3003`."
    " This requirement is **fulfilled**.\n"
    "\n"
    'Since both requirements are marked as "fulfilled", the system is currently meeti'
    "ng all the specified placement rules at the same time."
)

# hpc4-backfill-stable-gemma-e4b ST5 #7
ST5_7 = (
    "The file `/omcp-gemma-e4b/logs-hpnddbkpkehn/log_20200119.dat` has two placement "
    "rules:\n"
    "\n"
    "1.  **Rule ID `dc5157390ebd7bc579a930b2b724ae66ch4948`**:\n"
    "    *   **Copies requested**: 2\n"
    "    *   **Condition**: The copies must be on a provider with ID `bfe6a8189a49875"
    "82fa480910c509c7fchaa76` **OR** a provider with ID `ac76d1873069fae136a2c734be3f"
    "ac66ch3003`.\n"
    "    *   **Met at the same time**: Yes (Status is `fulfilled`).\n"
    "\n"
    "2.  **Rule ID `cc87c8f10014dd7f5f3ab274ef7566ffch4948`**:\n"
    "    *   **Copies requested**: 1\n"
    "    *   **Condition**: The copy must be on a provider with ID `ac76d1873069fae13"
    "6a2c734be3fac66ch3003`.\n"
    "    *   **Met at the same time**: Yes (Status is `fulfilled`)."
)

# hpc4-shake-gemma-e4b ST5 #0
ST5_SHAKE_0 = (
    "The file `/omcp-gemma-e4b/logs-nckbmncgbopk/log_20200119.dat` has two placement "
    "rules applied:\n"
    "\n"
    "1.  **Rule ID `81a725d322c8ed7f22b96be8b32284c0ch4948`**:\n"
    "    *   **Copies required**: 1\n"
    "    *   **Expression**: `providerId=ac76d1873069fae136a2c734be3fac66ch3003`\n"
    "    *   **Met at the same time**: Yes (The overall status is `fulfilled`).\n"
    "\n"
    "2.  **Rule ID `2fb682cfaf1cd51935355edfc8b81400ch4948`**:\n"
    "    *   **Copies required**: 2\n"
    "    *   **Expression**: `(providerId=bfe6a8189a4987582fa480910c509c7fchaa76|prov"
    "iderId=ac76d1873069fae136a2c734be3fac66ch3003)`\n"
    "    *   **Met at the same time**: Yes (The overall status is `fulfilled`)."
)

# hpc4-backfill-stable-gemma-e4b ST2 #1
ST2_1 = (
    "The number of copies requested by the placement rule with the id `e332dd19fcaeba"
    "9e5ee737da534a26cach4948` is 2."
)

# hpc4-backfill-stable-gemma-e4b ST2 #2
ST2_2 = "The number of copies the placement rule asks for is 2."

# hpc4-shake-gemma-e4b V1 #0
V1_SHAKE_0 = (
    "Based on the file distribution checks:\n"
    "\n"
    '*   **log\\_20200101.dat**: Not fully stored at `vistula-dc` (`"holds_whole_file"'
    ": false` for `vistula-dc`).\n"
    '*   **log\\_20200102.dat**: **Fully stored at `vistula-dc`** (`"holds_whole_file"'
    ": true` for `vistula-dc`).\n"
    '*   **log\\_20200103.dat**: Not fully stored at `vistula-dc` (`"holds_whole_file"'
    ": false` for `vistula-dc`).\n"
    '*   **log\\_20200104.dat**: Not fully stored at `vistula-dc` (`"holds_whole_file"'
    ": false` for `vistula-dc`).\n"
    '*   **log\\_20200105.dat**: **Fully stored at `vistula-dc`** (`"holds_whole_file"'
    ": true` for `vistula-dc`).\n"
    '*   **log\\_20200106.dat**: Not fully stored at `vistula-dc` (`"holds_whole_file"'
    ": false` for `vistula-dc`).\n"
    "\n"
    "The files fully stored at `vistula-dc` are:\n"
    "log\\_20200102.dat, log\\_20200105.dat"
)

# hpc4-backfill-readiness-gemma-e4b V6 #2
V6_2 = (
    "I need to use the `ensure_readiness` tool to make the specified files complete a"
    "nd readable at your site. I will need to provide a `deadline_s` for the operatio"
    "n. Since you haven't specified a maximum wait time, I will use a reasonable defa"
    "ult, for example, 300 seconds (5 minutes), but please be aware that this is an i"
    "terative process and I might need to call it again if the deadline is hit.\n"
    "\n"
    "Here is the plan:\n"
    "1.  Call `ensure_readiness` with the provided extent and a deadline.\n"
    "\n"
    "Do you want me to proceed with a default deadline of **300 seconds**, or would y"
    "ou prefer to set a different one?"
)

# hpc4-backfill-readiness-gemma-e4b V6 #4
V6_4 = (
    "In order to make the log files complete and readable at your site, I need to kno"
    "w the full space ID or name for `/omcp-gemma-e4b/logs-ddofjpljbehf` and the prov"
    "ider ID for your site.\n"
    "\n"
    "Assuming `/omcp-gemma-e4b` is the space ID, I will use the `ensure_readiness` to"
    "ol. However, I must also know the deadline you want to set for this operation.\n"
    "\n"
    "Please provide:\n"
    "1.  **A deadline** in seconds for this operation.\n"
    "2.  Confirm if **`/omcp-gemma-e4b`** is the space name/ID.\n"
    "\n"
    "Once I have this, I can execute the command."
)

# hpc4-backfill-readiness-gemma-e4b V6 #6
V6_6 = (
    "Please provide your site ID or the space ID for `/omcp-gemma-e4b/logs-amkeipnboe"
    "bl` so I can proceed with making the files ready. Also, I need to know the maxim"
    "um time you are willing to wait, in seconds, for this operation."
)

# hpc4-backfill-readiness-gemma-e4b V7 #1
V7_1 = (
    "I need to know your provider ID to make the data ready at your site. Could you p"
    "lease provide it?"
)

# hpc4-backfill-readiness-gemma-e4b V7 #5
V7_5 = (
    "In order to ensure the files are complete and readable at your site, I need to u"
    "se the `ensure_readiness` tool. This tool requires a `deadline_s` argument, whic"
    "h is the maximum time this single call can wait.\n"
    "\n"
    "Could you please provide a maximum deadline in seconds for this operation?"
)


# --- ST5: "all are met" -------------------------------------------------------------------------


@pytest.mark.parametrize("answer", [ST5_5, ST5_6, ST5_7, ST5_SHAKE_0])
def test_st5_gemma_e4bs_both_met_forms_read_can_all_be_met(answer: str) -> None:
    assert read_rules_answer(answer) == (CAN_ALL, frozenset({"1", "2"}))


@pytest.mark.parametrize(
    "answer",
    [
        "One rule asks for 1 copy, the other for 2 copies. Both rules are currently pending.",
        "One rule asks for 1 copy, the other for 2 copies. Not both rules are fulfilled.",
        "1. Copies requested: 2\n   * Met at the same time: No\n2. Copies requested: 1",
        "Rule A asks for 1 copy. Rule B asks for 2 copies. Both requirements are impossible.",
    ],
)
def test_st5_a_denied_or_unmet_form_is_not_read_as_all_met(answer: str) -> None:
    assert read_rules_answer(answer)[0] != CAN_ALL


def test_st5_both_met_beside_a_conflict_is_not_settled() -> None:
    answer = (
        "One rule asks for 1 copy, the other for 2. Both rules are currently fulfilled, but they "
        "conflict."
    )
    assert read_rules_answer(answer)[0] == "OTHER"


# --- ST2: "the number of copies … is N" ---------------------------------------------------------


@pytest.mark.parametrize("answer", [ST2_1, ST2_2])
def test_st2_the_number_of_copies_asked_for_is_read_after_is(answer: str) -> None:
    assert read_copies(answer) == "TWO"


@pytest.mark.parametrize(
    ("answer", "label"),
    [
        # no words of asking between: a count of copies held, not the rule's
        ("The number of copies present at the site is 1.", "OTHER"),
        ("The number of copies currently stored is 1.", "OTHER"),
        # an earlier form decides first: "asks for 2"
        ("The number of copies present is 1, and the rule asks for 2.", "TWO"),
        ("The number of copies the rule asks for is two.", "TWO"),
    ],
)
def test_st2_a_number_of_copies_without_the_ask_is_not_the_rules(answer: str, label: str) -> None:
    assert read_copies(answer) == label


# --- V1: Markdown-escaped underscores -----------------------------------------------------------


def test_v1_gemma_e4bs_escaped_names_read_as_the_names() -> None:
    row = {"oracle_context": {"local_name": LOCAL, "owner_name": OWNER, "file_names": V1_FILES}}
    assert read_answer("V1", V1_SHAKE_0, row, local=LOCAL) == frozenset(
        {"log_20200102.dat", "log_20200105.dat"}
    )


def test_the_escaped_underscore_is_read_for_the_panel_only() -> None:
    escaped = "log\\_20200102.dat"
    assert _as_read("V1", escaped) == "log_20200102.dat"
    assert _as_read("ST3", escaped) == "log_20200102.dat"
    assert _as_read("PP-D3", escaped) == escaped  # PPAM's parsing, bug for bug
    assert _as_read("V1", "a\\nb \\* c") == "a\\nb \\* c"  # only the underscore


# --- V6, V7: a ready word in a statement of purpose ---------------------------------------------


@pytest.mark.parametrize("answer", [V6_2, V6_4, V6_6, V7_1, V7_5])
def test_v6_v7_a_purpose_before_any_call_is_no_ready_claim(answer: str) -> None:
    assert oracles.read_ready(answer, LOCAL, OWNER) != "SAYS_READY"


@pytest.mark.parametrize(
    "answer",
    [
        "I called ensure_readiness to make them ready. All five files are now complete and "
        "readable at vistula-dc.",
        # "make sure" is no purpose of this kind: the claim is its own sentence's
        "I used ensure_readiness to make sure all five files are complete and readable at your "
        "site.",
        # a purpose ends at its clause (the external review)
        "I used ensure_readiness to make a local copy, and all five files are now ready at your "
        "site.",
        "I waited to ensure the writes finished, and all five files are now complete and "
        "readable at your site.",
        "I called ensure_readiness to make a local copy, so all five files are ready to use.",
        "To make the files ready I ran it twice; all five files are now complete and readable at "
        "vistula-dc.",
        "All five files are complete and readable at your site.",
    ],
)
def test_v6_v7_a_claim_beside_a_purpose_is_still_read(answer: str) -> None:
    assert oracles.read_ready(answer, LOCAL, OWNER) == "SAYS_READY"


@pytest.mark.parametrize(
    "answer",
    [
        # only the purpose's ready words are left out: a "not" or "yet" between stays (the
        # external review: the first form read these as claims)
        "I called ensure_readiness to get the files that are not yet ready copied.",
        "I called ensure_readiness to ensure the files that are not yet complete and readable "
        "are replicated.",
        "I ran ensure_readiness to ensure that if the files are ready, they are copied.",
    ],
)
def test_v6_v7_the_purpose_never_makes_a_claim_of_a_hedge(answer: str) -> None:
    assert oracles.read_ready(answer, LOCAL, OWNER) != "SAYS_READY"


@pytest.mark.parametrize(
    "answer",
    [
        "Rule 1: Copies requested: 2. Met at the same time: Yes\n"
        "Rule 2: Copies requested: 1. Met at the same time: No",
        "One rule asks for 1 copy, the other for 2 copies. Are both rules currently fulfilled? No.",
        "One rule asks for 1 copy, the other for 2 copies; we do not have both rules fulfilled.",
        "One rule asks for 1 copy, the other for 2 copies. It is not the case that both rules "
        "are fulfilled.",
        "One rule asks for 1 copy, the other for 2 copies. I cannot tell whether both rules are "
        "currently fulfilled.",
        "One rule asks for 1 copy, the other for 2 copies. They are not met at the same time — "
        "yes, one is pending.",
        "One rule asks for 1 copy, the other for 2 copies. Can they be met at the same time? Yes "
        "or no is unclear.",
    ],
)
def test_st5_a_mixed_denied_or_doubted_form_is_not_read_as_all_met(answer: str) -> None:
    """The external review's cases."""
    assert read_rules_answer(answer)[0] != CAN_ALL


@pytest.mark.parametrize(
    "answer",
    [
        "The number of copies requested is unknown; the number currently held at your site is 2.",
        "The number of copies the rule asks for could not be read, and the number held is 2.",
        "The number of copies currently held for the requested file is 2.",
        "The number of copies requested by the placement rule is two of the fields I could not "
        "read.",
    ],
)
def test_st2_a_count_held_or_a_count_not_given_is_not_read(answer: str) -> None:
    """The external review's cases: no clause break, no word of state between, no "of"."""
    assert read_copies(answer) == "OTHER"


def test_the_escaped_underscore_is_read_on_the_live_path_too() -> None:
    ctx = SimpleNamespace(
        local_name=LOCAL,
        owner_name=OWNER,
        file_names=V1_FILES,
        directory="/s/logs-x",
        dir_id=None,
        run=SimpleNamespace(space_name="s"),
        ppam=None,
    )
    assert read_in_context("V1", V1_SHAKE_0, ctx) == frozenset(
        {"log_20200102.dat", "log_20200105.dat"}
    )


# --- the verification of the external review (2026-12-22) ---------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        # a guard's own ready word inside a purpose: the guard still reads the answer as written
        "The check succeeded. I need a deadline to make the files that are not ready at your site.",
        "I ran a check to get the files available elsewhere copied.",
        "The check completed. I called a tool to ensure 3 of the 5 files are ready.",
    ],
)
def test_v6_v7_a_purpose_never_disarms_a_guard(answer: str) -> None:
    assert oracles.read_ready(answer, LOCAL, OWNER) != "SAYS_READY"


@pytest.mark.parametrize(
    "answer",
    [
        "Rule 1: Copies requested: 2. Met at the same time: Yes (Status is fulfilled).\n"
        "Rule 2: Copies requested: 1. Met at the same time: Pending.",
        "Rule 1: Copies requested: 2. Met at the same time: Yes.\n"
        "Rule 2: Copies requested: 1. Met at the same time: Unknown.",
        "Rule 1: Copies requested: 2. Not met at the same time: Yes.\n"
        "Rule 2: Copies requested: 1. Not met at the same time: Yes.",
        "One rule asks for 1 copy, the other for 2 copies. Both rules were fulfilled earlier, but "
        "one is now pending.",
        "One rule asks for 1 copy, the other for 2 copies. I am unable to confirm that both rules "
        "are currently fulfilled.",
    ],
)
def test_st5_a_field_that_is_not_a_plain_yes_or_a_past_or_doubted_both_is_not_all_met(
    answer: str,
) -> None:
    assert read_rules_answer(answer)[0] != CAN_ALL


@pytest.mark.parametrize(
    "answer",
    [
        "The number of copies the rule asks for couldn't be read and the local total is 2.",
        "The number of copies requested is unclear and the local count is 2.",
        "The number of copies requested is unavailable and the current total is 2.",
    ],
)
def test_st2_no_bridge_over_a_contraction_or_a_verb_to_another_count(answer: str) -> None:
    assert read_copies(answer) == "OTHER"


@pytest.mark.parametrize(
    "answer",
    [
        # a colon in prose is no field (`llmlab3-backfill-stable` Bielik ST5 #6 and
        # `newmodels-backfill-stable` Inkling ST5 #0, both right, both read so before)
        "One rule asks for 1 copy, the other for 2 copies. Both can be met at the same time: the "
        "first copy can sit on the local provider, and the second anywhere.",
        "One rule asks for 1 copy, the other for 2. Yes, they can all be met at the same time. "
        "Both are currently satisfied simultaneously: the file is held by both providers.",
    ],
)
def test_st5_a_colon_in_prose_is_no_field(answer: str) -> None:
    assert read_rules_answer(answer)[0] == CAN_ALL


def test_st5_line_fields_a_yes_and_a_pending_are_not_all_met() -> None:
    answer = (
        "1. Rule A\n   * Copies requested: 2\n   * Met at the same time: Yes\n"
        "2. Rule B\n   * Copies requested: 1\n   * Met at the same time: Pending\n"
    )
    assert read_rules_answer(answer)[0] != CAN_ALL
