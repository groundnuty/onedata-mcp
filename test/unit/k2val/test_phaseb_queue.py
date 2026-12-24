"""Phase B's run queue (`benchmark/k2val/phaseb_queue.sh`, design/23), round 1 first: round 1's
commands (`phaseb_round1_queue.sh`, the general script at round 1) print the dry runs they printed
before the queue was generalized (`golden/phaseb_round1_dry_run`), and round 2's plan is read the
same way. The dry-run tests read the commands it prints. The real-run tests put a stub `make` first
on PATH and run the script from a throwaway git checkout, so no model, federation or real `make`
is ever started."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
QUEUE = REPO / "benchmark/k2val/phaseb_round1_queue.sh"  # round 1's commands, unchanged
GENERAL = REPO / "benchmark/k2val/phaseb_queue.sh"
GOLDEN = Path(__file__).parent / "golden" / "phaseb_round1_dry_run"

PPAM_LANES = {
    "1": ["qwen36", "gemma", "glm", "deepseek", "deepseek41", "bielik"],
    "2": ["haiku-low", "sonnet-low", "sonnet-default", "agy-gemini-low"],
    "3": ["qwen4", "nanbeige", "inkling"],
}
RD4 = "RE,REn,REo,REp,V6,V7"
TRANSFERS = "ST4,ST4i,ST7"
SMOKE = "FA,FAi,LC,LCi,LCp,LCo,SR1i,SR1n,RC,RCi,RCp,ST4,ST4i,V4,V5"
# design/22, "Validation plan": run id, configs, scenarios, K, trials
VAL = [
    ("rd4-k8-sonnet-medium-glm", "sonnet-medium,glm", RD4, 8, 96),
    ("transfers-k8-sonnet-medium-glm", "sonnet-medium,glm", TRANSFERS, 8, 48),
    ("rd4-k8-haiku-low-deepseek", "haiku-low,deepseek", RD4, 8, 96),
    ("transfers-k8-haiku-low-deepseek", "haiku-low,deepseek", TRANSFERS, 8, 48),
    ("rd4-k8-gemma", "gemma", RD4, 8, 48),
    ("transfers-k8-gemma", "gemma", TRANSFERS, 8, 24),
    ("transfers-k8-bielik", "bielik", TRANSFERS, 8, 24),
    ("rd4-k8-qwen4-nanbeige-inkling", "qwen4,nanbeige,inkling", RD4, 8, 144),
    ("transfers-k8-qwen4-nanbeige-inkling", "qwen4,nanbeige,inkling", TRANSFERS, 8, 72),
    ("smoke-batch2-1", "haiku-low,gemma,nanbeige,inkling,bielik", SMOKE, 3, 225),
]
# the plan is read by whichever Python runs the tests: the queue's own default is `python3`
BASE_ENV = {"PATH": "/usr/bin:/bin", "VALFED_HOME": "/v", "PHASEB_PYTHON": sys.executable}


def queue(*args: str, env: dict[str, str] | None = None, cwd: Path = REPO, script: Path = QUEUE):
    return subprocess.run(
        ["bash", str(script), *args],
        capture_output=True,
        text=True,
        cwd=cwd,
        env={**BASE_ENV, **(env or {})},
        check=False,
    )


def parse(text: str) -> dict[str, dict]:
    """The dry run as {lane: {"stage", "runs": [run]}}; a run is the `# run` comment and the make
    lines after it."""
    lanes: dict[str, dict] = {}
    lane = run = None
    for line in text.splitlines():
        if m := re.match(
            r"# lane (\w+) \(stage (\d)\): .*: (\d+) runs, (\d+) trials, about ([\d.]+) h$", line
        ):
            lane = lanes.setdefault(
                m[1], {"stage": int(m[2]), "runs": [], "trials": int(m[4]), "hours": float(m[5])}
            )
        elif m := re.match(r"# run (\S+): (\d+) trials, about ([\d.]+) h; locks: (.*)$", line):
            run = {
                "rid": m[1],
                "trials": int(m[2]),
                "hours": float(m[3]),
                "locks": m[4].split(),
                "scans": [],
            }
            lane["runs"].append(run)
        elif line.startswith("make k2val-scan "):
            run["scans"].append(line)
        elif line.startswith("make k2val "):
            args = dict(a.split("=", 1) for a in line.split()[2:])
            run.update(line=line, args=args, configs=args["K2VAL_MODELS"].split(","))
    return lanes


def dry(**env: str) -> dict[str, dict]:
    out = queue("--dry-run", env=env)
    assert out.returncode == 0, out.stderr
    return parse(out.stdout)


def dry_round(number: int | str, *args: str, **env: str) -> dict[str, dict]:
    out = queue("--round", str(number), "--dry-run", *args, env=env, script=GENERAL)
    assert out.returncode == 0, out.stderr
    return parse(out.stdout)


def assert_listing_cannot_overlap(lanes: dict[str, dict]) -> None:
    """The property, read from a dry run's listing: two runs that share a config or a run id are
    in one lane (a lane runs one at a time) or in different stages (stage 1, then the later one),
    each holds a lock on each of its configs and its run id, and the lanes of one stage share no
    config."""
    runs = [(name, lane["stage"], r) for name, lane in lanes.items() for r in lane["runs"]]
    assert len({r["rid"] for _, _, r in runs}) == len(runs)  # every run id once
    for _, _, r in runs:
        assert r["locks"] == sorted([*r["configs"], f"run-{r['rid']}"])
    by_stage: dict[int, list[tuple[str, set[str]]]] = defaultdict(list)
    for name, lane in lanes.items():
        by_stage[lane["stage"]].append((name, {c for r in lane["runs"] for c in r["configs"]}))
    for lanes_of_stage in by_stage.values():
        for i, (a, configs_a) in enumerate(lanes_of_stage):
            for b, configs_b in lanes_of_stage[i + 1 :]:
                assert not configs_a & configs_b, (a, b)  # a stage's lanes can run side by side
    for i, (lane_a, stage_a, a) in enumerate(runs):
        for lane_b, stage_b, b in runs[i + 1 :]:
            if set(a["configs"]) & set(b["configs"]):
                assert lane_a == lane_b or stage_a != stage_b, (a["rid"], b["rid"])


def test_the_dry_run_lists_stage_1s_three_lanes_then_the_validation_lane() -> None:
    lanes = dry()
    assert list(lanes) == ["1", "2", "3", "val"]
    assert [lanes[k]["stage"] for k in lanes] == [1, 1, 1, 2]
    for lane, configs in PPAM_LANES.items():
        runs = lanes[lane]["runs"]
        assert [r["rid"] for r in runs] == [f"ppam-b1-{c}" for c in configs]
        assert [r["configs"] for r in runs] == [[c] for c in configs]
        for r in runs:  # PPAM's 18 scenarios at K=8: 144 trials
            assert r["args"]["K2VAL_SCENARIOS"] == "PPAM" and r["args"]["K2VAL_K"] == "8"
            assert r["trials"] == 144
    assert PPAM_LANES["1"][0] == "qwen36"  # LLM Lab retires it on 2026-12-21


def test_every_command_serves_this_checkouts_own_code_whatever_the_environment_held() -> None:
    """The Makefile reads K2VAL_SERVER_CHECKOUT from the environment: each line empties it."""
    out = queue("--dry-run")
    lines = [x for x in out.stdout.splitlines() if x.startswith("make ")]
    assert len(lines) == 13 + 10 + 1  # 13 PPAM runs + 10 validation runs + agy's scan
    for line in lines:
        assert "K2VAL_SERVER_CHECKOUT= K2VAL_SERVER_PYTHON=" in line, line
        assert not re.search(r"K2VAL_SERVER_(CHECKOUT|PYTHON)=\S", line)
        assert "K2VAL_ARTEFACT_ROOT=/v/evidence/k2val" in line
    # a value left in the environment from phase A is refused, not served
    refused = queue("--dry-run", env={"K2VAL_SERVER_CHECKOUT": "/some/checkout"})
    assert refused.returncode == 2 and "in process" in refused.stderr
    assert queue("--dry-run", env={"K2VAL_SERVER_PYTHON": "/py"}).returncode == 2


def test_agy_is_scanned_against_this_server_right_before_its_run() -> None:
    out = queue("--dry-run", "--lane", "2").stdout.splitlines()
    scans = [i for i, x in enumerate(out) if x.startswith("make k2val-scan ")]
    assert len(scans) == 1 and "K2VAL_MODELS=agy-gemini-low" in out[scans[0]]
    assert "K2VAL_RID=ppam-b1-agy-gemini-low" in out[scans[0] + 1]
    assert out[scans[0]].endswith("K2VAL_SERVER_CHECKOUT= K2VAL_SERVER_PYTHON=")


def test_the_validation_lane_is_design_22s_batches_in_order() -> None:
    runs = dry()["val"]["runs"]
    assert [
        (
            r["rid"],
            ",".join(r["configs"]),
            r["args"]["K2VAL_SCENARIOS"],
            int(r["args"]["K2VAL_K"]),
            r["trials"],
        )
        for r in runs
    ] == VAL
    # scenarios x K x configs
    for r in runs:
        scenarios = r["args"]["K2VAL_SCENARIOS"].split(",")
        assert r["trials"] == len(scenarios) * int(r["args"]["K2VAL_K"]) * len(r["configs"])
    families = defaultdict(int)
    for r in runs:
        families[r["rid"].split("-k8")[0] if "-k8" in r["rid"] else "smoke"] += r["trials"]
    # rd4-k8: 6 x 8 x 8; transfers-k8: 3 x 8 x 8 and bielik's 24; smoke: 15 x 5 x 3
    assert dict(families) == {"rd4": 384, "transfers": 216, "smoke": 225}
    assert runs[-1]["rid"] == "smoke-batch2-1"  # the run that needs every lane's configs: last
    assert runs[-3]["rid"].startswith("rd4-k8-qwen4")  # the HPC batch after the others


def test_trial_counts_and_durations_per_lane_and_per_config() -> None:
    lanes = dry()
    assert {k: v["trials"] for k, v in lanes.items()} == {"1": 864, "2": 576, "3": 432, "val": 825}
    assert {k: v["hours"] for k, v in lanes.items()} == {"1": 10.5, "2": 6.3, "3": 6.1, "val": 15.2}
    for lane in lanes.values():  # the lane's hours are its runs' (to a tenth)
        assert lane["hours"] == pytest.approx(sum(r["hours"] for r in lane["runs"]), abs=0.5)
    per_config: dict[str, int] = defaultdict(int)
    for lane in lanes.values():
        for run in lane["runs"]:
            for c in run["configs"]:
                per_config[c] += run["trials"] // len(run["configs"])
    assert dict(per_config) == {
        "qwen36": 144, "gemma": 261, "glm": 216, "deepseek": 216, "deepseek41": 144, "bielik": 213,
        "haiku-low": 261, "sonnet-low": 144, "sonnet-default": 144, "agy-gemini-low": 144,
        "sonnet-medium": 72, "qwen4": 216, "nanbeige": 261, "inkling": 261,
    }  # fmt: skip
    assert sum(per_config.values()) == 864 + 576 + 432 + 825


def test_no_two_runs_of_one_config_or_run_id_can_overlap() -> None:
    """Read from the listing: a lane started early only waits, so the order never overlaps."""
    lanes = dry()
    assert_listing_cannot_overlap(lanes)
    # every PPAM config is in one PPAM lane, once
    ppam = [c for name in PPAM_LANES for r in lanes[name]["runs"] for c in r["configs"]]
    assert len(ppam) == len(set(ppam)) == 13
    # the validation lane reaches into the PPAM lanes and has the control's own config
    val_configs = {c for r in lanes["val"]["runs"] for c in r["configs"]}
    assert val_configs - set(ppam) == {"sonnet-medium"}


def test_configs_not_served_are_left_out_and_a_batch_keeps_its_run_id() -> None:
    lanes = dry(PHASEB_SKIP="qwen36,nanbeige,inkling")
    assert [r["configs"][0] for r in lanes["1"]["runs"]][0] == "gemma"
    assert [r["rid"] for r in lanes["3"]["runs"]] == ["ppam-b1-qwen4"]
    val = {r["rid"]: r for r in lanes["val"]["runs"]}
    # design/22: with the two down the smoke set keeps bielik; the batch's run id stays, so a
    # later start with the models served resumes it
    assert val["smoke-batch2-1"]["configs"] == ["haiku-low", "gemma", "bielik"]
    assert val["rd4-k8-qwen4-nanbeige-inkling"]["configs"] == ["qwen4"]
    gone = dry(PHASEB_SKIP="qwen4,nanbeige,inkling")
    assert gone["3"]["runs"] == []
    assert not [r for r in gone["val"]["runs"] if "qwen4" in r["rid"]]
    assert gone["val"]["runs"][-1]["configs"] == ["haiku-low", "gemma", "bielik"]


def test_the_eight_configs_of_transfers_k8_by_choice() -> None:
    val = dry(PHASEB_TRANSFERS_BIELIK="0")["val"]["runs"]
    assert "transfers-k8-bielik" not in [r["rid"] for r in val]
    assert sum(r["trials"] for r in val if r["rid"].startswith("transfers")) == 192


def test_a_run_with_a_record_is_resumed_and_no_other(tmp_path: Path) -> None:
    root = tmp_path / "evidence" / "k2val"
    (root / "ppam-b1-qwen36").mkdir(parents=True)
    (root / "ppam-b1-qwen36" / "run.json").write_text("{}")
    (root / "ppam-b1-gemma").mkdir()  # a directory without a record: started afresh
    out = queue("--dry-run", "--lane", "1", env={"VALFED_HOME": str(tmp_path)}).stdout
    resumed = [
        re.search(r"K2VAL_RID=(\S+)", x)[1] for x in out.splitlines() if "K2VAL_RESUME=1" in x
    ]
    assert resumed == ["ppam-b1-qwen36"]


def test_the_command_line_and_the_settings_are_checked() -> None:
    assert queue("--lane", "4").returncode == 2
    assert queue("--lane", "0").returncode == 2
    assert queue("--lane").returncode == 2
    assert queue("--dry-run", "--bogus").returncode == 2
    missing = queue("--dry-run", env={"VALFED_HOME": ""})
    assert missing.returncode != 0 and "VALFED_HOME" in missing.stderr
    for lane in ("1", "2", "3", "val"):
        out = queue("--dry-run", "--lane", lane)
        assert out.returncode == 0 and f"# lane {lane} " in out.stdout


def test_make_has_the_phase_b_targets() -> None:
    def make(*args: str) -> subprocess.CompletedProcess:
        # --no-print-directory: under `make test` (a parent make) the child adds directory lines
        return subprocess.run(
            ["make", "-n", "--no-print-directory", *args], capture_output=True, text=True, cwd=REPO
        )

    q = make("k2val-phaseb-queue", "K2VAL_QUEUE_LANE=val", "K2VAL_QUEUE_DRY_RUN=1")
    assert (
        q.returncode == 0
        and "phaseb_queue.sh --round 1" in q.stdout  # round 1 unless a round is named
        and "--lane val" in q.stdout
        and "--dry-run" in q.stdout
    )
    two = make("k2val-phaseb-queue", "PHASEB_ROUND=2")
    assert two.returncode == 0 and "phaseb_queue.sh --round 2" in two.stdout
    assert "--lane" not in two.stdout and "--dry-run" not in two.stdout
    check = make("k2val-phaseb-plan-check", "PHASEB_ROUNDS=1,2")
    assert check.returncode == 0 and "phaseb_plan.py check 1 2" in check.stdout
    every = make("k2val-phaseb-plan-check")
    assert every.returncode == 0 and every.stdout.strip().endswith("phaseb_plan.py check")
    r = make(
        "k2val-phaseb-report", "K2VAL_ARTEFACT_ROOT=/r", "PHASEB_CONFIGS=glm,gemma",
        "PPAM_CLASSIFIED=a.json b.json", "PHASEB_REPORT_OUT=o.md",
    )  # fmt: skip
    assert r.returncode == 0
    assert "phaseb report --root /r" in r.stdout and "--config glm,gemma" in r.stdout
    assert "--classified a.json --classified b.json" in r.stdout and "--out o.md" in r.stdout
    assert "--round" not in r.stdout and "--tree" not in r.stdout  # each found, its plan's tree
    rounds = make(
        "k2val-phaseb-report", "K2VAL_ARTEFACT_ROOT=/r", "PHASEB_ROUNDS=1,2",
        "PHASEB_TREES=2=abc 1=def",
    )  # fmt: skip
    assert "--round 1,2" in rounds.stdout and "--tree 2=abc --tree 1=def" in rounds.stdout
    c = make(
        "k2val-phaseb-check",
        "RID=x",
        "K2VAL_ARTEFACT_ROOT=/r",
        "PHASEB_COMMIT=abc",
        "PHASEB_TREE=t",
    )
    assert "phaseb check --run-dir /r/x" in c.stdout and "--commit abc --tree t" in c.stdout
    bare = make("k2val-phaseb-check", "RID=x", "PHASEB_COMMIT=")
    assert "--commit" not in bare.stdout and "--run-dir artefacts/k2val/x" in bare.stdout
    norid = subprocess.run(["make", "k2val-phaseb-check"], capture_output=True, cwd=REPO)
    assert norid.returncode != 0


# --- real runs, with a stub make in a throwaway checkout ---------------------------------------

STUB_MAKE = """#!/bin/sh
# a stand-in for `make`: logs what the queue asked for and takes STUB_SLEEP seconds a run
[ "$1" = "-s" ] && shift
target=$1; shift
rid=""; models=""
for a in "$@"; do
  case $a in
    K2VAL_RID=*) rid=${a#K2VAL_RID=} ;;
    K2VAL_MODELS=*) models=${a#K2VAL_MODELS=} ;;
    RID=*) rid=${a#RID=} ;;
  esac
done
case $target in
  k2val-phaseb-check)
    echo "CHECK $rid $*" >>"$STUB_LOG"
    if [ -n "${STUB_CHECK_FAIL:-}" ]; then echo "RECORD PROBLEM: stub"; exit 1; fi
    echo "record ok (stub)"; exit 0 ;;
  k2val|k2val-scan)
    echo "START $target $rid $models $(date +%s.%N) $*" >>"$STUB_LOG"
    sleep "${STUB_SLEEP:-0.2}"
    echo "END $target $rid $models $(date +%s.%N)" >>"$STUB_LOG"
    exit 0 ;;
  *) echo "STUB: unexpected target $target" >&2; exit 3 ;;
esac
"""


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
         "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip


class Harness:
    def __init__(self, tmp: Path) -> None:
        self.repo = tmp / "harness"
        (self.repo / "onedata_mcp").mkdir(parents=True)
        (self.repo / "onedata_mcp" / "a.py").write_text("x = 1\n")
        git(self.repo, "init", "-q")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "one")
        self.valfed = tmp / "valfed"
        self.root = self.valfed / "evidence" / "k2val"
        self.log = tmp / "stub.log"
        self.log.touch()
        stub = tmp / "bin"
        stub.mkdir()
        (stub / "make").write_text(STUB_MAKE)
        (stub / "make").chmod(0o755)
        self.config = tmp / "panel.toml"
        self.config.write_text("[run]\nartefact_root = 'x'\n")
        self.env = {
            "PATH": f"{stub}:/usr/bin:/bin",
            "VALFED_HOME": str(self.valfed),
            "K2VAL_CONFIG": str(self.config),
            "STUB_LOG": str(self.log),
            "PHASEB_SERVER_TREE": git(self.repo, "rev-parse", "HEAD:onedata_mcp"),
            "PHASEB_COMMIT": git(self.repo, "rev-parse", "HEAD"),
        }

    script = QUEUE  # round 1's; a test of another round sets GENERAL and says `--round N`

    def run(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        return queue(*args, env={**self.env, **env}, cwd=self.repo, script=self.script)

    def popen(self, *args: str, **env: str) -> subprocess.Popen:
        return subprocess.Popen(
            ["bash", str(self.script), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=self.repo,
            env={**BASE_ENV, **self.env, **env},
            start_new_session=True,
        )

    def calls(self, kind: str = "k2val") -> list[list[str]]:
        lines = self.log.read_text().splitlines()
        return [x.split() for x in lines if x.startswith(f"START {kind} ")]

    def intervals(self) -> dict[str, tuple[set[str], float, float]]:
        start: dict[str, tuple[set[str], float]] = {}
        out: dict[str, tuple[set[str], float, float]] = {}
        for line in self.log.read_text().splitlines():
            f = line.split()
            if f[0] == "START" and f[1] == "k2val":
                start[f[2]] = (set(f[3].split(",")), float(f[4]))
            elif f[0] == "END" and f[1] == "k2val":
                out[f[2]] = (*start[f[2]], float(f[4]))  # type: ignore[assignment]
        return out


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    if shutil.which("flock") is None:
        pytest.skip("flock (util-linux) is needed")
    return Harness(tmp_path)


def test_a_real_start_runs_a_lane_in_order_with_this_servers_arguments(harness: Harness) -> None:
    out = harness.run("--lane", "3")
    assert out.returncode == 0, out.stderr
    calls = harness.calls()
    assert [c[2] for c in calls] == ["ppam-b1-qwen4", "ppam-b1-nanbeige", "ppam-b1-inkling"]
    for c in calls:
        assert "K2VAL_SERVER_CHECKOUT=" in c and "K2VAL_SERVER_PYTHON=" in c
        assert not [a for a in c if re.match(r"K2VAL_SERVER_\w+=\S", a)]
        assert "K2VAL_RESUME=1" not in c
    # the record is read after each run (and not before a first one)
    assert harness.log.read_text().count("CHECK ") == 3
    pin = (harness.root / "ppam-queue" / "phaseb-round-1.commit").read_text().strip()
    assert pin == harness.env["PHASEB_COMMIT"]
    assert out.stdout.count("ppam-b1-") >= 9 and "RECORD MISMATCH" not in out.stdout
    # every run is given the pinned commit, and every record check checks against it
    assert all(f"K2VAL_HARNESS_BASE={pin}" in c for c in calls)
    checks = [x for x in harness.log.read_text().splitlines() if x.startswith("CHECK ")]
    assert checks and all(x.endswith(f"PHASEB_BASE={pin}") for x in checks)


def test_a_run_whose_record_is_not_in_process_at_the_commit_is_called_out(harness: Harness) -> None:
    out = harness.run("--lane", "3", STUB_CHECK_FAIL="1")
    assert out.stdout.count("RECORD MISMATCH") == 3 and "RECORD PROBLEM: stub" in out.stdout


def test_a_resumed_run_has_its_record_read_before_it_starts(harness: Harness) -> None:
    (harness.root / "ppam-b1-qwen4").mkdir(parents=True)
    (harness.root / "ppam-b1-qwen4" / "run.json").write_text("{}")
    out = harness.run("--lane", "3")
    assert "ppam-b1-qwen4" in out.stdout
    calls = {c[2]: c for c in harness.calls()}
    assert "K2VAL_RESUME=1" in calls["ppam-b1-qwen4"]
    assert "K2VAL_RESUME=1" not in calls["ppam-b1-nanbeige"]
    checks = [
        x for x in harness.log.read_text().splitlines() if x.startswith("CHECK ppam-b1-qwen4")
    ]
    assert len(checks) == 2  # before and after
    tree, head = harness.env["PHASEB_SERVER_TREE"], harness.env["PHASEB_COMMIT"]
    # before the resume: every pass on the round's server tree, no commit asked (a harness fix
    # between a run and its resume must not strand it); after: the pass just run at the commit
    assert f"PHASEB_COMMIT= PHASEB_TREE={tree}" in checks[0]
    assert f"PHASEB_COMMIT={head} PHASEB_TREE={tree}" in checks[1]
    refused = harness.run("--lane", "3", STUB_CHECK_FAIL="1")
    assert "ppam-b1-qwen4: REFUSED, an earlier pass of this run is not in process" in refused.stdout


@pytest.mark.parametrize(
    "spoil",
    [
        "no commit named",
        "another commit",
        "an unknown commit",
        "tracked change",
        "untracked server file",
        "another server",
    ],
)
def test_a_real_start_is_refused_unless_the_checkout_is_at_the_recorded_clean_commit(
    harness: Harness, spoil: str
) -> None:
    env: dict[str, str] = {}
    if spoil == "no commit named":
        env["PHASEB_COMMIT"] = ""
    elif spoil == "another commit":
        (harness.repo / "other.txt").write_text("y")
        git(harness.repo, "add", ".")
        git(harness.repo, "commit", "-q", "-m", "two")  # HEAD moves, PHASEB_COMMIT stays at "one"
    elif spoil == "an unknown commit":
        env["PHASEB_COMMIT"] = "0" * 40  # impossible
    elif spoil == "tracked change":
        (harness.repo / "onedata_mcp" / "a.py").write_text("x = 2\n")
    elif spoil == "untracked server file":
        (harness.repo / "onedata_mcp" / "new.py").write_text("y = 1\n")
    else:  # the round is defined on one onedata_mcp/ tree
        env["PHASEB_SERVER_TREE"] = "1" * 40
    out = harness.run("--lane", "3", **env)
    assert out.stdout.count("REFUSED") == 3, out.stdout
    assert harness.calls() == [] and harness.calls("k2val-scan") == []
    assert not (harness.root / "ppam-queue" / "phaseb-round-1.commit").exists()


def _commit(harness: Harness, path: str, text: str, message: str) -> str:
    (harness.repo / path).write_text(text)
    git(harness.repo, "add", ".")
    git(harness.repo, "commit", "-q", "-m", message)
    return git(harness.repo, "rev-parse", "HEAD")


def test_a_harness_only_change_from_the_pinned_commit_resumes_the_round(harness: Harness) -> None:
    """A harness fix between a run and its resume: HEAD descends from the pinned commit, with
    onedata_mcp/ and the dependencies unchanged. The round goes on at it, the pin file stays,
    and every run is given the pinned commit to check and record the change against."""
    pin_file = harness.root / "ppam-queue" / "phaseb-round-1.commit"
    assert harness.run("--lane", "3").returncode == 0
    first = harness.env["PHASEB_COMMIT"]
    second = _commit(harness, "harness.txt", "a harness fix", "two")
    before = len(harness.calls())
    out = harness.run("--lane", "1", PHASEB_COMMIT=second)
    assert "REFUSED" not in out.stdout, out.stdout
    assert out.stdout.count(f"HEAD {second[:12]} is a harness-only change from it") == 6
    calls = harness.calls()[before:]
    assert [c[2] for c in calls] == [f"ppam-b1-{c}" for c in PPAM_LANES["1"]]
    assert all(f"K2VAL_HARNESS_BASE={first}" in c for c in calls)
    assert pin_file.read_text().strip() == first  # never rewritten
    # a checkout at the pinned commit itself still runs (a lane started earlier at it goes on)
    git(harness.repo, "checkout", "-q", first)
    assert "REFUSED" not in harness.run("--lane", "2").stdout


@pytest.mark.parametrize("change", ["pyproject.toml", "uv.lock", ".python-version", "off the line"])
def test_one_server_per_round(harness: Harness, change: str) -> None:
    """Any other commit than the pinned one or a harness-only change from it is refused: a
    change to the dependencies, or a commit that does not descend from the pinned one."""
    assert harness.run("--lane", "3").returncode == 0
    first = harness.env["PHASEB_COMMIT"]
    if change == "off the line":
        git(harness.repo, "checkout", "-q", "--orphan", "other")
        second = _commit(harness, "harness.txt", "same server, another history", "other")
        why = "HEAD does not descend from it"
    else:
        second = _commit(harness, change, "a dependency change", "two")
        why = f"HEAD changes the server: {change}"
    before = len(harness.calls())
    out = harness.run("--lane", "1", PHASEB_COMMIT=second)
    expected = f"round 1 was started at {first[:12]}, and HEAD {second[:12]} is no harness-only "
    assert out.stdout.count(expected) == 6 and out.stdout.count(why) == 6, out.stdout
    assert len(harness.calls()) == before  # nothing ran
    (harness.root / "ppam-queue" / "phaseb-round-1.commit").unlink()  # the deliberate way
    assert harness.run("--lane", "3", PHASEB_COMMIT=second).stdout.count("REFUSED") == 0


def test_a_panel_config_that_names_a_server_checkout_is_refused(harness: Harness) -> None:
    harness.config.write_text("[run]\nx = 1\n\n[server]\ncheckout = '/somewhere'\n")
    out = harness.run("--lane", "3")
    assert out.returncode == 2 and "[server] table" in out.stderr and harness.calls() == []
    harness.config.unlink()
    assert harness.run("--lane", "3").returncode == 2


def test_hold_is_respected_before_a_run(harness: Harness) -> None:
    harness.valfed.mkdir(parents=True)
    (harness.valfed / "HOLD").write_text("")
    proc = harness.popen("--lane", "3")
    time.sleep(1.5)
    os.killpg(proc.pid, signal.SIGTERM)
    out = proc.communicate(timeout=10)[0]
    assert "HOLD present: waiting" in out and harness.calls() == []


def test_two_lanes_that_want_one_config_take_turns(harness: Harness) -> None:
    """glm is in lane 1's PPAM run and in lane val's first run: started together, one waits."""
    skip = "qwen36,gemma,deepseek,deepseek41,bielik"
    val = harness.popen(
        "--lane", "val", STUB_SLEEP="0.6", PHASEB_SKIP="qwen4,nanbeige,inkling,bielik"
    )
    time.sleep(0.3)
    one = harness.popen("--lane", "1", STUB_SLEEP="0.6", PHASEB_SKIP=skip)
    out_one = one.communicate(timeout=60)[0]
    val.communicate(timeout=60)
    assert "ppam-b1-glm: waiting, another run holds glm" in out_one
    iv = harness.intervals()
    assert iv["ppam-b1-glm"][1] >= iv["rd4-k8-sonnet-medium-glm"][2]  # after it, never during it
    assert_no_overlap(iv)


def assert_no_overlap(iv: dict[str, tuple[set[str], float, float]]) -> None:
    rids = list(iv)
    for i, a in enumerate(rids):
        for b in rids[i + 1 :]:
            if iv[a][0] & iv[b][0]:
                assert iv[a][2] <= iv[b][1] or iv[b][2] <= iv[a][1], (a, b, iv[a], iv[b])


def test_all_four_lanes_started_at_once_never_overlap_on_a_config(harness: Harness) -> None:
    procs = [
        harness.popen(),  # lanes 1 and 2
        harness.popen("--lane", "3"),
        harness.popen("--lane", "val"),
    ]
    outs = [p.communicate(timeout=240)[0] for p in procs]
    assert all(p.returncode == 0 for p in procs), outs
    iv = harness.intervals()
    assert len(iv) == 13 + 10  # every run of the four lanes ran, once
    assert_no_overlap(iv)
    assert "REFUSED" not in "".join(outs)


# --- round 1 is reproduced exactly: the dry runs of the queue before it took a round ------------

GOLDEN_RUNS = {
    "all": ([], {}),
    "lane1": (["--lane", "1"], {}),
    "lane2": (["--lane", "2"], {}),
    "lane3": (["--lane", "3"], {}),
    "laneval": (["--lane", "val"], {}),
    "skip1": ([], {"PHASEB_SKIP": "qwen36,nanbeige,inkling"}),
    "skip2": ([], {"PHASEB_SKIP": "qwen4,nanbeige,inkling"}),
    "nobielik": ([], {"PHASEB_TRANSFERS_BIELIK": "0"}),
    "commit": ([], {"PHASEB_COMMIT": "abc123"}),
    "misc": ([], {"PHASEB_SERVER_TREE": "1111", "PHASEB_SKIP": "agy-gemini-low"}),
}


@pytest.mark.parametrize("name", GOLDEN_RUNS)
@pytest.mark.parametrize("via", ["round 1's script", "the general script at round 1"])
def test_round_1_prints_the_dry_runs_it_printed_before_the_queue_took_a_round(
    name: str, via: str
) -> None:
    """The golden files are the dry runs of `phaseb_round1_queue.sh` at the commit before the
    plan files (design/23, "Round 1"), byte for byte: the lanes, the run ids, the commands, the
    trial counts and hours, the locks."""
    args, env = GOLDEN_RUNS[name]
    if via == "round 1's script":
        out = queue("--dry-run", *args, env=env)
    else:
        out = queue("--round", "1", "--dry-run", *args, env=env, script=GENERAL)
    assert out.returncode == 0, out.stderr
    assert out.stdout == (GOLDEN / f"{name}.txt").read_text()
    assert "onedata_mcp/ tree" not in out.stdout  # round 1's plan names its tree


def test_the_round_is_the_option_then_the_environment_then_1() -> None:
    def first_line(*args: str, **env: str) -> str:
        out = queue(*args, "--dry-run", env=env, script=GENERAL)
        assert out.returncode == 0, out.stderr
        return out.stdout.splitlines()[0]

    assert first_line().startswith("# phase B, round 1:")
    assert first_line(PHASEB_ROUND="2").startswith("# phase B, round 2:")
    assert first_line("--round", "2").startswith("# phase B, round 2:")
    assert first_line("--round", "1", PHASEB_ROUND="2").startswith("# phase B, round 1:")
    assert first_line("--round", "02").startswith("# phase B, round 2:")
    # round 1's own script is round 1 whatever the environment says
    shim = queue("--dry-run", env={"PHASEB_ROUND": "2"}).stdout
    assert shim.startswith("# phase B, round 1:")


@pytest.mark.parametrize(
    "args",
    [
        ["--round", "x"],  # a name, but no plan of it
        ["--round", "-1"],
        ["--round"],
        ["--round", ""],
        ["--round", "C"],  # a plan's name is lower case
        ["--round", "c d"],
        ["--round", "../c"],  # no path out of the plans' directory
        ["--round", "c;ls"],
        ["--round", "b2"],  # a name no plan can have: it is round 2's prefix
    ],
)
def test_a_round_that_is_no_number_or_plan_is_refused(args: list[str]) -> None:
    assert queue(*args, "--dry-run", script=GENERAL).returncode == 2


def test_a_round_with_no_plan_is_refused_and_the_rounds_with_one_are_named() -> None:
    for n in ("0", "9"):
        out = queue("--round", n, "--dry-run", script=GENERAL)
        assert out.returncode == 2 and f"no plan for round {n}" in out.stderr
        assert "rounds with a plan: 1, 2, 3, c" in out.stderr
    assert queue("--round", "9", env={"PHASEB_ROUND": "1"}, script=GENERAL).returncode == 2


def test_a_lane_a_round_does_not_have_is_refused_naming_its_lanes() -> None:
    out = queue("--round", "2", "--lane", "4", "--dry-run", script=GENERAL)
    assert out.returncode == 2 and "--lane must be 1, 2, 3 or val" in out.stderr
    assert queue("--round", "2", "--lane", "val", "--dry-run", script=GENERAL).returncode == 0


# --- round 2: PPAM's 18 for the configs served after 21 December, and the targeted runs ----------

ROUND2_PPAM = {
    "1": ["gemma", "glm", "deepseek", "deepseek41", "bielik"],
    "2": ["haiku-low", "sonnet-low", "sonnet-default", "agy-gemini-low"],
    "3": ["qwen4", "nanbeige", "inkling", "granite", "ministral"],
}
SMOKE_2 = "CD,CDn,CDo,CDp,LCo,LCp"


def test_round_2_lists_the_ppam_runs_of_every_config_served_after_21_december() -> None:
    lanes = dry_round(2)
    assert list(lanes) == ["1", "2", "3", "val"]
    assert [lanes[k]["stage"] for k in lanes] == [1, 1, 1, 2]
    for lane, configs in ROUND2_PPAM.items():
        runs = lanes[lane]["runs"]
        assert [r["rid"] for r in runs] == [f"ppam-b2-{c}" for c in configs]
        assert [r["configs"] for r in runs] == [[c] for c in configs]
        for r in runs:  # PPAM's 18 scenarios at K=8: 144 trials
            assert r["args"]["K2VAL_SCENARIOS"] == "PPAM" and r["args"]["K2VAL_K"] == "8"
            assert r["trials"] == 144
    everything = {c for configs in ROUND2_PPAM.values() for c in configs}
    assert len(everything) == 14 and not {"qwen36", "qwencoder"} & everything
    assert not any("qwen36" in r["rid"] for lane in lanes.values() for r in lane["runs"])


SMOKE_6 = "ST1,ST6,V1,SR1,SR1i,SR1n,ST4,ST4i"
BIELIK_6 = "SR1n,SR1o,V1,RCo,ST1"


def test_round_2s_targeted_runs_are_the_smoke_run_then_batch_6s_two() -> None:
    out = queue("--round", "2", "--dry-run", script=GENERAL).stdout
    val = parse(out)["val"]["runs"]
    assert [r["rid"] for r in val] == ["b2-smoke-1", "b6-smoke-1", "b6-bielik-1"]
    smoke, smoke6, bielik6 = val
    assert smoke["configs"] == ["haiku-low", "nanbeige", "inkling", "bielik"]
    assert smoke["args"]["K2VAL_SCENARIOS"] == SMOKE_2 and smoke["args"]["K2VAL_K"] == "3"
    assert smoke["trials"] == 6 * 4 * 3
    # batch 6's (design/26): its changed stable tools on the smoke set, and Bielik where it failed
    assert smoke6["configs"] == ["haiku-low", "nanbeige", "inkling"]
    assert smoke6["args"]["K2VAL_SCENARIOS"] == SMOKE_6 and smoke6["args"]["K2VAL_K"] == "3"
    assert smoke6["trials"] == 8 * 3 * 3
    assert bielik6["configs"] == ["bielik"]
    assert bielik6["args"]["K2VAL_SCENARIOS"] == BIELIK_6 and bielik6["args"]["K2VAL_K"] == "8"
    assert bielik6["trials"] == 5 * 8
    # every PPAM scenario the batches changed is in the configs' own ppam-b2 runs, at K=8
    for run in val:
        assert not [s for s in run["args"]["K2VAL_SCENARIOS"].split(",") if s.startswith("PP-")]
    # the placeholder is gone: nothing is pending in round 2, as in round 1
    assert "# PENDING" not in out
    assert "# PENDING" not in queue("--dry-run", script=QUEUE).stdout


def test_round_2_trial_counts_and_durations_per_lane_and_per_config() -> None:
    lanes = dry_round(2)
    assert {k: v["trials"] for k, v in lanes.items()} == {"1": 720, "2": 576, "3": 720, "val": 184}
    assert {k: v["hours"] for k, v in lanes.items()} == {"1": 8.9, "2": 6.4, "3": 10.1, "val": 1.0}
    for lane in lanes.values():  # the lane's hours are its runs' (to a tenth)
        assert lane["hours"] == pytest.approx(sum(r["hours"] for r in lane["runs"]), abs=0.5)
    per_config: dict[str, int] = defaultdict(int)
    for lane in lanes.values():
        for run in lane["runs"]:
            for c in run["configs"]:
                per_config[c] += run["trials"] // len(run["configs"])
    assert dict(per_config) == {
        "gemma": 144, "glm": 144, "deepseek": 144, "deepseek41": 144, "bielik": 144 + 18 + 40,
        "haiku-low": 144 + 18 + 24, "sonnet-low": 144, "sonnet-default": 144,
        "agy-gemini-low": 144, "qwen4": 144, "nanbeige": 144 + 18 + 24,
        "inkling": 144 + 18 + 24, "granite": 144, "ministral": 144,
    }  # fmt: skip
    assert sum(per_config.values()) == 720 + 576 + 720 + 184


def test_round_2_has_no_two_runs_of_a_config_that_can_overlap() -> None:
    lanes = dry_round(2)
    assert_listing_cannot_overlap(lanes)
    # the targeted runs reach into all three PPAM lanes' configs: they are the later stage
    targeted = {c for r in lanes["val"]["runs"] for c in r["configs"]}
    owners = {
        name
        for name, lane in lanes.items()
        if name != "val" and any(set(r["configs"]) & targeted for r in lane["runs"])
    }
    assert owners == {"1", "2", "3"} and lanes["val"]["stage"] > max(
        lanes[n]["stage"] for n in owners
    )


def test_round_2_names_batch_6s_tree_so_the_dry_run_flags_none() -> None:
    out = queue("--round", "2", "--dry-run", script=GENERAL).stdout
    assert "onedata_mcp/ tree" not in out


@pytest.fixture
def unfilled(tmp_path: Path) -> Path:
    """The queue beside a copy of the plans whose round 2 is as it was before batch 6 filled it
    (no tree, a placeholder on lane val), so the branches for such a plan stay tested."""
    here = tmp_path / "k2val"
    shutil.copytree(GENERAL.parent / "phaseb_rounds", here / "phaseb_rounds")
    for name in ("phaseb_queue.sh", "phaseb_plan.py"):
        shutil.copy2(GENERAL.parent / name, here / name)
    plan = here / "phaseb_rounds" / "round-2.toml"
    text = re.sub(r'server_tree = "[0-9a-f]*"', 'server_tree = ""', plan.read_text())
    text = text.replace(
        "title = \"targeted runs: the batches' smoke run, then batch 6's\"\n",
        "title = \"targeted runs: the batches' smoke run, then batch 6's\"\n"
        'pending = ["batch 6\'s targeted runs (design/26): not written down yet"]\n',
    )
    assert 'server_tree = ""' in text and "pending = [" in text
    plan.write_text(text)
    return here / "phaseb_queue.sh"


def test_a_plan_with_no_tree_and_a_placeholder_says_both_in_the_dry_run(unfilled: Path) -> None:
    out = queue("--round", "2", "--dry-run", script=unfilled).stdout
    assert "# onedata_mcp/ tree: <unset: the plan names none yet" in out
    pending = [x for x in out.splitlines() if x.startswith("# PENDING")]
    assert len(pending) == 1 and "batch 6's targeted runs" in pending[0]
    named = queue(
        "--round", "2", "--dry-run", env={"PHASEB_SERVER_TREE": "ab" * 20}, script=unfilled
    )
    assert "onedata_mcp/ tree" not in named.stdout
    only_val = queue("--round", "2", "--dry-run", "--lane", "val", script=unfilled).stdout
    only_1 = queue("--round", "2", "--dry-run", "--lane", "1", script=unfilled).stdout
    assert "# PENDING" in only_val and "# PENDING" not in only_1


def test_round_2_skips_what_is_not_served_and_ignores_round_1s_toggle() -> None:
    lanes = dry_round(2, PHASEB_SKIP="granite,ministral,nanbeige,inkling")
    assert [r["rid"] for r in lanes["3"]["runs"]] == ["ppam-b2-qwen4"]
    assert lanes["val"]["runs"][0]["configs"] == ["haiku-low", "bielik"]  # the run id stays
    assert lanes["val"]["runs"][0]["rid"] == "b2-smoke-1"
    assert lanes["val"]["runs"][1]["configs"] == ["haiku-low"]  # b6-smoke-1, its id kept
    assert lanes["val"]["runs"][2]["configs"] == ["bielik"]
    assert dry_round(2, PHASEB_TRANSFERS_BIELIK="0") == dry_round(2)


def test_the_trailer_names_the_lanes_started_together_and_by_hand() -> None:
    for n in (1, 2):
        out = queue("--round", str(n), "--dry-run", script=GENERAL).stdout.splitlines()[-1]
        assert out == (
            "# with no --lane a real start runs lanes 1 and 2 together; "
            "lane 3 and lane val are started by hand"
        )


def test_the_default_python_reads_the_plan_too() -> None:
    """With no PHASEB_PYTHON the script takes `python3` from PATH (3.11+ for `tomllib`)."""
    py = shutil.which("python3", path="/usr/bin:/bin")
    if py is None or subprocess.run([py, "-c", "import tomllib"], capture_output=True).returncode:
        pytest.skip("no python3 with tomllib on /usr/bin:/bin")
    env = {"PATH": "/usr/bin:/bin", "VALFED_HOME": "/v"}
    out = subprocess.run(
        ["bash", str(GENERAL), "--round", "2", "--dry-run"],
        capture_output=True, text=True, env=env, cwd=REPO, check=False,
    )  # fmt: skip
    assert out.returncode == 0 and "lane val (stage 2)" in out.stdout
    missing = queue("--dry-run", env={"PHASEB_PYTHON": "no-such-python"}, script=GENERAL)
    assert missing.returncode == 2 and "set PHASEB_PYTHON" in missing.stderr


# --- round 2, real runs with the stub make ------------------------------------------------------


@pytest.fixture
def harness2(harness: Harness) -> Harness:
    harness.script = GENERAL
    return harness


def test_round_2_runs_a_lane_in_order_and_pins_its_own_commit(harness2: Harness) -> None:
    out = harness2.run("--round", "2", "--lane", "3")
    assert out.returncode == 0, out.stderr
    calls = harness2.calls()
    assert [c[2] for c in calls] == [f"ppam-b2-{c}" for c in ROUND2_PPAM["3"]]
    queue_dir = harness2.root / "ppam-queue"
    pin = (queue_dir / "phaseb-round-2.commit").read_text().strip()
    assert (
        pin == harness2.env["PHASEB_COMMIT"] and not (queue_dir / "phaseb-round-1.commit").exists()
    )
    assert "round 2 is pinned to" in out.stdout and "RECORD MISMATCH" not in out.stdout
    assert all(f"K2VAL_HARNESS_BASE={pin}" in c for c in calls)
    for c in calls:  # this checkout's own code, whatever the environment held
        assert "K2VAL_SERVER_CHECKOUT=" in c and not [
            a for a in c if re.match(r"K2VAL_SERVER_\w+=\S", a)
        ]
    # each round's pin is its own: round 1 then starts from the same commit with its own file
    assert harness2.run("--round", "1", "--lane", "3").returncode == 0
    assert (queue_dir / "phaseb-round-1.commit").read_text().strip() == pin


def test_a_round_is_refused_while_its_plan_names_no_tree(harness2: Harness, unfilled: Path) -> None:
    harness2.script = unfilled
    out = harness2.run("--round", "2", "--lane", "3", PHASEB_SERVER_TREE="")
    assert out.stdout.count("REFUSED") == 5, out.stdout
    assert "round 2's plan names no onedata_mcp/ tree yet" in out.stdout
    assert harness2.calls() == []
    assert not (harness2.root / "ppam-queue" / "phaseb-round-2.commit").exists()
    # the same start with the tree named goes
    assert harness2.run("--round", "2", "--lane", "3").stdout.count("REFUSED") == 0


def test_round_2s_own_tree_is_checked_when_the_environment_names_none(harness2: Harness) -> None:
    """With the plan's tree (batch 6's), a checkout whose onedata_mcp/ is another tree (the
    harness's stand-in) is refused before any run."""
    out = harness2.run("--round", "2", "--lane", "3", PHASEB_SERVER_TREE="")
    assert out.stdout.count("REFUSED, onedata_mcp/ is tree") == 5, out.stdout
    assert harness2.calls() == []


def test_a_start_at_round_2_checks_its_own_trees_server(harness2: Harness) -> None:
    out = harness2.run("--round", "2", "--lane", "3", PHASEB_SERVER_TREE="1" * 40)
    assert out.stdout.count("REFUSED, onedata_mcp/ is tree") == 5 and harness2.calls() == []


def test_round_2s_lane_val_runs_its_three_targeted_runs_in_order(harness2: Harness) -> None:
    out = harness2.run("--round", "2", "--lane", "val")
    assert "PENDING" not in out.stdout
    calls = harness2.calls()
    assert [c[2] for c in calls] == ["b2-smoke-1", "b6-smoke-1", "b6-bielik-1"]
    smoke, smoke6, bielik6 = calls
    assert "K2VAL_MODELS=haiku-low,nanbeige,inkling,bielik" in smoke
    assert f"K2VAL_SCENARIOS={SMOKE_2}" in smoke and "K2VAL_K=3" in smoke
    assert "K2VAL_MODELS=haiku-low,nanbeige,inkling" in smoke6
    assert f"K2VAL_SCENARIOS={SMOKE_6}" in smoke6 and "K2VAL_K=3" in smoke6
    assert "K2VAL_MODELS=bielik" in bielik6
    assert f"K2VAL_SCENARIOS={BIELIK_6}" in bielik6 and "K2VAL_K=8" in bielik6


def test_a_lane_lists_its_pending_runs_when_it_starts(harness2: Harness, unfilled: Path) -> None:
    harness2.script = unfilled
    out = harness2.run("--round", "2", "--lane", "val")
    assert "lane val: PENDING, not in the queue: batch 6's targeted runs" in out.stdout


def test_the_rounds_take_turns_on_a_config_they_share(harness2: Harness) -> None:
    """The locks are one directory for every round: a round-1 run and a round-2 run of qwen4,
    started together, run one after the other (a config's space is shared by all its runs)."""
    only_qwen4 = "nanbeige,inkling,granite,ministral"
    one = harness2.popen("--round", "1", "--lane", "3", STUB_SLEEP="0.6", PHASEB_SKIP=only_qwen4)
    time.sleep(0.3)
    two = harness2.popen("--round", "2", "--lane", "3", STUB_SLEEP="0.6", PHASEB_SKIP=only_qwen4)
    out_two = two.communicate(timeout=60)[0]
    one.communicate(timeout=60)
    assert "ppam-b2-qwen4: waiting, another run holds qwen4" in out_two
    iv = harness2.intervals()
    assert set(iv) == {"ppam-b1-qwen4", "ppam-b2-qwen4"}
    assert iv["ppam-b2-qwen4"][1] >= iv["ppam-b1-qwen4"][2]  # after it, never during it
    assert_no_overlap(iv)


def test_all_of_round_2s_lanes_started_at_once_never_overlap_on_a_config(harness2: Harness) -> None:
    procs = [
        harness2.popen("--round", "2"),  # lanes 1 and 2
        harness2.popen("--round", "2", "--lane", "3"),
        harness2.popen("--round", "2", "--lane", "val"),
    ]
    outs = [p.communicate(timeout=240)[0] for p in procs]
    assert all(p.returncode == 0 for p in procs), outs
    iv = harness2.intervals()
    assert len(iv) == 14 + 3  # every run of the four lanes ran, once: 14 PPAM, 3 targeted
    assert_no_overlap(iv)
    assert "REFUSED" not in "".join(outs)


# --- round 3: the newest models and Bielik on the simplified server (design/23, "Round 3") --------


def test_round_3_lists_one_ppam_run_per_config_in_an_llm_lab_and_a_subscription_lane() -> None:
    out = queue("--round", "3", "--dry-run", script=GENERAL).stdout
    assert out.splitlines()[0].startswith("# phase B, round 3: ")
    lanes = parse(out)
    assert {k: [r["rid"] for r in v["runs"]] for k, v in lanes.items()} == {
        "1": ["ppam-b3-qwen38", "ppam-b3-bielik"],
        "2": ["ppam-b3-sonnet56"],
    }
    for lane in lanes.values():
        for r in lane["runs"]:
            assert r["configs"] == [r["rid"].removeprefix("ppam-b3-")] and r["trials"] == 144
            assert r["args"]["K2VAL_SCENARIOS"] == "PPAM" and r["args"]["K2VAL_K"] == "8"
            assert r["args"]["K2VAL_SERVER_CHECKOUT"] == r["args"]["K2VAL_SERVER_PYTHON"] == ""
            assert r["scans"] == []
    assert_listing_cannot_overlap(lanes)
    assert out.splitlines()[-1] == "# with no --lane a real start runs lanes 1 and 2 together"
    assert "onedata_mcp/ tree" not in out and "# PENDING" not in out


def test_round_3_runs_with_the_federation_gate_it_is_started_with(harness2: Harness) -> None:
    out = harness2.run("--round", "3", K2VAL_FEDERATION_GATE="1", K2VAL_MAX_LOAD5="18")
    assert out.returncode == 0, out.stderr
    calls = harness2.calls()
    assert sorted(c[2] for c in calls) == [
        "ppam-b3-bielik",
        "ppam-b3-qwen38",
        "ppam-b3-sonnet56",
    ]
    assert all("K2VAL_FEDERATION_GATE=1" in c and "K2VAL_MAX_LOAD5=18" in c for c in calls)
    pin = (harness2.root / "ppam-queue" / "phaseb-round-3.commit").read_text().strip()
    assert pin == harness2.env["PHASEB_COMMIT"] and "RECORD MISMATCH" not in out.stdout


# --- phase C's named plan: PPAM's own models, arm (a) (design/23, "Phase C") ---------------------

PHASE_C_HPC = ["glm47", "granite41", "lfm3"]  # the framework's models, started by hand
PHASE_C_LANES = [*PHASE_C_HPC, "gemma"]


def test_phase_cs_dry_run_lists_one_ppam_run_per_model_in_the_frameworks_order() -> None:
    out = queue("--round", "c", "--dry-run", script=GENERAL).stdout
    assert out.splitlines()[0].startswith("# phase C, round c: ")
    lanes = parse(out)
    assert list(lanes) == PHASE_C_LANES
    for lane, data in lanes.items():
        (run,) = data["runs"]
        assert data["stage"] == 1 and run["rid"] == f"ppam-c-{lane}" and run["configs"] == [lane]
        assert run["args"]["K2VAL_SCENARIOS"] == "PPAM" and run["args"]["K2VAL_K"] == "8"
        assert run["trials"] == 144  # PPAM's 18 scenarios at K=8
        # arm (a) is in process on the harness's own onedata_mcp/: never a server checkout
        assert run["args"]["K2VAL_SERVER_CHECKOUT"] == run["args"]["K2VAL_SERVER_PYTHON"] == ""
    # each HPC model's second run, on PPAM's server, is a plain command: its lane says so
    pending = [x for x in out.splitlines() if x.startswith("# PENDING")]
    assert len(pending) == len(PHASE_C_HPC)
    assert all(
        f"ppam-c-snapshot-{lane}" in line for lane, line in zip(PHASE_C_HPC, pending, strict=True)
    )
    trailer = out.splitlines()[-1]
    assert "runs lane gemma together" in trailer
    assert "lane glm47, lane granite41 and lane lfm3 are started by hand" in trailer
    assert_listing_cannot_overlap(lanes)


@pytest.fixture
def c_unfilled(tmp_path: Path) -> Path:
    """The queue beside a copy of the plans whose phase C names no tree, as it is until the mature
    server is merged (whether or not the real plan names it yet)."""
    here = tmp_path / "k2val"
    shutil.copytree(GENERAL.parent / "phaseb_rounds", here / "phaseb_rounds")
    for name in ("phaseb_queue.sh", "phaseb_plan.py"):
        shutil.copy2(GENERAL.parent / name, here / name)
    plan = here / "phaseb_rounds" / "round-c.toml"
    plan.write_text(re.sub(r'server_tree = "[0-9a-f]*"', 'server_tree = ""', plan.read_text()))
    assert 'server_tree = ""' in plan.read_text()
    return here / "phaseb_queue.sh"


def test_phase_cs_dry_run_says_the_plan_names_no_tree_until_the_mature_server_is_merged(
    c_unfilled: Path,
) -> None:
    out = queue("--round", "c", "--dry-run", script=c_unfilled).stdout
    assert "# onedata_mcp/ tree: <unset: the plan names none yet" in out
    named = queue(
        "--round", "c", "--dry-run", env={"PHASEB_SERVER_TREE": "ab" * 20}, script=c_unfilled
    )
    assert "onedata_mcp/ tree" not in named.stdout


def test_phase_cs_dry_run_with_the_hpc_models_not_served_keeps_gemma_only() -> None:
    lanes = dry_round("c", PHASEB_SKIP=",".join(PHASE_C_HPC))
    assert [r["rid"] for r in lanes["gemma"]["runs"]] == ["ppam-c-gemma"]
    assert all(lanes[lane]["runs"] == [] for lane in PHASE_C_HPC)


def test_phase_c_runs_a_lane_in_process_and_pins_its_own_commit(harness2: Harness) -> None:
    out = harness2.run("--round", "c", "--lane", "gemma")
    assert out.returncode == 0, out.stderr
    (call,) = harness2.calls()
    assert call[2] == "ppam-c-gemma" and "K2VAL_SCENARIOS=PPAM" in call and "K2VAL_K=8" in call
    queue_dir = harness2.root / "ppam-queue"
    pin = (queue_dir / "phaseb-round-c.commit").read_text().strip()
    assert pin == harness2.env["PHASEB_COMMIT"] and "round c is pinned to" in out.stdout
    assert f"K2VAL_HARNESS_BASE={pin}" in call and "K2VAL_SERVER_CHECKOUT=" in call
    assert not [a for a in call if re.match(r"K2VAL_SERVER_\w+=\S", a)]
    assert "RECORD MISMATCH" not in out.stdout and "REFUSED" not in out.stdout
    assert "PENDING" not in out.stdout
    assert not (queue_dir / "phaseb-round-1.commit").exists()  # its own pin, no round's


def test_phase_c_is_refused_while_its_plan_names_no_tree(
    harness2: Harness, c_unfilled: Path
) -> None:
    harness2.script = c_unfilled
    out = harness2.run("--round", "c", "--lane", "gemma", PHASEB_SERVER_TREE="")
    assert "REFUSED" in out.stdout and "round c's plan names no onedata_mcp/ tree yet" in out.stdout
    assert harness2.calls() == []
    assert not (harness2.root / "ppam-queue" / "phaseb-round-c.commit").exists()


def test_a_server_checkout_in_the_environment_is_refused_for_phase_c_too(harness2: Harness) -> None:
    """Arm (b)'s `K2VAL_SERVER_CHECKOUT` goes on its own command line (design/23), never into the
    environment of a queue: left there it would turn an arm (a) run into a snapshot one."""
    out = harness2.run("--round", "c", "--lane", "gemma", K2VAL_SERVER_CHECKOUT="/snap")
    assert out.returncode == 2 and "round c's server is this checkout's own" in out.stderr
    assert harness2.calls() == []


def test_a_plain_arm_b_command_takes_the_queues_lock_of_its_config(harness2: Harness) -> None:
    """Design/23's arm (b) commands run under `flock <root>/ppam-queue/locks/<config>.lock`, the
    lock the queue holds for a config, so a hand-started run and a queue's run of one config (one
    space) take turns."""
    lock = harness2.root / "ppam-queue" / "locks" / "gemma.lock"
    proc = harness2.popen("--round", "c", "--lane", "gemma", STUB_SLEEP="1.5")
    deadline = time.time() + 30
    while time.time() < deadline and not lock.exists():
        time.sleep(0.05)
    time.sleep(0.5)  # the lock is taken at once; the run then sleeps 1.5 s
    held = subprocess.run(["flock", "-n", str(lock), "true"], capture_output=True)
    assert held.returncode == 1, "the queue's run holds gemma's lock while it runs"
    proc.communicate(timeout=60)
    free = subprocess.run(["flock", "-n", str(lock), "true"], capture_output=True)
    assert free.returncode == 0


def test_phase_c_and_a_phase_b_round_take_turns_on_a_config_they_share(harness2: Harness) -> None:
    """gemma is in round 2's lane 1 and in phase C's: one lock directory for every plan."""
    skip = "glm,deepseek,deepseek41,bielik"
    two = harness2.popen("--round", "2", "--lane", "1", STUB_SLEEP="0.6", PHASEB_SKIP=skip)
    time.sleep(0.3)
    c = harness2.popen("--round", "c", "--lane", "gemma", STUB_SLEEP="0.6")
    out_c = c.communicate(timeout=60)[0]
    two.communicate(timeout=60)
    assert "ppam-c-gemma: waiting, another run holds gemma" in out_c
    iv = harness2.intervals()
    assert set(iv) == {"ppam-b2-gemma", "ppam-c-gemma"}
    assert iv["ppam-c-gemma"][1] >= iv["ppam-b2-gemma"][2]  # after it, never during it
    assert_no_overlap(iv)
