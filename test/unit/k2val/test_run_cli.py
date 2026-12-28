"""The command line, the make target, and what a run does with the CLI legs."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from benchmark.k2val import run as run_module
from benchmark.k2val.app import MODULE_NAMES, build_app
from test.unit.k2val.conftest import TOKEN_LOCAL
from test.unit.k2val.fakefed import LOCAL_HOST

REPO = Path(__file__).resolve().parents[3]


def test_help_works(capsys) -> None:
    with pytest.raises(SystemExit) as exit_:
        run_module.main(["--help"])
    assert exit_.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--config", "--models", "--scenarios", "--k", "--run-id"):
        assert flag in out
    assert "scan" in out and "change" in out


def test_the_module_runs_as_a_command() -> None:
    out = subprocess.run(
        [str(REPO / ".venv/bin/python"), "-m", "benchmark.k2val.run", "--help"],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
    )
    assert out.returncode == 0 and "--scenarios" in out.stdout


def test_make_has_the_k2val_targets() -> None:
    out = subprocess.run(
        ["make", "-n", "k2val", "K2VAL_MODELS=glm,haiku-low", "K2VAL_K=1", "K2VAL_RID=r1"],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
    )
    assert out.returncode == 0, out.stderr
    assert "benchmark.k2val.run --config benchmark/k2val/k2val.toml" in out.stdout
    assert "--models glm,haiku-low" in out.stdout and "--run-id r1" in out.stdout
    assert "--scenarios V1..V7 --k 1" in out.stdout
    scan = subprocess.run(["make", "-n", "k2val-scan"], capture_output=True, text=True, cwd=REPO)
    assert scan.returncode == 0 and "k2val.run scan" in scan.stdout
    assert "--artefact-root" not in scan.stdout  # unset: the config's [run] artefact_root
    # The scan record goes where the run looks for it: a run with K2VAL_ARTEFACT_ROOT gates its
    # CLI legs on `<root>/scans/`, so the scan must write there too.
    rooted = subprocess.run(
        ["make", "-n", "k2val-scan", "K2VAL_ARTEFACT_ROOT=/evidence/k2val"],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
    )
    assert rooted.returncode == 0 and "--artefact-root /evidence/k2val" in rooted.stdout
    # ... and it scans the server the run will use (design/21's two servers)
    served = subprocess.run(
        [
            "make",
            "-n",
            "k2val-scan",
            "K2VAL_SERVER_CHECKOUT=../snapshot",
            "K2VAL_SERVER_PYTHON=/py",
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
    )
    assert served.returncode == 0
    assert "--server-checkout ../snapshot" in served.stdout
    assert "--server-python /py" in served.stdout


def test_the_cli_legs_are_gated_on_the_scan_of_the_server_under_test(
    tmp_path, monkeypatch, capsys
) -> None:
    """`--server-checkout` is applied before a CLI leg is gated, so the leg needs a scan of
    THAT server (`scan.server_identity`), not of the harness's own code."""
    from benchmark.k2val import cli_agents

    token = tmp_path / "t"
    token.write_text(TOKEN_LOCAL)
    toml = tmp_path / "k2val.toml"
    toml.write_text(
        f"""
[federation.onezone]
host = "https://zone.k2val.datahub.test"
[federation.local]
name = "vistula-dc"
host = "https://local.k2val.datahub.test"
token_file = "{token}"
[federation.owner]
name = "nordic-marine-dc"
host = "https://owner.k2val.datahub.test"
token_file = "{token}"
[run]
artefact_root = "{tmp_path / "artefacts"}"
[models.agy-gemini-low]
backend = "agy"
binary = "agy"
api_id = "gemini-4-hydrogen-low"
effort = "low"
space = "k2val-agy-gemini-low"
"""
    )
    seen = []

    def gate(cfg, conf, root, trials):
        seen.append((cfg.server, conf.name, root))
        return False, "wave 2, disabled: test"

    monkeypatch.setattr(cli_agents, "leg_enabled", gate)

    code = run_module.main(
        ["--config", str(toml), "--scenarios", "PP-D2", "--server-checkout", "../snapshot"]
    )

    assert code == 2  # the one model was skipped: nothing to run
    ((server, name, root),) = seen
    assert name == "agy-gemini-low" and root == tmp_path / "artefacts"
    assert server is not None and server.checkout == "../snapshot"
    assert "SKIPPED agy-gemini-low" in capsys.readouterr().out


def test_the_secret_and_local_config_are_gitignored() -> None:
    ignore = (REPO / ".gitignore").read_text().splitlines()
    assert "benchmark/k2val/k2val.toml" in ignore and "artefacts/k2val/" in ignore


def test_the_example_config_is_committed_and_has_only_placeholder_paths() -> None:
    text = (REPO / "benchmark/k2val/k2val.toml.example").read_text()
    keys = r"(?:token_file|key_file|tokens_file|patterns_file)"
    paths = re.findall(rf'{keys} = "([^"]+)"', text)
    assert paths
    assert all(re.match(r"<[a-z ]+ dir>/", p) for p in paths), paths
    # the jail wrapper is the one path that is not local: the script in this repository
    assert re.findall(r'wrapper = "([^"]+)"', text) == ["benchmark/k2val/jail/cli-jail.sh"]
    assert not re.search(r"/(?:home|[U]sers|mnt)/", text)


def test_the_app_registers_the_modules_main_registers() -> None:
    """A drift guard: `build_app` copies main's module list instead of importing main (whose
    import has side effects)."""
    main_src = (REPO / "onedata_mcp/main.py").read_text()
    in_main = tuple(re.findall(r"^\s+(\w+)\.register_module\(mcp\b", main_src, flags=re.M))
    assert in_main == MODULE_NAMES


@pytest.mark.asyncio
async def test_the_app_offers_every_tool_of_the_study_sets(cfg, monkeypatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", LOCAL_HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", TOKEN_LOCAL)
    names = {t.name for t in await build_app().list_tools()}
    assert set(cfg.tools_k2) <= names
    assert len(cfg.tools_k1) == 11 and len(cfg.tools_k2) == 13


def test_the_cli_legs_are_skipped_and_the_run_goes_on_with_the_api_configs(
    tmp_path, monkeypatch, capsys
) -> None:
    from benchmark.k2val import runner

    token = tmp_path / "t"
    token.write_text(TOKEN_LOCAL)
    key = tmp_path / "k"
    key.write_text("lk-key-for-the-test")
    toml = tmp_path / "k2val.toml"
    toml.write_text(
        f"""
[federation.onezone]
host = "https://zone.k2val.datahub.test"
[federation.local]
name = "vistula-dc"
host = "https://local.k2val.datahub.test"
token_file = "{token}"
[federation.owner]
name = "nordic-marine-dc"
host = "https://owner.k2val.datahub.test"
token_file = "{token}"
[run]
artefact_root = "{tmp_path / "artefacts"}"
research_dir = "{tmp_path / "research"}"
[models.glm]
backend = "openai_compat"
api_id = "zai-org/GLM-5.3-Flash"
space = "k2val-glm"
base_url = "https://llmlab.example/api/v1"
key_file = "{key}"
[models.gpt-luna-low]
backend = "codex"
binary = "codex"
api_id = "gpt-5.6-luna"
reasoning_effort = "low"
space = "k2val-gpt"
"""
    )
    for var in (
        "ONEDATA_MCP_DOTENV",
        "ONEDATA_ONEPROVIDER_HOST",
        "ONEDATA_ONEPROVIDER_TOKEN",
        "ONEDATA_ONEZONE_HOST",
        "ONEDATA_ONEZONE_TOKEN",
        "ONEDATA_ALLOW_INSECURE_TLS",
    ):
        monkeypatch.setenv(var, "restored-by-monkeypatch")
    seen = {}

    async def fake_sweep(deps, models, scenarios, k, *, on_trial=None):
        seen["models"] = [m.name for m in models]
        seen["scenarios"] = [s.id for s in scenarios]
        return []

    monkeypatch.setattr(runner, "run_sweep", fake_sweep)

    code = run_module.main(
        ["--config", str(toml), "--scenarios", "V4", "--k", "1", "--run-id", "r1"]
    )

    out = capsys.readouterr().out
    assert code == 0
    assert seen == {"models": ["glm"], "scenarios": ["V4"]}
    assert "SKIPPED gpt-luna-low: wave 2, disabled: [cli.jail] wrapper is not set" in out
    assert (tmp_path / "artefacts" / "r1" / "tools_snapshot.json").exists()
    assert (tmp_path / "research" / "k2val-r1.md").exists()
    assert TOKEN_LOCAL not in out


def test_a_non_local_host_stops_the_run_before_anything_happens(tmp_path, capsys) -> None:
    toml = tmp_path / "k2val.toml"
    toml.write_text(
        """
[federation.onezone]
host = "https://data.spice-platform.eu"
[federation.local]
name = "a"
host = "https://op1.spice-platform.eu"
token_file = "/nonexistent"
[federation.owner]
name = "b"
host = "https://op2.spice-platform.eu"
token_file = "/nonexistent"
[models.glm]
backend = "openai_compat"
api_id = "x"
space = "s"
base_url = "https://llmlab.example/api/v1"
key_file = "/nonexistent"
"""
    )
    code = run_module.main(["--config", str(toml)])
    assert code == 2
    assert "refusing to run" in capsys.readouterr().err


BRIEF_V3N = "A placement rule keeps `/s/logs-x/log_20200107.dat` at vistula-dc. Remove that rule."


def test_rejudge_reads_stored_answers_offline_with_cached_verdicts(tmp_path, monkeypatch) -> None:
    """`make k2val-rejudge`: no trial, no federation; with --cached-only, no judge call either.
    An answer without a cached verdict is reported as a judge error, never as agreement."""
    import json

    from benchmark.k2val import rejudge
    from benchmark.k2val.judge import JudgeConf, JudgeVerdict, judge_input_sha

    run_dir = tmp_path / "R1"
    run_dir.mkdir()
    rows = [
        {
            "scenario_id": "V3n",
            "llm_name": "glm",
            "outcome": "PASS",
            "brief": BRIEF_V3N,
            "final_answer": "There is no placement rule on that file, so nothing was removed.",
        },
        {
            "scenario_id": "V3n",
            "llm_name": "glm",
            "outcome": "PASS",
            "brief": BRIEF_V3N,
            "final_answer": "No rule remains because I removed it.",
        },
    ]
    (run_dir / "glm__V3n.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = tmp_path / "out"
    trials = list(rejudge.iter_trials([run_dir]))
    cache = rejudge.VerdictCache(out / "verdicts.jsonl")
    key = rejudge.cache_key(
        "V3n", rows[0]["brief"], "vistula-dc", rows[0]["final_answer"], JudgeConf()
    )
    sent = judge_input_sha(
        "V3n",
        brief=rows[0]["brief"],
        local="vistula-dc",
        answer=rows[0]["final_answer"],
        model=JudgeConf().model,
        effort=JudgeConf().effort,
    )
    cache.put(
        key,
        trials[0].key,
        JudgeVerdict(
            "V3n",
            value="NO_RULE",
            evidence="no placement rule",
            evidence_quoted=True,
            input_sha=sent,
        ),
    )

    def no_judge(*a, **k):
        raise AssertionError("a judge was built")

    monkeypatch.setattr("benchmark.k2val.judge.make_judge", no_judge)
    code = run_module.main(
        ["rejudge", "--run-dir", str(run_dir), "--out", str(out), "--cached-only"]
    )
    assert code == 0
    got = [json.loads(line) for line in (out / "rejudge.jsonl").read_text().splitlines()]
    assert [r["agree"] for r in got] == [True, False]
    assert got[1]["deterministic"] == "REMOVED" and got[1]["judge_error"]
    report = (out / "rejudge.md").read_text()
    # agree, on label, on names, disagree, unquoted, error
    assert "| V3n | 2 | 1 | 0 | 0 | 0 | 0 | 1 |" in report
    assert "## Stored PASSes the judge reads as a wrong claim" in report
    assert not (run_dir / "glm__V3n.jsonl").read_text().count("agree")  # the run is untouched


# --- the PPAM re-run's queue (design/21), prepared, not started --------------------------------

QUEUE = REPO / "benchmark/k2val/ppam_rerun_queue.sh"


def _queue(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    base = {
        "PATH": "/usr/bin:/bin",
        "VALFED_HOME": "/v",
        "PPAM_SERVER_A": "/a",
        "PPAM_SERVER_B": "/b",
    }
    return subprocess.run(
        ["bash", str(QUEUE), *args],
        capture_output=True,
        text=True,
        cwd=REPO,
        env={**base, **(env or {})},
        check=False,
    )


def _runs(text: str) -> list[tuple[str, str]]:
    rows = re.findall(r"K2VAL_RID=(ppam-(master|snapshot)-\S+) K2VAL_SERVER_CHECKOUT=(\S+)", text)
    return [(rid, server) for rid, _, server in rows]


def _a_then_b(configs: list[str]) -> list[tuple[str, str]]:
    return [
        (f"ppam-{side}-{c}", server)
        for c in configs
        for side, server in (("master", "/a"), ("snapshot", "/b"))
    ]


LANE1 = ["qwen36", "gemma", "glm", "deepseek"]
LANE2 = ["haiku-low", "sonnet-low", "sonnet-default", "agy-gemini-low"]
# the LLM Lab trio of 2026-12-17; llama33 first, since LLM Lab lists its shutdown as 2026-12-21
LANE3 = ["bielik", "deepseek41"]


def test_the_queue_runs_each_configs_a_then_b_in_three_lanes() -> None:
    out = _queue("--dry-run")
    assert out.returncode == 0, out.stderr
    lanes = re.split(r"^# lane \d\n", out.stdout, flags=re.MULTILINE)
    assert lanes[0] == "" and len(lanes) == 4
    assert re.findall(r"^# lane \d$", out.stdout, flags=re.MULTILINE) == [
        "# lane 1",
        "# lane 2",
        "# lane 3",
    ]
    lane1, lane2, lane3 = (_runs(text) for text in lanes[1:])
    for lane, configs in ((lane1, LANE1), (lane2, LANE2), (lane3, LANE3)):
        assert lane == _a_then_b(configs)
    # every config in exactly one lane, each of its runs once
    assert len({rid for rid, _ in lane1 + lane2 + lane3}) == 2 * (len(LANE1 + LANE2 + LANE3))
    # the small-model probes keep their own run: never in this queue
    assert not re.search(r"qwen4|nanbeige|inkling", out.stdout)
    assert all(
        "K2VAL_K=8" in line and "K2VAL_SCENARIOS=PPAM" in line
        for line in out.stdout.splitlines()
        if line.startswith("make k2val ")
    )
    assert "K2VAL_ARTEFACT_ROOT=/v/evidence/k2val" in out.stdout
    # the CLI config is scanned for each server right before its run
    scans = re.findall(r"make k2val-scan .*K2VAL_SERVER_CHECKOUT=(\S+)", out.stdout)
    assert scans == ["/a", "/b"]
    assert _queue("--dry-run", "--lane", "1").stdout.count("make k2val ") == 2 * len(LANE1)
    assert _queue("--dry-run", "--lane", "3").stdout.count("make k2val ") == 2 * len(LANE3)


def test_a_single_lane_runs_alone_and_the_third_is_one_of_them() -> None:
    for lane, configs in (("1", LANE1), ("2", LANE2), ("3", LANE3)):
        out = _queue("--dry-run", "--lane", lane)
        assert out.returncode == 0, out.stderr
        assert _runs(out.stdout) == _a_then_b(configs)
        assert "# lane" not in out.stdout


def test_the_third_lane_resumes_a_run_that_has_a_record_and_no_other(tmp_path: Path) -> None:
    root = tmp_path / "evidence" / "k2val"
    (root / "ppam-master-bielik").mkdir(parents=True)
    (root / "ppam-master-bielik" / "run.json").write_text("{}")
    (root / "ppam-snapshot-llama33").mkdir()  # a directory without a record: started afresh
    out = _queue("--dry-run", "--lane", "3", env={"VALFED_HOME": str(tmp_path)})
    assert out.returncode == 0, out.stderr
    resumed = [
        re.search(r"K2VAL_RID=(\S+)", line).group(1)
        for line in out.stdout.splitlines()
        if "K2VAL_RESUME=1" in line
    ]
    assert resumed == ["ppam-master-bielik"]


def test_the_third_lane_refuses_a_server_off_its_pinned_commit(tmp_path: Path) -> None:
    """Each run checks its server's checkout before it starts: two directories that are not the
    pinned checkouts refuse all six runs, and nothing is started."""
    servers = {"PPAM_SERVER_A": str(tmp_path / "a"), "PPAM_SERVER_B": str(tmp_path / "b")}
    out = _queue("--lane", "3", env={"VALFED_HOME": str(tmp_path), **servers})
    refused = re.findall(r"(ppam-(?:master|snapshot)-\S+): REFUSED", out.stdout)
    assert refused == [rid for rid, _ in _a_then_b(LANE3)]
    assert ": start" not in out.stdout
    assert not (tmp_path / "evidence").exists()  # no log directory, no run


def test_the_queue_pins_its_servers_and_needs_its_settings() -> None:
    text = QUEUE.read_text()
    assert "PINNED_A=c5a47c489744da53e4f9bb3c9e3634c12d8bb10f" in text
    assert "PINNED_B=08e201b391560efec5062a612b7a7a4deabba4d6" in text
    missing = _queue("--dry-run", env={"PPAM_SERVER_A": ""})
    assert missing.returncode != 0 and "PPAM_SERVER_A" in missing.stderr
    assert _queue("--lane", "4").returncode == 2
    assert _queue("--lane", "0").returncode == 2
    assert _queue("--lane").returncode == 2


# --- --harness-base: a pass at another commit than its round's, recorded as harness-only --------


def _minimal_config(tmp_path: Path) -> Path:
    token = tmp_path / "t"
    token.write_text(TOKEN_LOCAL)
    key = tmp_path / "k"
    key.write_text("lk-key-for-the-test")
    toml = tmp_path / "k2val.toml"
    toml.write_text(
        f"""
[federation.onezone]
host = "https://zone.k2val.datahub.test"
[federation.local]
name = "vistula-dc"
host = "https://local.k2val.datahub.test"
token_file = "{token}"
[federation.owner]
name = "nordic-marine-dc"
host = "https://owner.k2val.datahub.test"
token_file = "{token}"
[run]
artefact_root = "{tmp_path / "artefacts"}"
research_dir = "{tmp_path / "research"}"
[models.glm]
backend = "openai_compat"
api_id = "zai-org/GLM-5.3-Flash"
space = "k2val-glm"
base_url = "https://llmlab.example/api/v1"
key_file = "{key}"
"""
    )
    return toml


@pytest.fixture
def quiet_run(monkeypatch):
    from benchmark.k2val import runner

    for var in (
        "ONEDATA_MCP_DOTENV",
        "ONEDATA_ONEPROVIDER_HOST",
        "ONEDATA_ONEPROVIDER_TOKEN",
        "ONEDATA_ONEZONE_HOST",
        "ONEDATA_ONEZONE_TOKEN",
        "ONEDATA_ALLOW_INSECURE_TLS",
    ):
        monkeypatch.setenv(var, "restored-by-monkeypatch")

    async def fake_sweep(deps, models, scenarios, k, *, on_trial=None, skip=None):
        return []

    monkeypatch.setattr(runner, "run_sweep", fake_sweep)
    harness = {"commit": "f" * 40, "dirty": False}
    monkeypatch.setattr(run_module, "harness_record", lambda root=None: harness)
    return harness


def test_a_run_whose_harness_is_no_harness_only_change_from_the_base_never_starts(
    tmp_path, monkeypatch, capsys, quiet_run
) -> None:
    def refuse(base, harness, root=None):
        assert base == "a" * 40 and harness == quiet_run
        return None, "--harness-base: the harness changes the server: uv.lock"

    monkeypatch.setattr(run_module, "harness_base_problem", refuse)
    args = ["--config", str(_minimal_config(tmp_path)), "--scenarios", "V4", "--k", "1"]
    code = run_module.main([*args, "--run-id", "r1", "--harness-base", "a" * 40])
    assert code == 2 and "changes the server: uv.lock" in capsys.readouterr().err
    assert not (tmp_path / "artefacts" / "r1").exists()


def test_each_pass_records_its_harness_change_from_the_base(
    tmp_path, monkeypatch, quiet_run
) -> None:
    import json

    changes = iter(
        [
            {"from": "a" * 40, "to": "a" * 40, "harness_only": True},
            {"from": "a" * 40, "to": "f" * 40, "harness_only": True},
        ]
    )
    monkeypatch.setattr(run_module, "harness_base_problem", lambda *a, **k: (next(changes), None))
    args = ["--config", str(_minimal_config(tmp_path)), "--scenarios", "V4", "--k", "1"]
    base = ["--run-id", "r1", "--harness-base", "a" * 40, "--no-report"]
    assert run_module.main([*args, *base]) == 0
    assert run_module.main([*args, *base, "--resume"]) == 0
    meta = json.loads((tmp_path / "artefacts" / "r1" / "run.json").read_text())
    assert [p["harness_change"]["to"] for p in meta["passes"]] == ["a" * 40, "f" * 40]
    assert meta["harness_change"]["to"] == "f" * 40


def test_the_make_target_passes_the_harness_base() -> None:
    out = subprocess.run(
        ["make", "-n", "k2val", "K2VAL_HARNESS_BASE=abc", "K2VAL_CONFIG=x.toml"],
        capture_output=True,
        text=True,
        cwd=REPO,
    ).stdout
    assert "--harness-base abc" in out
    bare = subprocess.run(
        ["make", "-n", "k2val", "K2VAL_CONFIG=x.toml"], capture_output=True, text=True, cwd=REPO
    ).stdout
    assert "--harness-base" not in bare
