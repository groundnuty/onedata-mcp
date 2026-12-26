"""`split_text_and_calls` (design/10, "Text and a call in one message"): what is sent back for an
assistant message that holds text and tool calls, with the option on and off, through the real
OpenAI SDK (an httpx mock transport, no network). The record keeps the message as it was given."""

from __future__ import annotations

import pytest

from test.unit.llm_adapters.test_openai_compat_reasoning_and_limits import build, reply, run

ONE = [("echo", {"x": 1})]
TWO = [("echo", {"x": 1}), ("echo", {"x": 2})]


def assistant(messages: list[dict]) -> list[tuple]:
    """Each message after the brief: its role, its text, the ids of its calls."""
    return [
        (m["role"], m.get("content"), [c["id"] for c in m.get("tool_calls") or []])
        if m["role"] == "assistant"
        else (m["role"], m["tool_call_id"])
        for m in messages[2:]
    ]


async def sent_after(first, *, on: bool, **kw):
    adapter, server = build([first, reply(content="Done.")], split_text_and_calls=on, **kw)
    result = await run(adapter)
    assert (result.error, result.final_answer) == (None, "Done.")
    (_, second) = server.bodies
    kept = result.raw_trace["rounds"][1]["messages_pre_request"]
    return second["messages"], kept


@pytest.mark.asyncio
@pytest.mark.parametrize("calls", [ONE, TWO], ids=["one call", "two calls"])
async def test_text_and_calls_go_back_as_two_messages_with_the_option_only(calls) -> None:
    ids = [f"call-{i}" for i in range(len(calls))]
    answers = [("tool", i) for i in ids]
    whole = [("assistant", "My plan.", ids), *answers]

    on, kept = await sent_after(reply(content="My plan.", calls=calls), on=True)
    assert assistant(on) == [("assistant", "My plan.", []), ("assistant", None, ids), *answers]
    assert "tool_calls" not in on[2]  # not an empty list, which a server may refuse
    assert assistant(kept) == whole  # the record: as the model gave it

    off, kept_off = await sent_after(reply(content="My plan.", calls=calls), on=False)
    assert assistant(off) == whole
    assert off == kept_off == kept
    assert on[3]["tool_calls"] == off[2]["tool_calls"]  # the calls themselves are the same


@pytest.mark.asyncio
@pytest.mark.parametrize("text", [None, "", " \n\t"], ids=["none", "empty", "blanks"])
async def test_a_call_without_a_text_goes_back_as_it_is(text) -> None:
    on, kept = await sent_after(reply(content=text, calls=ONE), on=True)
    off, _ = await sent_after(reply(content=text, calls=ONE), on=False)
    assert on == off == kept
    assert assistant(on) == [("assistant", text or None, ["call-0"]), ("tool", "call-0")]


@pytest.mark.asyncio
async def test_the_reasoning_stays_before_the_text() -> None:
    on, _ = await sent_after(reply(content="My plan.", reasoning="Hmm.", calls=ONE), on=True)
    assert on[2] == {"role": "assistant", "content": "My plan.", "reasoning_content": "Hmm."}
    assert sorted(on[3]) == ["content", "role", "tool_calls"]


@pytest.mark.asyncio
async def test_each_round_is_split_every_time_the_conversation_is_sent() -> None:
    first, second = (reply(content=text, calls=ONE) for text in ("One.", "Two."))
    adapter, server = build([first, second, reply(content="Done.")], split_text_and_calls=True)
    await run(adapter)
    texts = [[m.get("content") for m in b["messages"][2:]] for b in server.bodies]
    assert [t[0:2] for t in texts[1:]] == [["One.", None]] * 2
    assert texts[2][3:5] == ["Two.", None]
