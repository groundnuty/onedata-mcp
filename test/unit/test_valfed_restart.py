"""`make valfed-restart`, and the QoS traverse slot counter's probe (design/27; Onedata finding 28).

On 2026-12-21 every new QoS requirement stayed `pending`: on both providers the `qos_traverse`
scheduler record held `ongoing_tasks` at its limit of 10 with nothing ongoing, and
`reset_node_ongoing_tasks` cleared it. No container is touched here: `docker exec` and the Docker
CLI are faked. The probe's sample outputs are the operator's, read live on 2026-12-21 (an idle
record, and an empty ongoing listing); a non-empty listing has no live sample and is tested on
fakes only.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from benchmark.valfed import valfed


@pytest.fixture(autouse=True)
def _the_ca_bundle_stays_in_the_test(monkeypatch: pytest.MonkeyPatch) -> None:
    """`valfed.check` points SSL_CERT_FILE at its bundle for the rest of the process. Set here
    first, monkeypatch puts it back: a later test's TLS client would find no such file."""
    monkeypatch.setenv("SSL_CERT_FILE", "")


LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"
LOCAL_NODE = f"op_worker@node1.{LOCAL}.omcp-val.test"
OWNER_NODE = f"op_worker@node1.{OWNER}.omcp-val.test"

# The operator's commands of 2026-12-21, as typed in a shell: each one's script is the part
# `bash -c` receives once the shell has removed the single quotes.
OPERATOR_PROBE = (
    ". /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms datastore_model "
    'get "#{model => traverse_tasks_scheduler}. <<\\"qos_traverse\\">>."'
)
OPERATOR_RESET = (
    ". /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms "
    'traverse_tasks_scheduler reset_node_ongoing_tasks "<<\\"qos_traverse\\">>. '
    "'op_worker@node1.<provider>.omcp-val.test'.\""
)
OPERATOR_ONGOING = (
    ". /usr/lib/op_worker/lib/env.sh; cd $RUNNER_BASE_DIR; $NODETOOL rpcterms traverse_task_list "
    'list "<<\\"qos_traverse\\">>. ongoing."'
)


def record(ongoing: int, node: str = LOCAL_NODE, node_count: int | None = None, wrap=False) -> str:
    """The probe's output, in the form the operator read it (the idle sample of 2026-12-21),
    or pretty-printed over lines as `~p` does for a long term."""
    count = ongoing if node_count is None else node_count
    sep = ",\n                                        " if wrap else ","
    return (
        '{ok,{document,<<"qos_traverse">>,{traverse_tasks_scheduler,<<"qos_traverse">>,'
        f"{ongoing}{sep}#{{'{node}' => {count}}}{sep}10,10,[],['{node}']}},"
        '<<"some">>,[],1,true}}\n'
    )


IDLE_LIST = "{ok,[],#{}}\n"  # the operator's sample, 2026-12-21
BUSY_LIST = '{ok,[<<"9f3c1a">>,<<"77ab02">>],#{token => <<"next">>}}\n'  # fakes only


def test_the_scripts_are_the_operator_s() -> None:
    assert valfed.SCHEDULER_PROBE == OPERATOR_PROBE
    assert valfed.ONGOING_PROBE == OPERATOR_ONGOING
    for provider, node in ((LOCAL, LOCAL_NODE), (OWNER, OWNER_NODE)):
        assert valfed.node_name(provider) == node
        assert valfed.reset_script(node) == OPERATOR_RESET.replace("<provider>", provider)


@pytest.mark.parametrize("node", ["op_worker@x'; rm -rf /", "x@y", "op_worker@a b", ""])
def test_the_reset_takes_only_a_node_name(node: str) -> None:
    with pytest.raises(valfed.ValfedError):
        valfed.reset_script(node)


def test_exec_in_runs_docker_exec_with_an_argv_list(monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[Any] = []

    def run(argv, **kw):
        runs.append((argv, kw))
        return SimpleNamespace(returncode=0, stdout=IDLE_LIST, stderr="")

    monkeypatch.setattr(valfed.subprocess, "run", run)
    assert valfed.exec_in("c1", valfed.ONGOING_PROBE) == IDLE_LIST
    argv, kw = runs[0]
    assert argv == ["docker", "exec", "c1", "bash", "-c", OPERATOR_ONGOING]
    assert "shell" not in kw and kw["timeout"] == valfed.EXEC_TIMEOUT_S


def test_exec_in_fails_loud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        valfed.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="Node is not running!"),
    )
    with pytest.raises(valfed.ValfedError, match="Node is not running"):
        valfed.exec_in("c1", "x")

    def slow(*a, **k):
        raise valfed.subprocess.TimeoutExpired("docker", 90)

    monkeypatch.setattr(valfed.subprocess, "run", slow)
    with pytest.raises(valfed.ValfedError, match="longer than"):
        valfed.exec_in("c1", "x")


# --- parsing ---------------------------------------------------------------------------------


@pytest.mark.parametrize("wrap", [False, True])
def test_the_record_is_read(wrap: bool) -> None:
    assert valfed.parse_scheduler(record(0, wrap=wrap)) == (0, {LOCAL_NODE: 0}, 10, 10)
    assert valfed.parse_scheduler(record(10, wrap=wrap)) == (10, {LOCAL_NODE: 10}, 10, 10)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "RPC to 'op_worker@node1' failed: nodedown",
        "{error,not_found}",
        '{ok,{document,<<"qos_traverse">>,{traverse_tasks_scheduler,<<"other">>,10,#{},10,10}}}',
    ],
)
def test_an_unread_record_is_an_error_never_not_pinned(text: str) -> None:
    with pytest.raises(valfed.ValfedError):
        valfed.parse_scheduler(text)


def test_the_ongoing_listing_is_read() -> None:
    assert valfed.parse_ongoing(IDLE_LIST) == 0
    assert valfed.parse_ongoing("{ok, [ ], #{}}") == 0
    assert valfed.parse_ongoing(BUSY_LIST) == 2
    for text in ("", "{error,timeout}", "{ok,[foo],#{}}", "badrpc"):
        with pytest.raises(valfed.ValfedError):
            valfed.parse_ongoing(text)


# --- the probe -------------------------------------------------------------------------------


def _fake_exec(monkeypatch: pytest.MonkeyPatch, answers: dict[str, list[Any]]) -> list[tuple]:
    """`exec_in` answering each script from its list in turn (an Exception is raised)."""
    calls: list[tuple] = []

    def run(cid: str, script: str) -> str:
        calls.append((cid, script))
        key = "reset" if "reset_node_ongoing_tasks" in script else script
        answer = answers[key].pop(0) if len(answers[key]) > 1 else answers[key][0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(valfed, "exec_in", run)
    return calls


@pytest.mark.parametrize(
    "scheduler, listing, pinned, words",
    [
        (record(0), IDLE_LIST, False, "ok (0 of 10 slots taken, 0 of 10 on its node)"),
        (record(10), IDLE_LIST, True, "PINNED (10 of 10 slots taken"),
        (record(3, node_count=10), IDLE_LIST, True, "PINNED"),  # the node's own limit
        (record(10), BUSY_LIST, False, "2 tasks ongoing: busy"),
        (record(10), valfed.ValfedError("timeout"), False, "ongoing tasks could not be read"),
        (valfed.ValfedError("nodedown"), IDLE_LIST, False, "not read (scheduler: nodedown)"),
        ("garbage", IDLE_LIST, False, "not read (scheduler: the probe's output is not the whole"),
        (record(10, node=OWNER_NODE), IDLE_LIST, False, "not read (the record counts the nodes"),
    ],
)
def test_the_probe_reports_and_marks_only_the_finding_s_state_pinned(
    monkeypatch: pytest.MonkeyPatch, scheduler: Any, listing: Any, pinned: bool, words: str
) -> None:
    _fake_exec(monkeypatch, {valfed.SCHEDULER_PROBE: [scheduler], valfed.ONGOING_PROBE: [listing]})
    state = valfed.probe_pool("c1", LOCAL)
    assert state.pinned is pinned
    assert words in state.line()


def test_a_pinned_counter_is_read_again_then_reset_with_the_operator_s_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slept: list[float] = []
    monkeypatch.setattr(valfed.time, "sleep", slept.append)
    calls = _fake_exec(
        monkeypatch,
        {
            valfed.SCHEDULER_PROBE: [record(10), record(10), record(0)],
            valfed.ONGOING_PROBE: [IDLE_LIST],
            "reset": ["ok\n"],
        },
    )
    after = valfed.reset_if_pinned("c1", valfed.probe_pool("c1", LOCAL))
    assert slept == [valfed.SETTLE_S]
    resets = [script for _, script in calls if "reset_node_ongoing_tasks" in script]
    assert resets == [OPERATOR_RESET.replace("<provider>", LOCAL)]
    assert not after.at_limit and "ok (0 of 10" in after.line()


@pytest.mark.parametrize("second", [record(9), record(10)])
def test_no_reset_when_the_second_read_is_not_pinned(
    monkeypatch: pytest.MonkeyPatch, second: str
) -> None:
    monkeypatch.setattr(valfed.time, "sleep", lambda s: None)
    listing = [IDLE_LIST, IDLE_LIST] if second == record(9) else [IDLE_LIST, BUSY_LIST]
    calls = _fake_exec(
        monkeypatch,
        {valfed.SCHEDULER_PROBE: [record(10), second], valfed.ONGOING_PROBE: listing},
    )
    valfed.reset_if_pinned("c1", valfed.probe_pool("c1", LOCAL))
    assert not any("reset_node_ongoing_tasks" in script for _, script in calls)


def test_nothing_is_reset_for_a_busy_or_unread_counter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(valfed.time, "sleep", lambda s: pytest.fail("no second read"))
    for listing in (BUSY_LIST, valfed.ValfedError("timeout")):
        calls = _fake_exec(
            monkeypatch, {valfed.SCHEDULER_PROBE: [record(10)], valfed.ONGOING_PROBE: [listing]}
        )
        valfed.reset_if_pinned("c1", valfed.probe_pool("c1", LOCAL))
        assert not any("reset_node_ongoing_tasks" in script for _, script in calls)


# --- status and check ------------------------------------------------------------------------


def test_status_reports_the_counters_and_a_failed_probe_does_not_fail_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setattr(valfed, "containers", lambda: [("z", "zone"), ("c1", LOCAL), ("c2", OWNER)])
    monkeypatch.setattr(valfed, "caps_table", lambda: ["caps"])
    monkeypatch.setattr(valfed, "load5", lambda: 1.0)
    _fake_exec(
        monkeypatch,
        {valfed.SCHEDULER_PROBE: [record(10)], valfed.ONGOING_PROBE: [IDLE_LIST]},
    )
    home = valfed.Home(tmp_path)  # no core: the tool's own status is skipped
    valfed.status(home)
    out = capsys.readouterr().out
    assert f"qos_traverse {LOCAL}: PINNED" in out

    def broken() -> list:
        raise RuntimeError("docker is not reachable")

    monkeypatch.setattr(valfed, "pool_states", broken)
    valfed.status(home)  # does not raise
    assert "qos_traverse: not read (docker is not reachable)" in capsys.readouterr().out


def test_check_stops_before_the_fixtures_when_a_counter_is_pinned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    panel = tmp_path / "panel.toml"
    panel.write_text("")
    monkeypatch.setattr(valfed, "PANEL_CONFIG", panel)
    cfg = SimpleNamespace(federation=SimpleNamespace())
    monkeypatch.setattr("benchmark.k2val.config.load_config", lambda path: cfg)
    monkeypatch.setattr(valfed, "require_panel_names", lambda federation: None)
    monkeypatch.setattr(valfed, "ROLES", ())
    monkeypatch.setattr(valfed, "facts", lambda home: {})
    monkeypatch.setattr(valfed, "require_labels", lambda home, found: None)
    monkeypatch.setattr(
        valfed,
        "pool_states",
        lambda: [
            valfed.PoolState(LOCAL, LOCAL_NODE, 10, 10, 10, 10, 0),
            valfed.PoolState(OWNER, OWNER_NODE, 1, 10, 1, 10, 0),
        ],
    )
    monkeypatch.setattr(valfed, "_fixture_check", lambda cfg: pytest.fail("no fixture built"))
    with pytest.raises(valfed.ValfedError, match=r"\['vistula-dc'\].*make valfed-restart"):
        valfed.check(valfed.Home(tmp_path))


def test_check_goes_on_when_the_counter_is_busy_or_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    panel = tmp_path / "panel.toml"
    panel.write_text("")
    monkeypatch.setattr(valfed, "PANEL_CONFIG", panel)
    monkeypatch.setattr(
        "benchmark.k2val.config.load_config",
        lambda path: SimpleNamespace(federation=SimpleNamespace()),
    )
    monkeypatch.setattr(valfed, "require_panel_names", lambda federation: None)
    monkeypatch.setattr(valfed, "ROLES", ())
    monkeypatch.setattr(valfed, "facts", lambda home: {})
    monkeypatch.setattr(valfed, "require_labels", lambda home, found: None)
    monkeypatch.setattr(
        valfed,
        "pool_states",
        lambda: [
            valfed.PoolState(LOCAL, LOCAL_NODE, 10, 10, 10, 10, 2),
            valfed.PoolState(OWNER, OWNER_NODE, problem="nodedown"),
        ],
    )
    built: list = []

    async def fixtures(cfg):
        built.append(cfg)

    monkeypatch.setattr(valfed, "_fixture_check", fixtures)
    valfed.check(valfed.Home(tmp_path))
    assert built


# --- the restart -----------------------------------------------------------------------------


class Docker:
    """The Docker CLI and `inspect`, faked: a restart starts the container again (a new
    StartedAt) and it reports healthy on the next look, unless `stuck` names it."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.started = {"z": "t0", "c1": "t0", "c2": "t0"}
        self.stuck: set[str] = set()
        self.fail_restart: set[str] = set()

    def docker(self, *args: str) -> str:
        self.calls.append(args)
        if args[0] == "restart":
            cid = args[-1]
            if cid in self.fail_restart:
                raise valfed.subprocess.CalledProcessError(1, ["docker", *args])
            self.started[cid] = f"t{len(self.calls)}"
        return ""

    def inspect(self, cid: str) -> dict:
        health = "starting" if cid in self.stuck else "healthy"
        return {"State": {"StartedAt": self.started[cid], "Status": "running",
                          "Health": {"Status": health}}}  # fmt: skip


@pytest.fixture
def docker(monkeypatch: pytest.MonkeyPatch) -> Docker:
    fake = Docker()
    monkeypatch.setattr(valfed, "docker", fake.docker)
    monkeypatch.setattr(valfed, "inspect", fake.inspect)
    monkeypatch.setattr(valfed, "containers", lambda: [("z", "zone"), ("c1", LOCAL), ("c2", OWNER)])
    monkeypatch.setattr(valfed, "apply_caps", lambda quiet=False: fake.calls.append(("caps",)))
    monkeypatch.setattr(valfed, "guard", lambda fresh: None)
    monkeypatch.setattr(valfed, "load5", lambda: 1.0)
    clock = SimpleNamespace(now=0.0)

    def sleep(seconds: float) -> None:
        clock.now += seconds

    monkeypatch.setattr(valfed, "time", SimpleNamespace(sleep=sleep, monotonic=lambda: clock.now))
    return fake


def test_restart_takes_the_providers_one_at_a_time_then_resets_a_pinned_counter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, docker: Docker
) -> None:
    calls = _fake_exec(
        monkeypatch,
        {
            valfed.SCHEDULER_PROBE: [record(10), record(10), record(0), record(0, OWNER_NODE)],
            valfed.ONGOING_PROBE: [IDLE_LIST],
            "reset": ["ok\n"],
        },
    )
    valfed.restart(valfed.Home(tmp_path))
    restarts = [c for c in docker.calls if c[0] == "restart"]
    # the layout's order, each with the core's stop grace; the Onezone is not restarted
    assert restarts == [("restart", "-t", "120", "c1"), ("restart", "-t", "120", "c2")]
    # the CPU caps re-applied after each start
    first, second = docker.calls.index(restarts[0]), docker.calls.index(restarts[1])
    assert ("caps",) in docker.calls[first:second] and ("caps",) in docker.calls[second:]
    resets = [(cid, s) for cid, s in calls if "reset_node_ongoing_tasks" in s]
    assert resets == [("c1", OPERATOR_RESET.replace("<provider>", LOCAL))]
    assert not (tmp_path / "HOLD").exists()


def test_restart_is_refused_while_held_and_never_makes_hold(tmp_path: Path, docker: Docker) -> None:
    (tmp_path / "HOLD").write_text("")
    with pytest.raises(valfed.ValfedError, match="held; nothing restarted"):
        valfed.restart(valfed.Home(tmp_path))
    assert docker.calls == []
    (tmp_path / "HOLD").unlink()


def test_restart_stops_when_hold_appears_between_the_providers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, docker: Docker
) -> None:
    real = docker.docker

    def and_hold(*args: str) -> str:
        out = real(*args)
        if args[0] == "restart":
            (tmp_path / "HOLD").write_text("")  # guard.sh's, not ours
        return out

    monkeypatch.setattr(valfed, "docker", and_hold)
    with pytest.raises(valfed.ValfedError, match="appeared"):
        valfed.restart(valfed.Home(tmp_path))
    assert [c[-1] for c in docker.calls if c[0] == "restart"] == ["c1"]


def test_a_provider_that_does_not_come_back_stops_the_restart(
    tmp_path: Path, docker: Docker
) -> None:
    docker.stuck.add("c1")
    with pytest.raises(valfed.ValfedError, match=f"{LOCAL} did not report healthy"):
        valfed.restart(valfed.Home(tmp_path))
    assert [c[-1] for c in docker.calls if c[0] == "restart"] == ["c1"]


def test_a_failed_restart_starts_the_provider_again(tmp_path: Path, docker: Docker) -> None:
    docker.fail_restart.add("c1")
    with pytest.raises(valfed.ValfedError, match="started it again"):
        valfed.restart(valfed.Home(tmp_path))
    assert ("start", "c1") in docker.calls
    assert not any(c == ("restart", "-t", "120", "c2") for c in docker.calls)


def test_restart_refuses_a_missing_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, docker: Docker
) -> None:
    monkeypatch.setattr(valfed, "containers", lambda: [("z", "zone"), ("c1", LOCAL)])
    with pytest.raises(valfed.ValfedError, match="nothing restarted"):
        valfed.restart(valfed.Home(tmp_path))
    assert docker.calls == []


def test_wait_restarted_needs_a_new_start_and_healthy(docker: Docker) -> None:
    # not started again: the old healthy state does not count
    assert valfed.wait_restarted("c1", "t0", timeout_s=30) is False
    docker.started["c1"] = "t9"
    assert valfed.wait_restarted("c1", "t0", timeout_s=30) is True
    docker.stuck.add("c1")
    assert valfed.wait_restarted("c1", "t0", timeout_s=30) is False


def test_the_restart_is_a_make_target() -> None:
    makefile = (valfed.REPO / "Makefile").read_text()
    assert "valfed-restart:\n\t$(VALFED) restart" in makefile
    assert "restart" in valfed.COMMANDS


# --- the external review's cases -------------------------------------------------------------

WHOLE = record(10)


@pytest.mark.parametrize(
    "text",
    [
        WHOLE[: WHOLE.index("10,10,") + len("10,10,")],  # cut after the limits
        WHOLE[:-4],  # cut before the closing braces
        "{badrpc,{'EXIT',{function_clause," + WHOLE[4:-3] + "}}}",  # a record inside an error
        WHOLE.replace("'" + LOCAL_NODE + "' => 10", "'" + LOCAL_NODE + "' => 10, garbage"),
        WHOLE.replace("{ok,{document,", "{ok,{other,"),
    ],
)
def test_a_partial_or_wrapped_record_is_not_read(text: str) -> None:
    with pytest.raises(valfed.ValfedError):
        valfed.parse_scheduler(text)


@pytest.mark.parametrize(
    "text",
    [
        "{ok,[],",  # cut
        "{ok,[]",
        '{ok,[],#{token => <<"next">>}}',  # an empty page that says more may follow
        '{ok,[<<"9f3c1a">>,',  # cut inside the list
        '{ok,[<<"9f3c1a">>],#{}',  # cut before the last brace
        "{ok,[],#{}}\n{ok,[],#{}}",  # two terms
    ],
)
def test_a_partial_ongoing_listing_is_not_read(text: str) -> None:
    with pytest.raises(valfed.ValfedError):
        valfed.parse_ongoing(text)


def test_a_record_counting_another_node_too_is_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    both = record(10).replace(
        "#{'" + LOCAL_NODE + "' => 10}", "#{'" + LOCAL_NODE + "' => 0,'" + OWNER_NODE + "' => 10}"
    )
    _fake_exec(monkeypatch, {valfed.SCHEDULER_PROBE: [both], valfed.ONGOING_PROBE: [IDLE_LIST]})
    state = valfed.probe_pool("c1", LOCAL)
    assert not state.pinned and "the record counts the nodes" in state.line()


def test_a_reset_that_does_not_answer_ok_fails_loud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(valfed.time, "sleep", lambda s: None)
    _fake_exec(
        monkeypatch,
        {
            valfed.SCHEDULER_PROBE: [record(10)],
            valfed.ONGOING_PROBE: [IDLE_LIST],
            "reset": ["{error,not_found}\n"],
        },
    )
    with pytest.raises(valfed.ValfedError, match="did not answer ok"):
        valfed.reset_if_pinned("c1", valfed.probe_pool("c1", LOCAL))


def test_a_failed_start_after_a_failed_restart_says_the_provider_may_be_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, docker: Docker
) -> None:
    docker.fail_restart.add("c1")
    real = docker.docker

    def start_fails(*args: str) -> str:
        if args[0] == "start":
            docker.calls.append(args)
            raise valfed.subprocess.CalledProcessError(1, ["docker", *args])
        return real(*args)

    monkeypatch.setattr(valfed, "docker", start_fails)
    with pytest.raises(valfed.ValfedError, match="may be stopped"):
        valfed.restart(valfed.Home(tmp_path))
    assert ("start", "c1") in docker.calls


def test_the_restart_fails_when_a_counter_is_still_pinned_after_its_reset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, docker: Docker
) -> None:
    _fake_exec(
        monkeypatch,
        {
            valfed.SCHEDULER_PROBE: [record(10)],  # pinned on every read, the reset's after too
            valfed.ONGOING_PROBE: [IDLE_LIST],
            "reset": ["ok\n"],
        },
    )
    with pytest.raises(valfed.ValfedError, match="still pinned"):
        valfed.restart(valfed.Home(tmp_path))


def test_wait_restarted_is_false_when_it_stopped_after_starting(docker: Docker) -> None:
    docker.started["c1"] = "t9"
    real = docker.inspect
    docker.inspect = lambda cid: {"State": {**real(cid)["State"], "Status": "exited"}}
    valfed.inspect = docker.inspect  # the fixture patched valfed.inspect with the old bound one
    assert valfed.wait_restarted("c1", "t0", timeout_s=30) is False


# --- the probe's real output (the coordinator, vistula-dc, healthy, ~10:30Z on 2026-12-21) ----
#
# rc 0, 280 bytes, 6 lines each ending in "\n", indented with spaces, nothing before or after.
# In the pinned state the record read 10 in the two count positions (`...,<<"qos_traverse">>,10,`
# and `=> 10}`); the owner's output has the same shape with its own node.
LIVE_IDLE = (
    '{ok,{document,<<"qos_traverse">>,\n'
    '        {traverse_tasks_scheduler,<<"qos_traverse">>,0,\n'
    "            #{'op_worker@node1.vistula-dc.omcp-val.test' => 0},\n"
    "            10,10,[],\n"
    "            ['op_worker@node1.vistula-dc.omcp-val.test']},\n"
    "        <<>>,[],[],null,null,false,false,2}}\n"
)
LIVE_PINNED = LIVE_IDLE.replace('<<"qos_traverse">>,0,', '<<"qos_traverse">>,10,').replace(
    "=> 0}", "=> 10}"
)


def test_the_live_record_is_read_as_the_operator_printed_it() -> None:
    assert len(LIVE_IDLE.encode()) == 280 and LIVE_IDLE.count("\n") == 6
    assert valfed.parse_scheduler(LIVE_IDLE) == (0, {LOCAL_NODE: 0}, 10, 10)
    assert valfed.parse_scheduler(LIVE_PINNED) == (10, {LOCAL_NODE: 10}, 10, 10)
    owner = LIVE_IDLE.replace(LOCAL, OWNER)
    assert valfed.parse_scheduler(owner) == (0, {OWNER_NODE: 0}, 10, 10)


@pytest.mark.parametrize(
    "scheduler, provider, pinned, words",
    [
        (LIVE_IDLE, LOCAL, False, "ok (0 of 10 slots taken, 0 of 10 on its node)"),
        (LIVE_PINNED, LOCAL, True, "PINNED (10 of 10 slots taken, 10 of 10 on its node"),
        (LIVE_PINNED.replace(LOCAL, OWNER), OWNER, True, "PINNED"),
    ],
)
def test_the_live_shapes_probe_as_ok_and_pinned(
    monkeypatch: pytest.MonkeyPatch, scheduler: str, provider: str, pinned: bool, words: str
) -> None:
    _fake_exec(
        monkeypatch, {valfed.SCHEDULER_PROBE: [scheduler], valfed.ONGOING_PROBE: [IDLE_LIST]}
    )
    state = valfed.probe_pool("c1", provider)
    assert state.pinned is pinned and words in state.line(), state.line()
