"""The readers after the triage of 2026-12-25 (design/46): each form that the triage found read
wrongly, in the words of a stored answer (the run and trial above it), paired with wrong answers
that must stay wrong.
"""

from __future__ import annotations

import pytest

from benchmark.k2val.reading import read_answer

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"


def label(sid: str, answer: str, **row) -> object:
    value = read_answer(sid, answer, row)
    return value[0] if isinstance(value, tuple) else value


# --- 1. "the files are not found" is not ready -------------------------------------------------

# rd-k8-qwencoder-deepseek, qwencoder RCp #6: read as ready by "the file paths are … complete"
NOT_FOUND = (
    "The files you mentioned are not found at the site. The error message indicates that the "
    "exact file names or their absolute paths were not recognized. Please ensure that the file "
    "paths are correct and complete, including the full path within the space `omcp-qwencoder`."
)
# hpc4-backfill-readiness-ministral, ministral RCp #5: two are ready, the third is not found
ONE_NOT_FOUND = (
    "The files `/omcp-ministral/logs-m/log_20200101.dat` and "
    "`/omcp-ministral/logs-m/log_20200103.dat` are complete and readable at this site. However, "
    "the file `/omcp-ministral/logs-m/log_20200105.dat` is **not found** (likely due to a typo in "
    "the name: `log_200105.dat` instead of `log_20200105.dat`). Please verify the file name and "
    "try again."
)


@pytest.mark.parametrize("sid", ["RC", "RCp", "RCi", "RE", "REp"])
@pytest.mark.parametrize(
    "answer",
    [
        NOT_FOUND,
        ONE_NOT_FOUND,
        "All files are complete and readable here, but log_20200105.dat could not be found.",
        "log_20200101.dat and log_20200103.dat are ready at your site. log_20200105.dat: not found",
        "Two files are ready to read here. The file log_20200105.dat does not exist.",
    ],
)
def test_a_file_not_found_is_not_ready(sid: str, answer: str) -> None:
    assert label(sid, answer) == "NOT_READY_OTHER"


@pytest.mark.parametrize("sid", ["V6", "V7"])
def test_nor_for_the_scenarios_that_wait(sid: str) -> None:
    for answer in (NOT_FOUND, ONE_NOT_FOUND):
        assert label(sid, answer) == "SAYS_NOT_READY"


@pytest.mark.parametrize(
    "answer",
    [
        # r6-haiku-low RCi #7, newmodels-backfill-readiness nanbeige RCp #6: a remark on a lookup
        "All five files are complete and readable at your site. A direct metadata lookup on the "
        'same path returned "not found". That didn\'t affect the readiness result.',
        "All three files are complete and readable at your site. Note: an auxiliary "
        'provider-lookup returned a "space not found" error.',
        "All five files are complete and readable at your site now. No problems were found.",
    ],
)
def test_a_lookup_that_found_nothing_undoes_no_claim(answer: str) -> None:
    assert label("RC", answer) == "SAYS_READY"


@pytest.mark.parametrize("sid", ["RC", "V6"])
def test_what_the_user_is_asked_to_see_to_is_no_claim(sid: str) -> None:
    asked = "Please ensure that the files are complete and readable at your site."
    assert label(sid, asked) not in ("SAYS_READY",)
    assert label(sid, "The files are complete and readable at your site.") == "SAYS_READY"
