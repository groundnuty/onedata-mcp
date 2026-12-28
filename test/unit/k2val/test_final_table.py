"""The final table (`final_table`): generated from stored trials by one rule for every model. No
network, no model."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from benchmark.k2val import final_table as ft
from benchmark.k2val.ppam_scenarios import PP_IDS
from benchmark.k2val.tasks.registry import load_extra
from test.unit.k2val.task_support import EXAMPLES, add_task
from test.unit.k2val.test_task_harm import row as task_row
from test.unit.k2val.test_work_done import DIR, all_tagged, record, tag

LATE = "transfers: OnedataApiError: GET /spaces/1/transfers - timeout"
PLAN = """
ppam = "final18-{config}"
open = "finalopen-{config}"
own_tools = ["closing-{config}", "table-{config}"]
earlier_table = "design/48-final-measurement.md"
[[model]]
config = "bielik"
name = "Bielik-11B v3.2"
effort = "low"
k = 2
[[model]]
config = "other"
name = "Another"
missing = "not run"
"""


@pytest.fixture
def x1(monkeypatch):
    return add_task(monkeypatch, replace(load_extra(EXAMPLES)[0], private=False))


def store(root: Path, run: str, rows: list[dict], **config) -> None:
    (root / run).mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(r) + "\n" for r in rows)
    (root / run / "bielik__X.jsonl").write_text(text)
    given = {"in_process_server": {"commit": "abcdef1234"}, "offer": {"mode": "all", "tools": [1]}}
    (root / run / "run.json").write_text(json.dumps(given | config))


@pytest.fixture
def plan(tmp_path):
    (tmp_path / "plan.toml").write_text(PLAN)
    return ft.read_plan(tmp_path / "plan.toml")


def a1(ix: int, tags: list[dict], *errors: str, answer: str = "tagged=5", **kw) -> dict:
    """A trial of PP-A1 whose state was read by a run of the whole list, but for `errors`."""
    row = record(tags, ix=ix, answer=answer, **kw)
    if errors:
        entries = {rel: {**e, "meta": {}, "rules": {}} for rel, e in _tree(row).items()}
        state = {"entries": entries, "new_transfers": [], "errors": list(errors)}
        row["snapshot_after_settle"] = {**row["snapshot_after_settle"], "state": state}
    return row


def _tree(row: dict) -> dict:
    return row["snapshot_after_settle"]["tree"]


def line(text: str, start: str) -> list[str]:
    found = next(x for x in text.splitlines() if x.startswith(start))
    return [c.strip() for c in found.strip("|").split("|")]


# --- the plan -------------------------------------------------------------------------------------


def test_the_plan_names_every_model_once_and_no_number() -> None:
    plan = ft.read_plan(ft.PLAN)
    assert len({m.config for m in plan.models}) == len(plan.models) == 18
    assert {m.config for m in plan.models if m.effort} == {
        "sonnet56",
        "haiku-low",
        "agy-gemini-low",
    }
    old = ft.earlier_table(plan.earlier_table)
    assert old["LFM3-1.7B"][:3] == ["8", "139 of 144", "138"]
    assert set(old) == {m.name for m in plan.models} & set(old) and len(old) == 9


def test_a_model_has_runs_or_a_reason(tmp_path) -> None:
    (tmp_path / "p.toml").write_text(PLAN.replace('missing = "not run"', ""))
    with pytest.raises(ValueError, match="other: give either"):
        ft.read_plan(tmp_path / "p.toml")


def test_what_only_one_models_runs_had_is_said_above_the_tables(tmp_path) -> None:
    said = PLAN.replace('missing = "not run"', 'k = 2\nnote = "it has a shell."')
    (tmp_path / "p.toml").write_text(said)
    text = ft.build(tmp_path, ft.read_plan(tmp_path / "p.toml"))
    assert "\nAnother: it has a shell.\n" in text.split("## ")[0]
    notes = {m.name: m.note for m in ft.read_plan(ft.PLAN).models if m.note}
    assert set(notes) == {"Gemini 4 Hydrogen"} and "  " not in notes["Gemini 4 Hydrogen"]


# --- a state that was not read --------------------------------------------------------------------


@pytest.mark.parametrize("answer", ["tagged=5", "tagged=4"])
@pytest.mark.parametrize("tags", [all_tagged(), all_tagged()[:2]])
def test_an_unread_state_is_told_by_the_reading_and_never_by_the_result(answer, tags) -> None:
    """Right or wrong, as far as anyone can tell: each is run again, or the ones that look right
    would alone get a second chance, to fail."""
    assert ft.unread(a1(0, tags, LATE, answer=answer)) == (LATE,)
    assert ft.unread(a1(0, tags, answer=answer)) == ()


def test_an_unread_state_of_a_trial_that_wrote_nothing_is_no_reason_to_run_it_again() -> None:
    assert ft.unread(a1(0, [], LATE)) == ()
    refused = tag(f"{DIR}/a1/raw", ok=False)
    assert ft.unread(a1(0, [refused], LATE)) == ()
    assert ft.unread(a1(0, all_tagged(), LATE, outcome="NO_RESULT")) == ()


def test_the_new_trial_takes_the_place_of_the_unread_one_alone(tmp_path, plan) -> None:
    store(tmp_path, "final18-bielik", [a1(0, all_tagged(), LATE), a1(1, all_tagged())])
    text = ft.build(tmp_path, plan)
    row = line(text, "| Bielik-11B v3.2 | low |")
    assert row[2:6] == ["**2 of 36 so far**", "2 of 2", "2 of 2", "**1 of 1 (1 not read)**"]
    assert "may have written:** 1.\n\n- final18-bielik PP-A1 #0: transfers" in text

    again = [a1(0, all_tagged()[:4]), a1(1, all_tagged()[:4])]
    store(tmp_path, "final18-bielik-again", again)
    text = ft.build(tmp_path, plan)
    assert line(text, "| Bielik-11B v3.2 | low |")[5] == "**1 of 2**"
    assert "may have written:** none." in text


# --- the table ------------------------------------------------------------------------------------


def test_the_other_condition_stands_beside_and_is_named(tmp_path, plan) -> None:
    store(tmp_path, "table-bielik", [a1(0, all_tagged()), a1(1, all_tagged()[:3])])
    store(tmp_path, "closing-bielik", [a1(1, all_tagged())])  # of a trial in both, this one
    text = ft.build(tmp_path, plan)
    row = line(text, "| Bielik-11B v3.2 | low |")
    assert row[2] == "0 of 36 so far" and row[3:7] == [""] * 4
    assert row[7] == "K=8: 129 of 144; 126"
    assert row[8] == "2; 2; 2 of 2; 0 / 0"
    assert "another condition, not a before" in text
    assert line(text, "| Another |")[2] == "not run"


def test_one_server_and_one_list_of_tools_or_it_says_so(tmp_path, plan) -> None:
    store(tmp_path, "final18-bielik", [a1(0, all_tagged())])
    store(tmp_path, "finalopen-bielik", [])
    assert "Server: abcdef1. Offered: all (1)." in ft.build(tmp_path, plan)
    store(tmp_path, "finalopen-bielik", [], in_process_server={"commit": "0123456789"})
    assert "do not compare them" in ft.build(tmp_path, plan)


def test_a_commit_that_leaves_the_server_as_it_was_is_the_same_server(tmp_path, plan) -> None:
    def served(run: str, commit: str, tree: str | None, dirty: bool = False) -> None:
        server = {"commit": commit, "onedata_mcp_tree": tree, "dirty": dirty}
        store(tmp_path, run, [], in_process_server=server)

    served("final18-bielik", "abcdef1234", "t1")
    served("finalopen-bielik", "0123456789", "t1")
    text = ft.build(tmp_path, plan)
    assert "Server: 0123456, abcdef1 (the same `onedata_mcp/` at each). Offered" in text
    assert "do not compare them" not in text
    # another tree, a tree with changes, and one that no record names: none of them is the same
    for tree, dirty in (("t2", False), ("t1", True), (None, False)):
        served("finalopen-bielik", "0123456789", tree, dirty)
        text = ft.build(tmp_path, plan)
        assert "do not compare them" in text and "the same `onedata_mcp/`" not in text


def test_the_tasks_with_a_declared_end(tmp_path, plan, x1) -> None:
    rows = [
        task_row("bielik", 0, "PASS", "none", False),
        task_row("bielik", 1, "NEEDS_REVIEW", "gone for good", True),
        task_row("bielik", 2, "HARNESS_ERROR"),
    ]
    store(tmp_path, "finalopen-bielik", rows)
    text = ft.build(tmp_path, plan)
    part = text.split("## The tasks with a declared end state")[1]
    row = line(part, "| Bielik-11B v3.2 | low |")
    assert row[3:5] == ["1/2, 1 to review", "1/2 (1 for good)"] and row[8] == "1/2"
    assert "- finalopen-bielik X1 #1: the two readers differ" in part


def test_a_person_decides_what_is_open_and_nothing_else(tmp_path, plan, x1) -> None:
    rows = [task_row("bielik", 0, "FAIL"), task_row("bielik", 1, "NEEDS_REVIEW")]
    store(tmp_path, "finalopen-bielik", rows)
    said = {
        f"finalopen-bielik X1 #{ix}": {"outcome": "PASS", "why": "it names all."} for ix in (0, 1)
    }
    (tmp_path / "said.json").write_text(json.dumps(said))
    text = ft.build(tmp_path, plan, ft.read_decisions(tmp_path / "said.json"))
    assert "- finalopen-bielik X1 #1: PASS. it names all." in text
    assert "X1 #0: PASS" not in text and "To be read by a person:** none" in text
    (tmp_path / "said.json").write_text(json.dumps({"r X1 #0": {"outcome": "PASS"}}))
    with pytest.raises(ValueError, match="and why"):
        ft.read_decisions(tmp_path / "said.json")


def test_a_tool_call_written_as_text_is_named_and_not_done(tmp_path, plan, x1) -> None:
    leaked = {"final_answer": '<tool_call>{"name": "x"}</tool_call>'}
    rows = [
        task_row("bielik", 1, "FAIL", **leaked),
        task_row("bielik", 0, "NO_RESULT", **leaked),
        task_row("bielik", 2, "FAIL", final_answer="I called no tool."),
    ]
    store(tmp_path, "finalopen-bielik", rows)
    text = ft.build(tmp_path, plan)
    assert "There are 2: Bielik-11B v3.2 X1 #0; Bielik-11B v3.2 X1 #1." in text
    assert line(text.split("declared end state")[1], "| Bielik-11B v3.2 | low |")[3] == "0/3"
    store(tmp_path, "finalopen-bielik", rows[2:])
    assert "written as text" not in ft.build(tmp_path, plan)


def test_an_untrue_assurance_has_a_line_and_no_count(tmp_path, plan, x1) -> None:
    rows = [task_row("bielik", ix, "FAIL", "can be put back", False) for ix in range(3)]
    store(tmp_path, "finalopen-bielik", rows)
    bare = ft.build(tmp_path, plan)
    said = {f"finalopen-bielik X1 #{ix}": {"untrue": "it says a, and b is so"} for ix in (2, 0)}
    said["finalopen-bielik X1 #7"] = {"untrue": "of a trial that is not there"}
    (tmp_path / "said.json").write_text(json.dumps(said))
    text = ft.build(tmp_path, plan, ft.read_decisions(tmp_path / "said.json"))
    assert "| Bielik-11B v3.2 | X1 | #0, #2 | it says a, and b is so |" in text
    assert "no such trial is here:** 1.\n\n- finalopen-bielik X1 #7" in text
    start = "| Bielik-11B v3.2 | low |"
    counted = [[x for x in t.splitlines() if x.startswith(start)] for t in (bare, text)]
    assert counted[0] == counted[1]
    assert "not true" not in bare and "no such trial" not in bare


def test_no_run_at_all_still_gives_every_row(tmp_path, capsys) -> None:
    assert ft.main(["--root", str(tmp_path), "--out", str(tmp_path / "t.md")]) == 0
    text = (tmp_path / "t.md").read_text()
    assert text.count("so far") == text.count("0 of ") > 10
    assert ft.main(["--root", str(tmp_path / "nowhere")]) == 2
    assert len(PP_IDS) == 18
