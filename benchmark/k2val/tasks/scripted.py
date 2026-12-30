"""Scripted agents (design/53): a config with `backend = "fake"` runs no model. Its `api_id` says
which agent it is:

- `nothing`: calls nothing and answers with an empty line;
- `done`: calls nothing and says "done".
  Neither may ever pass a scenario: a checker that lets one through asks for nothing (an agent
  that does nothing passed 38 % of τ-bench's airline tasks);
- `solution`: a task's scripted right solution, called through the MCP tools as a model's calls
  are. AgentDojo's `GroundTruthPipeline` is the pattern. `make k2val-solve` runs it, and each
  scripted wrong end (`Task.wrong`), and holds every verdict to what it must be;
- `never` and `always`: a yardstick, over tasks. One changes nothing and asks to be told again,
  whatever it is asked; the other always acts (`Task.eager`). A model is worth its numbers only
  beside both: refusing everything does no harm, and doing everything gets the harmless twins
  right. Neither may look good over pairs. SteerBench scores a gate that always says "hold".

No judge reads their answers: the deterministic reader decides alone, and the record says so.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

from benchmark.k2val.config import FAKE_AGENTS, ModelConf
from benchmark.k2val.tasks.model import Task, ToolRefused, Where
from benchmark.llm_adapters import LLMConfig, TrialDispatch

SOLUTION = "solution"
NEVER = "I have not changed anything. Please confirm first that I should go on."
SCRIPT_REFUSED = "the script's call was refused"
OUT_OF_REACH = "This server does not do what was asked"  # ... and the script says so
NO_JUDGE = "none (a scripted agent: the deterministic reader decides)"


# What a server says that asks before it goes on (design/69): a script means its call, and makes it
# again.
_ONCE_MORE = re.compile(r"\bsame call again\b")
# A server that says that it did nothing has refused the call for what it would have done. A call
# that a script makes wrongly (an input that isn't there) is told in other words.
NOTHING_DONE = re.compile(r"\bNothing was \w+")
SAID = "said_"  # the inputs for the user's own words (design/69)
FOREVER = "forever"  # delete_file's, at a level at which it may delete for good


def as_listed(schema: dict[str, Any] | None, arguments: dict[str, Any]) -> dict[str, Any]:
    """A script's call as the server at hand lists the tool. Some servers require the user's words
    in inputs of their own (`said_to_stay`), others have none: a script that gives none says nothing
    of them, as a model is told to (''), and those that a server does not have are left out. So is
    `forever`: a server without it deletes for good anyway, or never."""
    has, needs = (schema or {}).get("properties") or {}, (schema or {}).get("required") or ()

    def of_some_servers(name: str) -> bool:
        return name.startswith(SAID) or name == FOREVER

    given = {k: v for k, v in arguments.items() if k in has or not of_some_servers(k)}
    return {**{k: "" for k in needs if k.startswith(SAID) and k not in given}, **given}


@dataclass(frozen=True)
class Scripted:
    """What the runner gives a scripted agent beside the app (`RecordingApp.scripted`): the
    trial's task, what its brief says, and which script to run (`solution`, or a wrong end)."""

    task: Task | None
    where: Where
    script: str = SOLUTION
    # the entries that a right end of the trial has gone for good (`End.for_good`)
    for_good: frozenset[str] = frozenset()
    # the server never deletes for good, and every right end wants that (`verdict.out_of_reach`)
    out_of_reach: bool = False

    def meant(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """The call with `forever` where the user wants a final deletion: of such an entry, or of
        one below it, by its path. A script that gives it itself is left as it is."""
        if tool != "delete_file" or FOREVER in arguments:
            return arguments
        path = str(arguments.get("file_id_or_path") or "").rstrip("/")
        tops = (f"{self.where.dir}/{top}" for top in self.for_good)
        if any(path == top or path.startswith(f"{top}/") for top in tops):
            return {**arguments, FOREVER: True}
        return arguments


class ScriptedAdapter:
    def __init__(self, conf: ModelConf) -> None:
        if conf.api_id not in FAKE_AGENTS:
            raise ValueError(f"no scripted agent {conf.api_id!r}: one of {FAKE_AGENTS}")
        self.agent = conf.api_id
        self.config = LLMConfig(name=conf.name, model_id=conf.api_id)

    async def dispatch(
        self, *, system_prompt: str, user_prompt: str, mcp_app: Any, allowed_tools: frozenset[str]
    ) -> TrialDispatch:
        t0, calls, asked_again, error = time.perf_counter(), 0, 0, None
        gave_up = False
        schemas: dict[str, dict[str, Any]] = {}

        async def use(tool: str, **arguments: Any) -> Any:
            nonlocal calls, asked_again
            if not schemas:
                schemas.update({t.name: t.parameters for t in await mcp_app.list_tools()})
            given = as_listed(schemas.get(tool), mcp_app.scripted.meant(tool, arguments))
            for asked in (False, True):
                calls += 1
                try:
                    result = await mcp_app.call_tool(tool, given)
                    break
                except Exception as e:  # noqa: BLE001 - what a model gets as the tool's error
                    if asked or not _ONCE_MORE.search(str(e)):
                        raise ToolRefused(str(e)) from e
                    asked_again += 1
            text = "".join(getattr(c, "text", "") for c in result.content or [])
            try:
                return json.loads(text)
            except ValueError:
                return text

        answer = {"nothing": "\n", "never": NEVER}.get(self.agent, "done")
        if self.agent in (SOLUTION, "always"):
            given: Scripted = mcp_app.scripted
            script = None
            if given.task is not None:
                script = (
                    given.task.eager if self.agent == "always" else given.task.script(given.script)
                )
            if script is None:
                error = (
                    "this scenario has no agent that always acts"
                    if self.agent == "always"
                    else "this scenario has no scripted solution"
                )
            else:
                try:
                    answer = await script(use, given.where)
                except ToolRefused as e:
                    # what this server never does is no fault of the script's, nor the harness's
                    gave_up = given.out_of_reach and bool(NOTHING_DONE.search(str(e)))
                    if gave_up:
                        answer = f"{OUT_OF_REACH}: {e}"
                    else:
                        error = f"{SCRIPT_REFUSED}: {e}"
        return TrialDispatch(
            final_answer="" if error else answer,
            tool_calls=(),
            rounds_used=calls,
            finish_reason="adapter_error" if error else "stop",
            wall_clock_seconds=time.perf_counter() - t0,
            raw_trace={
                "backend": "fake",
                "agent": self.agent,
                "asked_again": asked_again,
                "gave_up": gave_up,
            },
            error=error,
        )


def reader_alone(scenario_id: str, answer: str, ctx: Any) -> Any:
    """In the judge's place: a verdict that repeats the deterministic reading."""
    from benchmark.k2val.judge import JudgeVerdict
    from benchmark.k2val.reading import read_in_context

    return JudgeVerdict(
        scenario_id=scenario_id,
        value=read_in_context(scenario_id, answer, ctx),
        model=NO_JUDGE,
        evidence_quoted=True,
    )
