"""One read over Oneprovider's Graph Sync channel (`/graph_sync/gui`).

The channel Oneprovider's own GUI uses, for what no REST route of 25.0 gives a user (design/37).
It is not part of the documented API, and was tried on 25.0 only. The server's token travels in
the first message after the upgrade, so two things differ from `websockets`' defaults: its logger
says nothing, and no redirect is followed. Proxies and TLS verification are those of the server's
httpx calls.
"""

from __future__ import annotations

import json
import logging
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


async def _ask(ws: ClientConnection, subtype: str, payload: dict[str, Any]) -> Any:
    """Send one request and return the `data` of the answer that follows it."""
    message = {"id": subtype, "type": "request", "subtype": subtype, "payload": payload}
    await ws.send(json.dumps(message))
    answer = json.loads(await ws.recv())["payload"]
    if answer["success"] is not True:
        raise GraphSyncError(f"{subtype} refused")
    return answer["data"]


async def get_resource(config: OnedataConfig, gri: str) -> Any:
    """The `resource` of one Graph Sync `get` at this Oneprovider, over one connection.

    Raises `GraphSyncError`, and nothing else, on any failure. It sets no time limit of its own:
    the caller bounds the whole read.
    """
    try:
        return await _read(config, gri)
    except GraphSyncError:
        raise
    except Exception as error:  # the type only: the text of the others may quote the peer
        raise GraphSyncError(type(error).__name__) from None


async def _read(config: OnedataConfig, gri: str) -> Any:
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
            await _ask(ws, "handshake", {"supportedVersions": [3, 4], "auth": {"token": token}})
            data = await _ask(ws, "graph", {"gri": gri, "operation": "get"})
        except BaseException:
            # no closing handshake: a peer that stopped answering must not hold the call
            ws.transport.abort()
            raise
    return data["resource"]
