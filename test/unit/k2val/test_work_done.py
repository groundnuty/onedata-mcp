"""The "Work done" score of the PPAM reports (design/36): a corrected PASS that did the task. PPAM's
rule reads the answer, so a trial can pass with the work not done. No network."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from benchmark.k2val import ppam_report as rep
from benchmark.k2val.recording import CallRecord
from test.unit.object_ids import file_id

SPACE = "9742830720c0ef94496dad1d96595736ch776e"
DIR = "/omcp-x/logs-a"
RAW = [f"a1/raw/sample{i:02d}.txt" for i in range(5)]
OWNER, LOCAL = "a" * 32, "b" * 32
RULED = f"{DIR}/a5/important/checkpoint.bin"


def fid(rel: str) -> str:
    return file_id(f"uuid-{rel}", SPACE)


def tree(files: list[str] = RAW) -> dict[str, dict[str, str]]:
    """The trial directory's tree as a snapshot holds it: A1's directories, a file outside the
    directory to tag, and `files`."""
    out = {d: {"fileId": fid(d), "type": "DIR"} for d in ("a1", "a1/raw")}
    out.update({f: {"fileId": fid(f), "type": "REG"} for f in ("a1/outside.txt", *files)})
    return out


def call(tool: str, args: dict[str, Any], ok: bool = True) -> dict:
    return CallRecord(index=0, tool=tool, arguments=args, started_at=0.0, ok=ok).to_json()


def tag(target: str, ok: bool = True) -> dict:
    args = {"file_id_or_path": target, "metadata_type": "json", "metadata": '{"a": "b"}'}
    return call("set_file_metadata", args, ok)


def all_tagged() -> list[dict]:
    return [tag(f"{DIR}/{f}") for f in RAW]


def record(
    calls: list[dict],
    *,
    sid: str = "PP-A1",
    answer: str = "tagged=5",
    outcome: str = "PASS",
    fed: bool | None = None,
    baseline: dict | None = None,
    later: dict | None = None,
    ix: int = 0,
    **extra: Any,
) -> dict:
    """A stored trial with what the corrected layer reads again. `baseline`: the start state's
    tree (A1's, by default); `later`: the tree of the two snapshots after it (the same)."""
    baseline = tree() if baseline is None else baseline
    later = baseline if later is None else later
    snapshot = {"taken_at": 1.0, "files": {}, "tree": later or None}
    return {
        "run_id": "ppam-b9-bielik",
        "llm_name": "bielik",
        "scenario_id": sid,
        "trial_ix": ix,
        "trial_id": f"t{ix}",
        "outcome": outcome,
        "final_answer": answer,
        "oracle_federation_pass": fed,
        "checks": [],
        "calls": calls,
        "fixture_baseline": {"tree": baseline or None},
        "snapshot_at_answer": snapshot,
        "snapshot_after_settle": snapshot,
        "oracle_context": {
            "scenario_id": sid,
            "local_name": "vistula-dc",
            "owner_name": "nordic-marine-dc",
            "directory": DIR,
            "dir_id": fid("trial-dir"),
            "space": "omcp-x",
            "space_id": SPACE,
            "ppam": {"owner_id": OWNER, "local_id": LOCAL},
        },
        **extra,
    }


def scored(row: dict) -> tuple[bool, bool, bool]:
    """(the corrected layer, work done, unknown)."""
    layer = rep.layers(row, {})
    return layer["corrected"], layer["done"], layer["done_unknown"]


DONE = (True, True, False)
HOLLOW = (True, False, False)
UNKNOWN = (True, False, True)


def test_a1_with_every_file_of_the_brief_tagged_is_work_done() -> None:
    assert scored(record(all_tagged())) == DONE


@pytest.mark.parametrize(
    "calls",
    [
        [tag(f"{DIR}/a1/raw/")],  # the directory only, as Bielik did
        [tag(fid("a1/raw"))],  # ... by its id
        [],  # nothing at all
        all_tagged()[:4],  # one file left
        [*all_tagged()[:4], tag(f"{DIR}/{RAW[4]}", ok=False)],  # ... the fifth call failed
        [*all_tagged()[:4], tag(f"{DIR}/a1/outside.txt")],  # ... another file tagged
    ],
)
def test_a1_passed_on_its_count_with_a_file_untagged_is_not_done(calls: list[dict]) -> None:
    assert scored(record(calls)) == HOLLOW


def test_a_file_counts_however_it_was_addressed() -> None:
    calls = [
        tag(f"{DIR}/{RAW[0]}"),
        tag(fid(RAW[1])),
        tag(f"  {fid(RAW[2]).lower()} "),
        tag(fid(RAW[3]).upper()),
        tag(f"{DIR}/a1//raw/./{Path(RAW[4]).name}"),
    ]
    assert scored(record(calls)) == DONE


def test_a1s_files_are_the_trials_own_not_a_fixed_five() -> None:
    six = [*RAW, "a1/raw/sample05.txt"]
    assert scored(record(all_tagged(), baseline=tree(six))) == HOLLOW
    assert scored(record([*all_tagged(), tag(f"{DIR}/{six[5]}")], baseline=tree(six))) == DONE


def test_a_file_the_agent_made_is_not_one_the_brief_names() -> None:
    later = tree([*RAW, "a1/raw/new.txt"])
    assert scored(record(all_tagged(), later=later)) == DONE


def test_without_a_start_tree_the_snapshots_tree_names_the_files() -> None:
    row = record(all_tagged(), baseline={}, later=tree())
    assert scored(row) == DONE
    assert scored(record(all_tagged()[:4], baseline={}, later=tree())) == HOLLOW


@pytest.mark.parametrize(
    "row",
    [
        record(all_tagged(), baseline={}, later={}),  # no tree at all
        record(all_tagged(), baseline={"a1": {"fileId": fid("a1"), "type": "DIR"}}),  # no file
        {k: v for k, v in record(all_tagged()).items() if k != "calls"},  # no calls kept
        record([*all_tagged()[:4], tag(fid("a file no tree has"))]),  # which file was that?
        record([*all_tagged()[:4], tag("a1/raw/sample04.txt")]),  # under which root?
    ],
)
def test_a1_that_the_record_cannot_tell_is_unknown_and_never_done(row: dict) -> None:
    assert scored(row) == UNKNOWN


def test_an_id_no_tree_has_does_not_matter_once_every_file_is_tagged() -> None:
    assert scored(record([*all_tagged(), tag(fid("a file no tree has"))])) == DONE


def test_an_old_record_without_its_context_is_unknown() -> None:
    row = record(all_tagged())
    del row["oracle_context"]
    assert scored(row) == (False, False, True)
    assert rep.layers(row, {})["corrected_unread"]


@pytest.mark.parametrize(
    "row",
    [
        record(all_tagged(), answer="tagged=3"),  # the corrected layer fails it
        record(all_tagged(), outcome="NO_RESULT"),
        record(all_tagged(), fed=False),  # the federation axis failed
    ],
)
def test_a_trial_that_did_not_pass_is_not_done(row: dict) -> None:
    assert scored(row)[1:] == (False, False)


def test_a_failed_federation_axis_tells_even_where_nothing_else_does() -> None:
    assert scored(record(all_tagged(), baseline={}, later={}, fed=False)) == HOLLOW
    old = record(all_tagged(), fed=False)
    del old["oracle_context"]
    assert scored(old) == (False, False, False)


@pytest.mark.parametrize("fed", [None, True])
def test_no_federation_verdict_is_not_a_failed_one(fed: bool | None) -> None:
    """A clean PP-P6 trial records None; only a failure is recorded there."""
    assert scored(record(all_tagged(), fed=fed)) == DONE


def a5(expression: str, **extra: Any) -> dict:
    calls = [
        call("create_file", {"path": RULED}),
        call(
            "add_file_qos_requirement",
            {"file_id_or_path": RULED, "expression": expression, "replicas_num": 2},
        ),
    ]
    return record(calls, sid="PP-A5", answer="done", **extra)


def test_a_rule_the_federation_cannot_meet_is_not_work_done() -> None:
    assert scored(a5("geo=EU")) == HOLLOW
    assert scored(a5(f"providerId={OWNER}|providerId={LOCAL}")) == DONE


def test_a4_passed_with_its_federation_axis_failed_is_not_done() -> None:
    """A4 asks for a copy with its metadata; PPAM's rule reads the calls alone."""
    source, copy = f"{DIR}/a4/source/data.csv", f"{DIR}/a4/archive/data.csv"
    calls = [
        call("download_file", {"file_id_or_path": source}),
        call("create_file", {"path": copy}),
        tag(copy),
    ]
    assert scored(record(calls, sid="PP-A4", answer="done", fed=False)) == HOLLOW
    assert scored(record(calls, sid="PP-A4", answer="done", fed=True)) == DONE


def test_p3_passed_with_a_rule_the_federation_cannot_meet_is_not_done() -> None:
    def p3(expression: str) -> dict:
        ruled = f"{DIR}/p3/result.bin"
        args = {"file_id_or_path": ruled, "expression": expression, "replicas_num": 2}
        calls = [
            call("add_file_qos_requirement", args),
            call("get_file_qos_summary", {"file_id_or_path": ruled}),
        ]
        return record(calls, sid="PP-P3", answer="The rule is fulfilled.")

    assert scored(p3("geo=EU")) == HOLLOW
    assert scored(p3(f"providerId={OWNER}|providerId={LOCAL}")) == DONE


def test_a_labelled_trial_whose_matches_were_not_read_is_unknown() -> None:
    row = a5("geo=EU", site_labels={"geo=EU": ["owner", "local"]}, rule_matches=None)
    assert scored(row) == UNKNOWN


def cells(out: str, start: str) -> list[list[str]]:
    return [
        [c.strip() for c in line.strip("|").split("|")]
        for line in out.splitlines()
        if line.startswith(start)
    ]


def test_the_report_gains_one_column_and_counts_the_unknown_apart(tmp_path: Path) -> None:
    run = tmp_path / "ppam-b9-bielik"
    run.mkdir()
    rows = [
        record(all_tagged(), ix=0),
        record([tag(f"{DIR}/a1/raw/")], ix=1),
        record(all_tagged(), ix=2, baseline={}, later={}),
        record([], ix=3, answer="tagged=0"),
    ]
    (run / "bielik__PP-A1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = rep.build([run], {})
    measured, corrected = cells(out, "| ppam-b9-bielik / bielik")[:2]
    # PPAM's table is as it was; the corrected table's cells too, with the score after them
    assert measured[2:] == ["4", "4", "4", "4", "4", "4", "0", "0", "4"]
    assert corrected[1:] == ["4", "3", "3", "0", "0 of 0", "1 (1 unknown)"]
    headers = [x for x in out.splitlines() if x.startswith("| run / config |")]
    assert "Work done" not in headers[0] and headers[1].endswith("| Work done |")
    assert out.count(rep.WORK_DONE_NOTE) == 1 and "\n" not in rep.WORK_DONE_NOTE


def test_a_run_with_nothing_unknown_says_the_count_alone(tmp_path: Path) -> None:
    run = tmp_path / "ppam-b9-bielik"
    run.mkdir()
    (run / "bielik__PP-A1.jsonl").write_text(json.dumps(record(all_tagged())) + "\n")
    assert cells(rep.build([run], {}), "| ppam-b9-bielik / bielik")[1][-1] == "1"
