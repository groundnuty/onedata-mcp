"""A probe of one configured model's tool calling (design/20, "The HPC four: plan, not run").

Run when the model's operator says it is served, before any shakedown or run. It drives the
harness's own adapter (the panel's factory, from the panel config: the config's model id,
sampling, max_tokens and key file) through a short conversation against a STUB tool server, so
no federation is touched and no Onedata call is made:

- `weather`: one stub tool, `get_current_temperature(city)`, and "What is the temperature in
  Krakow right now?" (the question the earlier probes asked). The model must answer with a
  structured tool call, take the result, and answer.
- `array`: the REAL `check_readiness` tool, as this checkout's server lists it (its name,
  description and input schema), whose required `extent` is an array of objects holding arrays.
  Only the answer to the call is the stub's. This is the probe that shows whether a call with
  array arguments comes through the serving stack (a tool parser can drop such a call and
  return no `tool_calls` and no text).

At most three requests per probe (the conversation is capped at three rounds), and the SDK's and
the adapter's retries are off, so a model that is not served fails at once. The result is one JSON
document on stdout: per round the finish reason, the calls, the content and reasoning lengths and
the token counts; no key, no token. Exit code 0 when every probe run is ok, 1 when one is not, 2
for a bad invocation.

    python -m benchmark.k2val.probe --config <panel config> --model <config> [--probe array]
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import sys
from collections.abc import Iterator
from dataclasses import replace
from types import SimpleNamespace
from typing import Any
from unittest import mock

PROBES = ("weather", "array")
MAX_ROUNDS = 3

SYSTEM_PROMPT = "You are a helpful assistant. Use the tools you are given when they help."
WEATHER_PROMPT = "What is the temperature in Krakow right now?"
ARRAY_PROMPT = (
    "Are the files data_20180801.nc and data_20180802.nc in the dataset my-dataset ready to use? "
    "Check before you answer."
)
WEATHER_TOOL = "get_current_temperature"
ARRAY_TOOL = "check_readiness"

# listing a tool needs no federation: the tools read their settings when they are called
_LISTING_ENV = {
    "ONEDATA_MCP_DOTENV": "0",
    "ONEDATA_ONEPROVIDER_HOST": "https://127.0.0.1:1",
    "ONEDATA_ONEPROVIDER_TOKEN": "listing-only",
    "ONEDATA_ONEZONE_HOST": "https://127.0.0.1:1",
    "ONEDATA_ONEZONE_TOKEN": "listing-only",
    "ONEDATA_ALLOW_INSECURE_TLS": "false",
}


class ProbeApp:
    """The two methods an adapter uses on an MCP app, over a fixed tool list and one canned
    result. It records the calls it receives."""

    def __init__(self, tools: list[Any], result: dict[str, Any]) -> None:
        self.tools = tools
        self.result = result
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> list[Any]:
        return self.tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        self.calls.append((name, arguments))
        return SimpleNamespace(structured_content=self.result, content=[])


def weather_app() -> ProbeApp:
    tool = SimpleNamespace(
        name=WEATHER_TOOL,
        description="Get the current temperature in a city, in degrees Celsius.",
        parameters={
            "type": "object",
            "properties": {"city": {"type": "string", "description": "The city's name"}},
            "required": ["city"],
        },
    )
    return ProbeApp([tool], {"city": "Krakow", "temperature_c": 7.0})


@contextlib.contextmanager
def _listing_environment() -> Iterator[None]:
    with mock.patch.dict(os.environ, _LISTING_ENV):
        for name in ("ONEDATA_MCP_TOOLS", "ONEDATA_MCP_MATURITY", "ONEDATA_MCP_NODE_NAMES"):
            os.environ.pop(name, None)
        yield


async def array_app() -> ProbeApp:
    """`check_readiness` as this checkout's server lists it; the answer to a call is canned."""
    from benchmark.k2val.app import build_app

    with _listing_environment():
        listing = await build_app().list_tools()
    tool = next(t for t in listing if t.name == ARRAY_TOOL)
    return ProbeApp([tool], {"ready": True, "detail": "probe: every file is complete"})


def _array_arguments_ok(arguments: dict[str, Any]) -> bool:
    """`extent` came through as an array of at least one object that names a dataset."""
    extent = arguments.get("extent")
    return (
        isinstance(extent, list)
        and bool(extent)
        and all(isinstance(item, dict) and isinstance(item.get("dataset"), str) for item in extent)
    )


def summarise(kind: str, dispatch: Any, app: ProbeApp, fingerprints: list[str]) -> dict[str, Any]:
    """What the probe saw, from the dispatch's own record of its rounds."""
    rounds = [
        {
            key: r.get(key)
            for key in (
                "round_index",
                "finish_reason",
                "tool_calls_emitted",
                "content_text_length",
                "reasoning_text_length",
                "prompt_tokens",
                "completion_tokens",
                "reasoning_tokens",
            )
        }
        for r in (dispatch.raw_trace or {}).get("rounds", [])
    ]
    tool = WEATHER_TOOL if kind == "weather" else ARRAY_TOOL
    called = [(name, args) for name, args in app.calls if name == tool]
    # a round that ended with no text and no call, nothing cutting it: the silent miss
    empty_replies = [
        r["round_index"]
        for r in rounds
        if r["finish_reason"] == "stop"
        and not r["tool_calls_emitted"]
        and not r["content_text_length"]
    ]
    structured_call = bool(called)
    arguments_ok = (
        _array_arguments_ok(called[0][1])
        if kind == "array" and called
        else (structured_call if kind == "weather" else False)
    )
    answered = bool(dispatch.final_answer.strip())
    return {
        "probe": kind,
        "ok": structured_call and arguments_ok and answered and dispatch.error is None,
        "structured_call": structured_call,
        "arguments_ok": arguments_ok,
        "answered": answered,
        "empty_reply_rounds": empty_replies,
        "calls": [{"tool": name, "arguments": args} for name, args in app.calls],
        "finish_reason": dispatch.finish_reason,
        "error": dispatch.error,
        "rounds": rounds,
        "final_answer_chars": len(dispatch.final_answer),
        "serving_fingerprint": ",".join(dict.fromkeys(fingerprints)) or None,
    }


async def run_probe(adapter: Any, kind: str) -> dict[str, Any]:
    """One probe through `adapter` (the panel's OpenAICompatAdapter): at most MAX_ROUNDS
    requests, no retry, against the stub (`weather`) or the real `check_readiness` listing."""
    from benchmark.llm_adapters import openai_compat

    app = weather_app() if kind == "weather" else await array_app()
    prompt = WEATHER_PROMPT if kind == "weather" else ARRAY_PROMPT
    adapter.config = replace(adapter.config, max_tool_rounds=MAX_ROUNDS)
    adapter._client = adapter._client.with_options(max_retries=0)
    with mock.patch.object(openai_compat, "RETRY_MAX_ATTEMPTS", 1):
        dispatch = await adapter.dispatch(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=prompt,
            mcp_app=app,
            allowed_tools=frozenset(tool.name for tool in app.tools),
        )
    return summarise(kind, dispatch, app, list(getattr(adapter, "fingerprints", [])))


async def probe_model(config_path: str, name: str, kinds: tuple[str, ...]) -> list[dict[str, Any]]:
    from benchmark.k2val.config import load_config
    from benchmark.k2val.legs import make_api_adapter_factory

    cfg = load_config(config_path)
    if name not in cfg.models:
        raise SystemExit(f"no config {name!r} in {config_path}; it has {sorted(cfg.models)}")
    conf = cfg.models[name]
    if conf.backend != "openai_compat":
        raise SystemExit(f"{name} is a {conf.backend} config: the probe is for openai_compat ones")
    results = []
    for kind in kinds:  # a fresh adapter each, so one probe's fingerprints are its own
        adapter = make_api_adapter_factory(cfg, None)(conf, lambda cost: None)
        results.append(await run_probe(adapter, kind))
    return results


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m benchmark.k2val.probe", description=__doc__)
    p.add_argument("--config", required=True, help="the panel's config (k2val.valfed.toml)")
    p.add_argument("--model", required=True, help="the config to probe, e.g. granite")
    p.add_argument("--probe", choices=(*PROBES, "both"), default="both")
    args = p.parse_args(argv)
    kinds = PROBES if args.probe == "both" else (args.probe,)
    from benchmark.k2val.config import ConfigError
    from benchmark.k2val.secrets import say

    try:
        results = asyncio.run(probe_model(args.config, args.model, kinds))
    except SystemExit as e:
        say(e, file=sys.stderr)
        return 2
    except (ConfigError, OSError) as e:  # a missing config or key file: the message has no secret
        say(f"{type(e).__name__}: {e}", file=sys.stderr)
        return 2
    say(json.dumps({"model": args.model, "probes": results}, indent=2))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
