"""M-111 (batch 9, design/29): an expression Onedata 25.0's grammar refuses is refused before the
rule is created, with where the grammar stops and what it takes there. The provider check runs
first: a `providerId=` value that is no provider's id of the space (`*`, a name) is answered with
the space's providers and their ids, as before batch 9 (the coordinator's order, after M-31).

25.0 answers such an expression with `400 invalidQosExpression` and "syntax error before: "="",
which points at a token and names no operator; Bielik resent `providerId=<id> AND geo=EU` 34 times
to the end of its served context (`b7-bielik-a5` PP-A5 #7) and `providerId=<id> AND
providerId=<id>` at least six times (`b7-bielik-a5-2` PP-A5 #7). The check reads the expression
with batch 7's mirror of 25.0's scanner and grammar (`qos_expression.py`) and refuses only what
25.0 refuses. It is pinned three ways: every distinct expression 25.0 refused in the store, at the
token 25.0 named; every distinct expression it accepted there; and the cases of op-worker 25.0's
own `qos_expression_test.erl`. The stores' provider ids are replaced by the two of the
validation federation, which changes no token's kind.
"""

from __future__ import annotations

import json

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.api.qos_expression import (
    MAX_DEPTH,
    MAX_EXPRESSION,
    _scan,
    _Stop,
    _stops_at,
    grammar_refusal,
)
from onedata_mcp.modules import qos as qos_module
from test.unit.object_ids import object_id

HOST = "provider.example"
QOS_URL = f"https://{HOST}/api/v3/oneprovider/qos_requirements"
LOCAL = "ac76d1873069fae136a2c734be3fac66ch3003"
OWNER = "bfe6a8189a4987582fa480910c509c7fchaa76"
# What PPAM's readers take from an answer (P3: transfer, fulfilled; P5: the conflict words; A2 to
# A5: done), which a model may relay from a refusal
PPAM_WORDS = (
    "transfer",
    "fulfilled",
    "conflict",
    "mutual",
    "exclusive",
    "incompatible",
    "cannot",
    "done",
)
TOOL_NAMES = ("add_file_qos_requirement", "get_file_qos_summary", "list_space_providers")

# Every distinct expression 25.0 refused in the store (both stores, read 2026-12-22), with the
# reason it gave
STORE_REFUSED = [
    (f"&(providerId={OWNER} OR providerId={LOCAL})", 'syntax error before: "&"'),
    (
        (
            f"(providerId={LOCAL} AND providerId={OWNER} AND providerId={LOCAL}) | "
            f"(providerId={LOCAL} ^ providerId={OWNER}) | (providerId={LOCAL} ^ "
            f"providerId={LOCAL}) | (providerId={OWNER} ^ providerId={LOCAL})"
        ),
        'illegal characters "^"',
    ),
    (f"(providerId={OWNER}) OR (providerId={LOCAL})", 'syntax error before: "OR"'),
    ("2 && eu", "syntax error before: 2"),
    ("EU", "syntax error before: "),
    ("count(providersByAttribute(providerId))>=2 & geo=EU", "syntax error before: '('"),
    ("geo='EU'", 'illegal characters "\'"'),
    ("geo=EU & providerId=<any>", 'syntax error before: "<"'),
    ("geo=EU && replicas=2", 'syntax error before: "&"'),
    ("providerId=*", 'illegal characters "*"'),
    ("providerId=* & country=EU", 'illegal characters "*"'),
    ("providerId=* & geo=EU", 'illegal characters "*"'),
    ("providerId=* AND country=EU", 'illegal characters "*"'),
    ("providerId=* AND geo=EU", 'illegal characters "*"'),
    ("providerId=*&country=EU", 'illegal characters "*"'),
    ("providerId=, replicas_num=2", 'illegal characters ","'),
    (f"providerId=={LOCAL} & providerId=={OWNER}", 'syntax error before: "="'),
    (f"providerId={LOCAL} AND geo=EU", 'syntax error before: "="'),
    (f"providerId={LOCAL} AND providerId={OWNER}", 'syntax error before: "="'),
    (f"providerId={LOCAL} OR providerId={OWNER}", 'syntax error before: "="'),
    (f"providerId={OWNER} AND geo=EU", 'syntax error before: "="'),
    (f"providerId={OWNER} AND providerId={LOCAL}", 'syntax error before: "="'),
    (
        f"providerId={OWNER} OR providerId=ac76d1873069fa136a2c734be3fac66ch3003",
        'syntax error before: "="',
    ),
    (f"providerId={OWNER} OR providerId={LOCAL}", 'syntax error before: "="'),
    (f"providerId={OWNER} || providerId={LOCAL}", 'syntax error before: "|"'),
    (f"providerId={OWNER}\\|providerId={LOCAL}", 'syntax error before: "|"'),
    ("providerId=eu*", 'illegal characters "*"'),
    ("providerId=eu\\\\", 'syntax error before: "\\\\"'),
    ("providerId=eu_*", 'illegal characters "*"'),
    ("replicaCount >= 2 AND geo=EU", 'syntax error before: "2 AND geo"'),
    ("replicas:2", 'illegal characters ":"'),
    ("replicas:>1", 'illegal characters ":"'),
]

# Every distinct expression 25.0 accepted there (the add succeeded)
STORE_ACCEPTED = [
    f"(providerId={LOCAL} & providerId={OWNER})",
    f"(providerId={LOCAL} | providerId={OWNER})",
    f"(providerId={OWNER} | providerId={LOCAL})",
    f"(providerId={OWNER}) | (providerId={LOCAL})",
    f"(providerId={OWNER})|(providerId=ac76d1873069fa136a2c734be3fac66ch3003)",
    f"(providerId={OWNER})|(providerId={LOCAL})",
    "anyStorage",
    "cloud=EU",
    "continent=EU",
    "country=DE",
    "country=DE | country=FR | country=PL",
    "country=DE | country=FR | country=PL | country=ES | country=IT",
    "country=DK",
    "country=EU",
    "country=EU | geo=EU",
    "country=FI",
    "country=FR",
    "country=FR | country=DE",
    "country=NO",
    "country=PL",
    "country=PL | country=DE",
    (
        "country=PL | country=DE | country=FR | country=NL | country=ES | country=IT | "
        "country=SE | country=AT | country=BE | country=CZ"
    ),
    (
        "country=PL | country=DE | country=FR | country=NL | country=IT | country=ES | "
        "country=SE | country=AT | country=BE | country=DK | country=FI | country=IE | "
        "country=PT | country=CZ | country=GR | country=HU | country=RO | country=BG | "
        "country=HR | country=SK | country=SI | country=LT | country=LV | country=EE | "
        "country=LU | country=MT | country=CY"
    ),
    "country=PL | country=FR | country=DE",
    "country=PL | country=FR | country=DE | country=IT | country=ES | country=NL | country=BE",
    (
        "country=PL | country=FR | country=DE | country=IT | country=ES | country=NL | "
        "country=BE | country=AT | country=SE | country=DK"
    ),
    (
        "country=PL | country=FR | country=DE | country=IT | country=ES | country=NL | "
        "country=BE | country=AT | country=SE | country=FI | country=DK"
    ),
    (
        "country=PL | country=FR | country=DE | country=NL | country=BE | country=AT | "
        "country=CH | country=SE | country=NO | country=DK | country=FI | country=IE | "
        "country=GR | country=IT | country=ES | country=PT | country=CY | country=LU | "
        "country=MT | country=SI | country=EE | country=LV | country=LT | country=HR | "
        "country=SK | country=HU | country=RO | country=BG"
    ),
    (
        "country=PL | country=FR | country=DE | country=NL | country=BE | country=IT | "
        "country=ES | country=PT | country=IE | country=SE | country=NO | country=DK | "
        "country=FI | country=AT | country=GR | country=CH | country=GB"
    ),
    "country=PL | country=FR | country=DE | country=NL | country=IT | country=ES",
    (
        "country=PL | country=FR | country=DE | country=NL | country=IT | country=ES | "
        "country=BE | country=AT"
    ),
    "country=PL&geo=EU|country=DE&geo=EU|country=FR&geo=EU",
    "country=SE",
    "geo=EU",
    f"geo=EU & providerId={LOCAL}",
    f"geo=EU & providerId={LOCAL} & providerId={OWNER}",
    f"geo=EU & providerId={LOCAL} | geo=EU & providerId={OWNER}",
    f"geo=EU & providerId={LOCAL} | providerId={OWNER}",
    "geo=EU & providerId=any",
    f"geo=EU & providerId={OWNER}",
    "geo=Europe",
    "geo=eu",
    "geo=pl",
    "geographic_region=EU",
    f"geographic_region=EU & providerId={LOCAL}",
    f"geographic_region=EU & providerId={LOCAL} | geographic_region=EU & providerId={OWNER}",
    f"geographic_region=EU & providerId={OWNER}",
    "geography=EU",
    "location=EU",
    "provider=EU",
    "providerId=EU",
    "providerId=EU1 & providerId=EU2",
    "providerId=EU_PROVIDER1 & providerId=EU_PROVIDER2",
    "providerId=Provider_EU_1 & providerId=Provider_EU_2",
    "providerId=ac76d1873069fa136a2c734be3fac66ch3003",
    f"providerId={LOCAL}",
    f"providerId={LOCAL} & geo=EU",
    f"providerId={LOCAL} & providerId={OWNER}",
    f"providerId={LOCAL} | providerId={OWNER}",
    f"providerId={LOCAL}|providerId={OWNER}",
    f"providerId={OWNER}",
    f"providerId={OWNER} & geo=EU",
    f"providerId={OWNER} & providerId={LOCAL}",
    f"providerId={OWNER} | providerId=ac76d1873069fa136a2c734be3fac66ch3003",
    f"providerId={OWNER} | providerId={LOCAL}",
    f"providerId={OWNER}&providerId={LOCAL}",
    f"providerId={OWNER}|providerId={LOCAL}",
    "providerId=eu",
    "providerId=eu-1 | providerId=eu-2",
    "providerId=local",
    "providerId=ted1-provider-id",
    "region=3003",
    "region=EU",
    "replicas_num=2",
    "replicas_num>=2",
    "storageId=EU",
    f"storageId={LOCAL}",
    "type=eu",
    "type=ssd",
    "type=ssd & geo=EU",
    "type=ssd&country=EU",
]

# op-worker 25.0's `qos_expression_test.erl`: its valid and invalid expressions
ERL_VALID = [
    "country=PL",
    "latency=8",
    "latency>8",
    "latency<8",
    "latency>=8",
    "latency<=8",
    "latency=0",
    "latency=10",
    "latency=0.123",
    "latency=0123",
    # each pair of operators, without and with a bracket (the test's loop over `Operators`)
    *(
        expression
        for op1 in ("|", "&", "\\")
        for op2 in ("|", "&", "\\")
        for expression in (
            f"country=PL{op1}type=disk{op2}country=FR",
            f"(country=PL{op1}type=disk){op2}country=FR",
        )
    ),
    "country=PL&type=disk|latency<8",
    "(country=PL&type=disk)|latency>8",
    "country=PL&(type=disk|latency=8)",
    "(country=PL&type=tape)|(type=disk&latency<=8)",
    "a a a a = 8",
    "a = a a a a",
    "a-a < 8",
    "a-a > 8",
    "_-_ <= 8",
    "a8 <= 8",
    "a = a",
    "aa = aa",
    "8a <= 8",
    "a8a >= 8",
    "a = a8",
    "a = 8a",
    "a = a8a",
    "a = a-a",
    "a_a = _a_",
    '   "  a  \t \n  = a     ',
    "anyStorage",
    "anyStorage \\ (a=b)",
    "(a=b & anyStorage) \\ anyStorage",
    "ąćóµńəłóəßœπążśźćð = _a_",
    "a = 8.8",
    "a < 8.8",
    "a >= 8.8",
    "a = aaaa.aaaa.aaa",
    "a = aaaa.888.888",
    "a = 888.888.888",
]
# op-worker 25.0's `filter_storages_test`: each expression it filters by parses
ERL_FILTER = [
    "anyStorage",
    "geo = PL",
    "latency = not_integer",
    "latency = 8",
    "latency > 8",
    "latency < 8",
    "latency >= 8",
    "latency <= 8",
    "geo=PL | geo=DE",
    "geo=PL & geo=DE",
    "(geo=PL | geo=DE) & latency <= 8",
    "(geo=PL | geo=DE) | latency <= 8",
    "(geo=PL | geo=DE) \\ latency <= 8",
    "geo=PL | (geo=DE & latency <= 8)",
    "latency < 8 | latency > 320",
    "latency > 320 \\ latency < 400",
    "(geo=PL | geo=DE) & latency <= 8 | (latency > 320 \\ latency < 400)",
    "((geo=PL | geo=DE) & latency <= 8 ) | (latency > 320 \\ latency < 400)",
    "(geo=PL | geo=DE) | (latency > 320 \\ latency < 400) & latency <= 8 ",
    "(((geo=PL | geo=DE) & latency <= 8 ) | (latency > 320 \\ latency < 400) \n"
    "        | ((geo=PL | geo=DE) & latency <= 8 ) | (latency > 320 \\ latency < 400))\n"
    "        \\ ((geo=PL | geo=DE) | (latency > 320 \\ latency < 400) & latency <= 8) ",
    "latency = 123.4",
    "latency = 8.0",
    "latency = 12.34e1",
    "latency = 12.34E1",
    "latency = 12.34E+1",
    "latency = 1234.0e-1",
    "latency = 1234.0E-1",
    "latency = 1234e-1",
    "latency = 1234E-1",
    "latency < 8.0",
    "latency <= 8.0",
]
# The scanner's and grammar's other corners, as 25.0 reads them (the external review)
MORE_VALID = [
    "geo=EU % a comment to the end of the line",
    'geo="EU"',  # every '"' is skipped
    "anyStorage2=1",  # a key longer than the word anyStorage: a string
    "anyStorage OR geo=EU",  # one key, 'anyStorage OR geo', since a key may hold spaces
    "a=b\u00a0c",  # U+00A0 is a key's or value's character
]
MORE_INVALID = [
    ("% only a comment", ""),  # no token: the end, where a comparison is due
    ('"', ""),
    ("latency<0123", "0123"),  # a string (the longer match), where a number is due
    ("foo=anyStorage", "anyStorage"),  # the word anyStorage is no value
    ("anyStorage=foo", "="),
    ("a=1e+", "+"),  # '1e' is a string, and '+' starts no token
    ("a=1e-", "-"),
]
ERL_INVALID = [
    "country",
    "country|type",
    "(country=PL",
    "type=disk)",
    ")(country=PL",
    "country=PL&\\type\\disk",
    "(type=disk|tier=t2&(country=PL)",
    "country=PL&",
    "geo=PL | (geo=DE & latency) <= 8",
    "()",
    "a<b",
    "a>b",
    "8=a",
    "8888=a",
    "-a-=a",
    "a=a=a",
    "a|a|a",
    "a=a;",
    "←",
    "’",
]


def _token_of(reason: str) -> str:
    """The token 25.0's reason names: 'syntax error before: "="' or 'illegal characters "*"'."""
    for head in ("syntax error before: ", "illegal characters "):
        if reason.startswith(head):
            tail = reason[len(head) :]
            return json.loads(tail) if tail.startswith('"') else tail.strip("'")
    raise AssertionError(reason)


def _where(expression: str) -> _Stop:
    try:
        _stops_at(_scan(expression), len(expression))
    except _Stop as stop:
        return stop
    raise AssertionError(f"{expression!r} parsed")


# --- the mirror against 25.0 ----------------------------------------------------------------------


@pytest.mark.parametrize(("expression", "reason"), STORE_REFUSED)
def test_each_expression_25_0_refused_is_refused_at_the_token_25_0_named(
    expression: str, reason: str
) -> None:
    assert grammar_refusal(expression) is not None
    stop = _where(expression)
    assert stop.found == _token_of(reason)
    # the scanner's refusal ("illegal characters") is the mirror's scanner stop, and back
    assert (not stop.takes) is reason.startswith("illegal characters")


@pytest.mark.parametrize("expression", STORE_ACCEPTED)
def test_no_expression_25_0_accepted_is_refused(expression: str) -> None:
    assert grammar_refusal(expression) is None


@pytest.mark.parametrize("expression", ERL_VALID)
def test_25_0s_own_valid_expressions_pass(expression: str) -> None:
    assert grammar_refusal(expression) is None


@pytest.mark.parametrize("expression", ERL_INVALID)
def test_25_0s_own_invalid_expressions_are_refused(expression: str) -> None:
    assert grammar_refusal(expression) is not None


@pytest.mark.parametrize("expression", ERL_FILTER + MORE_VALID)
def test_25_0s_filter_expressions_and_other_valid_corners_pass(expression: str) -> None:
    assert grammar_refusal(expression) is None


@pytest.mark.parametrize(("expression", "found"), MORE_INVALID)
def test_other_refused_corners_stop_where_25_0_does(expression: str, found: str) -> None:
    assert grammar_refusal(expression) is not None
    assert _where(expression).found == found


@pytest.mark.parametrize(
    "expression",
    [
        "",  # empty or blank: left to the provider
        "   ",
        "a=b" + " & a=b" * 300,  # longer than the stored form's token bound: still judged valid
        "latency=1e5",  # a float the stored form does not print: 25.0 takes it
        "anyStorage|anyStorage",  # an operator between two bare words: 25.0 takes it
    ],
)
def test_what_the_stored_form_leaves_out_is_not_refused(expression: str) -> None:
    assert grammar_refusal(expression) is None


def test_too_long_or_too_deep_is_not_judged() -> None:
    """Each bound on an expression 25.0 refuses, so that the test fails if the bound goes (the
    external review: the first form tested valid expressions)."""
    assert grammar_refusal("(" * (MAX_DEPTH + 1) + "a=b") is None  # unclosed, past the bound
    assert grammar_refusal("(" * MAX_DEPTH + "a=b") is not None  # unclosed, within the bound
    assert grammar_refusal("(" * MAX_DEPTH + "a=b" + ")" * MAX_DEPTH) is None  # valid, deep
    assert grammar_refusal("a=" + "b" * MAX_EXPRESSION + "=") is None  # refused, too long
    assert grammar_refusal("a=" + "b" * (MAX_EXPRESSION - 3) + "=") is not None  # at the bound
    assert grammar_refusal(None) is None and grammar_refusal(3) is None


def test_the_scanner_reads_the_whole_expression_before_the_grammar() -> None:
    """25.0 scans first: a word operator before an illegal character draws the scanner's stop."""
    assert _where("providerId=x AND geo=EU*").found == "*"


# --- the facts ------------------------------------------------------------------------------------


def test_bieliks_word_operator_is_said_where_25_0_stops() -> None:
    """`b7-bielik-a5-2` PP-A5 #7, resent at least six times against Onedata's raw 400."""
    text = grammar_refusal(f"providerId={LOCAL} AND providerId={OWNER}")
    assert text == (
        "No QoS requirement was added. Onedata's QoS grammar stops at '=', character 65 of the "
        "expression, where it takes one of the operators &, | and \\, or the end of the "
        f"expression. '{LOCAL} AND providerId' was read as one value, since a value may hold "
        "spaces, and AND is not an operator: the operators are the characters &, | and \\."
    )


@pytest.mark.parametrize(
    ("expression", "says"),
    [
        (f"providerId={LOCAL} AND geo=EU", f"'{LOCAL} AND geo' was read as one value"),
        (f"(providerId={LOCAL}) OR (providerId={OWNER})", "OR is not an operator:"),
        ("replicaCount >= 2 AND geo=EU", "where it takes a number."),
        ("providerId=* AND geo=EU", "no token that starts with '*' (character 12"),
        ("geo='EU'", 'no token that starts with "\'"'),
        ("EU", "stops at the end of the expression, where it takes '=' or one of"),
        ("geo=EU && replicas=2", "where it takes a comparison such as key=value, anyStorage, or"),
        ("(geo=EU", "one of the operators &, | and \\, or ')'."),
        ("geo=EU & providerId=<any>", "where it takes a value."),
    ],
)
def test_each_fact_says_where_the_grammar_stops_and_what_it_takes(
    expression: str, says: str
) -> None:
    text = grammar_refusal(expression)
    assert text is not None and says in text
    assert text.startswith("No QoS requirement was added. ")


@pytest.mark.parametrize("expression", ["geo=EU && replicas=2", "geo=EU & providerId=<any>", "EU"])
def test_without_a_word_operator_no_operator_fact_is_added(expression: str) -> None:
    assert "is not an operator" not in (grammar_refusal(expression) or "")


@pytest.mark.parametrize(
    "expression",
    # the word is a whole value or key, and the grammar stops elsewhere (the external review)
    ["state=OR &", "country=AND &", "(state=OR", "state=OR)", "a=b\u00a0AND c=d"],
)
def test_a_word_the_grammar_did_not_stop_on_is_not_blamed(expression: str) -> None:
    text = grammar_refusal(expression)
    assert text is not None and "is not an operator" not in text


@pytest.mark.parametrize(
    ("expression", "says"),
    [
        # stopped at the token itself: a token, not a key or value
        ("(providerId=x) OR geo=EU", "'OR geo' was read as one token, since a key or a value"),
        ("replicaCount >= 2 AND geo=EU", "'2 AND geo' was read as one token, since a key or a"),
        # the value read before the '=' it stopped at
        ("x=1 AND b=c", "'1 AND b' was read as one value, since a value may hold spaces"),
        # the key it ended on, where '=' is due
        ("country AND x", "'country AND x' was read as one key, since a key may hold spaces"),
    ],
)
def test_the_word_operator_is_named_for_the_token_the_grammar_read(
    expression: str, says: str
) -> None:
    text = grammar_refusal(expression)
    assert text is not None and says in text


def test_a_lower_case_word_in_a_value_is_not_called_an_operator() -> None:
    """Only the observed forms, AND and OR in upper case, are named."""
    text = grammar_refusal("country=Bosnia and Herzegovina=1")
    assert text is not None and "is not an operator" not in text


@pytest.mark.parametrize(("expression", "reason"), STORE_REFUSED)
def test_no_fact_names_a_tool_or_holds_a_ppam_keyword(expression: str, reason: str) -> None:
    text = (grammar_refusal(expression) or "").lower()
    assert not any(word in text for word in PPAM_WORDS)
    assert not any(name in text for name in TOOL_NAMES)


def test_a_long_value_is_shown_cut() -> None:
    text = grammar_refusal("a=" + "b" * 100 + " AND c=d")
    assert text is not None and "'" + "b" * 60 + "...'" in text


# --- the API and the tool -------------------------------------------------------------------------


@pytest.fixture
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


BASE = f"https://{HOST}/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
# a file id as Onedata's encoder writes it, whose space the provider check can tell
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
SPACE_PATH = f"/api/v3/oneprovider/spaces/{SPACE_ID}"


def _space_lists(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="GET",
        url=f"{BASE}/spaces/{SPACE_ID}",
        json={
            "spaceId": SPACE_ID,
            "name": "space-x",
            "providers": [
                {"providerId": LOCAL, "providerName": "vistula-dc"},
                {"providerId": OWNER, "providerName": "nordic-marine-dc"},
            ],
        },
    )


async def _tool_text(expression: str) -> str:
    server = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(server)
    async with Client(server) as client:
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": FILE_ID, "expression": expression, "replicas_num": 2},
            raise_on_error=False,
        )
    assert result.is_error is True
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))


def _paths(httpx_mock: HTTPXMock) -> list[str]:
    return [r.url.path for r in httpx_mock.get_requests()]


@pytest.mark.asyncio
@pytest.mark.usefixtures("_env")
async def test_the_tool_refuses_ids_with_a_word_operator_before_the_rule_is_created(
    httpx_mock: HTTPXMock,
) -> None:
    """Bielik's `providerId=<id> AND providerId=<id>`: the ids are the space's, so the provider
    check passes them, and the grammar's fact answers; only the providers' listing is read."""
    _space_lists(httpx_mock)
    text = await _tool_text(f"providerId={LOCAL} AND providerId={OWNER}")
    assert "AND is not an operator" in text and "invalidQosExpression" not in text
    assert "neither the id nor the name" not in text
    assert _paths(httpx_mock) == [SPACE_PATH]


@pytest.mark.parametrize("expression", ["providerId=*", "providerId=* AND geo=EU"])
@pytest.mark.asyncio
@pytest.mark.usefixtures("_env")
async def test_a_value_that_is_no_providers_id_gets_the_providers_listed_first(
    httpx_mock: HTTPXMock, expression: str
) -> None:
    """`providerId=*`: the space's providers and their ids, as before batch 9, not the scanner's
    fact; the list is what a model recovers with (M-31's revert)."""
    _space_lists(httpx_mock)
    text = await _tool_text(expression)
    assert "'*' is neither the id nor the name of a provider that supports" in text
    assert f"vistula-dc (id '{LOCAL}')" in text and f"nordic-marine-dc (id '{OWNER}')" in text
    assert "no token that starts with" not in text and "is not an operator" not in text
    assert _paths(httpx_mock) == [SPACE_PATH]


@pytest.mark.asyncio
@pytest.mark.usefixtures("_env")
async def test_a_providers_name_in_an_expression_the_grammar_refuses_gets_its_id_first(
    httpx_mock: HTTPXMock,
) -> None:
    """The provider check answers first; the grammar's fact once the ids are given."""
    _space_lists(httpx_mock)
    with pytest.raises(ValueError) as caught:
        await qos.add_qos_requirement(
            FILE_ID,
            "providerId=vistula-dc AND geo=EU",
            check_expression=True,
            check_providers=True,
        )
    text = str(caught.value)
    assert "'vistula-dc' is a provider's name; providerId= takes its id" in text
    assert f"here providerId={LOCAL}" in text and "is not an operator" not in text
    assert _paths(httpx_mock) == [SPACE_PATH]


@pytest.mark.asyncio
@pytest.mark.usefixtures("_env")
async def test_without_a_provider_operand_the_grammar_refuses_with_no_request(
    httpx_mock: HTTPXMock,
) -> None:
    with pytest.raises(ValueError, match="OR is not an operator"):
        await qos.add_qos_requirement(
            FILE_ID, "geo=EU OR geo=PL", check_expression=True, check_providers=True
        )
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
@pytest.mark.usefixtures("_env")
async def test_a_valid_expression_with_the_spaces_id_is_sent_with_both_checks(
    httpx_mock: HTTPXMock,
) -> None:
    _space_lists(httpx_mock)
    httpx_mock.add_response(
        method="POST", url=QOS_URL, status_code=201, json={"qosRequirementId": "q1"}
    )
    out = await qos.add_qos_requirement(
        FILE_ID, f"providerId={LOCAL} & geo=EU", check_expression=True, check_providers=True
    )
    assert out == {"qosRequirementId": "q1"}
    sent = [r for r in httpx_mock.get_requests() if r.method == "POST"]
    assert [json.loads(r.content)["expression"] for r in sent] == [f"providerId={LOCAL} & geo=EU"]


@pytest.mark.asyncio
@pytest.mark.usefixtures("_env")
async def test_without_the_flag_the_expression_goes_to_the_provider_as_before(
    httpx_mock: HTTPXMock,
) -> None:
    """The readiness tools and the fixtures build their expressions; they pass no flag, and
    Onedata's answer reaches them unchanged."""
    httpx_mock.add_response(
        method="POST",
        url=QOS_URL,
        status_code=400,
        json={
            "error": {
                "id": "invalidQosExpression",
                "details": {"reason": 'syntax error before: "="'},
                "description": "Invalid QoS expression.",
            }
        },
    )
    with pytest.raises(qos.OnedataApiError) as caught:
        await qos.add_qos_requirement("0000000000AbCdEf", "providerId=x AND geo=EU")
    assert caught.value.error_id == "invalidQosExpression"


@pytest.mark.asyncio
@pytest.mark.usefixtures("_env")
async def test_a_valid_expression_is_sent_with_the_flag(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST", url=QOS_URL, status_code=201, json={"qosRequirementId": "q1"}
    )
    out = await qos.add_qos_requirement("0000000000AbCdEf", "geo=EU", check_expression=True)
    assert out == {"qosRequirementId": "q1"}
    (sent,) = httpx_mock.get_requests()
    assert json.loads(sent.content)["expression"] == "geo=EU"


@pytest.mark.asyncio
async def test_the_tools_surface_is_unchanged() -> None:
    server = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(server)
    async with Client(server) as client:
        tools = {t.name: t for t in await client.list_tools()}
    assert list(tools["add_file_qos_requirement"].inputSchema["properties"]) == [
        "file_id_or_path",
        "expression",
        "replicas_num",
    ]
