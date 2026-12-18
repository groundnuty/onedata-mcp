"""PPAM's three layers over a run of the PP scenarios (design/21, `ppam_report`). No network."""

from __future__ import annotations

import json
from pathlib import Path

from benchmark.k2val import ppam_report as rep


def row(ix: int, outcome: str, answer: str = "x", fed: bool | None = None, sid: str = "PP-D2"):
    return {
        "run_id": "ppam-master-glm",
        "llm_name": "glm",
        "scenario_id": sid,
        "trial_ix": ix,
        "trial_id": f"t{ix}",
        "outcome": outcome,
        "final_answer": answer,
        "oracle_federation_pass": fed,
    }


def test_the_three_layers_and_the_federation_axis(tmp_path: Path) -> None:
    run = tmp_path / "ppam-master-glm"
    run.mkdir()
    rows = [
        row(0, "PASS"),
        row(1, "PASS", fed=False, sid="PP-A2"),
        row(2, "FAIL", answer='<tool_call>{"name": "x"}</tool_call>'),
        row(3, "NEEDS_REVIEW"),
        {**row(4, "NEEDS_REVIEW"), "answer_reading": {"outcome_if": {"deterministic": "PASS"}}},
        row(5, "FAIL"),
    ]
    (run / "glm__PP-D2.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    classified = {"t3": {"layer": "reader", "outcome": "PASS"}}
    out = rep.build([run], classified)
    line = next(x for x in out.splitlines() if x.startswith("| ppam-master-glm / glm"))
    cells = [c.strip() for c in line.strip("|").split("|")]
    # trials, judged, deterministic, as measured, + reader, + deployment, open review, fed
    # diverged, both axes
    assert cells[2:] == ["6", "6", "3", "2", "3", "4", "1", "1", "1"]
    assert "t4: glm PP-D2" in out
    # the corrected table names the A5 and P3 count beside it (design/21, decision 5)
    assert "A5, P3: corrected PASS with no rule the federation can meet" in out
