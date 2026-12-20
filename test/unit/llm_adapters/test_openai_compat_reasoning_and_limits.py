"""OpenAICompatAdapter against a vLLM-shaped server, through the real OpenAI SDK (an httpx mock
transport, no network): the reasoning field, the `length` finish, and the served context's
limit (design/10, "The small-model probes" and "The context limit").

- vLLM with a reasoning parser returns the reasoning as `reasoning`. The adapter echoes it on the
  assistant message as `reasoning_content` (vLLM 0.35 renames that to `reasoning` and gives the
  chat template both), never inside `content`.
- Reasoning tokens count toward max_tokens. A `length` finish ends the trial at once: no call cut
  with it is run, and the record keeps the finish. A `length` finish below max_tokens is the
  served context's doing (vLLM lowers max_tokens to the room left), recorded as such.
- vLLM refuses with HTTP 400 a request whose prompt does not fit the context. That is a context
  overflow, not an adapter error; every other 400 stays an adapter error.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from openai import AsyncOpenAI

from benchmark.k2val.artefact import CONTEXT_FLAG
from benchmark.llm_adapters import LLMConfig
from benchmark.llm_adapters.openai_compat import (
    CONTEXT_OVERFLOW,
    OpenAICompatAdapter,
    context_overflow_message,
)
from test.unit.llm_adapters.fakes import FakeMcpApp

BASE = "http://vllm.test/v1"


def reply(
    *,
    content: str | None = None,
    reasoning: str | None = None,
    calls: list[tuple[str, dict]] = (),
    finish: str = "stop",
    prompt_tokens: int = 100,
    completion_tokens: int = 20,
    reasoning_tokens: int | None = None,
    reasoning_field: str = "reasoning",
) -> httpx.Response:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if reasoning is not None:
        message[reasoning_field] = reasoning
    if calls:
        message["tool_calls"] = [
            {
                "id": f"call-{i}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            for i, (name, args) in enumerate(calls)
        ]
    usage: dict[str, Any] = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }
    if reasoning_tokens is not None:
        usage["completion_tokens_details"] = {"reasoning_tokens": reasoning_tokens}
    body = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 0,
        "model": "vendor/model",
        "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        "usage": usage,
    }
    return httpx.Response(200, json=body)


def refusal(message: str, status: int = 400, param: str | None = "input_tokens") -> httpx.Response:
    """vLLM's error body (ErrorResponse: {"error": {message, type, param, code}})."""
    kind = "BadRequestError" if status == 400 else "ServiceUnavailableError"
    body = {"error": {"message": message, "type": kind, "param": param, "code": status}}
    return httpx.Response(status, json=body)


class Server:
    """Answers each request with the next scripted response; keeps every request body."""

    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = list(responses)
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        return self.responses.pop(0)


def build(responses: list[httpx.Response], **kw: Any) -> tuple[OpenAICompatAdapter, Server]:
    config = LLMConfig(
        name="m", api_base=BASE, api_key="loopback-SECRET", model_id="vendor/model", **kw
    )
    adapter = OpenAICompatAdapter(config)
    server = Server(responses)
    adapter._client = AsyncOpenAI(
        api_key="loopback-SECRET",
        base_url=BASE,
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(server)),
    )
    return adapter, server


async def run(adapter: OpenAICompatAdapter, app: FakeMcpApp | None = None):
    return await adapter.dispatch(
        system_prompt="s",
        user_prompt="u",
        mcp_app=app or FakeMcpApp(),
        allowed_tools=frozenset({"echo"}),
    )


# --- the reasoning field ---------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_reasoning_goes_back_as_a_field_of_its_message_never_as_content() -> None:
    adapter, server = build(
        [
            reply(reasoning="I should call echo.", calls=[("echo", {"x": 1})], finish="tool_calls"),
            reply(content="done", reasoning="It answered."),
        ]
    )

    out = await run(adapter)

    assert (out.final_answer, out.finish_reason, out.error) == ("done", "stop", None)
    assistant = server.bodies[1]["messages"][2]
    assert assistant["role"] == "assistant"
    assert assistant["reasoning_content"] == "I should call echo."
    assert assistant["content"] is None
    assert assistant["tool_calls"][0]["function"] == {"name": "echo", "arguments": '{"x": 1}'}
    # the reasoning is in no message's content, so a template that reads content never sees it
    contents = [m.get("content") or "" for m in server.bodies[1]["messages"]]
    assert not any("I should call echo." in c for c in contents)


@pytest.mark.asyncio
async def test_each_round_records_its_reasoning_length_and_token_counts() -> None:
    adapter, _ = build(
        [
            reply(
                reasoning="r" * 40,
                calls=[("echo", {"x": 1})],
                finish="tool_calls",
                prompt_tokens=900,
                completion_tokens=60,
                reasoning_tokens=45,
            ),
            reply(content="ok", prompt_tokens=1000, completion_tokens=5),
        ]
    )

    out = await run(adapter)

    first, second = out.raw_trace["rounds"]
    assert first["reasoning_text_length"] == 40
    assert (first["prompt_tokens"], first["completion_tokens"]) == (900, 60)
    assert first["reasoning_tokens"] == 45
    assert second["reasoning_text_length"] == 0 and "reasoning_tokens" not in second
    assert (out.usage_in_tokens, out.usage_out_tokens) == (1900, 65)


# --- each round's reasoning text, in the record only (design/25) ---------------------------
#
# Phase A could not tell an answer left in the reasoning field from no answer (Qwen3.6's empty
# final content, PPAM's L-1; design/21): a round's reasoning reached the record only inside the
# next request's messages, so the last round's never did. Each round now keeps its reasoning text
# in its log, bounded (the head and the tail, and how many characters were cut), and the field it
# came in. Nothing is sent back that was not before.


@pytest.mark.asyncio
async def test_each_round_keeps_its_reasoning_text_the_last_one_included() -> None:
    """L-1's shape: a call, then a last round with reasoning and no content."""
    adapter, server = build(
        [
            reply(reasoning="I should call echo.", calls=[("echo", {"x": 1})], finish="tool_calls"),
            reply(content=None, reasoning="The answer is 5 files."),
        ]
    )

    out = await run(adapter)

    first, last = out.raw_trace["rounds"]
    assert first["reasoning_text"] == "I should call echo."
    assert last["reasoning_text"] == "The answer is 5 files."
    assert (first["reasoning_chars_cut"], last["reasoning_chars_cut"]) == (0, 0)
    assert first["reasoning_field"] == last["reasoning_field"] == "reasoning"
    assert out.final_answer == ""
    assert len(server.bodies) == 2


@pytest.mark.asyncio
async def test_the_reasoning_content_field_is_kept_and_named() -> None:
    """vLLM before 0.35 and some providers send `reasoning_content`; the record says which."""
    adapter, server = build(
        [
            reply(
                reasoning="via the older field",
                reasoning_field="reasoning_content",
                calls=[("echo", {"x": 1})],
                finish="tool_calls",
            ),
            reply(content="done"),
        ]
    )

    out = await run(adapter)

    first, last = out.raw_trace["rounds"]
    assert first["reasoning_text"] == "via the older field"
    assert first["reasoning_field"] == "reasoning_content"
    assert server.bodies[1]["messages"][2]["reasoning_content"] == "via the older field"
    # a round with no reasoning has no reasoning keys beside its length
    assert "reasoning_text" not in last and "reasoning_field" not in last
    assert last["reasoning_text_length"] == 0


@pytest.mark.asyncio
async def test_a_long_reasoning_keeps_its_head_and_tail_and_counts_the_cut() -> None:
    from benchmark.llm_adapters.openai_compat import (
        REASONING_HEAD_CHARS as HEAD,
    )
    from benchmark.llm_adapters.openai_compat import (
        REASONING_TAIL_CHARS as TAIL,
    )

    text = "H" * HEAD + "m" * 5000 + "T" * (TAIL - 13) + "final answer."
    adapter, server = build(
        [
            reply(reasoning=text, calls=[("echo", {"x": 1})], finish="tool_calls"),
            reply(content="ok"),
        ]
    )

    out = await run(adapter)

    first = out.raw_trace["rounds"][0]
    assert first["reasoning_text_length"] == len(text)
    assert first["reasoning_chars_cut"] == 5000
    stored = first["reasoning_text"]
    assert stored == "H" * HEAD + "\n[... 5000 characters cut ...]\n" + text[-TAIL:]
    assert stored.endswith("final answer.")
    # the model is sent its own reasoning whole, as before: the bound is the record's only
    assert server.bodies[1]["messages"][2]["reasoning_content"] == text


@pytest.mark.asyncio
async def test_reasoning_at_the_bound_is_kept_whole() -> None:
    from benchmark.llm_adapters.openai_compat import REASONING_HEAD_CHARS, REASONING_TAIL_CHARS

    text = "x" * (REASONING_HEAD_CHARS + REASONING_TAIL_CHARS)
    adapter, _ = build([reply(content="ok", reasoning=text)])

    out = await run(adapter)

    assert out.raw_trace["rounds"][0]["reasoning_text"] == text
    assert out.raw_trace["rounds"][0]["reasoning_chars_cut"] == 0


@pytest.mark.asyncio
async def test_the_record_s_reasoning_is_never_sent_back() -> None:
    """Every request is what it was before this record existed: the stored keys appear in none,
    and the earlier rounds' messages carry the reasoning exactly as the adapter sent it."""
    long = "r" * 20000
    adapter, server = build(
        [
            reply(reasoning=long, calls=[("echo", {"x": 1})], finish="tool_calls"),
            reply(reasoning="second", calls=[("echo", {"x": 2})], finish="tool_calls"),
            reply(content="done", reasoning="third"),
        ]
    )

    out = await run(adapter)

    assert len(server.bodies) == 3
    for body in server.bodies:
        sent = json.dumps(body)
        assert "reasoning_text" not in sent and "reasoning_chars_cut" not in sent
        assert "characters cut" not in sent and "reasoning_field" not in sent
    assistants = [m for m in server.bodies[2]["messages"] if m["role"] == "assistant"]
    assert [m["reasoning_content"] for m in assistants] == [long, "second"]
    assert set(assistants[0]) == {"role", "content", "reasoning_content", "tool_calls"}
    # the log's copies of the requests carry no stored text either
    for entry in out.raw_trace["rounds"]:
        assert "characters cut" not in json.dumps(entry["messages_pre_request"])


@pytest.mark.asyncio
async def test_a_round_cut_at_max_tokens_keeps_its_reasoning() -> None:
    """M-80's shape: the reasoning took the whole budget; its text is now in the record."""
    adapter, _ = build(
        [reply(reasoning="loop " * 10, finish="length", completion_tokens=8192)],
        max_tokens=8192,
    )

    out = await run(adapter)

    assert out.raw_trace["rounds"][0]["reasoning_text"] == "loop " * 10


@pytest.mark.asyncio
async def test_a_reasoning_that_is_not_text_is_not_stored_as_text() -> None:
    adapter, _ = build([reply(content="ok", reasoning=["a", "b"])])  # type: ignore[arg-type]

    out = await run(adapter)

    assert "reasoning_text" not in out.raw_trace["rounds"][0]


# --- a length finish ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_length_finish_ends_the_trial_and_runs_no_call_cut_with_it() -> None:
    """A parser can take an unclosed call: a call cut at the limit is never run."""
    app = FakeMcpApp()
    adapter, server = build(
        [
            reply(
                reasoning="long",
                calls=[("echo", {"x": 1})],
                finish="length",
                completion_tokens=16000,
            ),
            reply(content="never asked for"),
        ],
        max_tokens=16000,
    )

    out = await run(adapter, app)

    assert len(server.bodies) == 1
    assert app.calls == [] and out.tool_calls == ()
    assert (out.finish_reason, out.final_answer, out.error) == ("length", "", None)
    assert out.raw_trace["rounds"][0]["tool_calls_not_run"] == ["echo"]
    assert CONTEXT_OVERFLOW not in out.raw_trace  # max_tokens itself was reached


@pytest.mark.asyncio
async def test_reasoning_that_uses_the_whole_budget_leaves_no_answer() -> None:
    adapter, _ = build(
        [
            reply(
                reasoning="x" * 500, finish="length", completion_tokens=8192, reasoning_tokens=8192
            )
        ],
        max_tokens=8192,
    )

    out = await run(adapter)

    assert (out.finish_reason, out.final_answer) == ("length", "")
    assert out.raw_trace["rounds"][0]["reasoning_text_length"] == 500
    assert out.raw_trace["rounds"][0]["reasoning_tokens"] == 8192


def _cut(prompt_tokens: int, completion_tokens: int) -> list[httpx.Response]:
    return [
        reply(calls=[("echo", {"x": 1})], finish="tool_calls", prompt_tokens=60000),
        reply(
            content="half an ans",
            finish="length",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        ),
    ]


@pytest.mark.asyncio
async def test_a_length_finish_that_fills_the_served_context_is_the_contexts_limit() -> None:
    """vLLM lowers max_tokens to the room left in the context; the output stops there, the
    prompt and the output together exactly the context the config states."""
    adapter, _ = build(_cut(64000, 1536), max_tokens=8192, served_context=65536)

    out = await run(adapter)

    assert out.finish_reason == "length" and out.error is None
    assert out.final_answer == "half an ans"
    assert out.raw_trace[CONTEXT_OVERFLOW] == {
        "kind": "clamped",
        "round": 1,
        "prompt_tokens": 64000,
        "completion_tokens": 1536,
        "max_tokens": 8192,
        "served_context": 65536,
    }
    assert len(out.tool_calls) == 1  # the calls before it were run, and are kept


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("served_context", "prompt_tokens", "completion_tokens"),
    [
        (65536, 30000, 1536),  # stopped short of the context: a cap in front of the model
        (65536, 64000, 1000),  # short of it by any amount: equality only
        (None, 64000, 1536),  # no context stated: never read as the context's limit
        (65536, 57344, 8192),  # max_tokens reached, even at the context's end: the panel's cap
    ],
)
async def test_any_other_length_finish_stays_a_plain_length(
    served_context: int | None, prompt_tokens: int, completion_tokens: int
) -> None:
    adapter, _ = build(
        _cut(prompt_tokens, completion_tokens), max_tokens=8192, served_context=served_context
    )

    out = await run(adapter)

    assert out.finish_reason == "length" and out.error is None
    assert CONTEXT_OVERFLOW not in out.raw_trace
    last = out.raw_trace["rounds"][-1]  # the counts stay in the record, for the hand reading
    assert (last["prompt_tokens"], last["completion_tokens"]) == (prompt_tokens, completion_tokens)


# --- the served context refuses the request ----------------------------------------------------

# vLLM 0.35.0 and main (Python and Rust front ends): vllm/renderers/params.py,
# vllm/entrypoints/serve/utils/api_utils.py, rust/src/text/src/error.rs, vllm/sampling_params.py.
VLLM_CONTEXT_REFUSALS = [
    "This model's maximum context length is 65536 tokens. However, your prompt contains 65601 "
    "input tokens, which exceeds this limit even without any output tokens. Please reduce the "
    "length of the input prompt.",
    "This model's maximum context length is 65536 tokens. However, your prompt contains at least "
    "65537 input tokens, which exceeds this limit even without any output tokens. Please reduce "
    "the length of the input prompt.",
    "This model's maximum context length is 65536 tokens. However, your prompt fills it with "
    "65536 input tokens, leaving no room for output tokens. Please reduce the length of the "
    "input prompt.",
    "Input length (65601) exceeds model's maximum context length (65536).",
    "max_tokens=70000 cannot be greater than max_model_len=65536. Please request fewer output "
    "tokens.",
    "max_tokens must be at least 1, got 0.",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("message", VLLM_CONTEXT_REFUSALS)
async def test_vllms_refusal_of_an_over_long_request_is_a_context_overflow(message: str) -> None:
    adapter, server = build(
        [reply(calls=[("echo", {"x": 1})], finish="tool_calls"), refusal(message)],
        max_tokens=8192,
    )

    out = await run(adapter)

    assert len(server.bodies) == 2
    assert out.error is None  # not an adapter error: a resume would only meet the limit again
    assert out.finish_reason == CONTEXT_OVERFLOW == CONTEXT_FLAG
    assert out.final_answer == "" and out.rounds_used == 1
    assert out.raw_trace[CONTEXT_OVERFLOW] == {
        "kind": "rejected",
        "round": 1,
        "status": 400,
        "message": message,
    }
    assert len(out.tool_calls) == 1  # the first round's call was run and is kept


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        # Inkling's chat template raises these (a jinja TemplateError: HTTP 400)
        refusal("tool call arguments must be an object", param=None),
        refusal("Unknown reasoning_effort: huge", param=None),
        refusal("top_k must be 0 (disable), or at least 1, got -5.", param=None),
        refusal("The model is loading", status=503, param=None),
    ],
)
async def test_any_other_error_stays_an_adapter_error(response: httpx.Response) -> None:
    adapter, _ = build([response])

    out = await run(adapter)

    assert out.finish_reason == "adapter_error"
    assert out.error and CONTEXT_OVERFLOW not in out.raw_trace


def test_the_overflow_reader_needs_a_400() -> None:
    from openai import APIStatusError

    client = AsyncOpenAI(api_key="k", base_url=BASE)
    request = httpx.Request("POST", f"{BASE}/chat/completions")
    for status, expected in ((400, True), (422, False), (500, False)):
        response = refusal(VLLM_CONTEXT_REFUSALS[0], status=status)
        response.request = request
        err = client._make_status_error_from_response(response)
        assert isinstance(err, APIStatusError)
        assert (context_overflow_message(err) is not None) is expected
    assert context_overflow_message(ValueError(VLLM_CONTEXT_REFUSALS[0])) is None


# --- the small models' requests ----------------------------------------------------------------


@pytest.mark.asyncio
async def test_qwen4s_request_carries_the_cards_six_sampling_values_and_its_cap() -> None:
    adapter, server = build(
        [reply(content="ok")],
        temperature=1.0,
        top_p=0.95,
        extra={"top_k": 20, "min_p": 0.0, "presence_penalty": 0.0, "repetition_penalty": 1.0},
        max_tokens=8192,
    )

    await run(adapter)

    (body,) = server.bodies
    sent = {k: body[k] for k in ("temperature", "top_p", "top_k", "min_p", "presence_penalty")}
    assert sent == {
        "temperature": 1.0,
        "top_p": 0.95,
        "top_k": 20,
        "min_p": 0.0,
        "presence_penalty": 0.0,
    }
    assert (body["repetition_penalty"], body["max_tokens"]) == (1.0, 8192)
    assert body["tool_choice"] == "auto"
    assert "chat_template_kwargs" not in body  # thinking at the card's default, not switched


@pytest.mark.asyncio
async def test_inklings_request_carries_temperature_and_nothing_else() -> None:
    adapter, server = build([reply(content="ok")], temperature=1.0, max_tokens=16000)

    await run(adapter)

    (body,) = server.bodies
    assert body["temperature"] == 1.0 and body["max_tokens"] == 16000
    for absent in ("top_p", "top_k", "min_p", "presence_penalty", "repetition_penalty"):
        assert absent not in body
