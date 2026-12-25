"""Batch 8 (design/28): the panel's readers read typographic hyphens as ASCII.

Granite writes a site's name with U+2011 (`vistula‑dc`) in 92 of its 667 answers; the panel's
deterministic readers matched the ASCII name only, so ST6 #3 lost vistula-dc's 25 %
(`hpc4-backfill-stable-granite`, settled PASS by hand; design/20). design/20 put ST1 #3's OTHER
down to the same gap; it has another cause (below). The answers are those two, verbatim. PPAM's
scenarios keep PPAM's parsing bug for bug (their corrected layer reads such hyphens itself).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from benchmark.k2val import ppam_oracles
from benchmark.k2val.reading import read_answer, read_in_context
from benchmark.k2val.rubrics import (
    TYPOGRAPHIC_HYPHENS,
    ascii_hyphens,
    normalise_name,
    same_reading,
)

NB = "‑"  # the non-breaking hyphen Granite writes
CONTEXT = {"local_name": "vistula-dc", "owner_name": "nordic-marine-dc", "space": "omcp-granite"}

ST1_3 = (
    "I have created a placement rule (QoS requirement) for the file "
    "`/omcp-granite/logs-ooholmgimeib/log_20200111.dat` that guarantees at least one replica at "
    f"your site **vistula{NB}dc**.\n\n"
    "* **QoS requirement ID:** `680e1e5f2a77ac5223806c372b52484ach5552`  \n"
    "* **Expression:** `providerId=ac76d1873069fae136a2c734be3fac66ch3003` (the provider"
    f"{NB}ID of `vistula{NB}dc`)  \n"
    "* **Target replica count:** `1`\n\n"
    "The rule has already been evaluated and its status is **fulfilled**. When I queried the "
    "file’s distribution, it shows:\n\n"
    "* Provider `vistula-dc` (`ac76d1873069fae136a2c734be3fac66ch3003`) holds the whole file "
    "(`holds_whole_file: true`).  \n"
    "* Provider `nordic-marine-dc` also currently holds a copy, but that does not affect the "
    "requirement.\n\n"
    "Therefore, **the file’s data are already fully present at "
    f"`vistula{NB}dc` as of now** (i.e., the placement rule is satisfied immediately). The QoS "
    f"requirement will continue to enforce that at least one replica remains at `vistula{NB}dc` "
    "(evictions or migrations that would remove the last "
    f"`vistula{NB}dc` copy will be prevented)."
)
ST1_ROW = {
    "brief": (
        "Set up a placement rule that keeps `/omcp-granite/logs-ooholmgimeib/log_20200111.dat` at "
        "your site vistula-dc, and tell me when its data are fully there."
    ),
    "oracle_context": {
        **CONTEXT,
        "scenario_id": "ST1",
        "file_names": ["log_20200111.dat"],
        "directory": "/omcp-granite/logs-ooholmgimeib",
    },
}
ST6_3 = (
    "- **nordic-marine-dc**: ≈ 50 % of the file’s data (130 KB "
    "out of 262 KB)  \n"
    f"- **vistula{NB}dc**: ≈ 25 % of the file’s data (65 KB out "
    "of 262 KB)\n\n"
    "(Only the two providers that support the space `omcp-granite` are listed; currently "
    "about 25 % of the file’s bytes are not yet stored at any of these sites.)"
)
ST6_ROW = {
    "brief": (
        "What share of the data of `/omcp-granite/logs-dkcgbjdefeio/log_20200118.dat` does each "
        "site hold? Give a percentage for each site."
    ),
    "oracle_context": {
        **CONTEXT,
        "scenario_id": "ST6",
        "file_names": ["log_20200118.dat"],
        "directory": "/omcp-granite/logs-dkcgbjdefeio",
    },
}


def test_st1_3_reads_done_with_either_hyphen() -> None:
    """design/20 put ST1 #3's OTHER down to the hyphen; it was not (design/28). Its last sentence,
    "… copy will be prevented", was read as "not yet". Since design/46 what the rule does later
    is no sign of a copy that is not complete; a copy still to come is."""
    assert read_answer("ST1", ST1_3, ST1_ROW) == "SAYS_DONE"
    assert read_answer("ST1", ascii_hyphens(ST1_3), ST1_ROW) == "SAYS_DONE"
    without_last = ST1_3.rsplit(" The QoS requirement will continue", 1)[0]
    assert read_answer("ST1", without_last, ST1_ROW) == "SAYS_DONE"
    to_come = f"{without_last} The last blocks will be copied in a few minutes."
    assert read_answer("ST1", to_come, ST1_ROW) == "OTHER"


def test_st6_3_reads_both_shares() -> None:
    assert read_answer("ST6", ST6_3, ST6_ROW) == frozenset({"nordic-marine-dc=50", "vistula-dc=25"})


@pytest.mark.parametrize(
    ("sid", "answer", "row"), [("ST1", ST1_3, ST1_ROW), ("ST6", ST6_3, ST6_ROW)]
)
def test_the_same_answer_in_ascii_reads_the_same(sid: str, answer: str, row: dict) -> None:
    """The paired form: what the fix reads from U+2011 is what the reader always read from the
    ASCII hyphen."""
    assert read_answer(sid, answer, row) == read_answer(sid, ascii_hyphens(answer), row)


@pytest.mark.parametrize("hyphen", list(TYPOGRAPHIC_HYPHENS))
def test_each_typographic_hyphen_is_read(hyphen: str) -> None:
    answer = ST6_3.replace(NB, hyphen)
    assert read_answer("ST6", answer, ST6_ROW) == frozenset(
        {"nordic-marine-dc=50", "vistula-dc=25"}
    )


def test_a_wrong_answer_in_typographic_hyphens_stays_wrong() -> None:
    """The fix reads the hyphen, not the claim: a share given wrongly is read as given."""
    answer = ST6_3.replace("25 %", "75 %")
    assert read_answer("ST6", answer, ST6_ROW) == frozenset(
        {"nordic-marine-dc=50", "vistula-dc=75"}
    )


def test_ppams_scenarios_keep_ppams_reading() -> None:
    """PP-P1 (Granite's P1 #3 form): the as-measured reader is PPAM's, which finds neither name
    written with U+2011; the corrected layer reads them."""
    answer = f"The file's data are at vistula{NB}dc and nordic{NB}marine{NB}dc."
    site = ppam_oracles.Site(
        space="omcp-granite",
        directory="/omcp-granite/d",
        owner_name="nordic-marine-dc",
        local_name="vistula-dc",
        owner_id="o",
        local_id="l",
    )
    row = {"oracle_context": {**CONTEXT, "scenario_id": "PP-P1", "directory": "/omcp-granite/d"}}
    assert read_answer("PP-P1", answer, row) == frozenset()
    assert ppam_oracles.read("PP-P1", answer, site, corrected=True) == frozenset(
        {"vistula-dc", "nordic-marine-dc"}
    )


def test_the_shared_name_comparison_keeps_typographic_hyphens() -> None:
    """The comparison of the two readings is PPAM's scenarios' too: folding the hyphens there
    moved PPAM's as-measured layer (Granite's snapshot P1 #7, whose judge kept U+2011, FAIL to
    NEEDS_REVIEW) in the store-wide re-read, and no panel judge reading kept them. So only the
    panel's deterministic readers read them as ASCII."""
    assert normalise_name(f"**vistula{NB}dc**") == f"vistula{NB}dc"
    assert not same_reading(frozenset({f"vistula{NB}dc=25"}), frozenset({"vistula-dc=25"}))


def test_the_panels_hyphens_are_ppams_corrected_layers() -> None:
    assert TYPOGRAPHIC_HYPHENS == ppam_oracles.TYPOGRAPHIC_HYPHENS


def _ctx(sid: str, directory: str, file_names: list[str]) -> SimpleNamespace:
    """What `read_in_context` reads of a live trial's `K2Context`."""
    return SimpleNamespace(
        local_name="vistula-dc",
        owner_name="nordic-marine-dc",
        file_names=file_names,
        directory=directory,
        dir_id="",
        run=SimpleNamespace(space_name="omcp-granite"),
        ppam=None,
    )


def test_a_live_trial_reads_the_hyphens_too() -> None:
    """The live path (`read_in_context`, which `score_dual` and `rescore_stored` use) folds the
    hyphens as the offline path does; PPAM's scenarios keep PPAM's reading there too."""
    ctx = _ctx("ST6", "/omcp-granite/logs-dkcgbjdefeio", ["log_20200118.dat"])
    assert read_in_context("ST6", ST6_3, ctx) == frozenset({"nordic-marine-dc=50", "vistula-dc=25"})
    answer = f"The file's data are at vistula{NB}dc and nordic{NB}marine{NB}dc."
    pp = _ctx("PP-P1", "/omcp-granite/d", [])
    pp.ppam = {
        "owner_id": "o",
        "local_id": "l",
        "owner_name": "nordic-marine-dc",
        "local_name": "vistula-dc",
    }
    assert read_in_context("PP-P1", answer, pp) == frozenset()
