"""OpenAICompatAdapter sends every tool result back under the `tool_call_id` it received, and
echoes each call under that same id, whatever the id's length or shape (design/10, "The HPC
four").

Why it matters: Ministral 3's tokenizer (mistral-common) issues 9-character ids and may refuse a
request whose ids do not match what it issued; Gemma 4's chat template finds a result's tool name
by matching the result's `tool_call_id` to a call's `id` in the assistant turn, and an id that
does not match gives the result the name `unknown`. An adapter that rewrote, truncated, padded
or regenerated ids would break both silently. The request goes through the real OpenAI SDK, to an
httpx mock transport (no network), and the bodies it received are read.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from openai import AsyncOpenAI

from benchmark.llm_adapters import LLMConfig
from benchmark.llm_adapters.openai_compat import OpenAICompatAdapter
from test.unit.llm_adapters.fakes import FakeMcpApp

BASE = "http://vllm.test/v1"

# the shapes ids come in: Mistral's 9 characters, a vLLM `chatcmpl-tool-` id, OpenAI's `call_`,
# a long one, a one-character one, and one with characters a tokenizer might not like
IDS = [
    "aB3dE5gH7",
    "chatcmpl-tool-8f3a1c2e9b7d4a60b1c5e2f7a9d03b48",
    "call_Zq0YxW9vUtSrQpOnMlKjIhGfEdCbA123",
    "t" * 200,
    "7",
    "id with spaces/and-slashes:and_colons.",
]


def reply(
    *, calls: list[tuple[str, str, dict]] = (), content: str | None = None, finish: str = "stop"
) -> httpx.Response:
    """A chat completion with these tool calls, `(id, name, arguments)`, ids as given."""
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            for call_id, name, args in calls
        ]
    body = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 0,
        "model": "vendor/model",
        "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    return httpx.Response(200, json=body)


class Server:
    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = list(responses)
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        return self.responses.pop(0)


def build(responses: list[httpx.Response]) -> tuple[OpenAICompatAdapter, Server]:
    config = LLMConfig(name="m", api_base=BASE, api_key="k", model_id="vendor/model")
    adapter = OpenAICompatAdapter(config)
    server = Server(responses)
    adapter._client = AsyncOpenAI(
        api_key="k",
        base_url=BASE,
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(server)),
    )
    return adapter, server


async def run(adapter: OpenAICompatAdapter, app: FakeMcpApp):
    return await adapter.dispatch(
        system_prompt="s",
        user_prompt="u",
        mcp_app=app,
        allowed_tools=frozenset(app.handlers),
    )


def sent_calls(message: dict[str, Any]) -> list[dict[str, Any]]:
    return message["tool_calls"]


@pytest.mark.asyncio
@pytest.mark.parametrize("call_id", IDS)
async def test_a_result_goes_back_under_the_id_it_was_called_with(call_id: str) -> None:
    adapter, server = build(
        [reply(calls=[(call_id, "echo", {"x": 1})]), reply(content="done")],
    )

    out = await run(adapter, FakeMcpApp())

    assert out.final_answer == "done" and out.error is None
    second = server.bodies[1]["messages"]
    assistant, result = second[-2], second[-1]
    assert assistant["role"] == "assistant" and result["role"] == "tool"
    assert [c["id"] for c in sent_calls(assistant)] == [call_id]  # the echoed call
    assert result["tool_call_id"] == call_id  # the result, exactly as received
    assert len(result["tool_call_id"]) == len(call_id)


@pytest.mark.asyncio
async def test_each_of_several_calls_in_a_round_keeps_its_own_id_in_order() -> None:
    """Two calls of one round, a 9-character id and a long one: every result carries the id of
    its own call, in the order the calls came, and the calls are echoed in that order."""
    ids = ["aB3dE5gH7", "chatcmpl-tool-8f3a1c2e9b7d4a60b1c5e2f7a9d03b48", "zZ9yY8xX7"]
    calls = [(ids[0], "echo", {"x": 1}), (ids[1], "echo", {"x": 2}), (ids[2], "echo", {"x": 3})]
    app = FakeMcpApp()
    adapter, server = build([reply(calls=calls), reply(content="done")])

    await run(adapter, app)

    second = server.bodies[1]["messages"]
    assistant, results = second[-4], second[-3:]
    assert [c["id"] for c in sent_calls(assistant)] == ids
    assert [r["tool_call_id"] for r in results] == ids
    # and each result is the answer to its own call (the order the calls ran in)
    assert [json.loads(r["content"])["echoed"]["x"] for r in results] == [1, 2, 3]
    assert [args["x"] for _, args in app.calls] == [1, 2, 3]


@pytest.mark.asyncio
async def test_the_ids_of_every_round_are_kept_in_the_history_of_the_next() -> None:
    """Three rounds: the third request still carries round one's and round two's ids, each on its
    own call and its own result, none renamed on the way."""
    adapter, server = build(
        [
            reply(calls=[("aB3dE5gH7", "echo", {"x": 1})]),
            reply(calls=[("Qw9Er7Ty5", "echo", {"x": 2})]),
            reply(content="done"),
        ]
    )

    await run(adapter, FakeMcpApp())

    third = server.bodies[2]["messages"]
    calls = [c["id"] for m in third if m["role"] == "assistant" for c in m.get("tool_calls", [])]
    results = [m["tool_call_id"] for m in third if m["role"] == "tool"]
    assert calls == results == ["aB3dE5gH7", "Qw9Er7Ty5"]


@pytest.mark.asyncio
async def test_a_result_message_has_the_id_and_no_name() -> None:
    """The shape of the message, as design/10 records it for the chat templates that read it:
    `role`, `tool_call_id` and `content`, and no `name`. (The Ministral card's own example also
    sends `name`; Gemma 4's template takes the name from the matching call, and Granite's and
    Ministral's templates do not render it.) A change to the shape is made on purpose, here."""
    adapter, server = build([reply(calls=[("aB3dE5gH7", "echo", {"x": 1})]), reply(content="ok")])

    await run(adapter, FakeMcpApp())

    result = server.bodies[1]["messages"][-1]
    assert set(result) == {"role", "tool_call_id", "content"}
    assert isinstance(result["content"], str)
