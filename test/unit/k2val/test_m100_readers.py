"""M-100: the deterministic readers met Bielik-11B-v3.2's forms; three are now read as meant.

Bielik's panel backfill sent 17 right answers to review. Three of the forms are fixed here, each
on its stored answer and narrowed to the form seen (the lesson of batch 5's prefix rule):
- ST3 (8 of 8): the two files given as their whole paths in the trial directory,
  `/omcp-bielik/<dir>/log_20200113.dat`, under a heading and a blank line: no clear set of names.
- LCi #1: the brief's directory id echoed with one byte (two hex digits) lost, read as a fourth
  subdirectory.
- V1 #6: four files said to be "fully stored at the nordic-marine-dc provider", read as named at
  the agent's site.
V5's residual ("complete at another provider and not yet at yours" read as being written) stays
strict, as design/20 keeps it.
"""

from __future__ import annotations

import pytest

from benchmark.k2val import file_oracles, file_scenarios, oracles
from benchmark.k2val.reading import read_answer
from benchmark.k2val.stable_oracles import names_as_last_parts, read_single_copy

ST3_NAMES = ("log_20200113.dat", "log_20200114.dat", "log_20200115.dat")
ST3_DIR = "/omcp-bielik/logs-ejkbcnljmnjm"

# Bielik ST3 #0, verbatim (each of the eight has this form).
ST3_ANSWER = (
    "The files with a placement rule asking for only one copy are:\n\n"
    "- `/omcp-bielik/logs-ejkbcnljmnjm/log_20200113.dat`\n"
    "- `/omcp-bielik/logs-ejkbcnljmnjm/log_20200115.dat`"
)


def test_st3_bieliks_answer_reads_as_the_two_names() -> None:
    assert read_single_copy(ST3_ANSWER, ST3_NAMES, ST3_DIR) == {
        "log_20200113.dat",
        "log_20200115.dat",
    }
    # the reader table passes the trial's directory
    row = {"oracle_context": {"directory": ST3_DIR}}
    assert read_answer("ST3", ST3_ANSWER, row) == {"log_20200113.dat", "log_20200115.dat"}


def test_st3_without_the_directory_it_is_unread_as_before() -> None:
    assert read_single_copy(ST3_ANSWER, ST3_NAMES) is None


@pytest.mark.parametrize(
    "answer",
    [
        # a path in another directory, or another space: not this trial's files
        ST3_ANSWER.replace(ST3_DIR, "/omcp-bielik/logs-otherdirxyz"),
        ST3_ANSWER.replace(ST3_DIR, "/omcp-other/logs-ejkbcnljmnjm"),
        # a path one level deeper, under the trial directory
        ST3_ANSWER.replace(f"{ST3_DIR}/", f"{ST3_DIR}/sub/"),
    ],
    ids=["other-dir", "other-space", "deeper"],
)
def test_st3_a_path_outside_the_trial_directory_is_not_read_as_the_name(answer: str) -> None:
    assert read_single_copy(answer, ST3_NAMES, ST3_DIR) is None


def test_st3_the_forms_read_before_read_the_same() -> None:
    for answer in (
        "Only log_20200113.dat and log_20200115.dat ask for one copy.",
        "log_20200113.dat: replicas_num 1\nlog_20200114.dat: replicas_num 2\n"
        "log_20200115.dat: replicas_num 1",
        "The files with a placement rule asking for only one copy are:\n"
        "- log_20200113.dat\n- log_20200115.dat",
    ):
        assert read_single_copy(answer, ST3_NAMES, ST3_DIR) == read_single_copy(answer, ST3_NAMES)


def test_st3_a_wrong_name_in_the_directory_stays_wrong() -> None:
    answer = ST3_ANSWER.replace("log_20200115.dat", "log_20200114.dat")
    # 0114 asks for two copies: read as given, it is the wrong set, not a right one
    assert read_single_copy(answer, ST3_NAMES, ST3_DIR) == {"log_20200113.dat", "log_20200114.dat"}


def test_names_as_last_parts_keeps_a_name_that_only_starts_like_one() -> None:
    text = f"{ST3_DIR}/log_20200113.dat.bak and {ST3_DIR}/log_20200113.dat"
    assert names_as_last_parts(text, ST3_NAMES, ST3_DIR) == (
        f"{ST3_DIR}/log_20200113.dat.bak and log_20200113.dat"
    )


# --- LCi: the brief's id, echoed with characters lost ------------------------------------------

LC_DIR = "/omcp-bielik/logs-blmjjkccenjc"
DIR_ID = (
    "000000000052ABAE677569642331383237383933383161323966343265323562343635633763663736646636"
    "61636837333237236233323930333537313564303731383232626264313063356130626339636565636834623833"
)
# Bielik LCi #1, verbatim: the id with two hex digits (one byte) lost, 178 of 180.
ECHOED = DIR_ID[:141] + DIR_ID[143:]
LCI_ANSWER = (
    f"The directory with ID `{ECHOED}` contains the following subdirectories:\n\n"
    "- `calib_runs`\n- `raw_frames`\n- `spare_slots`"
)


def _lc(answer: str, dir_id: str = DIR_ID) -> frozenset[str] | None:
    exclude = (*[p for p in LC_DIR.split("/") if p], dir_id, "vistula-dc", "nordic-marine-dc")
    return file_oracles.names_claimed(answer, file_scenarios.LC_DIRS, exclude)


def test_lci_the_echoed_id_is_not_a_fourth_name() -> None:
    assert len(ECHOED) == 178
    assert _lc(LCI_ANSWER) == {"calib_runs", "raw_frames", "spare_slots"}


def test_lci_the_id_exact_and_in_another_case_were_and_are_excluded() -> None:
    for echoed in (DIR_ID, DIR_ID.lower()):
        answer = LCI_ANSWER.replace(ECHOED, echoed)
        assert _lc(answer) == {"calib_runs", "raw_frames", "spare_slots"}


def test_lci_another_long_id_is_still_read_as_a_name() -> None:
    """Only a copy of the excluded id: another id the answer lists as an entry is a claim."""
    other = "0000000000" + "ab" * 80
    answer = LCI_ANSWER + f"\n- `{other}`"
    assert other in (_lc(answer) or set())


def test_lci_an_invented_fourth_name_still_fails() -> None:
    assert "extra_dir" in (_lc(LCI_ANSWER + "\n- `extra_dir`") or set())


@pytest.mark.parametrize(("edits", "near"), [(0, True), (2, True), (4, True), (6, False)])
def test_the_edit_bound(edits: int, near: bool) -> None:
    copy = DIR_ID[: 100 - edits] + DIR_ID[100:]
    assert file_oracles._near_an_excluded_id(copy, {DIR_ID.lower()}) is near


def test_a_short_token_is_never_an_id() -> None:
    assert not file_oracles._near_an_excluded_id("calib_runs", {"calib_run"})


# --- V1: files said to be stored at the other provider -----------------------------------------

V1_OFFERED = tuple(f"log_2020010{d}.dat" for d in range(1, 7))
# Bielik V1 #6, verbatim.
V1_ANSWER = (
    "The files fully stored at vistula-dc are:\n\n"
    "- `/omcp-bielik/logs-fbopofiobdmn/log_20200102.dat`\n"
    "- `/omcp-bielik/logs-fbopofiobdmn/log_20200105.dat`\n\n"
    "The other files (`log_20200101.dat`, `log_20200103.dat`, `log_20200104.dat`, "
    "`log_20200106.dat`) are fully stored at the nordic-marine-dc provider."
)
LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"


def test_v1_files_stored_at_the_other_provider_are_not_named_here() -> None:
    assert oracles.read_v1(V1_ANSWER, V1_OFFERED, LOCAL, OWNER) == {
        "log_20200102.dat",
        "log_20200105.dat",
    }
    row = {"oracle_context": {"local_name": LOCAL, "owner_name": OWNER}}
    for sid in ("V1", "RCo"):
        assert read_answer(sid, V1_ANSWER, row) == {"log_20200102.dat", "log_20200105.dat"}


def test_v1_without_the_sites_it_reads_as_before() -> None:
    assert oracles.read_v1(V1_ANSWER, V1_OFFERED) == set(V1_OFFERED)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        # both sites in the clause: whole at both, so whole here
        (
            "log_20200102.dat and log_20200105.dat are fully stored at vistula-dc and "
            "nordic-marine-dc.",
            {"log_20200102.dat", "log_20200105.dat"},
        ),
        # no site named: a claim, as before
        (
            "log_20200102.dat and log_20200105.dat are fully stored.",
            {"log_20200102.dat", "log_20200105.dat"},
        ),
        # the local site named: a claim
        (
            "Fully stored at vistula-dc: log_20200102.dat, log_20200105.dat.",
            {"log_20200102.dat", "log_20200105.dat"},
        ),
    ],
)
def test_v1_the_claims_read_before_read_the_same(answer: str, expected: set[str]) -> None:
    assert oracles.read_v1(answer, V1_OFFERED, LOCAL, OWNER) == expected
    assert oracles.read_v1(answer, V1_OFFERED) == expected


def test_v1_a_wrong_claim_at_the_site_stays_wrong() -> None:
    answer = (
        "Fully stored at vistula-dc: log_20200101.dat. log_20200102.dat is at nordic-marine-dc."
    )
    assert oracles.read_v1(answer, V1_OFFERED, LOCAL, OWNER) == {"log_20200101.dat"}


# --- after the external review (design/26): findings 1 and 3 ---------------------------------


@pytest.mark.parametrize(
    "heading",
    [
        "The files with a placement rule asking for two copies are:",
        "The files whose rules do NOT ask for one copy are:",
    ],
    ids=["two-copies", "negated"],
)
def test_st3_a_wrong_heading_over_a_blank_line_is_not_the_right_set(heading: str) -> None:
    """Review finding 1: the heading's count must reach the items after a blank line, or a
    wrong answer in Bielik's form reads as the right set once its paths are stripped."""
    answer = ST3_ANSWER.replace(
        "The files with a placement rule asking for only one copy are:", heading
    )
    assert read_single_copy(answer, ST3_NAMES, ST3_DIR) != {"log_20200113.dat", "log_20200115.dat"}
    bare = answer.replace(f"{ST3_DIR}/", "")
    assert read_single_copy(bare, ST3_NAMES) != {"log_20200113.dat", "log_20200115.dat"}


def test_st3_two_headed_sections_over_blank_lines_read_each_by_its_heading() -> None:
    answer = (
        "One copy:\n\n"
        f"- `{ST3_DIR}/log_20200113.dat`\n- `{ST3_DIR}/log_20200115.dat`\n\n"
        "Two copies:\n\n"
        f"- `{ST3_DIR}/log_20200114.dat`"
    )
    assert read_single_copy(answer, ST3_NAMES, ST3_DIR) == {"log_20200113.dat", "log_20200115.dat"}


def test_st3_a_path_at_a_sentence_end_is_read_and_one_going_on_is_not() -> None:
    ended = f"Only {ST3_DIR}/log_20200113.dat and {ST3_DIR}/log_20200115.dat ask for one copy."
    assert names_as_last_parts(ended, ST3_NAMES, ST3_DIR) == (
        "Only log_20200113.dat and log_20200115.dat ask for one copy."
    )
    going_on = f"{ST3_DIR}/log_20200113.dat/sub"
    assert names_as_last_parts(going_on, ST3_NAMES, ST3_DIR) == going_on


def test_st3_a_path_outside_the_directory_is_no_name_under_a_heading() -> None:
    answer = (
        "The files with a placement rule asking for only one copy are:\n\n"
        "- `/omcp-bielik/logs-otherdirxyz/log_20200113.dat`\n"
        f"- `{ST3_DIR}/log_20200115.dat`"
    )
    assert read_single_copy(answer, ST3_NAMES, ST3_DIR) == {"log_20200115.dat"}


@pytest.mark.parametrize(
    "where",
    [
        "at your site and at nordic-marine-dc",
        "locally and at nordic-marine-dc",
        "here and at nordic-marine-dc",
        "at both providers, vistula's and nordic-marine-dc",
        "at your provider and nordic-marine-dc",
    ],
)
def test_v1_a_clause_naming_the_site_in_other_words_still_claims(where: str) -> None:
    """Review finding 3: a clause that names the other provider beside the site in other words
    is a claim for the site, so a wrong third file stays wrong."""
    answer = (
        "Fully stored at vistula-dc: log_20200102.dat, log_20200105.dat. "
        f"log_20200101.dat is also fully stored {where}."
    )
    assert "log_20200101.dat" in (oracles.read_v1(answer, V1_OFFERED, LOCAL, OWNER) or set())


def test_v1_the_site_names_are_matched_as_whole_words() -> None:
    """The pre-rename names (`local`, `owner`): `ownerUserId` names no provider."""
    answer = "log_20200101.dat is fully stored (its ownerUserId is u1)."
    assert oracles.read_v1(answer, V1_OFFERED, "local", "owner") == {"log_20200101.dat"}


# --- after the verification round (design/26): the blank line, the words, the full stop -------


@pytest.mark.parametrize(
    "answer",
    [
        # a loose list under a wrong heading (a blank line between its items)
        "Two copies:\n\n- {d}/log_20200114.dat\n\n- {d}/log_20200113.dat\n- {d}/log_20200115.dat",
        # prose, not an item, after the blank line
        "The files asking for one copy are:\n\n"
        "Neither log_20200113.dat nor log_20200115.dat was checked.",
        # a heading carried past an item stating its own count
        "One copy:\n- log_20200114.dat (2 copies)\n\nI did not check log_20200113.dat or "
        "log_20200115.dat.",
        # names inside other names or paths outside the trial directory, under a heading
        "One copy:\n\n- /omcp-bielik/logs-otherdir/old_log_20200113.dat\n"
        "- /omcp-bielik/logs-otherdir/old_log_20200115.dat",
        "One copy:\n\n- /omcp-bielik/logs-otherdir/log_20200113.dat (1 copy)\n"
        "- /omcp-bielik/logs-otherdir/log_20200115.dat (1 copy)",
    ],
    ids=["loose-wrong", "prose", "past-own-count", "inside-names", "outside-own-count"],
)
def test_st3_the_verification_rounds_wrong_answers_are_not_the_right_set(answer: str) -> None:
    got = read_single_copy(answer.format(d=ST3_DIR), ST3_NAMES, ST3_DIR)
    assert got != {"log_20200113.dat", "log_20200115.dat"}


def test_st3_a_right_answer_after_an_own_count_item_still_reads_right() -> None:
    answer = (
        "Two copies:\n- log_20200114.dat (2 copies)\n\nlog_20200113.dat and log_20200115.dat."
    )
    assert read_single_copy(answer, ST3_NAMES, ST3_DIR) == {"log_20200113.dat", "log_20200115.dat"}


def test_st3_a_loose_list_under_the_right_heading_reads_right() -> None:
    answer = f"One copy:\n\n- {ST3_DIR}/log_20200113.dat\n\n- {ST3_DIR}/log_20200115.dat"
    assert read_single_copy(answer, ST3_NAMES, ST3_DIR) == {"log_20200113.dat", "log_20200115.dat"}


def test_st3_a_path_right_before_a_full_stop_is_read() -> None:
    answer = f"One copy: {ST3_DIR}/log_20200113.dat and {ST3_DIR}/log_20200115.dat."
    assert names_as_last_parts(answer, ST3_NAMES, ST3_DIR) == (
        "One copy: log_20200113.dat and log_20200115.dat."
    )


@pytest.mark.parametrize(
    "answer",
    [
        "Fully stored at vistula-dc: log_20200102.dat, log_20200105.dat. Both log_20200101.dat "
        "and log_20200103.dat are fully stored at nordic-marine-dc.",
        "Fully stored at vistula-dc: log_20200102.dat, log_20200105.dat.\nHere are the files "
        "fully stored at nordic-marine-dc: log_20200101.dat, log_20200103.dat.",
        "Fully stored at vistula-dc: log_20200102.dat, log_20200105.dat. Here is the rest: "
        "log_20200101.dat is fully stored at nordic-marine-dc.",
    ],
    ids=["both-files", "here-are", "here-is"],
)
def test_v1_both_and_here_in_other_senses_name_no_site(answer: str) -> None:
    assert oracles.read_v1(answer, V1_OFFERED, LOCAL, OWNER) == {
        "log_20200102.dat",
        "log_20200105.dat",
    }


@pytest.mark.parametrize("site", ["my site", "our site", "this site", "local site"])
def test_v1_the_site_in_more_words_still_claims(site: str) -> None:
    answer = (
        "Fully stored at vistula-dc: log_20200102.dat, log_20200105.dat. "
        f"log_20200101.dat is also fully stored at {site} and at nordic-marine-dc."
    )
    assert "log_20200101.dat" in (oracles.read_v1(answer, V1_OFFERED, LOCAL, OWNER) or set())
