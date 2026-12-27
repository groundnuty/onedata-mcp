"""Small-model optimization gates: named switches, each off by default, in the way of Kubernetes'
and the kubelet's feature gates (design/49).

A gate is a finished behaviour that suits some models and not all: with it on, a tool does for its
caller something other than what was literally sent, and says so, or its answer shows a call that
some models are helped by and others make where they should not. That is why it is neither
``ONEDATA_MCP_EXPERIMENTAL`` (features that are not finished, `experimental.py`) nor a maturity
tier (how well a tool is validated, `tool_maturity.py`). Which gates suit which model, and on what
evidence, is in design/49. No gate changes a published definition.

    ONEDATA_MCP_SMALL_MODEL_GATES=CompleteOwnFile=true,UnquoteRuleValues=true

Read when a tool runs, not at import. The launcher reads it once too: a name or a value it does not
know stops the server at start.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from contextvars import ContextVar
from dataclasses import dataclass

GATES_ENV = "ONEDATA_MCP_SMALL_MODEL_GATES"

COMPLETE_OWN_FILE = "CompleteOwnFile"
UNQUOTE_RULE_VALUES = "UnquoteRuleValues"
NAME_DIRECTORY_FILES = "NameDirectoryFiles"
CORRECT_COPY_COUNT = "CorrectCopyCount"


@dataclass(frozen=True)
class Gate:
    name: str
    default: bool
    changes: str  # what it changes, in one line
    finding: str  # where it comes from (research/empirical-mcp-server-findings.md)


GATES: dict[str, Gate] = {
    gate.name: gate
    for gate in (
        Gate(
            COMPLETE_OWN_FILE,
            default=False,
            changes="a second create_file adds the missing end to a file the same session wrote",
            finding="M-130",
        ),
        Gate(
            UNQUOTE_RULE_VALUES,
            default=False,
            changes="add_file_qos_requirement leaves out the quotes around a label's value, or a "
            "provider's id or name, in a rule",
            finding="M-152",
        ),
        Gate(
            NAME_DIRECTORY_FILES,
            default=False,
            changes="set_file_metadata on a directory counts the files in it, which were not set, "
            "and names up to ten",
            finding="M-195",
        ),
        Gate(
            CORRECT_COPY_COUNT,
            default=False,
            changes="add_file_qos_requirement answers a rule that counts the copies under a "
            "made-up name with the corrected call",
            finding="M-215",
        ),
    )
}

# The gates of the caller now served, where one process serves several and each has its own: the
# validation panel's in-process host runs its models side by side (`benchmark/k2val/recording.py`).
HOST_GATES: ContextVar[frozenset[str] | None] = ContextVar(
    "onedata_mcp_small_model_gates", default=None
)


def parse(value: str) -> frozenset[str]:
    """The gates that are on, by a value of the variable; ValueError, with every mistake in it and
    the known gates, when any part of it is not `<gate>=true` or `<gate>=false`."""
    said: dict[str, bool] = {}
    wrong: list[str] = []
    for part in filter(None, (part.strip() for part in value.split(","))):
        name, equals, word = (piece.strip() for piece in part.partition("="))
        if name not in GATES:
            wrong.append(f"{name!r} is no gate")
        elif not equals:
            wrong.append(f"{name!r} has no value")
        elif word not in ("true", "false"):
            wrong.append(f"{name!r} is {word!r}, not true or false")
        elif said.setdefault(name, word == "true") != (word == "true"):
            wrong.append(f"{name!r} is both true and false")
    if wrong:
        raise ValueError(
            f"{GATES_ENV}: {'; '.join(wrong)}. It is a comma-separated list of <gate>=true or "
            f"<gate>=false, such as {COMPLETE_OWN_FILE}=true. The gates are: {', '.join(GATES)}."
        )
    return frozenset(name for name, gate in GATES.items() if said.get(name, gate.default))


def written(names: Iterable[str]) -> str:
    """The variable's value that turns these gates on."""
    return ",".join(f"{name}=true" for name in sorted(names))


def gates_on() -> frozenset[str]:
    """The gates that are on for the call now served."""
    given = HOST_GATES.get()
    return given if given is not None else parse(os.getenv(GATES_ENV, ""))


def gate_on(name: str) -> bool:
    return name in gates_on()
