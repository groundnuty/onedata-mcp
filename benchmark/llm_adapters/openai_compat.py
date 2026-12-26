"""OpenAI-compatible adapter — drives any provider that speaks the OpenAI
chat-completions + function-calling protocol.

Used for:
- PLGrid Forge (Llama 3.3 70B, Qwen 3 32B / Qwen 3.5 122B)
- AGH-hosted vLLM (Llama, Qwen)
- OpenRouter (when routing to any OpenAI-compat upstream)
- Future GLM-4.7-Flash / DeepSeek / etc. via Forge

Pattern adapted from the pre-existing test/plgrid/forge_harness.py with
two extensions: (a) captures tool_call results into ToolCall.result so
the oracle has the agent's full view; (b) factors the agent loop into
something the trial-runner can call uniformly across LLMs.
"""

from __future__ import annotations

import asyncio
import copy
import json
import time
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from openai import APIConnectionError, APITimeoutError, AsyncOpenAI, BadRequestError, RateLimitError

from benchmark._runtime_types import ToolCall
from benchmark.llm_adapters._protocol import LLMConfig, TrialDispatch

# Truncate per-tool-call results captured into ToolCall.result. The full
# result still drives the agent's next turn; this cap is just for the
# trace artefact so oracles + post-hoc analysis don't OOM on huge files.
TOOL_RESULT_CAP_BYTES = 8 * 1024

# The finish reason of a dispatch that ended because the conversation no longer fits the served
# context (`raw_trace["context_overflow"]` says how). Not the model's: the K2 runner records it
# as NO_RESULT "context limit" with the flag `context_overflow` (design/10, "The context limit").
CONTEXT_OVERFLOW = "context_overflow"

# How vLLM (read at 0.35.0, 0.36.0rc0 and main, both its Python and its Rust front ends, on
# 2026-12-17) refuses, with HTTP 400, a request that does not fit the served context:
# - "This model's maximum context length is N tokens. However, your prompt contains M input
#   tokens, which exceeds this limit even without any output tokens. ..." (the prompt alone is
#   over the context; also "... your prompt fills it with N input tokens, leaving no room for
#   output tokens", and a character-count form of the first);
# - "Input length (M) exceeds model's maximum context length (N)." (the same, a later check);
# - "max_tokens=X cannot be greater than max_model_len=N. ..." (max_tokens alone is over it);
# - "max_tokens must be at least 1, got 0." (a prompt exactly the context's length: the room
#   left for output is 0; this adapter never sends a max_tokens of 0 itself).
# A prompt that fits with max_tokens that does not is NOT refused: vLLM lowers max_tokens to the
# room left, and the output then ends with finish_reason "length" below max_tokens, the prompt
# and the output together filling the context (see `_clamped_overflow`). Every other 400 (a
# template's own exception, a bad field) is an adapter error, as before.
CONTEXT_LIMIT_MARKERS = (
    "maximum context length",
    "max_model_len",
    "max_tokens must be at least 1, got 0",
)
CONTEXT_MESSAGE_CAP = 1000


def context_overflow_message(exc: BaseException) -> str | None:
    """The server's message when `exc` is its HTTP 400 refusal of a request that does not fit
    the served context (CONTEXT_LIMIT_MARKERS), else None."""
    if not isinstance(exc, BadRequestError) or getattr(exc, "status_code", None) != 400:
        return None
    message = str(exc)
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        inner = body.get("error", body)
        if isinstance(inner, dict) and isinstance(inner.get("message"), str):
            message = inner["message"]
    lowered = str(exc).lower() + " " + message.lower()
    if not any(marker in lowered for marker in CONTEXT_LIMIT_MARKERS):
        return None
    return message[:CONTEXT_MESSAGE_CAP]


# Each round's reasoning text, kept in its log entry (`rounds`), never in a message: the request
# sends the reasoning back whole, as before. A round's reasoning reached the record only inside
# the next request's `messages_pre_request`, so the last round's never did, and an answer left in
# the reasoning field could not be told from none (Qwen3.6's empty final content, PPAM's L-1;
# design/21, design/25). Bounded per round, in characters: the head and the tail (where such an
# answer would be), joined by a line that says how many characters were cut between them.
REASONING_HEAD_CHARS = 2048
REASONING_TAIL_CHARS = 6144


def _reasoning_record(msg: Any) -> dict[str, Any]:
    """The round's reasoning for its log: the field it came in (vLLM 0.35 on: `reasoning`; older
    vLLM and some providers: `reasoning_content`), its text bounded, and the characters cut.
    Nothing for a round without reasoning text."""
    for field in ("reasoning", "reasoning_content"):
        text = getattr(msg, field, None)
        if text:
            break
    else:
        return {}
    if not isinstance(text, str):
        return {}
    cut = len(text) - REASONING_HEAD_CHARS - REASONING_TAIL_CHARS
    if cut > 0:
        text = (
            text[:REASONING_HEAD_CHARS]
            + f"\n[... {cut} characters cut ...]\n"
            + text[-REASONING_TAIL_CHARS:]
        )
    return {"reasoning_field": field, "reasoning_text": text, "reasoning_chars_cut": max(cut, 0)}


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _round_usage(usage: Any) -> dict[str, int]:
    """The response's token counts, for the round's log: prompt, completion and, when the server
    gives them, the reasoning tokens (which vLLM counts in the completion tokens)."""
    if usage is None:
        return {}
    out: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens"):
        if (n := _int(getattr(usage, key, None))) is not None:
            out[key] = n
    details = getattr(usage, "completion_tokens_details", None)
    if (n := _int(getattr(details, "reasoning_tokens", None))) is not None:
        out["reasoning_tokens"] = n
    return out


def _clamped_overflow(
    round_ix: int, usage: dict[str, int], max_tokens: int, served_context: int | None
) -> dict | None:
    """A `length` finish that the served context caused: vLLM lowered max_tokens to the room
    left (`min(max_tokens, max_model_len - prompt)`), so the output stopped below max_tokens with
    the prompt and the output together exactly the served context.

    Only that equality decides, against the context the config states. A cap on max_tokens
    somewhere in front of the model (a gateway, a server's own output cap) also stops the output
    below max_tokens, but not at the context's end; such a finish, or any finish when the config
    states no context (or a stale one), stays a plain `length`, its counts in the round's log, to
    be classified by hand."""
    prompt, completion = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if served_context is None or prompt is None or completion is None:
        return None
    if completion >= max_tokens or prompt + completion != served_context:
        return None
    return {
        "kind": "clamped",
        "round": round_ix,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "max_tokens": max_tokens,
        "served_context": served_context,
    }


# Retry-with-backoff configuration for transient upstream failures
# (HTTP 429 rate-limits, network timeouts, connection resets). Witnessed
# 2026-05-02 on V4-pro via OpenRouter→SiliconFlow at
# --scenario-parallelism 1: initial 4-attempt budget (2/4/8s, ~14s
# total) wasn't enough — D3 trial in run T210825 hit a SiliconFlow
# rate-limit window longer than 14s and exhausted retries. Bumped to
# 6 attempts with cap 32s; total wait = 2+4+8+16+32 = 62s, covering
# typical SiliconFlow rate-limit windows (~60s).
RETRY_MAX_ATTEMPTS = 6  # 1 initial + 5 retries
RETRY_BASE_DELAY_SECONDS = 2.0
RETRY_MAX_DELAY_SECONDS = 32.0


async def _create_with_retry(
    client: AsyncOpenAI,
    *,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    temperature: float,
    max_tokens: int,
    extra_body: dict[str, Any] | None,
    top_p: float | None = None,
) -> Any:
    """chat.completions.create with bounded exponential-backoff retry on
    transient upstream failures. Non-transient errors (auth, malformed
    request, 4xx other than 429) propagate immediately.
    """
    last_exc: Exception | None = None
    # Optional sampling fields are left out of the request when unset.
    optional: dict[str, Any] = {} if top_p is None else {"top_p": top_p}
    for attempt in range(RETRY_MAX_ATTEMPTS):
        try:
            return await client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                temperature=temperature,
                max_tokens=max_tokens,
                extra_body=extra_body,
                **optional,
            )
        except (RateLimitError, APITimeoutError, APIConnectionError) as e:
            last_exc = e
            if attempt == RETRY_MAX_ATTEMPTS - 1:
                raise
            # Exponential backoff: 2s, 4s, 8s, 16s, 32s (capped).
            delay = min(RETRY_BASE_DELAY_SECONDS * (2**attempt), RETRY_MAX_DELAY_SECONDS)
            await asyncio.sleep(delay)
    # Defensive: loop always either returns or raises, but appease type-checkers.
    assert last_exc is not None
    raise last_exc


class OpenAICompatAdapter:
    """Adapter implementing the LLMAdapter protocol over OpenAI-compat endpoints."""

    def __init__(self, config: LLMConfig) -> None:
        if not config.api_base:
            raise ValueError(f"OpenAI-compat adapter requires api_base; got {config!r}")
        self.config = config
        self._client = AsyncOpenAI(api_key=config.api_key, base_url=config.api_base)
        # `system_fingerprint` of each response, when the endpoint returns one (read by the
        # K2 validation panel; kept off `raw_trace`, whose shape the PPAM artefacts carry).
        self.fingerprints: list[str] = []

    async def dispatch(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        mcp_app: FastMCP,
        allowed_tools: frozenset[str],
    ) -> TrialDispatch:
        from benchmark.llm_adapters._tool_export import build_openai_tools

        openai_tools = await build_openai_tools(mcp_app, allowed_tools)

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        loop_t0 = time.perf_counter()
        captured_calls: list[ToolCall] = []
        usage_in = 0
        usage_out = 0
        finish_reason: str | None = None
        final_text: str | None = None
        rounds_log: list[dict[str, Any]] = []

        # Per-LLM extras forwarded to the OpenAI-compat endpoint as
        # `extra_body`. Used for OpenRouter's `provider` routing block
        # (pin to a specific upstream provider) and any other vendor-
        # specific knobs configured per LLM via `LLMConfig.extra`.
        extra_body = self.config.extra or None
        overflow: dict[str, Any] | None = None

        for round_ix in range(self.config.max_tool_rounds):
            messages_pre = copy.deepcopy(messages)
            try:
                response = await _create_with_retry(
                    self._client,
                    model=self.config.model_id,
                    # the record (`messages_pre_request`) keeps them as the model gave them
                    messages=(
                        text_before_calls(messages)
                        if self.config.split_text_and_calls
                        else messages
                    ),
                    tools=openai_tools,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                    extra_body=extra_body,
                    top_p=self.config.top_p,
                )
            except Exception as e:  # noqa: BLE001
                if (message := context_overflow_message(e)) is not None:
                    # the conversation no longer fits the served context: a deployment limit,
                    # not an adapter error (which a resumed run would run again, to the same end)
                    return TrialDispatch(
                        final_answer="",
                        tool_calls=tuple(captured_calls),
                        rounds_used=round_ix,
                        finish_reason=CONTEXT_OVERFLOW,
                        usage_in_tokens=usage_in,
                        usage_out_tokens=usage_out,
                        wall_clock_seconds=time.perf_counter() - loop_t0,
                        raw_trace={
                            "rounds": rounds_log,
                            "error_round": round_ix,
                            CONTEXT_OVERFLOW: {
                                "kind": "rejected",
                                "round": round_ix,
                                "status": 400,
                                "message": message,
                            },
                        },
                        error=None,
                    )
                return TrialDispatch(
                    final_answer="",
                    tool_calls=tuple(captured_calls),
                    rounds_used=round_ix,
                    finish_reason="adapter_error",
                    usage_in_tokens=usage_in,
                    usage_out_tokens=usage_out,
                    wall_clock_seconds=time.perf_counter() - loop_t0,
                    raw_trace={"rounds": rounds_log, "error_round": round_ix},
                    error=f"{type(e).__name__}: {e}",
                )

            fingerprint = getattr(response, "system_fingerprint", None)
            if isinstance(fingerprint, str) and fingerprint:
                self.fingerprints.append(fingerprint)

            usage = getattr(response, "usage", None)
            if usage:
                usage_in += getattr(usage, "prompt_tokens", 0) or 0
                usage_out += getattr(usage, "completion_tokens", 0) or 0
            round_usage = _round_usage(usage)

            choice = response.choices[0]
            finish_reason = choice.finish_reason
            msg = choice.message
            tool_calls = list(msg.tool_calls or [])

            assistant_entry: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content or None,
            }
            # SiliconFlow / DeepSeek thinking-mode contract: when the
            # response carries reasoning content (the model's chain-of-
            # thought), the field MUST be echoed back on the prior-turn
            # assistant message in the next request, or SiliconFlow returns
            # HTTP 400 (code 20015 — "The `reasoning_content` in the
            # thinking mode must be passed back to the API.").
            #
            # Field-name convention varies by upstream:
            # - SiliconFlow's native API uses `reasoning_content`
            # - OpenRouter renames it to `reasoning` (also adds
            #   `reasoning_details` as a structured form)
            # We read whichever the SDK has (preferring `reasoning` since
            # OpenRouter is the only path that currently triggers this) and
            # echo as `reasoning_content` (the name SiliconFlow's error
            # explicitly demands; OpenRouter accepts the field on input
            # regardless and passes it through).
            #
            # Conditional: most providers / models don't emit any reasoning
            # field, and the no-op path preserves backward compatibility.
            #
            # vLLM (a reasoning parser on): the response's field is `reasoning`. On input, vLLM
            # 0.35 renames an assistant message's `reasoning_content` to `reasoning` and hands the
            # chat template both names, "for interleaved thinking"; the template decides whether
            # to render it. The reasoning is never put in `content`, so a template that reads
            # `content` sees the answer only. The templates of the panel's small-model probes
            # read `reasoning_content` and keep it within the turn (design/10, "The small-model
            # probes"): what their cards recommend for tool use.
            reasoning = getattr(msg, "reasoning", None) or getattr(msg, "reasoning_content", None)
            if reasoning:
                assistant_entry["reasoning_content"] = reasoning
                # Also pass `reasoning_details` through if OpenRouter
                # included it — some upstreams use the structured form to
                # verify the chain was preserved end-to-end.
                reasoning_details = getattr(msg, "reasoning_details", None)
                if reasoning_details:
                    assistant_entry["reasoning_details"] = reasoning_details
            if tool_calls:
                assistant_entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": getattr(tc, "type", "function") or "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for tc in tool_calls
                ]
            messages.append(assistant_entry)

            rounds_log.append(
                {
                    "round_index": round_ix,
                    "messages_pre_request": messages_pre,
                    "tool_calls_emitted": [tc.function.name for tc in tool_calls],
                    "finish_reason": finish_reason,
                    "content_text_length": len(msg.content or ""),
                    # what used the round's output budget: the reasoning, and the counts
                    "reasoning_text_length": len(reasoning) if isinstance(reasoning, str) else 0,
                    **round_usage,
                    # its text, bounded, in the record only (design/25)
                    **_reasoning_record(msg),
                }
            )

            if finish_reason == "length":
                # The output was cut at its token limit, reasoning tokens included. A call in it
                # may be cut too (a parser can take an unclosed call), so none is run, and the
                # trial ends here with finish_reason "length": no result, never a model's failure.
                if tool_calls:
                    rounds_log[-1]["tool_calls_not_run"] = [tc.function.name for tc in tool_calls]
                final_text = msg.content
                overflow = _clamped_overflow(
                    round_ix, round_usage, self.config.max_tokens, self.config.served_context
                )
                break

            if not tool_calls:
                final_text = msg.content
                break

            for tc in tool_calls:
                name = tc.function.name
                try:
                    arguments = json.loads(tc.function.arguments or "{}")
                    if not isinstance(arguments, dict):
                        arguments = {}
                except json.JSONDecodeError:
                    arguments = {}

                ok, content_text, error = await _dispatch_mcp(mcp_app, name, arguments)
                captured_calls.append(
                    ToolCall(
                        tool_name=name,
                        arguments=arguments,
                        succeeded=ok,
                        error=error,
                        result=content_text[:TOOL_RESULT_CAP_BYTES] if content_text else None,
                    )
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": content_text,
                    }
                )
        else:
            final_text = None  # max_tool_rounds reached without final answer

        return TrialDispatch(
            final_answer=final_text or "",
            tool_calls=tuple(captured_calls),
            rounds_used=len(rounds_log),
            finish_reason=finish_reason,
            usage_in_tokens=usage_in,
            usage_out_tokens=usage_out,
            wall_clock_seconds=time.perf_counter() - loop_t0,
            raw_trace={"rounds": rounds_log, **({CONTEXT_OVERFLOW: overflow} if overflow else {})},
            error=None,
        )


def text_before_calls(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The conversation with each assistant message that holds text and tool calls sent as two:
    the text (with its reasoning, which came before it), then the calls with no content.

    Gemma 4's chat template (published 2026-07-09) renders one such message as call, tool
    response, text, end of turn, so the model's turn is closed before it has read the response.
    It renders the two as text, call, response, and leaves the turn open (design/10, "Text and a
    call in one message"). A text of blanks only is none: that message goes as it is."""
    sent: list[dict[str, Any]] = []
    for message in messages:
        text = message.get("content")
        if (
            message["role"] == "assistant"
            and message.get("tool_calls")
            and isinstance(text, str)
            and text.strip()
        ):
            calls = message["tool_calls"]
            sent.append({k: v for k, v in message.items() if k != "tool_calls"})
            sent.append({"role": "assistant", "content": None, "tool_calls": calls})
        else:
            sent.append(message)
    return sent


async def _dispatch_mcp(
    app: FastMCP, tool_name: str, arguments: dict[str, Any]
) -> tuple[bool, str, str | None]:
    """Invoke a tool through the MCP server, return (ok, content, error)."""
    try:
        result = await app.call_tool(tool_name, arguments)
        return True, _result_to_text(result), None
    except ToolError as e:
        err = str(e)
        return False, json.dumps({"error": err}, ensure_ascii=False), err
    except Exception as e:  # noqa: BLE001
        err = str(e)
        return False, json.dumps({"error": err}, ensure_ascii=False), err


def _result_to_text(result: Any) -> str:
    """Best-effort serialisation of FastMCP tool result → string."""
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        if isinstance(structured, dict) and "result" in structured and len(structured) == 1:
            try:
                return json.dumps(structured["result"], ensure_ascii=False)
            except (TypeError, ValueError):
                return repr(structured["result"])
        try:
            return json.dumps(structured, ensure_ascii=False)
        except (TypeError, ValueError):
            return repr(structured)
    content = getattr(result, "content", None)
    if isinstance(content, list) and content:
        text = getattr(content[0], "text", None)
        if isinstance(text, str):
            return text
    return repr(result)
