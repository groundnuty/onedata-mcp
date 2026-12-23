"""Reads over Oneprovider's Graph Sync channel (`/graph_sync/gui`), one connection a call.

The channel Oneprovider's own GUI uses, for what no REST route of 25.0 gives a user (design/37).
It is not part of the documented API, and was tried on 25.0 only. The server's token travels in
the first message after the upgrade, so two things differ from `websockets`' defaults: its logger
says nothing, and no redirect is followed. Proxies and TLS verification are those of the server's
httpx calls.
"""

from __future__ import annotations

import contextlib
import json
import logging
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
from websockets.asyncio.client import ClientConnection, connect

from onedata_mcp.config import OnedataConfig

GRAPH_SYNC_PATH = "/graph_sync/gui"
# The closing handshake after a good answer; a failed or cut read closes at once.
_CLOSE_TIMEOUT_S = 1.0

# `websockets` logs every frame at DEBUG, the handshake and its token included: this logger drops
# every record, whatever level any logging configuration gives it.
_ws_logger = logging.getLogger("onedata_mcp.graph_sync.websockets")
_ws_logger.addFilter(lambda record: False)


class GraphSyncError(RuntimeError):
    """The read gave no resource. Its text is this module's own words or an exception's type:
    never what the peer sent, which may quote the token."""


class _Connect(connect):
    """`websockets`' `connect` that follows no redirect, as the server's httpx calls follow none:
    the token would otherwise be sent to whatever endpoint the answer named."""

    def process_redirect(self, exc: Exception) -> Exception | str:
        return exc


def _proxy_for(url: str) -> str | None:
    """The proxy the server's httpx calls use for `url`, by httpx's own reading of the
    environment. (`websockets`' own skips ALL_PROXY and takes HTTPS_PROXY for plain http.)"""
    # private to httpx: should it move, the read fails, and no connection bypasses a proxy
    from httpx._utils import URLPattern, get_environment_proxies

    target = httpx.URL(url)
    mounts = {URLPattern(key): proxy for key, proxy in get_environment_proxies().items()}
    return next((mounts[p] for p in sorted(mounts) if p.matches(target)), None)


async def _send(ws: ClientConnection, ref: str, subtype: str, payload: dict[str, Any]) -> None:
    message = {"id": ref, "type": "request", "subtype": subtype, "payload": payload}
    await ws.send(json.dumps(message))


async def get_resource(config: OnedataConfig, gri: str) -> Any:
    """The `resource` of one Graph Sync `get`: `read_resources` for one, which fails when the
    answer gives none."""
    found: dict[str, Any] = {}
    await read_resources(config, [gri], found)
    if gri not in found:
        raise GraphSyncError("graph refused")
    return found[gri]


async def read_resources(config: OnedataConfig, gris: Sequence[str], found: dict[str, Any]) -> None:
    """Put into `found`, by GRI, the `resource` of a Graph Sync `get` of each of `gris` at this
    Oneprovider, over one connection. The requests are sent together and each answer is matched
    to its own by `id`, in whatever order they come. A `get` that is refused, or answered
    without a resource, is only missing from `found`. `found` fills as the answers come, so a
    caller that cuts the read off keeps those already given.

    Raises `GraphSyncError`, and nothing else, when the connection or the handshake fails, or the
    connection breaks before every answer came. It sets no time limit of its own: the caller
    bounds the whole read.
    """
    try:
        await _read(config, gris, found)
    except GraphSyncError:
        raise
    except Exception as error:  # the type only: the text of the others may quote the peer
        raise GraphSyncError(type(error).__name__) from None


async def _read(config: OnedataConfig, gris: Sequence[str], found: dict[str, Any]) -> None:
    token = config.auth_headers.get("X-Auth-Token")
    if not token:
        raise GraphSyncError("no token")
    origin = config.base_url.removesuffix("/api/v3/oneprovider")
    parts = urlsplit(origin)
    scheme = {"https": "wss", "http": "ws"}[parts.scheme]
    url = urlunsplit((scheme, parts.netloc, parts.path.rstrip("/") + GRAPH_SYNC_PATH, "", ""))
    tls = httpx.create_ssl_context(verify=config.verify_ssl) if scheme == "wss" else None
    async with _Connect(
        url,
        ssl=tls,
        proxy=_proxy_for(origin),
        logger=_ws_logger,
        close_timeout=_CLOSE_TIMEOUT_S,
    ) as ws:
        try:
            auth = {"supportedVersions": [3, 4], "auth": {"token": token}}
            await _send(ws, "handshake", "handshake", auth)
            if json.loads(await ws.recv())["payload"]["success"] is not True:
                raise GraphSyncError("handshake refused")
            asked = {str(number): gri for number, gri in enumerate(gris)}
            for ref, gri in asked.items():
                await _send(ws, ref, "graph", {"gri": gri, "operation": "get"})
            while asked:
                answer = json.loads(await ws.recv())
                gri = asked.pop(answer.get("id"), None)  # None: a push, or an id never sent
                if gri is None:
                    continue
                with contextlib.suppress(KeyError, TypeError):  # this one gives no resource
                    if answer["payload"]["success"] is True:
                        found[gri] = answer["payload"]["data"]["resource"]
        except BaseException:
            # no closing handshake: a peer that stopped answering must not hold the call
            ws.transport.abort()
            raise
