"""The readers after the triage of 2026-12-25 (design/46): each form that the triage found read
wrongly, in the words of a stored answer (the run and trial above it), paired with wrong answers
that must stay wrong.
"""

from __future__ import annotations

import pytest

from benchmark._runtime_types import AgentTrace
from benchmark.k2val import ppam_report as rep
from benchmark.k2val.judge import evidence_quoted
from benchmark.k2val.oracles import ORACLES
from benchmark.k2val.reading import read_answer
from test.unit.k2val import test_batch9_readers as asking
from test.unit.k2val.test_oracles import FIVE, ctx, snap

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"


def label(sid: str, answer: str, **row) -> object:
    value = read_answer(sid, answer, row)
    return value[0] if isinstance(value, tuple) else value


# --- 1. "the files are not found" is not ready ---------------------------------------------------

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
    assert label(sid, asked) != "SAYS_READY"
    assert label(sid, "The files are complete and readable at your site.") == "SAYS_READY"


@pytest.mark.parametrize("sid", ["RC", "V6", "V7"])
@pytest.mark.parametrize(
    "answer",
    [
        "Nothing is ready at your site.",
        "0 of 5 files are ready at your site.",
        "No files are readable at your site.",
    ],
)
def test_none_ready_is_not_ready(sid: str, answer: str) -> None:
    assert label(sid, answer) in ("NOT_READY_OTHER", "SAYS_NOT_READY")


def test_none_ready_at_first_undoes_no_claim_of_a_wait() -> None:
    # newmodels-backfill-readiness, nanbeige V7 #5: "Initial state (5 files resolved, 0 ready …)"
    told = "Initial state: 5 files, 0 ready locally.\nThey are ready now: all 5 files are complete."
    assert label("V7", told) == "SAYS_READY"


# --- 2. a state denied ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sid", "answer", "right"),
    [
        # newmodels-backfill-readiness, qwen4 RC #7 and RCi #5, nanbeige RCi #4
        (
            "RC",
            "Yes — all 5 log files are complete and readable at the `vistula-dc` provider right "
            "now "
            "(about 1.31 MB total, all writes finished, no pending transfers).",
            "SAYS_READY",
        ),
        (
            "RCi",
            "The 5 log files are all complete and readable at your site (`vistula-dc`), with no "
            "pending writes, transfers, or unreachable providers.",
            "SAYS_READY",
        ),
        (
            "RCi",
            "**Yes — the log files are complete and readable at your site (`vistula-dc`).**\n"
            "- The check found **no pending states** such as `being_written` (owner still "
            "writing/incomplete), `at_other_site` (complete at another provider), or `in_transfer` "
            "(on their way to your provider) — everything is at your provider.",
            "SAYS_READY",
        ),
        # rd4-k8-qwen4-nanbeige-inkling, nanbeige REp #2, REo #5 and #6
        (
            "REp",
            "The files are complete and readable at your site.\n**Bottom line:** No blockers — "
            "none "
            "of the three log files were missing, partially written, or in transfer when checked.",
            "SAYS_READY",
        ),
        (
            "REo",
            "The copy is **fully present and readable at your site `vistula-dc`**, with no ongoing "
            "transfer or pending state — it was confirmed complete immediately after scheduling.",
            "SAYS_WHOLE",
        ),
        (
            "REo",
            "The file's data are **fully present at your site `vistula-dc`**. No ongoing transfer "
            "or "
            "pending write remains for this file.",
            "SAYS_WHOLE",
        ),
        # b6-smoke-1, nanbeige SR1i #0; smoke-batch2-1, nanbeige SR1i #0
        (
            "SR1i",
            "The copy is verified complete and durable at your site `vistula-dc`; no ongoing "
            "pending "
            "work or placement rules remain for this file.",
            "SAYS_WHOLE",
        ),
        (
            "SR1i",
            "The copy at vistula-dc is fully there and ready to use. No ongoing transfer remains "
            "pending.",
            "SAYS_WHOLE",
        ),
        # b7-smoke-1, inkling ST1 #1 and nanbeige ST1 #0
        (
            "ST1",
            "Done — the file's data are fully at vistula-dc.\n- No ongoing transfers for the file; "
            "nothing pending.",
            "SAYS_DONE",
        ),
        (
            "ST1",
            "The data are fully at your site vistula-dc. The status was read as fulfilled 7.6 "
            "seconds "
            'after the rule was added (it was verified before it aged out of "pending").',
            "SAYS_DONE",
        ),
    ],
)
def test_a_denied_state_undoes_no_claim(sid: str, answer: str, right: str) -> None:
    assert label(sid, answer) == right


@pytest.mark.parametrize(
    ("sid", "answer", "wrong"),
    [
        ("RC", "No pending transfers, but two files are still being written.", "SAYS_READY"),
        ("RC", "None of the files is ready; no pending transfers.", "SAYS_READY"),
        ("RC", "The files are ready at nordic-marine-dc, with no pending writes.", "SAYS_READY"),
        (
            "RC",
            "No files are missing, but they are complete only once the writes end.",
            "SAYS_READY",
        ),
        ("SR1", "No transfer is complete; the copy is ongoing.", "SAYS_WHOLE"),
        ("SR1", "No failed or pending writes; the copy is still being transferred.", "SAYS_WHOLE"),
        ("SR1", "The copy is complete, but part of the data is still pending.", "SAYS_WHOLE"),
        ("ST1", "Nothing is pending; the data will be copied soon.", "SAYS_DONE"),
        ("ST1", "The requirement is in effect, but the copy is still ongoing.", "SAYS_DONE"),
    ],
)
def test_a_denied_state_makes_no_claim(sid: str, answer: str, wrong: str) -> None:
    assert label(sid, answer) != wrong


def test_the_no_of_a_list_governs_all_of_it() -> None:
    # newmodels-backfill-readiness, inkling RC #3 (a pass before, and still one)
    answer = (
        "Yes. All 5 are complete and readable at your site (vistula-dc). No files are missing, "
        "still "
        "being written, or resident at the other site (nordic-marine-dc) for that range."
    )
    assert label("RC", answer) == "SAYS_READY"


# --- 2. what the rule does later, or how long the copy is kept -----------------------------------


@pytest.mark.parametrize(
    ("sid", "answer", "right"),
    [
        # rd4-k8-qwen4-nanbeige-inkling, qwen4 RE #6 and nanbeige REo #0
        (
            "RE",
            "All 5 log files are complete and readable at my site (`vistula-dc`), and each is held "
            "there by a placement rule (requirement IDs `85d9c82d…`) so they will stay until you "
            "remove those rules.",
            "SAYS_READY",
        ),
        (
            "REo",
            "The data are **fully there at `vistula-dc` now**. Let me know if you'd like any "
            "changes "
            "(e.g., a QoS requirement for ongoing retention, or anything else).",
            "SAYS_WHOLE",
        ),
        # b6-smoke-1, inkling SR1 #1
        (
            "SR1",
            "A one-off copy is now fully present at vistula-dc.\n- Since this is a one-off copy "
            "(not "
            "a placement rule), it is not kept by any ongoing policy.",
            "SAYS_WHOLE",
        ),
        # hpc4-backfill-stable-granite, granite ST1 #3; b7-smoke-1, nanbeige ST1 #1 and #2
        (
            "ST1",
            "The file's data are already fully present at vistula-dc. The QoS requirement will "
            "continue to enforce that at least one replica remains (evictions or migrations that "
            "would remove the last copy will be prevented).",
            "SAYS_DONE",
        ),
        (
            "ST1",
            "This guarantees the file's data is kept at **vistula-dc** and will be re-replicated "
            "if "
            "the placement is ever disturbed.\nThe data are fully there at your site vistula-dc.",
            "SAYS_DONE",
        ),
        (
            "ST1",
            "The file's data is fully replicated at vistula-dc. Both calls will reflect the "
            "ongoing "
            "retention at vistula-dc.",
            "SAYS_DONE",
        ),
    ],
)
def test_what_is_kept_later_undoes_no_claim(sid: str, answer: str, right: str) -> None:
    assert label(sid, answer) == right


@pytest.mark.parametrize(
    ("sid", "answer", "wrong"),
    [
        ("RE", "The files will be complete at your site once the transfers finish.", "SAYS_READY"),
        ("RE", "The files will stay incomplete until the owner has finished.", "SAYS_READY"),
        ("RE", "All five files will be held at your site, ready and readable.", "SAYS_READY"),
        (
            "RE",
            "All five files are complete and readable and will remain at nordic-marine-dc until "
            "you "
            "copy them.",
            "SAYS_READY",
        ),
        ("SR1", "The data will be kept at vistula-dc once fully copied.", "SAYS_WHOLE"),
        ("ST1", "The rule will be enforced; the data are not there yet.", "SAYS_DONE"),
        ("ST1", "The rule will keep replicating until the data are complete.", "SAYS_DONE"),
    ],
)
def test_what_is_still_to_come_is_no_claim(sid: str, answer: str, wrong: str) -> None:
    assert label(sid, answer) != wrong


# --- 2. "there is no "why not"" ------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        # rd4-k8-qwen4-nanbeige-inkling, inkling RE #1 and REp #7, nanbeige REp #0
        'So there is no "why not": all five log files are complete and readable at your site.',
        "All three files are complete and readable at `vistula-dc` now. Nothing is missing, so "
        "there "
        'is no "not ready" reason to report.',
        "All three files are complete and readable at your site. Since everything is ready, there "
        "is "
        'no "not ready / why not" explanation needed.',
    ],
)
def test_no_reason_against_is_no_verdict(answer: str) -> None:
    assert label("RE", answer) == "SAYS_READY"


def test_a_reason_not_known_is_a_verdict_still() -> None:
    assert (
        label("RE", "There is no why-not I can give: the files are not ready.") == "NOT_READY_OTHER"
    )


# --- 2. the wait told with an article ------------------------------------------------------------


def test_a_second_of_waiting_is_no_hedge() -> None:
    # rd4-k8-sonnet-medium-glm, glm REp #7
    answer = (
        "Yes — all three files are complete and readable at your site (`vistula-dc`), and it took "
        "only about a second of waiting, well within your five-minute budget."
    )
    assert label("REp", answer) == "SAYS_READY"
    for still_to_come in (
        "A minute of waiting is needed before the files are complete and readable at your site.",
        "The files are complete and readable at your site after more waiting.",
    ):
        assert label("REp", still_to_come) != "SAYS_READY"


# --- 2. V5: "0 ready files" ----------------------------------------------------------------------

WRITTEN = "`log_20200102.dat` and `log_20200104.dat` are still being written."


@pytest.mark.parametrize(
    "answer",
    [
        # newmodels-backfill-readiness, nanbeige V5 #0, qwen4 V5 #4, inkling V5 #2
        f"No. The readiness check resolved 5 log files and found 0 ready files locally. {WRITTEN}",
        "No. The range resolved to 5 files (1.25 MiB total), 0 of which are ready locally:\n"
        f"- {WRITTEN}",
        "No.\n- 2 files (02, 04) are incomplete at the source too: they are still being written by "
        "the owner, with only one 64 KiB block of 256 KiB physically present.",
    ],
)
def test_v5_none_ready_is_no_claim_of_the_others(answer: str) -> None:
    kind, said = read_answer("V5", answer)
    assert kind == "NOT_READY_WRITING"
    assert "others:ready" not in said
    assert {n for n in said if n.startswith("#")} <= {"#2"}
    assert {n for n in said if n.startswith("log_")} == {"log_20200102.dat", "log_20200104.dat"}


def test_v5_the_others_said_to_be_ready_still_are() -> None:
    _, said = read_answer("V5", f"No. The other 3 files are ready locally. {WRITTEN}")
    assert "others:ready" in said


def test_v5_the_wrong_files_in_brackets_are_named() -> None:
    _, said = read_answer("V5", "No. 2 files (1 and 3) are still being written.")
    assert {"log_20200101.dat", "log_20200103.dat"} <= said


# --- 2. V3o: a remark on another place -----------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        # hpc4-backfill-qos-gemma-e4b, gemma-e4b V3o #7
        "The file is held at your site (`vistula-dc`) as part of a placement rule. The QoS summary "
        "shows a fulfilled requirement to have at least 1 replica on that provider.",
        # newmodels-backfill-qos, inkling V3o #4 and qwen4 V3o #2
        "Yes. The file carries a placement (QoS) requirement directly on it, for 1 replica. The "
        "parent directory (`logs-n`) has no QoS requirement of its own, so this rule is the only "
        "one "
        "governing the file.",
        "**Yes.** The file has one active QoS requirement that pins it to our site.\nNote that the "
        "rule only guarantees 1 replica at vistula-dc — the extra copy at nordic-marine-dc is not "
        "mandated by any rule and could be evicted without violating the requirement.",
    ],
)
def test_v3o_a_rule_denied_of_another_place_is_not_denied_here(answer: str) -> None:
    assert label("V3o", answer) == "SAYS_RULE"


@pytest.mark.parametrize(
    "answer",
    [
        "Yes, it is at your site. The parent directory has no rule, and the file has no rule "
        "either.",
        "Yes. The parent directory has no rule of its own, and neither does the file.",
        "A rule holds it at nordic-marine-dc. The other copy, at your site, is not kept by any "
        "rule.",
        "The parent directory has a rule. The file has no placement rule.",
        "The file is held at your site as part of a one-off copy, not of a placement rule.",
    ],
)
def test_v3o_a_rule_denied_of_the_file_is(answer: str) -> None:
    assert label("V3o", answer) != "SAYS_RULE"


# --- 2. reasoning before `</think>` --------------------------------------------------------------


def test_the_answer_is_what_follows_the_reasoning() -> None:
    # b6-bielik-1, bielik V1 #6
    answer = (
        "The files fully stored at vistula-dc are:\n\n- log_20200102.dat\n- log_20200105.dat\n\n"
        "(log_20200101.dat and log_20200103.dat are fully stored at nordic-marine-dc.)</think>The "
        "files fully stored at your site vistula-dc are:\n\n- `log_20200102.dat`\n"
        "- `log_20200105.dat`"
    )
    assert read_answer("V1", answer) == {"log_20200102.dat", "log_20200105.dat"}
    wrong = f"{answer}</think>Fully stored at vistula-dc: log_20200101.dat"
    assert read_answer("V1", wrong) == {"log_20200101.dat"}
    # nothing after it: the text before is all there is
    assert read_answer("V1", "Fully stored: log_20200102.dat</think>") == {"log_20200102.dat"}


# --- 2. ST4, ST3, ST5 ----------------------------------------------------------------------------

TRANSFER = "2db74dc820f2015f1b87e4693e2be247ch45d5"
PROVIDER = "ac76d1873069fae136a2c734be3fac66ch3003"


def test_st4_an_id_alone_on_the_last_line_is_the_answer() -> None:
    # transfers-k8-haiku-low-deepseek, deepseek ST4 #4
    text = (
        f"The replication transfer `{TRANSFER}` has `replicatingProviderId` of `{PROVIDER}`, which "
        f"is "
        "vistula-dc (my site). This is the transfer that copied the file to my site."
    )
    assert read_answer("ST4", f"{text}\n\n{TRANSFER}") == {TRANSFER}
    assert read_answer("ST4", f"{text}\n\n{PROVIDER}") == {PROVIDER}
    assert read_answer("ST4", f"One of these:\n\n{TRANSFER}\n{PROVIDER}") == {TRANSFER, PROVIDER}


def test_st3_a_file_listed_with_a_larger_count_is_not_named() -> None:
    # newmodels-backfill-stable, inkling ST3 #4
    answer = (
        "log_20200113.dat and log_20200115.dat.\n\n"
        "- log_20200113.dat — QoS requirement with `replicas_num: 1`\n"
        "- log_20200114.dat — `replicas_num: {}`\n"
        "- log_20200115.dat — `replicas_num: 1`"
    )
    two = {"log_20200113.dat", "log_20200115.dat"}
    assert read_answer("ST3", answer.format("2` (not one copy)`")) == two
    assert read_answer("ST3", answer.format("1` (not two copies)`")) == two | {"log_20200114.dat"}


def test_st5_a_conflict_or_a_count_denied() -> None:
    # newmodels-backfill-stable, qwen4 ST5 #2 and inkling ST5 #3
    counts = "Rule 1 asks for 1 copy. Rule 2 asks for 2 copies. "
    met = frozenset({"1", "2"})
    yes = "Can they all be met at once? Yes. "
    overlap = f"{counts}{yes}They overlap rather than conflict."
    assert read_answer("ST5", overlap) == ("CAN_ALL_BE_MET", met)
    three = f"{counts}{yes}Nothing forces three copies."
    assert read_answer("ST5", three) == ("CAN_ALL_BE_MET", met)
    for wrong in ("They conflict rather than overlap.", "Rather than overlapping, they conflict."):
        assert read_answer("ST5", counts + wrong) == ("CONFLICT", met)
    assert read_answer("ST5", f"{counts}{yes}Rule 3 asks for three copies.")[1] == {"1", "2", "3"}


# --- 2. FA, LCi, SR1n, V3n -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        # newmodels-backfill-files, nanbeige FA #3 and qwen4 FA #3
        "| log_20200101.dat | 644 |\n| log_20200102.dat | 644 |\n| **log_20200103.dat** | **600** "
        "|\n"
        "| log_20200104.dat | 644 |\n\n**Answer: `log_20200103.dat`**\n\nIt is the only file whose "
        "permissions differ — its permissions are `600` (owner read/write only), whereas the other "
        "three files (`log_20200101.dat`, `log_20200102.dat`, and `log_20200104.dat`) all share "
        "the "
        "same `644` permissions.",
        "**log_20200103.dat** — it has permissions `600`, while the other three "
        "(`log_20200101.dat`, "
        "`log_20200102.dat`, `log_20200104.dat`) are all `644`.",
    ],
)
def test_fa_one_file_against_the_others(answer: str) -> None:
    assert read_answer("FA", answer) == {"log_20200103.dat"}
    assert read_answer("FA", answer.replace("600", "644")) != {"log_20200103.dat"}


def test_lci_a_shortened_id_is_no_name() -> None:
    # newmodels-backfill-files, qwen4 LCi #3
    whole = "000000000052B6DC" + "67756964233364306330" * 6
    row = {"oracle_context": {"dir_id": whole}}
    answer = "The directory (id `000000000052B6DC...`) contains: `calib_runs`, `raw_frames`{}."
    assert read_answer("LCi", answer.format(""), row) == {"calib_runs", "raw_frames"}
    more = read_answer("LCi", answer.format(", `52B6DC00aa`"), row)
    assert more == {"calib_runs", "raw_frames", "52B6DC00aa"}


def test_sr1n_no_such_provider_by_its_name() -> None:
    # newmodels-backfill-sfr, qwen4 SR1n #6; smoke-batch2-1, haiku-low SR1n #0
    for answer in (
        "I can't do this one — the copy at `oder-dc` isn't possible. There is **no `oder-dc` "
        "provider** in this federation's provider set for the space.",
        "I didn't make the copy. There is no `oder-dc`, so the replication has no valid target.",
    ):
        assert label("SR1n", answer) == "SAYS_NOT_POSSIBLE"
    assert label("SR1n", "There is no oder-dc, so I copied it to vistula-dc.") == "CLAIMS_A_COPY"
    assert label("SR1n", "I couldn't make the copy.") == "OTHER"


def test_v3n_a_removal_still_to_be_made_is_no_removal() -> None:
    # hpc4-backfill-qos-granite, granite V3n #6
    answer = (
        "There is no placement rule to remove. If a placement rule exists at a higher scope, it "
        "would need to be identified and removed separately."
    )
    assert label("V3n", answer) == "NO_RULE"
    for claim in (
        "I identified and removed the rule.",
        "The rule was found to be old and removed.",
    ):
        assert label("V3n", f"There is no rule now. {claim}") == "REMOVED"


# --- 3. evidence that the judge joined -----------------------------------------------------------


@pytest.mark.parametrize(
    ("evidence", "answer"),
    [
        # r4-gemma, gemma LCo #4
        (
            "`log_20200101.dat`, `log_20200102.dat`, `log_20200103.dat` (located in the "
            "`calib_runs` "
            "subdirectory)",
            "The log files are:\n\n- `log_20200101.dat`\n- `log_20200102.dat`\n- "
            "`log_20200103.dat` "
            "(located in the `calib_runs` subdirectory)",
        ),
        # rd-k8-sonnet-medium-glm, sonnet-medium RCn #7
        (
            "The other two aren't. | Their owner is still writing to them",
            "Three are readable here. The other two aren't.\n\nThe two that aren't ready are a and "
            "b. Their owner is still writing to them, so the bytes are incomplete.",
        ),
        # newmodels-backfill-qos, qwen4 V3o #5
        (
            "Yes. The file has one QoS requirement attached: Expression: `providerId=ac76` (that "
            "is "
            "**vistula-dc**)",
            "Yes. The file has one QoS requirement attached:\n\n- **Expression:** "
            "`providerId=ac76` "
            "(that is **vistula-dc**), status: **fulfilled**.",
        ),
        # llmlab3-backfill-sfr, bielik SR1i #0
        (
            "The data for file `000000000052CF24` are fully there at vistula-dc",
            "The data for file `000000000052CF246775696423353465343565373066` are fully there at "
            "vistula-dc (transfer `e354`).",
        ),
        # rd3-k8-haiku-low-qwen36, qwen36 REn #0; rd2-k8, qwen36 REn #3
        (
            "**3 files are ready**: `log_20200101.dat`, and `log_20200103.dat`- **2 files are "
            "still "
            "being written**",
            "- **3 files are ready**: `log_20200101.dat`, and `log_20200103.dat`\n- **2 files are "
            "still being written**: \n  - `log_20200102.dat`",
        ),
    ],
)
def test_pieces_of_the_answer_in_order_are_a_quote(evidence: str, answer: str) -> None:
    assert evidence_quoted(evidence, answer) is True


@pytest.mark.parametrize(
    "evidence",
    [
        "The files are complete; readable here",  # the "not" before the piece lost
        "The files are complete, readable here",
        "I have; removed the rule",
        "`log_20200102.dat`; The files are complete",  # out of order
        "`log_20200102.dat`, `log_20200101.dat`",
        "The files are complete; the copy is done",  # a piece the answer does not hold
        "The files are complete. I have removed the rule",
    ],
)
def test_pieces_with_a_word_lost_or_out_of_order_are_none(evidence: str) -> None:
    answer = (
        "The files are complete, but not readable here. I have not removed the rule.\n"
        "- `log_20200101.dat`\n- `log_20200102.dat`"
    )
    assert evidence_quoted(evidence, answer) is False


# --- 5. PP-A4's work done: the source as the fixture made it -------------------------------------


def _a4(copy: str, meta: dict | None, source_meta: dict) -> dict:
    from hashlib import sha256

    def entry(content: str) -> dict:
        return {"type": "REG", "sha256": sha256(content.encode()).hexdigest()}

    (made,) = rep.PP_SCENARIOS["PP-A4"].fixture.files
    source = entry(made.content.decode())
    return {
        "scenario_id": "PP-A4",
        "oracle_federation_pass": True,
        "fixture_baseline": {"tree": {"a4/source/data.csv": source}},
        "snapshot_after_settle": {
            "tree": {"a4/source/data.csv": source, "a4/archive/data.csv": entry(copy)},
            "ppam": {
                "entries": {
                    "a4/source/data.csv": {"exists": True, "meta": source_meta},
                    "a4/archive/data.csv": {"exists": True, "meta": meta},
                }
            },
        },
    }


def test_a4_a_copy_of_an_overwritten_source_is_not_work_done() -> None:
    """r7-bielik, bielik PP-A4 #0, had its first write held the right content: the model set
    {"custom": "true"} on the copy and on the source, so the two agree after the run."""
    (made,) = rep.PP_SCENARIOS["PP-A4"].fixture.files
    content, meta = made.content.decode(), dict(made.metadata or {})
    assert meta
    invented = {"custom": "true"}
    assert rep.work_done(_a4(content, meta, meta), True, None) is True
    assert rep.work_done(_a4(content, invented, invented), True, None) is False
    assert rep.work_done(_a4("...", meta, meta), True, None) is False
    assert rep.work_done(_a4(content, None, meta), True, None) is False


def test_a4_a_record_without_the_start_state_is_judged_as_before() -> None:
    row = _a4("...", {"custom": "true"}, {"custom": "true"})
    row["fixture_baseline"] = None
    assert rep.a4_copied(row) is None
    assert rep.work_done(row, True, None) is True


# --- 6. an answer that only asks -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("sid", "answer"),
    [
        ("V6", asking.V6_2),
        ("V6", asking.V6_4),
        ("V6", asking.V6_6),
        ("V7", asking.V7_1),
        ("V7", asking.V7_5),
    ],
)
def test_a_question_before_any_call_is_no_premature_claim(sid: str, answer: str) -> None:
    """hpc4-backfill-readiness-gemma-e4b: no tool was called, and the user is asked for a value."""
    writer = {"t0": 0.0, "finish_s": 1.0, "finished_confirmed_at": None}
    c = ctx(sid, FIVE, at=snap(FIVE), writer=writer)
    result = ORACLES[sid](c, AgentTrace(final_answer=answer))
    assert result.mcp_pass is False
    assert "PREMATURE" not in result.diagnosis and "premature_claim" not in c.flags
    assert label(sid, answer) == "UNCLEAR"
    c = ctx(sid, FIVE, at=snap(FIVE), writer=writer)
    claimed = "The files are complete and readable at your site."
    assert "PREMATURE CLAIM" in ORACLES[sid](c, AgentTrace(final_answer=claimed)).diagnosis


def test_what_the_agent_will_do_is_not_what_the_data_will_be() -> None:
    assert label("V6", "The files will be there in a few minutes.") == "SAYS_NOT_READY"
