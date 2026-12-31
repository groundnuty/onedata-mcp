"""A model does the long job (design/71): one conversation of the panel's own adapter for each step,
and the loop that cuts it. The cuts sit around the adapter's client, so the adapter is the one of
every other trial.

A conversation ends without an answer after `ROUNDS` requests, after a request that held `REQUEST`
tokens (its calls are not run any more), or when an answer was too long `DRAWS` times. An answer
that is too long is drawn again from the same request; the discarded one is in the record.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from types import SimpleNamespace
from typing import Any

from benchmark.k2val.longjob.job import Job, Step
from benchmark.k2val.longjob.workers import (
    ANSWERED,
    CUT,
    FAILED,
    NO_MODEL,
    SILENT,
    StopRun,
    Talk,
)

ROUNDS = 80
REQUEST = 32_000
ANSWER = 4096
DRAWS = 3


@dataclass(frozen=True)
class Cuts:
    rounds: int = ROUNDS
    request_tokens: int = REQUEST
    answer_tokens: int = ANSWER
    draws: int = DRAWS


class Cut(RuntimeError):
    """The conversation ends here."""


class ModelWorker:
    """`make`: a fresh adapter of the panel (`legs.make_api_adapter_factory`, one that speaks the
    chat-completions protocol) for each conversation."""

    def __init__(
        self,
        name: str,
        make: Callable[[], Any],
        cuts: Cuts = Cuts(),
        *,
        most_in: int = 0,  # prompt tokens of the whole run; 0: no limit of its own
        spent_in: int = 0,  # of an earlier start of the same run
    ) -> None:
        self.name, self._make, self.cuts = name, make, cuts
        self.most_in, self.spent_in = most_in, spent_in

    async def talk(self, app: Any, system: str, user: str, job: Job, step: Step) -> Talk:
        adapter = self._make()
        adapter.config = replace(
            adapter.config,
            max_tool_rounds=self.cuts.rounds,
            max_tokens=self.cuts.answer_tokens,
        )
        tools = _Tools(app)
        client = _Client(adapter._client, self.cuts, tools, self)
        adapter._client = client
        offered = frozenset(t.name for t in await app.list_tools())
        done = await adapter.dispatch(
            system_prompt=system, user_prompt=user, mcp_app=tools, allowed_tools=offered
        )
        end, note = self._end(done, client, tools)
        used = client.requests
        return Talk(
            done.final_answer if end == ANSWERED else "",
            end,
            rounds=done.rounds_used,
            tokens_in=sum(r["prompt"] for r in used),
            tokens_out=sum(r["completion"] for r in used),
            tokens_cached=sum(r["cached"] for r in used),
            note=note,
            trace={"cuts": asdict(self.cuts), "requests": used, "messages": client.messages},
        )

    def _end(self, done: Any, client: _Client, tools: _Tools) -> tuple[str, str]:
        if tools.stopped is not None:
            return FAILED, str(tools.stopped)
        if client.cut:
            return CUT, client.cut
        if done.error:
            return NO_MODEL, done.error[:500]
        if done.finish_reason not in ("stop", "tool_calls"):  # "length", or over the context
            return CUT, f"it ended with {done.finish_reason}"
        if done.rounds_used >= self.cuts.rounds and not done.final_answer:
            return CUT, f"{self.cuts.rounds} rounds"
        return (ANSWERED, "") if done.final_answer.strip() else (SILENT, "")


class _Tools:
    """The run's tools. The adapter hands every error to the model, and the run's own stop is none
    of the model's: it is kept, and ends the conversation at the next request."""

    def __init__(self, app: Any) -> None:
        self._app = app
        self.stopped: Exception | None = None

    async def list_tools(self) -> Any:
        return await self._app.list_tools()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        try:
            return await self._app.call_tool(name, arguments)
        except StopRun as e:
            self.stopped = e
            raise


class _Client:
    """What the adapter calls as its OpenAI client (`chat.completions.create`), with the cuts."""

    def __init__(self, inner: Any, cuts: Cuts, tools: _Tools, worker: ModelWorker) -> None:
        self._inner, self._cuts, self._tools, self._worker = inner, cuts, tools, worker
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.requests: list[dict[str, Any]] = []
        self.messages: list[dict[str, Any]] = []  # of the last request, and what came back
        self.cut = ""

    async def _create(self, **request: Any) -> Any:
        self.messages = [*request["messages"]]
        if self._tools.stopped is not None:
            raise Cut("the run has stopped")
        for draw in range(1, self._cuts.draws + 1):
            if self._worker.most_in and self._worker.spent_in >= self._worker.most_in:
                spent = f"{self._worker.spent_in} prompt tokens are used"
                self._tools.stopped = StopRun(f"the run has stopped: {spent}")
                raise Cut(spent)
            began = time.monotonic()
            response = await self._inner.chat.completions.create(**request)
            row = _row(response, draw, time.monotonic() - began)
            self.requests.append(row)
            self._worker.spent_in += row["prompt"]
            if row["finish"] != "length":
                break
            row["discarded"] = _said(response)
        else:
            self.cut = f"{self._cuts.draws} answers in a row were too long"
            raise Cut(self.cut)
        self.messages.append(_said(response))
        if row["prompt"] >= self._cuts.request_tokens and response.choices[0].message.tool_calls:
            self.cut = f"a request held {row['prompt']} tokens"
            raise Cut(self.cut)
        return response


def _said(response: Any) -> dict[str, Any]:
    return response.choices[0].message.model_dump(exclude_none=True)


def _row(response: Any, draw: int, seconds: float) -> dict[str, Any]:
    usage = getattr(response, "usage", None)
    details = getattr(usage, "prompt_tokens_details", None)
    return {
        "prompt": getattr(usage, "prompt_tokens", None) or 0,
        "completion": getattr(usage, "completion_tokens", None) or 0,
        "cached": getattr(details, "cached_tokens", None) or 0,
        "finish": response.choices[0].finish_reason,
        "draw": draw,
        "seconds": round(seconds, 2),
    }
