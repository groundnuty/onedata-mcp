"""A recording proxy around the in-process MCP app.

`ToolCall` (the PPAM runtime type) has no timestamps and its result is truncated, and a trial
cut by the wall cap loses the adapter's own trace. The proxy sits between an adapter and the
FastMCP app: it enforces the allow-list, bounds each call (the agent study's harness bounds one tool
call at 300 s), and records every call with its start and end time and its full result.
The records are what the oracles and the report read; the adapters are unchanged.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any

from fastmcp.exceptions import ToolError

from benchmark.llm_adapters.openai_compat import _result_to_text
from onedata_mcp.api.readiness import CALL_RECORD, RECORDED_TOOLS, new_call_record
from onedata_mcp.session_memory import SESSION_MEMORY, SessionMemory
from onedata_mcp.small_model_gates import HOST_GATES
from onedata_mcp.tool_maturity import OFFERED_TOOLS

# The error of a call cancelled while it ran: "not confirmed" makes it a write that may have
# taken effect (`scoring.unconfirmed`).
CANCELLED = "cancelled while it ran: its outcome is not confirmed"


@dataclass
class CallRecord:
    index: int
    tool: str
    arguments: dict
    started_at: float
    ended_at: float = 0.0
    ok: bool = False
    result_text: str | None = None
    error: str | None = None
    source: str = "mcp"  # "mcp" or "builtin" (CLI legs report both)
    # What the readiness tools recorded of their own call (`readiness.CALL_RECORD`: the files
    # resolved, the holds requested and the rules made), model-invisible: for a readiness tool
    # always a record, empty when the call resolved and wrote nothing (an error, a timeout, a
    # cancellation). None for any other tool, and for a readiness call in an artefact made
    # before the record existed: the scorer does not infer it (UNVERIFIED).
    audit: dict | None = None

    def to_json(self) -> dict:
        return asdict(self)


class RecordingApp:
    def __init__(
        self,
        app: Any,
        *,
        allowed: frozenset[str],
        call_cap_s: float = 300.0,
        clock=time.time,
        gates: Iterable[str] = (),
    ) -> None:
        self._app = app
        self.allowed = allowed
        self.call_cap_s = call_cap_s
        self._clock = clock
        self.calls: list[CallRecord] = []
        self._offered: frozenset[str] | None = None
        # The trial's client session: the in-process app has none, and is one for all trials of a
        # run. The runner makes one RecordingApp per trial, so what the server remembers of a
        # session (`session_memory.py`: the waiting added up, the files written) is this trial's
        # alone. A server in its own process serves one trial, on that trial's own session.
        self._session = SessionMemory()
        # The small-model gates of the trial's model (design/49): the models of a run share this
        # process and its environment, so each trial's calls are given their own. A server in its
        # own process was started with them (`mcp_http`, `server_under_test`).
        self._gates = frozenset(gates)

    async def list_tools(self) -> list[Any]:
        """The scenario's tools only: a model never sees a tool it may not call. The first
        listing (the runner's, before the model is called) is the offered set (`offered`)."""
        tools = [t for t in await self._app.list_tools() if t.name in self.allowed]
        if self._offered is None:
            self._offered = frozenset(t.name for t in tools)
        return tools

    async def offered(self) -> frozenset[str]:
        """The tools the model is offered: those the app registers AND the scenario allows (a
        name on the allow-list that the app does not register is not offered). Known from the
        first listing, so that a call does not list the tools again: a listing inside the
        model's first call put a harness step, and its failure, into that call's record
        (design/10, "A lost MCP session")."""
        if self._offered is None:
            await self.list_tools()
        return self._offered or frozenset()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        record = CallRecord(
            index=len(self.calls), tool=name, arguments=dict(arguments), started_at=self._clock()
        )
        # the record exists before the first await: a call cancelled while it waits still has
        # one (empty), and an end time (`finally` below). A remote app's tools run in another
        # process, which this one's audit record cannot see: none is made here (None, read as
        # UNVERIFIED), and the server's own is attached afterwards where it pairs up
        # (`server_under_test.attach_server_audits`).
        audited = name in RECORDED_TOOLS and not getattr(self._app, "remote", False)
        audit: dict = new_call_record() if audited else {}
        record.audit = audit if audited else None
        self.calls.append(record)
        recording = CALL_RECORD.set(audit)
        session = SESSION_MEMORY.set(self._session)
        gates = HOST_GATES.set(self._gates)
        offered = None
        try:
            # The tools see what the model was offered, not every tool the app registers nor
            # every name allowed: a tool's text names another tool only when it is offered
            # (`tool_maturity.OFFERED_TOOLS`).
            offered = OFFERED_TOOLS.set(await self.offered())
            if name not in self.allowed:
                raise ToolError(f"tool {name!r} is not offered in this scenario")
            try:
                result = await asyncio.wait_for(
                    self._app.call_tool(name, arguments), timeout=self.call_cap_s
                )
            except TimeoutError:
                raise ToolError(f"tool call exceeded {self.call_cap_s:.0f}s") from None
            record.ok = True
            record.result_text = _result_to_text(result)
            return result
        except asyncio.CancelledError:
            # cancelled while it ran (the trial's wall cap, a client gone): what it did is kept
            # in its record, and its outcome is not known
            record.error = CANCELLED
            raise
        except Exception as e:
            record.error = str(e)
            record.result_text = record.result_text or None
            raise
        finally:
            CALL_RECORD.reset(recording)
            SESSION_MEMORY.reset(session)
            HOST_GATES.reset(gates)
            if offered is not None:
                OFFERED_TOOLS.reset(offered)
            record.audit = audit if audited else (audit or None)
            record.ended_at = self._clock()
