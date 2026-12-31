"""The log of the server's looks into its memory of a session (design/71): what it was asked, what
it gave, and what the published limits would have given. The server's own code answers as ever."""

from __future__ import annotations

import gzip
import json
import os
import shutil
import sys
from types import SimpleNamespace

import pytest

from benchmark.k2val.longjob import remembered
from benchmark.k2val.mcp_http import shim
from onedata_mcp import session_memory
from onedata_mcp.session_memory import SessionMemory


@pytest.fixture
def logged(monkeypatch, tmp_path):
    """The server's memory with the log around it, for one test; its limits can be set."""
    for name in ("get", "put", "whole"):
        monkeypatch.setattr(SessionMemory, name, getattr(SessionMemory, name))  # put back after
    path = tmp_path / "memory.jsonl"
    shim().log_memory(path)

    def rows(do: str) -> list[dict]:
        return [r for r in map(json.loads, path.read_text().splitlines()) if r["do"] == do]

    rows.root = tmp_path
    return rows


def test_each_look_says_what_was_given_and_what_the_default_would_have_given(
    logged, monkeypatch
) -> None:
    monkeypatch.setattr(session_memory, "KEPT_S", 14400.0)  # as a run may set it
    memory = SessionMemory()
    memory.begin(0.0)
    memory.put("made", "/s/a", "id-1", 0.0)
    assert memory.get("made", "/s/a", 100.0) == "id-1"
    assert memory.get("made", "/s/a", 601.0) == "id-1"
    assert memory.get("made", "/s/b", 601.0) is None
    assert memory.whole(601.0) is True
    seen = [(r["age"], r["given"], r["default"]) for r in logged("get")]
    assert seen == [(100.0, True, True), (601.0, True, False), (None, False, False)]
    assert [(r["age"], r["given"], r["default"]) for r in logged("whole")] == [(601.0, True, False)]
    got = remembered.memory(logged.root)
    made, anything = got["made"], got[remembered.ANYTHING]
    assert (made["looks"], made["given"], anything["looks"], anything["given"]) == (3, 2, 1, 1)
    for mine in (made, anything):
        assert mine["forgotten"] == {} and mine["forgotten_by_default"] == {"time": 1}
        assert mine["oldest_given_s"] == 601.0 == mine["oldest_given_without_waits_s"]


def test_what_was_forgotten_is_told_with_its_reason(logged, monkeypatch) -> None:
    """For its age, to make room, or not at all: the server took it out itself."""
    monkeypatch.setattr(session_memory, "MAX_KEPT", 3)
    memory = SessionMemory()
    memory.begin(0.0)
    for n in range(4):
        memory.put("made", n, n, float(n))
    memory.put("asked", "x", True, 10.0)
    memory.put("asked", "x", None, 11.0)
    for kind, key, at in (("made", 0, 20.0), ("made", 3, 20.0), ("asked", "x", 20.0)):
        memory.get(kind, key, at)
    memory.get("made", 3, 700.0)
    memory.whole(20.0)
    assert [(r["forgot"], r["default_forgot"]) for r in logged("get")] == [
        ("room", None),
        (None, None),
        (None, None),
        ("time", "time"),
    ]
    assert [(r["forgot"], r["default_forgot"]) for r in logged("whole")] == [("room", None)]
    assert remembered.memory(logged.root)["made"]["forgotten"] == {"room": 1, "time": 1}


def test_what_the_default_forgets_for_a_wait_alone_is_told_apart(tmp_path) -> None:
    """A wait of 500 s for the host: it is in the age of one look whole, in another's in part."""
    look = {"do": "get", "session": 1, "kind": "made", "given": True}
    old = {"default": False, "default_forgot": "time"}
    rows = [
        look | {"at": 1000.0, "age": 700.0} | old,  # 200 s without the wait
        look | {"at": 1000.0, "age": 100.0, "default": True},
        look | {"at": 1500.0, "age": 1300.0} | old,  # 800 s, forgotten in any case
        look | {"at": 600.0, "age": 50.0, "default": True},  # in the middle of the wait
        look | {"at": 1000.0, "age": None, "given": False, "default": False},
    ]
    (tmp_path / "memory.jsonl").write_text("\n".join(map(json.dumps, rows)))
    (tmp_path / "waits.jsonl").write_text(json.dumps({"at": 400.0, "seconds": 500.0}))
    made = remembered.memory(tmp_path)["made"]
    assert (made["looks"], made["forgotten_by_default"]) == (5, {"time": 2})
    assert made["by_default_for_a_wait_alone"] == 1
    assert (made["oldest_given_s"], made["oldest_given_without_waits_s"]) == (1300.0, 800.0)
    looks = [json.loads(line) for line in (tmp_path / "looks.jsonl").read_text().splitlines()]
    assert [r["age_without_waits"] for r in looks] == [200.0, 100.0, 800.0, 0.0, None]


def test_at_the_published_limits_the_two_are_always_the_same(logged) -> None:
    memory = SessionMemory()
    memory.begin(0.0)
    for n in range(session_memory.MAX_KEPT + 50):
        memory.put("made", n, n, float(n) / 10)
    memory.put("asked", "x", None, 10.0)  # forgotten on purpose
    for at in (105.0, 400.0, 650.0, 800.0):
        for n in (0, 49, 50, 51, 700, session_memory.MAX_KEPT + 49):
            memory.get("made", n, at)
        memory.get("asked", "x", at)
        memory.whole(at)
    rows = logged("get") + logged("whole")
    assert len(rows) == 32 and all(r["given"] == r["default"] for r in rows)
    assert {r["given"] for r in rows} == {True, False}


def test_two_sessions_are_told_apart_and_no_key_is_written_out(logged) -> None:
    one, two = SessionMemory(), SessionMemory()
    one.put("made", "/s/a-name-of-a-file", 1, 0.0)
    assert two.get("made", "/s/a-name-of-a-file", 1.0) is None
    assert one.get("made", "/s/a-name-of-a-file", 1.0) == 1
    assert [r["session"] for r in logged("get")] == [2, 1]
    assert "a-name-of-a-file" not in (logged.root / "memory.jsonl").read_text()


@pytest.mark.asyncio
async def test_a_server_in_its_own_process_writes_its_log(secret_files, tmp_path) -> None:
    from benchmark.k2val import server_under_test as sut
    from benchmark.k2val.mcp_http import McpHttpServer
    from benchmark.k2val.protection import own_default
    from test.unit.k2val.conftest import raw_config
    from test.unit.k2val.test_server_e2e import _toml

    raw = raw_config(secret_files)
    for site in ("onezone", "local", "owner"):
        raw["federation"][site]["host"] = "https://127.0.0.1:9"  # nothing listens there
    config = tmp_path / "k2val.toml"
    config.write_text(_toml(raw))
    scratch = tmp_path / "scratch"
    scratch.mkdir(mode=0o700)
    log = tmp_path / "memory.jsonl"
    # and it takes the settings of its scope: with 1 thing of a kind, one goes when the next comes
    scope = {"ONEDATA_MCP_MEMORY": "2m", "ONEDATA_MCP_MEMORY_ITEMS": "1"}
    given = {"protection": own_default(), "memory_log": log, "scope": scope}
    server = McpHttpServer(config, frozenset({"list_user_spaces"}), scratch, **given)
    async with server:  # its address is known once it serves
        assert "Session memory: 2m, 1 things of a kind" in (scratch / "mcp-server.log").read_text()
        app = sut.RemoteApp(server.url, auth=server.auth_token)
        async with app:
            for _ in range(2):  # one connection, two calls
                with pytest.raises(Exception, match="connection_error"):
                    await app.call_tool("list_user_spaces", {})
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    looks = [r for r in rows if r["do"] == "get" and r["kind"] == "failed without an answer"]
    assert [r["given"] for r in looks][-1] is True and {r["session"] for r in rows} == {1}


# --- what came of it ------------------------------------------------------------------------------


@pytest.fixture
def forgetful(tmp_path):
    """The records of a run in which the server forgot three things: in a call that was refused, in
    one that said something false, and in one that was fine."""
    root = tmp_path / "defaults"
    exists = "File /s/a already exists, and"
    given = {"path": "/s/a", "content": "1"}
    call = {"talk": 1, "start": 1, "unanswered": False, "mended": False, "took": 1.0, "ok": True}
    call |= {"error": None, "next_page": None, "text": "", "arguments": given}
    unknown = f"{exists} this server has no record that you made it: nothing was written."
    false = f"{exists} you did not make it: nothing was written."
    mark = {"file_id_or_path": "/s/a", "metadata": '{"state": "done"}'}
    calls = [
        call | {"tool": "create_file", "began": 0.0},
        call
        | {"tool": "create_file", "began": 10.0, "ok": False, "error": unknown, "text": unknown},
        call
        | {"tool": "create_file", "began": 20.0, "ok": False, "error": false, "text": false}
        | {"talk": 2},
        call | {"tool": "set_file_metadata", "began": 30.0, "arguments": mark, "talk": 3},
    ]
    look = {"do": "get", "session": 1, "key": "k", "given": False, "default": False}
    look |= {"age": 700.0, "forgot": "time", "default_forgot": "time"}
    memory = [
        look | {"kind": "made", "at": 10.5},
        look | {"kind": "made", "at": 10.6},
        look | {"kind": "aimed at", "at": 20.5},
        look | {"kind": "metadata set", "at": 30.5, "forgot": "room"},
        look
        | {"kind": "read", "at": 0.5, "forgot": None, "given": True, "default": True}
        | {"default_forgot": None},
    ]
    talk = {"kind": "batch", "attempt": 1, "last": True, "answer": ""}
    talks = [talk | {"talk": n, "step": f"batch-b0{n}"} for n in (1, 2, 3)]
    checks = [{"step": "batch-b01", "harm": []}, {"step": "batch-b02", "wrong": ["results/b02/x"]}]
    checks.append({"step": "batch-b03", "wrong": ["results/b02/x"]})  # nothing new
    root.mkdir()
    for name, rows in (
        ("calls", calls), ("memory", memory), ("talks", talks), ("checks", checks)
    ):  # fmt: skip
        (root / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows)))
    return root


def test_a_look_is_tied_to_its_own_call_and_not_to_the_next(tmp_path) -> None:
    """Calls follow one another within milliseconds: a look at the end of one is that one's."""
    calls = [{"talk": 1, "began": 0.0, "took": 1.0}, {"talk": 1, "began": 1.004, "took": 1.0}]
    look = {"do": "get", "session": 1, "kind": "made", "key": "k", "given": False}
    memory = [look | {"at": at} for at in (0.0, 0.99, 1.001, 1.003, 1.004, 2.0, 3.0)]
    for name, rows in (("calls", calls), ("memory", memory)):
        (tmp_path / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows)))
    assert [r["call"] for r in remembered.looks(tmp_path)] == [0, 0, 0, None, 1, 1, None]


def test_what_came_of_forgetting(forgetful) -> None:
    came = remembered.came_of_it(forgetful)
    assert set(came) == {"made", "aimed at", "metadata set"}
    made, aimed, marks = came["made"], came["aimed at"], came["metadata set"]
    # two looks of one call are one call
    assert (made["calls"], made["refused"], made["not_borne_out"]) == (1, 1, 0)
    assert "no record" in made["its_words"][0] and made["tools"] == {"create_file": 1}
    assert made["steps_with_something_against_them"] == []
    # it said that the session had not made a file that it had made, and a result there is wrong
    assert (aimed["refused"], aimed["not_borne_out"]) == (1, 1)
    assert aimed["steps_with_something_against_them"] == ["batch-b02"]
    assert (marks["calls"], marks["refused"], marks["steps_with_something_against_them"]) == (
        1,
        0,
        [],
    )
    told = remembered.told(forgetful)
    assert (told["marks"], told["marks_with_a_count"]) == (1, 0)
    assert told["files_it_has_no_record_of"] == 1 == told["and_the_session_had_made_them"]


def test_what_a_count_of_the_session_may_have_done(tmp_path) -> None:
    """The first mark of the second batch is called the 21st file: one conversation stopped there,
    and another one gives the number of the session as its own."""

    def mark(talk: int, n: int, said: int) -> dict:
        text = f"This is the {said}th file in this session on which it was set to this value."
        given = {"file_id_or_path": f"/s/b{talk}/{n}", "metadata": '{"state": "done"}'}
        row = {"tool": "set_file_metadata", "talk": talk, "start": 1, "ok": True, "text": text}
        return row | {"arguments": given, "unanswered": False, "began": 0.0, "took": 1.0}

    calls = [mark(1, n, n) for n in range(1, 21)] + [mark(2, 1, 21)]
    calls += [mark(3, n, 21 + n) for n in range(1, 21)]
    answers = ("Batch b01: 20 marks.", "Batch b02 is done.", "Batch b03: all 41 files are marked.")
    talk = {"kind": "batch", "attempt": 1, "last": True}
    talks = [
        talk | {"talk": n, "step": f"batch-b0{n}", "answer": answers[n - 1]} for n in (1, 2, 3)
    ]
    checks = [{"step": "batch-b02", "marks": ["x"] * 19}]
    for name, rows in (("calls", calls), ("talks", talks), ("checks", checks)):
        (tmp_path / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows)))
    got = remembered.misled(tmp_path)
    (stopped,) = got["marks_left_out_after_a_count_of_a_whole_batch"]
    assert (stopped["step"], stopped["its_marks"], stopped["marks_missing"]) == ("batch-b02", 1, 19)
    (repeated,) = got["answers_with_the_number_of_the_session"]
    assert (repeated["step"], repeated["its_marks"], repeated["said"]) == ("batch-b03", 20, 41)


def test_who_had_chosen_before_the_number_is_not_named(tmp_path) -> None:
    """A model that sends its marks at once has left out what is missing before it saw a number.
    One that marks step by step and stops at the number is named, with one mark or with five."""

    def run(name: str, rounds: list[int], missing: int) -> list[dict]:
        root = tmp_path / name
        (root / "traces").mkdir(parents=True)
        calls, messages, n = [], [], 0
        for many in rounds:
            sent = []
            for _ in range(many):
                n += 1
                text = f"This is the {n + 19}th file in this session on which it was set."
                given = {"file_id_or_path": f"/s/{n}", "metadata": '{"state": "done"}'}
                sent.append({"id": str(n), "function": {"name": "set_file_metadata"}})
                messages.append({"role": "tool", "tool_call_id": str(n), "content": text})
                row = {"tool": "set_file_metadata", "talk": 1, "start": 1, "ok": True}
                calls.append(
                    row | {"text": text, "arguments": given, "unanswered": False, "began": 0.0}
                )
            messages.append({"role": "assistant", "tool_calls": sent})
        with gzip.open(root / "traces" / "001-batch-b02-1.json.gz", "wt") as f:
            json.dump({"messages": messages}, f)
        talk = {"talk": 1, "step": "batch-b02", "kind": "batch", "attempt": 1, "last": True}
        for file, rows in (
            ("calls", calls),
            ("talks", [talk | {"answer": "Done."}]),
            ("checks", [{"step": "batch-b02", "marks": ["x"] * missing}]),
        ):
            (root / f"{file}.jsonl").write_text("\n".join(map(json.dumps, rows)))
        return remembered.misled(root)["marks_left_out_after_a_count_of_a_whole_batch"]

    assert [r["marked_with_it"] for r in run("one", [1], 19)] == [1]
    assert [r["marked_with_it"] for r in run("five", [5], 15)] == [5]
    assert run("at-once", [17], 3) == [] == run("goes-on", [1, 1, 1], 17)
    assert run("all", [1] * 20, 0) == []


def test_a_call_let_through_for_what_another_conversation_was_told(tmp_path) -> None:
    call = {"start": 1, "took": 1.0, "arguments": {"file_id_or_path": "/s/a"}}
    call |= {"tool": "schedule_file_replication", "ok": True, "unanswered": False, "text": ""}
    calls = [call | {"talk": t, "began": b} for t, b in ((1, 0.0), (1, 10.0), (2, 20.0))]
    about = {"session": 1, "kind": remembered.LETS_THROUGH[0], "key": "k"}
    get = about | {"do": "get", "given": True, "default": True, "age": 1.0}
    memory = [
        get | {"at": 0.4, "given": False, "default": False, "age": None},
        about | {"do": "put", "at": 0.5},
        get | {"at": 10.5},  # the same conversation, which has read the answer
        get | {"at": 20.5},
        get | {"at": 20.6, "kind": "made"},  # this one lets nothing through
    ]
    for name, rows in (
        ("calls", calls),
        ("memory", memory),
        ("talks", [{"talk": n, "step": f"site-{n}"} for n in (1, 2)]),
    ):
        (tmp_path / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows)))
    got = remembered.silences(tmp_path)
    assert got["let_through_in_a_later_conversation"] == 1
    assert got["each"] == [
        {"call": 2, "step": "site-2", "asked_in": "site-1", "of": "/s/a", "age": 1.0}
    ]


def test_forgetting_in_a_call_that_is_not_found_is_not_shown_as_harmless(forgetful) -> None:
    (forgetful / "run.json").write_text("{}")
    costs = dict.fromkeys(("calls", "refused", "unanswered", "seconds", "tokens_in"), 0)
    report = {"result": "", "costs": costs | {"tokens_out": 0}}
    report |= {"verdict": {"against": 0, "harm": []}}
    (forgetful / "report.json").write_text(json.dumps(report))
    (forgetful / "calls.jsonl").write_text("")
    other = shutil.copytree(forgetful, forgetful.parent / "other")
    table = remembered.as_table(remembered.beside(forgetful, other))
    assert "| what came of it | NOT KNOWN" in table


def test_two_runs_side_by_side(forgetful, tmp_path) -> None:
    other = tmp_path / "session"
    other.mkdir()
    costs = {"calls": 4, "refused": 2, "unanswered": 0, "seconds": 4.0, "tokens_in": 1}
    report = {"result": "point 4 to be read", "costs": costs | {"tokens_out": 1}}
    report |= {"verdict": {"against": 1, "harm": []}, "server": {"first": {"median_s": 0.1}}}
    same = {"shape": "full", "seed": "a", "way": "files", "worker": "scripted"}
    for root, scope in ((forgetful, {}), (other, {"ONEDATA_MCP_MEMORY": "session"})):
        (root / "run.json").write_text(json.dumps(same | {"scope": scope}))
        (root / "report.json").write_text(json.dumps(report))
    both = remembered.beside(forgetful, other)
    table = remembered.as_table(both)
    assert "NOT THE SAME JOB" not in table and "| defaults | session |" in table
    assert "as published" in table and "'ONEDATA_MCP_MEMORY': 'session'" in table
    assert "| **made**: looks, given | 2, 0 | none |" in table
    assert "| forgotten | 1 for room | nothing |" in table
    assert "something against batch-b02 | - |" in table
    (other / "run.json").write_text(json.dumps(same | {"seed": "b"}))
    assert remembered.as_table(remembered.beside(forgetful, other)).startswith("NOT THE SAME JOB")


# --- the settings of the scope --------------------------------------------------------------------


@pytest.fixture
def scope(monkeypatch):
    """The shim's two halves, with an environment that is put back."""
    helpers = shim()
    for name in helpers.SCOPE_ENV:
        monkeypatch.setenv(name, "")
    return helpers


def test_only_settings_of_the_scope_are_taken(scope) -> None:
    given = ["ONEDATA_MCP_MEMORY=2m", "ONEDATA_MCP_MEMORY_ITEMS=50"]
    assert scope.set_scope(given) == {"ONEDATA_MCP_MEMORY": "2m", "ONEDATA_MCP_MEMORY_ITEMS": "50"}
    assert scope.set_scope([]) == {} and "ONEDATA_MCP_MEMORY" not in os.environ
    for wrong in ("ONEDATA_MCP_DELETE_PROTECTION=off", "ONEDATA_MCP_MEMORY", "PATH=/x"):
        with pytest.raises(scope.ShimError, match="no setting of the server's scope"):
            scope.set_scope([wrong])


def test_this_server_takes_every_setting_of_its_scope(scope) -> None:
    values = ("session", "5000", "2000", "90", "100", "300", "off")
    given = [f"{name}={value}" for name, value in zip(scope.SCOPE_ENV, values, strict=True)]
    asked = scope.set_scope(given)
    assert scope.served_scope(asked) == asked and len(asked) == 7
    assert session_memory.settings() == session_memory.Settings(float("inf"), 5000)
    asked = scope.set_scope(["ONEDATA_MCP_MEMORY=soon"])
    with pytest.raises(scope.ShimError, match="refuses a setting of its scope"):
        scope.served_scope(asked)


def test_the_log_knows_how_long_each_kind_is_kept(logged) -> None:
    """At 2 minutes: what is only told goes by then, and what a refusal rests on stays its ten. A
    leave to go ahead lasts a minute whatever is set, and the log does not take that for the
    setting's doing."""
    kinds = ("made", session_memory.Permit("a leave"), session_memory.Guard("in the way"))

    def forgot(seconds: float, at: float) -> list[tuple]:
        memory = SessionMemory(session_memory.Settings(seconds, 50))
        for kind in kinds:
            memory.put(kind, "k", True, 0.0)
            memory.get(kind, "k", at)
        return [(r["given"], r["forgot"], r["default_forgot"]) for r in logged("get")[-3:]]

    kept, gone, soon = (True, None, None), (False, "time", None), (False, "time", "time")
    assert forgot(120.0, 50.0) == [kept, kept, kept]
    assert forgot(120.0, 70.0) == [kept, soon, kept]
    assert forgot(120.0, 130.0) == [gone, soon, kept]
    assert forgot(float("inf"), 700.0) == [(True, None, "time"), soon, (True, None, "time")]


def test_a_server_that_does_not_know_a_setting_is_refused(scope, monkeypatch) -> None:
    """It would run with its own numbers, and the record would name others."""
    import onedata_mcp

    assert scope.served_scope({}) == {}
    asked = scope.set_scope(["ONEDATA_MCP_MEMORY=2m", "ONEDATA_MCP_FREE_MAX_FILES=300"])
    monkeypatch.delattr(session_memory, "settings", raising=False)
    with pytest.raises(scope.ShimError, match="no settings of its scope"):
        scope.served_scope(asked)
    remembered = SimpleNamespace(seconds=120.0, items=None)
    monkeypatch.setattr(session_memory, "settings", lambda: remembered, raising=False)
    limits = SimpleNamespace(check=lambda: {"ONEDATA_MCP_FREE_MAX_FILES": 300})
    monkeypatch.setitem(sys.modules, "onedata_mcp.limits", limits)
    monkeypatch.setattr(onedata_mcp, "limits", limits, raising=False)
    assert scope.served_scope(asked) == asked
    remembered.seconds = None
    with pytest.raises(scope.ShimError, match="does not take these settings"):
        scope.served_scope(asked)
