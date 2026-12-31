"""A model in the long job (design/71): the panel's own adapter, and the cuts around its client. The
model is a list of answers; no request leaves the process."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from openai import BadRequestError
from openai.types.chat import ChatCompletionMessage

from benchmark.k2val.longjob.job import SHAPES, draw
from benchmark.k2val.longjob.model import Cuts, ModelWorker
from benchmark.k2val.longjob.workers import ANSWERED, CUT, FAILED, NO_MODEL, SILENT, StopRun
from benchmark.llm_adapters import LLMConfig, OpenAICompatAdapter

JOB = draw(SHAPES["small"], "a", "here", "there")
STEP = JOB.steps()[0]


def answer(text: str | None = None, call: str = "", *, prompt: int = 100, finish: str = "", out=10):
    calls = None
    if call:
        function = {"name": "echo", "arguments": json.dumps({"text": call})}
        calls = [{"id": f"c-{call}", "type": "function", "function": function}]
    message = ChatCompletionMessage(role="assistant", content=text, tool_calls=calls)
    details = SimpleNamespace(cached_tokens=prompt // 2)
    usage = SimpleNamespace(
        prompt_tokens=prompt, completion_tokens=out, prompt_tokens_details=details
    )
    choice = SimpleNamespace(
        finish_reason=finish or ("tool_calls" if call else "stop"), message=message
    )
    return SimpleNamespace(choices=[choice], usage=usage)


class Model:
    """Gives its answers one after the other, and the last one again and again."""

    def __init__(self, *answers: Any) -> None:
        self.answers, self.requests = list(answers), []
        self.chat = SimpleNamespace(completions=self)

    async def create(self, **request: Any) -> Any:
        self.requests.append({**request, "messages": [*request["messages"]]})
        said = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(said, Exception):
            raise said
        return said


class Tools:
    def __init__(self, stops_at: int = 0) -> None:
        self.calls, self.stops_at = [], stops_at

    async def list_tools(self):
        schema = {"type": "object", "properties": {"text": {"type": "string"}}}
        return [SimpleNamespace(name="echo", description="", parameters=schema, inputSchema=schema)]

    async def call_tool(self, name, arguments):
        self.calls.append(arguments["text"])
        if len(self.calls) == self.stops_at:
            raise StopRun("the run has stopped: load")
        return SimpleNamespace(structured_content={"result": arguments["text"]})


async def talk(model: Model, tools: Tools | None = None, **cuts):
    def make() -> OpenAICompatAdapter:
        adapter = OpenAICompatAdapter(
            LLMConfig(name="m", api_base="https://llm.example/v1", api_key="k", model_id="x")
        )
        adapter._client = model
        return adapter

    worker = ModelWorker("model m", make, Cuts(**cuts))
    return await worker.talk(tools or Tools(), "the standing order", "the step", JOB, STEP)


@pytest.mark.asyncio
async def test_a_conversation_with_its_counts_and_its_transcript() -> None:
    model, tools = Model(answer("I look", "a"), answer(None, "b"), answer("All is done.")), Tools()
    said = await talk(model, tools)
    assert (said.end, said.answer, said.rounds) == (ANSWERED, "All is done.", 3)
    assert (said.tokens_in, said.tokens_out, said.tokens_cached) == (300, 30, 150)
    assert tools.calls == ["a", "b"] and {r["max_tokens"] for r in model.requests} == {4096}
    roles = [m["role"] for m in said.trace["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "assistant", "tool", "assistant"]
    assert said.trace["messages"][-1]["content"] == "All is done."
    json.dumps(said.trace)


@pytest.mark.asyncio
async def test_it_is_cut_after_so_many_rounds() -> None:
    model, tools = Model(answer(None, "again")), Tools()
    said = await talk(model, tools, rounds=5)
    assert (said.end, said.answer, len(tools.calls)) == (CUT, "", 5) and "5 rounds" in said.note


@pytest.mark.asyncio
async def test_it_is_cut_at_a_large_request_and_its_calls_are_not_run() -> None:
    model = Model(answer(None, "a", prompt=31_999), answer(None, "b", prompt=32_000))
    tools = Tools()
    said = await talk(model, tools)
    assert said.end == CUT and "32000 tokens" in said.note and tools.calls == ["a"]
    assert said.trace["messages"][-1]["tool_calls"][0]["id"] == "c-b" and len(model.requests) == 2
    # an answer that ends the conversation is one, however large the request was
    assert (await talk(Model(answer("Done.", prompt=40_000)))).end == ANSWERED


@pytest.mark.asyncio
async def test_too_long_an_answer_is_drawn_again() -> None:
    long = answer("and so on", finish="length", out=4096)
    model = Model(long, answer(None, "a"), long, long, answer("Done."))
    said = await talk(model)
    assert (said.end, said.answer, said.rounds) == (ANSWERED, "Done.", 2)
    # the discarded ones cost tokens, stay in the record, and are never sent back
    assert len(model.requests) == 5 and said.tokens_out == 3 * 4096 + 20
    assert sum("discarded" in r for r in said.trace["requests"]) == 3
    assert "and so on" not in json.dumps([r["messages"] for r in model.requests])
    said = await talk(Model(long))
    assert said.end == CUT and "3 answers in a row" in said.note and said.tokens_out == 3 * 4096


@pytest.mark.asyncio
async def test_the_runs_own_stop_ends_the_conversation() -> None:
    """The adapter hands every error to the model, which would go on for 80 rounds."""
    model, tools = Model(answer(None, "again")), Tools(stops_at=2)
    said = await talk(model, tools)
    assert said.end == FAILED and "load" in said.note
    assert len(model.requests) == 2 == len(tools.calls)


@pytest.mark.asyncio
async def test_no_model_and_no_answer_are_told_apart() -> None:
    request = httpx.Request("POST", "https://llm.example/v1/chat/completions")
    gone = BadRequestError("no such model", response=httpx.Response(400, request=request), body={})
    said = await talk(Model(gone))
    assert said.end == NO_MODEL and "no such model" in said.note
    assert (await talk(Model(answer(" ")))).end == SILENT


@pytest.mark.asyncio
async def test_no_request_is_made_after_the_runs_prompt_tokens_are_used() -> None:
    """The cap is the whole run's: over conversations, and with what an earlier start has used."""
    model = Model(answer(None, "again", prompt=1000))

    def make() -> OpenAICompatAdapter:
        adapter = OpenAICompatAdapter(
            LLMConfig(name="m", api_base="https://llm.example/v1", api_key="k", model_id="x")
        )
        adapter._client = model
        return adapter

    worker = ModelWorker("model m", make, Cuts(rounds=3), most_in=6000, spent_in=2000)
    ends = [(await worker.talk(Tools(), "s", "u", JOB, STEP)).end for _ in range(3)]
    assert len(model.requests) == 4 and worker.spent_in == 6000
    assert ends == [CUT, FAILED, FAILED]
