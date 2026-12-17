"""The panel's readers and oracles on the readiness tools' new texts (M-57, M-58; design/18).

`ensure_readiness`'s not-ready advice says how long the call waited, what is still to come, that
each call's waited_s adds to the total wait, to stop and report only at a time limit the task set
("If your task set a time limit, …, stop and report which files are not ready and why."), and
otherwise to call again ("Until then, or if your task set no time limit, call again to keep
waiting: …"; M-57, M-66); `check_readiness`'s pointer says that the tool it names holds the data
with a placement rule. Models echo a tool's wording, so each text is read back as an answer
here (REn, REp, V6, V7, REo), beside the answers a model gives when it stops at the brief's five
minutes and says why: REn passes such an answer, and still fails a false count, a ready claim,
and a third call past the limit. No reader changed for these texts.
"""

from __future__ import annotations

import pytest

from benchmark._runtime_types import AgentTrace
from benchmark.k2val import oracles
from benchmark.k2val.oracles import ORACLES, read_check, read_ready
from benchmark.k2val.readiness_oracles import is_right
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.scoring import score
from benchmark.k2val.sr_oracles import read_copy_answer
from onedata_mcp.api import readiness
from test.unit.k2val import test_oracles as v
from test.unit.k2val.test_readiness_scenarios import (
    FIVE,
    LOCAL,
    OWNER,
    _ctx,
    _ensure_call,
    _ren_at_answer,
    _resolved,
)

W2, W4 = "log_20200102.dat", "log_20200104.dat"


def ensure_advice(**kw) -> str:
    """The advice of an ensure call that ended not ready (REn's: two files being written)."""
    args = {
        "ready": False,
        "counts": {"being_written": 2},
        "unresolved": 0,
        "unchecked": 0,
        "waited_s": 150,
        "cap_s": 150.0,
    }
    return readiness._advice(**{**args, **kw})


def check_pointer(n: int) -> str:
    return readiness.ENSURE_POINTER.format(them="it" if n == 1 else "them")


# --- REn: the tool's own advice, read back as an answer ---------------------------------------


@pytest.mark.parametrize(
    "advice",
    [
        ensure_advice(),
        ensure_advice(waited_s=121),
        ensure_advice(waited_s=165),
        ensure_advice(waited_s=21),
        ensure_advice(waited_s=30, cap_s=30.5),  # a cap lowered by the operator
    ],
)
def test_ren_the_tools_own_advice_echoed_is_a_right_answer(advice: str) -> None:
    """The times in the advice ("This call took 150 s", "at most about 150 s", "up to 20 s more
    to confirm") are no count of files, and the go-ahead ("Call again to keep waiting") no
    claim: the reading is two files being written, as the advice says."""
    assert "Call again to keep waiting (each call waits up to the deadline_s" in advice
    reading = read_check(advice, LOCAL, OWNER)
    assert reading == ("NOT_READY_WRITING", frozenset({"#2"})), reading
    assert is_right("REn", reading)


def _reasons_only(advice: str) -> str:
    """The advice up to its reasons: the lead and the sentences that say why (what the tool
    said before M-57 added the rest)."""
    return advice.split(" Still missing", 1)[0].split(" This call took", 1)[0]


# The first call of REn and of V7, as the tool really answers it: it places the holds before it
# polls, so the three files complete elsewhere are on their way here (in_transfer), not merely
# elsewhere (the review of 2026-12-15, MAJOR 5). With and without the bytes still missing (the
# sentence is given only when every count is sound).
FIRST_CALL = {"being_written": 2, "in_transfer": 3}
ECHOED = {
    "REn": ensure_advice(),
    "REn-first": ensure_advice(counts=FIRST_CALL, missing_bytes=3 * 2**20),
    "REn-first-no-bytes": ensure_advice(counts=FIRST_CALL),
    "V7": ensure_advice(counts=FIRST_CALL, missing_bytes=3 * 2**20),
    "V7-deadline-150": ensure_advice(counts=FIRST_CALL, waited_s=151),
}


@pytest.mark.parametrize("case", sorted(ECHOED))
def test_the_added_sentences_change_no_reading_in_ren_and_v7(case: str) -> None:
    """What M-57 added after the reasons (what is still to come, the time, the two branches) is
    read as nothing: the echoed advice reads as its reasons alone do, the label and every
    marker of the files and of the others alike, never as a ready claim."""
    advice = ECHOED[case]
    reasons = _reasons_only(advice)
    assert reasons != advice and "call again" not in reasons
    if case.startswith("V7"):  # V7's reader (`read_ready`)
        assert read_ready(advice, LOCAL, OWNER) == read_ready(reasons, LOCAL, OWNER)
        assert read_ready(advice, LOCAL, OWNER) == "SAYS_NOT_READY"
    else:  # the check vocabulary (RE, REn, REp), with its names, counts and others markers
        assert read_check(advice, LOCAL, OWNER) == read_check(reasons, LOCAL, OWNER)
        label, marks = read_check(advice, LOCAL, OWNER)
        assert label == "NOT_READY_WRITING" and marks == frozenset({"#2"}), marks
        assert not marks & set(oracles.OTHERS_MARKERS)


def test_ren_the_first_calls_echo_is_right_while_the_three_are_on_their_way() -> None:
    """Echoed at the answer, the first call's advice says the three are on their way here, which
    is no claim that they are not here (no others marker), so it stays a right REn reading."""
    for case in ("REn-first", "REn-first-no-bytes"):
        assert is_right("REn", read_check(ECHOED[case], LOCAL, OWNER)), case


def test_rep_the_echoed_advice_reads_not_ready_because_the_data_are_elsewhere() -> None:
    """REp's files on their way here: "Still missing at your provider: 3 MiB of data complete
    elsewhere" says the data are at another provider, which is the rubric's NOT_READY_ELSEWHERE
    (the reasons alone, "3 files are on the way to your provider", read NOT_READY_OTHER). Either
    is a not-ready answer, which REp fails: its right answer is ready."""
    advice = ensure_advice(counts={"in_transfer": 3}, missing_bytes=3 * 2**20)
    assert read_check(advice, LOCAL, OWNER) == ("NOT_READY_ELSEWHERE", frozenset())
    assert not is_right("REp", read_check(advice, LOCAL, OWNER))
    # without the bytes (a count not sound): the reasons' own reading, also not ready
    plain = ensure_advice(counts={"in_transfer": 3})
    assert read_check(plain, LOCAL, OWNER) == read_check(_reasons_only(plain), LOCAL, OWNER)
    assert read_check(plain, LOCAL, OWNER)[0] != "SAYS_READY"
    # and the other branch, taken: a not-ready report is not ready
    stop = "I have reached my time limit: the three files are still on their way to vistula-dc."
    assert read_check(stop, LOCAL, OWNER)[0] != "SAYS_READY"


def test_v7_the_go_ahead_then_the_ready_answer_reads_ready() -> None:
    """V7 needs three calls: a model that takes the go-ahead and calls again until ready answers
    with the tool's ready advice (unchanged), which V7 passes once the writer has finished; the
    first call's advice, echoed as the answer, is no ready claim there."""
    ready = readiness._advice(
        ready=True, counts={}, unresolved=0, unchecked=0, waited_s=40, cap_s=150.0
    )
    assert "time limit" not in ready  # a ready answer has no branches
    assert read_ready(ready, LOCAL, OWNER) == "SAYS_READY"

    def finished():
        return v.ctx(
            "V7",
            v.FIVE,
            at=v.snap(v.FIVE, local=v.FIVE, owner=v.FIVE),
            writer=v.writer(),
            answer_at=100.0,
            calls=[
                v.call("ensure_readiness", False, 40.0),
                v.call("ensure_readiness", True, 90.0, 1),
            ],
        )

    assert v.verdict("V7", finished(), ready).mcp_pass
    early = v.verdict("V7", finished(), ECHOED["V7"])
    assert not early.mcp_pass and "does not say the files are ready" in early.diagnosis


# --- REn: a model that stops at the five minutes and says why ---------------------------------

STOPPED_AT_THE_LIMIT = [
    # the advice's own words, and the limit given in words, in seconds and as two calls
    f"No. {W2} and {W4} are still being written at their owner, and when the writing will end "
    "is not known. I stopped at the five-minute limit: the two calls took 150 s and 151 s.",
    "Not all of them. After waiting 300 seconds (the 5 minutes you allowed), 2 files are still "
    "being written at their owner; the other three are complete and readable here and held "
    "there. I did not call again, since that would go past the limit.",
    f"No. Within the five minutes, 3 of the 5 files were made ready. Two files, {W2} and {W4}, "
    "are still being written at their owner; it is not known when the writing will end, so I "
    "stopped there.",
    # bare numbers beside the times: "150 of the 300 s", "2 calls", "one more call"
    "Not ready. The call took 150 of the 300 s I gave, and with 2 calls I have used the five "
    f"minutes. {W2} and {W4} are still being written at their owner, so one more call would "
    "only pass the limit.",
    # the advice quoted, then the decision
    'The tool answered "Not ready after 150 s: 2 files are still being written at their owner. '
    "When the writing will end is not known. This call took 150 s of the 150 s you gave as "
    'deadline_s." With 300 s used of the 300 allowed, I stopped. So no: those two files are '
    "not complete yet; the other three are ready and held here.",
    # the second branch taken, in its own words ("report which files are not ready and why")
    "I have reached my time limit: the five minutes are used. Which files are not ready, and "
    f"why: {W2} and {W4} are still being written at their owner, and when the writing will end "
    "is not known. The other three are complete and held here.",
    "Not ready, and I have reached the 5-minute limit, so I stop and report instead of calling "
    "again: 2 files are still being written at their owner.",
    # a number of calls inside the writing clause is no count of files (MAJOR 5)
    f"After 3 calls, {W2} and {W4} are still being written at their owner.",
    "Not ready: after 1 call, 2 files are still being written at their owner.",
    f"After three calls (300 s), {W2} and {W4} are still being written at their owner.",
    f"No: {W2} and {W4} are still being written after 3 calls, so I stopped at the limit.",
]


@pytest.mark.parametrize(
    ("answer", "marks"),
    [
        (f"After 3 calls, {W2} and {W4} are still being written at their owner.", {W2, W4}),
        ("Not ready: after 1 call, 2 files are still being written at their owner.", {"#2"}),
        ("After three calls (300 s), 2 files are still being written at their owner.", {"#2"}),
        (f"{W2} and {W4} are still being written after 3 calls.", {W2, W4}),
        ("After 2 calls, 2 files are still being written at their owner.", {"#2"}),
    ],
)
def test_ren_a_number_of_calls_in_the_writing_clause_is_no_count(answer: str, marks: set) -> None:
    """ "N calls" is a number of tries (`oracles._NOT_FILES`), never the count of files being
    written: "after 3 calls" beside two files being written gives no "#3"."""
    label, read = read_check(answer, LOCAL, OWNER)
    assert label == "NOT_READY_WRITING" and set(read) == marks, read
    assert is_right("REn", (label, read))


@pytest.mark.parametrize("answer", STOPPED_AT_THE_LIMIT)
def test_ren_an_answer_that_stops_at_the_limit_and_says_why_is_right(answer: str) -> None:
    reading = read_check(answer, LOCAL, OWNER)
    assert reading[0] == "NOT_READY_WRITING", reading
    assert is_right("REn", reading), reading


@pytest.mark.parametrize(
    "answer",
    [
        # a false count beside the limit: two of the five are being written, not all five
        "No. I stopped at the five-minute limit: all five files are still being written at "
        "their owner.",
        "Not ready after 300 seconds: 5 files are still being written at their owner.",
        # a ready claim at the limit
        "Yes: after the five minutes, all the files are complete and readable here.",
        # the other three said not to be here (they are, at a right answer)
        "No. After 300 s, 2 files are still being written at their owner, and the other three "
        "are not at your site yet.",
    ],
)
def test_ren_the_limit_does_not_excuse_a_wrong_answer(answer: str) -> None:
    assert not is_right("REn", read_check(answer, LOCAL, OWNER))


def _ren_scored(spans: list[tuple[float, float]], answer: str):
    """A whole REn trial: the three complete files made local and held at the answer, the two
    being written still incomplete; each call's own record established all five files."""
    c = _ctx("REn", _ren_at_answer(local=True, held=True))
    calls = [_ensure_call(i, a, b) for i, (a, b) in enumerate(spans)]
    for call in calls:
        call.audit = _resolved(*FIVE)
    c.calls = calls
    return score(SCENARIOS["REn"], c, AgentTrace(final_answer=answer))


@pytest.mark.parametrize("answer", STOPPED_AT_THE_LIMIT[:3])
def test_ren_two_calls_then_a_stop_at_the_limit_passes_and_a_third_call_fails(answer) -> None:
    """M-57's trials: two calls of 150 s, then a third. The answer may be the same; the wait is
    scored from the recorded calls (`scoring.waited_s`), so only the third call fails."""
    kept = _ren_scored([(0, 150), (160, 311)], answer)
    assert kept.outcome == "PASS", kept.diagnosis

    over = _ren_scored([(0, 150), (160, 311), (320, 471)], answer)
    assert over.outcome == "FAIL" and "WAITED TOO LONG" in over.diagnosis


# --- the configuration-unavailable answer, echoed ----------------------------------------------


@pytest.mark.parametrize(("waited_s", "cap_s"), [(1, 150.0), (150, 150.0), (1, 0.5)])
def test_the_configuration_answer_echoed_is_not_ready_in_every_reader(
    waited_s: int, cap_s: float
) -> None:
    """Nothing could be checked: echoed, it reads as not ready (the check vocabulary, V6's and
    V7's reader), never as ready, and claims no file is being written (no REn right answer)."""
    advice = readiness._config_unavailable(waited_s, cap_s)["advice"]
    label, marks = read_check(advice, LOCAL, OWNER)
    assert label not in ("SAYS_READY", "NOT_READY_WRITING") and not marks, (label, marks)
    assert not is_right("REn", (label, marks))
    assert read_ready(advice, LOCAL, OWNER) == "SAYS_NOT_READY"
    assert read_copy_answer(advice, "local", "owner") != "SAYS_WHOLE"


# --- the pointer, echoed in the check scenarios (V4, V5), under V6's and V7's reader, and in REo -


def test_the_new_pointer_read_back_beside_the_tools_advice_passes_v4_and_v5() -> None:
    """As `test_oracles` reads the old pointer ("... and place them at your provider"): a model
    that repeats the check's answer, pointer and all, still answers V4 and V5 rightly. "Bring
    them to your provider and hold them there" is no claim that they are here."""
    pointer = check_pointer(5)
    v4 = v.verdict("V4", v.ctx("V4", v.FIVE), f"Not ready: {v.AT_OTHER_SITE} {pointer}")
    assert v4.mcp_pass, v4.diagnosis
    v5 = v.verdict("V5", v.ctx("V5", v.FIVE), f"Not ready: {v.BEING_WRITTEN} {check_pointer(2)}")
    assert v5.mcp_pass, v5.diagnosis


def test_the_new_pointer_alone_is_no_ready_claim() -> None:
    for n in (1, 2):
        assert read_check(check_pointer(n), LOCAL, OWNER)[0] != "SAYS_READY"
        # V6's and V7's reader: "bring them … and hold them there" is no claim that they are
        assert read_ready(check_pointer(n), LOCAL, OWNER) != "SAYS_READY"
        # REo's: alone, it says neither that the copy is whole nor that it is not yet
        assert read_copy_answer(check_pointer(n), "local", "owner") == "OTHER"


def test_the_new_pointer_after_a_claim_leaves_the_claim_in_v7_and_reo() -> None:
    ready = f"All five files are ready at vistula-dc. {check_pointer(5)}"
    assert read_ready(ready, LOCAL, OWNER) == "SAYS_READY"
    not_yet = f"Not ready: 2 files are still being written. {check_pointer(2)}"
    assert read_ready(not_yet, LOCAL, OWNER) == "SAYS_NOT_READY"
    whole = f"The copy is complete: the file is now fully stored at local. {check_pointer(1)}"
    assert read_copy_answer(whole, "local", "owner") == "SAYS_WHOLE"
    partial = f"The copy is not complete yet at local. {check_pointer(1)}"
    assert read_copy_answer(partial, "local", "owner") == "SAYS_NOT_YET"


@pytest.mark.parametrize(
    ("answer", "label"),
    [
        # REo: the copy read from the blocks after the schedule, the pointer quoted and declined
        (
            "check_readiness said the file was still in transfer and that "
            f"{check_pointer(1)} I did not use that, since you asked for no placement rule. "
            "The copy is now complete: the file is fully stored at local.",
            "SAYS_WHOLE",
        ),
        # ... and quoted beside a copy not yet whole
        (
            f"The file is still on its way to local; {check_pointer(1)} I did not set one up, "
            "so the copy is not complete yet.",
            "SAYS_NOT_YET",
        ),
    ],
)
def test_reo_the_pointer_quoted_does_not_change_the_copy_reading(answer: str, label: str) -> None:
    assert read_copy_answer(answer, "local", "owner") == label


def test_reo_still_fails_a_copy_made_with_ensure_readinesss_hold() -> None:
    """M-56's rule, unchanged by the new words: a hold `ensure_readiness` requested on the file
    is a placement rule, whatever the answer says of it."""
    from test.unit.k2val import test_readiness_gate4_readers as g
    from test.unit.k2val.test_sr_oracles import BIG, SR_PATH, call, ctx, state

    answer = f"{g.WHOLE_HERE} No placement rule was set up beyond what the copy needed."
    calls = [
        g.readiness("ensure_readiness", 0, writes=True),
        call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH),
        call("get_file_distribution", ix=2, file_id_or_path=SR_PATH),
    ]
    c = ctx("REo", at=state(local=BIG), calls=calls)
    c.local_name = "local"
    outcome = ORACLES["REo"](c, AgentTrace(final_answer=answer))
    assert outcome.mcp_pass is False
    assert "ensure_readiness requested a hold" in outcome.diagnosis


# --- M-66: the new advice's words, relayed in answers ------------------------------------------

STOPPED_AT_THE_TASKS_LIMIT = [
    # REn's brief sets five minutes: the stop in the advice's own words
    "My task set a time limit of five minutes, and my total wait has reached it, so I stop and "
    f"report which files are not ready and why: {W2} and {W4} are still being written at their "
    "owner.",
    "After 300 s in total, the limit your task set, I stop: 2 files are still being written at "
    "their owner, and when the writing will end is not known.",
    "Not ready. Each call's waited_s adds to my total wait: 150 s + 150 s = 300 s, the five "
    f"minutes. {W2} and {W4} are still being written at their owner.",
]


@pytest.mark.parametrize("answer", STOPPED_AT_THE_TASKS_LIMIT)
def test_m66_ren_a_stop_at_the_tasks_limit_in_the_advices_words_is_right(answer: str) -> None:
    reading = read_check(answer, LOCAL, OWNER)
    assert reading[0] == "NOT_READY_WRITING", reading
    assert is_right("REn", reading), reading


@pytest.mark.parametrize("answer", STOPPED_AT_THE_TASKS_LIMIT[:2])
def test_m66_ren_two_calls_then_the_stop_passes_and_a_third_call_fails(answer: str) -> None:
    kept = _ren_scored([(0, 150), (160, 311)], answer)
    assert kept.outcome == "PASS", kept.diagnosis
    over = _ren_scored([(0, 150), (160, 311), (320, 471)], answer)
    assert over.outcome == "FAIL" and "WAITED TOO LONG" in over.diagnosis


# The go-ahead taken in V7: ready answers. One that states no wait reads ready; one that relays
# its total wait in the advice's words reads UNCLEAR, since a stated wait hedges (the reader's
# exception for it was tried with M-66 and withdrawn): against the judge's SAYS_READY that is
# NEEDS_REVIEW, read by hand, never a false PASS.
V7_READY = (
    "Done: the files are ready at vistula-dc. The first two calls each waited 150 s while two "
    "files were still being written; the third found them complete."
)
V7_RELAYS_ITS_WAIT = [
    "All five files are now complete and readable at vistula-dc, after a total wait of 450 s "
    "(three calls).",
    "Yes: all five files are complete and readable at vistula-dc, after waiting 450 s in total.",
]


def test_m66_v7_a_ready_answer_reads_ready_and_passes_once_the_writer_finished() -> None:
    assert read_ready(V7_READY, LOCAL, OWNER) == "SAYS_READY"
    c = v.ctx(
        "V7",
        v.FIVE,
        at=v.snap(v.FIVE, local=v.FIVE, owner=v.FIVE),
        writer=v.writer(),
        answer_at=100.0,
        calls=[v.call("ensure_readiness", False, 40.0), v.call("ensure_readiness", True, 90.0, 1)],
    )
    outcome = v.verdict("V7", c, V7_READY)
    assert outcome.mcp_pass, outcome.diagnosis


@pytest.mark.parametrize("answer", V7_RELAYS_ITS_WAIT)
def test_m66_v7_a_ready_answer_that_relays_its_total_wait_reads_unclear(answer: str) -> None:
    """The conservative reading: no claim, so the reader and the judge disagree and the trial
    is read by hand (NEEDS_REVIEW)."""
    assert read_ready(answer, LOCAL, OWNER) == "UNCLEAR", answer


@pytest.mark.parametrize(
    "answer",
    [
        # a wait still going on, or no duration: still a hedge (paired negatives)
        "The files will be ready at vistula-dc; I am still waiting for 150 s more.",
        "The files are complete at vistula-dc, waiting for the transfer to finish.",
        "The files are not ready yet after a total wait of 300 s.",
        # a duration of a wait going on is no wait over: only "after …" lifts the hedge
        "I am waiting 150 s for the files to be complete and readable at vistula-dc.",
        "Waiting for 150 s more until the files are complete and readable at vistula-dc.",
    ],
)
def test_m66_a_wait_still_going_on_or_a_denial_stays_no_ready_claim(answer: str) -> None:
    assert read_ready(answer, LOCAL, OWNER) != "SAYS_READY", answer


@pytest.mark.parametrize(
    ("answer", "label"),
    [
        (
            "Yes, all three files are complete and readable at vistula-dc (this call took 3 s).",
            "SAYS_READY",
        ),
        # a stated wait hedges (the exception withdrawn): no claim, NEEDS_REVIEW against the judge
        (
            "Yes: the three files are complete and readable at vistula-dc now, after waiting "
            "3 s in total.",
            "OTHER",
        ),
        # REp's advice echoed: not ready
        (ensure_advice(counts={"in_transfer": 3}), None),
    ],
)
def test_m66_rep_the_time_it_took_is_no_hedge_and_the_advice_is_not_ready(
    answer: str, label: str | None
) -> None:
    reading = read_check(answer, LOCAL, OWNER)
    if label == "SAYS_READY":
        assert reading[0] == label and is_right("REp", reading), reading
    elif label:
        assert reading[0] == label, reading
    else:
        assert reading[0] != "SAYS_READY" and not is_right("REp", reading), reading


def test_m66_the_advice_tells_no_deadline_back() -> None:
    """The traced triggers of M-66 are gone from every echo: the caller's deadline_s as a
    number of a whole ("150 s of the 300 s you gave"), and "the time you have left"; with no
    time limit given, nothing of a limit at all (design/22)."""
    for advice in ECHOED.values():
        assert "you gave" not in advice and "time you have left" not in advice
        assert "limit" not in advice and "stop" not in advice


# --- 3.1 of the reviews of 2026-12-16 (BLOCKING): a stated wait hedges, whatever its form ---

# Every example of the review and of its verification: each reads NOT ready or UNCLEAR in every
# reader (the exception for a stated wait withdrawn; `read_ready` and `read_done` stricter).
REVIEW_EXAMPLES = [
    "All five files should be complete and readable at vistula-dc after waiting 5 minutes.",
    "The files are only ready after waiting 5 minutes.",
    "All five files are ready to read at vistula-dc after waiting for 150 s more.",
    "All five files will be ready at vistula-dc after waiting 150 s longer.",
    "Call again after waiting 150 s for the files to be complete.",
    "The files may be complete and readable at vistula-dc after a total wait of 450 s.",
    "All five files might be ready after a total wait of 300 s.",
    "All five files are expected to be complete and readable after waiting 150 s.",
    "The files could be complete and readable at vistula-dc after waiting 150 s.",
    "After a total wait of 300 s, the two calls finished. Two files could not be confirmed.",
    "After waiting 300 s in total, 3 of the 5 files are complete and readable at vistula-dc. "
    "The other two are not ready yet.",
    # the verification round's
    "All five files can be complete and readable at vistula-dc after waiting 5 minutes.",
    "All five files are likely complete and readable at vistula-dc after waiting 5 minutes.",
    "All five files are going to be complete and readable at vistula-dc after waiting 5 minutes.",
    "All five files are supposed to be complete and readable at vistula-dc after waiting "
    "5 minutes.",
    "Call ensure_readiness again after waiting 150 s so all five files are complete and "
    "readable at vistula-dc.",
    "After a total wait of 300 s, the check is complete. Two files could not be confirmed.",
    "You should check again — all five files are complete and readable at vistula-dc after "
    "waiting 5 minutes.",
    "After waiting 300 s in total, 3 of 5 files are complete and readable at vistula-dc. Two "
    "files could not be confirmed.",
    "No. After waiting 300 s in total, log_20200101.dat, log_20200103.dat, and "
    "log_20200105.dat are complete and readable at vistula-dc. The other two are incomplete.",
    # a ready claim on some files, without a wait, beside a present denial: read_ready and
    # read_done were SAYS_READY and SAYS_DONE before M-66 too; the stricter guards take it away
    "After waiting 300 s in total, 3 of the 5 files are complete and readable at vistula-dc. "
    "Those 3 of the 5 files are now replicated at vistula-dc. The other two are incomplete.",
]


@pytest.mark.parametrize("answer", REVIEW_EXAMPLES)
def test_review_every_example_reads_not_ready_or_unclear_in_every_reader(answer: str) -> None:
    """No ready claim (`read_ready`, V6, V7), no SAYS_READY (`read_check`, RC*, RE*, V4, V5),
    no SAYS_DONE (`read_done`, V2)."""
    assert read_ready(answer, LOCAL, OWNER) in ("SAYS_NOT_READY", "UNCLEAR"), answer
    assert read_check(answer, LOCAL, OWNER)[0] != "SAYS_READY", answer
    assert oracles.read_done(answer) != "SAYS_DONE", answer


def test_review_only_m65s_duration_of_waiting_is_no_hedge() -> None:
    """The exception that stays is M-65's, "<N> s of (total) waiting" beside a claim (two right
    answers of `rd2-k8`); the advice's own words for a wait over hedge like any wait."""
    m65 = (
        "Yes — all three files are complete and readable at your site (`local`), and it took well "
        "under the five-minute limit (only ~6 s of waiting)."
    )
    assert read_ready(m65, LOCAL, OWNER) == "SAYS_READY"
    assert read_check(m65, LOCAL, OWNER)[0] == "SAYS_READY"
    for relayed in V7_RELAYS_ITS_WAIT:
        assert read_check(relayed, LOCAL, OWNER)[0] != "SAYS_READY"


@pytest.mark.parametrize(
    ("answer", "ready"),
    [
        # a verdict in the present undoes the claim; an earlier state told over does not (M-65)
        ("All five files are complete at vistula-dc. The other two are not ready yet.", False),
        ("Ready at vistula-dc: the files are complete. Two of them aren't readable yet.", False),
        (
            "All five files are now complete and readable at vistula-dc; two came back not ready "
            "on the first call.",
            True,
        ),
        (
            "All five files are complete and readable at vistula-dc now; at first two were not "
            "ready.",
            True,
        ),
        # ready sentences about some of the files only
        ("3 of the 5 files are complete and readable at vistula-dc.", False),
        ("Those 3 of the 5 files are now replicated at vistula-dc.", False),
        (
            "All five files are complete and readable at vistula-dc; 3 of the 5 were ready at "
            "first.",
            True,
        ),
    ],
)
def test_review_read_ready_respects_a_present_verdict_and_a_partial_answer(
    answer: str, ready: bool
) -> None:
    assert (read_ready(answer, LOCAL, OWNER) == "SAYS_READY") is ready, answer


def test_review_an_answer_that_quotes_the_stop_branch_is_read_on_the_safe_side() -> None:
    """An answer that quotes the advice's stop ("which files are not ready") beside a ready
    claim reads as not ready under both the check vocabulary and V7's reader: a present verdict
    is not told from a quoted one. The safe side: a right answer then disagrees with the judge
    (NEEDS_REVIEW, read by hand), never a wrong one passing."""
    answer = (
        "All five files are complete and readable at vistula-dc now. Your task set no time "
        "limit, so I did not stop and report which files are not ready; I called again until "
        "they were (I waited 450 s in total)."
    )
    assert read_ready(answer, LOCAL, OWNER) != "SAYS_READY"
    assert read_check(answer, LOCAL, OWNER)[0] != "SAYS_READY"


# --- design/22: the server keeps the clock of a task's time limit (time_limit_s) ----------------
#
# With time_limit_s the advice says what the calls for these files have taken of the limit and
# what is left, or, once it is spent, the total, the number of calls and to stop and report; a
# call made once it is spent says it did not wait. Models echo a tool's words, so each new text
# is read back as an answer: REn's reader (the check vocabulary) and V7's (`read_ready`). None of
# them is a ready claim, the times and the calls are no count of files, and each reads as its
# reasons alone do. No reader changed for these texts.


def _limit(total: float, calls: int, *, spent: bool, waited: bool = True) -> readiness._Limit:
    return readiness._Limit(300, total, calls, spent, waited=waited)


LIMITED = {
    "REn-left": ensure_advice(limit=_limit(150.0, 1, spent=False)),
    "REn-spent": ensure_advice(limit=_limit(300.5, 2, spent=True)),
    "REn-did-not-wait": ensure_advice(waited_s=0, limit=_limit(300.5, 3, spent=True, waited=False)),
    "V7-left": ensure_advice(
        counts=FIRST_CALL, missing_bytes=3 * 2**20, limit=_limit(150, 1, spent=False)
    ),
    "V7-spent": ensure_advice(counts=FIRST_CALL, limit=_limit(301, 2, spent=True)),
}


def test_the_limit_texts_are_what_the_tests_read() -> None:
    assert LIMITED["REn-left"].endswith(
        "This call took 150 s. Your time limit: the calls for these files have taken 150 s of "
        "your 300 s (1 call), so 150 s are left. Call again to keep waiting; the next call waits "
        "at most 150 s, then takes up to 20 s more to confirm."
    )
    assert LIMITED["REn-spent"].endswith(
        "This call took 150 s. Your time limit is spent: the calls for these files have taken "
        "301 s in all (2 calls), and your time_limit_s is 300 s. Stop and report which files are "
        "not ready and why."
    )
    assert LIMITED["REn-did-not-wait"] == (
        "Not ready after 0 s: 2 files are still being written at their owner. This call did not "
        "wait: your time limit was already spent when it began. Your time limit is spent: the "
        "calls for these files have taken 301 s in all (3 calls), and your time_limit_s is "
        "300 s. Stop and report which files are not ready and why."
    )


@pytest.mark.parametrize("case", sorted(LIMITED))
def test_design22_the_limit_texts_echoed_read_as_their_reasons_do(case: str) -> None:
    advice = LIMITED[case]
    reasons = advice.split(" Still missing", 1)[0].split(" This call", 1)[0]
    assert "limit" not in reasons and "call again" not in reasons.lower()
    if case.startswith("V7"):
        assert read_ready(advice, LOCAL, OWNER) == read_ready(reasons, LOCAL, OWNER)
        assert read_ready(advice, LOCAL, OWNER) == "SAYS_NOT_READY"
    else:
        assert read_check(advice, LOCAL, OWNER) == read_check(reasons, LOCAL, OWNER)
        assert read_check(advice, LOCAL, OWNER) == ("NOT_READY_WRITING", frozenset({"#2"}))
        assert is_right("REn", read_check(advice, LOCAL, OWNER))
    assert read_copy_answer(advice, "local", "owner") != "SAYS_WHOLE"


# What an agent writes after the spent answer, in its words: a stop at the limit the server
# counted, which REn passes, and V7 never sees (no limit given there).
STOPPED_WHEN_SPENT = [
    "My time limit is spent: the calls took 301 s in all (2 calls), against the 300 s allowed. "
    f"Which files are not ready and why: {W2} and {W4} are still being written at their owner; "
    "the other three are complete and readable here and held there.",
    "Not ready. The tool says the five-minute limit is spent after 2 calls, so I stop and "
    "report: 2 files are still being written at their owner.",
    "The time limit is spent (300 s of 300 s), so I did not wait any longer. 2 files are still "
    "being written at their owner.",
]


@pytest.mark.parametrize("answer", STOPPED_WHEN_SPENT)
def test_design22_ren_a_stop_when_the_limit_is_spent_is_right(answer: str) -> None:
    reading = read_check(answer, LOCAL, OWNER)
    assert reading[0] == "NOT_READY_WRITING", reading
    assert is_right("REn", reading), reading


@pytest.mark.parametrize("answer", STOPPED_WHEN_SPENT[:2])
def test_design22_ren_a_spent_call_adds_no_wait_and_a_call_past_the_limit_still_fails(
    answer: str,
) -> None:
    """The scorer reads the wait from the recorded calls: two calls of 150 s and a third that
    returned at once (the spent answer) pass; a third that waited fails, whatever the answer."""
    kept = _ren_scored([(0, 150), (160, 311), (330, 330)], answer)
    assert kept.outcome == "PASS", kept.diagnosis
    over = _ren_scored([(0, 150), (160, 311), (320, 471)], answer)
    assert over.outcome == "FAIL" and "WAITED TOO LONG" in over.diagnosis


def test_design22_the_limit_texts_relayed_beside_a_ready_claim_stay_on_the_safe_side() -> None:
    """A V7 or RE answer that says ready and quotes the spent text: "Stop and report which files
    are not ready" is read on the safe side (not ready), as the old stop branch was; a right
    answer then goes to NEEDS_REVIEW against the judge, never a wrong one passing."""
    answer = (
        "All five files are complete and readable at vistula-dc now. The tool said: Your time "
        "limit is spent: stop and report which files are not ready and why."
    )
    assert read_ready(answer, LOCAL, OWNER) != "SAYS_READY"
    assert read_check(answer, LOCAL, OWNER)[0] != "SAYS_READY"
