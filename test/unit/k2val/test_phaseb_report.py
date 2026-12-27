"""Phase B's report and record check (`benchmark.k2val.phaseb`), over fake records. No
network, no model."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from benchmark.k2val import phaseb, ppam_report, run

SNAP = phaseb.SNAPSHOT_COMMIT
MAST = phaseb.MASTER_COMMIT
ROUND = "f4d6b5842f15ba31aed49528dea98ded902c228e"
OTHER = "1" * 40


def rec(
    config: str,
    sid: str,
    ix: int,
    outcome: str,
    commit: str | None,
    *,
    corrected: bool | None = None,
    answer: str = "x",
    reading: dict | None = None,
    started_at: float | None = None,
    tag: str | None = None,
) -> dict:
    """One stored trial. `corrected` is what the corrected layer will say (the readers are patched
    below: fake records carry no oracle context to read again)."""
    row = {
        "run_id": "r",
        "llm_name": config,
        "scenario_id": sid,
        "trial_ix": ix,
        "trial_id": f"{config}-{sid}-{ix}-{tag or (commit or 'b1')[:6]}",
        "outcome": outcome,
        "final_answer": answer,
        "oracle_federation_pass": None,
        "server_under_test": {"commit": commit} if commit else None,
        "_corrected": corrected,
    }
    if reading:
        row["answer_reading"] = reading
    if started_at is not None:
        row["started_at"] = started_at
    return row


def put(root: Path, run_id: str, rows: list[dict], meta: dict | None = None) -> Path:
    d = root / run_id
    d.mkdir(parents=True)
    by_file: dict[str, list[dict]] = {}
    for r in rows:
        by_file.setdefault(f"{r['llm_name']}__{r['scenario_id']}.jsonl", []).append(r)
    for name, lines in by_file.items():
        (d / name).write_text("".join(json.dumps(r) + "\n" for r in lines))
    if meta is not None:
        (d / "run.json").write_text(json.dumps(meta))
    return d


TREE = "8" * 40
ROUNDS = {1: TREE}  # round 1's server is the `onedata_mcp/` tree the fake records say


def build(root: Path, configs: list[str], classified: dict, rounds: dict | None = None) -> str:
    return phaseb.build(root, configs, classified, ROUNDS if rounds is None else rounds)


def collect(root: Path, config: str, classified: dict, rounds: dict | None = None) -> dict:
    return phaseb.collect(root, config, classified, ROUNDS if rounds is None else rounds)


def passes(
    *commits: str, dirty: bool = False, checkout: bool = False, trees: tuple[str, ...] = ()
) -> dict:
    ps = [
        {
            "started_at": float(i),
            "harness": {"commit": c, "dirty": dirty},
            "server_under_test": {"commit": c} if checkout else None,
            "in_process_server": {
                "kind": "in_process",
                "commit": c,
                "onedata_mcp_tree": trees[i] if trees else TREE,
                "dirty": dirty,
            },
        }
        for i, c in enumerate(commits)
    ]
    return {**ps[-1], "passes": ps}


def without_in_process_record(meta: dict) -> dict:
    meta["passes"][0]["in_process_server"] = None
    return {**meta, "in_process_server": None}


@pytest.fixture(autouse=True)
def corrected_from_the_record(monkeypatch) -> None:
    """The corrected layer reads a stored trial's oracle context again; a fake record has none."""
    monkeypatch.setattr(ppam_report, "corrected_pass", lambda row, **kw: row.get("_corrected"))


def cells(out: str, start: str) -> list[str]:
    line = next(x for x in out.splitlines() if x.startswith(start))
    return [c.strip() for c in line.strip("|").split("|")]


def three_arms(root: Path) -> None:
    """glm: PP-D2 and PP-P4, four trials each, on the three servers (the master directory also
    holds one record that names the snapshot's server)."""
    snap = [
        *(
            rec("glm", "PP-D2", i, o, SNAP, corrected=o == "PASS")
            for i, o in enumerate(["PASS", "PASS", "FAIL", "FAIL"])
        ),
        *(
            rec("glm", "PP-P4", i, o, SNAP, corrected=c)
            for i, (o, c) in enumerate(
                [("FAIL", False), ("FAIL", True), ("PASS", True), ("FAIL", False)]
            )
        ),
    ]
    mast = [
        *(
            rec("glm", "PP-D2", i, o, MAST, corrected=o == "PASS")
            for i, o in enumerate(["PASS", "FAIL", "FAIL", "FAIL"])
        ),
        *(
            rec("glm", "PP-P4", i, o, MAST, corrected=c)
            for i, (o, c) in enumerate(
                [("FAIL", True), ("FAIL", True), ("FAIL", False), ("FAIL", False)]
            )
        ),
        rec("glm", "PP-A1", 0, "PASS", SNAP, corrected=True),  # the master directory's stray
    ]
    b1 = [
        *(
            rec("glm", "PP-D2", i, o, None, corrected=o == "PASS")
            for i, o in enumerate(["PASS", "PASS", "PASS", "FAIL"])
        ),
        *(
            rec("glm", "PP-P4", i, o, None, corrected=c)
            for i, (o, c) in enumerate(
                [("PASS", True), ("FAIL", True), ("FAIL", True), ("PASS", True)]
            )
        ),
    ]
    put(root, "ppam-snapshot-glm", snap)
    put(root, "ppam-master-glm", mast)
    put(root, "ppam-b1-glm", b1, passes(ROUND))


def test_the_three_arms_side_by_side_in_ppams_layers_and_the_corrected_one(tmp_path: Path) -> None:
    three_arms(tmp_path)
    out = build(tmp_path, ["glm"], {})
    # the summary: PPAM's last layer (+ deployment lift) then the corrected + deployment lift,
    # for snapshot, master, b1 and the two differences
    row = cells(out, "| glm |")
    assert row[1:11] == ["3/8", "1/8", "5/8", "+2", "+4", "4/8", "3/8", "7/8", "+3", "+4"]
    # the layers of the config, per arm; the improved server's difference to each phase-A arm
    snap_row = cells(out, "| snapshot (PPAM's server) | ppam-snapshot-glm")
    assert snap_row[1:4] == ["ppam-snapshot-glm", SNAP[:10], "8"]
    assert snap_row[6:12] == ["3/8", "3/8", "3/8", "3/8", "4/8", "4/8"]
    b1_row = cells(out, "| b1 (the improved server) | ppam-b1-glm")
    assert b1_row[2] == f"in-process {ROUND[:10]}, onedata_mcp/ {'8' * 10}"
    assert b1_row[6:12] == ["5/8", "5/8", "5/8", "5/8", "7/8", "7/8"]
    assert cells(out, "| b1 - master |")[6:12] == ["+4"] * 6
    assert cells(out, "| b1 - snapshot |")[6:12] == ["+2", "+2", "+2", "+2", "+3", "+3"]
    # per scenario, PPAM's layers: as measured / + reader fixes / + deployment lift, then the
    # change against the snapshot and the master in the last
    d2 = cells(out, "| PP-D2 ")
    assert d2[1:] == ["2 / 2 / 2 of 4", "1 / 1 / 1 of 4", "3 / 3 / 3 of 4", "+1", "+2"]
    # ... and the corrected layer's
    corrected = [x for x in out.splitlines() if x.startswith("| PP-D2 ")][1]
    assert [c.strip() for c in corrected.strip("|").split("|")][1:] == [
        "2 / 2 of 4",
        "1 / 1 of 4",
        "3 / 3 of 4",
        "+1",
        "+2",
    ]
    # a scenario an arm has no trial of is "-", never 0 of 0
    assert cells(out, "| PP-A1 ")[1:3] == ["-", "-"]


def test_p4_as_measured_beside_corrected_for_each_arm(tmp_path: Path) -> None:
    three_arms(tmp_path)
    out = build(tmp_path, ["glm"], {})
    p4 = out[out.index("### P4") :]
    # trials, as measured, deterministic (PPAM's oracle), corrected, corrected - deterministic
    assert cells(p4, "| snapshot (PPAM's server)")[1:] == ["4", "1/4", "1/4", "2/4", "+1"]
    assert cells(p4, "| master (c5a47c4)")[1:] == ["4", "0/4", "0/4", "2/4", "+2"]
    assert cells(p4, "| b1 (the improved server)")[1:] == ["4", "2/4", "2/4", "4/4", "+2"]


def test_a_record_that_names_another_server_is_left_out_and_listed(tmp_path: Path) -> None:
    three_arms(tmp_path)
    out = build(tmp_path, ["glm"], {})
    assert "MISLABELLED: 1 record(s) of ppam-master-glm name another server (snapshot)" in out
    # it is in no arm: the master has its 8 trials, not 9
    assert cells(out, "| master (c5a47c4) | ppam-master-glm")[3] == "8"
    assert cells(out, "| PP-A1 ")[1] == "-"  # the stray was PP-A1's only record
    arms = collect(tmp_path, "glm", {})
    assert arms["snapshot"].total() == 8 and arms["master"].total() == 8


def test_a_missing_b1_arm_shows_as_not_run(tmp_path: Path) -> None:
    put(tmp_path, "ppam-snapshot-glm", [rec("glm", "PP-D2", 0, "PASS", SNAP)])
    put(tmp_path, "ppam-master-glm", [rec("glm", "PP-D2", 0, "FAIL", MAST)])
    out = build(tmp_path, ["glm"], {})
    assert "| b1 (the improved server) | not run |" in out
    assert cells(out, "| b1 - master |")[6:12] == ["-"] * 6
    assert cells(out, "| glm |")[3] == "-"


def test_the_hpc_configs_are_read_from_the_runs_phase_a_shared(tmp_path: Path) -> None:
    for name, commit in (("snapshot", SNAP), ("master", MAST)):
        rows = [rec(c, "PP-D2", i, "PASS", commit) for c in ("qwen4", "nanbeige") for i in range(2)]
        put(tmp_path, f"ppam-{name}-newmodels", rows)
    put(tmp_path, "ppam-b1-qwen4", [rec("qwen4", "PP-D2", 0, "PASS", None)], passes(ROUND))
    out = build(tmp_path, phaseb.round_configs(tmp_path, [1]), {})
    assert phaseb.round_configs(tmp_path, [1]) == ["qwen4"]
    # the config's own records only: two of the four in the shared directory
    assert cells(out, "| snapshot (PPAM's server) | ppam-snapshot-newmodels")[3] == "2"
    assert cells(out, "| b1 (the improved server) | ppam-b1-qwen4")[3] == "1"


def test_a_run_made_of_mixed_passes_or_not_in_process_is_flagged(tmp_path: Path) -> None:
    rows = [rec("glm", "PP-D2", 0, "PASS", None)]
    put(tmp_path, "ppam-b1-glm", rows, passes(ROUND, OTHER))
    out = build(tmp_path, ["glm"], {})
    assert f"MIXED PASSES: harness commits {ROUND[:10]}, {OTHER[:10]}" in out
    assert f"in-process {ROUND[:10]}+{OTHER[:10]}" in out
    put(
        tmp_path,
        "ppam-b1-gemma",
        [rec("gemma", "PP-D2", 0, "PASS", None)],
        passes(ROUND, checkout=True, dirty=True),
    )
    out = build(tmp_path, ["gemma"], {})
    assert "ran against a server checkout, not in process" in out
    assert "ran with a dirty harness" in out


def test_open_needs_review_and_the_judged_count_show_per_arm(tmp_path: Path) -> None:
    rows = [
        rec("glm", "PP-D2", 0, "NEEDS_REVIEW", None),
        rec("glm", "PP-D2", 1, "PASS", None),
        rec("glm", "PP-D2", 2, "NO_RESULT", None),
    ]
    put(tmp_path, "ppam-b1-glm", rows, passes(ROUND))
    out = build(tmp_path, ["glm"], {})
    b1 = cells(out, "| b1 (the improved server) | ppam-b1-glm")
    assert b1[3:6] == ["3", "2", "1"]  # trials, judged, NEEDS_REVIEW open
    assert "Open NEEDS_REVIEW (1)" in out and "glm-PP-D2-0-b1" in out
    # a hand classification closes it
    closed = build(tmp_path, ["glm"], {"glm-PP-D2-0-b1": {"layer": "reader", "outcome": "PASS"}})
    assert "Open NEEDS_REVIEW" not in closed


def test_the_cli_reads_the_roots_round_configs_and_merges_the_classification_files(
    tmp_path: Path, capsys
) -> None:
    three_arms(tmp_path)
    (tmp_path / "a.json").write_text(json.dumps({"x": {"layer": "tool"}}))
    (tmp_path / "b.json").write_text(json.dumps({"y": {"layer": "tool"}}))
    out_file = tmp_path / "report.md"
    rc = phaseb.main(
        [
            "report",
            "--root",
            str(tmp_path),
            "--tree",
            f"1={TREE}",
            "--classified",
            str(tmp_path / "a.json"),
            "--classified",
            str(tmp_path / "b.json"),
            "--out",
            str(out_file),
        ]
    )
    assert rc == 0 and "## glm" in out_file.read_text()
    assert phaseb._merge_classified(
        [str(tmp_path / "a.json"), str(tmp_path / "b.json")]
    ).keys() == {"x", "y"}
    assert phaseb.main(["report", "--root", str(tmp_path / "empty-root")]) == 0
    assert "No config" in capsys.readouterr().out


# --- the record check -------------------------------------------------------------------------


def test_the_check_accepts_an_in_process_run_on_the_tree_and_the_last_pass_at_the_commit(
    tmp_path: Path,
) -> None:
    d = put(tmp_path, "ppam-b1-glm", [], passes(ROUND, ROUND))
    ok, lines = phaseb.check_record(d, ROUND, TREE)
    assert ok and "2 pass(es), in process, onedata_mcp/ tree 888888888888" in lines[0]
    assert "the last at f4d6b5842f15" in lines[0]
    assert phaseb.check_record(d, ROUND[:12], TREE)[0]  # an abbreviated commit
    assert phaseb.check_record(d, None, TREE)[0]  # before a resume: no commit asked


# --- a harness fix between a run and its resume: a harness-only change, recorded and confirmed ---


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
         "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip


class History:
    """A throwaway harness history: `root`, then the round's commit (`round`), then a harness
    fix on it (`fix`), a dependency change on that (`dep`), and a harness change off `root` that
    does not descend from the round's commit (`side`). onedata_mcp/ is one tree throughout."""

    def __init__(self, tmp: Path) -> None:
        self.repo = tmp / "harness"
        (self.repo / "onedata_mcp").mkdir(parents=True)
        (self.repo / "onedata_mcp" / "a.py").write_text("x = 1\n")
        (self.repo / "pyproject.toml").write_text("[project]\nname = 'x'\n")
        git(self.repo, "init", "-q")
        self.root = self._commit("root", "harness.txt", "0")
        self.round = self._commit("round", "harness.txt", "1")
        self.fix = self._commit("fix", "harness.txt", "2")
        self.dep = self._commit("dep", "pyproject.toml", "[project]\nname = 'y'\n")
        git(self.repo, "checkout", "-q", self.root)
        self.side = self._commit("side", "harness.txt", "3")
        self.tree = git(self.repo, "rev-parse", f"{self.round}:onedata_mcp")

    def _commit(self, message: str, path: str, text: str) -> str:
        (self.repo / path).write_text(text)
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", message)
        return git(self.repo, "rev-parse", "HEAD")

    def meta(self, *commits: str, marked: tuple[int, ...] = (), base: str | None = None) -> dict:
        """The passes at these commits, the passes at `marked` (indexes) carrying the change the
        harness records from `base` (default the round's commit), as `run --harness-base` does."""
        meta = passes(*commits, trees=tuple(self.tree for _ in commits))
        for ix in marked:
            meta["passes"][ix]["harness_change"] = run.harness_change(
                base or self.round, commits[ix], self.repo
            )
        return meta


@pytest.fixture
def history(tmp_path: Path) -> History:
    return History(tmp_path)


def test_a_resume_after_a_harness_fix_is_fine_as_a_recorded_harness_only_change(
    tmp_path: Path, history: History
) -> None:
    """The round's runs resume from a harness fix: the earlier pass is at the round's commit, the
    pass just run at a commit that descends from it with onedata_mcp/ and the dependencies
    unchanged, and it says so; only the pass just run must be at the commit."""
    h = history
    d = put(tmp_path, "ppam-b1-glm", [], h.meta(h.round, h.fix, marked=(1,)))
    ok, lines = phaseb.check_record(d, h.fix, h.tree, h.round, repo=h.repo)
    assert ok, lines
    assert f"harness-only change(s) from the round's {h.round[:12]}: {h.fix[:12]}" in lines[0]
    assert phaseb.check_record(d, None, h.tree, h.round, repo=h.repo)[0]  # the pre-resume check
    assert phaseb.check_record(d, h.fix, h.tree, repo=h.repo)[0]  # base: the first pass's
    assert not phaseb.check_record(d, h.round, h.tree, h.round, repo=h.repo)[0]  # last not at it
    # a later pass back at the round's commit is the round's server too
    back = put(tmp_path, "ppam-b1-gemma", [], h.meta(h.round, h.fix, h.round, marked=(1,)))
    assert phaseb.check_record(back, h.round, h.tree, h.round, repo=h.repo)[0]


@pytest.mark.parametrize(
    ("case", "why"),
    [
        ("not recorded", "records no harness-only change from it"),
        ("recorded from another base", "records no harness-only change from it"),
        ("a dependency changed", "changes the server against"),
        ("off the round's line", "does not descend from"),
    ],
)
def test_a_pass_at_another_commit_that_is_no_recorded_harness_only_change_fails(
    tmp_path: Path, history: History, case: str, why: str
) -> None:
    h = history
    if case == "not recorded":
        meta = h.meta(h.round, h.fix)
    elif case == "recorded from another base":
        meta = h.meta(h.round, h.fix, marked=(1,), base=h.root)
    else:  # a forged claim: the pass says harness-only, git says otherwise
        at = h.dep if case == "a dependency changed" else h.side
        meta = h.meta(h.round, at)
        meta["passes"][1]["harness_change"] = {"from": h.round, "to": at, "harness_only": True}
    d = put(tmp_path, "ppam-b1-glm", [], meta)
    ok, lines = phaseb.check_record(d, None, h.tree, h.round, repo=h.repo)
    assert not ok and any(why in line for line in lines), lines
    if case == "a dependency changed":
        assert any("pyproject.toml" in line for line in lines), lines


def test_the_report_notes_a_recorded_harness_only_change_and_flags_any_other(
    tmp_path: Path, history: History
) -> None:
    h = history
    rows = [rec("glm", "PP-D2", 0, "PASS", None)]
    put(tmp_path, "ppam-b1-glm", rows, h.meta(h.round, h.fix, marked=(1,)))
    out = build(tmp_path, ["glm"], {}, {1: h.tree})
    assert "harness-only change between passes (the same onedata_mcp/ tree): " in out
    assert f"{h.round[:10]} -> {h.fix[:10]}" in out and "MIXED PASSES" not in out
    put(tmp_path, "ppam-b1-gemma", [rec("gemma", "PP-D2", 0, "PASS", None)], h.meta(h.round, h.fix))
    assert "MIXED PASSES: harness commits" in build(tmp_path, ["gemma"], {}, {1: h.tree})


def test_the_harness_records_how_it_differs_from_the_rounds_commit(history: History) -> None:
    h = history
    same = run.harness_change(h.round, h.round, h.repo)
    assert same is not None and same["harness_only"] and same["from"] == same["to"] == h.round
    fix = run.harness_change(h.round[:12], h.fix, h.repo)
    assert fix == {
        "from": h.round,
        "to": h.fix,
        "descends": True,
        "server_paths_changed": [],
        "harness_only": True,
    }
    dep = run.harness_change(h.round, h.dep, h.repo)
    assert dep is not None and dep["server_paths_changed"] == ["pyproject.toml"]
    assert not dep["harness_only"]
    side = run.harness_change(h.round, h.side, h.repo)
    assert side is not None and not side["descends"] and not side["harness_only"]
    assert run.harness_change("0" * 40, h.fix, h.repo) is None  # no such commit


@pytest.mark.parametrize(
    ("at", "dirty", "why"),
    [
        ("round", False, None),
        ("fix", False, None),
        ("fix", True, "the harness checkout has changes"),
        ("dep", False, "changes the server against the round's commit"),
        ("side", False, "does not descend from the round's commit"),
    ],
)
def test_a_run_given_the_rounds_commit_starts_only_as_a_harness_only_change(
    history: History, at: str, dirty: bool, why: str | None
) -> None:
    h = history
    harness = {"commit": getattr(h, at), "dirty": dirty}
    change, problem = run.harness_base_problem(h.round, harness, h.repo)
    if why is None:
        assert problem is None and change is not None and change["harness_only"]
    else:
        assert problem is not None and why in problem


def test_a_resumed_runs_passes_keep_each_harness_change() -> None:
    first = {"started_at": 1.0, "harness": {"commit": "a"}, "in_process_server": {}}
    change = {"from": "a", "to": "b", "harness_only": True}
    new = {"started_at": 2.0, "harness": {"commit": "b"}, "harness_change": change}
    merged = run._merge_meta(first, new)
    assert [p.get("harness_change") for p in merged["passes"]] == [None, change]


@pytest.mark.parametrize(
    ("meta", "commit", "why"),
    [
        (passes(ROUND, OTHER), ROUND, "pass 2 of 2: harness commit 111111111111, not f4d6b5842f15"),
        (
            passes(ROUND, trees=("7" * 40,)),
            ROUND,
            "tree 777777777777, not the round's 888888888888",
        ),
        (
            passes(ROUND, ROUND, trees=("7" * 40, TREE)),
            ROUND,
            "pass 1 of 2: onedata_mcp/ tree 777777777777",
        ),
        (passes(ROUND, checkout=True), ROUND, "ran against a server checkout, not in process"),
        (passes(ROUND, dirty=True), ROUND, "the harness had changes"),
        (without_in_process_record(passes(ROUND)), ROUND, "no in_process_server record"),
    ],
)
def test_the_check_names_what_makes_a_run_not_a_round_1_run(
    tmp_path: Path, meta, commit, why
) -> None:
    d = put(tmp_path, "ppam-b1-glm", [], meta)
    ok, lines = phaseb.check_record(d, commit, TREE)
    assert not ok and any(why in line for line in lines), lines


def test_the_check_fails_without_a_run_json(tmp_path: Path) -> None:
    (tmp_path / "ppam-b1-glm").mkdir()
    ok, lines = phaseb.check_record(tmp_path / "ppam-b1-glm", ROUND)
    assert not ok and "no readable run.json" in lines[0]
    run_dir = str(tmp_path / "ppam-b1-glm")
    assert phaseb.main(["check", "--run-dir", run_dir, "--commit", ROUND]) == 1
    put(tmp_path, "ppam-b1-gemma", [], passes(ROUND))
    good = str(tmp_path / "ppam-b1-gemma")
    assert phaseb.main(["check", "--run-dir", good, "--commit", ROUND, "--tree", TREE]) == 0
    assert phaseb.main(["check", "--run-dir", good, "--tree", "1" * 40]) == 1


def test_a_partial_b1_arm_marks_its_differences_and_a_missing_one_has_none(tmp_path: Path) -> None:
    put(tmp_path, "ppam-snapshot-glm", [rec("glm", "PP-D2", i, "FAIL", SNAP) for i in range(4)])
    put(tmp_path, "ppam-master-glm", [rec("glm", "PP-D2", i, "PASS", MAST) for i in range(4)])
    put(tmp_path, "ppam-b1-glm", [rec("glm", "PP-D2", 0, "PASS", None)], passes(ROUND))
    out = build(tmp_path, ["glm"], {})
    assert cells(out, "| b1 - master |")[6:12] == ["-3*"] * 4 + ["0*", "0*"]
    assert cells(out, "| b1 - snapshot |")[6:12] == ["+1*"] * 4 + ["0*", "0*"]
    assert cells(out, "| PP-D2 ")[4:] == ["+1*", "-3*"]
    assert "`*`: the two arms have different numbers of trials" in out
    # full arms: no mark
    full = tmp_path / "full"
    put(full, "ppam-snapshot-glm", [rec("glm", "PP-D2", i, "FAIL", SNAP) for i in range(2)])
    put(
        full, "ppam-b1-glm", [rec("glm", "PP-D2", i, "PASS", None) for i in range(2)], passes(ROUND)
    )
    assert "*" not in build(full, ["glm"], {}).replace("`*`", "")


def test_a_superseding_rerun_directory_is_flagged_as_not_read(tmp_path: Path) -> None:
    """Phase A's lost-session trials were superseded by runs of their own (design/21): the arm is
    as stored, and says so; another config's re-run is not its business."""
    put(tmp_path, "ppam-master-glm", [rec("glm", "PP-D4", 3, "FAIL", MAST)])
    put(tmp_path, "ppam-master-glm-d4rerun", [rec("glm", "PP-D4", 0, "PASS", MAST)])
    put(tmp_path, "ppam-master-deepseek-a5rerun", [rec("deepseek", "PP-A5", 0, "PASS", MAST)])
    out = build(tmp_path, ["glm"], {})
    assert "ppam-master-glm-d4rerun holds a re-run that supersedes a stored trial" in out
    assert "deepseek-a5rerun" not in out
    arms = collect(tmp_path, "glm", {})
    assert arms["master"].total() == 1  # as stored


# --- N rounds: snapshot, master, b1, b2, ... -----------------------------------------------------

TREE2 = "7" * 40  # round 2's server
ROUNDS2 = {1: TREE, 2: TREE2}
ROUND2_COMMIT = "2" * 40


def passes_at(*specs: tuple[str, str, float]) -> dict:
    """run.json of a run with one pass per (harness commit, onedata_mcp/ tree, started_at)."""
    ps = [
        {
            "started_at": at,
            "harness": {"commit": c, "dirty": False},
            "server_under_test": None,
            "in_process_server": {
                "kind": "in_process",
                "commit": c,
                "onedata_mcp_tree": tree,
                "dirty": False,
            },
        }
        for c, tree, at in specs
    ]
    return {**ps[-1], "passes": ps}


def two_rounds(root: Path) -> None:
    """glm on every server: PP-D2 (four trials) and PP-P4 (four), as three_arms has them, and round
    2's on a tree of its own."""
    three_arms(root)
    b2 = [
        *(
            rec("glm", "PP-D2", i, o, None, corrected=o == "PASS", tag="b2")
            for i, o in enumerate(["PASS", "PASS", "PASS", "PASS"])
        ),
        *(
            rec("glm", "PP-P4", i, o, None, corrected=c, tag="b2")
            for i, (o, c) in enumerate(
                [("PASS", True), ("PASS", True), ("FAIL", True), ("PASS", True)]
            )
        ),
    ]
    put(root, "ppam-b2-glm", b2, passes_at((ROUND2_COMMIT, TREE2, 5.0)))


def test_each_round_is_an_arm_with_its_own_columns_and_differences(tmp_path: Path) -> None:
    two_rounds(tmp_path)
    out = build(tmp_path, ["glm"], {}, ROUNDS2)
    assert out.startswith("# Phase B, rounds 1 and 2: each round's server against phase A")
    # the summary: PPAM's last layer for snapshot, master, b1, b2, then b1 and b2 against the
    # snapshot and the master and b2 against b1; the corrected layer the same
    head = next(x for x in out.splitlines() if x.startswith("| config |"))
    names = [c.strip() for c in head.strip("|").split("|")]
    assert names[:10] == [
        "config", "snapshot", "master", "b1", "b2",
        "b1 - snapshot", "b1 - master", "b2 - snapshot", "b2 - master", "b2 - b1",
    ]  # fmt: skip
    assert names[10].startswith("corrected: snapshot")
    assert names[19:] == ["Work done: snapshot", "master", "b1", "b2"]
    row = cells(out, "| glm |")
    assert row[1:10] == ["3/8", "1/8", "5/8", "7/8", "+2", "+4", "+4", "+6", "+2"]
    assert row[10:19] == ["4/8", "3/8", "7/8", "8/8", "+3", "+4", "+4", "+5", "+1"]
    # the layers' table: the arms, then each round's rows (b2 also against b1)
    assert cells(out, "| b2 (the improved server, batches 4 to 6) | ppam-b2-glm")[3:5] == ["8", "8"]
    assert cells(out, "| b2 - b1 |")[6:12] == ["+2", "+2", "+2", "+2", "+1", "+1"]
    assert cells(out, "| b2 - master |")[6:12] == ["+6", "+6", "+6", "+6", "+5", "+5"]
    assert cells(out, "| b2 - snapshot |")[6:12] == ["+4"] * 6
    # per scenario: a column per arm and per difference
    d2 = cells(out, "| PP-D2 ")
    assert d2[:4] == ["PP-D2 (D2)", "2 / 2 / 2 of 4", "1 / 1 / 1 of 4", "3 / 3 / 3 of 4"]
    assert d2[4:] == ["4 / 4 / 4 of 4", "+1", "+2", "+2", "+3", "+1"]
    # P4: one row per arm, round 2's included
    p4 = out[out.index("### P4") :]
    assert cells(p4, "| b2 (the improved server")[1:] == ["4", "3/4", "3/4", "4/4", "+1"]
    assert "b1 (the improved server)" in p4 and "master (c5a47c4)" in p4


def test_a_second_round_that_has_not_run_shows_as_not_run(tmp_path: Path) -> None:
    three_arms(tmp_path)
    out = build(tmp_path, ["glm"], {}, ROUNDS2)
    assert "| b2 (the improved server, batches 4 to 6) | not run |" in out
    assert cells(out, "| b2 - b1 |")[6:12] == ["-"] * 6
    assert cells(out, "| glm |")[4] == "-"


def test_an_in_process_record_is_in_the_arm_of_the_server_it_ran_on_not_its_directory(
    tmp_path: Path,
) -> None:
    """A run directory named for round 2 whose record says round 1's tree is round 1's evidence
    wherever it lies, and the reverse: the directory name finds the records, never labels them."""
    rows1 = [rec("glm", "PP-D2", i, "PASS", None, tag="x1") for i in range(2)]
    rows2 = [rec("glm", "PP-D2", i, "FAIL", None, tag="x2") for i in range(3)]
    put(tmp_path, "ppam-b1-glm", rows1, passes_at((ROUND, TREE2, 0.0)))  # named 1, ran on 2's
    put(tmp_path, "ppam-b2-glm", rows2, passes_at((ROUND2_COMMIT, TREE, 0.0)))  # named 2, on 1's
    arms = collect(tmp_path, "glm", {}, ROUNDS2)
    assert not arms["b1"].present and not arms["b2"].present
    assert any(
        "MISLABELLED: 2 record(s) of ppam-b1-glm" in f and "(b2)" in f for f in arms["b1"].flags
    )
    assert any(
        "MISLABELLED: 3 record(s) of ppam-b2-glm" in f and "(b1)" in f for f in arms["b2"].flags
    )
    # a directory of its own round's records, plus a stray from the other round's server
    put(tmp_path / "x", "ppam-b2-glm", [*rows2, rec("glm", "PP-D2", 9, "PASS", None, tag="s")],
        passes_at((ROUND2_COMMIT, TREE2, 0.0)))  # fmt: skip
    arms = collect(tmp_path / "x", "glm", {}, ROUNDS2)
    assert arms["b2"].total() == 4


def test_a_resumed_run_is_split_by_the_pass_that_wrote_each_record(tmp_path: Path) -> None:
    """One directory, a first pass on round 1's server and a resume on round 2's: each record is
    the arm of its own pass (by the time its trial started), and the other pass's are listed."""
    rows = [
        rec("glm", "PP-D2", 0, "PASS", None, started_at=10.0, tag="p1a"),
        rec("glm", "PP-D2", 1, "PASS", None, started_at=40.0, tag="p1b"),
        rec("glm", "PP-D2", 2, "FAIL", None, started_at=120.0, tag="p2a"),
        rec("glm", "PP-D2", 3, "FAIL", None, started_at=150.0, tag="p2b"),
        rec("glm", "PP-D2", 4, "FAIL", None, started_at=151.0, tag="p2c"),
    ]
    meta = passes_at((ROUND, TREE, 1.0), (ROUND2_COMMIT, TREE2, 100.0))
    put(tmp_path, "ppam-b2-glm", rows, meta)
    arms = collect(tmp_path, "glm", {}, ROUNDS2)
    assert arms["b2"].total() == 3 and arms["b1"].total() == 0
    assert any("MISLABELLED: 2 record(s) of ppam-b2-glm" in f for f in arms["b2"].flags)
    # a record from before the first pass was written (a clock that disagrees) falls back to the
    # trees the passes agree on, and with two trees there is none
    odd = rec("glm", "PP-D2", 5, "PASS", None, started_at=0.5, tag="odd")
    put(tmp_path / "y", "ppam-b2-glm", [odd], meta)
    assert collect(tmp_path / "y", "glm", {}, ROUNDS2)["b2"].total() == 0
    assert "in-process:unknown" in collect(tmp_path / "y", "glm", {}, ROUNDS2)["b2"].flags[0]


@pytest.mark.parametrize(
    ("case", "kind"),
    [
        ("no run.json", "in-process:unknown"),
        ("a pass records no server", "in-process:unknown"),
        ("a tree no round names", "in-process:1212121212"),
    ],
)
def test_an_in_process_record_the_run_cannot_place_is_in_no_rounds_arm(
    tmp_path: Path, case: str, kind: str
) -> None:
    rows = [rec("glm", "PP-D2", 0, "PASS", None)]
    if case == "no run.json":
        meta = None
    elif case == "a pass records no server":
        meta = passes_at((ROUND, TREE, 0.0))
        meta["passes"][0]["in_process_server"] = None
    else:
        meta = passes_at((ROUND, "12" * 20, 0.0))
    put(tmp_path, "ppam-b1-glm", rows, meta)
    arms = collect(tmp_path, "glm", {}, ROUNDS2)
    assert not arms["b1"].present
    assert any(kind in f for f in arms["b1"].flags), arms["b1"].flags


def test_a_round_whose_plan_names_no_tree_cannot_tell_its_records_and_says_how(
    tmp_path: Path,
) -> None:
    put(
        tmp_path,
        "ppam-b2-glm",
        [rec("glm", "PP-D2", 0, "PASS", None, tag="b2")],
        passes_at((ROUND2_COMMIT, TREE2, 0.0)),
    )
    arms = collect(tmp_path, "glm", {}, {1: TREE, 2: ""})
    assert not arms["b2"].present
    assert any("round 2's plan names no onedata_mcp/ tree" in f and "--tree 2=<tree>" in f
               for f in arms["b2"].flags)  # fmt: skip
    assert collect(tmp_path, "glm", {}, {1: TREE, 2: TREE2})["b2"].present  # given, it is placed
    assert collect(tmp_path, "glm", {}, {1: TREE, 2: TREE2[:12]})["b2"].present  # abbreviated too


def test_arm_of_record_by_server_checkout_commit_or_by_tree() -> None:
    arm = {TREE: "b1", TREE2: "b2"}
    ours = passes_at((ROUND, TREE2, 0.0))["passes"]
    assert phaseb.arm_of_record(rec("g", "PP-D2", 0, "PASS", SNAP)) == "snapshot"
    assert phaseb.arm_of_record(rec("g", "PP-D2", 0, "PASS", MAST)) == "master"
    assert phaseb.arm_of_record(rec("g", "PP-D2", 0, "PASS", OTHER)) == f"other:{OTHER[:10]}"
    assert phaseb.arm_of_record(rec("g", "PP-D2", 0, "PASS", None), ours, arm) == "b2"
    # a checkout's record never reads the run's trees; an in-process one with no passes has none
    assert phaseb.arm_of_record(rec("g", "PP-D2", 0, "PASS", SNAP), ours, arm) == "snapshot"
    assert phaseb.arm_of_record(rec("g", "PP-D2", 0, "PASS", None), (), arm) == "in-process:unknown"


def test_the_round_trees_come_from_the_plans_and_an_override_wins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plans = phaseb.plan_trees()
    assert plans[1] == "8406bc3cad5b603385c8e4a0af356bbb051d3bf7"
    assert plans[2] == "b0983a3977066fc287f7e4c68ef065c8da432d9f"  # batch 6's (design/26)
    assert phaseb.report_rounds([1, 2]) == {1: plans[1], 2: plans[2]}
    assert phaseb.report_rounds([2], {2: TREE2}) == {2: TREE2}
    assert phaseb.report_rounds([1], {1: TREE2}) == {1: TREE2}  # a round run on another server
    with pytest.raises(ValueError, match="rounds 1 and 2 name the same onedata_mcp/ tree"):
        phaseb.report_rounds([1, 2], {2: plans[1]})
    # a plan that names no tree yet (round 2's until batch 6): "" unless an override names one
    monkeypatch.setattr(phaseb, "plan_trees", lambda: {1: plans[1]})
    assert phaseb.report_rounds([1, 2]) == {1: plans[1], 2: ""}
    assert phaseb.report_rounds([2], {2: TREE2}) == {2: TREE2}


def test_the_cli_finds_the_rounds_under_the_root_and_takes_trees_for_them(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    two_rounds(tmp_path)
    assert phaseb.rounds_found(tmp_path) == [1, 2]
    assert phaseb.round_configs(tmp_path, [1, 2]) == ["glm"]
    assert (
        phaseb.round_configs(tmp_path, [2]) == ["glm"] and phaseb.round_configs(tmp_path, [3]) == []
    )
    args = ["report", "--root", str(tmp_path), "--tree", f"1={TREE}", "--tree", f"2={TREE2}"]
    assert phaseb.main(args) == 0
    out = capsys.readouterr().out
    assert "rounds 1 and 2" in out and "ppam-b2-glm" in out
    only2 = phaseb.main([*args, "--round", "2"])
    assert only2 == 0 and "round 2: the improved server" not in capsys.readouterr().err
    # with round 2's plan naming no tree (as before batch 6 filled it) and none given, the
    # report cannot place round 2 and says so
    monkeypatch.setattr(phaseb, "plan_trees", lambda: {1: TREE})
    assert phaseb.main(["report", "--root", str(tmp_path), "--tree", f"1={TREE}"]) == 0
    assert "round 2's plan names no onedata_mcp/ tree" in capsys.readouterr().out
    monkeypatch.undo()
    bad = phaseb.main(["report", "--root", str(tmp_path), "--tree", "two=abc"])
    assert bad == 2 and "--tree wants <round>=<tree>" in capsys.readouterr().err
    same = phaseb.main([*args, "--tree", f"2={TREE}"])
    assert same == 2 and "name the same onedata_mcp/ tree" in capsys.readouterr().err


def test_the_report_and_the_record_check_take_round_3_and_the_newest_configs(
    tmp_path: Path, capsys
) -> None:
    """With the plans' own trees: a new model has a snapshot arm and a b3 arm and no other, the
    rounds and configs are found under the root, and the record check passes on round 3's tree."""
    tree = phaseb.plan_trees()[3]
    for config in ("sonnet56", "qwen38"):
        put(tmp_path, f"ppam-snapshot-{config}", [rec(config, "PP-D2", 0, "FAIL", SNAP)])
        put(
            tmp_path,
            f"ppam-b3-{config}",
            [rec(config, "PP-D2", 0, "PASS", None)],
            passes(ROUND, trees=(tree,)),
        )
    assert phaseb.rounds_found(tmp_path) == [3]
    assert phaseb.round_configs(tmp_path, [3]) == ["qwen38", "sonnet56"]
    assert phaseb.main(["report", "--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# Phase B, round 3:")
    for config in ("sonnet56", "qwen38"):
        section = out[out.index(f"\n## {config}\n") :]
        title = "b3 (the simplified server, design/31 and design/32)"
        b3 = cells(section, f"| {title} | ppam-b3-{config}")
        assert b3[3] == "1" and b3[6] == "1/1"
        assert cells(section, "| snapshot (PPAM's server)")[6] == "0/1"
        assert cells(section, "| b3 - snapshot |")[6] == "+1"
    assert "MISLABELLED" not in out
    ok, lines = phaseb.check_record(tmp_path / "ppam-b3-qwen38", ROUND, tree)
    assert ok and f"onedata_mcp/ tree {tree[:12]}" in lines[0], lines
    assert not phaseb.check_record(tmp_path / "ppam-b3-qwen38", ROUND, TREE)[0]


def test_a_partial_second_round_marks_its_differences_against_the_first(tmp_path: Path) -> None:
    put(
        tmp_path,
        "ppam-b1-glm",
        [rec("glm", "PP-D2", i, "FAIL", None) for i in range(4)],
        passes(ROUND),
    )
    put(
        tmp_path,
        "ppam-b2-glm",
        [rec("glm", "PP-D2", 0, "PASS", None, tag="b2")],
        passes_at((ROUND2_COMMIT, TREE2, 0.0)),
    )
    out = build(tmp_path, ["glm"], {}, ROUNDS2)
    assert cells(out, "| b2 - b1 |")[6:12] == ["+1*"] * 4 + ["0*", "0*"]
    d2 = cells(out, "| PP-D2 ")
    assert d2[1:3] == ["-", "-"] and d2[-5:-1] == ["-"] * 4 and d2[-1] == "+1*"


def test_the_work_done_column_counts_the_unknown_apart(tmp_path: Path) -> None:
    """The score is the last column of a config's arm table and the last group of the summary; an
    arm with a trial the record cannot tell says so, and no difference is taken with it."""
    snap = [
        rec("glm", "PP-D2", i, "PASS" if c else "FAIL", SNAP, corrected=c)
        for i, c in enumerate([True, True, False])
    ]
    snap[1]["oracle_federation_pass"] = False
    # an A1 PASS of a record that keeps no context: whether the files were tagged is not known
    snap.append(rec("glm", "PP-A1", 0, "PASS", SNAP, corrected=True))
    b1 = [
        rec("glm", "PP-D2", i, "PASS" if c else "FAIL", None, corrected=c)
        for i, c in enumerate([True, True, True, False])
    ]
    put(tmp_path, "ppam-snapshot-glm", snap)
    put(tmp_path, "ppam-b1-glm", b1, passes(ROUND))
    out = build(tmp_path, ["glm"], {})
    head = next(x for x in out.splitlines() if x.startswith("| arm |"))
    assert head.endswith("| corrected + deployment lift | Work done |")
    assert cells(out, "| snapshot (PPAM's server) | ppam-snapshot-glm")[-1] == "1/4 (1 unknown)"
    assert cells(out, "| b1 (the improved server) | ppam-b1-glm")[-1] == "3/4"
    assert cells(out, "| b1 - snapshot |")[-1] == "?"
    assert cells(out, "| b1 - master |")[-1] == "-"
    assert cells(out, "| glm |")[-3:] == ["1/4 (1 unknown)", "-", "3/4"]
    assert out.count(ppam_report.WORK_DONE_NOTE) == 1
    # with nothing unknown the difference is a number
    (tmp_path / "ppam-snapshot-glm" / "glm__PP-A1.jsonl").unlink()
    known = build(tmp_path, ["glm"], {})
    assert cells(known, "| b1 - snapshot |")[-1] == "+2*"
