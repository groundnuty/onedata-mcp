from __future__ import annotations

import contextlib
import functools
import json
import logging
import os
import re
import ssl
import time
from collections.abc import Awaitable, Callable, Iterator
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, unquote, urlparse

import httpx

from onedata_mcp import telemetry, tool_call

if TYPE_CHECKING:
    from .config import OnedataConfig


def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return bool(parsed.scheme and parsed.netloc)
    except Exception:
        return False


logger = logging.getLogger(__name__)


# An Onedata error id or errno is a plain identifier (`posix`, `enoent`, `badValueFileId`).
# Anything else (a URL, a host name) in those fields is not one, and is never
# passed on: both go into trace attributes and into the invalid-space check.
_IDENTIFIER_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")


def _identifier_or_none(value: Any) -> str | None:
    if isinstance(value, str) and _IDENTIFIER_RE.fullmatch(value):
        return value
    return None


class OnedataError(RuntimeError):
    """Base class for Onedata-related errors."""

    date: str | None = None  # the Date header of the answer that failed: Onedata's time

    def __init__(
        self,
        message: str,
        response: dict[str, Any] | None = None,
        *,
        kind: str | None = None,
        service: str | None = None,
        sent: bool = True,
    ) -> None:
        super().__init__(message)
        self.response = response
        # False when the request never left this server: what it was to change is as it was.
        self.sent = sent
        # Set on a transport failure: the stable error kind (see
        # `transport_error_kind`) and the declared name of the service.
        self.kind = kind
        self.service = service

    @property
    def body(self) -> dict[str, Any]:
        if not isinstance(self.response, dict):
            return {}
        body = self.response.get("body")
        return body if isinstance(body, dict) else {}

    @property
    def errno(self) -> str | None:
        error = self.body.get("error")
        if not isinstance(error, dict):
            return None
        details = error.get("details")
        if not isinstance(details, dict):
            return None
        return _identifier_or_none(details.get("errno"))

    @property
    def error_id(self) -> str | None:
        error = self.body.get("error")
        if not isinstance(error, dict):
            return None
        return _identifier_or_none(error.get("id"))


class OnedataPathNotFoundError(OnedataError):
    """Raised when a path is not found in Onedata."""


class OnedataApiError(OnedataError):
    """Raised when an Onedata API request fails."""


class OnedataInvalidSpaceError(OnedataError):
    """Raised when a space does not exist or is not supported by provider."""


class OnedataSpaceNotSupportedError(OnedataApiError, OnedataInvalidSpaceError):
    """A provider's `spaceNotSupportedBy` answer, with a hint that the space may still exist.

    An API error like any other, and an invalid space for the callers that catch one (the
    readiness tools read it as a path that is not there), as the stable tools' resolver raised
    one before issue #33."""


def _format_body_for_log(body: Any) -> str:
    if isinstance(body, str):
        return body
    if isinstance(body, bytes):
        return f"<{len(body)} bytes>"
    try:
        return json.dumps(body, indent=2)
    except TypeError:
        return repr(body)


# ---------------------------------------------------------------------------
# Host-free errors
#
# FastMCP puts `str(exc)` into a tool's answer, and OpenTelemetry records an
# exception's text and stack trace (cause chain included) on the span it passes
# through. A transport exception's text names the node it could not reach
# (`HTTPSConnectionPool(host=<FQDN>, port=8443)`, a certificate's host name, a
# URL), so no raw transport text may travel in an exception raised to a tool.
# The answer carries a stable kind and the declared service name instead; the
# original text goes only to this server's own DEBUG log.
# ---------------------------------------------------------------------------


def _exception_chain(exc: BaseException) -> Iterator[BaseException]:
    """The exception and everything it was raised from or while handling."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        if current.__cause__ is not None:
            current = current.__cause__
        elif not current.__suppress_context__:
            current = current.__context__
        else:
            current = None


def transport_error_kind(exc: BaseException) -> str:
    """Classify an exception raised while calling a service, by type and never by text.

    One of `timeout`, `tls_error`, `http_<status>`, `connection_error`, or
    `request_error` for anything else. httpx wraps the `ssl` error of a failed
    handshake in a `ConnectError`, so the whole cause chain is read, with a
    timeout taking precedence over a TLS failure over a plain connection error.
    """
    chain = list(_exception_chain(exc))
    if any(isinstance(e, httpx.TimeoutException | TimeoutError) for e in chain):
        return "timeout"
    if any(isinstance(e, ssl.SSLError) for e in chain):
        return "tls_error"
    for e in chain:
        if isinstance(e, httpx.HTTPStatusError):
            return f"http_{e.response.status_code}"
    if any(isinstance(e, httpx.TransportError | OSError) for e in chain):
        return "connection_error"
    return "request_error"


def transport_failure(
    exc: BaseException,
    config: OnedataConfig,
    method: str,
    path: str,
    *,
    label: str = "Onedata API request failed",
) -> OnedataApiError:
    """The host-free error to raise (`from None`) in place of a transport exception.

    The message holds the request's method and relative path, the error kind and
    the declared service name: no URL, address, port or library text. The
    original exception's full text is logged at DEBUG, on this server's own
    log, which no tool answer or span carries.
    """
    kind = transport_error_kind(exc)
    logger.debug(
        "Onedata transport failure (%s, service %s): %s %s: %s",
        kind,
        config.service,
        method,
        path,
        exc,
        exc_info=exc,
    )
    message = f"{label}: {method} {shown_path(path, config)} - {kind} (service: {config.service})"
    if kind in ("timeout", "connection_error"):
        tool_call.note_unanswered(message)
    sent = not isinstance(exc, _NEVER_SENT)
    if not sent:
        tool_call.note_never_sent(method, path)
    return OnedataApiError(message, response=None, kind=kind, service=config.service, sent=sent)


# What httpx raises when a request times out, or its connection fails or breaks, before the whole
# answer is there. Its other errors (a bad URL, an answer it cannot decode) come back every time.
_NO_ANSWER = (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)
# What it raises when no connection to the service was made, so nothing of the request was sent. Not
# here: anything that leaves a doubt, as a proxy's error does. Such a write may have been made.
_NEVER_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


async def read_twice_if_unanswered(
    method: str, path: str, send: Callable[[], Awaitable[httpx.Response]]
) -> httpx.Response:
    """`send()`, and once more when a read got no answer (M-141): a time-out or a broken connection,
    never an answer the service gave, whatever it says. A request that may write is sent once more
    only when it never left (design/60). `send` opens its own connection each time."""
    tool_call.note_request(method, path)
    try:
        return await send()
    except _NO_ANSWER as exc:
        sent = not isinstance(exc, _NEVER_SENT)
        again = tool_call.may_repeat(method, path, sent=sent)
        if transport_error_kind(exc) == "tls_error" or not again:
            raise
        logger.info("No answer (%s): %s made once more", transport_error_kind(exc), method)
    return await send()


# What the structured JSON body of a non-2xx answer may not show. Onedata's own error
# ids and descriptions reach the agent unchanged, except for these rules, all of which are
# STRUCTURAL: each names a thing this server knows to be a host, never a guess from the shape
# of a word. All hold with or without a node list unless said otherwise:
#   1. a node's host name or address (with a port that follows it) is replaced by its
#      DECLARED name, so the text an agent sees is the same on every deployment of the same
#      layout. The nodes are the two hosts this server is configured with (see
#      `known_node_names`; declared as `onezone` and `oneprovider`) and, when the deploy
#      gives a node list (ONEDATA_MCP_NODE_NAMES, the fallback mode for a federation whose
#      real names must stay hidden), the list's nodes. A list entry for a host wins;
#   2. a URL is masked;
#   3. a `host=` or `port=` pair is masked, ONLY when a node list is given;
#   4. the value of a domain-bearing field of the error (`serviceDomain`, which every 25.0
#      error carries in its `ctx`, and `domain`, `host` and the like) names the service that
#      answered, which may be a peer provider that is not configured. The node-name mapping
#      (rule 1) is applied to it FIRST: a value that is, as a whole, one known node reads as
#      that node's declared name. Anything else, a known node mixed with other text included,
#      reads `a provider`.
# Rules 1 to 3 run in this order, so a URL or a pair naming a known node reads `<address>`.
#
# What is NOT masked: a host name that is written in the free text of an error's description,
# or in any field that is not domain-bearing, and is neither a configured host, a listed node
# nor part of a URL. An earlier version also masked "bare" host names, guessing from the last
# label of a dotted word. It was removed: it replaced real text (an attribute name such as
# `xattr.user.id`, a file name such as `notes.v1.md`) with `<address>`, and it still missed a
# peer whose name ends in a label it did not know. A deploy whose peers' names must stay hidden
# lists them in ONEDATA_MCP_NODE_NAMES. Transport errors and non-JSON bodies are this server's
# own fixed host-free texts and are the same in every mode.
_MASK = "<address>"
# A URL starts at a token start; the scan of a hostile `a.a.a. ...` body stays linear.
# Trailing sentence punctuation stays outside the URL.
_URL_RE = re.compile(r"(?<![\w.+-])[A-Za-z][A-Za-z0-9+.-]*://[^\s'\"<>)\]\\]*[^\s'\"<>)\]\\.,;:!?]")
# `host='x'`, `hostname=x`, `port=8443` (a connection pool's repr).
_KEYWORD_RE = re.compile(
    r"\b(?:host|hostname|port)\s*=\s*"
    r"(?:'[^']*'|\"[^\"]*\"|[^\s,;)\]}'\"]*[^\s,;)\]}'\".:!?])",
    re.IGNORECASE,
)
# The keys, in a serialized JSON error, whose string value is a domain (rule 4). The 25.0
# error format has one, `ctx.serviceDomain`; the others are the names Onedata's API uses for a
# host elsewhere, since an error's `details` is specific to each error type.
_DOMAIN_KEYS = ("serviceDomain", "domain", "domainName", "subdomain", "host", "hostname", "fqdn")
_DOMAIN_FIELD_RE = re.compile(
    r'("(?:' + "|".join(_DOMAIN_KEYS) + r')"\s*:\s*)("(?:[^"\\]|\\.)*")', re.IGNORECASE
)
_DOMAIN_VALUE = "a provider"


@functools.lru_cache(maxsize=8)
def _node_name_regex(hosts: tuple[str, ...]) -> re.Pattern[str]:
    """One pattern for the given hosts: the longest first, whole names only.

    A host may be followed by a port, which goes with it (`[v6]:8443` for an IPv6
    address). `node1` does not match inside `node10` or `node1.other.example`.
    """
    ordered = sorted(hosts, key=len, reverse=True)
    plain = "|".join(re.escape(h) for h in ordered if ":" not in h)
    bare6 = "|".join(re.escape(h) for h in ordered if ":" in h)
    every = "|".join(re.escape(h) for h in ordered)
    named = []
    if plain:
        named.append(rf"(?P<plain>{plain})(?::\d{{1,5}})?")
    named.append(rf"\[(?P<bracket>{every})\](?::\d{{1,5}})?")
    alternatives = [r"(?<![\w.-])(?:" + "|".join(named) + r")(?![\w-]|\.\w)"]
    if bare6:
        # A bare IPv6 address may follow a prose colon (`peer:2001:db8::1`); one that is
        # followed by `:<hex>` is read as a longer address and left alone.
        alternatives.append(rf"(?<![\w.-])(?P<bare6>{bare6})(?![\w-]|\.\w|:[0-9A-Fa-f])")
    return re.compile("|".join(alternatives), re.IGNORECASE)


def replace_node_names(text: str, node_names: tuple[tuple[str, str], ...]) -> str:
    """Replace each known node's name or address in `text` by its declared name."""
    if not node_names:
        return text
    declared = dict(node_names)
    pattern = _node_name_regex(tuple(declared))

    def _declared_name(match: re.Match[str]) -> str:
        return declared[match.group(match.lastgroup or "plain").lower()]

    return pattern.sub(_declared_name, text)


def declared_name_of_node(value: str, node_names: tuple[tuple[str, str], ...]) -> str | None:
    """The declared name of the node that `value` is, as a whole (a host name or address,
    with or without its port); None when it is anything else, a known node mixed with other
    text included."""
    if not node_names:
        return None
    declared = dict(node_names)
    match = _node_name_regex(tuple(declared)).fullmatch(value.strip())
    if match is None:
        return None
    return declared[match.group(match.lastgroup or "plain").lower()]


def _host_of(url: Any) -> str | None:
    """The lower-cased host name or address of a configured URL; None for anything unusable."""
    if not isinstance(url, str) or not url.strip():
        return None
    try:
        host = urlparse(url.strip()).hostname
    except ValueError:
        return None
    return host.lower() if host else None


def known_node_names(config: OnedataConfig) -> tuple[tuple[str, str], ...]:
    """The `(host, declared name)` pairs an error text may not show a host of.

    The hosts this server is configured with, whichever service the failed call was for
    (ONEDATA_ONEZONE_HOST as `onezone`, ONEDATA_ONEPROVIDER_HOST as `oneprovider`, and the
    call's own base URL as its `config.service`), and then the deploy's node list, whose entry
    for the same host wins. Never raises: an unset or malformed host is left out.
    """
    merged: dict[str, str] = {}
    for url, name in (
        (os.getenv("ONEDATA_ONEZONE_HOST"), "onezone"),
        (os.getenv("ONEDATA_ONEPROVIDER_HOST"), "oneprovider"),
        (config.base_url, config.service),
    ):
        host = _host_of(url)
        if host:
            merged[host] = name
    merged.update(dict(config.node_names))
    return tuple(sorted(merged.items()))


def _redact(text: str, names: tuple[tuple[str, str], ...], with_pairs: bool) -> str:
    text = replace_node_names(text, names)
    text = _URL_RE.sub(_MASK, text)
    if with_pairs:
        text = _KEYWORD_RE.sub(_MASK, text)
    return text


def redact_endpoints(text: str, config: OnedataConfig) -> str:
    """Apply the rules above to a service's error text; every other byte is kept.

    A configured host is replaced and a URL masked in every mode; the `host=`/`port=` pairs
    are masked only when the deploy gives a node list (`config.node_names`). A host name in
    the text that is none of these is not masked (see the note on what is not masked).
    """
    return _redact(text, known_node_names(config), bool(config.node_names))


_JSON_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')


def _domain_value(literal: str, names: tuple[tuple[str, str], ...]) -> str:
    """The JSON literal that replaces a domain-bearing field's string value: the declared name
    of the node the value is, as a whole, else `a provider`."""
    try:
        decoded = json.loads(literal)
    except ValueError:
        decoded = None
    declared = declared_name_of_node(decoded, names) if isinstance(decoded, str) else None
    return json.dumps(declared if declared is not None else _DOMAIN_VALUE)


def redact_json_text(text: str, config: OnedataConfig) -> str:
    """`redact_endpoints` applied to each string of serialized JSON, as decoded.

    On the serialized text an escape such as `\\n` or `\\"` would sit against a name
    and break its boundary (`\\nnode17`, `host=\\"x\\"`). A string no rule touches is
    kept byte for byte. The value of a domain-bearing field (`serviceDomain`, `domain`, ...) is
    replaced first: by the declared name of the node it is, as a whole, when it is a known node
    (rule 4), else by `a provider`, whatever it holds.
    """
    names = known_node_names(config)
    with_pairs = bool(config.node_names)
    text = _DOMAIN_FIELD_RE.sub(lambda m: m.group(1) + _domain_value(m.group(2), names), text)

    def _one(match: re.Match[str]) -> str:
        literal = match.group(0)
        try:
            decoded = json.loads(literal)
        except ValueError:  # not JSON (the repr fallback): redact the literal as it is
            return _redact(literal, names, with_pairs)
        redacted = _redact(decoded, names, with_pairs)
        return literal if redacted == decoded else json.dumps(redacted)

    return _JSON_STRING_RE.sub(_one, text)


# A tool's error text is read by a model, so it is bounded: Onedata's own message is cut
# at the limit, after the redaction (a cut before it could leave half a host name that no
# rule matches), and a path segment (typically an id) is echoed at no more than a
# limited length.
MAX_ERROR_CHARS = 2000
_PATH_SEGMENT_MAX = 128


def bound_message(text: str, limit: int = MAX_ERROR_CHARS) -> str:
    """`text` cut to `limit` characters, `...` marking the cut. Redact before calling this."""
    return text if len(text) <= limit else text[: limit - 3] + "..."


def shorten_path(path: str) -> str:
    """The request path with each overlong segment (an id) cut short, `...` marking the cut."""
    return "/".join(
        seg if len(seg) <= _PATH_SEGMENT_MAX else seg[:_PATH_SEGMENT_MAX] + "..."
        for seg in path.split("/")
    )


def shown_path(path: str, config: OnedataConfig) -> str:
    """The request path as an error shows it: a configured host or listed node in it (a caller
    may pass one where an id or a path belongs) replaced by the endpoint rules first, then each
    overlong segment cut short."""
    return shorten_path("/".join(_redacted_segment(seg, config) for seg in path.split("/")))


def _redacted_segment(segment: str, config: OnedataConfig) -> str:
    """One path segment with the endpoint rules applied to it as decoded (a path argument is
    sent percent-encoded, so `%2Fnode17` would hide the name's boundary); a segment no rule
    touches is kept byte for byte."""
    decoded = unquote(segment)
    redacted = redact_endpoints(decoded, config)
    return segment if redacted == decoded else quote(redacted, safe="<>")


# ---------------------------------------------------------------------------
# An id (or another caller-supplied name) as one segment of a request path
#
# A tool's id argument goes into the path of a REST request (`/data/<id>/...`,
# `/transfers/<id>`). Unencoded, a `?` or `#` in it cuts the request path short, so the call
# acts on the object named by the part before it (for `delete_file`, the wrong object is
# deleted); a `/` adds segments; and the HTTP client resolves a `.` or `..` segment (`/data/..`
# is the API root). Every such value goes through `id_segment`.
# ---------------------------------------------------------------------------

_ID_SHOWN_MAX = 80


def _shown_value(value: str) -> str:
    """The value as echoed in an error: quoted, and cut short if it is long."""
    if len(value) <= _ID_SHOWN_MAX:
        return repr(value)
    return repr(value[:_ID_SHOWN_MAX]) + "..."


def id_segment(value: str, what: str = "id", *, hint: str = "") -> str:
    """`value` as ONE percent-encoded segment of a request path.

    Refused with a ValueError, before any request: a blank value, `.` or `..` (judged on the
    stripped value), and anything holding a `/` (an id has none: it is a path, and a path must
    start with '/'). Everything else is encoded with `quote(value, safe="")` and sent as
    given, not stripped, so the URL of an ordinary id is the id itself. `what` names the value
    in the error (`file id`, `transfer id`); `hint` is appended to it, to say what to give.
    """
    tail = f" {hint}" if hint else ""
    if not value.strip():
        raise ValueError(f"{what} is empty.{tail}")
    if value.strip() in {".", ".."}:
        raise ValueError(f"{what} {_shown_value(value)} cannot name an object.{tail}")
    if "/" in value:
        raise ValueError(
            f"{what} {_shown_value(value)} contains '/': an id has none, and a path must "
            f"start with '/'.{tail}"
        )
    return quote(value, safe="")


# A 38-character Onedata id (32 hex, "ch", 4 hex) cut at or after its 32nd character (M-108).
# A 32-character id can be real, so none is refused for its shape.
_CUT_KEY = re.compile(r"[0-9A-Fa-f]{32}(?:c(?:h[0-9A-Fa-f]{0,3})?)?")


def cut_key_fact(value: str) -> str | None:
    """What a value shaped like an id cut short lacks, as a fact about the value only, for after
    Onedata found nothing under it; None for any other value (M-108)."""
    if not _CUT_KEY.fullmatch(value):
        return None
    return (
        f"This value is {len(value)} characters and does not end with 'ch' and four hex "
        "characters, as Onedata's 38-character ids do."
    )


def path_segments(value: str, what: str = "path", *, hint: str = "") -> str:
    """A relative path as the last segments of a request path: each segment percent-encoded,
    the `/` between them kept.

    A `.` or `..` component is refused with a ValueError, before any request: the HTTP client
    resolves it (`a/../b` is sent as `b`, `../..` climbs out of the path's parent), so the call
    would act on another object. Empty components are sent as given.
    """
    if any(part in {".", ".."} for part in value.split("/")):
        tail = f" {hint}" if hint else ""
        raise ValueError(f"{what} {_shown_value(value)} has a '.' or '..' component.{tail}")
    return quote(value, safe="/")


def http_failure_message(
    config: OnedataConfig,
    method: str,
    path: str,
    status: int,
    body: Any,
    *,
    label: str = "Onedata API request failed",
) -> str:
    """The message for a non-2xx answer: the status, and the body when it is safe to show.

    A structured (JSON) body is Onedata's own error and reaches the agent with the rules above
    applied to it by `redact_json_text` (a domain-bearing field's value included). Anything
    else (an HTML page from a gateway, plain text, bytes) is replaced by `http_<status>` and
    the service name, because such a page may name the upstream node. The path's overlong
    segments are cut short and the whole message is bounded (`MAX_ERROR_CHARS`).
    """
    if isinstance(body, dict | list):
        detail = redact_json_text(_format_body_for_log(body), config)
    else:
        detail = f"http_{status} (service: {config.service})"
    return bound_message(
        f"{label}: {method} {shown_path(path, config)} (status={status}) - {detail}"
    )


def decode_response_body(response: httpx.Response) -> Any:
    """The response's JSON body for a JSON answer, else its text, else its bytes."""
    try:
        content_type = response.headers.get("Content-Type", "")
        if content_type.startswith("application/json"):
            return response.json()
        return response.text
    except ValueError:
        return response.content


async def _send(
    config: OnedataConfig,
    method: str,
    path: str,
    headers: dict[str, str],
    params: dict[str, Any] | None,
    json_body: dict[str, Any] | None,
    body: bytes | None,
    timeout: float | httpx.Timeout,
) -> httpx.Response:
    async with httpx.AsyncClient(
        base_url=config.base_url, headers=headers, verify=config.verify_ssl, timeout=timeout
    ) as client:
        if json_body is not None:
            return await client.request(method, path, params=params, json=json_body)
        return await client.request(method, path, params=params, content=body)


def _mark_span_error(span: Any, description: str) -> None:
    """Set a REST span's status to ERROR with a host-free description."""
    if span is not None:
        span.set_status(telemetry.Status(telemetry.StatusCode.ERROR, description))


async def request(
    config: OnedataConfig,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    body: bytes | None = None,
    additional_headers: dict[str, str] | None = None,
    timeout: float | httpx.Timeout = 5.0,  # httpx's own default
    dated: bool = False,
) -> Any:
    """One call of Onedata's REST API: `{"status_code", "body"}`, with `dated` also `"date"`,
    Onedata's time from the answer (some tools answer with this dict as it is)."""
    method = method.upper()
    headers = dict(config.auth_headers)

    headers.update(additional_headers or {})

    # Outbound child span + W3C traceparent injection, so a harness-initiated
    # trace continues into the Onedata REST call. No-op when telemetry is off.
    if telemetry.telemetry_enabled():
        span_cm = telemetry.get_tracer().start_as_current_span(
            f"onedata.rest {method}",
            kind=telemetry.SpanKind.CLIENT,
        )
    else:
        span_cm = contextlib.nullcontext()

    # Both errors are built inside the span's lifetime and raised after the
    # block. Keeping construction inside the `with` lets us set the REST span's
    # ERROR status + onedata.* attrs before the span ends (#10), and keeps the
    # raw transport exception from escaping through the span, which would
    # record its text (the node's host and port) and stack trace on the trace.
    onedata_error: OnedataApiError | None = None
    transport_error: OnedataApiError | None = None
    response: httpx.Response | None = None
    t0 = time.perf_counter()
    try:
        with span_cm as span:
            if span is not None:
                span.set_attribute("http.request.method", method)
                span.set_attribute("url.path", path)
                telemetry.inject_traceparent(headers)
            try:
                response = await read_twice_if_unanswered(
                    method,
                    path,
                    lambda: _send(config, method, path, headers, params, json_body, body, timeout),
                )
            except Exception as exc:
                transport_error = transport_failure(exc, config, method, path)
                if span is not None:
                    span.set_attribute("error.type", transport_error.kind or "request_error")
                _mark_span_error(span, transport_error.kind or "request_error")

            if response is not None:
                response_body = decode_response_body(response)

                if span is not None:
                    span.set_attribute("http.response.status_code", response.status_code)

                # A non-2xx Onedata response is a REST-level failure: mark the span
                # ERROR here (not only on network exceptions), so Tempo queries
                # filtering onedata.rest spans by status.code==ERROR don't undercount.
                # Anything outside 2xx counts, a redirect (which httpx does not follow
                # and does not call an error) included: a redirect's page is never a
                # tool's result.
                if not 200 <= response.status_code < 300:
                    onedata_error = OnedataApiError(
                        http_failure_message(
                            config, method, path, response.status_code, response_body
                        ),
                        response={"status_code": response.status_code, "body": response_body},
                    )
                    onedata_error.date = response.headers.get("date")
                    if span is not None:
                        if onedata_error.error_id:
                            span.set_attribute(
                                "onedata.error_id", redact_endpoints(onedata_error.error_id, config)
                            )
                        if onedata_error.errno:
                            span.set_attribute(
                                "onedata.errno", redact_endpoints(onedata_error.errno, config)
                            )
                    _mark_span_error(span, f"HTTP {response.status_code}")
    except Exception as e:
        # Anything else that went wrong around the call: still host-free.
        telemetry.record_rest_request(method, "exception", (time.perf_counter() - t0) * 1000.0)
        raise transport_failure(e, config, method, path) from None

    if transport_error is not None:
        telemetry.record_rest_request(method, "exception", (time.perf_counter() - t0) * 1000.0)
        raise transport_error from None

    # Record REST duration for both success and non-2xx (status class from the
    # response); the network-exception path is recorded above.
    if response is not None:
        telemetry.record_rest_request(
            method,
            f"{response.status_code // 100}xx",
            (time.perf_counter() - t0) * 1000.0,
        )
    if onedata_error is not None:
        raise onedata_error

    logger.debug(
        "Onedata API request successful: %s %s\nStatus: %s\nHeaders: %s\nBody: %s",
        method,
        path,
        response.status_code,
        dict(response.headers),
        _format_body_for_log(response_body),
    )

    answer = {"status_code": response.status_code, "body": response_body}
    return {**answer, "date": response.headers.get("date")} if dated else answer
