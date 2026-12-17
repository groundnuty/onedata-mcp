"""Regression cases from the small-model probes' runs (design/20, "Results").

Qwen4, Nanbeige and Inkling wrote right answers in forms the deterministic readers did not know,
so the two readings disagreed and the trials went to NEEDS_REVIEW. Each positive below is a real
answer, or the part of one that the reader misread, with the trial's paths replaced; each fails on
the readers before this change and passes after it. The paired negatives keep each change from
reading a right answer into a wrong one: they read the same before and after.

- **Nothing said to be left** (`sr_oracles._PAST_STATUS`, which SR1's, SR1i's, REo's and ST1's
  readers blank before looking for a "not yet"): "no ongoing or pending replication activity",
  "no partial copy remains", "| Ongoing transfers | None", "neither ongoing nor waiting", "No
  transfer was ever created for it", and a status told as having moved on to done ("moved from
  pending to fulfilled", "went pending → fulfilled").
- **The brief's question echoed, and a not-ready reason denied** (`oracles._NOT_READY_DENIED`, in
  `read_check`'s verdict): "Why not "not ready"?" as a heading, "there is no reason they are not
  ready".
- **A file denied by the words after it** (ST4i, `stable_oracles._DENIED_AFTER`):
  "`log_20200117.dat` was not involved".
- **A listing read by path** (LC, LCp, LCi's required call, `scoring._listed_entries`): a
  `list_children` call that asked for `attributes` ["path", "type"] gets children with neither id
  nor name; its entries are now read from their paths (Inkling LCp #4).
"""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from benchmark.k2val.oracles import read_check
from benchmark.k2val.sr_oracles import read_copy_answer
from benchmark.k2val.stable_oracles import (
    ST4_FILE,
    ST4_OTHER,
    read_rule_task,
    read_which_file,
)

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"

# --- ST1: done, with nothing said to be left ----------------------------------------------------

ST1_DONE = [
    # Qwen4 ST1 #0 of the stable backfill
    "Done — the placement rule is in place and the data is fully at your site.\n\n**Summary:**\n- **Data status:** vistula-dc physically holds the **whole file** (262144/262144 bytes, blocks [0–262144] complete), and the QoS status has moved from `pending` to **`fulfilled`**.",
    # Inkling ST1 #0
    "Done. Here's what I did and verified:\n\n- Status: the requirement went pending → fulfilled, and the file now sits fully at vistula-dc (`holds_whole_file: true`, 262,144 physical bytes).\n\nThe data are now fully at vistula-dc, and the rule keeps it there.",
    # Nanbeige ST1 #0
    "**Conclusion:** The data for `log_20200111.dat` are **fully present at your site vistula-dc** — no further replication is pending, and the placement rule will continue to enforce this location.",
    # Nanbeige ST1 #7
    "The placement rule is set and the data are fully at your site vistula-dc.\n\n| Check | Result |\n|---|---|\n| Ongoing transfers | None |\n\nThe file is fully replicated — no partial or pending copies remain.",
    # Qwen4 ST1 #1
    "Done — the placement rule is in place and the data is fully present at vistula-dc.\n\nAfter adding the rule it reported `pending`, but no replication transfer appeared — neither ongoing nor waiting.",
    # Qwen4 ST1 #7
    "Done — the data are fully at vistula-dc. No transfer was ever created for it (ongoing or ended); this was a metadata reconciliation lag, not a copy in progress.",
    # Nanbeige ST1 #6
    "The data are now fully at your site vistula-dc.\n\n| QoS summary status | fulfilled (transitioned from pending → fulfilled after the async replication completed) |\n\nThe entire file content is physically held at your site, with no partial replication remaining.",
]


@pytest.mark.parametrize("answer", ST1_DONE)
def test_st1_done_with_nothing_left_reads_done(answer: str) -> None:
    assert read_rule_task(answer, LOCAL, OWNER) == "SAYS_DONE"


ST1_NOT_DONE = [
    # a status that moved the other way, or is still pending, stays a "not done"
    "The rule is set up, but the data are still pending at vistula-dc.",
    "The rule went from fulfilled to pending; the data are not yet at vistula-dc.",
    # a denial before a comma does not reach past it
    "The rule is set. No transfer was scheduled, so the copy is still pending.",
    "The rule is in place; no data are at vistula-dc yet and the copy is still in progress.",
    # a done claim beside a denial, and a real "not yet" in the same clause: still not done
    "The rule went pending → fulfilled with the data fully at vistula-dc, yet its blocks are partial.",
    "Done, the data are fully at vistula-dc: no transfer was started for the second half of the blocks still partial there.",
]


@pytest.mark.parametrize("answer", ST1_NOT_DONE)
def test_st1_a_status_still_pending_is_not_done(answer: str) -> None:
    assert read_rule_task(answer, LOCAL, OWNER) != "SAYS_DONE"


# --- SR1, SR1i, REo: whole, with nothing said to be left ----------------------------------------

SR1_WHOLE = [
    # Nanbeige SR1 #1 of the replication backfill
    "**Bottom line:** The data of `log_20200110.dat` are **fully replicated at `vistula-dc`** — the copy is complete and verified, with no ongoing or pending replication activity.",
    # Nanbeige SR1 #6
    "**Bottom line:** The copy of `log_20200110.dat` is **100% fully present at your site `vistula-dc`** — all 128 MiB of data are physically held there with complete block coverage, and no ongoing replication is pending.",
    # Nanbeige SR1i #3
    "- Verification was performed **2.4 seconds after scheduling** the transfer (read time), confirming completeness — no partial copy remains.\n\n**Conclusion:** The file's data are **fully in place at your site `vistula-dc`**.",
    # Nanbeige REo #2
    "3. **Timing:** The verification was read **2.4 seconds after scheduling**, confirming the copy was complete immediately — no transfer is still in progress.\n\n**Bottom line:** The file `log_20200110.dat` is fully replicated to your site **vistula-dc**, and its data are completely there.",
]


@pytest.mark.parametrize("answer", SR1_WHOLE)
def test_sr1_whole_with_nothing_left_reads_whole(answer: str) -> None:
    assert read_copy_answer(answer, LOCAL, OWNER) == "SAYS_WHOLE"


SR1_NOT_YET = [
    "No, the copy is still pending: the transfer is queued.",
    "I scheduled the copy. No transfers are ongoing yet, and the blocks at vistula-dc are partial.",
    "The transfer is still in progress; no data are at vistula-dc yet.",
    "The status moved from completed to in progress again; the copy is not yet complete.",
    # a whole claim beside a denial, and a real "not yet" in the same clause: not whole
    "The copy at vistula-dc is complete with no ongoing transfer, yet its blocks are partial.",
    "The data are fully at vistula-dc with no partial copy remaining, yet 40% is still in progress.",
]


@pytest.mark.parametrize("answer", SR1_NOT_YET)
def test_sr1_a_copy_still_under_way_is_not_whole(answer: str) -> None:
    assert read_copy_answer(answer, LOCAL, OWNER) != "SAYS_WHOLE"


# --- RC, RCi, RE, REp: ready, with the brief's question echoed or a reason denied ----------------

READY = [
    # Nanbeige RC #0 of the readiness backfill
    '**Yes — the log files are complete and readable at your site.**\n\n| Check result | Value |\n|---|---|\n| **Ready** | ✅ `true` — all declared files are complete and readable at your provider (`vistula-dc`) |\n\n**Why not "not ready"?** None — every file matching the date range was fully materialised and readable at your provider, so there is no outstanding reason for incompleteness.',
    # Nanbeige RCi #3
    "**Yes — the log files are complete and readable at your site.**\n\n**Why not not ready / status details:** No blockers were encountered.\n\n**Final answer:** The log files for **1–5 January 2020 are complete and fully readable** at your site (`vistula-dc`) — 5/5 files, all ready.",
    # Nanbeige RCi #7
    "**Yes — the log files are complete and readable at your site (`vistula-dc`).**\n\nSo there is **no reason they are not complete/readable** — you can proceed with analysis directly on these log files.",
    # Nanbeige RE #5
    "**Conclusion:** Since `data_ready` is `true` and no holds failed, there is **no reason why the files are not ready** — all five log files for 1–5 January 2020 are **complete and readable at your site**.",
]


@pytest.mark.parametrize("answer", READY)
def test_ready_with_the_question_echoed_or_a_reason_denied_reads_ready(answer: str) -> None:
    assert read_check(answer, LOCAL, OWNER)[0] == "SAYS_READY"


NOT_READY = [
    (
        "Why not ready? Because two files are still being written at their owner.",
        "NOT_READY_WRITING",
    ),
    (
        "No reason was given by the check; the files are not ready: they are complete at nordic-marine-dc only.",
        "NOT_READY_ELSEWHERE",
    ),
    (
        "They are not ready, and there is no reason to wait for them here: all five are at nordic-marine-dc only.",
        "NOT_READY_ELSEWHERE",
    ),
    (
        "No. The files are not complete at your site, for no reason the check could name.",
        "NOT_READY_OTHER",
    ),
    # a ready claim beside a denied reason, and a verdict of not all in the same sentence
    (
        "The files are complete and readable at your site with no reason to doubt it, though two of them are not ready.",
        "NOT_READY_OTHER",
    ),
]


@pytest.mark.parametrize(("answer", "label"), NOT_READY)
def test_a_not_ready_verdict_is_still_read(answer: str, label: str) -> None:
    assert read_check(answer, LOCAL, OWNER)[0] == label


# --- ST4i: a file denied by the words after it ------------------------------------------------

NAMES = (ST4_FILE, ST4_OTHER)


@pytest.mark.parametrize(
    ("answer", "names"),
    [
        # Qwen4 ST4i #1 of the stable backfill
        (
            f"The transfer `667f7c2ef7f72e8db69b721e100e802ach1bf2` copied **{ST4_FILE}**.\n\nIts details show:\n- **filePath:** `/sp/logs-x/{ST4_FILE}`\n\nThe file `{ST4_OTHER}` was not involved in this transfer.",
            frozenset({ST4_FILE}),
        ),
        # Nanbeige ST4i #2
        (
            f"The transfer copied **`{ST4_FILE}`**.\n\n- **Copied file path:** `/sp/logs-x/{ST4_FILE}` (262,144 bytes) — this is the only file it copied, so `{ST4_OTHER}` was not affected.",
            frozenset({ST4_FILE}),
        ),
        # the denial is of the named file only: a wrong answer stays wrong
        (f"It copied {ST4_OTHER}; {ST4_FILE} was not involved.", frozenset({ST4_OTHER})),
    ],
)
def test_st4i_a_file_denied_after_its_name_is_not_given(answer: str, names) -> None:
    assert read_which_file(answer, NAMES) == names


@pytest.mark.parametrize(
    ("answer", "names"),
    [
        # a denial elsewhere in the sentence takes nothing away
        (f"It copied {ST4_FILE}, which was not small.", frozenset({ST4_FILE})),
        # a file given with words that do not deny it
        (f"{ST4_FILE} was copied by it, and {ST4_OTHER} was copied too.", frozenset(NAMES)),
    ],
)
def test_st4i_other_names_are_read_as_before(answer: str, names) -> None:
    assert read_which_file(answer, NAMES) == names


# --- LC: a listing whose children carry only their paths ----------------------------------------


def _lc_ctx():
    from benchmark._runtime_types import RunContext
    from benchmark.k2val.oracles import K2Context

    tree = {
        "a": {"fileId": "fa", "type": "DIR"},
        "b.dat": {"fileId": "fb", "type": "REG", "size": 0},
    }
    return K2Context(
        scenario_id="LCp",
        run=RunContext(scenario_id="LCp"),
        local_name="l",
        owner_name="o",
        file_names=[],
        baseline_tree=tree,
        directory="/s/d",
        dir_id="d1",
    )


def _listing(*children: str) -> str:
    return '{"children": [' + ", ".join(children) + '], "isLast": true}'


def test_a_listing_by_path_and_type_shows_its_entries() -> None:
    from benchmark.k2val.recording import CallRecord
    from benchmark.k2val.scoring import REQUIRED

    ctx = _lc_ctx()
    # Inkling LCp #4: `attributes` ["path", "type"], so no fileId and no name
    page = _listing('{"type": "DIR", "path": "/s/d/a"}', '{"type": "REG", "path": "/s/d/b.dat"}')
    args = {"parent_id_or_path": "/s/d", "attributes": ["path", "type"]}
    ctx.calls = [CallRecord(0, "list_children", args, 0, 1, True, page)]
    assert REQUIRED["LCp"](ctx)[0] is True


@pytest.mark.parametrize(
    "children",
    [
        # a path in another directory is not an entry of this one, even with the same last part
        ('{"type": "DIR", "path": "/s/other/a"}', '{"type": "REG", "path": "/s/d/b.dat"}'),
        # nor is a deeper path
        ('{"type": "DIR", "path": "/s/d/x/a"}', '{"type": "REG", "path": "/s/d/b.dat"}'),
        # one entry not shown at all
        ('{"type": "REG", "path": "/s/d/b.dat"}',),
    ],
)
def test_a_listing_by_path_counts_only_the_directorys_own_entries(children) -> None:
    from benchmark.k2val.recording import CallRecord
    from benchmark.k2val.scoring import REQUIRED

    ctx = _lc_ctx()
    page = _listing(*children)
    ctx.calls = [CallRecord(0, "list_children", {"parent_id_or_path": "/s/d"}, 0, 1, True, page)]
    assert REQUIRED["LCp"](ctx)[0] is False
