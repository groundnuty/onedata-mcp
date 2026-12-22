"""
QoS API client for Oneprovider.

Endpoints (Onedata 25.0, oneprovider-swagger):
- GET  /data/{file_id}/qos/summary           -> get_file_qos_summary
- POST /qos_requirements                     -> add_qos_requirement
- GET  /qos_requirements/{qos_id}            -> get_qos_requirement
- DELETE /qos_requirements/{qos_id}          -> remove_qos_requirement

Note: add_qos_requirement is the only QoS write op on the public REST surface.
The fileId is in the body, not the URL (per swagger paths/qos_requirements.yaml).
"""

from __future__ import annotations

import asyncio
import logging
import math
import os
import re
import time
from typing import Any

from onedata_mcp.api.files import (
    _file_id_for,
    _file_id_parts,
    _file_id_segment,
    _status,
    _with_hint,
)
from onedata_mcp.api.qos_expression import grammar_refusal, stored_form
from onedata_mcp.api.transfers import _providers_of_space, _providers_sentence
from onedata_mcp.config import OnedataConfig, get_oneprovider_config
from onedata_mcp.utils import (
    OnedataApiError,
    bound_message,
    cut_key_fact,
    http_failure_message,
    id_segment,
    redact_endpoints,
    request,
)

logger = logging.getLogger(__name__)


async def get_file_qos_summary(file_id_or_path: str, *, copied_id: bool = False) -> dict[str, Any]:
    """Return the effective QoS summary for a file or directory.

    QoS summary merges QoS requirements defined directly with those inherited
    from ancestors. Status is one of: 'pending', 'fulfilled', 'impossible'.

    Response shape (from QosSummary swagger definition):
        {
          "requirements": {"<qos_id>": "<status>", ...},
          "status": "pending|fulfilled|impossible"
        }
    """
    config = get_oneprovider_config()
    file_id = await _file_id_for(file_id_or_path, "read the QoS summary of", copied_id=copied_id)
    try:
        response = await request(config, "GET", f"/data/{_file_id_segment(file_id)}/qos/summary")
    except OnedataApiError as error:
        root = _special_root(file_id)
        if root is not None and _status(error) == 400 and error.error_id == "notSupported":
            raise _with_hint(
                f"This id is {root}, which has no QoS summary. A QoS summary is read for a file "
                "or a directory in the space, given by its path /<space_name>/<path> or its id.",
                error,
            ) from error
        raise
    return response["body"]


# The ids of a space's trash directory and archives root, as 25.0 writes them (recorded from its
# answers, `test_file_ids.py`): `guid#trash_<space id>#<space id>` and
# `guid#archives_root_<space id>#<space id>`. A space's details give them (`trashDirId`,
# `archivesDirId`), and Inkling passed them to get_file_qos_summary, which 25.0 answers with a
# raw `400 notSupported` (M-82). That answer, for such an id, gets a plain hint; nothing is
# refused before the request.
_SPECIAL_ROOTS = (
    ("trash_", "the space's trash directory (its trashDirId)"),
    ("archives_root_", "the space's archives root (its archivesDirId)"),
)


def _special_root(file_id: str) -> str | None:
    """What a space's trash or archives root id is, in words; None for any other id."""
    parts = _file_id_parts(file_id)
    if parts is None:
        return None
    uuid, space_id = parts
    return next((what for prefix, what in _SPECIAL_ROOTS if uuid == prefix + space_id), None)


# A `providerId=<value>` operand of a QoS expression: the key as a whole word (not the tail of
# another attribute's name), a single `=` (`==` is Onedata's to refuse), and a value that runs to
# the next operator, bracket, `=` or space.
_PROVIDER_OPERAND = re.compile(r"(?<![A-Za-z0-9_.-])providerId\s*=(?!=)\s*([^\s&|\\()=]+)")


async def _refuse_unusable_provider_operands(
    file_id: str, expression: str, config: OnedataConfig
) -> None:
    """Refuse, before any rule is created, a `providerId=<value>` operand whose value is not the
    id of a provider supporting the file's space (SF1, design/16).

    Onedata accepts `providerId=local`, a provider's NAME, and creates a rule that no storage
    matches: it stays "impossible" for good, and the model blames the site. A value that is the
    NAME of a provider of the space is answered with that provider's id; one that is neither a
    name nor an id of such a provider, with the providers listed. Ids pass unchanged, and no
    other operand is looked at.

    Best-effort: with no `providerId=` operand there is no request at all, and when the space
    cannot be told from the file id (the id does not decode) or its providers cannot be listed,
    nothing is refused and the rule is created as before.
    """
    operands = list(dict.fromkeys(_PROVIDER_OPERAND.findall(expression)))
    if not operands:
        return
    parts = _file_id_parts(file_id)
    if parts is None:
        return
    providers = await _providers_of_space(parts[1])
    if not providers:
        return
    ids = {pid for _, pid in providers}
    problems: list[str] = []
    for value in operands:
        if value in ids:
            continue
        named = next((pid for name, pid in providers if name is not None and name == value), None)
        if named is not None:
            problems.append(
                f"{_shown(value)} is a provider's name; providerId= takes its id: "
                f"providerId=<id>, here providerId={named}."
            )
        else:
            problems.append(
                f"{_shown(value)} is neither the id nor the name of a provider that supports "
                "the file's space."
            )
    if problems:
        message = (
            "No QoS requirement was added. "
            + " ".join(problems)
            + " "
            + _providers_sentence(providers)
        )
        raise ValueError(bound_message(redact_endpoints(message, config)))


def _unmet_fact(matching: int, replicas: int) -> str:
    storages = "storage" if matching == 1 else "storages"
    copies = "copy" if replicas == 1 else "copies"
    return (
        f"its expression matches {matching} {storages} of the space, and it asks for {replicas} "
        f"{copies}."
    )


def unmet_note(matching: int, replicas: int) -> str:
    """What the answer says of a new requirement that fewer storages match than the copies it
    asks for (M-93, design/25): a fact the server counted with Onedata's own evaluation of the
    expression. It names no tool, and neither 'transfer' nor 'fulfilled' (PPAM's P3 reads an
    answer with either as reporting the rule's effect, and models echo a tool's words)."""
    return f"This requirement cannot be met: {_unmet_fact(matching, replicas)}"


def duplicate_refusal(matching: int | None, replicas: int) -> str:
    """The refusal of a requirement the file already has and that cannot be met (M-105,
    design/27): by M-93's count when it gives one, else by the existing requirement's own
    status. A fact; it names no tool, no requirement id, and neither 'transfer' nor
    'fulfilled'."""
    why = "its status is impossible." if matching is None else _unmet_fact(matching, replicas)
    return (
        "Nothing was added: this file already has the same requirement, and it cannot be met: "
        + why
    )


async def _matching_storages(file_id: str, expression: str, config: OnedataConfig) -> int | None:
    """How many of the space's storages the expression matches, by Onedata 25.0's own
    evaluation (`POST /spaces/{sid}/evaluate_qos_expression`, the swagger's
    `matchingStorageBackends`, or its deprecated `matchingStorages`), the space read from the
    file's id. A pure evaluation of the expression against the storages, so it does not race the
    requirement's own status, which is computed after creation and can read `pending` first.
    Each storage is counted once by its id. None, never an error, when the id has no space, the
    request fails, or the answer is not a list of storages each with a non-empty string id: then
    nothing is said (M-93, design/25)."""
    parts = _file_id_parts(file_id)
    if parts is None:
        return None
    try:
        # cut off like one status read (the external review of design/26): a hung evaluation
        # must not hold the call, nor push the status read past its deadline
        response = await _wait_for(
            request(
                config,
                "POST",
                f"/spaces/{id_segment(parts[1], 'space id')}/evaluate_qos_expression",
                json_body={"expression": expression},
            ),
            STATUS_READ_TIMEOUT_S,
        )
        body = response["body"]
    except Exception:  # noqa: BLE001 - the rule exists; a failed or cut evaluation says nothing
        return None
    if not isinstance(body, dict):
        return None
    storages = body.get("matchingStorageBackends")
    if not isinstance(storages, list):
        storages = body.get("matchingStorages")
    if not isinstance(storages, list):
        return None
    ids = [s.get("id") if isinstance(s, dict) else None for s in storages]
    if not all(isinstance(i, str) and i for i in ids):
        return None  # a storage without a usable id: the count is not known (the review)
    return len(set(ids))


# --- the new requirement's status, read by the server (M-99, design/26) ------------------------
#
# ST1 asks for a rule that keeps a file at the agent's site "and tell me when its data are fully
# there". Bielik added the rule in 8 of 8 trials and in 7 answered with its id and how the user
# could check, in the description's words ("you can poll the file's QoS summary"), reading no
# state: M-49's hand-back, for a rule. As M-63 did for a copy (verified: no copy handed back in
# `sfr3-k8`), the tool reads the new requirement's status itself: at once, then every
# STATUS_POLL_S until it is no longer `pending` or the wait ends, and returns the last status read
# and when, in seconds after the requirement was added. A requirement M-93's count already shows
# cannot be met is not waited for: its status could only race from `pending` to `impossible`, and
# the note says it. A read that fails, or answers no status, is skipped; none of it ever fails the
# call: the requirement exists, and an error would invite a second one.

# The whole wait (the evaluation, the reads and the sleeps between them) ends within this, counted
# from the requirement's creation; the env below may lower it, never raise it (the description
# says "at most 30 s"). 0 means one read and no waiting.
STATUS_WAIT_DEFAULT_S = 30.0
STATUS_WAIT_CAP_S = 30.0
STATUS_WAIT_ENV = "ONEDATA_MCP_QOS_WAIT_S"
STATUS_POLL_S = 1.0
# Each read is cut off after this, and every read after the first also at the wait's end, so one
# hung read cannot use up the wait. The first read is always made.
STATUS_READ_TIMEOUT_S = 5.0
PENDING = "pending"

# One clock, one sleeper and one timer, so tests run a whole wait on a fake clock.
_monotonic = time.monotonic
_sleep = asyncio.sleep
_wait_for = asyncio.wait_for


def status_wait_s() -> float:
    """How long the wait for a new requirement's status may take: the env value, else 30 s;
    never above 30 s. 0 is allowed: one read, no waiting."""
    raw = os.environ.get(STATUS_WAIT_ENV, "").strip()
    if not raw:
        return STATUS_WAIT_DEFAULT_S
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not value >= 0:  # a negative value, or not a number
        logger.warning(
            "%s is not a number of seconds from 0 up; using %s s",
            STATUS_WAIT_ENV,
            STATUS_WAIT_DEFAULT_S,
        )
        return STATUS_WAIT_DEFAULT_S
    if value > STATUS_WAIT_CAP_S:
        logger.warning(
            "%s above %s s is cut to %s s", STATUS_WAIT_ENV, STATUS_WAIT_CAP_S, STATUS_WAIT_CAP_S
        )
    return min(value, STATUS_WAIT_CAP_S)


def status_note(status: str | None, at: float | None) -> str:
    """What the answer says of the status read: the status and when it was read, or that it
    could not be read. A fact, no advice: it names no tool and no step."""
    if status is None or at is None:
        return "Its status could not be read after it was added."
    if status == PENDING:
        return f"Its status, read {at} s after it was added, is still pending."
    return f"Its status, read {at} s after it was added, is {status}."


async def _read_status(qos_id: str, timeout: float) -> str | None:
    """One read of the requirement's status (`GET /qos_requirements/{id}`), cut off after
    `timeout`: the status, or None when the read fails or answers none."""
    body = await _wait_for(get_qos_requirement(qos_id), timeout)
    status = body.get("status") if isinstance(body, dict) else None
    return status if isinstance(status, str) and status else None


async def status_after_creation(qos_id: str, created_at: float) -> dict[str, Any]:
    """Read a new requirement's status until it is no longer `pending` or the wait ends, and say
    what was read: `{"status", "checked_after_s", "note"}`.

    `created_at` is when the creation returned (`_monotonic`), from which the wait
    (`status_wait_s`) and `checked_after_s` are counted. One read at once, then one every
    STATUS_POLL_S; each read is cut off after STATUS_READ_TIMEOUT_S, and every read after the
    first also at the wait's end; no read starts once the wait is over, and no sleep is taken
    that no read could follow. A read that fails or answers no status is skipped; a read cut off
    only by the wait's end ends the wait. The answer is the last status read (pending if that is
    all that was read), with when it was read; null with the note that it could not be read when
    no read gave one. An id no requirement can have (`_clean_qos_id`) is not waited on. The
    evaluation before it is cut off after STATUS_READ_TIMEOUT_S (`_matching_storages`), so with
    the default wait the first read starts well before the deadline; only a wait the env sets
    below that can see its one read start after it. Never raises."""
    try:
        _clean_qos_id(qos_id)
    except ValueError:
        return {"status": None, "checked_after_s": None, "note": status_note(None, None)}
    deadline = created_at + status_wait_s()
    last: tuple[str, float] | None = None
    first = True
    while True:
        remaining = deadline - _monotonic()
        if not first and remaining <= 0:
            break
        timeout = STATUS_READ_TIMEOUT_S if first else min(STATUS_READ_TIMEOUT_S, remaining)
        cut_by_deadline = timeout < STATUS_READ_TIMEOUT_S
        first = False
        try:
            status = await _read_status(qos_id, timeout)
        except TimeoutError:
            if cut_by_deadline:  # the wait ended during this read: not a failed read
                break
            status = None
        except Exception:  # noqa: BLE001 - best effort: the requirement exists either way
            status = None
        if status is not None:
            last = (status, round(_monotonic() - created_at, 1))
            if status != PENDING:
                break
        if deadline - _monotonic() <= STATUS_POLL_S:  # no read could follow the sleep
            break
        await _sleep(STATUS_POLL_S)
    status, at = last if last is not None else (None, None)
    return {"status": status, "checked_after_s": at, "note": status_note(status, at)}


# --- the same requirement again, when it cannot be met (M-105, design/27) ------------------------
#
# In phase B's round 2 two of Bielik's eight A5 trials, told by M-93's note that their rule cannot
# be met, added the same rule again 75 and 77 times, to the round cap, leaving some 75 rules no
# storage can meet on each file. Before adding a requirement, the tool now reads the file's
# requirements (its QoS summary, then each listed requirement's record) and refuses one identical
# to a requirement already on the file (the same expression after 25.0's normalisation,
# `qos_expression.same_expression`, and the same number of copies) when that one cannot be met:
# by M-93's count of the expression when the evaluation gives one, else by the existing
# requirement's own status `impossible`. A meetable duplicate is added as before. Nothing is
# remembered between calls: the state read is Onedata's. Only full evidence refuses: an unreadable
# summary, record or count, or a read the bound cuts, adds the requirement as before.

# The file's requirements read, at most: the summary's `impossible` ones first, then by id.
SAME_RULES_READ = 20
# The whole look-up (the summary and the records, read at once) is cut off after this.
SAME_LOOKUP_TIMEOUT_S = STATUS_READ_TIMEOUT_S
SAME_READ_CONCURRENCY = 8
IMPOSSIBLE = "impossible"
_NOT_COUNTED = object()  # the expression was not evaluated before the creation


def _same_file(named: Any, file_id: str) -> bool:
    """A record's `fileId` names this file: a file id is hex, so case does not matter."""
    return isinstance(named, str) and named.lower() == file_id.lower()


async def _same_requirements(
    file_id: str, expression: str, replicas_num: int, config: OnedataConfig
) -> list[str | None]:
    """The statuses of the requirements set on the file itself (not inherited from a directory)
    that are the same as the one asked for: the same expression after 25.0's normalisation and
    the same `replicasNum`. Empty when there is none, or it could not be told. Reads the file's QoS
    summary (`GET /data/{id}/qos/summary`) and, when it lists any, the records of at most
    SAME_RULES_READ of them, the whole cut off after SAME_LOOKUP_TIMEOUT_S. A record's expression
    is compared exactly as 25.0 printed it with the sent one in that form (`stored_form`), never
    parsed again (the external review: 25.0's printing is not always read back to the same
    tree). Never raises."""

    async def look() -> list[str | None]:
        want = stored_form(expression)
        if want is None:
            return []  # not an expression this check understands: added (or refused) as before
        segment = _file_id_segment(file_id)
        response = await request(config, "GET", f"/data/{segment}/qos/summary")
        body = response.get("body") if isinstance(response, dict) else None
        listed = body.get("requirements") if isinstance(body, dict) else None
        if not isinstance(listed, dict):
            return []
        ids = sorted(
            (r for r in listed if isinstance(r, str) and r),
            key=lambda r: (listed[r] != IMPOSSIBLE, r),
        )[:SAME_RULES_READ]
        semaphore = asyncio.Semaphore(SAME_READ_CONCURRENCY)

        async def record(rule_id: str) -> Any:
            async with semaphore:
                try:
                    segment = id_segment(rule_id, "QoS requirement id")
                    answer = await request(config, "GET", f"/qos_requirements/{segment}")
                except Exception:  # noqa: BLE001 - this one is unread: no evidence either way
                    return None
            return answer.get("body") if isinstance(answer, dict) else None

        records = await asyncio.gather(*(record(r) for r in ids))
        same: list[str | None] = []
        for found in records:
            if not isinstance(found, dict):
                continue
            replicas = found.get("replicasNum")
            if (
                _same_file(found.get("fileId"), file_id)
                and type(replicas) is int
                and replicas == replicas_num
                and found.get("expression") == want
            ):
                status = found.get("status")
                same.append(status if isinstance(status, str) else None)
        return same

    try:
        return await _wait_for(look(), SAME_LOOKUP_TIMEOUT_S)
    except Exception:  # noqa: BLE001 - no full evidence: the requirement is added as before
        return []


async def add_qos_requirement(
    file_id_or_path: str,
    expression: str,
    replicas_num: int = 1,
    *,
    check_expression: bool = False,
    check_providers: bool = False,
    copied_id: bool = False,
    state_unmet: bool = False,
    report_status: bool = False,
    refuse_unmet_duplicate: bool = False,
) -> dict[str, Any]:
    """Add a new QoS requirement on a file or directory.

    Async semantics: without `report_status`, returns as soon as the requirement is created,
    with its ID; the requested replicas materialise eventually. Poll get_file_qos_summary or
    list_space_transfers to observe progress.

    Args:
        file_id_or_path: target file id or path (/space/path/...)
        expression: QoS expression. Examples: "country=PL",
            "country=FR & type=ssd", "geo=EU \\ providerId=p123".
            Operands: admin-assigned key=value tags (geo, type, ...) +
            implicit storageId / providerId + built-in 'anyStorage'.
            Operators: '&' (AND), '|' (OR), '\\' (exclusion).
            Reference: https://onedata.org/#/home/documentation/doc/using_onedata/qos.html
        replicas_num: target replica count. Must be >= 1.
        check_expression: refuse (ValueError), before the rule is created, an expression Onedata
            25.0's grammar refuses, naming the operators and saying where its reading stops and
            what it takes there (`qos_expression.grammar_refusal`); anything else passes on as
            before. Checked after `check_providers`, whose answer with the space's providers comes
            first, and before `refuse_unmet_duplicate`. Set by the MCP tool only (M-111,
            design/29; its wording M-118, design/30).
        check_providers: refuse a `providerId=<value>` operand whose value is not the id of a
            provider supporting the file's space (`_refuse_unusable_provider_operands`). Off by
            default: the MCP tool turns it on, the readiness tools and the fixtures pass ids
            they got from Onedata and need no extra request.
        copied_id: refuse first an id that Onedata's encoder could not have written
            (`files._require_complete_id`); set by the MCP tool, whose id a model copied.
        state_unmet: after the rule is created, evaluate its expression against the space's
            storages (one request) and, when fewer match than `replicas_num`, add `note`
            (`unmet_note`). The rule is created either way; an evaluation that fails adds
            nothing. Set by the MCP tool only (M-93, design/25).
        report_status: after the rule is created (and, with `state_unmet`, found meetable or
            not counted), read its status until it is no longer `pending` or the wait ends
            (`status_after_creation`, at most `status_wait_s()` from the creation), and add
            `status`, `checked_after_s` and `note`. Not done for a rule `state_unmet` says
            cannot be met: its note is the answer's. Set by the MCP tool only (M-99,
            design/26).
        refuse_unmet_duplicate: before creating, refuse (ValueError, `duplicate_refusal`) a
            requirement identical to one already set on the file itself (`_same_requirements`)
            when that one cannot be met: by the count of `_matching_storages` when it gives one,
            else by the existing one's status `impossible`. A meetable duplicate, or one that
            cannot be told, is created as before; the count, when made, is not made again
            after the creation. Set by the MCP tool only (M-105, design/27).

    Response: {"qosRequirementId": "<id>"} + Location header.

    On invalid expression: server returns 400 with structured error.
    The error body's `errno`/`error_id`/`description` should be surfaced
    to the agent so it can self-correct (paper §5.4 H_qos_syntax metric).
    """
    if replicas_num < 1:
        raise ValueError("replicas_num must be >= 1")

    config = get_oneprovider_config()
    file_id = await _file_id_for(file_id_or_path, "add a QoS requirement to", copied_id=copied_id)
    if check_providers:
        await _refuse_unusable_provider_operands(file_id, expression, config)
    if check_expression and (refused := grammar_refusal(expression)) is not None:
        # M-111: 25.0 would answer `400 invalidQosExpression` naming only a token. After the
        # provider check, so a `providerId=` value that is no provider's id of the space (`*`, a
        # name) keeps the providers' list, as before batch 9; before the duplicate check, so no
        # request evaluates the expression and no rule is created
        raise ValueError(refused)
    counted: int | None | object = _NOT_COUNTED
    if refuse_unmet_duplicate:
        same = await _same_requirements(file_id, expression, replicas_num, config)
        if same:
            # the count decides when the evaluation gives one; the old one's status only when not
            counted = await _matching_storages(file_id, expression, config)
            if isinstance(counted, int) and counted < replicas_num:
                raise ValueError(duplicate_refusal(counted, replicas_num))
            if counted is None and IMPOSSIBLE in same:
                raise ValueError(duplicate_refusal(None, replicas_num))
    response = await request(
        config,
        "POST",
        "/qos_requirements",
        json_body={
            "expression": expression,
            "replicasNum": replicas_num,
            "fileId": file_id,
        },
    )
    created_at = _monotonic()
    body = response["body"]
    if state_unmet and isinstance(body, dict):
        # counted before the creation when the file had the same requirement: not counted again
        matching = (
            await _matching_storages(file_id, expression, config)
            if counted is _NOT_COUNTED
            else counted
        )
        if isinstance(matching, int) and matching < replicas_num:
            # a fact that does not race the requirement's processing; no wait follows (M-99)
            return {**body, "note": unmet_note(matching, replicas_num)}
    qos_id = body.get("qosRequirementId") if isinstance(body, dict) else None
    if report_status and isinstance(qos_id, str) and qos_id:
        return {**body, **await status_after_creation(qos_id, created_at)}
    return body


async def get_qos_requirement(qos_id: str, *, copied_id: bool = False) -> dict[str, Any]:
    """Return detailed information about a single QoS requirement.

    `copied_id` is set by the MCP tool, whose id a model copied from its request or an earlier
    answer (M-108): a structured `404 notFound` for a value shaped like a 38-character Onedata id
    cut short (`cut_key_fact`) says what the value lacks and to copy the id again, followed by
    Onedata's own message. Any other answer, and every answer to the API's other callers (the
    status wait, the summary's records, the benchmark), passes on as Onedata gave it.

    Response shape (Onedata 25.0, as measured live; the swagger example names the expression
    `qosExpression`, which 25.0 does not send):
        {
          "qosRequirementId": "...",
          "fileId": "...",
          "expression": "...",
          "replicasNum": N,
          "status": "fulfilled|pending|impossible"
        }

    The id is stripped of surrounding whitespace, and refused (see `_clean_qos_id`) when it
    cannot name a requirement.
    """
    qos_id = _clean_qos_id(qos_id)
    config = get_oneprovider_config()
    # Percent-encoded, as in remove_qos_requirement: a `?` or `#` would otherwise cut the path.
    try:
        response = await request(
            config, "GET", f"/qos_requirements/{id_segment(qos_id, 'QoS requirement id')}"
        )
    except OnedataApiError as error:
        fact = cut_key_fact(qos_id) if copied_id else None
        if fact and _status_of(error) == 404 and error.error_id == "notFound":
            hint = f"No QoS requirement has the id {_shown(qos_id)}. {fact} {_COPY_QOS_ID_AGAIN}"
            message = bound_message(redact_endpoints(f"{hint} [{error}]", config))
            raise OnedataApiError(message, response=error.response) from error
        raise
    return response["body"]


# Where a QoS requirement id is to be copied again from: get_transfer's words for a transfer id
# (M-68), after which Ministral sent the whole id (M-108).
_COPY_QOS_ID_AGAIN = "Copy the id exactly as it was given to you or as an earlier answer showed it."


# Where a caller finds a valid id, for the errors below. A model that passed a path, a file id
# or a stale id needs to know where the current ids are. The text names no tool: the tool that
# shows a file's QoS summary may not be offered alongside this one.
_WHERE_IDS_ARE = (
    "A file's current QoS requirement ids are the keys of `requirements` in its QoS summary."
)
_SHOWN_ID_MAX = 80


def _shown(qos_id: str) -> str:
    """The id as echoed in an error: quoted, and cut short if it is long."""
    if len(qos_id) <= _SHOWN_ID_MAX:
        return repr(qos_id)
    return repr(qos_id[:_SHOWN_ID_MAX]) + "..."


def _clean_qos_id(qos_id: str) -> str:
    """The id to use: stripped of surrounding whitespace. Refuse, before any request, one that
    cannot name a requirement.

    The id is otherwise opaque: its alphabet is Onedata's, so nothing stricter than the
    following is checked. Each refusal says what the value looks like and where the ids are:

    - empty;
    - a `/`: a path (a model passing the file it means);
    - `.` or `..`: dot segments, which the HTTP client resolves to another URL (`..` to the
      API root);
    - whitespace inside, or a control character;
    - `=`: a QoS expression, which is not an id;
    - a backslash: a QoS operator or a Windows path, not part of an id.
    """
    stripped = qos_id.strip()
    shown = _shown(qos_id)
    if not stripped:
        raise ValueError(f"qos_id is empty. {_WHERE_IDS_ARE}")
    if "/" in stripped:
        raise ValueError(f"qos_id {shown} is a path, not a QoS requirement id. {_WHERE_IDS_ARE}")
    if stripped in {".", ".."}:
        raise ValueError(f"qos_id {shown} is not a QoS requirement id. {_WHERE_IDS_ARE}")
    if any(c.isspace() for c in stripped):
        raise ValueError(
            f"qos_id {shown} has whitespace inside, which no QoS requirement id has. "
            f"{_WHERE_IDS_ARE}"
        )
    if not stripped.isprintable():
        raise ValueError(
            f"qos_id {shown} has a control character, which no QoS requirement id has. "
            f"{_WHERE_IDS_ARE}"
        )
    if "=" in stripped:
        raise ValueError(
            f"qos_id {shown} looks like a QoS expression, not a QoS requirement id. "
            f"{_WHERE_IDS_ARE}"
        )
    if "\\" in stripped:
        raise ValueError(
            f"qos_id {shown} has a backslash, which no QoS requirement id has. {_WHERE_IDS_ARE}"
        )
    return stripped


# The form of every QoS requirement id 25.0 writes (M-112, design/29): `qos_entry:create` keys the
# entry by `datastore_key:new_adjacent_to(SpaceId)`, which is random hex characters (2 per byte of
# cluster-worker's `datastore_doc_key_length`, 16 bytes by default) followed by "ch" and the space
# id's own 4-character label, or, for a space id with no label, a 32-character MD5 hex digest
# (cluster-worker's `datastore_key`, at op-worker 25.0's pin). The label is taken as the space id's
# last four characters, so any four are allowed here, and either case. All 6,192 QoS requirement ids
# in the store have this form (read 2026-12-22).
_QOS_ID_FORM = re.compile(r"[0-9a-f]{32}|(?:[0-9a-f]{2})+ch.{4}", re.I | re.S)


def _status_of(error: OnedataApiError) -> int | None:
    response = error.response if isinstance(error.response, dict) else {}
    status = response.get("status_code")
    return status if isinstance(status, int) else None


def _remove_error_hint(error: OnedataApiError, qos_id: str) -> str | None:
    """What the caller can do about a failed removal, or None to pass the error on unchanged.

    A specific diagnosis needs a structured Onedata error (a JSON body whose `error.id` or
    `error.details.errno` says what happened) on a 4xx status. What a 25.0 provider answers for
    each case is not pinned here (the swagger lists 400, 403, 404 and 500, each with the generic
    Error body); the live test prints the real answers. Anything less specific (a bare or HTML
    404, an unrecognised 400, a 5xx that mentions a missing file) gets a generic hint that keeps
    the uncertainty and does not say the requirement is gone.
    """
    status = _status_of(error)
    shown = _shown(qos_id)
    not_found = error.error_id == "notFound" or error.errno == "enoent"
    forbidden = error.error_id == "forbidden" or error.errno in {"eacces", "eperm"}
    client_error = status in {400, 404}
    if status is not None and 300 <= status < 400:
        # `request` treats anything outside 2xx as an error, a redirect included; it follows
        # none, so the removal did not happen as far as anything here can tell.
        return (
            f"Onedata answered {status}, not 204: this tool does not follow a redirect, so the "
            f"removal is not confirmed and QoS requirement {shown} may still exist. Check the "
            f"provider. {_WHERE_IDS_ARE}"
        )
    if status == 403 or (client_error and forbidden):
        return (
            f"Not allowed to remove QoS requirement {shown}: the token may lack the privilege to "
            "manage QoS in the space this requirement belongs to (space_manage_qos), or be "
            "read-only. Calling again with this id will not help. A requirement in a space where "
            "the token has that privilege is not affected."
        )
    if client_error and not_found:
        # M-108: a value shaped like an id cut short is said so too; a 32-character id can be
        # real (a requirement of a space whose id has no label), so "removed already" stays
        fact = cut_key_fact(qos_id)
        if not _QOS_ID_FORM.fullmatch(qos_id):
            # M-112: no requirement ever had a value of another form, so "removed already" is
            # not said for it (Bielik relayed it for an invented id as the answer)
            return (
                f"No QoS requirement with id {shown} exists, and none ever had this value: a QoS "
                "requirement id is hex characters followed by 'ch' and four more, or 32 hex "
                f"characters alone (a file id is not one).{f' {fact}' if fact else ''} "
                f"{_WHERE_IDS_ARE}"
            )
        return (
            f"No QoS requirement with id {shown} exists: it may have been removed already, "
            f"or the value is not a QoS requirement id (a file id is not one)."
            f"{f' {fact}' if fact else ''} {_WHERE_IDS_ARE}"
        )
    if status == 404:
        return (
            "Onedata answered 404 without saying the requirement is missing; check the id and "
            f"the provider. {_WHERE_IDS_ARE}"
        )
    if status == 400:
        return (
            "Onedata answered 400 without saying the requirement is missing; check that "
            f"{shown} is a QoS requirement id (a file id is not one) and the provider. "
            f"{_WHERE_IDS_ARE}"
        )
    if status is not None and status >= 500 and not_found:
        return (
            f"Onedata answered {status} and mentioned a missing item; that does not show that "
            "the requirement is gone, so the removal is not confirmed. Check the id and the "
            f"provider. {_WHERE_IDS_ARE}"
        )
    return None


async def remove_qos_requirement(qos_id: str) -> None:
    """Remove a QoS requirement. Returns None on success (HTTP 204).

    The id is stripped of surrounding whitespace and percent-encoded into the path: unencoded,
    a `?` or `#` in it would cut the path short and remove the requirement named by the part
    before it. Only a 204, the one documented success, is a success: a redirect (which is not
    followed) and a 202 (accepted, not confirmed) are errors that say the removal is not
    confirmed and the requirement may still exist. A failure the caller can act on (unknown id,
    wrong kind of id, no permission) is raised with what to do about it, followed by Onedata's
    own message. The whole message holds no configured host or URL and is bounded.
    """
    qos_id = _clean_qos_id(qos_id)
    config = get_oneprovider_config()
    path = f"/qos_requirements/{id_segment(qos_id, 'QoS requirement id')}"
    try:
        response = await request(config, "DELETE", path)
    except OnedataApiError as error:
        hint = _remove_error_hint(error, qos_id)
        if hint is None:
            raise
        message = bound_message(redact_endpoints(f"{hint} [{error}]", config))
        raise OnedataApiError(message, response=error.response) from error
    status = response["status_code"]
    if status != 204:
        # 204 is the one documented success. Any other 2xx, a 202 (accepted) above all, does not
        # say that the requirement is gone: the removal is not confirmed.
        accepted = (
            "the removal was accepted but is not confirmed"
            if status == 202
            else "the removal is not confirmed"
        )
        failure = http_failure_message(
            config, "DELETE", path, status, None, label="Onedata API answer"
        )
        message = (
            f"Onedata answered {status}{' (accepted)' if status == 202 else ''}, not 204: "
            f"{accepted}, so QoS requirement {_shown(qos_id)} may still exist. Check the "
            f"provider. {_WHERE_IDS_ARE} [{failure}]"
        )
        raise OnedataApiError(
            bound_message(redact_endpoints(message, config)),
            response={"status_code": status, "body": None},
        )
