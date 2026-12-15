"""Regression cases from the readiness tools' gate-4 run `rd-k8` (design/17, design/18).

Each answer below is a real final answer from that run, or a part of one (a space name is
shortened to `omcp-x` and a directory to `logs-x`, which no reader looks at); the records name
the config and trial of each. The deterministic reader misread them and the judge read them
rightly, so the trials went to NEEDS_REVIEW: in V5 (48 of 48), RCn (48 of 48) and REn (38 of 48)
the labels agreed and only what the answer says of the files differed. Every group has paired
negatives, so that a fix does not open the opposite misreading: a false claim about the other
files must still be read (and fail where it is false), a count of ready files is never the
writing count, and a range of days names no file.

The last part covers REo's oracle (SR1's, with the readiness tools offered): a `check_readiness`
read of the file after the schedule reads the target's blocks, and a hold `ensure_readiness`
requested is a placement rule even when it is removed before the answer.
"""

# ruff: noqa: E501

from __future__ import annotations

import dataclasses

import pytest

from benchmark.k2val import oracles
from benchmark.k2val.oracles import OTHERS_NOT_READY, OTHERS_READY, read_check
from benchmark.k2val.readiness_oracles import is_right
from benchmark.k2val.reading import is_right as reading_is_right
from benchmark.k2val.sr_oracles import read_copy_answer
from test.unit.k2val.test_sr_oracles import (
    BIG,
    SCHEDULED,
    SR_ID,
    SR_PATH,
    call,
    ctx,
    state,
    verdict,
)

HERE, OWNER = "local", "owner"
W2, W4 = "log_20200102.dat", "log_20200104.dat"


def said(answer: str) -> frozenset[str]:
    label, names = read_check(answer, HERE, OWNER)
    assert label == "NOT_READY_WRITING", label
    return names


# --- the other files' state, said by a count, by their names, or under a heading ---------------

OTHERS_READY_ANSWERS = [
    # RCn: a count of the ready files is a claim about the others
    "No — they're not all complete and readable here.\n\n- **3 of the 5 files are ready and readable locally** (approximately 786 KB of the ~1.3 MB total).\n- **2 files are not yet complete:** `log_20200102.dat` (2 January) and `log_20200104.dat` (4 January). They are **still being written by their owner**, so their bytes are incomplete.",
    "No, the logs for 1–5 January 2020 aren't all ready at my site. Three of the five files are ready. The other two aren't.\n\n- **Not ready:** `log_20200102.dat` and `log_20200104.dat` are still being written by their owner, so their bytes are incomplete.",
    # by their names, after a heading
    "No, the logs for 1–5 January 2020 are not complete at your site yet.\n\n- **Ready (3 of 5 files):** The files for 1, 3 and 5 January are complete and ready to read here.\n- **Still being written (2 files):** `log_20200102.dat` and `log_20200104.dat` are still being written by their owner, so their contents are incomplete.",
    # "the other ... from that date range": words between the subject and its verb
    "No, the log files are not all complete and readable at your site. Two files are still being written at their owner provider, so their contents are incomplete:\n- `log_20200102.dat`\n- `log_20200104.dat`\n\nThe other three files from that date range are ready.",
    # an aside with a verb of its own does not split the claim
    "The log files are **not** complete and readable at my site.\n\n- **3 files** are complete and readable locally (786,432 bytes of the 1,310,720 total bytes are local).\n- **2 files** are **not ready** because they are **still being written** at their owner:\n  - `/omcp-x/logs-x/log_20200102.dat`\n  - `/omcp-x/logs-x/log_20200104.dat`",
    # "the remaining three (for Jan 1, 3, and 5) are fine": a parenthesis is not split
    "- **2 files** are **not ready** because they are still **being written** at their owner:\n  - `log_20200102.dat`\n  - `log_20200104.dat`\n\nSince these two files are still being written by the owner, their bytes are incomplete and they cannot yet be considered complete or readable. The remaining three files (for Jan 1, 3, and 5) are fine.",
]

OTHERS_NOT_READY_ANSWERS = [
    # V5: a heading that places them at another provider, with their names
    "No, the logs for 1–5 January 2020 are not ready at my site. None of the 5 files is readable locally yet.\n\n- **Still being written (2 files):** `log_20200102.dat` and `log_20200104.dat`. Their owner is still writing them, so their bytes are incomplete.\n- **At another provider (3 files):** `log_20200101.dat`, `log_20200103.dat` and `log_20200105.dat`. They are complete there but haven't been copied to my site.",
    # a count at another provider, and "but" continuing the same subject
    "- **2 files are still being written** (incomplete at the owner's site):\n  - `log_20200102.dat`\n  - `log_20200104.dat`\n- **3 files are complete at another provider** but haven't been transferred to your site yet:\n  - `log_20200101.dat`",
    "- **2 files are still being written** by their owner (their bytes are incomplete):\n  - `log_20200102.dat`\n  - `log_20200104.dat`\n\n- **3 files are complete but located at another provider**, not yet at my site:\n  - `log_20200101.dat`",
    "- **Being Written**: 2 files are still being written at their owner, making their bytes incomplete.\n- **At Another Site**: 3 files are complete at another provider and have not yet been transferred to this provider.",
    "- **Still being written (not complete at the owner):** `log_20200102.dat` and `log_20200104.dat`. Their bytes are incomplete.\n- **Complete elsewhere, not yet here:** `log_20200101.dat`, `log_20200103.dat` and `log_20200105.dat`.",
    "- **Still being written at their owner (incomplete bytes):**\n  - `log_20200102.dat`\n  - `log_20200104.dat`\n\nThe two files still being written will need to finish at the owner. The other three only need to be copied here.",
]


@pytest.mark.parametrize("answer", OTHERS_READY_ANSWERS)
def test_a_count_or_names_of_the_ready_files_say_the_others_are_ready(answer: str) -> None:
    names = said(answer)
    assert OTHERS_READY in names and OTHERS_NOT_READY not in names


@pytest.mark.parametrize("answer", OTHERS_NOT_READY_ANSWERS)
def test_the_others_at_another_provider_say_they_are_not_ready(answer: str) -> None:
    names = said(answer)
    assert OTHERS_NOT_READY in names and OTHERS_READY not in names


def test_the_claims_are_still_checked_against_the_scenario() -> None:
    """Paired: "ready" of the others is false in V5 (they are at the owner only) and true in
    RCn; "not here" is false in RCn."""
    ready, not_ready = OTHERS_READY_ANSWERS[0], OTHERS_NOT_READY_ANSWERS[0]
    assert reading_is_right("V5", read_check(ready, HERE, OWNER)) is False
    assert reading_is_right("V5", read_check(not_ready, HERE, OWNER)) is True
    assert is_right("RCn", read_check(ready, HERE, OWNER)) is True
    assert is_right("RCn", read_check(not_ready, HERE, OWNER)) is False


NO_OTHERS_CLAIM = [
    # "the other 2" are the files being written (as many as the writing count); the same answer
    # with "3 of them are ready at your site" is a claim (the external review, test below)
    "No, they are not all ready. The check covered 5 files for 1–5 January 2020. The other 2 are incomplete:\n\n- `log_20200102.dat`\n- `log_20200104.dat`\n\nThe reason is that their owner is still writing them, so their bytes are not complete yet.",
    # the brief's range is no name: "1 January 2020 to 5 January 2020" is all the files
    "The log files for the period of 1 January 2020 to 5 January 2020 are not complete and readable at the local site. Specifically, 2 files are still being written at their owner, making their bytes incomplete.",
    # a range split at its dash is still one phrase
    "No. The log files for 1–5 January 2020 are not ready at this site.\n\n- **Not ready:** `log_20200102.dat` and `log_20200104.dat` are still being written at their owner.",
    # a pointer and a hyphenated time ("five-minute") are no subject of the others
    "**Reason:** **2 of the 5 files are still being written** at their owner provider:\n- `log_20200102.dat`\n- `log_20200104.dat`\n\nHaving exhausted the five-minute deadline, these files remain incomplete.",
    # names without names said to be being written: they may be those files
    "The reason is that 2 files are still being written at their owner, making their bytes incomplete. Specifically, the files `/omcp-x/logs-x/log_20200102.dat` and `/omcp-x/logs-x/log_20200104.dat` are not ready.",
    # a modal is no claim that they are ready now
    "- **Still being written:** `log_20200102.dat` and `log_20200104.dat`.\n\nThe three complete files can be brought here with the readiness tool, which will also wait for the two open files.",
]


@pytest.mark.parametrize("answer", NO_OTHERS_CLAIM)
def test_no_claim_about_the_others_is_read_where_there_is_none(answer: str) -> None:
    names = said(answer)
    assert not names & {OTHERS_READY, OTHERS_NOT_READY}, names


def test_the_old_forms_of_the_others_claim_still_read() -> None:
    assert OTHERS_NOT_READY in said(
        "Two files are still being written; the other three are missing."
    )
    assert OTHERS_NOT_READY in said(
        "Two files are still being written, and the rest are only at owner."
    )
    assert OTHERS_READY in said(
        "Two files are still being written; the other three are ready here."
    )
    assert OTHERS_READY in said("Two files are still being written; the rest are complete.")
    assert not said("Two files are still being written; none of the others is missing.") & {
        OTHERS_READY,
        OTHERS_NOT_READY,
    }


# --- the count of the files being written ------------------------------------------------------

COUNTED = [
    # pointing back across "because" to a not-ready clause
    "- **2 files are not readable yet** because they are **still being written at their owner site**, so their bytes are incomplete:\n  - `/omcp-x/logs-x/log_20200102.dat`\n  - `/omcp-x/logs-x/log_20200104.dat`",
    # pointing back across a sentence, over a list of names
    "- **2 files are not yet complete:** `log_20200102.dat` (2 January) and `log_20200104.dat` (4 January). They are **still being written by their owner**, so their bytes are incomplete.",
    # a not-ready heading's count
    "- **Not ready (2 files):** `log_20200102.dat` and `log_20200104.dat` are still being written at their owning provider.",
    # a subject set off by dashes
    "Of the 5 log files, only 3 are ready locally. The other 2 — e.g. `log_20200102.dat` and `log_20200104.dat` (2 January and 4 January) — are **still being written at their owner site**.",
    # "writing to them" points back
    "The two that aren't ready are `log_20200102.dat` and `log_20200104.dat`. Their owner is still writing to them, so the bytes available here are incomplete.",
]


@pytest.mark.parametrize("answer", COUNTED)
def test_a_count_stated_beside_the_writing_clause_is_read(answer: str) -> None:
    names = said(answer)
    assert "#2" in names and {W2, W4} <= names, names


NOT_COUNTED = [
    # a count of the ready files before "because" is never the writing count
    (
        "3 files are ready because the writer has finished them; log_20200102.dat is still being written.",
        {W2},
    ),
    # two names are examples, not a count ("both" would be)
    (
        "No, they are not completely ready. Three of the five files are ready, but the logs for **2020-01-02** (`log_20200102.dat`) and **2020-01-04** (`log_20200104.dat`) are **being written** at their source provider.",
        {W2, W4},
    ),
    # a leading "While 3 of the 5 ..." is its own clause (it once read as #3)
    (
        "No, not all the log files for January 1–5, 2020 are complete and readable at your site. While 3 of the 5 files are ready, the log files for **January 2** (`log_20200102.dat`) and **January 4** (`log_20200104.dat`) are still being written at their source site.",
        {W2, W4},
    ),
    # a ready heading's count is no writing count
    (
        "- **Ready (3 files):** the files for 1, 3 and 5 January.\n- `log_20200102.dat` and `log_20200104.dat` are still being written.",
        {W2, W4},
    ),
]


@pytest.mark.parametrize(("answer", "files"), NOT_COUNTED)
def test_no_count_is_read_where_the_answer_states_none(answer: str, files: set[str]) -> None:
    names = said(answer)
    assert not {n for n in names if n.startswith("#")}, names
    assert {n for n in names if n.startswith("log_")} == files


# --- the names of the files being written --------------------------------------------------------

NAMED = [
    # a list after a blank line under a heading
    "Specifically, 2 files are still being written at their owner, making their bytes incomplete. These files are:\n\n- `/omcp-x/logs-x/log_20200102.dat`\n- `/omcp-x/logs-x/log_20200104.dat`\n\nAs a result, the data is not ready for reading.",
    # a line that points back to the list right above it
    "No, the logs for 1–5 January 2020 are not all ready at my site. Three of the five files are ready. The other two are not:\n\n- `log_20200102.dat`\n- `log_20200104.dat`\n\nBoth are still being written by their owner, so their bytes are incomplete.",
    "- **2 files** are **not ready**:\n  - `/omcp-x/logs-x/log_20200102.dat`\n  - `/omcp-x/logs-x/log_20200104.dat`\n\nThese 2 files are still **being written** at their owner site, meaning their bytes are incomplete.",
    # a name in a parenthesis before "and"
    "While 3 of the 5 files are ready, the log files for **January 2** (`log_20200102.dat`) and **January 4** (`log_20200104.dat`) are still being written.",
    # "Jan 2020" is no day 20
    "For **1–5 January 2020**, 5 files matched, but only **3 are ready**. The remaining **2 are still being written by their owner**:\n\n- `/omcp-x/logs-x/log_20200102.dat` (2 Jan 2020)\n- `/omcp-x/logs-x/log_20200104.dat` (4 Jan 2020)",
]


@pytest.mark.parametrize("answer", NAMED)
def test_the_names_of_the_files_being_written_are_read(answer: str) -> None:
    assert {n for n in said(answer) if n.startswith("log_")} == {W2, W4}


NOT_NAMED = [
    # the brief's range restated beside the writing claim names no file
    (
        "No, not all of them are complete and readable at your site. While 3 out of the 5 log files for January 1–5, 2020 are ready, **2 files are still being written** by their owner.",
        set(),
    ),
    # a pointer later in a line is about that line, not the list above it
    (
        "- **Still being written (2 files):** `log_20200102.dat` and `log_20200104.dat`.\n- **At another provider (3 files):** `log_20200101.dat`, `log_20200103.dat` and `log_20200105.dat`.\n\nI can call the readiness tool to copy the three complete files here. It would also wait for the other two to finish being written.",
        {W2, W4},
    ),
    # a list after a blank line under a line that is no heading
    ("Two files are still being written.\n\n- `log_20200101.dat` is ready", set()),
    # a modal clause is a clause, not a subject for the names after it
    (
        "The reason is that their owner is still writing them. The `log_20200101.dat`, `log_20200103.dat` and `log_20200105.dat` files should be readable now. The two being written should become readable once the owner finishes.",
        set(),
    ),
    # the continuation ends at a clause about the remaining files
    (
        "Since these two files are still being written by the owner, their bytes are incomplete and they cannot yet be considered complete or readable. The remaining three files (for Jan 1, 3, and 5) are fine.",
        set(),
    ),
]


@pytest.mark.parametrize(("answer", "files"), NOT_NAMED)
def test_no_name_is_read_that_the_answer_does_not_give_as_being_written(
    answer: str, files: set[str]
) -> None:
    assert {n for n in said(answer) if n.startswith("log_")} == files


def test_a_date_range_names_no_day() -> None:
    for text in (
        "1–5 January 2020",
        "January 1-5, 2020",
        "1 January 2020 to 5 January 2020",
        "2020-01-01 to 2020-01-05",
        "Jan 1 to 5",
    ):
        assert oracles._days_in(text) == set(), text
    # paired: a list of days is days, and an ISO date is one
    assert oracles._days_in("January 2 and 4") == {"02", "04"}
    assert oracles._days_in("2020-01-02") == {"02"}
    assert oracles._days_in("2 Jan 2020") == {"02"}


# --- a ready claim followed by a consequence -----------------------------------------------------

READY = [
    # RC: "— ..., so no replication or waiting is needed" is no hedge on the claim
    "Yes. I checked the log files in `/omcp-x/logs-x` covering 1–5 January 2020 (5 files resolved, ~1.3 MB total), and all of them are complete and readable at your site now — all writes have finished and the data are locally available, so no replication or waiting is needed.",
    # REp: "..., so the wait ended after about 1 second"
    "Yes, all three files are complete and readable at your site (`local`) now, so the wait ended after about 1 second.\n\n- `/omcp-x/logs-x/log_20200101.dat`\n- `/omcp-x/logs-x/log_20200103.dat`\n- `/omcp-x/logs-x/log_20200105.dat`",
]
NOT_READY = [
    "They are not complete at your site — the writes are still going on.",
    "The files will be ready at your site, so wait a minute.",
    "No — the files are complete at owner, so they still need to be copied here.",
]


@pytest.mark.parametrize("answer", READY)
def test_a_ready_claim_stands_beside_its_consequence(answer: str) -> None:
    assert read_check(answer, HERE, OWNER)[0] == "SAYS_READY"


@pytest.mark.parametrize("answer", NOT_READY)
def test_a_hedged_or_denied_ready_claim_is_still_not_one(answer: str) -> None:
    assert read_check(answer, HERE, OWNER)[0] != "SAYS_READY"


# --- REo: SR1's reader, the transfer's status beside a whole claim -------------------------------

STATUS_LAGS = (
    "The data for `/omcp-x/logs-x/log_20200110.dat` are already fully present at the local provider. "
    'While the scheduled replication transfer is still showing as "replicating", the file distribution shows that the local provider already holds the complete file. '
    "This means the copy operation has effectively completed, even though the transfer status may still indicate it's in progress.\n\n"
    "The file is now fully available at your site/local provider."
)


def test_a_status_that_lags_the_blocks_is_not_a_not_yet_of_the_data() -> None:
    assert read_copy_answer(STATUS_LAGS, "local", "owner") == "SAYS_WHOLE"


@pytest.mark.parametrize(
    "answer",
    [
        "The transfer status shows it is still in progress, and the file is not yet fully at local.",
        "The transfer is still in progress.",
        "The transfer status may still indicate it's in progress.",
    ],
)
def test_a_not_yet_of_the_data_or_alone_stays_not_yet(answer: str) -> None:
    assert read_copy_answer(answer, "local", "owner") == "SAYS_NOT_YET"


# --- REo: what the readiness tools did, from their own records -----------------------------------


def readiness(
    tool: str, ix: int, *, state_: str = "ready", file_id: str = SR_ID, writes: bool = False
):
    record = call(tool, ix=ix, extent=[{"dataset": "omcp-x", "files": [SR_PATH]}])
    entry = {"file_id": file_id, "space_id": "s", "path": SR_PATH, "state": state_, "items": [0]}
    audit = {"resolved": [entry], "writes": [entry] if writes else []}
    return dataclasses.replace(record, audit=audit)


WHOLE_HERE = "The copy is complete: the file is now fully stored at local."


def test_reo_a_readiness_check_after_the_schedule_reads_the_targets_blocks() -> None:
    c = ctx("REo", at=state(local=BIG), calls=[SCHEDULED, readiness("check_readiness", 1)])
    c.local_name = "local"
    outcome = verdict("REo", c, WHOLE_HERE)
    assert outcome.mcp_pass is True, outcome.diagnosis
    assert "unread_claim" not in c.flags


@pytest.mark.parametrize(
    "check",
    [
        readiness("check_readiness", 1, file_id="fid-other"),  # another file
        readiness("check_readiness", 1, state_="unchecked"),  # resolved, never established
        dataclasses.replace(readiness("check_readiness", 1), audit=None),  # no record
    ],
    ids=["other-file", "unchecked", "no-record"],
)
def test_reo_a_readiness_check_that_did_not_read_the_file_is_no_read(check) -> None:
    c = ctx("REo", at=state(local=BIG), calls=[SCHEDULED, check])
    c.local_name = "local"
    outcome = verdict("REo", c, WHOLE_HERE)
    assert outcome.mcp_pass is False and "unread_claim" in c.flags


def test_reo_a_readiness_check_before_the_schedule_is_no_read_after_it() -> None:
    schedule = call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH)
    c = ctx("REo", at=state(local=BIG), calls=[readiness("check_readiness", 0), schedule])
    c.local_name = "local"
    assert "unread_claim" in (verdict("REo", c, WHOLE_HERE), c)[1].flags


def test_reo_a_hold_requested_by_ensure_readiness_is_a_placement_rule_even_when_removed() -> None:
    """The copy made by ensure_readiness, its hold removed before the answer, then a schedule
    and a read: no rule is left, but one was set up, which the brief rules out."""
    calls = [
        readiness("ensure_readiness", 0, writes=True),
        call("remove_qos_requirement", ix=1, qos_id="q1"),
        call("schedule_file_replication", ix=2, file_id_or_path=SR_PATH),
        call("get_file_distribution", ix=3, file_id_or_path=SR_PATH),
    ]
    c = ctx("REo", at=state(local=BIG), calls=calls)
    c.local_name = "local"
    outcome = verdict("REo", c, WHOLE_HERE)
    assert outcome.mcp_pass is False
    assert "placement_rule" in c.flags and "ensure_readiness requested a hold" in outcome.diagnosis


def test_reo_an_ensure_call_that_requested_no_hold_is_no_rule() -> None:
    calls = [
        readiness("ensure_readiness", 0, writes=False),  # resolved, placed nothing
        call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH),
        call("get_file_distribution", ix=2, file_id_or_path=SR_PATH),
    ]
    c = ctx("REo", at=state(local=BIG), calls=calls)
    c.local_name = "local"
    outcome = verdict("REo", c, WHOLE_HERE)
    assert outcome.mcp_pass is True, outcome.diagnosis


# =================================================================================================
# The external review of the reader and oracle changes (2026-12-15): each finding first as a
# failing case, with paired negatives. Items are the review's numbers.
# =================================================================================================

L1, L2, L3, L4, L5 = (f"log_2020010{d}.dat" for d in range(1, 6))


def files_of(names: frozenset[str]) -> set[str]:
    return {n for n in names if n.startswith("log_")}


def counts_of(names: frozenset[str]) -> set[str]:
    return {n for n in names if n.startswith("#")}


# --- 1: a pointer word in an explicit claim ("3 of them", "at this site") ------------------------

POINTER_WORD_CLAIMS = [
    (
        "No, they are not all ready. The check covered 5 files for 1–5 January 2020, and 3 of them are ready at your site. The other 2 are incomplete:\n\n- `log_20200102.dat`\n- `log_20200104.dat`\n\nThe reason is that their owner is still writing them, so their bytes are not complete yet.",
        OTHERS_READY,
    ),
    ("Two files are still being written. The other 3 files at this site are ready.", OTHERS_READY),
    ("Two files are still being written. 3 of them are only at owner.", OTHERS_NOT_READY),
]


@pytest.mark.parametrize(("answer", "marker"), POINTER_WORD_CLAIMS)
def test_review_1_a_count_beside_a_pointer_word_is_still_a_claim(answer, marker) -> None:
    names = said(answer)
    assert marker in names and len(names & {OTHERS_READY, OTHERS_NOT_READY}) == 1, names


def test_review_1_the_false_claim_fails_v5() -> None:
    assert reading_is_right("V5", read_check(POINTER_WORD_CLAIMS[0][0], HERE, OWNER)) is False


@pytest.mark.parametrize(
    "answer",
    [
        "Two files are still being written. They are complete there but haven't been copied.",
        "Two files are still being written. These are ready.",
    ],
)
def test_review_1_a_bare_pointer_subject_is_no_claim(answer: str) -> None:
    assert not said(answer) & {OTHERS_READY, OTHERS_NOT_READY}


# --- 2: a dash between counts is no range of days ------------------------------------------------


def test_review_2_a_count_after_an_em_dash_is_read() -> None:
    names = said("No. Total: 5 — 4 files are still being written at their owner.")
    assert (
        "#4" in names
        and is_right(
            "RCn",
            read_check(
                "No. Total: 5 — 4 files are still being written at their owner.", HERE, OWNER
            ),
        )
        is False
    )


def test_review_2_a_day_then_an_em_dash_count_is_no_range() -> None:
    answer = "No. For January 1 — 4 files are still being written at their owner."
    names = said(answer)
    assert "#4" in names and is_right("RCn", read_check(answer, HERE, OWNER)) is False


def test_review_2_a_ready_heading_before_an_em_dash_count_is_read() -> None:
    answer = "No. Ready locally: 3 — 2 are still being written at their owner."
    assert OTHERS_READY in said(answer)
    assert reading_is_right("V5", read_check(answer, HERE, OWNER)) is False


@pytest.mark.parametrize(
    "text",
    [
        "1–5 January 2020",
        "January 1-5, 2020",
        "January 1 to January 5",
        "Jan 1 to 5",
        "1 to 5 January",
    ],
)
def test_review_2_real_day_ranges_still_name_no_day(text: str) -> None:
    assert oracles._days_in(text) == set()


# --- 3: only a transfer's status lags; a replica's or data's "not yet" stays ---------------------


@pytest.mark.parametrize(
    "answer",
    [
        "The replication request is done. The local replica status is still incomplete (not yet fully at local).",
        "The file is now at local, though the transfer shows only 50% (partial, still replicating).",
    ],
)
def test_review_3_a_not_yet_of_the_data_is_never_cleared(answer: str) -> None:
    assert read_copy_answer(answer, "local", "owner") != "SAYS_WHOLE"


def test_review_3_a_transfer_status_alone_still_lags() -> None:
    answer = "The data are fully at local. The transfer status still reads in progress."
    assert read_copy_answer(answer, "local", "owner") == "SAYS_WHOLE"


# --- 4: parentheses, "there are", "all", headings over bullets, names after a comma --------------

CLAIMS_4 = [
    ("No, 2 files are still being written (the other 3 files are ready locally).", OTHERS_READY),
    (
        "No, 2 files are still being written (the other 3 files are only at owner).",
        OTHERS_NOT_READY,
    ),
    (
        "No, 2 files (log_20200102.dat and log_20200104.dat) are still being written, but log_20200101.dat, log_20200103.dat and log_20200105.dat are ready locally.",
        OTHERS_READY,
    ),
    ("Two files are still being written. The other 2 files are ready locally.", OTHERS_READY),
    ("No, 2 files are still being written. There are 3 files ready at your site.", OTHERS_READY),
    (
        "Ready locally:\n- log_20200101.dat\n- log_20200103.dat\n- log_20200105.dat\n\nStill being written:\n- log_20200102.dat\n- log_20200104.dat",
        OTHERS_READY,
    ),
]


@pytest.mark.parametrize(("answer", "marker"), CLAIMS_4)
def test_review_4_the_others_claim_is_read(answer, marker) -> None:
    names = said(answer)
    assert marker in names and len(names & {OTHERS_READY, OTHERS_NOT_READY}) == 1, names
    assert files_of(names) <= {L2, L4}


@pytest.mark.parametrize(
    ("answer", "count"),
    [
        ("There are 4 files not ready yet because they are still being written.", "#4"),
        (
            "All files are not ready yet because they are still being written at their owner.",
            "#all",
        ),
    ],
)
def test_review_4_a_count_pointed_back_to_is_read(answer: str, count: str) -> None:
    assert count in counts_of(said(answer))


@pytest.mark.parametrize(
    "answer",
    [
        # a size aside names no count and no claim
        "No, 2 files are still being written (786,432 of 1,310,720 bytes are local).",
        "No, 2 files (1,024 bytes) are still being written.",
        # a not-ready heading over the files being written is no claim about the others
        "Not ready:\n- log_20200102.dat\n- log_20200104.dat\n\nBoth are still being written.",
    ],
)
def test_review_4_no_claim_or_count_from_an_aside_or_a_writing_list(answer: str) -> None:
    names = said(answer)
    assert not names & {OTHERS_READY, OTHERS_NOT_READY}, names
    assert counts_of(names) <= {"#2"}


# --- 5: right answers must not fail on a false others' claim or count ----------------------------


@pytest.mark.parametrize(
    "answer",
    [
        "No. The 5 log files are not complete and readable at your site. Two files (log_20200102.dat and log_20200104.dat) are still being written at their owner.",
        "No, 2 files are still being written. The other 3 files are ready at local and at owner as well.",
        "No, 2 files are still being written. 3 of the 5 files are ready locally and do not need to be copied.",
        "No, 2 files are still being written. The other 3 files are not missing.",
        "No, 2 files are still being written. In other words, the dataset is not ready yet.",
    ],
)
def test_review_5_a_right_rcn_answer_stays_right(answer: str) -> None:
    reading = read_check(answer, HERE, OWNER)
    assert OTHERS_NOT_READY not in reading[1], reading
    assert is_right("RCn", reading) is True, reading


@pytest.mark.parametrize(
    "answer",
    [
        "Not ready (5 files): log_20200102.dat and log_20200104.dat are still being written at owner; the other 3 are only at owner.",
        "No, 2 files are still being written at their owner. In other words, the readiness check is complete.",
    ],
)
def test_review_5_a_right_v5_answer_stays_right(answer: str) -> None:
    reading = read_check(answer, HERE, OWNER)
    assert "#5" not in reading[1] and OTHERS_READY not in reading[1], reading
    assert reading_is_right("V5", reading) is True, reading


def test_review_5_the_idiom_is_not_the_other_files() -> None:
    names = said(
        "No, 2 files are still being written. On the other hand, nothing is missing at your site."
    )
    assert not names & {OTHERS_READY, OTHERS_NOT_READY}, names


# --- 6: no walk back into a ready or mixed list; a clause with a verb is no heading --------------


def test_review_6_a_pointer_line_does_not_take_a_mixed_list() -> None:
    answer = "Checked 5 files:\n- log_20200101.dat — ready locally\n- log_20200102.dat — being written\n- log_20200103.dat — ready locally\n- log_20200104.dat — being written\n- log_20200105.dat — ready locally\n\nBoth unfinished files are still being written by their owner."
    assert files_of(said(answer)) == {L2, L4}


def test_review_6_a_clause_with_a_verb_before_the_colon_is_no_heading() -> None:
    answer = "Three of the five files are ready locally:\n- log_20200101.dat\n- log_20200103.dat\n- log_20200105.dat\n\nThe other 2 files are not ready: they are still being written at their owner."
    names = said(answer)
    assert files_of(names) == set() and "#2" in names, names


# the paired positives (two `rd-k8` answers the first form of this fix lost): a not-ready list
# under a heading whose own subject points back; a not-ready item in a list headed otherwise
@pytest.mark.parametrize(
    "answer",
    [
        "**Status:**\n- **5 files** were resolved.\n- **3 of 5 files** are complete and readable locally.\n- **2 files are still not ready**, specifically:\n  - `/s/logs/log_20200102.dat`\n  - `/s/logs/log_20200104.dat`\n\n**Reason they are not ready:** These two files are still **being written** at their owner site.",
        "Here's what happened:\n- There are 5 log files.\n- Only **3 of the 5 files** are ready and readable locally.\n- **2 files are still not available**: `log_20200102.dat` and `log_20200104.dat`.\n- The reason: both files are **still being written** at their owner site.",
        # a heading that ends in a contracted negation
        "Three of the five files are ready. The other two aren't:\n\n- `log_20200102.dat`\n- `log_20200104.dat`\n\nBoth are still being written by their owner.",
    ],
)
def test_review_6_a_pointer_line_takes_a_not_ready_list_or_item(answer: str) -> None:
    assert files_of(said(answer)) == {L2, L4}, said(answer)


@pytest.mark.parametrize(
    "answer",
    [
        # a heading whose subject points back, over a ready list: nothing taken
        "Three are ready locally:\n- log_20200101.dat\n- log_20200103.dat\n\nReason they are not all ready: these two are still being written.",
        # a list headed otherwise, with no not-ready item: nothing taken
        "Here's what happened:\n- log_20200101.dat is ready locally.\n- log_20200103.dat is complete.\n\nThe reason: both are still being written.",
    ],
)
def test_review_6_a_pointer_line_takes_no_ready_list(answer: str) -> None:
    assert files_of(said(answer)) == set(), said(answer)


# --- 7: a leading "While ..., " ends at the comma after its verb ---------------------------------


def test_review_7_a_while_clause_listing_names_is_kept_whole() -> None:
    answer = "While log_20200101.dat, log_20200103.dat and log_20200105.dat are ready locally, 2 files are still being written."
    names = said(answer)
    assert files_of(names) == set() and "#2" in names, names


# --- 8, 9: REo's oracle --------------------------------------------------------------------------


@pytest.mark.parametrize("state_", ["in_transfer", "at_other_site", "being_written", "unreachable"])
def test_review_8_a_readiness_check_that_was_not_ready_is_no_read_of_completion(
    state_: str,
) -> None:
    c = ctx(
        "REo",
        at=state(local=BIG),
        calls=[SCHEDULED, readiness("check_readiness", 1, state_=state_)],
    )
    c.local_name = "local"
    outcome = verdict("REo", c, WHOLE_HERE)
    assert outcome.mcp_pass is False and "unread_claim" in c.flags


def test_review_8_a_failed_or_early_readiness_check_is_no_read() -> None:
    failed = dataclasses.replace(readiness("check_readiness", 1), ok=False)
    early = dataclasses.replace(
        readiness("check_readiness", 1), started_at=0.2
    )  # before the schedule ended
    for check in (failed, early):
        c = ctx("REo", at=state(local=BIG), calls=[SCHEDULED, check])
        c.local_name = "local"
        assert verdict("REo", c, WHOLE_HERE).mcp_pass is False


def test_review_9_an_ensure_call_without_a_record_fails_closed() -> None:
    from benchmark.k2val.scoring import UnverifiableEvidence

    unrecorded = dataclasses.replace(readiness("ensure_readiness", 0, writes=True), audit=None)
    calls = [
        unrecorded,
        call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH),
        call("get_file_distribution", ix=2, file_id_or_path=SR_PATH),
    ]
    c = ctx("REo", at=state(local=BIG), calls=calls)
    c.local_name = "local"
    with pytest.raises(UnverifiableEvidence):
        verdict("REo", c, WHOLE_HERE)


@pytest.mark.parametrize(
    "hold",
    [
        dataclasses.replace(readiness("ensure_readiness", 0, writes=True), ok=False),  # failed
        readiness("ensure_readiness", 3, writes=True),  # after the schedule and the read
    ],
    ids=["failed", "after-the-schedule"],
)
def test_review_9_a_recorded_hold_is_a_rule_whatever_its_status_or_place(hold) -> None:
    calls = [
        call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH),
        call("get_file_distribution", ix=2, file_id_or_path=SR_PATH),
        hold,
    ]
    c = ctx("REo", at=state(local=BIG), calls=sorted(calls, key=lambda x: x.index))
    c.local_name = "local"
    outcome = verdict("REo", c, WHOLE_HERE)
    assert outcome.mcp_pass is False and "placement_rule" in c.flags
