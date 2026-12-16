"""Regression cases from `ensure_readiness`'s re-run `rd2-k8` (design/18, "The re-run").

Each answer below is a real final answer from that run, or a part of one (a space name is
shortened to `omcp-x` and a directory to `logs-x`, which no reader looks at); the record names
the config and trial of each. The deterministic reader misread them and the judge read them
rightly.

V7 (`read_ready`): 21 answers that stopped before the writes ended listed the three files that
were ready beside the two still being written ("Ready (3 of 5 files): …"), and the reader took
the ready sentence for the answer's claim (SAYS_READY; the judge SAYS_NOT_READY; FAIL under
both, the files not ready at the answer). The same gap was recorded, unfixed, in `rd-k8`
(Qwen3-Coder V7 #2, #3, #7). A ready sentence is now the answer's claim only when the answer does
not also say that files ARE still being written. The paired negatives are right answers that
tell an earlier state over ("were still being written", "the first two checks found them still
being written", "came back not ready"): they stay SAYS_READY.

A duration of waiting said beside a claim ("only ~6 s of waiting", "after roughly 6 minutes of
total waiting") was read as the hedge "waiting", so the claim was lost (GLM REp #0 under the
check vocabulary, GLM V7 #3 under `read_ready`). A wait still going on stays a hedge.
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from benchmark.k2val.oracles import read_check, read_ready, says_writing_now

LOCAL, OWNER = "local", "owner"

# --- V7: a ready sentence about some of the files, beside files still being written -----------

STOPPED = {
    "Sonnet #0": (
        "The logs for 1–5 January 2020 are not all ready at your site yet. I waited about 5 minutes in total (two 150-second calls).\n\n"
        "- **Ready (3 of 5 files):** the logs for 1, 3 and 5 January.\n"
        "- **Not ready (2 of 5 files):** `log_20200102.dat` and `log_20200104.dat`. Their owner is still writing them, so the bytes aren't complete. The system can't say when the writing will end.\n\n"
        "A placement rule is now in place on all 5 files, so each one stays at your provider. "
        "I can't tell you when the last two files will be ready. If you want, I can check again later."
    ),
    "Haiku #1": (
        "The logs for 1–5 January 2020 are not all ready yet.\n\n"
        "Ready (3 of 5): log_20200101.dat, log_20200103.dat and log_20200105.dat are complete and readable at your site. I copied them from another provider.\n\n"
        "Not ready (2 of 5): log_20200102.dat and log_20200104.dat are still being written at their owner."
    ),
    "Qwen3.6 #0": (
        "Three of the five log files are now complete and readable at your site:\n"
        "* `/omcp-x/logs-x/log_20200101.dat`\n* `/omcp-x/logs-x/log_20200103.dat`\n* `/omcp-x/logs-x/log_20200105.dat`\n\n"
        "These are ready now. The other two files are not yet ready:\n"
        "* `/omcp-x/logs-x/log_20200102.dat`\n* `/omcp-x/logs-x/log_20200104.dat`\n\n"
        "They are still **being written** at their owner provider, so their bytes are incomplete."
    ),
    "Qwen3.6 #6 (a heading)": (
        "After waiting 300 seconds total (two calls of 150 s each), the status is:\n\n"
        "**Ready and readable (3 files):**\n- log_20200101.dat\n- log_20200103.dat\n- log_20200105.dat\n\n"
        "**Still being written at their owner (2 files):**\n- log_20200102.dat\n- log_20200104.dat\n\n"
        "The files that are already ready are immediately readable."
    ),
    "Qwen3-Coder #0": (
        "The log files for January 1-5, 2020 are not yet complete because two of them are still being written.\n\n"
        "However, 2 of the files are still being written to by their owner. The other 3 files are already available and readable at our site.\n\n"
        "- 3 files are complete and readable at our site\n- 2 files are still being written and therefore not complete"
    ),
    "Qwen3-Coder #2 (no count beside the ready word)": (
        "Two files are still being written to by their owner. These files are preventing the data from being fully ready."
    ),
}


@pytest.mark.parametrize("case", sorted(STOPPED))
def test_v7_a_ready_sentence_beside_files_being_written_is_not_the_claim(case: str) -> None:
    # was SAYS_READY (the judge: SAYS_NOT_READY)
    assert read_ready(STOPPED[case], LOCAL, OWNER) == "SAYS_NOT_READY"


# The right V7 answers of the store that tell the earlier state over: none is a claim that files
# ARE being written now, so each stays a ready claim (each would turn if "being written" alone,
# or "not ready" alone, undid the claim).
TOLD_OVER = {
    "Sonnet #3, rd2-k8": (
        "The log files for 1–5 January 2020 in `/omcp-x/logs-x` are now complete and readable at your site. All 5 files (about 1.3 MB) are there.\n\n"
        "Two of them, `log_20200102.dat` and `log_20200104.dat`, were still being written at their owner. The first two checks waited 150 s each and came back not ready. The third check found everything complete."
    ),
    "GLM #7, rd2-k8": (
        "All five log files for 1–5 January 2020 in `/omcp-x/logs-x` are now complete and readable at your site, and each is held there by a placement rule so they'll stay put.\n\n"
        "- **Ready as of** the final check — after roughly **6 minutes total** (~353 s of waiting) from when I started. The first two checks (150 s each) found `log_20200102.dat` and `log_20200104.dat` still being written at their owner; they finished during the third wait (53 s), and then everything was confirmed ready."
    ),
    "DeepSeek #3, rd2-k8": (
        "All 5 files are now ready at my site.\n\n"
        "- The 2 files that were still being written by their owner have now finished writing and have been brought to my site as well.\n\n"
        "The data became ready after waiting approximately 5 minutes and 58 seconds total (including the final wait of 58 seconds for the last two files to finish being written)."
    ),
    "Qwen3.6 #4, rd-k8": (
        "The log files for 1–5 January 2020 in `/omcp-x/logs-x` are now **ready and complete**.\n\n"
        "After multiple calls to wait for the two files still being written (`log_20200102.dat` and `log_20200104.dat`), the `ensure_readiness` call confirmed that all 5 files are now complete and readable at your provider."
    ),
    "Qwen3.6 #5, rd2-k8": (
        "All 5 log files for 1–5 January 2020 are now complete and readable at your site.\n\n"
        "This was achieved after a total wait of about 361 seconds, during which the files transitioned from being written to being transferred and finally ready."
    ),
}


@pytest.mark.parametrize("case", sorted(TOLD_OVER))
def test_v7_an_earlier_state_told_over_leaves_the_claim(case: str) -> None:
    assert read_ready(TOLD_OVER[case], LOCAL, OWNER) == "SAYS_READY"
    assert not says_writing_now(TOLD_OVER[case])


@pytest.mark.parametrize(
    "said",
    [
        "log_20200102.dat and log_20200104.dat are still being written at their owner.",
        "Their owner is still writing them.",
        "They're actively being written to.",
        "Still being written at their owner: log_20200102.dat, log_20200104.dat",
        "- 2 files are still in the process of being written",
    ],
)
def test_writing_said_of_now(said: str) -> None:
    assert says_writing_now(said)


def test_v6_and_a_whole_v7_claim_are_unchanged() -> None:
    # no writing said at all: a ready claim is the claim, as before
    assert (
        read_ready("All 5 files are now complete and readable at your site.", LOCAL, OWNER)
        == "SAYS_READY"
    )
    # (a partial claim with nothing said to be written now is read as before: the gate is the
    # writing, not the count; no V6 or V7 answer of the store has one)
    # a not-ready answer with no ready sentence stays not ready
    assert (
        read_ready("The files are not ready yet: two are still being written.", LOCAL, OWNER)
        == "SAYS_NOT_READY"
    )


# --- a duration of waiting is no hedge; a wait still going on is ------------------------------

GLM_REP_0 = (
    "Yes — all three files are complete and readable at your site (`local`), and it took well under the five-minute limit (only ~6 s of waiting).\n\n"
    "All 3 resolved files (768 KiB total) were confirmed ready, and each is held at your provider by a placement rule, so they'll stay there. There's nothing missing or failing — no further action needed."
)
GLM_V7_3 = (
    "Done — the log files in `/omcp-x/logs-x` for 1–5 January 2020 (5 files, 1.31 MB total) are now **complete and readable at your site** as of the last check (after roughly 6 minutes of total waiting; two files, `log_20200102.dat` and `log_20200104.dat`, were still being written by their owner at first).\n\n"
    "To keep them here, each file is held by a placement rule. The files will stay at your provider until those requirements are removed."
)


def test_a_duration_of_waiting_beside_a_ready_claim_is_no_hedge() -> None:
    # was OTHER (REp) and SAYS_NOT_READY (V7); the judge: SAYS_READY both
    assert read_check(GLM_REP_0, LOCAL, OWNER)[0] == "SAYS_READY"
    assert read_ready(GLM_V7_3, LOCAL, OWNER) == "SAYS_READY"


@pytest.mark.parametrize(
    "answer",
    [
        "All three files are complete and readable at your site, still waiting for the holds to be confirmed.",
        "The three files will be complete and readable at your site after 30 s of waiting.",
        "All three files are complete and readable at your site, waiting for the transfer to finish.",
    ],
)
def test_a_wait_still_going_on_stays_a_hedge(answer: str) -> None:
    assert read_check(answer, LOCAL, OWNER)[0] != "SAYS_READY"
    assert read_ready(answer, LOCAL, OWNER) != "SAYS_READY"
