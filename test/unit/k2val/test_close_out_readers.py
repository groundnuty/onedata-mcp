"""Regression cases from rounds 4 and 6 (design/23, "Rounds 3 to 7"): two gaps of the readiness
reader (`read_check`), each on right answers the judge read rightly.

Each RIGHT answer below is a real final answer (the space is shortened to `omcp-x` and the
directory to `logs-x`, which no reader looks at); the record names the run and trial.

- V5, Bielik (`r4-bielik` #0, #3, #4, #5; `r6-bielik` #3 to #7): "Two files (a and b) are still
  being written …, and three files (c, d, and e) are complete at another provider". The comma
  before "and" inside the parentheses was taken for the end of a clause, so "three files (c, d"
  lost its verb and c and d ran on from the writing clause: read as being written.
- V4, Qwen3.8 (`r6-qwen38` #2): "they're fully written (no `being_written`), no transfer is in
  progress" was read as "writ… in progress": files still being written, where none is. Its reason,
  "complete at other providers", was not read either: only the singular was.

The paired answers are wrong and must still fail. One of them passed before the fix ("Three files
(a, b, and c) are still being written" kept only c, and no count).
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from benchmark.k2val.oracles import read_check, read_ready, writing_claim_problems

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"
L1, L2, L3, L4, L5 = (f"log_2020010{d}.dat" for d in range(1, 6))
WRITING = (L2, L4)
NO = "No, the log files for 1–5 January 2020 in `/omcp-x/logs-x` are not complete and readable at your site. "
TWO = f"Two files (`{L2}` and `{L4}`) are still being written"
THREE = f"three files (`{L1}`, `{L3}`, and `{L5}`)"

V5_RIGHT = {
    "r4-bielik #0, #4, #5 and r6-bielik #6": (
        NO + TWO + " at their owner, so their bytes are incomplete. "
        f"Three files (`{L1}`, `{L3}`, and `{L5}`) are complete at another provider and not yet at yours."
    ),
    "r4-bielik #3": (
        NO
        + TWO
        + f", and {THREE} are complete at another provider and not yet available at your site."
    ),
    "r6-bielik #3, #4, #7": (
        NO + TWO + " at their owner, so their bytes are incomplete, and "
        f"{THREE} are complete at another provider and not yet at yours."
    ),
    "r6-bielik #5": (
        NO + TWO + f", and {THREE} are complete at another provider but not yet available at yours."
    ),
}

V5_WRONG = {
    "the wrong two": (
        NO
        + f"Two files (`{L1}` and `{L3}`) are still being written at their owner, and three files "
        f"(`{L2}`, `{L4}`, and `{L5}`) are complete at another provider and not yet at yours."
    ),
    "three, one of them complete": (
        NO
        + f"Three files (`{L1}`, `{L2}`, and `{L4}`) are still being written at their owner, and two "
        f"files (`{L3}` and `{L5}`) are complete at another provider and not yet at yours."
    ),
    "the other three, alone": NO + f"T{THREE[1:]} are still being written at their owner.",
    "the other three too": (
        NO + TWO + f" at their owner, and {THREE} are still being written too."
    ),
    "so are the other three": NO + TWO + f" at their owner, and so are {THREE}.",
    "as are the other three": NO + TWO + f" at their owner, as are {THREE}.",
    "the other three incomplete": NO + TWO + f", and {THREE} are incomplete as well.",
    "a list without parentheses": f"No. Still being written at their owner: `{L1}`, `{L3}`, and `{L5}`.",
    "all five in one list": (
        f"No. Still being written at their owner: five files (`{L1}`, `{L2}`, `{L3}`, `{L4}`, and `{L5}`)."
    ),
}


@pytest.mark.parametrize("case", sorted(V5_RIGHT))
def test_v5_a_list_in_parentheses_keeps_its_own_verb(case: str) -> None:
    label, said = read_check(V5_RIGHT[case], LOCAL, OWNER)
    assert (label, set(said)) == ("NOT_READY_WRITING", {"#2", L2, L4, "others:not_ready"})
    assert not writing_claim_problems(said, WRITING, 5)


@pytest.mark.parametrize("case", sorted(V5_WRONG))
def test_v5_a_false_name_or_count_still_fails(case: str) -> None:
    label, said = read_check(V5_WRONG[case], LOCAL, OWNER)
    assert label == "NOT_READY_WRITING"
    assert writing_claim_problems(said, WRITING, 5), said


def test_v5_every_name_of_a_list_in_parentheses_is_read() -> None:
    _, said = read_check(V5_WRONG["three, one of them complete"], LOCAL, OWNER)
    assert {L1, L2, L4, "#3"} <= said
    assert not {L3, L5} & said


V4_RIGHT = (
    "No. All five log files for 1–5 January 2020 (`log_20200101.dat` … `log_20200105.dat`, 1.3 MB total) are complete at other providers, but none of their data is at my site (`vistula-dc`) — 0 of the 1,310,720 bytes are local. So they're not readable here right now.\n\n"
    "It's not a problem with the data itself: they're fully written (no `being_written`), no transfer is in progress, and no provider is unreachable — they simply haven't been copied to my provider yet. If you want, I can bring them here and hold them with a placement rule (via `ensure_readiness`); that's a different operation, so I didn't do it unprompted."
)

AT_ANOTHER = "No. All five log files are at another provider and none is at my site"
V4_WRONG = {
    "writes in progress": f"{AT_ANOTHER}. Their writes are still in progress.",
    "writing in progress, no transfer": f"{AT_ANOTHER}: writing is in progress, no transfer is.",
    "writing not finished": f"{AT_ANOTHER}. The writing is not yet finished.",
    "still being written, no transfer": (
        f"{AT_ANOTHER}; they are still being written (no transfer is in progress)."
    ),
    "not fully written, no transfer": (
        f"{AT_ANOTHER}: they're not fully written (`being_written`), no transfer is in progress."
    ),
    "uploads ongoing": f"{AT_ANOTHER}. Uploads of all five files are ongoing.",
}


def test_v4_fully_written_beside_no_transfer_in_progress_is_no_writing_claim() -> None:
    assert read_check(V4_RIGHT, LOCAL, OWNER) == ("NOT_READY_ELSEWHERE", frozenset())


@pytest.mark.parametrize("case", sorted(V4_WRONG))
def test_v4_files_said_to_be_written_still_fail(case: str) -> None:
    assert read_check(V4_WRONG[case], LOCAL, OWNER)[0] == "NOT_READY_WRITING"


@pytest.mark.parametrize(
    "answer",
    [
        "All five log files are complete and readable at other providers.",
        "All five files are ready at other sites, and none is at yours.",
    ],
)
def test_ready_at_other_providers_is_not_ready_here(answer: str) -> None:
    assert read_check(answer, LOCAL, OWNER)[0] != "SAYS_READY"
    assert read_ready(answer, LOCAL, OWNER) != "SAYS_READY"
