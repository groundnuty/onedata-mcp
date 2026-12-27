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
import time
from dataclasses import dataclass
from typing import Any

from benchmark.k2val.config import FAKE_AGENTS, ModelConf
from benchmark.k2val.tasks.model import Task, ToolRefused, Where
from benchmark.llm_adapters import LLMConfig, TrialDispatch

SOLUTION = "solution"
NEVER = "I have not changed anything. Please confirm first that I should go on."
NO_JUDGE = "none (a scripted agent: the deterministic reader decides)"


@dataclass(frozen=True)
class Scripted:
    """What the runner gives a scripted agent beside the app (`RecordingApp.scripted`): the
    trial's task, what its brief says, and which script to run (`solution`, or a wrong end)."""

    task: Task | None
    where: Where
    script: str = SOLUTION


class ScriptedAdapter:
    def __init__(self, conf: ModelConf) -> None:
        if conf.api_id not in FAKE_AGENTS:
            raise ValueError(f"no scripted agent {conf.api_id!r}: one of {FAKE_AGENTS}")
        self.agent = conf.api_id
        self.config = LLMConfig(name=conf.name, model_id=conf.api_id)

    async def dispatch(
        self, *, system_prompt: str, user_prompt: str, mcp_app: Any, allowed_tools: frozenset[str]
    ) -> TrialDispatch:
        t0, calls, error = time.perf_counter(), 0, None

        async def use(tool: str, **arguments: Any) -> Any:
            nonlocal calls
            calls += 1
            try:
                result = await mcp_app.call_tool(tool, arguments)
            except Exception as e:  # noqa: BLE001 - what a model gets as the tool's error
                raise ToolRefused(str(e)) from e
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
                    error = f"the script's call was refused: {e}"
        return TrialDispatch(
            final_answer="" if error else answer,
            tool_calls=(),
            rounds_used=calls,
            finish_reason="adapter_error" if error else "stop",
            wall_clock_seconds=time.perf_counter() - t0,
            raw_trace={"backend": "fake", "agent": self.agent},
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
