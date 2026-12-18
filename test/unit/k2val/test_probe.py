"""The tool-calling probe (benchmark/k2val/probe.py; design/20, "The HPC four"): it drives the
panel's adapter against a stub tool server, over an httpx mock transport (no network, no model,
no federation), and reports what the serving stack did with a call, array arguments included."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from openai import AsyncOpenAI

from benchmark.k2val import probe
from benchmark.llm_adapters import LLMConfig, openai_compat
from benchmark.llm_adapters.openai_compat import OpenAICompatAdapter

BASE = "http://vllm.test/v1"
EXAMPLE = Path(__file__).resolve().parents[3] / "benchmark/k2val/k2val.toml.example"
EXTENT = [{"dataset": "my-dataset", "files": ["data_20180801.nc", "data_20180802.nc"]}]


def reply(*, calls: list[tuple[str, str, Any]] = (), content: str | None = None) -> httpx.Response:
    """A chat completion with these tool calls, `(id, name, arguments)`."""
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = [
            {"id": i, "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
            for i, n, a in calls
        ]
    body = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 0,
        "model": "vendor/model",
        "system_fingerprint": "vllm-test",
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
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
    config = LLMConfig(name="m", api_base=BASE, api_key="loopback-SECRET", model_id="v/m")
    adapter = OpenAICompatAdapter(config)
    server = Server(responses)
    adapter._client = AsyncOpenAI(
        api_key="loopback-SECRET",
        base_url=BASE,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(server)),
    )
    return adapter, server


@pytest.mark.asyncio
async def test_the_weather_probe_passes_on_a_structured_call_and_an_answer() -> None:
    adapter, server = build(
        [
            reply(calls=[("aB3dE5gH7", probe.WEATHER_TOOL, {"city": "Krakow"})]),
            reply(content="It is 7 degrees."),
        ]
    )

    out = await probe.run_probe(adapter, "weather")

    assert out["ok"] and out["structured_call"] and out["answered"]
    assert out["calls"] == [{"tool": probe.WEATHER_TOOL, "arguments": {"city": "Krakow"}}]
    assert [r["finish_reason"] for r in out["rounds"]] == ["stop", "stop"]
    assert out["serving_fingerprint"] == "vllm-test" and out["empty_reply_rounds"] == []
    # the request: the stub tool only, the config's model, and the result sent back by id
    assert [t["function"]["name"] for t in server.bodies[0]["tools"]] == [probe.WEATHER_TOOL]
    assert server.bodies[1]["messages"][-1]["tool_call_id"] == "aB3dE5gH7"


@pytest.mark.asyncio
async def test_the_array_probe_offers_the_real_check_readiness_and_reads_the_extent() -> None:
    adapter, server = build(
        [
            reply(calls=[("aB3dE5gH7", probe.ARRAY_TOOL, {"extent": EXTENT})]),
            reply(content="Yes, both are ready."),
        ]
    )

    out = await probe.run_probe(adapter, "array")

    assert out["ok"] and out["arguments_ok"]
    tools = server.bodies[0]["tools"]
    assert [t["function"]["name"] for t in tools] == [probe.ARRAY_TOOL]
    parameters = tools[0]["function"]["parameters"]
    assert "extent" in parameters["required"] and parameters["properties"]["extent"]["type"] == (
        "array"
    )  # the real schema: a required array of objects
    assert out["calls"][0]["arguments"] == {"extent": EXTENT}


@pytest.mark.asyncio
async def test_a_reply_with_no_call_and_no_text_is_the_silent_miss_and_is_not_ok() -> None:
    """The parser limit the serving owner reported: a call whose arguments hold an array can come
    back with no `tool_calls` and empty content. The probe names the round."""
    adapter, _ = build([reply(content=None)])

    out = await probe.run_probe(adapter, "array")

    assert not out["ok"] and not out["structured_call"] and not out["answered"]
    assert out["empty_reply_rounds"] == [0]
    assert out["calls"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("extent", ["my-dataset", [], [{"files": ["a"]}], ["my-dataset"]])
async def test_an_extent_that_is_not_an_array_of_dataset_objects_is_not_ok(extent) -> None:
    adapter, _ = build(
        [reply(calls=[("aB3dE5gH7", probe.ARRAY_TOOL, {"extent": extent})]), reply(content="ok")]
    )

    out = await probe.run_probe(adapter, "array")

    assert out["structured_call"] and not out["arguments_ok"] and not out["ok"]


@pytest.mark.asyncio
async def test_the_probe_is_bounded_makes_no_retry_and_leaks_no_key() -> None:
    """A model that keeps calling stops at the round cap; the module's retry count is back to what
    it was; and the key, which the adapter holds, is nowhere in the result."""
    loop = [reply(calls=[("aB3dE5gH7", probe.WEATHER_TOOL, {"city": "Krakow"})])] * 8
    adapter, server = build(loop)
    before = openai_compat.RETRY_MAX_ATTEMPTS

    out = await probe.run_probe(adapter, "weather")

    assert len(server.bodies) == probe.MAX_ROUNDS and not out["answered"] and not out["ok"]
    assert before == openai_compat.RETRY_MAX_ATTEMPTS
    assert "SECRET" not in json.dumps(out)


@pytest.mark.asyncio
async def test_a_server_that_refuses_the_connection_fails_at_once_without_retrying() -> None:
    attempts = []

    def refuse(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        raise httpx.ConnectError("refused", request=request)

    config = LLMConfig(name="m", api_base=BASE, api_key="k", model_id="v/m")
    adapter = OpenAICompatAdapter(config)
    adapter._client = AsyncOpenAI(
        api_key="k",
        base_url=BASE,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(refuse)),
    )

    out = await probe.run_probe(adapter, "weather")

    assert attempts == [1] and not out["ok"] and out["error"].startswith("APIConnectionError")


def test_an_unknown_config_is_a_bad_invocation(capsys) -> None:
    assert probe.main(["--config", str(EXAMPLE), "--model", "no-such-model"]) == 2
    assert "no config 'no-such-model'" in capsys.readouterr().err


def test_a_claude_config_is_refused_by_the_probe(capsys) -> None:
    assert probe.main(["--config", str(EXAMPLE), "--model", "sonnet-medium"]) == 2
    assert "claude_sdk config" in capsys.readouterr().err
