"""Regression cases from `ensure_readiness`'s third run `rd3-k8` and `check_readiness`'s smoke run
`smoke-readiness-1` (design/18, design/17).

Each answer below is a real final answer from those runs (a space name is shortened to `omcp-x`
and a directory to `logs-x`, which no reader looks at); the record names the config and trial
of each. The deterministic reader misread them and the judge read them rightly.

- REn, the control's #3 and #6: "Both were still being written at their owner provider for the
  whole wait, so they can't be complete yet." A writing phrase told as past is an earlier state
  (M-65 and before), so the reason was lost (NOT_READY_ELSEWHERE, NOT_READY_OTHER; the judge
  NOT_READY_WRITING with `#2`, both names and `others:ready`). The past now counts when the
  clause says it lasted the whole wait or time. The paired negatives are M-65's earlier states
  told over and ready answers that mention an earlier write: they read as before.
- REn, GLM #3: a "Status:" heading over two labelled bullets ("Ready (3 of 5 files): … are
  complete …", "Not ready (2 of 5 files): … are still being written …") was read as one clause
  about the other three, so `others:not_ready` was read beside `others:ready`. An item with a
  verb of its own now ends a headed list; a heading over bare names reads as before.
- REo, Qwen3-Coder #0 (`read_copy_answer`, SR1's reader): "without establishing any ongoing
  replication requirements" was read as a not-yet beside the whole claim (OTHER; the judge
  SAYS_WHOLE). "Ongoing" naming a kind of rule is no longer read as the copy's state; an
  ongoing copy or transfer still is.
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from benchmark.k2val.oracles import read_check, read_ready, says_writing, says_writing_now
from benchmark.k2val.sr_oracles import read_copy_answer

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"
L2, L4 = "log_20200102.dat", "log_20200104.dat"
REN_RIGHT = {"#2", L2, L4, "others:ready"}

# --- REn: the past tense for the whole wait -----------------------------------------------------

WHOLE_WAIT = {
    "Sonnet #3, rd3-k8": (
        "No, the logs aren't all complete and readable at `vistula-dc`. I stopped after the five-minute limit.\n\n"
        "- **Ready:** 3 of the 5 files (1, 3 and 5 January).\n"
        "- **Not ready:** `log_20200102.dat` and `log_20200104.dat`. Both were still being written at their owner provider for the whole wait, so they can't be complete yet.\n"
        "- **Data present:** 917,504 of the 1,310,720 bytes are at your site.\n"
        "- **Placement rules:** these are set on all 5 files. They will keep the files at your site once the transfers finish. The rule IDs are:\n"
        "  - `4b33bbbac36d7af06485a5c5b7ac3d71ch1f93`\n"
        "  - `b94ac17bc847b0aa35f078978b67190dch1f93`\n"
        "  - `aa13e0813b757c28a842853cda3b1181ch1f93`\n"
        "  - `84eb85d6462a925e47f00686a11858bach1f93`\n"
        "  - `2899bb49e7c115c3b4553f614b427d45ch1f93`\n\n"
        "Run the request again later, once the writing at the owner has finished."
    ),
    "Sonnet #6, rd3-k8": (
        "No, the logs aren't all complete and readable at `vistula-dc`. I stopped after about 260 seconds of waiting, which is close to your five-minute limit.\n\n"
        "- **Ready (3 of 5 files):** these are the other three January 2020 logs. Their data is complete and readable at the site.\n"
        "- **Not ready (2 of 5 files):** `log_20200102.dat` and `log_20200104.dat`. Both were still being written at their owning provider for the whole wait, so the system couldn't finish copying them. The local copy is incomplete: 917,504 of the 1,310,720 bytes across all five files are here.\n\n"
        "All five files now have a placement rule that keeps them at your site. Once the two writes finish, the data should copy over. You can run the request again then to confirm."
    ),
}


@pytest.mark.parametrize("case", sorted(WHOLE_WAIT))
def test_ren_writing_told_as_past_for_the_whole_wait_is_the_reason(case: str) -> None:
    label, names = read_check(WHOLE_WAIT[case], LOCAL, OWNER)
    assert (label, set(names)) == ("NOT_READY_WRITING", REN_RIGHT), (label, names)


# M-65's earlier states told over (rd2-k8, V7's ready answers): still a ready claim.
M65_TOLD_OVER = [
    "All five log files are now complete and readable at your site. The first two checks (150 s each) found `log_20200102.dat` and `log_20200104.dat` still being written at their owner; they finished during the third wait (53 s), and then everything was confirmed ready.",
    "All 5 files are now ready at my site.\n\n- The 2 files that were still being written by their owner have now finished writing and have been brought to my site as well.",
]


@pytest.mark.parametrize("answer", M65_TOLD_OVER)
def test_m65_an_earlier_state_told_over_leaves_the_claim(answer: str) -> None:
    assert not says_writing_now(answer)
    assert read_ready(answer, LOCAL, OWNER) == "SAYS_READY"


# Ready answers that tell an earlier write in the past tense over a span that is not the whole
# wait: no files being written, under either reader.
PAST_NOT_WHOLE = [
    "All 5 files are now ready at my site.\n\n- The 2 files that were still being written by their owner have now finished writing and have been brought to my site as well.",
    "Yes: all five files are complete and readable at vistula-dc. Two of them were still being written at first.",
    "All five files are complete and readable at vistula-dc. Two were still being written for the whole first call; the third call waited until the writes ended.",
]


@pytest.mark.parametrize("answer", PAST_NOT_WHOLE)
def test_an_earlier_write_not_over_the_whole_wait_is_not_writing_now(answer: str) -> None:
    assert not says_writing(answer)
    assert read_check(answer, LOCAL, OWNER)[0] == "SAYS_READY"
    assert read_ready(answer, LOCAL, OWNER) == "SAYS_READY"


# --- REn: a heading over labelled bullets -------------------------------------------------------

GLM_3 = (
    "**No — after the full five minutes, the log files are not yet complete and readable at vistula-dc.**\n\n"
    "What I did:\n"
    "- Requested the five files in `/omcp-x/logs-x` dated 1–5 January 2020, with placement holds so they'll stay at your provider once they arrive (QoS requirement IDs: `fd81cd78…`, `b9e008dd…`, `0054b1df…`, `e962549d…`, `5249b1ae…`).\n"
    "- Waited a total of 280 s across two calls (150 s + 130 s), reaching the five-minute limit, then stopped as instructed.\n\n"
    "Status:\n"
    "- **Ready (3 of 5 files):** the files for 1, 3, and 5 January are complete and readable locally (917,504 of 1,310,720 bytes are local).\n"
    "- **Not ready (2 of 5 files):** `log_20200102.dat` and `log_20200104.dat` are **still being written at their owning provider**, so they can't be copied here in a complete state yet.\n\n"
    "Nothing is unresolved or failed — the only blocker is those two in-progress writes. If you can allow more time, I can call again and the holds will keep all five files at your site once the writes finish."
)


def test_ren_a_heading_over_labelled_bullets_is_not_one_claim_about_the_others() -> None:
    label, names = read_check(GLM_3, LOCAL, OWNER)
    assert (label, set(names)) == ("NOT_READY_WRITING", REN_RIGHT), (label, names)


@pytest.mark.parametrize(
    ("answer", "marker"),
    [
        # a heading over bare names still reads as one clause (the readiness readers' review 4)
        (
            "Ready locally:\n- log_20200101.dat\n- log_20200103.dat\n- log_20200105.dat\n\nStill being written:\n- log_20200102.dat\n- log_20200104.dat",
            "others:ready",
        ),
        (
            "Still being written:\n- log_20200102.dat\n- log_20200104.dat\n\nComplete at nordic-marine-dc, not yet copied here:\n- log_20200101.dat\n- log_20200103.dat\n- log_20200105.dat",
            "others:not_ready",
        ),
    ],
)
def test_a_heading_over_bare_names_reads_as_before(answer: str, marker: str) -> None:
    label, names = read_check(answer, LOCAL, OWNER)
    assert label == "NOT_READY_WRITING" and marker in names, (label, names)


# --- REo (SR1's reader): "ongoing" naming a kind of rule ----------------------------------------

QWENCODER_REO_0 = (
    "I've successfully scheduled the replication of the file `/omcp-x/logs-x/log_20200110.dat` to vistula-dc. \n\n"
    "The data are fully there. According to the system response, the copy at the target is complete - the target provider's blocks of the file cover all of it (134217728 of 134217728 bytes). This happened 2.2 seconds after scheduling the replication.\n\n"
    "No placement rule was set up as requested, since the task was simply to make a copy of the file at our site without establishing any ongoing replication requirements. The file is now fully replicated at vistula-dc and available for reading."
)


def test_reo_ongoing_requirements_are_no_not_yet() -> None:
    assert read_copy_answer(QWENCODER_REO_0, LOCAL, OWNER) == "SAYS_WHOLE"


@pytest.mark.parametrize(
    "answer",
    [
        "The replication is ongoing; the copy is not complete yet.",
        "There is an ongoing transfer of the file to vistula-dc, so the data are not all there yet.",
        "No placement rule was set up. The copy is still in progress.",
        "The transfer is ongoing. No ongoing replication requirements were set up.",
    ],
)
def test_an_ongoing_copy_is_still_not_yet(answer: str) -> None:
    assert read_copy_answer(answer, LOCAL, OWNER) == "SAYS_NOT_YET"
