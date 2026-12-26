"""Does the installed Claude CLI leave a private task's prompt on disk (design/53)? Run with

    K2VAL_CLI_LIVE=1 uv run pytest test/live/test_k2val_private_sessions.py -v -s

No model is called: the CLI gets a dead address, a dummy key and a config folder of its own. Run it
after an update of the CLI: the flag is the CLI's, not ours."""

from __future__ import annotations

import asyncio
import os
import shutil

import pytest

from benchmark.k2val.tasks import private

MARK = "the-prompt-of-a-closed-task"

pytestmark = pytest.mark.skipif(
    os.environ.get("K2VAL_CLI_LIVE") != "1" or not shutil.which("claude"),
    reason="set K2VAL_CLI_LIVE=1, with the Claude CLI installed",
)


async def session(home, work, extra: dict, *, streaming: bool) -> None:
    """One conversation as the leg (`streaming`) or the judge has it; it ends in an API error."""
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, query

    options = ClaudeAgentOptions(
        system_prompt="s",
        tools=[],
        mcp_servers={},
        max_turns=1,
        model="claude-haiku-5-5",
        setting_sources=[],
        cwd=str(work),
        cli_path=shutil.which("claude"),
        env={
            "CLAUDE_CONFIG_DIR": str(home),
            "ANTHROPIC_BASE_URL": "http://127.0.0.1:9",
            "ANTHROPIC_API_KEY": "dummy",
            "CLAUDE_CODE_OAUTH_TOKEN": "",
            "CLAUDE_CODE_MAX_RETRIES": "0",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        },
        extra_args={"strict-mcp-config": None, "disable-slash-commands": None, **extra},
    )
    try:
        async with asyncio.timeout(60):
            if streaming:
                async with ClaudeSDKClient(options=options) as client:
                    await client.query(MARK)
                    async for _ in client.receive_response():
                        pass
            else:
                async for _ in query(prompt=MARK, options=options):
                    pass
    except Exception as e:  # noqa: BLE001 - the dead address
        print(type(e).__name__)


@pytest.mark.asyncio
@pytest.mark.parametrize("streaming", [True, False])
async def test_no_file_holds_the_prompt(tmp_path, monkeypatch, streaming) -> None:
    def left(home) -> list:
        return [p for p in home.rglob("*") if p.is_file() and MARK in p.read_text(errors="ignore")]

    kept, home, work = tmp_path / "kept", tmp_path / "home", tmp_path / "k2val_x.1" / "work"
    for folder in (kept, home, work):
        folder.mkdir(parents=True)
    await session(kept, work, {}, streaming=streaming)
    assert left(kept), "the probe itself: without the flag a session file is written"
    await session(home, work, private.NO_SESSION_FILES, streaming=streaming)
    assert left(home) == []
    # and the folder is where `forget_session` looks
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(kept))
    assert private.forget_session(work) is True and left(kept) == []
