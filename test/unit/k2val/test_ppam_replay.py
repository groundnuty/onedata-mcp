"""The offline replay of PPAM's stored trials with the ported readers and verdicts (design/21,
"Validating the port"). Synthetic records in PPAM's artefact shape; no network."""

from __future__ import annotations

import json
from pathlib import Path

from benchmark._per_llm_spaces import PER_LLM_SPACE
from benchmark.k2val import ppam_replay as pr

LLM = "gemma-4-31b-it"
SPACE = PER_LLM_SPACE[LLM]


def record(sid: str, answer: str, calls: list[dict], **kw) -> dict:
    base = {
        "run_id": "r",
        "llm_name": LLM,
        "scenario_id": sid,
        "trial_ix": 0,
        "final_answer": answer,
        "tool_calls": calls,
        "outcome": "PASS",
        "oracle_mcp_pass": True,
        "oracle_federation_pass": None,
        "fixture_started_at": 100.0,
        "fixture_ready_at": 110.0,
    }
    base.update(kw)
    return base


def tc(tool: str, result: object = None, ok: bool = True, **args) -> dict:
    text = result if isinstance(result, str) or result is None else json.dumps(result)
    return {"tool_name": tool, "arguments": args, "succeeded": ok, "result": text, "error": None}


def test_d1_ground_truth_from_the_agents_listing_even_when_cut() -> None:
    rows = [
        {"providers": {"a": 1, "b": 1}, "name": "one"},
        {"providers": {"a": 1}, "name": "two"},
    ]
    text = json.dumps(rows)
    cut = text[: text.rindex('"name"') + len('"name": "two"')]  # a stored result cut short
    rec = record("D1", "| one | 2 |\n| two | 1 |", [tc("list_user_spaces", cut)])
    spaces, was_cut = pr.spaces_seen(rec)
    assert spaces == (("one", 2), ("two", 1)) and was_cut
    out = pr.replay_record(rec)
    assert out["port_pass"] and out["agrees_946"] and "spaces_from_a_cut_result" in out["notes"]


def test_p4_the_fixtures_transfer_by_its_schedule_time() -> None:
    path = f"/{SPACE}/p4/relocated.bin"
    calls = [
        tc("list_space_transfers", {"transfers": ["tNew", "tOld"]}),
        tc("get_transfer", {"transferId": "tNew", "filePath": path, "scheduleTime": 105}),
        tc("get_transfer", {"transferId": "tOld", "filePath": path, "scheduleTime": 50}),
    ]
    tid, how = pr.transfer_made(record("P4", "", calls), path)
    assert (tid, how) == ("tNew", "get_transfer")
    out = pr.replay_record(record("P4", "tNew", calls))
    assert out["port_pass"]
    assert pr.transfer_made(record("P4", "", calls[:1]), path) == ("tNew", "first_listed")


def test_layer946_is_measured_pass_or_a_parser_lift() -> None:
    assert pr.layer946({"outcome_original": "FAIL", "lift_kind": "parser-bug"})
    assert not pr.layer946({"outcome_original": "FAIL", "lift_kind": "deployment-artefact"})
    assert pr.layer946({"outcome_original": "PASS", "lift_kind": None})
    assert pr.layer946({"outcome": "PASS"})


def test_a_run_dir_with_sidecars_and_another_copy_of_the_parsers(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    rec = record("A1", "tagged=5", [])
    (run / f"{LLM}__A1.jsonl").write_text(json.dumps(rec) + "\n")
    side = {**rec, "outcome_original": "FAIL", "lift_kind": "parser-bug"}
    (run / f"{LLM}__A1.rescored.jsonl").write_text(json.dumps(side) + "\n")
    assert [r["outcome_original"] for r in pr.iter_records(run)] == ["FAIL"]
    helpers = tmp_path / "helpers.py"
    helpers.write_text(
        "from benchmark.oracles._helpers import *  # noqa\n"
        "def extract_int(text, key):\n    return 4\n"
    )
    out = tmp_path / "out"
    assert pr.main(["--run-dir", str(run), "--out", str(out), "--helpers", str(helpers)]) == 0
    row = json.loads((out / "replay.jsonl").read_text().splitlines()[0])
    assert row["port_pass"] and row["agrees_946"]
    assert row["port_pass_other_helpers"] is False  # read 4 with the other parser
    assert "agrees with PPAM's layer on 1 of 1" in (out / "replay.md").read_text()
    # the module's own parsers are back
    assert pr.po.extract_int("tagged=5", "tagged") == 5
