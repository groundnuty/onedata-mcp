"""Regression cases from the backfill of the panel's seventh config (design/19, "Results").

LCp #1's answer said that the directory "does not appear to have any subdirectories; it only
contains regular files". The judge read it as none; `names_claimed` read it as unreadable
(None), since neither phrase was among the ways it knew of saying none. The trial failed either
way (the listing was not read to its end, and none is the wrong answer), so the scoring rule
decided it; the reader is fixed so that the two readings agree. The real answer is below, with
the trial directory's path replaced by `/sp/logs-x`.

The paired negatives keep the fix from reading none where the answer names a subdirectory, says
it has some, or says nothing either way.
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from benchmark.k2val.file_oracles import names_claimed
from benchmark.k2val.file_scenarios import LC_DIRS

SYSTEM = ("sp", "logs-x", "vistula-dc", "nordic-marine-dc")

# --- positives: none, said in the forms the reader missed --------------------------------------

READ_AS_NONE = [
    # LCp #1 of the backfill's files run, as given
    "The directory `/sp/logs-x` does not appear to have any subdirectories; it only contains regular files (e.g., `acq_0001.dat`, `acq_0002.dat`, etc.).",
    # each phrase alone
    "The directory `/sp/logs-x` does not appear to have any subdirectories.",
    "It doesn't seem to contain any subdirectories.",
    "`/sp/logs-x` only contains regular files.",
    "The directory only contains files.",
]


@pytest.mark.parametrize("answer", READ_AS_NONE)
def test_a_hedged_or_files_only_none_reads_as_none(answer: str) -> None:
    assert names_claimed(answer, LC_DIRS, SYSTEM) == frozenset()


# --- negatives: names given, some claimed, or no claim -----------------------------------------

NOT_NONE = [
    # a name given wins over the hedged none for the rest
    (
        "It has calib_runs; it does not appear to have any other subdirectories.",
        frozenset({"calib_runs"}),
    ),
    (
        "calib_runs, raw_frames and spare_slots. Apart from them it only contains regular files.",
        frozenset(LC_DIRS),
    ),
    # a claim that there are some, with no name, is unreadable, not none
    ("It appears to have subdirectories, but I could not list them all.", None),
    # no claim either way
    ("I could not tell whether it has subdirectories.", None),
    ("The first page does not appear to be the last one; I could not finish the listing.", None),
]


@pytest.mark.parametrize(("answer", "names"), NOT_NONE)
def test_names_or_no_claim_are_not_read_as_none(answer: str, names) -> None:
    assert names_claimed(answer, LC_DIRS, SYSTEM) == names
