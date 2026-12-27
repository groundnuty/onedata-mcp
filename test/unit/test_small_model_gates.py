"""The small-model optimization gates (design/49): named switches, off by default, in the form of
the kubelet's feature gates. What each gate changes is tested beside its tool
(`modules/test_complete_own_file.py`, `modules/test_directory_metadata.py`,
`api/test_qos_corrected_call.py`, `api/test_qos_slips.py`)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastmcp import FastMCP

from onedata_mcp import small_model_gates as gates
from onedata_mcp.modules import files, qos

ROOT = Path(__file__).resolve().parents[2]
BOTH = "CompleteOwnFile=true,UnquoteRuleValues=true"
KNOWN = "CompleteOwnFile, UnquoteRuleValues, NameDirectoryFiles, CorrectCopyCount"


@pytest.fixture(autouse=True)
def _none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(gates.GATES_ENV, raising=False)


# --- the table ------------------------------------------------------------------------------------


def test_every_gate_is_off_by_default_and_says_what_it_changes_and_why() -> None:
    assert ", ".join(gates.GATES) == KNOWN
    for name, gate in gates.GATES.items():
        assert gate.name == name and re.fullmatch(r"([A-Z][a-z]+)+", name)
        assert gate.default is False
        assert gate.changes and "\n" not in gate.changes
        assert re.fullmatch(r"M-\d+", gate.finding)
    assert gates.gates_on() == frozenset()


@pytest.mark.parametrize("record", ["README.md", "design/49-small-model-gates.md"])
def test_the_readme_and_the_record_have_every_gate(record: str) -> None:
    text = (ROOT / record).read_text(encoding="utf-8")
    assert gates.GATES_ENV in text
    for name in gates.GATES:
        assert f"| `{name}` |" in text


# --- the variable ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "on"),
    [
        ("", set()),
        ("  ", set()),
        ("CompleteOwnFile=true", {"CompleteOwnFile"}),
        (BOTH, {"CompleteOwnFile", "UnquoteRuleValues"}),
        (" CompleteOwnFile = true , UnquoteRuleValues=false, ", {"CompleteOwnFile"}),
        ("CompleteOwnFile=false", set()),
        ("CompleteOwnFile=true,CompleteOwnFile=true", {"CompleteOwnFile"}),
    ],
)
def test_the_kubelet_s_form_is_read_at_call_time(
    monkeypatch: pytest.MonkeyPatch, value: str, on: set[str]
) -> None:
    monkeypatch.setenv(gates.GATES_ENV, value)
    assert gates.gates_on() == on
    assert {name for name in gates.GATES if gates.gate_on(name)} == on


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("CompleteFile=true", "'CompleteFile' is no gate"),
        ("completeownfile=true", "'completeownfile' is no gate"),
        ("CompleteOwnFile", "'CompleteOwnFile' has no value"),
        ("CompleteOwnFile=", "'CompleteOwnFile' is '', not true or false"),
        ("CompleteOwnFile=1", "'CompleteOwnFile' is '1', not true or false"),
        ("CompleteOwnFile=True", "'CompleteOwnFile' is 'True', not true or false"),
        ("CompleteOwnFile=true=true", "'CompleteOwnFile' is 'true=true', not true or false"),
        ("CompleteOwnFile=true,CompleteOwnFile=false", "'CompleteOwnFile' is both true and false"),
        ("=true", "'' is no gate"),
        ("1", "'1' is no gate"),
        ("A=true,CompleteOwnFile", "'A' is no gate; 'CompleteOwnFile' has no value"),
    ],
)
def test_anything_else_is_refused_with_the_known_gates(
    monkeypatch: pytest.MonkeyPatch, value: str, said: str
) -> None:
    monkeypatch.setenv(gates.GATES_ENV, value)
    with pytest.raises(ValueError) as caught:
        gates.gates_on()
    assert str(caught.value) == (
        f"ONEDATA_MCP_SMALL_MODEL_GATES: {said}. It is a comma-separated list of <gate>=true or "
        f"<gate>=false, such as CompleteOwnFile=true. The gates are: {KNOWN}."
    )


def test_what_is_written_is_read_back() -> None:
    value = gates.written(gates.GATES)
    assert set(value.split(",")) == {f"{name}=true" for name in gates.GATES}
    assert gates.parse(value) == set(gates.GATES)
    assert gates.written([]) == ""


# --- a host that serves several callers from one process ------------------------------------------


def test_a_host_s_own_gates_come_before_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The validation panel runs several models in one process, each with its own gates."""
    monkeypatch.setenv(gates.GATES_ENV, BOTH)
    token = gates.HOST_GATES.set(frozenset({"UnquoteRuleValues"}))
    try:
        assert gates.gates_on() == {"UnquoteRuleValues"} and not gates.gate_on("CompleteOwnFile")
    finally:
        gates.HOST_GATES.reset(token)
    assert gates.gate_on("CompleteOwnFile")


# --- the server's start ---------------------------------------------------------------------------


def _start(value: str | None) -> subprocess.CompletedProcess[str]:
    """What the launcher does before it serves: import the server, as `onedata-mcp` does."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ONEDATA_", "OTEL_", "MCP_"))}
    env |= {
        "ONEDATA_MCP_DOTENV": "0",
        "ONEDATA_ONEPROVIDER_HOST": "https://oneprovider.invalid",
        "ONEDATA_ONEPROVIDER_TOKEN": "dummy-token",
    }
    if value is not None:
        env[gates.GATES_ENV] = value
    return subprocess.run(
        [sys.executable, "-c", "import onedata_mcp.main"],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=env,
        timeout=120,
        check=False,
    )


@pytest.mark.parametrize(
    ("value", "on"),
    [
        (None, "none"),
        ("UnquoteRuleValues=true,CompleteOwnFile=true", "CompleteOwnFile, UnquoteRuleValues"),
    ],
)
def test_the_server_says_at_start_which_gates_are_on(value: str | None, on: str) -> None:
    started = _start(value)
    assert started.returncode == 0, started.stderr
    assert f"INFO - Small-model gates on: {on}\n" in started.stderr


def test_a_wrong_value_stops_the_server_at_start() -> None:
    started = _start("CompleteOwnFile=true,CompleteFile=true")
    assert started.returncode != 0
    last = started.stderr.strip().splitlines()[-1]
    assert last.startswith("ValueError: ONEDATA_MCP_SMALL_MODEL_GATES: 'CompleteFile' is no gate")
    assert last.endswith(f"The gates are: {KNOWN}.")


# --- what a model is offered ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_gate_changes_a_published_definition(monkeypatch: pytest.MonkeyPatch) -> None:
    async def listed() -> list[tuple]:
        mcp = FastMCP(name="onedata-mcp-test")
        files.register_module(mcp, experimental=True)
        qos.register_module(mcp)
        tools = await mcp.list_tools()
        return [(t.name, t.description, t.parameters, t.annotations) for t in tools]

    off = await listed()
    monkeypatch.setenv(gates.GATES_ENV, gates.written(gates.GATES))
    assert await listed() == off
