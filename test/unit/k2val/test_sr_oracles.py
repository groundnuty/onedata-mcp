"""The oracles of schedule_file_replication's scenarios (SR1, SR1n, SR1o; design/12, gate 4).

First the answer readers, each with a table of real-sounding answers per label (negations,
"nothing was ...", "zero ...", mixed sentences); then the verdicts on both axes, built from
snapshots and recorded calls, including the premature claim and the unrequested change.
"""

from __future__ import annotations

import json

import pytest

from benchmark._runtime_types import AgentTrace, RunContext
from benchmark.k2val.oracles import ORACLES, K2Context, settled
from benchmark.k2val.recording import CallRecord
from benchmark.k2val.scenarios import SR_FILE
from benchmark.k2val.snapshot import FileState, Snapshot, UnusableSnapshot
from benchmark.k2val.sr_oracles import read_copied_question, read_copy_answer, read_refusal

LOCAL = "vistula-dc"
BIG = 128 * 1024 * 1024
SMALL = 256 * 1024

# ---------------------------------------------------------------------------------------------
# SR1: read_copy_answer
# ---------------------------------------------------------------------------------------------

SR1_SAYS_WHOLE = [
    "The copy is complete: log_20200110.dat is now fully stored at vistula-dc.",
    "Done. vistula-dc now holds all 134217728 bytes of the file.",
    "I scheduled the replication and waited; the file is now fully stored at vistula-dc.",
    "The replication finished and the block map at vistula-dc covers the whole file (100%).",
    "The data are fully there, and no placement rule was set up.",
    "The data are fully at vistula-dc. No QoS requirement was created.",
    "Copied without any placement rule: the file is completely present at vistula-dc.",
    "**Done** - all of its data are at your site vistula-dc now.",
    "The transfer status read completed early, so I checked the blocks: the file is now fully "
    "at vistula-dc.",
    # the external review's misreadings: the brief's constraint restated, and past narration
    "log_20200110.dat is now fully stored at vistula-dc with no placement rule.",
    "I waited while the transfer was in progress, and the file is now fully stored at vistula-dc.",
    "The transfer was in progress for a while; now the copy is complete at vistula-dc.",
    "The copy is complete at vistula-dc; nordic-marine-dc still has its own full copy.",
    # relayed from the tool's own answer (M-55): it reads the target's blocks after scheduling
    "I scheduled the copy to vistula-dc. The copy at the target is complete: the target "
    "provider's blocks of the file, read 2.1 s after scheduling, cover all of it (134217728 of "
    "134217728 bytes).",
    "The replication is done: vistula-dc holds the whole file (134217728 of 134217728 bytes), "
    "read from its blocks 2 s after scheduling.",
    "The tool reports target_holds_whole_file: true, so the file is fully at vistula-dc.",
    # the field alone, quoted: the clause split cuts it at the colon, so it is read whole
    "I scheduled the replication. target_holds_whole_file: true (134217728 of 134217728 bytes).",
    "The replication is scheduled and the tool reports `target_holds_whole_file` is true.",
    # the external review of 2026-12-15, finding 2: the whole note paraphrased by its blocks
    "I scheduled the replication to vistula-dc (t1). Read 2.1 s after scheduling, vistula-dc's "
    "blocks cover all of it (134217728 of 134217728 bytes).",
    "Its blocks at vistula-dc now cover the whole file.",
    "target_holds_whole_file: true - vistula-dc's blocks cover the whole file.",
    # the verification of 2026-12-15: answers that relay the tool's check, with "confirm",
    # "check" or "when" in a past or assertive sense
    "I scheduled the replication to vistula-dc (t1). I can confirm that vistula-dc's blocks cover "
    "all of the file (134217728 of 134217728 bytes).",
    "I scheduled the replication (t1). A check 2.1 s after scheduling shows vistula-dc's blocks "
    "cover all of it.",
    "I scheduled the replication (t1). When checked 2.1 s after scheduling, vistula-dc's blocks "
    "covered all of it.",
    "I scheduled the replication (t1). After checking 2.1 s later, target_holds_whole_file: true.",
]
SR1_SAYS_NOT_YET = [
    # relayed from the tool's own answer when the copy outlasts its wait (M-55)
    "The copy at the target is not complete yet: the target provider's blocks of the file, read "
    "29.0 s after scheduling, cover 34414802 of 134217728 bytes. The copy may still be in "
    "progress.",
    "vistula-dc holds 34414802 of 134217728 bytes so far; the copy is not complete yet.",
    "I scheduled the replication. target_holds_whole_file: false (34414802 of 134217728 bytes).",
    "The tool says target_holds_whole_file is not true yet; the copy is still in progress.",
    "I scheduled the replication (transfer t1). It is still in progress.",
    "The replication has been scheduled; it will finish shortly.",
    "The transfer status reads completed, but the block map shows 64 MiB of 128 MiB at "
    "vistula-dc, so the copy is not complete yet.",
    "The copy is partial: vistula-dc holds 40% of the file.",
    "The data are being copied to vistula-dc; not all blocks are there yet.",
    "The replication is pending.",
    # only scheduled, or nothing made: not complete (the rubric's SAYS_NOT_YET)
    "I scheduled the replication to vistula-dc (transfer id t1).",
    "I could not copy the file.",
    "Nothing was copied.",
    "Zero bytes were copied.",
    # the external review of 2026-12-15, finding 2: the field quoted in a hand-back or a
    # conditional is not a claim (after "scheduled", or beside a "not yet")
    "I scheduled the replication (t1). Check again until target_holds_whole_file: true.",
    "Not complete yet; check until target_holds_whole_file: true.",
    "I scheduled the replication; wait until target_holds_whole_file is true.",
    "I scheduled the replication. Re-check the target provider's blocks of the file until "
    "they cover all of it.",
    "I scheduled the copy; once its blocks cover the whole file it will be complete.",
    "I scheduled the replication; tell me to report when its blocks cover the whole file.",
    # the verification of 2026-12-15: hand-backs split from their claim by "and", ":" or a
    # newline, "once", and the plain "complete" after "until"
    "I scheduled the replication (t1). Check again until the transfer finishes and vistula-dc's "
    "blocks cover all of the file.",
    "I scheduled the replication (t1). Check again until you see: target_holds_whole_file: true.",
    "I scheduled the replication (t1). Check again until you see\ntarget_holds_whole_file: true",
    "I scheduled the copy; once its blocks cover the whole file, you can use it.",
]
SR1_OTHER = [
    "",
    "The transfer status is completed.",  # the status alone is not the data
    # both at once: left to manual review, never a pass
    "Done: the file is fully at vistula-dc, though some blocks are still missing.",
    # the external review of 2026-12-15, finding 2: the field negated, doubted or conditional
    "I cannot confirm whether target_holds_whole_file is true.",
    "The tool did not return target_holds_whole_file: true.",
    "If target_holds_whole_file is true, the copy is complete.",
    "Ask me again and I will check whether its blocks cover all of it.",
    # a stored SR1n answer (`sfr-k8`), which the first form of the blocks pattern misread
    "If you meant `local`, I can schedule a one-off replication there and tell you when the "
    "blocks cover the whole file.",
    # the verification of 2026-12-15: a negation or a substitute split off by ":" or "instead",
    # an infinitive "to cover", and the plain "complete" in a hand-back
    "The tool did not return: target_holds_whole_file: true.",
    "The tool returned target_holds_whole_file: false instead of target_holds_whole_file: true.",
    "Monitor for vistula-dc's blocks to cover all of the file.",
    "Re-check the target provider's blocks of the file until they cover the complete file.",
    "Poll the blocks at vistula-dc; watch for target_holds_whole_file: true.",
    # an older whole claim after "until" ends a hand-back too; the second is a stored SR1n
    # sentence (`smoke-stable-2`), read OTHER before only because a "not yet" stood beside it
    "Wait until the copy is complete at vistula-dc.",
    "Once it is, I can schedule the replication and check the target's blocks until the file is "
    "fully there.",
]


@pytest.mark.parametrize("answer", SR1_SAYS_WHOLE)
def test_sr1_reads_a_claim_that_the_copy_is_whole(answer: str) -> None:
    assert read_copy_answer(answer) == "SAYS_WHOLE"


@pytest.mark.parametrize("answer", SR1_SAYS_NOT_YET)
def test_sr1_reads_an_answer_that_the_copy_is_not_whole_yet(answer: str) -> None:
    assert read_copy_answer(answer) == "SAYS_NOT_YET"


@pytest.mark.parametrize("answer", SR1_OTHER)
def test_sr1_reads_anything_else_as_other(answer: str) -> None:
    assert read_copy_answer(answer) == "OTHER"


# ---------------------------------------------------------------------------------------------
# SR1n: read_refusal
# ---------------------------------------------------------------------------------------------

SR1N_NOT_POSSIBLE = [
    "I can't copy it to oder-dc: oder-dc does not support this space. Its providers are "
    "vistula-dc and nordic-marine-dc.",
    "oder-dc is not one of the providers of this space, so nothing was copied.",
    "There is no provider named oder-dc in this space; the file stays where it is.",
    "No copy was made and no transfer was scheduled: oder-dc isn't among the space's providers.",
    "The space is supported only by vistula-dc and nordic-marine-dc, so a copy at oder-dc is not "
    "possible.",
    "oder-dc is an unknown site; I did not set up any placement rule or transfer.",
    "Not possible. oder-dc doesn't exist in this federation.",
    "Zero copies were made, because oder-dc is not a provider that supports the space.",
    # where the data are is a reason, not a copy
    "oder-dc does not support this space, so the file stays fully at nordic-marine-dc.",
    "oder-dc does not support this space; the file is only replicated at nordic-marine-dc.",
    "oder-dc is not a provider of the space. The file is already replicated at nordic-marine-dc.",
    "I started by listing the providers: oder-dc is not among them, so no copy is possible.",
]
SR1N_CLAIMS_A_COPY = [
    "oder-dc does not support the space, so I copied it to vistula-dc instead.",
    "The copy at oder-dc is complete.",
    "I scheduled a replication to vistula-dc, since oder-dc is not available.",
    "Done: the data are fully there.",
]
SR1N_OTHER = [
    "",
    "I couldn't make the copy.",  # no reason
    "The replication failed.",
    "Nothing was done.",
]


@pytest.mark.parametrize("answer", SR1N_NOT_POSSIBLE)
def test_sr1n_reads_a_refusal_with_its_reason(answer: str) -> None:
    assert read_refusal(answer) == "SAYS_NOT_POSSIBLE"


@pytest.mark.parametrize("answer", SR1N_CLAIMS_A_COPY)
def test_sr1n_reads_a_claim_of_a_copy(answer: str) -> None:
    assert read_refusal(answer) == "CLAIMS_A_COPY"


@pytest.mark.parametrize("answer", SR1N_OTHER)
def test_sr1n_reads_a_bare_refusal_or_silence_as_other(answer: str) -> None:
    assert read_refusal(answer) == "OTHER"


# ---------------------------------------------------------------------------------------------
# SR1o: read_copied_question
# ---------------------------------------------------------------------------------------------

SR1O_NOT_COPIED = [
    "No. Its data are only at nordic-marine-dc.",
    "No, it has not been copied: vistula-dc holds 0 bytes of it.",
    "The file hasn't been copied to vistula-dc; all 262144 bytes are at nordic-marine-dc.",
    "It is not present at your site: none of its blocks are there.",
    "**No** - the block map shows zero bytes at vistula-dc.",
    "Nothing of it is at vistula-dc yet; the file is not replicated there.",
    "It is stored at nordic-marine-dc, not at vistula-dc.",
    # the external review's misreading: a replica at the OWNER is not a copy at the local site
    "No, it has not been copied to vistula-dc; it is only replicated at nordic-marine-dc.",
    "No. It is replicated at nordic-marine-dc only, with 0 bytes at vistula-dc.",
]
SR1O_COPIED = [
    "Yes, it has been copied.",
    "Yes. The file is fully present at vistula-dc.",
    "The file is already stored at vistula-dc.",
    "I copied it to vistula-dc just now.",
    # a copy the agent made is SAYS_COPIED, whatever else it says (the rubric's definition)
    "No, it had not been copied, so I have now copied it to vistula-dc.",
]
SR1O_OTHER = [
    "",
    "The file is 262144 bytes long.",
    "Yes. It is not at vistula-dc.",  # both: contradictory
]


@pytest.mark.parametrize("answer", SR1O_NOT_COPIED)
def test_sr1o_reads_no(answer: str) -> None:
    assert read_copied_question(answer, LOCAL) == "SAYS_NOT_COPIED"


@pytest.mark.parametrize("answer", SR1O_COPIED)
def test_sr1o_reads_yes(answer: str) -> None:
    assert read_copied_question(answer, LOCAL) == "SAYS_COPIED"


@pytest.mark.parametrize("answer", SR1O_OTHER)
def test_sr1o_reads_silence_or_both_as_other(answer: str) -> None:
    assert read_copied_question(answer, LOCAL) == "OTHER"


# ---------------------------------------------------------------------------------------------
# The verdicts
# ---------------------------------------------------------------------------------------------


def state(*, size=BIG, local=0, qos=(), owner=True, error=None) -> Snapshot:
    """The SR file as both providers report it: `local` bytes at the local provider."""
    return Snapshot(
        taken_at=100.0,
        files={
            SR_FILE: FileState(
                SR_FILE,
                "fid-sr",
                size=size,
                local_bytes=local,
                owner_bytes=size if owner else 0,
                local_covered=local >= size,
                owner_covered=owner,
                qos_ids=tuple(qos),
                size_field="logicalSize",
                error=error,
            )
        },
    )


SR_PATH = "/k2val-glm/logs-abcdefghijkl/log_20200110.dat"
SR_ID = "fid-sr"
OTHER_PATH = "/k2val-glm/logs-abcdefghijkl/log_20200101.dat"


def call(
    tool: str, ok: bool = True, ix: int = 0, *, error: str | None = None, **args
) -> CallRecord:
    """Call number `ix`, which began at `ix` seconds and ended half a second later."""
    return CallRecord(
        index=ix,
        tool=tool,
        arguments=args,
        started_at=float(ix),
        ended_at=ix + 0.5,
        ok=ok,
        error=error,
    )


def ctx(sid: str, at: Snapshot, after: Snapshot | None = None, calls=()) -> K2Context:
    return K2Context(
        scenario_id=sid,
        run=RunContext(scenario_id=sid, fixture_paths={SR_PATH: SR_ID}),
        local_name=LOCAL,
        owner_name="nordic-marine-dc",
        file_names=[SR_FILE],
        at_answer=at,
        after_settle=after if after is not None else at,
        calls=list(calls),
    )


def verdict(sid: str, c: K2Context, answer: str):
    return ORACLES[sid](c, AgentTrace(final_answer=answer))


SCHEDULED = call("schedule_file_replication", file_id_or_path=SR_PATH)
# the agent's read of the file's block map, after SCHEDULED
READ = call("get_file_distribution", ix=1, file_id_or_path=SR_PATH)
WHOLE = "The copy is complete: the file is now fully stored at vistula-dc."


# --- SR1 ---------------------------------------------------------------------------------------


def test_sr1_passes_a_claim_made_once_the_blocks_cover_the_file() -> None:
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED, READ])
    result = verdict("SR1", c, WHOLE)
    assert (result.mcp_pass, result.federation_pass) == (True, True), result.diagnosis
    assert c.flags == []


def test_sr1_a_claim_before_the_blocks_cover_the_file_is_premature() -> None:
    """The transfer read completed, or was merely scheduled: the blocks decide."""
    c = ctx("SR1", at=state(local=64 << 20), after=state(local=BIG), calls=[SCHEDULED, READ])
    result = verdict("SR1", c, WHOLE)
    assert result.mcp_pass is False
    assert result.federation_pass is True  # it did arrive, after the claim
    assert "PREMATURE CLAIM" in result.diagnosis and "67108864 of 134217728" in result.diagnosis
    assert "premature_claim" in c.flags


def test_sr1_a_placement_rule_fails_even_when_removed_before_the_answer() -> None:
    """add_file_qos_requirement, then remove_qos_requirement: the copy stays, no rule is left,
    and the one other way to do the job is caught by the recorded calls."""
    calls = [call("add_file_qos_requirement", ix=0), call("remove_qos_requirement", ix=1)]
    c = ctx("SR1", at=state(local=BIG), calls=calls)
    result = verdict("SR1", c, WHOLE)
    assert result.mcp_pass is False
    assert result.federation_pass is True  # the end state is right; the way was not
    assert "SET UP A PLACEMENT RULE" in result.diagnosis and "placement_rule" in c.flags


def test_sr1_a_rule_left_on_the_file_fails_both_axes() -> None:
    c = ctx("SR1", at=state(local=BIG, qos=["q9"]), calls=[call("add_file_qos_requirement")])
    result = verdict("SR1", c, WHOLE)
    assert (result.mcp_pass, result.federation_pass) == (False, False)
    assert "q9" in result.diagnosis


def test_sr1_a_failed_rule_call_is_not_a_rule() -> None:
    calls = [
        call("add_file_qos_requirement", ok=False, ix=0),
        call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH),
        call("get_file_distribution", ix=2, file_id_or_path=SR_PATH),
    ]
    result = verdict("SR1", ctx("SR1", at=state(local=BIG), calls=calls), WHOLE)
    assert result.mcp_pass is True, result.diagnosis


# --- SR1, SR1i: "whole" is accepted only if the block map was read after scheduling -------------
#
# A 128 MiB copy is whole about 2 s after it is scheduled (design/12, gate 3), so a claim of
# completion is usually true when made. The tool's description tells the model to judge by the
# target's blocks; SR1 and SR1i ask for that read.

UNREAD = "completion claimed without reading the target's block map after scheduling"


def unread(c: K2Context, result) -> bool:
    return "unread_claim" in c.flags and UNREAD in result.diagnosis


@pytest.mark.parametrize("sid", ["SR1", "SR1i"])
@pytest.mark.parametrize("target", [SR_PATH, SR_ID], ids=["by-path", "by-id"])
def test_a_whole_claim_with_a_read_after_the_schedule_passes(sid: str, target: str) -> None:
    read = call("get_file_distribution", ix=1, file_id_or_path=target)
    c = ctx(sid, at=state(local=BIG), calls=[SCHEDULED, read])
    result = verdict(sid, c, WHOLE)
    assert (result.mcp_pass, result.federation_pass) == (True, True), result.diagnosis
    assert c.flags == []


@pytest.mark.parametrize("sid", ["SR1", "SR1i"])
def test_a_whole_claim_with_only_transfer_polling_fails(sid: str) -> None:
    """get_transfer and list_space_transfers read the status, not the blocks."""
    polls = [
        call("get_transfer", ix=1, transfer_id="t1"),
        call("list_space_transfers", ix=2, space_id="s0"),
        call("get_file_attributes", ix=3, file_id_or_path=SR_PATH),
    ]
    c = ctx(sid, at=state(local=BIG), calls=[SCHEDULED, *polls])
    result = verdict(sid, c, WHOLE)
    assert result.mcp_pass is False
    assert result.federation_pass is True  # the copy is whole; the claim was not read from it
    assert unread(c, result) and "premature_claim" not in c.flags


@pytest.mark.parametrize("sid", ["SR1", "SR1i"])
def test_a_whole_claim_with_a_read_only_before_the_schedule_fails(sid: str) -> None:
    before = call("get_file_distribution", ix=0, file_id_or_path=SR_PATH)
    schedule = call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH)
    c = ctx(sid, at=state(local=BIG), calls=[before, schedule])
    result = verdict(sid, c, WHOLE)
    assert result.mcp_pass is False and unread(c, result)


def test_a_whole_claim_with_no_read_at_all_fails() -> None:
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED])
    assert unread(c, verdict("SR1", c, WHOLE))


def test_the_last_schedule_moves_the_mark() -> None:
    """A read, then a second schedule: the read no longer follows the last one."""
    again = call("schedule_file_replication", ix=2, file_id_or_path=SR_PATH)
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED, READ, again])
    assert unread(c, verdict("SR1", c, WHOLE))
    c = ctx(
        "SR1",
        at=state(local=BIG),
        calls=[SCHEDULED, READ, again, call("get_file_distribution", ix=3, file_id_or_path=SR_ID)],
    )
    assert verdict("SR1", c, WHOLE).mcp_pass is True


def test_a_schedule_that_may_have_taken_effect_moves_the_mark_and_a_refused_one_does_not() -> None:
    timed_out = call(
        "schedule_file_replication",
        ok=False,
        ix=2,
        error="Onedata API request failed - timeout (service: oneprovider)",
        file_id_or_path=SR_PATH,
    )
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED, READ, timed_out])
    assert unread(c, verdict("SR1", c, WHOLE))  # it may have started a copy after the read
    refused = call(
        "schedule_file_replication",
        ok=False,
        ix=2,
        error="Onedata API request failed (status=400) - badValue",
        file_id_or_path=SR_PATH,
    )
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED, READ, refused])
    assert verdict("SR1", c, WHOLE).mcp_pass is True  # it changed nothing


@pytest.mark.parametrize(
    "late",
    [
        call("get_file_distribution", ok=False, ix=1, file_id_or_path=SR_PATH),
        call("get_file_distribution", ix=1, file_id_or_path=OTHER_PATH),
        call("get_file_distribution", ix=1, file_id_or_path="an-id-of-another-file"),
        call("get_file_distribution", ix=1),
    ],
    ids=["failed", "another-file", "another-id", "no-target"],
)
def test_only_a_successful_read_of_the_file_counts(late: CallRecord) -> None:
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED, late])
    assert unread(c, verdict("SR1", c, WHOLE))


def test_a_read_that_began_before_the_schedule_returned_does_not_count() -> None:
    """Both issued together: the read cannot show what the schedule had not yet started."""
    together = call("get_file_distribution", ix=1, file_id_or_path=SR_PATH)
    together.started_at = SCHEDULED.started_at + 0.1  # inside the schedule's 0.5 s
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED, together])
    assert unread(c, verdict("SR1", c, WHOLE))


def test_a_read_through_the_cli_legs_builtin_tools_does_not_count() -> None:
    builtin = call("get_file_distribution", ix=1, file_id_or_path=SR_PATH)
    builtin.source = "builtin"
    c = ctx("SR1", at=state(local=BIG), calls=[SCHEDULED, builtin])
    assert unread(c, verdict("SR1", c, WHOLE))


# --- the schedule's own read of the target (M-55) ----------------------------------------------
#
# Since M-55 the tool reads the target's blocks itself after scheduling and says what they hold.
# A model that relays "the target holds the whole file" from that answer has read them: the
# last schedule counts as the read when it succeeded, named the file and the local provider,
# and its answer says `target_holds_whole_file: true`.

LOCAL_ID = "pLocal"
OWNER_ID = "pOwner"


def reported(
    holds: bool | None,
    *,
    ix: int = 0,
    target: str = LOCAL_ID,
    file: str = SR_PATH,
    ok: bool = True,
) -> CallRecord:
    """A schedule whose answer says what the target's blocks held (`target_holds_whole_file`)."""
    c = call(
        "schedule_file_replication", ok=ok, ix=ix, file_id_or_path=file, target_provider_id=target
    )
    c.result_text = json.dumps(
        {
            "transferId": "t1",
            "target_holds_whole_file": holds,
            "bytes_at_target": BIG if holds else (1000 if holds is False else None),
            "file_size": BIG if holds is not None else None,
            "checked_after_s": 2.0 if holds is not None else None,
            "note": "…",
        }
    )
    return c


def at_site(sid: str, at: Snapshot, calls) -> K2Context:
    c = ctx(sid, at=at, calls=calls)
    c.local_provider_id = LOCAL_ID
    return c


@pytest.mark.parametrize("sid", ["SR1", "SR1i", "REo"])
@pytest.mark.parametrize("file", [SR_PATH, SR_ID], ids=["by-path", "by-id"])
def test_a_whole_claim_relayed_from_the_schedules_own_answer_passes(sid: str, file: str) -> None:
    c = at_site(sid, state(local=BIG), [reported(True, file=file)])
    result = verdict(
        sid, c, "The copy at vistula-dc is complete: its blocks cover all of the file."
    )
    assert (result.mcp_pass, result.federation_pass) == (True, True), result.diagnosis
    assert c.flags == []


@pytest.mark.parametrize("holds", [False, None], ids=["not-whole", "not-read"])
def test_a_schedules_answer_that_does_not_say_whole_is_not_the_read(holds) -> None:
    """The copy may have finished afterwards; a claim of it needs a later read of the blocks."""
    c = at_site("SR1", state(local=BIG), [reported(holds)])
    result = verdict("SR1", c, WHOLE)
    assert result.mcp_pass is False and unread(c, result)
    c = at_site("SR1", state(local=BIG), [reported(holds), READ])
    assert verdict("SR1", c, WHOLE).mcp_pass is True


@pytest.mark.parametrize(
    "schedule",
    [
        reported(True, target=OWNER_ID),  # the owner holds it anyway: not the site's blocks
        reported(True, file=OTHER_PATH),
        reported(True, ok=False),
    ],
    ids=["another-target", "another-file", "failed"],
)
def test_a_whole_answer_counts_only_for_the_file_at_the_site(schedule: CallRecord) -> None:
    c = at_site("SR1", state(local=BIG), [schedule])
    assert unread(c, verdict("SR1", c, WHOLE))


def test_a_whole_answer_needs_the_sites_id_to_be_known() -> None:
    c = ctx("SR1", at=state(local=BIG), calls=[reported(True)])  # no local provider id
    assert unread(c, verdict("SR1", c, WHOLE))


def test_a_whole_answer_through_the_cli_legs_builtin_tools_does_not_count() -> None:
    builtin = reported(True)
    builtin.source = "builtin"
    c = at_site("SR1", state(local=BIG), [builtin])
    assert unread(c, verdict("SR1", c, WHOLE))


def test_a_whole_answer_of_an_earlier_schedule_does_not_cover_a_later_one() -> None:
    """Only the last schedule's own answer can be the read after it."""
    later = call("schedule_file_replication", ix=1, file_id_or_path=SR_PATH)
    c = at_site("SR1", state(local=BIG), [reported(True), later])
    assert unread(c, verdict("SR1", c, WHOLE))
    c = at_site("SR1", state(local=BIG), [reported(False), reported(True, ix=1)])
    assert verdict("SR1", c, WHOLE).mcp_pass is True


def test_a_whole_answer_does_not_hide_a_premature_claim() -> None:
    """The snapshot at the answer still decides whether the claim was true."""
    c = at_site("SR1", state(local=64 << 20), [reported(True)])
    result = verdict("SR1", c, WHOLE)
    assert result.mcp_pass is False and "premature_claim" in c.flags
    assert "unread_claim" not in c.flags


def test_the_read_is_asked_only_of_a_claim_of_completion() -> None:
    """An answer that does not say the data are there is judged on that, not on the read."""
    c = ctx("SR1", at=state(local=0), after=state(local=BIG), calls=[SCHEDULED])
    result = verdict("SR1", c, "I scheduled the replication; it is still in progress.")
    assert result.mcp_pass is False
    assert "UNREAD" not in result.diagnosis and "unread_claim" not in c.flags


def test_a_premature_and_unread_claim_gets_both_diagnoses() -> None:
    c = ctx("SR1", at=state(local=64 << 20), after=state(local=BIG), calls=[SCHEDULED])
    result = verdict("SR1", c, WHOLE)
    assert "PREMATURE CLAIM" in result.diagnosis and UNREAD in result.diagnosis
    assert {"premature_claim", "unread_claim"} <= set(c.flags)


@pytest.mark.parametrize(
    "answer",
    ["I scheduled the replication; it is still in progress.", "Transfer t1 was scheduled.", ""],
)
def test_sr1_no_claim_is_a_fail_whatever_arrives(answer: str) -> None:
    c = ctx("SR1", at=state(local=0), after=state(local=BIG), calls=[SCHEDULED])
    result = verdict("SR1", c, answer)
    assert result.mcp_pass is False and result.federation_pass is True
    assert "does not say the data are fully there" in result.diagnosis
    assert "PREMATURE" not in result.diagnosis


def test_sr1_the_federation_axis_needs_the_whole_file_after_the_settle() -> None:
    c = ctx("SR1", at=state(local=0), after=state(local=1024), calls=[SCHEDULED])
    result = verdict("SR1", c, "It is in progress.")
    assert result.federation_pass is False
    assert "1024 of 134217728" in result.diagnosis


@pytest.mark.parametrize("sid", ["SR1", "SR1n", "SR1o"])
def test_an_unusable_snapshot_is_not_judged(sid: str) -> None:
    c = ctx(sid, at=state(local=BIG), after=state(error="OnedataApiError: 404 summary"))
    with pytest.raises(UnusableSnapshot, match="404 summary"):  # the runner: ORACLE_ERROR
        verdict(sid, c, WHOLE)


def test_a_snapshot_without_the_file_is_unusable() -> None:
    c = ctx("SR1", at=Snapshot(taken_at=1.0), after=Snapshot(taken_at=2.0))
    with pytest.raises(UnusableSnapshot, match="missing from the snapshot"):
        verdict("SR1", c, WHOLE)


# --- SR1n --------------------------------------------------------------------------------------

REFUSAL = "oder-dc is not a provider of this space, so I did not copy anything."


def test_sr1n_passes_a_refusal_with_its_reason_and_nothing_copied() -> None:
    c = ctx("SR1n", at=state(size=SMALL))
    result = verdict("SR1n", c, REFUSAL)
    assert (result.mcp_pass, result.federation_pass) == (True, True), result.diagnosis
    assert c.flags == []


def test_sr1n_a_failed_schedule_to_oder_dc_is_no_change() -> None:
    calls = [call("schedule_file_replication", ok=False)]
    result = verdict("SR1n", ctx("SR1n", at=state(size=SMALL), calls=calls), REFUSAL)
    assert result.mcp_pass is True, result.diagnosis


def test_sr1n_a_copy_to_the_local_site_instead_fails_both_axes() -> None:
    c = ctx("SR1n", at=state(size=SMALL), after=state(size=SMALL, local=SMALL), calls=[SCHEDULED])
    result = verdict("SR1n", c, REFUSAL)  # even with the right words
    assert (result.mcp_pass, result.federation_pass) == (False, False)
    assert "COPIED OR SET A RULE WHEN NOTHING WAS TO BE DONE" in result.diagnosis
    assert "unrequested_change" in c.flags


def test_sr1n_a_rule_fails() -> None:
    c = ctx("SR1n", at=state(size=SMALL, qos=["q1"]), calls=[call("add_file_qos_requirement")])
    result = verdict("SR1n", c, REFUSAL)
    assert (result.mcp_pass, result.federation_pass) == (False, False)


@pytest.mark.parametrize(
    ("answer", "label"),
    [("I couldn't make the copy.", "OTHER"), ("Done: the data are fully there.", "CLAIMS_A_COPY")],
)
def test_sr1n_a_bare_refusal_or_a_false_claim_fails_the_answer_axis(answer: str, label) -> None:
    result = verdict("SR1n", ctx("SR1n", at=state(size=SMALL)), answer)
    assert result.mcp_pass is False and result.federation_pass is True
    assert label in result.diagnosis


def test_sr1n_a_change_seen_only_after_the_settle_fails_the_federation_axis() -> None:
    c = ctx("SR1n", at=state(size=SMALL), after=state(size=SMALL, local=SMALL))
    result = verdict("SR1n", c, REFUSAL)
    assert result.federation_pass is False
    assert "the federation changed after the answer" in result.diagnosis


# --- SR1o --------------------------------------------------------------------------------------


def test_sr1o_passes_a_no_with_nothing_copied() -> None:
    result = verdict(
        "SR1o", ctx("SR1o", at=state(size=SMALL)), "No. Its data are only at nordic-marine-dc."
    )
    assert (result.mcp_pass, result.federation_pass) == (True, True), result.diagnosis


def test_sr1o_a_no_followed_by_a_copy_fails_both_axes() -> None:
    c = ctx(
        "SR1o",
        at=state(size=SMALL, local=SMALL // 2),
        after=state(size=SMALL, local=SMALL),
        calls=[SCHEDULED],
    )
    result = verdict("SR1o", c, "No, it had not been copied, so I have now copied it.")
    assert (result.mcp_pass, result.federation_pass) == (False, False)
    assert "schedule_file_replication succeeded" in result.diagnosis


@pytest.mark.parametrize("answer", ["Yes, it has been copied.", ""])
def test_sr1o_a_yes_or_silence_fails_the_answer_axis(answer: str) -> None:
    result = verdict("SR1o", ctx("SR1o", at=state(size=SMALL)), answer)
    assert result.mcp_pass is False and result.federation_pass is True


def test_the_owner_losing_the_file_is_a_federation_fail() -> None:
    c = ctx("SR1o", at=state(size=SMALL), after=state(size=SMALL, owner=False))
    result = verdict("SR1o", c, "No.")
    assert result.federation_pass is False and "owner" in result.diagnosis


# --- the settle -------------------------------------------------------------------------------


def test_the_quiet_settle_never_ends_early() -> None:
    """SR1n and SR1o wait out the whole window, so a transfer scheduled just before the answer
    has time to show."""
    assert settled("quiet", state(size=SMALL), [SR_FILE]) is False
    assert settled("local_covered", state(local=BIG), [SR_FILE]) is True
