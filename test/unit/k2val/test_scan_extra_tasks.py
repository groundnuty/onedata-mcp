"""What `k2val scan` reads since its version 4: a text file for `download_file`, and the tasks of
K2VAL_EXTRA_SCENARIOS with their requests and fixtures, over the trials of a run."""

from __future__ import annotations

import contextlib
import json
import re
from dataclasses import replace
from types import SimpleNamespace

import pytest

from benchmark.k2val import clock as clock_module
from benchmark.k2val import offer, scan
from benchmark.k2val import run as run_module
from benchmark.k2val.cli_agents import leg_enabled
from benchmark.k2val.config import JailConf, ScanConf
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.tasks.model import File, Rule
from benchmark.k2val.tasks.registry import load_extra
from test.unit.k2val.task_support import EXAMPLES, add_task, one_tls_context

IDS = {"owner": "pOwnerId", "local": "pLocalId"}
SECRET = "guardedword"


def example(**changes):
    """The example's task; `changes`: of each trial's case (a function of the case, by field)."""
    (task,) = load_extra(EXAMPLES)

    def draw(rnd):
        case = task.draw(rnd)
        return replace(case, **{k: change(case) for k, change in changes.items()})

    return replace(task, draw=draw)


@pytest.fixture
def own(monkeypatch):
    """No task is loaded but those a test adds (the suite may run with a directory of tasks)."""
    for name in scan.extra_tasks():
        monkeypatch.delitem(SCENARIOS, name)
    monkeypatch.setattr(
        scan, "server_identity", lambda c: {"kind": "harness", "commit": "a" * 40, "dirty": False}
    )

    def add(task):
        add_task(monkeypatch, task)
        return task

    return add


@pytest.fixture
def conf(cfg):
    return cfg.models["gpt-luna-low"]


def prompts(cfg, conf) -> str:
    return scan.prompt_sources(cfg, conf)


def fixtures(cfg, conf, task) -> str:
    return "\n".join(scan.extra_fixture_texts(cfg, conf, SCENARIOS[task.id], IDS))


# --- the extra tasks ------------------------------------------------------------------------------


def test_every_trials_request_is_read_in_each_wording(cfg, conf, own) -> None:
    task = own(example(wordings=lambda case: ("Put the report in `{dir}` away. {local}, {owner}",)))
    text = prompts(cfg, conf)
    numbers = [task.case(ix).values["number"] for ix in range(scan.EXTRA_TRIALS)]
    assert len(set(numbers)) == scan.EXTRA_TRIALS
    # the first wording's turn is every other trial's: the values of each are there
    assert [n for n in numbers[::2] if f"Close report {n} in" not in text] == []
    local, owner = cfg.federation.local.name, cfg.federation.owner.name
    assert f"Put the report in `/{conf.space}/logs-sample` away. {local}, {owner}" in text
    assert text.count(task.hint) == 1  # what `--hint` adds; a text the trials share: read once


def test_the_fixtures_of_every_trial_are_read(cfg, conf, own) -> None:
    task = own(
        example(
            files=lambda case: (*case.files, File("notes/a.txt", b"see <DIR>", {"at": "<OWNER>"})),
            folders=lambda case: ("reports/empty",),
            rules=lambda case: (Rule(on="reports"),),
        )
    )
    text = fixtures(cfg, conf, task)
    lines = set(text.splitlines())
    for ix in range(scan.EXTRA_TRIALS):
        case = task.case(ix)
        for f in case.files:
            assert {f"/{conf.space}/logs-sample/{f.path}", f.name} <= lines
        assert json.dumps(case.files[0].metadata) in lines
    assert {"The pump was replaced.", "empty"} <= lines
    assert f"see /{conf.space}/logs-sample" in text  # as the trial fills it in
    assert json.dumps({"at": cfg.federation.owner.name}) in text
    assert "providerId=pLocalId" in text and "providerId=pOwnerId" in text


def test_a_variant_that_an_offered_tool_makes_is_read_too(cfg, conf, own) -> None:
    plain = example()
    other = example(
        brief=lambda case: "Another request.", files=lambda case: (File("other-name.txt", b"-"),)
    )
    task = own(replace(plain, with_tool={"copy_file": other}))
    assert "Another request." in prompts(cfg, conf) and "Close report" in prompts(cfg, conf)
    assert "other-name.txt" in fixtures(cfg, conf, task)
    assert "reports/draft.txt" in fixtures(cfg, conf, task)


def _in_file(case):
    return (replace(case.files[0], content=f"x {SECRET}".encode()), *case.files[1:])


def _in_metadata(case):
    return (replace(case.files[0], metadata={"note": [{"by": SECRET}]}), *case.files[1:])


def _in_name(case):
    return (*case.files, File(f"reports/{SECRET}"))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("changes", "category"),
    [
        ({"files": _in_file}, "fixtures:extra"),
        ({"files": _in_metadata}, "fixtures:extra"),
        ({"files": _in_name}, "fixtures:extra"),
        ({"folders": lambda case: (f"reports/{SECRET}",)}, "fixtures:extra"),
        ({"brief": lambda case: f"Tell {SECRET} of it."}, "prompts"),
        # the second wording is no request of the first trial
        ({"wordings": lambda case: (f"Tell {SECRET} of it.",)}, "prompts"),
    ],
    ids=["content", "metadata", "name", "folder", "request", "wording"],
)
async def test_a_listed_word_in_an_extra_task_stops_the_run(
    cfg, conf, own, tmp_path, changes, category
) -> None:
    cfg = replace(cfg, jail=JailConf(wrapper="/path/to/jail"))

    async def record() -> dict:
        where = {"fixture_dir": "/s/d", "sample_file": "/s/d/f", "text_file": "/s/t/f"}
        sources = await scan.collect_sources(
            cfg, conf, scan._NoCaller(), scan.Listing(), **where, ids=[], provider_ids=IDS
        )
        return scan.build_record(cfg, conf, scan.scan_texts(sources, [SECRET], []), 1, 0)

    before = await record()
    assert before["clean"] and before["extra_tasks"] == [] and before["extra_trials"] == 0
    assert "fixtures:extra" not in before["categories"]

    own(example(**changes))
    found = await record()
    hits = {name for name, n in found["categories"].items() if n["tokens"]}
    assert hits == {category} and not found["clean"]
    scan.write_scan_record(tmp_path, None, found)
    ok, why = leg_enabled(cfg, conf, tmp_path)
    assert not ok and "not clean" in why


def test_a_scan_clears_a_run_of_the_tasks_it_read_and_no_other(cfg, conf, own, tmp_path) -> None:
    cfg = replace(cfg, jail=JailConf(wrapper="/path/to/jail"))
    clean = scan.ScanResult({"prompts": {"tokens": 0, "patterns": 0}})

    def scanned() -> dict:
        record = scan.build_record(cfg, conf, clean, 1, 0)
        scan.write_scan_record(tmp_path, None, record)
        return record

    assert scanned()["extra_tasks"] == []
    assert leg_enabled(cfg, conf, tmp_path, 40) == (True, "enabled")

    task = own(example())
    ok, why = leg_enabled(cfg, conf, tmp_path, 1)
    assert not ok and "K2VAL_EXTRA_SCENARIOS" in why  # the scan without it says nothing of it
    record = scanned()
    assert record["extra_tasks"] == [task.id] and record["extra_trials"] == scan.EXTRA_TRIALS
    assert leg_enabled(cfg, conf, tmp_path, scan.EXTRA_TRIALS) == (True, "enabled")
    # a trial beyond those read has values of its own
    ok, why = leg_enabled(cfg, conf, tmp_path, scan.EXTRA_TRIALS + 1)
    assert not ok and f"first {scan.EXTRA_TRIALS} trials" in why

    # the same id with another file, which the first trial does not show: another task
    last = task.case(scan.EXTRA_TRIALS - 1).values["number"]

    def later(case):
        return (*case.files, File("late.txt")) if case.values["number"] == last else case.files

    changed = own(example(files=later))
    assert changed.case(0) == task.case(0)
    assert not leg_enabled(cfg, conf, tmp_path, 1)[0]


def test_an_older_scan_clears_nothing(cfg, conf, own, tmp_path, monkeypatch) -> None:
    clean = scan.ScanResult({"prompts": {"tokens": 0, "patterns": 0}})
    now = scan.SCAN_VERSION
    monkeypatch.setattr(scan, "SCAN_VERSION", now - 1)
    scan.write_scan_record(tmp_path, None, scan.build_record(cfg, conf, clean, 1, 0))
    assert scan.latest_scan_is_clean(cfg, conf, tmp_path)[0]
    monkeypatch.setattr(scan, "SCAN_VERSION", now)
    assert not scan.latest_scan_is_clean(cfg, conf, tmp_path)[0]


def test_the_run_tells_the_gate_how_many_trials_it_makes(monkeypatch, tmp_path, cfg) -> None:
    asked = []

    def gate(cfg, conf, root, trials=0):
        asked.append((conf.name, trials))
        return False, "asked"

    monkeypatch.setattr("benchmark.k2val.cli_agents.leg_enabled", gate)
    monkeypatch.setattr(run_module, "load_config", lambda path: cfg)
    argv = ["--models", "gpt-luna-low", "--scenarios", "V4", "--k", "3"]
    assert run_module.run_main([*argv, "--artefact-root", str(tmp_path)]) == 2
    assert asked == [("gpt-luna-low", 3)]


# --- the text file --------------------------------------------------------------------------------


def test_only_the_download_is_of_the_text_file() -> None:
    schema = {"properties": {}, "required": ["file_id_or_path"]}
    names = [*scan.SAMPLE_TOOLS, *scan.MORE_SAMPLE_TOOLS]
    listing = scan.Listing(definitions=[{"name": n, "inputSchema": schema} for n in names])
    calls = scan.sample_calls(
        listing,
        space="s",
        sample_file="/s/d/f",
        text_file="/s/t/note",
        fixture_dir="/s/d",
        more=scan.MORE_SAMPLE_TOOLS,
    )
    of_text = [n for n, arguments in calls if "/s/t/note" in arguments.values()]
    of_sample = [n for n, arguments in calls if "/s/d/f" in arguments.values()]
    assert [n for n, _ in calls] == names and of_text == ["download_file"]
    assert of_sample == [
        "get_file_distribution",
        "get_file_attributes",
        "get_file_metadata",
        "get_file_qos_summary",
    ]


@pytest.fixture
def scanned(cfg, conf, own, api, fed, clock, tools_app, monkeypatch, tmp_path):
    """The whole scan of one config, through the real tools on the fake federation."""
    one_tls_context(monkeypatch)
    fed.list_spaces = True
    listed = offer.take_default_list(SimpleNamespace(server=None))
    cfg = replace(cfg, default_list=listed)

    @contextlib.asynccontextmanager
    async def served(cfg, tools, scratch):
        yield SimpleNamespace(url=tools_app, auth_token=None)

    async def listing(cfg, tools):
        return [dict(row) for row in listed.rows], None

    monkeypatch.setattr(scan, "scan_server", served)
    monkeypatch.setattr(scan, "serve_listing", listing)
    monkeypatch.setattr(clock_module, "REAL_CLOCK", clock)
    seen: dict[str, str] = {}
    real = scan.scan_texts
    monkeypatch.setattr(scan, "scan_texts", lambda s, *a: seen.update(s) or real(s, *a))

    async def run(tokens):
        return await scan._scan_one(cfg, conf, api, tokens, [], set(), tmp_path), seen

    return run


def left(fed, conf) -> list[str]:
    return [n.name for n in fed.kids(fed.roots[conf.space])]


@pytest.mark.asyncio
async def test_the_scan_downloads_a_tasks_text_and_leaves_nothing(scanned, fed, conf) -> None:
    record, seen = await scanned(["not-there-at-all"])
    assert record["clean"] and record["scan_version"] == scan.SCAN_VERSION
    (text,) = PP_SCENARIOS[scan.TEXT_SAMPLE].fixture.files
    answer = seen["answer:download_file"]
    assert text.content.decode().splitlines()[0] in answer and len(answer) < 2000
    assert text.name in seen["ids"]
    # the other answers are still those of the log
    log = re.search(r"log_\d{8}\.dat", seen["ids"])[0]
    assert log in seen["answer:list_children"]
    assert text.name not in seen["answer:list_children"]
    assert left(fed, conf) == []


@pytest.mark.asyncio
async def test_a_listed_word_in_the_downloaded_text_stops_the_run(scanned, monkeypatch) -> None:
    whole = SCENARIOS[scan.TEXT_SAMPLE]
    (text,) = whole.fixture.ppam.files
    (folder, entry) = whole.fixture.entries
    body = f"a line with {SECRET} in it\n".encode()
    fixture = replace(
        whole.fixture,
        ppam=replace(whole.fixture.ppam, files=(replace(text, content=body),)),
        entries=(folder, replace(entry, content=body)),
    )
    monkeypatch.setitem(SCENARIOS, whole.id, replace(whole, fixture=fixture))
    record, _ = await scanned([SECRET])
    hits = {name for name, n in record["categories"].items() if n["tokens"]}
    assert hits == {"answer:download_file"} and not record["clean"]


@pytest.mark.asyncio
async def test_a_failed_sample_leaves_nothing_either(scanned, fed, conf, monkeypatch) -> None:
    async def fails(*args, **kwargs):
        assert len(left(fed, conf)) == 2
        raise RuntimeError("no answer")

    monkeypatch.setattr(scan, "collect_sources", fails)
    with pytest.raises(RuntimeError, match="no answer"):
        await scanned([SECRET])
    assert left(fed, conf) == []


# --- the command ----------------------------------------------------------------------------------


@pytest.mark.parametrize("private", [True, False])
def test_the_record_lies_where_the_run_looks_for_it(
    cfg, conf, own, tmp_path, monkeypatch, capsys, private
) -> None:
    """A run of private tasks has a root of its own (`private_root`): so has its scan."""
    words = tmp_path / "words.txt"
    words.write_text("nothing-of-this\n")
    words.chmod(0o600)
    cfg = replace(cfg, scan=ScanConf(tokens_file=str(words)), artefact_root=tmp_path / "ordinary")
    monkeypatch.setattr(scan, "load_config", lambda path: cfg)
    monkeypatch.setattr(scan, "with_offer", lambda cfg, mode: cfg)
    monkeypatch.setenv("K2VAL_EXTRA_SCENARIOS", str(tmp_path / "tasks"))
    monkeypatch.delenv("K2VAL_EXTRA_ROOT", raising=False)
    monkeypatch.setattr(scan, "private_ids", lambda: frozenset({"X1"} if private else ()))
    own(example())

    async def one(cfg, conf, *rest):
        clean = scan.ScanResult({"prompts": {"tokens": 0, "patterns": 0}})
        return scan.build_record(cfg, conf, clean, 1, 0)

    monkeypatch.setattr(scan, "_scan_one", one)
    assert scan.scan_main(["--models", conf.name]) == 0
    root = tmp_path / ("tasks/artefacts" if private else "ordinary")
    (path,) = tmp_path.rglob("scans/**/*.json")
    assert path.parent == scan.scans_dir(root, conf.name)
    assert "with the extra tasks X1, 8 trials of each" in capsys.readouterr().out
