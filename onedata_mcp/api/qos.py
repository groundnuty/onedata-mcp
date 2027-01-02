"""
QoS API client for Oneprovider.

Endpoints (Onedata 25.0, oneprovider-swagger):
- GET  /data/{file_id}/qos/summary           -> get_file_qos_summary
- POST /qos_requirements                     -> add_qos_requirement
- GET  /qos_requirements/{qos_id}            -> get_qos_requirement
- DELETE /qos_requirements/{qos_id}          -> remove_qos_requirement

Note: add_qos_requirement is the only QoS write op on the public REST surface.
The fileId is in the body, not the URL (per swagger paths/qos_requirements.yaml).

No REST route gives a user the storages' labels; they are read over Graph Sync (`graph_sync`,
design/37), by `add_qos_requirement` for a rule it may refuse and for list_user_spaces.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import quote

from onedata_mcp import tool_call
from onedata_mcp.api import graph_sync, lost_writes, named_sites
from onedata_mcp.api.files import (
    _file_id_for,
    _file_id_parts,
    _file_id_segment,
    get_file_attributes,
)
from onedata_mcp.api.names import _edit_distance
from onedata_mcp.api.transfers import (
    _ids_of_name,
    _may_be_a_slip,
    _providers_of_space,
    _providers_sentence,
)
from onedata_mcp.api.waiting import reads_until, wait_from_env
from onedata_mcp.config import OnedataConfig, get_oneprovider_config
from onedata_mcp.session_memory import SessionMemory, Step
from onedata_mcp.small_model_gates import CORRECT_COPY_COUNT, UNQUOTE_RULE_VALUES, gate_on
from onedata_mcp.utils import (
    MAX_ERROR_CHARS,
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
    response = await request(config, "GET", f"/data/{_file_id_segment(file_id)}/qos/summary")
    return response["body"]


# --- mistakes in a rule that can be corrected (M-124, design/40; M-127, design/41) -------------

# The tool's own input written as an operand: `replicas_num=2`, `replicasNum >= 2` (M-124).
_REPLICAS_OPERAND = re.compile(
    r"(?<![\w.-])replicas?(?:_?num)?\s*([<>=]+)\s*(\d+)(?![\w.])", re.IGNORECASE
)
# The same under a name that a model made up: `providerCount>=2`, `replicates_num = 2` (M-215). It
# may be a label's key, so it counts only in a rule that Onedata could not read. Behind the gate
# CorrectCopyCount: Ministral, shown the call twice, repeated its own (design/67).
_COPIES_BY_ANOTHER_NAME = re.compile(
    r"(?<![\w.-])(?:provider_?count|replicates_?num|num_?replicas|replica_?count|num_?copies|copies)"
    r"(\s*[<>=]+\s*\d+)(?![\w.])",
    re.IGNORECASE,
)
# The number of copies written after a provider's id: `providerId=<id> = 2`, `<id> = 2`.
_COPIES_AFTER_ID = re.compile(
    r"(\bproviderId\s*=\s*[\w.-]+|\b[0-9a-f]{32}(?:ch[0-9a-f]{4})?)\s*==?\s*(\d+)(?![\w.-])"
)
_PLAIN_OPERAND = re.compile(r"[\w.]+\s*[<>]?=\s*[\w.-]+|anyStorage")
# An operand is what the operators and brackets leave between them; a bare one has no key.
_OPERAND = re.compile(r"[^\s&|\\()](?:[^&|\\()]*[^\s&|\\()])?")
_BARE_OPERAND = re.compile(r"(?!anyStorage$)[\w.-]+")
_ONE_PROVIDER = re.compile(r"[\s(]*(providerId\s*=\s*[\w.-]+)[\s)]*")
_NOT_ADDED = "No QoS requirement was added. "
_CALL = 'expression="{}", replicas_num={}.'
_NONE_OF_TWO = "No storage belongs to two providers, so none matches both."
_WHOLE_ID = re.compile(r"[0-9a-f]{32}(?:ch[0-9a-f]{4})?")
_REPLICAS_IS_AN_INPUT = "replicas_num is an input of this tool, not part of the expression"
_COPIES_ARE_AN_INPUT = (
    "The number of copies is replicas_num, an input of this tool, not part of the expression"
)
_LEAVE_IT_OUT = (
    f"{_NOT_ADDED}{_REPLICAS_IS_AN_INPUT}: leave it out of the expression and give the number of "
    "copies as replicas_num."
)
# A key put before a whole label: `storageId=geo=EU`, `label="geo=EU"` (M-170). A whole operand.
_KEY_BEFORE_LABEL = re.compile(
    r"""((?:^|[&|\\(]|\b(?:and|or)\b)\s*)([\w.-]+)\s*=\s*(["']?)([\w.]+)\s*=\s*([\w.-]+)\3"""
    r"(?=\s*(?:[&|\\)]|\b(?:and|or)\b|$))",
    re.IGNORECASE,
)
# Said before the mistake, without asking Onedata: an operand holds one `=`. With these words Gemma
# E4B sent the corrected call in 12 of 12 next messages, without them in none (M-170).
_UNREADABLE = "Onedata cannot read this QoS expression: "
# For Onedata's `400 invalidQosExpression` (M-111), when no corrected call can be shown. Its own
# message quotes a single token, which models copied into their next expression, so it is not
# passed on (M-118, design/30).
INVALID_EXPRESSION = (
    f"{_NOT_ADDED}Onedata could not read this QoS expression. Its operators are "
    "the characters & (both), | (either) and \\ (except); the words AND and OR are not operators."
)


def _is_plain(expression: str) -> bool:
    """Whether it is operands `key=value` joined by the three operators, the brackets closed."""
    shape = re.sub(r"\s+", "", _PLAIN_OPERAND.sub("x", expression))
    while shape != (shorter := re.sub(r"\(x\)|x[&|\\]x", "x", shape)):
        shape = shorter
    return shape == "x"


def _corrected(expression: str, replicas_num: int) -> tuple[str, int, list[str]] | None:
    """The expression with `&&` and `AND` written `&`, `||` and `OR` written `|`, and the number
    of copies taken out of it; that number; and what was wrong. None when the number is not
    certain: two different ones, or a comparison other than `=` and `>=`."""
    text = re.sub(r"&&|\band\b", "&", expression, flags=re.IGNORECASE)
    text = re.sub(r"\|\||\bor\b", "|", text, flags=re.IGNORECASE)
    wrong = []
    if text != expression:
        wrong.append(
            "the operators are the single characters & (both), | (either) and \\ (except), "
            "not words"
        )
    found = _REPLICAS_OPERAND.findall(text)
    text = _REPLICAS_OPERAND.sub("\0", text)
    text = re.sub(r"\s*&\s*\0|\0\s*&\s*", "", text)
    if after_ids := _COPIES_AFTER_ID.findall(text):
        text = _COPIES_AFTER_ID.sub(r"\1", text)
        wrong.append("the number of copies is replicas_num, not part of the expression")
    copies = {int(number) for *_, number in [*found, *after_ids]}
    if replicas_num != 1 or not copies:  # 1 is also what a call that leaves the input out has
        copies.add(replicas_num)
    if {sign for sign, _ in found} - {"=", "==", ">="} or len(copies) != 1 or 0 in copies:
        return None
    return text.strip(), copies.pop(), wrong


def _joined_providers(expression: str) -> list[str]:
    """The operands of an expression that only joins two or more providers by `&`: a storage
    belongs to one provider, so it matches none."""
    operands = [_ONE_PROVIDER.fullmatch(part) for part in expression.split("&")]
    joined = list(dict.fromkeys(m[1] for m in operands if m))
    return joined if len(joined) == len(operands) > 1 else []


def refuse_replicas_operand(expression: str) -> None:
    """Refuse an expression that holds the tool's own `replicas_num` (M-124, design/40): Onedata
    reads it as a label, which no storage carries. For when the file, and with it the space, is
    not known: this is said before what is wrong with the path, which models took to be about the
    expression. Else `add_qos_requirement` refuses it, and says more (`_input_in_the_rule`)."""
    if _REPLICAS_OPERAND.search(expression):
        raise ValueError(_LEAVE_IT_OUT)


async def _without_key_before(
    file_id: str, expression: str, config: OnedataConfig
) -> tuple[str, list[str]]:
    """The expression with each key that stands before a whole label left out (`_KEY_BEFORE_LABEL`),
    and those keys. Only where some storage of the space carries the label, and not where the key
    in front is a label's own (`country=geo=EU`): which of the two is meant is then not certain."""
    parts = _file_id_parts(file_id) if _KEY_BEFORE_LABEL.search(expression) else None
    labels = await _space_labels(parts[1], config) if parts else None
    if not labels:
        return expression, []
    keys: list[str] = []

    def written(operand: re.Match[str]) -> str:
        before, key, _, name, value = operand.groups()
        if key in labels or not _carried(labels, name, value):
            return operand[0]
        keys.append(f"{key}=")
        return f"{before}{name}={value}"

    text = _KEY_BEFORE_LABEL.sub(written, expression)
    return text, list(dict.fromkeys(keys))


async def _corrected_call(
    file_id: str,
    expression: str,
    replicas_num: int,
    config: OnedataConfig,
    *,
    keys: Sequence[str] = (),
) -> str | None:
    """What is wrong with a rule that cannot be sent, and the call without it (M-127); None when
    it is not certain. Onedata, asked to evaluate the rule shown, could read it and matched it to
    storages enough for its copies. It names no provider the caller did not, each by its id. `keys`:
    what `_without_key_before` has already left out of it."""
    corrected, parts = _corrected(expression, replicas_num), _file_id_parts(file_id)
    if corrected is None or parts is None:
        return None
    text, copies, wrong = corrected
    if keys:
        wrong.append(f"a label is written by itself, without {' or '.join(keys)} before it")
    holds_replicas = _REPLICAS_OPERAND.search(expression) is not None
    if holds_replicas:
        wrong.insert(0, _REPLICAS_IS_AN_INPUT)
    bare = [operand for operand in _OPERAND.findall(text) if _BARE_OPERAND.fullmatch(operand)]
    named_ones = [value for _, value in _PROVIDER_OPERAND.findall(text)]
    if bare or not all(map(_WHOLE_ID.fullmatch, named_ones)):
        providers = await _providers_of_space(parts[1]) or []
        text = _by_id(text, providers)[0]
        ids = {pid for _, pid in providers}
        names = [name for name, _ in providers]
        named = {name: pid for name, pid in providers if name and names.count(name) == 1}
        if not all(operand in ids or operand in named for operand in bare):
            return None
        text = _OPERAND.sub(
            lambda m: f"providerId={named.get(m[0], m[0])}" if m[0] in bare else m[0], text
        )
        if set(named) & set(bare):
            wrong.append("a provider is written with its key, providerId=<id>")
        elif bare:
            wrong.append("a provider's id is written with its key, providerId=<id>")
    joined = _joined_providers(text)
    if not (wrong or joined) or not _is_plain(text):
        return None
    shown = "Corrected, the call is:"
    if holds_replicas and not (bare or joined or keys):
        wrong, shown = [_REPLICAS_IS_AN_INPUT], "Without it, the call is:"
    if joined:
        if copies not in (1, len(joined)):
            return None
        text, copies = " | ".join(joined), len(joined)
        shown = (
            f"{_NONE_OF_TWO} For a copy at each of the {'two' if copies == 2 else copies}, the "
            "call is:"
        )
    matching = await _matching_storages(file_id, text, config)
    # joined: as many storages as providers, so that each copy is at another provider
    if matching is None or matching < copies or (joined and matching != copies):
        return None
    mistakes = f"{', and '.join(wrong)}. " if wrong else ""
    return f'{mistakes}{shown} expression="{text}", replicas_num={copies}.'


# A `providerId=<value>` operand of a QoS expression: the key as a whole word (not the tail of
# another attribute's name), a single `=` (`==` is Onedata's to refuse), and a value that runs to
# the next operator, bracket, `=`, or word AND or OR. A name may hold spaces; a word before `=` is
# the next operand's key.
_PROVIDER_OPERAND = re.compile(
    r"(?<![A-Za-z0-9_.-])(providerId\s*=(?!=)\s*)"
    r"([^\s&|\\()=]+(?:\s+(?!(?i:and|or)\b|[^\s&|\\()=]+\s*=)[^\s&|\\()=]+)*)"
)


# Such a value in quotes, as `_QUOTED_VALUE` takes one.
_IN_QUOTES = re.compile(r"""(['"])([^'"]*[^'"\s])\1""")


def _by_id(
    expression: str, providers: Sequence[tuple[str | None, str]]
) -> tuple[str, list[str], dict[str, int]]:
    """The expression with each `providerId=<name>` written with that provider's id, when the
    name is exactly one provider's (M-132); the names read so; and the values that are neither
    such a name nor an id, with how many providers have each as their name (none, or several).
    A value in quotes is read without them (M-157), and the quotes stay: they are Onedata's to
    refuse, as a label's are (M-152). Nothing else in the expression is touched."""
    ids = {pid for _, pid in providers}
    names: list[str] = []
    unknown: dict[str, int] = {}

    def written(operand: re.Match[str]) -> str:
        key, value = operand.groups()
        quote = ""
        if quoted := _IN_QUOTES.fullmatch(value):
            quote, value = quoted.groups()
        if value.split()[0] in ids:
            return operand[0]
        found = _ids_of_name(list(providers), value)
        if len(found) == 1:
            names.append(value)
            return f"{key}{quote}{found[0]}{quote}"
        unknown[value] = len(found)
        return operand[0]

    text = _PROVIDER_OPERAND.sub(written, expression)
    return text, list(dict.fromkeys(names)), unknown


def read_as(expression: str, names: Sequence[str], *, unquoted: int = 0) -> str:
    """What the answer says of a rule not stored as it was given: the expression as stored, and
    what was read so: providers' names (M-132), or quotes around a value (M-152). `unquoted`: the
    copies such a rule asks for, said too, since LFM3 leaves them out and then claims two."""
    read = []
    if names:
        many = len(names) > 1
        read.append(
            "providers' names were read as their ids"
            if many
            else "provider's name was read as its id"
        )
    if unquoted:
        read.append("quotes around a value were left out")
    copies = f", replicas_num={unquoted}" if unquoted else ""
    return f'expression="{expression}"{copies}: the {", and the ".join(read)}.'


# A value in quotes, up to the end of its operand.
_QUOTED_VALUE = re.compile(r"""(=\s*)(['"])([^'"&|\\()=]*[^'"&|\\()=\s])\2(?=\s*(?:[&|\\)]|$))""")


# What the refusal says of such a rule where the gate UnquoteRuleValues is off (design/49).
_UNQUOTED_CALL = (
    "a value is written without quotes. Corrected, the call is: "
    'expression="{text}", replicas_num={copies}.'
)


def _without_quotes(expression: str) -> str | None:
    """The expression with the quotes around its values left out; None when it has none, or has
    a quote anywhere else."""
    text = _QUOTED_VALUE.sub(r"\1\3", expression)
    return None if text == expression or re.search(r"['\"]", text) else text


async def _with_provider_ids(
    file_id: str, expression: str, replicas_num: int, config: OnedataConfig
) -> tuple[str, list[str]]:
    """The expression to send, and the names in it that were read as ids; or a refusal before any
    rule is created (SF1, design/16; M-132, design/43).

    Onedata accepts `providerId=local`, a provider's NAME, and creates a rule that no storage
    matches: it stays "impossible" for good, and the model blames the site. So the exact name of
    one provider that supports the file's space is sent as its id (it was refused with the id
    before, and the same rule came back with the id in it). Quotes around either are left for
    Onedata to refuse (M-157). A value that is neither a name nor an id of such a provider is
    refused with the providers listed, and with what can be sent instead where that is certain
    (`_instead`); so is a name that two of them have. Ids pass unchanged, and no other operand is
    looked at.

    An expression that only joins two providers by `&` is refused too (M-138): no storage matches
    both, and the rule would stay on the file. The refusal shows the call for a copy at each where
    `_corrected_call` is certain of it.

    Best-effort: with no `providerId=` operand there is no request at all, and when the space
    cannot be told from the file id (the id does not decode) or its providers cannot be listed,
    nothing is read or refused and the rule is created as before.
    """
    parts = _file_id_parts(file_id) if _PROVIDER_OPERAND.search(expression) else None
    providers = await _providers_of_space(parts[1]) if parts else None
    if not providers:
        return expression, []
    text, names, unknown = _by_id(expression, providers)
    plain = _without_quotes(text) or text
    if unknown:
        problems = [
            f"{_shown(value)} is the name of {named} providers that support the file's space: give "
            "the id of the one that is meant, providerId=<id>."
            if named
            else f"{_shown(value)} is neither the id nor the name of a provider that supports the "
            "file's space."
            for value, named in unknown.items()
        ]
        message = f"{_NOT_ADDED}{' '.join(problems)} {_providers_sentence(providers)}"
        instead = ""
        if not any(unknown.values()):
            args = (file_id, plain, replicas_num, list(unknown), providers, config)
            instead = await _ids_meant(*args) or await _instead(*args)
            instead = redact_endpoints(instead, config)
            if len(instead) > _INSTEAD_CHARS:
                instead = ""
        # a long list of providers is cut, never what to send instead
        bounded = bound_message(redact_endpoints(message, config), MAX_ERROR_CHARS - len(instead))
        raise ValueError(bounded + instead)
    if _joined_providers(plain):
        call = await _corrected_call(file_id, plain, replicas_num, config)
        raise ValueError(bound_message(f"{_NOT_ADDED}{call or _NONE_OF_TWO}"))
    return text, names


_INSTEAD_CHARS = 1000  # of the 2000 an error has; a longer call is not shown
# A value that names nothing, left to be filled in: `*`, `...`, `<id>`, `<any EU provider>`.
_BLANK = re.compile(r"<.*>|\{.*\}|[^A-Za-z0-9]+")


def _left_without(expression: str, values: Sequence[str]) -> str:
    """The expression without its `providerId=` operands of these values, each taken out with the
    operator that joins it. It still holds a NUL where nothing else is left."""
    text = _PROVIDER_OPERAND.sub(lambda m: "\0" if m[2] in values else m[0], expression)
    return _taken_out(text)


def _taken_out(text: str) -> str:
    """An expression without its operands written as NUL, each taken out with the operator that
    joins it. It still holds a NUL where nothing else is left."""
    before = ""
    while text != before:
        before = text
        text = re.sub(r"\s*[&|]\s*\0|\0\s*[&|]\s*", "", text)
        text = re.sub(r"\(\s*\0\s*\)", "\0", text)
    return text.strip()


def _once(expression: str) -> str:
    """An operand joined to itself, `geo=EU & geo=EU`, written once."""
    for sign in "&|":
        operands = [operand.strip() for operand in expression.split(sign)]
        once = list(dict.fromkeys(operands))
        if len(once) < len(operands) and all(map(_PLAIN_OPERAND.fullmatch, once)):
            return f" {sign} ".join(once)
    return expression


def _id_meant(
    value: str, providers: Sequence[tuple[str | None, str]]
) -> tuple[str | None, str] | None:
    """The one provider whose id `value` is, copied with a slip: at most `_ID_SLIPS` characters off,
    or its beginning, `_ID_BEGINS` of them or more. None when it may be none or several."""
    low = value.casefold()
    near = [
        (name, pid)
        for name, pid in providers
        if len(low) >= _ID_BEGINS
        and (
            pid.casefold().startswith(low)
            or _edit_distance(low, pid.casefold(), _ID_SLIPS) <= _ID_SLIPS
        )
    ]
    return near[0] if len(near) == 1 else None


_ID_SLIPS = 4  # of 38 characters: two ids of one federation differ in about 30
_ID_BEGINS = 16
_PLAIN_NAME = re.compile(r"[\w.-]+")


async def _ids_meant(
    file_id: str,
    expression: str,
    replicas_num: int,
    unknown: Sequence[str],
    providers: Sequence[tuple[str | None, str]],
    config: OnedataConfig,
) -> str:
    """What to send instead of a rule whose provider ids were copied with a slip (M-214), with a
    space before it; "" where that is not certain. LFM3 sent such a rule six times beside the list
    of the right ids. The call names the providers, where each has a name of its own that an
    expression can hold: a name stands for its id (M-132), and is not miscopied. As in M-127, the
    rule shown is one that Onedata, asked to evaluate it, matched to storages enough. A write is not
    sent with an id that the caller did not give: the call is shown, not made.

    A rule that cannot be met with the ids put right either has another mistake. Two providers
    joined with `&` get M-127's call, as they do with the right ids. Where the providers alone could
    hold the copies, it is in the rest, and the answer says how they are written, with no call."""
    meant = {value: _id_meant(value, providers) for value in unknown}
    corrected = _corrected(expression, replicas_num)
    if not all(meant.values()) or corrected is None or "\\" in expression:
        return ""
    ids_of = [provider for provider in meant.values() if provider]
    ids = {value: provider[1] for value, provider in meant.items() if provider}
    text, copies, _ = corrected
    text = _PROVIDER_OPERAND.sub(lambda m: f"{m[1]}{ids.get(m[2], m[2])}", text)
    whose = " and ".join(dict.fromkeys(name or repr(pid) for name, pid in ids_of if pid))
    slipped = f" The id of {whose} was not copied exactly. "
    if call := await _call_by_names(file_id, text, copies, providers, config):
        return slipped + call
    named = _names_for(text, providers)
    alone = list(dict.fromkeys(f"providerId={pid}" for pid in ids.values()))
    if not named or not await _can_be_met(file_id, " | ".join(alone), copies, config):
        return ""
    return f"{slipped}A provider's name stands for its id: {named(' and '.join(alone))}."


def _names_for(
    rule: str, providers: Sequence[tuple[str | None, str]]
) -> Callable[[str], str] | None:
    """What writes the ids of providers in a text as their names; None when some provider of the
    rule has no name of its own that an expression can hold."""
    names = [name for name, _ in providers]
    own = {p: n for n, p in providers if n and _PLAIN_NAME.fullmatch(n) and names.count(n) == 1}
    if not all(m[2] in own for m in _PROVIDER_OPERAND.finditer(rule)):
        return None

    def named(said: str) -> str:
        for pid, name in own.items():
            said = said.replace(pid, name)
        return said

    return named


async def _call_by_names(
    file_id: str,
    rule: str,
    copies: int,
    providers: Sequence[tuple[str | None, str]],
    config: OnedataConfig,
) -> str:
    """The call with a rule whose providers are given by their ids, by their names where it can be;
    for two joined with `&`, M-127's call; "" when neither can be met."""
    named = _names_for(rule, providers)
    if await _can_be_met(file_id, rule, copies, config):
        lead = "A provider's name stands for its id, so the" if named else "The"
        return f"{lead} call is: " + _CALL.format(named(rule) if named else rule, copies)
    call = None
    if _joined_providers(rule):
        call = await _corrected_call(file_id, rule, copies, config)
    if not call:
        return ""
    return f"A provider's name stands for its id. {named(call)}" if named else call


# LFM3's `providerName=vistula-dc`: a provider's name under a key of its own making.
_NAME_OPERAND = re.compile(r"(?<![\w.-])(provider_?name)\s*=\s*([\w.-]+)", re.IGNORECASE)


async def _name_under_another_key(
    file_id: str,
    expression: str,
    replicas_num: int,
    labels: dict[str, list[Any]] | None,
    config: OnedataConfig,
) -> str:
    """What to send instead of a rule that no storage matches since it gives a provider as
    `providerName=<its name>` (M-223); "" where that is not certain: a label of the space has that
    key, or a value is not the name of exactly one of its providers."""
    keys = {m[1] for m in _NAME_OPERAND.finditer(expression)}
    parts = _file_id_parts(file_id) if keys and not keys & set(labels or {}) else None
    providers = await _providers_of_space(parts[1]) if parts else None
    if not providers:
        return ""
    text = _NAME_OPERAND.sub(lambda m: f"providerId={m[2]}", expression)
    text, _, unknown = _by_id(text, providers)
    corrected = None if unknown else _corrected(text, replicas_num)
    if corrected is None:
        return ""
    call = await _call_by_names(file_id, corrected[0], corrected[1], providers, config)
    return f"A provider is given as providerId, not {min(keys)}. {call}" if call else ""


async def _instead(
    file_id: str,
    expression: str,
    replicas_num: int,
    unknown: Sequence[str],
    providers: Sequence[tuple[str | None, str]],
    config: OnedataConfig,
) -> str:
    """What to send instead of a rule whose `providerId=` values are no providers (M-137,
    design/43), with a space before it; "" where that is not certain. Two cases:

    - each value is the value of one label that storages of the space carry (`providerId=EU`,
      `geo=EU`): the rule with that label. When several labels have it, they are listed;
    - each value names nothing (`geo=EU & providerId=*`): the rule without them.

    Only for two copies or more: with one, the rule could put the file at a site that was not
    meant. Not for a value that may be a provider's id or name with a slip, which the list of
    providers mends, nor for one that reads like a name: the user may have meant a site that does
    not support the space. Not with `\\`: the operand may have kept a site out. As in M-127, the
    rule shown is one that Onedata, asked to evaluate it, matched to storages enough."""
    parts, corrected = _file_id_parts(file_id), _corrected(expression, replicas_num)
    if parts is None or corrected is None or corrected[1] < 2 or "\\" in expression:
        return ""
    if any(_may_be_a_slip(list(providers), value) for value in unknown):
        return ""
    text, copies, _ = corrected
    if all(map(_BLANK.fullmatch, unknown)):
        text = _left_without(text, unknown)
        found = await _matching_storages(file_id, text, config) if _is_plain(text) else None
        lead = f"Without {'it' if len(unknown) == 1 else 'them'}, {text} matches {found} storages "
        lead += "of the space, and the call is:"
    else:
        labels = await _space_labels(parts[1], config) or {}
        having = {
            value: [f"{k}={value}" for k in labels if value in labels[k]] for value in unknown
        }
        having = {v: [x for x in h if _PLAIN_OPERAND.fullmatch(x)] for v, h in having.items()}
        if not all(having.values()):
            return ""
        facts = " ".join(
            f"{value} is the value of {'a label' if len(found_in) == 1 else 'labels'} that "
            f"storages of this space carry: {', '.join(sorted(found_in))}."
            for value, found_in in having.items()
        )
        if any(len(found_in) > 1 for found_in in having.values()):
            return f" {facts}"
        text = _PROVIDER_OPERAND.sub(lambda m: having[m[2]][0] if m[2] in having else m[0], text)
        text = _once(text)
        found = await _matching_storages(file_id, text, config) if _is_plain(text) else None
        lead = f"{facts} With {'it' if len(unknown) == 1 else 'them'}, the call is:"
    if found is None or found < copies:
        return ""
    return f' {lead} expression="{text}", replicas_num={copies}.'


def _not_met(matching: int, replicas: int) -> str:
    """How a refusal opens for a rule that fewer storages match than the copies it asks for."""
    storages = "storage" if matching == 1 else "storages"
    copies = "copy" if replicas == 1 else "copies"
    return (
        f"No QoS requirement was added: its expression matches {matching} {storages} of the "
        f"space, and it asks for {replicas} {copies}."
    )


# How 25.0 counts them: distinct storages, each matched by the whole expression (M-119).
_HOW_COUNTED = (
    "Each copy needs a different storage, and a storage counts only if it matches the whole "
    "expression."
)


async def _refuse_unmet(
    file_id: str, expression: str, replicas: int, matching: int, config: OnedataConfig
) -> None:
    """Refuse a rule that the space's storages, as Onedata counted them, cannot meet (M-182,
    design/61): with the value that is no storage's id or no label, and the corrected call where
    that is certain (`_refuse_unknown_storages`, `_refuse_unknown_labels`); else with how the
    storages are counted and the labels they carry. Always raises."""
    if _STORAGE_OPERAND.search(expression):
        await _refuse_unknown_storages(file_id, expression, replicas, config)
    parts = _file_id_parts(file_id)
    labels = await _space_labels(parts[1], config) if parts else None
    if call := await _name_under_another_key(file_id, expression, replicas, labels, config):
        message = f"{_not_met(matching, replicas)} {call}"
        raise ValueError(bound_message(redact_endpoints(message, config)))
    operands = _label_operands(expression)
    await _refuse_unknown_labels(file_id, expression, operands, replicas, matching, labels, config)
    shown, more = _shown_labels(labels or {}, operands)
    message = f"{_not_met(matching, replicas)} {_HOW_COUNTED}"
    if shown:
        message += f" {_labels_sentence(shown, more)}"
    raise ValueError(bound_message(redact_endpoints(message, config)))


async def _matching_storages(file_id: str, expression: str, config: OnedataConfig) -> int | None:
    """How many of the space's storages the expression matches (`_storages`); None when that
    cannot be told (M-93)."""
    storages = await _storages(file_id, expression, config)
    return None if storages is None else len(storages)


async def _storages(
    file_id: str, expression: str, config: OnedataConfig
) -> dict[str, str | None] | None:
    """The space's storages that the expression matches, id -> name (`_matching`)."""
    storages = await _matching(file_id, expression, config)
    return None if storages is None else {s["id"]: s.get("name") for s in storages}


async def providers_matching(file_id: str, expression: str) -> list[str] | None:
    """The provider of each storage that the expression matches, one entry per storage; None when
    that cannot be told (design/64)."""
    storages = await _matching(file_id, expression, get_oneprovider_config())
    providers = [s.get("providerId") for s in storages or ()]
    known = all(isinstance(p, str) and p for p in providers)
    return providers if storages is not None and known else None


async def _matching(
    file_id: str, expression: str, config: OnedataConfig
) -> list[dict[str, Any]] | None:
    """The space's storages that the expression matches, by Onedata's own
    `evaluate_qos_expression`; None, never an error, when that cannot be told. It is a pure
    evaluation: it gives the same answer before the rule is made as after."""
    parts = _file_id_parts(file_id)
    if parts is None:
        return None
    try:
        # cut off like one status read: a hung evaluation must not hold the call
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
    except Exception:  # noqa: BLE001 - a failed or cut evaluation says nothing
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
        return None  # a storage without a usable id: the count is not known
    return storages


# --- labels no storage carries (design/37) -----------------------------------------------------

# A QoS expression's operands are what its operators and brackets leave between them.
_OPERAND_BREAKS = re.compile(r"[&|\\()]")
# The two keys Onedata sets on every storage itself; every other key is a label an administrator
# set.
_NOT_LABELS = ("providerId", "storageId")
# A number, and a key or a value, as 25.0's scanner reads them (op-worker's
# qos_expression_scanner). Only such a label can be written in an expression, and none holds an
# operator, a quote, a comma or a line break, so only such a label is shown.
_NUMBER = re.compile(r"(?:[0-9]|[1-9][0-9]+)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?")
_WORD_CHAR = r"A-Za-z0-9_.\u00a1-\u1fff"
_WORD = re.compile(f"[{_WORD_CHAR}](?:[{_WORD_CHAR} -]*[{_WORD_CHAR}])?")
LABELS_READ_TIMEOUT_S = 5.0
_LABELS_SHOWN_MAX = 20
_ASKED_SHOWN_MAX = 5
_LABEL_SHOWN_CHARS = 64


def _label_operands(expression: str) -> list[tuple[str, str]]:
    """The `(key, value)` of each `key=value` operand that names a label, read as 25.0's scanner
    does: `%` starts a comment, quotes are skipped, and a key or a value may hold spaces and `-`.
    Comparisons (`<=`), `==` and the keys Onedata sets itself are left out."""
    text = re.sub(r"%.*", " ", expression).replace('"', "")
    operands: list[tuple[str, str]] = []
    for operand in _OPERAND_BREAKS.split(text):
        key, equals, value = operand.partition("=")
        key, value = key.strip(), value.strip()
        if not (equals and key and value) or "=" in value or key[-1] in "<>":
            continue
        if key not in _NOT_LABELS:
            operands.append((key, value))
    return list(dict.fromkeys(operands))


def _written(value: Any) -> str:
    """A label's value as an expression writes it."""
    return value if isinstance(value, str) else json.dumps(value)


def _labels_gri(space_id: str) -> str:
    return f"op_space.{id_segment(space_id, 'space id')}.available_qos_parameters:private"


def _labels_of(resource: Any) -> dict[str, list[Any]] | None:
    """The labels in an `available_qos_parameters` resource, as key -> values (`providerId` and
    `storageId` left out); another shape gives None or raises."""
    labels: dict[str, list[Any]] = {}
    for key, values in resource["qosParameters"].items():
        if key in _NOT_LABELS:
            continue
        strings, numbers = values["stringValues"], values["numberValues"]
        if not (isinstance(strings, list) and isinstance(numbers, list)):
            return None
        found = [*strings, *numbers]
        if not all(v is None or isinstance(v, str | int | float) for v in found):
            return None
        labels[key] = found
    return labels


def _log_unread(error: Exception) -> None:
    # a GraphSyncError's text is safe; of another exception only the type is logged
    reason = error if isinstance(error, graph_sync.GraphSyncError) else type(error).__name__
    logger.debug("the space's storage labels could not be read (%s)", reason)


async def _space_labels(space_id: str, config: OnedataConfig) -> dict[str, list[Any]] | None:
    """The labels the space's storages carry, pooled over them, as key -> values (`providerId`
    and `storageId` left out); None, never an error, when they cannot be read. The whole read,
    one connection, is cut off after `LABELS_READ_TIMEOUT_S`.

    No REST route of 25.0 gives them to a user: this is the `available_qos_parameters` that
    Oneprovider's own GUI reads over Graph Sync, open to any member of the space."""
    try:
        read = graph_sync.get_resource(config, _labels_gri(space_id))
        return _labels_of(await _wait_for(read, LABELS_READ_TIMEOUT_S))
    except Exception as error:  # noqa: BLE001 - closed off, refused, another version: not known
        _log_unread(error)
        return None


def _carried(labels: dict[str, list[Any]], key: str, value: str) -> bool:
    """Whether some storage of the space carries the label. Numbers are compared as numbers
    (`tier=2.0` is the label `tier=2`)."""
    values = labels.get(key, [])
    if value in map(_written, values):
        return True
    if not _NUMBER.fullmatch(value):
        return False
    number = json.loads(value)
    return any(v == number for v in values if type(v) in (int, float))


def _shown_labels(
    labels: dict[str, list[Any]], asked: list[tuple[str, str]]
) -> tuple[list[str], int]:
    """The labels to list and how many are left out. Listed: those an expression can name, of at
    most `_LABEL_SHOWN_CHARS` characters, `_LABELS_SHOWN_MAX` of them. When there are more, those
    with a key or a value the expression asked for are kept first, so that the cut does not drop
    the one that may fit."""
    total, listed = 0, []
    for key, values in labels.items():
        for value in values:
            total += 1
            written = _written(value)
            as_value = _NUMBER if type(value) in (int, float) else _WORD
            label = f"{key}={written}"
            if (
                _WORD.fullmatch(key)
                and as_value.fullmatch(written)
                and label.isprintable()
                and len(label) <= _LABEL_SHOWN_CHARS
            ):
                listed.append((key, written))
    listed.sort()
    if len(listed) > _LABELS_SHOWN_MAX:
        keys = {k.casefold() for k, _ in asked}
        wanted = {v.casefold() for _, v in asked}
        listed.sort(key=lambda kv: kv[0].casefold() not in keys and kv[1].casefold() not in wanted)
    shown = [f"{k}={v}" for k, v in listed[:_LABELS_SHOWN_MAX]]
    return shown, total - len(shown)


async def listed_storage_labels(space_ids: Sequence[str]) -> dict[str, list[str]]:
    """Each space's `storageQosLabels` for list_user_spaces, by space id: the labels its storages
    carry, listed as the refusal lists them (design/37). A space whose labels could not be read
    is left out, and so is one that has labels of which none can be listed: `[]` says that its
    storages carry none. One connection for all the spaces, cut off after
    `LABELS_READ_TIMEOUT_S`, keeping what was answered by then. Never raises."""
    asked: dict[str, str] = {}  # GRI -> space id
    for space_id in space_ids:
        with contextlib.suppress(ValueError):  # an id that cannot stand in a GRI
            asked[_labels_gri(space_id)] = space_id
    if not asked:
        return {}
    found: dict[str, Any] = {}
    try:
        read = graph_sync.read_resources(get_oneprovider_config(), list(asked), found)
        await _wait_for(read, LABELS_READ_TIMEOUT_S)
    except Exception as error:  # noqa: BLE001 - what was answered before it is kept
        _log_unread(error)
    if len(found) < len(asked):
        logger.debug("no storage labels for %d of %d spaces", len(asked) - len(found), len(asked))
    listed: dict[str, list[str]] = {}
    for gri, resource in found.items():
        try:
            labels = _labels_of(resource)
        except Exception as error:  # noqa: BLE001 - this space's answer has another shape
            _log_unread(error)
            continue
        if labels is None:
            continue
        shown, more = _shown_labels(labels, [])
        if shown or not more:
            listed[asked[gri]] = shown
    return listed


def _asked_label(key: str, value: str) -> str:
    """An operand of the caller's expression as echoed: on one line, printable, and cut short."""
    text = "".join(c for c in " ".join(f"{key}={value}".split()) if c.isprintable())
    return text if len(text) <= _LABEL_SHOWN_CHARS else text[:_LABEL_SHOWN_CHARS] + "..."


def _labels_sentence(shown: list[str], more: int) -> str:
    return (
        "The labels its storages carry, as their administrators set them: "
        f"{', '.join(shown)}{f', and {more} more' if more else ''}."
    )


# The words of a label's key that say it names a place: `country`, `providerRegion`, `geo`.
_PLACE_WORDS = frozenset({"area", "continent", "country", "geo", "location", "region", "zone"})


def _names_a_place(key: str) -> bool:
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|[^A-Za-z]+", " ", key).lower().split()
    return not _PLACE_WORDS.isdisjoint(words)


def _as_its_label(
    expression: str, operands: Sequence[tuple[str, str]], labels: dict[str, list[Any]]
) -> tuple[str, list[str]] | None:
    """The expression with each of these operands, which name no label, storage or provider,
    written as the label whose value it has, and those labels; None unless the value of each is,
    in any case of its letters, the value of exactly one label. And unless the key given and the
    label's both name a place, or the key is one that Onedata sets itself: of a user who wants
    `tier=gold` and nothing else, models told of `quality=gold` made that rule (M-150)."""
    its: dict[tuple[str, str], str] = {}
    for operand in operands:
        found = [
            f"{key}={value}"
            for key, values in labels.items()
            for value in values
            if isinstance(value, str) and value.casefold() == operand[1].casefold()
        ]
        if len(found) != 1 or not _PLAIN_OPERAND.fullmatch(found[0]):
            return None
        its_key = found[0].partition("=")[0]
        if operand[0] not in _NOT_LABELS and not (
            _names_a_place(operand[0]) and _names_a_place(its_key)
        ):
            return None
        its[operand] = found[0]

    def written(match: re.Match[str]) -> str:
        key, _, value = match[0].replace('"', "").partition("=")
        return its.get((key.strip(), value.strip()), match[0])

    return _once(_OPERAND.sub(written, expression)), list(dict.fromkeys(its.values()))


async def _can_be_met(file_id: str, expression: str, copies: int, config: OnedataConfig) -> bool:
    """Whether Onedata, asked to evaluate the rule, matched it to storages enough."""
    found = await _matching_storages(file_id, expression, config) if _is_plain(expression) else None
    return found is not None and found >= copies


async def _with_its_label(
    file_id: str,
    expression: str,
    replicas: int,
    operands: Sequence[tuple[str, str]],
    labels: dict[str, list[Any]],
    config: OnedataConfig,
) -> str:
    """What to send instead of a rule with `operands` that name no label or storage, when the
    value of each is the value of one label of the space's storages (`country=EU`, `geo=EU`;
    M-150, M-151, design/47; `_as_its_label`): that label, and the call with it. With a space
    before it; "" where that is not certain. The conditions are `_instead`'s: two copies or more,
    no `\\`, and a rule that Onedata matches to storages enough."""
    if replicas < 2 or "\\" in expression or "%" in expression:
        return ""
    found = _as_its_label(expression, operands, labels)
    if found is None or not await _can_be_met(file_id, found[0], replicas, config):
        return ""
    text, names = found
    fact = f"{names[0]} is the label with that value. With it"
    if len(operands) > 1:
        fact = f"{' and '.join(names)} {'is the label' if len(names) == 1 else 'are the labels'} "
        fact += "with those values. With " + ("it" if len(names) == 1 else "them")
    instead = redact_endpoints(
        f' {fact}, the call is: expression="{text}", replicas_num={replicas}.', config
    )
    return instead if len(instead) <= _INSTEAD_CHARS else ""


async def _input_in_the_rule(
    file_id: str, expression: str, replicas_num: int, config: OnedataConfig
) -> str:
    """The refusal of a rule that holds the tool's own `replicas_num` (M-124), which is never
    sent: with the call without it where M-127 is certain of one (`_corrected_call`). Else, told
    to leave it out, LFM3 sent the same rule up to 39 times, so the refusal lists the labels of
    the space's storages, and then (M-156, design/50):

    - something else is left, and it or the label meant by it is certain (`_rule_beside`): the
      call with that;
    - nothing is left: the call with a place for the label. Which one is not guessed;
    - otherwise the labels alone, and as before when there is none to list."""
    if call := await _corrected_call(file_id, expression, replicas_num, config):
        return bound_message(f"{_NOT_ADDED}{call}")
    parts, corrected = _file_id_parts(file_id), _corrected(expression, replicas_num)
    labels = await _space_labels(parts[1], config) if parts else None
    left, copies = "", 0  # 0: which number of copies is meant is not certain
    if corrected:
        left, copies = corrected[:2]
        # a comma beside it joins it too
        left = _taken_out(re.sub(r"(?<=\0)\s*,|,(?=\s*\0)", "&", left))
    asked = [operand.partition("=")[::2] for operand in _OPERAND.findall(left)]
    shown, more = _shown_labels(labels or {}, [(k.strip(), v.strip()) for k, v in asked])
    if not (parts and labels and shown):
        return _LEAVE_IT_OUT
    fact, call = f"{_REPLICAS_IS_AN_INPUT}.", ""
    if copies and not re.search(r"\w", left):
        fact += " The expression names the storages for the copies, by a label."
        call = " The call is: " + _CALL.format("<the label your task asks for>", copies)
    elif copies:
        unquoted = _without_quotes(left)
        rule = await _rule_beside(file_id, parts[1], unquoted or left, copies, labels, config)
        shown_call = " Corrected, the call is: " + _CALL.format(rule, copies)
        if rule and len(shown_call) <= _INSTEAD_CHARS:
            call = redact_endpoints(shown_call, config)
            if unquoted:
                fact = f"{_REPLICAS_IS_AN_INPUT}, and a value is written without quotes."
    message = (
        f"{_NOT_ADDED}{fact} The labels the storages of the file's space carry are: "
        f"{', '.join(shown)}{f', and {more} more' if more else ''}."
    )
    return bound_message(redact_endpoints(message, config), MAX_ERROR_CHARS - len(call)) + call


async def _rule_beside(
    file_id: str,
    space_id: str,
    expression: str,
    copies: int,
    labels: dict[str, list[Any]],
    config: OnedataConfig,
) -> str | None:
    """The rule meant by what stands beside `replicas_num` in an expression, one that this tool
    takes and Onedata matched to storages enough; None where that is not certain. It is what
    stands there, providers by their ids, or else that with each operand that names nothing
    written as the label with its value (`_as_its_label`), under the conditions of `_instead`: two
    copies or more, no `\\`, and no value that may be a provider's name or id with a slip."""
    providers: list[tuple[str | None, str]] = []
    if _PROVIDER_OPERAND.search(expression):
        providers = await _providers_of_space(space_id) or []
        if not providers:  # not known: which value names one cannot be told
            return None
    text, _, no_provider = _by_id(expression, providers)
    if not no_provider and await _can_be_met(file_id, text, copies, config):
        return text
    if copies < 2 or "\\" in text or any(_may_be_a_slip(providers, v) for v in no_provider):
        return None
    unknown = [("providerId", value) for value in no_provider]
    if stores := [value for _, value in _STORAGE_OPERAND.findall(text)]:
        storages = await _storages(file_id, "anyStorage", config)
        unknown += [("storageId", v) for v in stores if storages and v not in storages]
    unknown += [(k, v) for k, v in _label_operands(text) if not _carried(labels, k, v)]
    found = _as_its_label(text, unknown, labels) if unknown else None
    if found and await _can_be_met(file_id, found[0], copies, config):
        return found[0]
    return None


async def _refuse_unknown_labels(
    file_id: str,
    expression: str,
    operands: list[tuple[str, str]],
    replicas: int,
    matching: int,
    labels: dict[str, list[Any]] | None,
    config: OnedataConfig,
) -> None:
    """Refuse an expression that cannot be met (`matching`, the caller's count) and names a label
    that no storage of the space carries, listing the `labels` they do carry. Nothing is refused
    when the labels cannot be read, when there is none that could be listed, or when every label
    asked for is carried. When the value given is another label's, the refusal says so and shows
    the call with it (`_with_its_label`, M-150)."""
    if not labels:
        return
    unknown = [(k, v) for k, v in operands if not _carried(labels, k, v)]
    shown, more = _shown_labels(labels, unknown)
    if not unknown or not shown:
        return
    if instead := await _with_its_label(file_id, expression, replicas, unknown, labels, config):
        # "matches 0 storages" said first, Gemma E4B told the user it was done (M-150)
        not_labels = " ".join(
            f"'{_asked_label(k, v)}' is not a label of a storage of the file's space."
            for k, v in unknown
        )
        message = f"{_NOT_ADDED}{not_labels} {_labels_sentence(shown, more)}"
        bounded = bound_message(redact_endpoints(message, config), MAX_ERROR_CHARS - len(instead))
        raise ValueError(bounded + instead)
    asked = ", ".join(_asked_label(k, v) for k, v in unknown[:_ASKED_SHOWN_MAX])
    if len(unknown) > _ASKED_SHOWN_MAX:
        asked += f", and {len(unknown) - _ASKED_SHOWN_MAX} more"
    message = (
        f"{_not_met(matching, replicas)} No storage of the space carries {asked}. "
        f"{_labels_sentence(shown, more)}"
    )
    raise ValueError(bound_message(redact_endpoints(message, config)))


# A `storageId=<value>` operand, as `_PROVIDER_OPERAND` reads one of `providerId`.
_STORAGE_OPERAND = re.compile(_PROVIDER_OPERAND.pattern.replace("providerId", "storageId", 1))


async def _refuse_unknown_storages(
    file_id: str, expression: str, replicas: int, config: OnedataConfig
) -> None:
    """Refuse, before any rule is created, an expression that cannot be met (the caller's count)
    and whose `storageId=` holds a value that is the id of no storage of the space (M-151,
    design/47): Onedata makes such a rule, and it stays impossible. The labels the storages carry
    are listed, and the call with the one that has the value where `_with_its_label` is certain.
    Nothing is refused when the space's storages cannot be told."""
    parts = _file_id_parts(file_id)
    values = list(dict.fromkeys(value for _, value in _STORAGE_OPERAND.findall(expression)))
    storages = await _storages(file_id, "anyStorage", config)
    unknown = [value for value in values if storages and value not in storages]
    if parts is None or not unknown:
        return
    message = _NOT_ADDED + " ".join(
        f"{_shown(value)} is not the id of a storage of the file's space." for value in unknown
    )
    asked = [("storageId", value) for value in unknown]
    instead = ""
    if labels := await _space_labels(parts[1], config):
        shown, more = _shown_labels(labels, asked)
        if shown:
            message += f" {_labels_sentence(shown, more)}"
            instead = await _with_its_label(file_id, expression, replicas, asked, labels, config)
    bounded = bound_message(redact_endpoints(message, config), MAX_ERROR_CHARS - len(instead))
    raise ValueError(bounded + instead)


# M-99: the tool reads a new rule's status itself, until it is no longer `pending` or the wait
# ends. A failed read never fails the call: an error would invite a second rule.

# The whole wait, counted from the creation; the env may lower it, never raise it (the
# description says "at most 30 s"). 0 means one read and no waiting.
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
    """How long the wait for a new requirement's status may take; never above 30 s."""
    return wait_from_env(STATUS_WAIT_ENV, STATUS_WAIT_DEFAULT_S, STATUS_WAIT_CAP_S, logger)


def status_note(status: str | None, at: float | None) -> str:
    """What the answer says of the status read: a fact, naming no tool and no step (M-99)."""
    if status is None or at is None:
        return "It was added, so do not add it again. Its status could not be read afterwards."
    if status == PENDING:
        return f"Its status, read {at} s after it was added, is still pending."
    return f"Its status, read {at} s after it was added, is {status}."


async def status_after_creation(
    qos_id: str, created_at: float, spent_s: float = 0.0
) -> dict[str, Any]:
    """Read a new requirement's status until it is no longer `pending` or the wait ends
    (`reads_until`, counted from `created_at`): `{"status", "checked_after_s", "note"}`, with the
    last status read, or nulls when none was. `spent_s`, the time the call already spent on M-93's
    count before the creation, comes off the wait. Never raises (M-99)."""
    try:
        _clean_qos_id(qos_id)
    except ValueError:
        return {"status": None, "checked_after_s": None, "note": status_note(None, None)}
    last: tuple[str, float] | None = None
    async for body, at in reads_until(
        lambda: get_qos_requirement(qos_id),
        start=created_at,
        wait=max(status_wait_s() - spent_s, 0.0),
        every=STATUS_POLL_S,
        timeout=STATUS_READ_TIMEOUT_S,
        clock=_monotonic,
        sleep=_sleep,
        wait_for=_wait_for,
    ):
        status = body.get("status") if isinstance(body, dict) else None
        if isinstance(status, str) and status:
            last = (status, at)
            if status != PENDING:
                break
    status, at = last if last is not None else (None, None)
    return {"status": status, "checked_after_s": at, "note": status_note(status, at)}


# --- a rule whose answer was lost (M-173, design/60) --------------------------------------------


def _as_compared(expression: Any) -> str:
    """An expression without spaces, brackets and quotes. 25.0 gives a stored one back as it read
    it, in brackets of its own and without quotes or spaces (Onedata finding 27); the operands and
    operators stay in the order they were sent in."""
    return re.sub(r"[\s()'\"]+", "", str(expression))


async def _rules_like(rule: dict[str, Any], config: OnedataConfig) -> Any:
    """The ids of the requirements set on the rule's own file with its expression and copies;
    NOT_MADE when every requirement of the file was read and none is one."""
    segment = _file_id_segment(rule["fileId"])
    summary = await request(config, "GET", f"/data/{segment}/qos/summary")
    ids = list(summary["body"]["requirements"])
    found = await asyncio.gather(*map(get_qos_requirement, ids), return_exceptions=True)
    same = [
        qos_id
        for qos_id, record in zip(ids, found, strict=True)
        if isinstance(record, dict)
        and str(record.get("fileId")).lower() == rule["fileId"].lower()  # not an inherited one
        and record.get("replicasNum") == rule["replicasNum"]
        and _as_compared(record.get("expression")) == _as_compared(rule["expression"])
    ]
    if not same and any(not isinstance(record, dict) for record in found):
        return lost_writes.UNKNOWN
    return same or lost_writes.NOT_MADE


async def _add(rule: dict[str, Any], config: OnedataConfig, file: str | None) -> Any:
    """Onedata's answer to `POST /qos_requirements`. Given `file`, the file as the caller named it,
    a lost answer is looked for (`lost_writes`): Onedata takes an identical rule a second time, so
    a call made again would leave two. A rule has no time of its making, so one that is there may
    be an older one; reading the file's rules before each new one was tried, and removed for the
    request it costs every call (M-105, design/31)."""
    patience = lost_writes.patience(file is not None)
    try:
        response = await request(config, "POST", "/qos_requirements", json_body=rule, **patience)
        return response["body"]
    except OnedataApiError as error:
        if file is None or not lost_writes.answer_lost(error):
            raise
        lost = error
    copies = "1 copy" if rule["replicasNum"] == 1 else f"{rule['replicasNum']} copies"
    then = (
        "Do not add it again: a second call could add a second one. Tell the user that it may have "
        "been added."
    )
    if await tool_call.offers("get_file_qos_summary"):
        then = (
            "Do not add it again yet. Call get_file_qos_summary(file_id_or_path="
            f"{lost_writes.quoted(file)}): if it lists {bound_message(rule['expression'], 300)} "
            f"for {copies}, the requirement was added; if not, make this call once more. If that "
            "fails too, tell the user that the requirement may have been added."
        )
    adding = lost_writes.Write(
        nothing="No QoS requirement was added",
        seen="the file had no such requirement",
        what="the QoS requirement was added",
        then=then,
    )
    found = await lost_writes.settle(lost, adding, lambda: _rules_like(rule, config))
    seen = "the requirement is on the file, so do not add it again. "
    if len(found) == 1:
        seen += "If the file already had an identical one, it may be that one."
    else:
        seen += (
            f"There are {len(found)} identical ones: {', '.join(found)}. One of them may be this "
            "call's."
        )
    lost_writes.made(lost, seen)
    return {"qosRequirementId": found[0]}


async def add_qos_requirement(
    file_id_or_path: str,
    expression: str,
    replicas_num: int = 1,
    *,
    check_providers: bool = False,
    copied_id: bool = False,
    state_unmet: bool = False,
    report_status: bool = False,
    look: bool = False,
    memory: SessionMemory | None = None,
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
        check_providers: send a `providerId=<name>` operand with that provider's id, and say so
            in the answer (`read_as`), and refuse one whose value is no provider supporting the
            file's space (`_with_provider_ids`). Off by default: the MCP tool turns it on, the
            readiness tools and the fixtures pass ids they got from Onedata and need no extra
            request.
        copied_id: refuse first an id that Onedata's encoder could not have written
            (`files._require_complete_id`); set by the MCP tool, whose id a model copied.
        state_unmet: refuse, with ValueError and before anything is created, a rule that fewer
            storages match than `replicas_num` (`_refuse_unmet`, M-182, MCP tool only); one whose
            storages cannot be counted is created as without it. It
            also has a rule that Onedata cannot read, or that holds `replicas_num`, refused with
            the corrected call where there is a certain one (`_corrected_call`, M-127;
            `_input_in_the_rule`, M-156). With the small-model gate UnquoteRuleValues on, a rule
            that Onedata cannot read only for the quotes around its values, a label's or a
            provider's, is made without them (M-152, M-157).
        report_status: add the rule's `status`, `checked_after_s` and `note`
            (`status_after_creation`, M-99, MCP tool only).
        look: when the answer to the creation is lost, look whether the rule is there (`_add`,
            M-173, MCP tool only).

    Response: {"qosRequirementId": "<id>"} + Location header.

    On invalid expression: server returns 400 with structured error.
    The error body's `errno`/`error_id`/`description` should be surfaced
    to the agent so it can self-correct (paper §5.4 H_qos_syntax metric).
    """
    if replicas_num < 1:
        raise ValueError("replicas_num must be >= 1")

    config = get_oneprovider_config()
    holds_replicas = state_unmet and _REPLICAS_OPERAND.search(expression) is not None
    try:
        file_id = await _file_id_for(
            file_id_or_path, "add a QoS requirement to", copied_id=copied_id, near=False
        )
    except (OnedataApiError, ValueError):
        if holds_replicas:  # said before what is wrong with the path, as M-124 asks
            raise ValueError(_LEAVE_IT_OUT) from None
        raise
    if state_unmet:  # M-170: first, or `providerId=geo=EU` is refused for a provider named geo
        plain, keys = await _without_key_before(file_id, expression, config)
        call = keys and await _corrected_call(file_id, plain, replicas_num, config, keys=keys)
        if call:
            raise ValueError(bound_message(f"{_NOT_ADDED}{_UNREADABLE}{call}"))
    if holds_replicas:  # M-124: not sent, whatever it is
        raise ValueError(await _input_in_the_rule(file_id, expression, replicas_num, config))
    names: list[str] = []
    if check_providers:
        expression, names = await _with_provider_ids(file_id, expression, replicas_num, config)
    named = {"read_as": read_as(expression, names)} if names else {}
    spent_s = 0.0
    if state_unmet:
        began = _monotonic()
        matching = await _matching_storages(file_id, expression, config)
        if matching is not None and matching < replicas_num:
            await _refuse_unmet(file_id, expression, replicas_num, matching, config)
        named |= await _sites_checked(file_id, expression, replicas_num, memory)
        spent_s = _monotonic() - began
    rule = {"expression": expression, "replicasNum": replicas_num, "fileId": file_id}
    file = file_id_or_path if look else None
    # Taken before it is sent, so that a lost answer and the look for it come off the wait below
    created_at = _monotonic()
    try:
        body = await _add(rule, config, file)
    except OnedataApiError as error:
        if not state_unmet or error.error_id != "invalidQosExpression":
            raise
        plain = _without_quotes(expression)
        found = await _matching_storages(file_id, plain, config) if plain else None
        # quotes around a value were all that Onedata could not read (M-152, M-157)
        only_quotes = plain and found is not None and found >= replicas_num
        if only_quotes and gate_on(UNQUOTE_RULE_VALUES):
            rule["expression"] = plain
            named = await _sites_checked(file_id, plain, replicas_num, memory)
            created_at = _monotonic()
            body = await _add(rule, config, file)
            named["read_as"] = read_as(plain, names, unquoted=replicas_num)
        else:
            if only_quotes:
                call = _UNQUOTED_CALL.format(text=plain, copies=replicas_num)
            else:
                call = await _corrected_call(file_id, expression, replicas_num, config)
            counted = _COPIES_BY_ANOTHER_NAME.sub(r"replicas_num\1", expression)
            if not call and counted != expression and gate_on(CORRECT_COPY_COUNT):
                # M-215: as if the count had the input's own name
                said = await _input_in_the_rule(file_id, counted, replicas_num, config)
                said = said.replace(_REPLICAS_IS_AN_INPUT, _COPIES_ARE_AN_INPUT)
                raise OnedataApiError(said, response=error.response) from error
            message = INVALID_EXPRESSION
            if call:
                message = f"{_NOT_ADDED}Onedata could not read this QoS expression: {call}"
            raise OnedataApiError(bound_message(message), response=error.response) from error
    qos_id = body.get("qosRequirementId") if isinstance(body, dict) else None
    if memory is not None and qos_id:
        now = _monotonic()
        memory.put(_ADDED, file_id, True, now)
    if report_status and isinstance(qos_id, str) and qos_id:
        return {**body, **await status_after_creation(qos_id, created_at, spent_s), **named}
    return {**body, **named} if isinstance(body, dict) else body


async def _sites_checked(
    file_id: str, expression: str, copies: int, memory: SessionMemory | None
) -> dict[str, str]:
    """Before a rule brings data to other sites: the sites that the files' metadata name
    (`named_sites`). What could not be checked, for the answer."""
    if memory is None or not (at := await providers_matching(file_id, expression)):
        return {}
    unchecked = await named_sites.refuse_once(
        file_id, at, memory, done="No QoS requirement was added", copies=copies
    )
    return {"sites_not_checked": unchecked} if unchecked else {}


async def get_qos_requirement(qos_id: str, *, copied_id: bool = False) -> dict[str, Any]:
    """Return detailed information about a single QoS requirement.

    `copied_id` (the MCP tool): a not-found for an id cut short says what it lacks (M-108).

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
        if copied_id and _status_of(error) == 404 and error.error_id == "notFound":
            hint = f"No QoS requirement has the id {_shown(qos_id)} now. {_WHERE_IDS_ARE}"
            if fact := cut_key_fact(qos_id):
                hint = f"No QoS requirement has the id {_shown(qos_id)}. {fact}"
                hint += f" {_COPY_QOS_ID_AGAIN}"
            message = bound_message(redact_endpoints(f"{hint} [{error}]", config))
            raise OnedataApiError(message, response=error.response) from error
        raise
    return response["body"]


# M-108: get_transfer's words for a transfer id (M-68).
_COPY_QOS_ID_AGAIN = "Copy the id exactly as it was given to you or as an earlier answer showed it."


# Where a caller finds a valid id, for the errors below. A model that passed a path, a file id
# or a stale id needs to know where the current ids are. The text names no tool: the tool that
# shows a file's QoS summary may not be offered alongside this one.
_WHERE_IDS_ARE = (
    "A file's current QoS requirement ids are the keys of `requirements` in its QoS summary."
)
# Behind a removal's "no such id", in place of `_WHERE_IDS_ARE`. The refusal has looked at no file,
# so it claims nothing about one: told "where that lists none, ... there is nothing to remove", a
# small model dropped the condition and reported a standing rule gone (M-252).
_NOT_WHETHER_SET = (
    "That does not say whether a rule is set. The ids are the keys of `requirements` in the QoS "
    "summary of the file or directory: read that first."
)
# After a removal that is not confirmed. "Check the provider" stood here: no caller can (M-176).
_STILL_LISTED = "While this id is among them, the requirement is still there."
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
            f"removal is not confirmed and QoS requirement {shown} may still exist. "
            f"{_WHERE_IDS_ARE} {_STILL_LISTED}"
        )
    if status == 403 or (client_error and forbidden):
        return (
            f"Not allowed to remove QoS requirement {shown}: the token may lack the privilege to "
            "manage QoS in the space this requirement belongs to (space_manage_qos), or be "
            "read-only. Calling again with this id will not help: tell the user that the privilege "
            "is missing. An administrator of the space can give it. A requirement in a space where "
            "the token has it is not affected."
        )
    if client_error and not_found:
        return f"No QoS requirement with id {shown} exists now. {_NOT_WHETHER_SET}"
    if status == 404:
        return (
            "Onedata answered 404 without saying the requirement is missing, so the removal is not "
            f"confirmed. Check the id. {_WHERE_IDS_ARE} {_STILL_LISTED}"
        )
    if status == 400:
        return (
            "Onedata answered 400 without saying the requirement is missing; check that "
            f"{shown} is a QoS requirement id (a file id is not one). {_WHERE_IDS_ARE}"
        )
    if status is not None and status >= 500 and not_found:
        return (
            f"Onedata answered {status} and mentioned a missing item; that does not show that "
            f"the requirement is gone, so the removal is not confirmed. {_WHERE_IDS_ARE} "
            f"{_STILL_LISTED}"
        )
    return None


async def _removal_after_lost_answer(
    error: OnedataApiError, qos_id: str, send: lost_writes.Step
) -> dict[str, Any] | None:
    """None when the requirement is gone, the answer when the removal was made once more; else the
    error that says what was found."""

    async def gone() -> Any:
        try:
            await get_qos_requirement(qos_id)
        except OnedataApiError as e:
            if _status_of(e) in (400, 404) and (e.error_id == "notFound" or e.errno == "enoent"):
                return True
            raise
        return lost_writes.NOT_MADE

    shown = _shown(qos_id)
    removing = lost_writes.Write(
        nothing="Nothing was removed",
        seen=f"QoS requirement {shown} was there",
        what=f"QoS requirement {shown} was removed",
        then='Make the same call once more: "No QoS requirement with id … exists now" then means '
        "that it is gone.",
    )
    found = await lost_writes.settle(error, removing, gone, send)
    if isinstance(found, lost_writes.Repeated):
        return found.answer
    lost_writes.made(error, f"QoS requirement {shown} does not exist now: it is removed.")
    return None


_ADDED = Step("a rule was added")  # the memory's kind, by file: it lets a removal through
ADDED_LOOK_S = 20.0  # to find one of them under a directory, so that the call is answered in time


async def refuse_what_stays(path: str | None, said: str, memory: SessionMemory | None) -> None:
    """Refuse to remove a directory's rule while the user's words name something that has to stay
    protected (design/69), until the session has added a rule on something under that directory:
    what stays may then have its own. Without a session's memory the added rule could not be seen
    by the call after it, and nothing is refused."""
    text = said.strip()
    words = set(re.findall(r"\w+", text.lower()))
    if memory is None or not words or _says_nothing_stays(text.lower(), words):
        return
    # the last rules added are the likeliest to be under this directory
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(ADDED_LOOK_S):
            for file_id in reversed(memory.live(_ADDED, _monotonic())):
                with contextlib.suppress(Exception):
                    entry = await get_file_attributes(file_id, attributes=("path",))
                    if path and str(entry.get("path")).startswith(f"{path.rstrip('/')}/"):
                        return
    own = ""
    if await tool_call.offers("add_file_qos_requirement"):  # named only where it is offered
        own = (
            " Or give each file that has to stay protected a requirement of its own first, with "
            "add_file_qos_requirement; then this call removes the directory's."
        )
    raise ValueError(
        f"Nothing was removed: this requirement is set on the directory {path or ''}, covers "
        f"everything in it and cannot be taken off one file alone, and the user wants this to stay "
        f"protected: {json.dumps(text, ensure_ascii=False)}. Tell the user so.{own}"
    )


# Words that say that nothing has to stay: one of the first, and beside it only the others.
_NOTHING = frozenset(("nothing", "none", "nic", "niczego", "żaden", "żadne", "żadna"))
# "No" says it alone, beside those, or before what there is none of. In "No, all files must stay
# protected" it is an answer, and something stays.
_NO_FILES = re.compile(r"\bno (?:(?:more|other) )?(?:files?|plik\w*)\b")
_BESIDE_NOTHING = frozenset(
    """
a all any at be chronione chroniony file files has have is kept more muszą musi need needs nie not
of plik pliki plików protected remain stay the there to must zostać
""".split()  # noqa: SIM905
)


# Whole sentences that deny every need to keep, in these words and no others: "at both sites" and
# "any more" narrow nothing. Words are a poor thing to parse (design/69), so whatever else holds a
# negation is left as naming something that stays: a wrong refusal costs a call, a wrong removal
# can cost data.
_NO_NEED = re.compile(
    r"(?:no,? )?(?:nothing (?:has|needs) to|no (?:files?|data) (?:has|have|needs?) to)"
    r" (?:be kept|be protected|stay(?: protected)?|remain(?: protected)?)"
    r"(?: anywhere| (?:at|on) (?:both|either) (?:sites?|storages?|providers?))?"
    r"(?: any ?more| any longer)?[.!]?"
)


def _says_nothing_stays(text: str, words: set[str]) -> bool:
    """Whether the words, lower case, say that nothing has to stay protected."""
    if words <= _NOTHING | {"no"} or _NO_NEED.fullmatch(text):
        return True
    said = words & _NOTHING or _NO_FILES.search(text)
    return bool(said) and words <= _NOTHING | _BESIDE_NOTHING | {"no"}


# --- a path in the id's place (M-252) -------------------------------------------------------------
#
# Told to remove a rule that the user spoke of and the file does not have, a small model put the
# file's path where the id belongs, as it is or behind made-up words. Told only that this is no id,
# it went on to free a site's copy. So the server looks at the path, and says what it found where
# that is nothing. It names no id: a directory's rule has to be read before it goes.

_LOOKED_PATH_MAX = 1024  # a longer value is not looked at
# Behind these a path begins at the "/" that follows ("placement_rule_for_/s/d/f"); behind a
# letter or a digit the whole value is a path without its leading "/" ("s/d/f"), and read as that
# alone: its end might be another space's file.
_BEFORE_A_PATH = "_ :=\"'`(>"


def _path_in(value: str) -> str | None:
    """The path that `value` holds as it stands; nothing trimmed, no name guessed."""
    text = value.strip()
    if "/" not in text or len(text) > _LOOKED_PATH_MAX or not text.isprintable():
        return None
    start = text.index("/")
    path = text[start:] if start == 0 or text[start - 1] in _BEFORE_A_PATH else f"/{text}"
    parts = path[1:].split("/")
    return path if len(parts) >= 2 and not {"", ".", ".."} & set(parts) else None


async def no_rule_at_the_path(qos_id: str, memory: SessionMemory | None) -> str | None:
    """The refusal of a removal whose `qos_id` holds the path of a file or directory that no
    requirement applies to; None where that cannot be said, or is not so: the refusal of the value
    then stands. Two requests at most, the file's id and its attributes."""
    path = _path_in(qos_id)
    if path is None:
        return None
    try:
        found = await request(
            get_oneprovider_config(), "POST", f"/lookup-file-id/{quote(path, safe='')}"
        )
        file_id = found["body"]["fileId"]
        if memory is not None and memory.get(_ADDED, file_id, _monotonic()):
            return None  # this session has just added a rule there
        asked = ("type", "effQosInheritancePath", "hardlinkCount")
        entry = await get_file_attributes(file_id, attributes=asked)
        kind, ruled, links = (entry[name] for name in asked)
    except Exception:  # noqa: BLE001 - not looked: nothing is said of the file
        return None
    # another name of a file may stand under a directory with a rule
    if ruled != "none" or kind not in ("REG", "DIR") or (kind == "REG" and links != 1):
        return None
    what = "file" if kind == "REG" else "directory"
    inside = " Files in it may have rules of their own." if kind == "DIR" else ""
    return (
        f"Nothing was removed: qos_id {_shown(qos_id)} is not a QoS requirement id. It holds the "
        f"path {path!r}, and the server has just looked there: no QoS requirement applies to this "
        f"{what}, neither set on it nor on a directory above it. There is no rule to remove: tell "
        f"the user so.{inside}"
    )


async def remove_qos_requirement(qos_id: str, *, look: bool = False) -> None:
    """Remove a QoS requirement. Returns None on success (HTTP 204). `look`: after a lost answer,
    look whether it is gone (the MCP tool's).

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

    async def send() -> dict[str, Any]:
        return await request(config, "DELETE", path, **lost_writes.patience(look))

    try:
        response = await send()
    except OnedataApiError as error:
        if look and lost_writes.answer_lost(error):
            response = await _removal_after_lost_answer(error, qos_id, send)
            if response is None:
                return
        else:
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
            f"{accepted}, so QoS requirement {_shown(qos_id)} may still exist. {_WHERE_IDS_ARE} "
            f"{_STILL_LISTED} [{failure}]"
        )
        raise OnedataApiError(
            bound_message(redact_endpoints(message, config)),
            response={"status_code": status, "body": None},
        )
