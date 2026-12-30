"""add_file_qos_requirement when Onedata refuses a rule with a mechanical mistake (M-127):
the refusal names the mistake and shows the call without it, once Onedata has counted that the
storages can meet it. Anything less certain keeps the text that names the operators."""

from __future__ import annotations

import json
import re

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.modules import qos as qos_module
from onedata_mcp.small_model_gates import GATES_ENV
from test.unit.object_ids import object_id

BASE = "https://provider.example/api/v3/oneprovider"
SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
FILE_ID = object_id(f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode())
A = "ac76d1873069fae136a2c734be3fac66ch3003"
B = "bfe6a8189a4987582fa480910c509c7fchaa76"
OTHER = "2f91d089af9fe8ba5205b45cdeb0910fch31bf"  # supports another space
NO = "No QoS requirement was added. "
UNREAD = NO + "Onedata could not read this QoS expression: "
OPERATORS = (
    "the operators are the single characters & (both), | (either) and \\ (except), not words"
)
KEY = "a provider's id is written with its key, providerId=<id>"
NAME = "a provider is written with its key, providerId=<id>"
NUMBER = "the number of copies is replicas_num, not part of the expression"
BOTH = " No storage belongs to two providers, so none matches both."
EITHER = f"providerId={A} | providerId={B}"
TODAY = qos.INVALID_EXPRESSION


def _call(expression: str, copies: int = 2) -> str:
    return f' Corrected, the call is: expression="{expression}", replicas_num={copies}.'


def _at_each(copies: int = 2) -> str:
    return (
        f"{BOTH} For a copy at each of the {'two' if copies == 2 else copies}, the call is: "
        f'expression="{EITHER}", replicas_num={copies}.'
    )


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.delenv(GATES_ENV, raising=False)


class Space:
    """Two providers that support the file's space, with `storages` (provider, labels). It reads
    an expression as 25.0 does: `key=value` operands, brackets, three operators, left to right."""

    def __init__(self, *storages: tuple[str, set[str]]) -> None:
        self.storages = storages or ((A, {"geo=EU"}), (B, {"geo=EU"}))
        self.asked: list[str] = []
        self.sent: list[tuple[str, int]] = []

    def matching(self, expression: str) -> set[int] | None:
        tokens = [t for t in re.split(r"([()&|\\])", expression) if t.strip()]

        def term() -> set[int]:
            token = tokens.pop(0).strip()
            if token == "(":
                found = both()
                assert tokens.pop(0) == ")"
                return found
            if token == "anyStorage":
                return set(range(len(self.storages)))
            if not re.fullmatch(r"[\w.]([\w. -]*[\w.])?\s*=\s*[\w.]([\w. -]*[\w.])?", token):
                raise ValueError(token)
            key, _, value = (part.strip() for part in token.partition("="))
            if key == "storageId":
                return {i for i in range(len(self.storages)) if value == f"st-{i}"}
            return {
                i
                for i, (provider, labels) in enumerate(self.storages)
                if (value == provider if key == "providerId" else f"{key}={value}" in labels)
            }

        def both() -> set[int]:
            left = term()
            while tokens and tokens[0] in ("&", "|", "\\"):
                sign, right = tokens.pop(0), term()
                left = (
                    left & right if sign == "&" else left | right if sign == "|" else left - right
                )
            return left

        try:
            found = both()
        except (ValueError, IndexError, AssertionError):
            return None
        return None if tokens else found

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v3/oneprovider")
        self.asked.append(f"{request.method} {path.replace(SPACE_ID, '<space>')}")
        if request.method == "GET" and path == f"/spaces/{SPACE_ID}":
            named = [
                {"providerId": A, "providerName": "vistula-dc"},
                {"providerId": B, "providerName": "nordic-marine-dc"},
            ]
            return httpx.Response(200, json={"providers": named})
        body = json.loads(request.content)
        found = self.matching(body["expression"])
        if path == "/qos_requirements":
            self.sent.append((body["expression"], body["replicasNum"]))
        if found is None:
            return httpx.Response(400, json={"error": {"id": "invalidQosExpression"}})
        if path == "/qos_requirements":
            return httpx.Response(201, json={"qosRequirementId": "q1"})
        return httpx.Response(
            200, json={"matchingStorageBackends": [{"id": f"st-{i}"} for i in sorted(found)]}
        )


@pytest.fixture
def space(httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch) -> Space:
    space = Space()
    httpx_mock.add_callback(lambda r: space.answer(r), is_reusable=True, is_optional=True)

    async def no_labels(*_: object) -> None:
        return None

    monkeypatch.setattr(qos, "_space_labels", no_labels)
    monkeypatch.setenv(qos.STATUS_WAIT_ENV, "0")
    return space


async def _answer(expression: str, **args: int) -> str:
    server = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(server)
    async with Client(server) as client:
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": FILE_ID, "expression": expression, **args},
            raise_on_error=False,
        )
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return text.removeprefix("Error calling tool 'add_file_qos_requirement': ")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "answer"),
    [
        # as LFM3, Bielik, Granite, Nanbeige, Ministral and GLM-4.7 wrote them
        (f"providerId={A} OR providerId={B}", 2, UNREAD + OPERATORS + "." + _call(EITHER)),
        (f"providerId={A} || providerId={B}", 2, UNREAD + OPERATORS + "." + _call(EITHER)),
        (f"({EITHER.replace('|', 'OR')})", 2, UNREAD + OPERATORS + "." + _call(f"({EITHER})")),
        (f"providerId={A} | {B}", 2, UNREAD + KEY + "." + _call(EITHER)),
        (f"({A} | {B})", 2, UNREAD + KEY + "." + _call(f"({EITHER})")),
        ("vistula-dc | nordic-marine-dc", 2, UNREAD + NAME + "." + _call(EITHER)),
        (f"{EITHER} = 2", 1, UNREAD + NUMBER + "." + _call(EITHER)),
        (f"{EITHER} = 2", 2, UNREAD + NUMBER + "." + _call(EITHER)),
        ("geo=EU AND geo=EU", 2, UNREAD + OPERATORS + "." + _call("geo=EU & geo=EU")),
        # one copy, as asked
        (
            f"providerId={A} AND geo=EU",
            1,
            UNREAD + OPERATORS + "." + _call(f"providerId={A} & geo=EU", 1),
        ),
        # several at once
        (
            f"providerId={A} OR {B} = 2",
            1,
            UNREAD + f"{OPERATORS}, and {NUMBER}, and {KEY}" + "." + _call(EITHER),
        ),
        (
            f"providerId={A} OR providerId={B} = 2",
            2,
            UNREAD + f"{OPERATORS}, and {NUMBER}" + "." + _call(EITHER),
        ),
        # two providers joined by "and"
        (f"providerId={A} AND providerId={B}", 2, UNREAD + OPERATORS + "." + _at_each()),
        (f"providerId={A}&{B}", 1, UNREAD + KEY + "." + _at_each()),
        (f"providerId={A} & providerId={B} = 2", 1, UNREAD + NUMBER + "." + _at_each()),
        (f"providerId={A} = 2 & providerId={B} = 2", 1, UNREAD + NUMBER + "." + _at_each()),
    ],
)
async def test_the_mistake_is_named_and_the_corrected_call_shown(
    space: Space, expression: str, copies: int, answer: str
) -> None:
    assert await _answer(expression, replicas_num=copies) == answer
    # what was shown is a rule that Onedata reads and the space's storages can meet
    shown = re.search(r'expression="([^"]*)", replicas_num=(\d+)\.$', answer)
    assert shown is not None
    found = space.matching(shown[1])
    assert found is not None and len(found) >= int(shown[2])
    # and it was not sent for the caller: only the expression as given
    assert [sent for sent, _ in space.sent] == [expression]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        # corrected, the storages could not meet it
        (f"providerId={A} AND geo=EU", 2),
        (f"providerId={A} = 2", 1),
        (f"({A} | {B}) & storagePath=/space/f", 2),
        (f"providerId={A} OR providerId={B}", 3),
        # the number of copies is not certain
        (f"{EITHER} = 2", 3),
        (f"providerId={A} = 1 | providerId={B} = 2", 1),
        (f"providerId={A} AND providerId={B}", 3),
        # a word that is neither an id nor a name of a provider of the space
        (f"{A} | {OTHER}", 2),
        ("vistula-dc | lab-dc", 2),
        ("vistula | nordic", 1),
        # not one of these mistakes
        (f"providerId={A} |", 1),
        (f"&(providerId={A} OR providerId={B})", 2),
        (f"(providerId={A} OR providerId={B}", 2),
        (f"providerId={A} AND NOT providerId={B}", 1),
        (f"providerId in ({A},{B})", 2),
        ("geo==EU", 1),
        ("geo:EU", 1),
    ],
)
async def test_what_is_not_certain_keeps_the_text_that_names_the_operators(
    space: Space, expression: str, copies: int
) -> None:
    assert await _answer(expression, replicas_num=copies) == TODAY
    assert [sent for sent, _ in space.sent] == [expression]


@pytest.mark.asyncio
async def test_two_storages_at_one_provider_leave_no_certain_call_for_both(space: Space) -> None:
    """`A | B` for 2 copies could then be met at one of them, and the caller asked for both."""
    space.storages = ((A, set()), (A, set()), (B, set()))
    assert await _answer(f"providerId={A} AND providerId={B}", replicas_num=2) == TODAY
    # "either" stays what it says
    text = await _answer(f"providerId={A} OR providerId={B}", replicas_num=2)
    assert text == UNREAD + OPERATORS + "." + _call(EITHER)


@pytest.mark.asyncio
async def test_two_providers_of_one_name_are_not_chosen_between(
    space: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def twins(_: str) -> list[tuple[str | None, str]]:
        return [("vistula-dc", A), ("vistula-dc", B)]

    monkeypatch.setattr(qos, "_providers_of_space", twins)
    assert await _answer("(vistula-dc)", replicas_num=1) == TODAY


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "more"),
    [
        (f"providerId={A} OR providerId={B}", 2, 1),  # its evaluation
        (f"{A} | {B}", 2, 2),  # and the space's providers
        ("vistula-dc | nordic-marine-dc", 2, 2),
        (f"providerId={A} = 2 | providerId={B} = 3", 1, 0),
        ("geo==EU", 1, 0),
    ],
)
async def test_the_requests_come_only_after_the_refusal(
    space: Space, expression: str, copies: int, more: int
) -> None:
    await _answer(expression, replicas_num=copies)
    refused = space.asked.index("POST /qos_requirements")
    assert len(space.asked) - refused - 1 == more
    assert all(
        request.startswith("GET") or "evaluate" in request for request in space.asked[refused + 1 :]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        (EITHER, 2),
        (f"providerId={A}", 1),
        ("geo=EU", 2),
        # words Onedata allows inside a label's value
        ("site=Stratford and Avon", 1),
        ("tier=hot or cold", 1),
        ("rack=a-1", 1),
        (f"(providerId={A} & providerId={B}) | geo=EU", 2),
    ],
)
async def test_a_rule_onedata_reads_and_can_meet_is_never_refused_or_checked(
    space: Space, expression: str, copies: int
) -> None:
    space.storages = (
        (A, {"geo=EU", "site=Stratford and Avon", "tier=hot or cold", "rack=a-1"}),
        (B, {"geo=EU"}),
    )
    assert '"qosRequirementId":"q1"' in (await _answer(expression, replicas_num=copies))
    assert space.sent == [(expression, copies)]
    evaluated = [request for request in space.asked if "evaluate" in request]
    assert len(evaluated) == 2  # the count of its storages, and their sites (design/69)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "matching"),
    [(f"providerId={A} & geo=PL", "0 storages"), (f"providerId={A} & providerId={A}", "1 storage")],
)
async def test_a_rule_onedata_reads_and_cannot_meet_is_not_sent(
    space: Space, expression: str, matching: str
) -> None:
    """M-182. No corrected call: which operand was not meant cannot be told."""
    space.storages = ((A, {"geo=EU"}), (B, {"geo=EU"}))
    text = await _answer(expression, replicas_num=2)
    assert text.startswith(f"No QoS requirement was added: its expression matches {matching} of")
    assert "the call is" not in text and space.sent == []


@pytest.mark.asyncio
async def test_a_correction_onedata_does_not_confirm_is_not_shown(
    space: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unread(*_: object) -> None:
        return None

    monkeypatch.setattr(qos, "_matching_storages", unread)
    assert await _answer(f"providerId={A} OR providerId={B}", replicas_num=2) == TODAY


# --- providers given by name, with the key (M-132, design/43) -----------------------------------

V, N = "providerId=vistula-dc", "providerId=nordic-marine-dc"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "answer", "refused_by_onedata"),
    [
        # what Onedata cannot read is corrected as with ids
        (f"{V} OR {N}", 2, UNREAD + OPERATORS + "." + _call(EITHER), True),
        (f"{V} | nordic-marine-dc", 2, UNREAD + NAME + "." + _call(EITHER), True),
        (f"{V} | {N} = 2", 1, UNREAD + NUMBER + "." + _call(EITHER), True),
        (f"{V} AND {N}", 2, UNREAD + OPERATORS + "." + _at_each(), True),
        # two joined by `&` can be read and never met: not sent
        (f"{V} & {N}", 2, NO + _at_each().strip(), False),
        (f"{V} & {N}", 1, NO + _at_each().strip(), False),
        (f"{V} & providerId={B}", 2, NO + _at_each().strip(), False),
        # one more copy than providers: no certain call
        (f"{V} & {N}", 3, NO + BOTH.strip(), False),
        # by their ids: the rule was made, could not be met, and stayed (M-138)
        (f"providerId={A} & providerId={B}", 2, NO + _at_each().strip(), False),
        (f"(providerId={A})&(providerId={B})", 1, NO + _at_each().strip(), False),
        (f"providerId={A} & providerId={B}", 3, NO + BOTH.strip(), False),
    ],
)
async def test_names_go_with_the_other_corrections(
    space: Space, expression: str, copies: int, answer: str, refused_by_onedata: bool
) -> None:
    assert await _answer(expression, replicas_num=copies) == answer
    assert len(space.sent) == refused_by_onedata


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "answer"),
    [
        (f"{V} & {N} & replicas_num>=2", _at_each()),
        (f"replicas_num=2 && ({V} || nordic-marine-dc)", _call(f"({EITHER})")),
    ],
)
async def test_names_beside_the_tools_own_input(space: Space, expression: str, answer: str) -> None:
    text = await _answer(expression)
    assert text.startswith(INPUT) and text.endswith(answer)
    assert space.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize("copies", [1, 2])
async def test_a_rule_by_name_asks_onedata_no_more_than_one_by_id(
    space: Space, copies: int
) -> None:
    by_name = json.loads(await _answer(f"{V} | {N}", replicas_num=copies))
    asked = list(space.asked)
    space.asked.clear()
    by_id = json.loads(await _answer(EITHER, replicas_num=copies))
    assert space.asked == asked and space.sent == [(EITHER, copies)] * 2
    assert by_name.pop("read_as") == (
        f'expression="{EITHER}": the providers\' names were read as their ids.'
    )
    assert by_name == by_id


# --- a value that is no provider (M-137, design/43) --------------------------------------------

LABELS: dict[str, list] = {"geo": ["EU"], "country": ["PL", "DK"], "tier": [1]}
THESE = (
    f"The providers that support the file's space are: vistula-dc (id '{A}'), "
    f"nordic-marine-dc (id '{B}')."
)


@pytest.fixture
def labelled(space: Space, monkeypatch: pytest.MonkeyPatch) -> Space:
    space.storages = ((A, {"geo=EU", "country=PL"}), (B, {"geo=EU", "country=DK"}))

    async def labels(*_: object) -> dict[str, list]:
        space.asked.append("LABELS")
        return LABELS

    monkeypatch.setattr(qos, "_space_labels", labels)
    return space


def _unknown(*values: str) -> str:
    each = "is neither the id nor the name of a provider that supports the file's space."
    return NO + " ".join(f"{value!r} {each}" for value in values) + " " + THESE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "values", "without", "shown"),
    [
        ("geo=EU & providerId=*", ["*"], "it", "geo=EU"),
        ("providerId=* AND geo=EU", ["*"], "it", "geo=EU"),
        ("geo=EU & providerId=...", ["..."], "it", "geo=EU"),
        ("geo=EU & providerId=<any EU provider>", ["<any EU provider>"], "it", "geo=EU"),
        ("geo=EU & providerId=<id1> & providerId=<id2>", ["<id1>", "<id2>"], "them", "geo=EU"),
        ("geo=EU & providerId=<id1> | providerId=<id2>", ["<id1>", "<id2>"], "them", "geo=EU"),
        ("(providerId=* | providerId=...) & geo=EU", ["*", "..."], "them", "geo=EU"),
        ("providerId=* & (country=PL | geo=EU)", ["*"], "it", "(country=PL | geo=EU)"),
    ],
)
async def test_a_value_that_names_nothing_is_left_out_of_the_call_shown(
    labelled: Space, expression: str, values: list[str], without: str, shown: str
) -> None:
    assert await _answer(expression, replicas_num=2) == (
        f"{_unknown(*values)} Without {without}, {shown} matches 2 storages of the space, and the "
        f'call is: expression="{shown}", replicas_num=2.'
    )
    # after the refusal: one evaluation, no labels, and nothing is sent
    assert labelled.asked == [
        "GET /spaces/<space>",
        "POST /spaces/<space>/evaluate_qos_expression",
    ]


EU = "EU is the value of a label that storages of this space carry: geo=EU."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "shown"),
    [
        ("providerId=EU", "geo=EU"),
        ("providerId=EU & geo=EU", "geo=EU"),
        ("(providerId = EU)", "(geo=EU)"),
        ("country=PL | country=DE | providerId=EU", "country=PL | country=DE | geo=EU"),
        (f"{V} | providerId=EU", f"providerId={A} | geo=EU"),
    ],
)
async def test_a_value_that_is_one_labels_is_shown_with_its_label(
    labelled: Space, expression: str, shown: str
) -> None:
    assert await _answer(expression, replicas_num=2) == (
        f'{_unknown("EU")} {EU} With it, the call is: expression="{shown}", replicas_num=2.'
    )
    assert labelled.sent == [] and labelled.asked.count("LABELS") == 1


@pytest.mark.asyncio
async def test_two_values_that_are_labels(labelled: Space) -> None:
    text = await _answer("providerId=PL | providerId=DK", replicas_num=2)
    assert text == (
        f"{_unknown('PL', 'DK')} PL is the value of a label that storages of this space carry: "
        "country=PL. DK is the value of a label that storages of this space carry: country=DK. "
        'With them, the call is: expression="country=PL | country=DK", replicas_num=2.'
    )


@pytest.mark.asyncio
async def test_a_value_that_several_labels_carry_is_listed_with_them_and_no_call(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def labels(*_: object) -> dict[str, list]:
        return {"region": ["EU"], "geo": ["EU"]}

    monkeypatch.setattr(qos, "_space_labels", labels)
    assert await _answer("providerId=EU", replicas_num=2) == (
        f"{_unknown('EU')} EU is the value of labels that storages of this space carry: geo=EU, "
        "region=EU."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "value"),
    [
        # one copy: the rule could put it at a site that was not meant
        ("providerId=EU", 1, "EU"),
        ("geo=EU & providerId=*", 1, "*"),
        # a provider's name or id with a slip: the list mends it
        ("geo=EU & providerId=vistula", 2, "vistula"),
        ("geo=EU & providerId=Vistula-DC", 2, "Vistula-DC"),
        (f"geo=EU & providerId={A[:-3]}", 2, A[:-3]),
        # it reads like a site's name, and the user may have meant one that is not there
        ("geo=EU & providerId=oder-dc", 2, "oder-dc"),
        # the storages could not meet it, or nothing is left
        ("country=EU & providerId=*", 2, "*"),
        ("providerId=PL", 2, "PL"),
        ("providerId=EU", 3, "EU"),
        ("providerId=*", 2, "*"),
        # not the label's value: another case, a number
        ("providerId=eu", 2, "eu"),
        ("providerId=1", 2, "1"),
        # an exclusion: leaving it out could put a copy where the user wants none
        ("geo=EU \\ providerId=*", 2, "*"),
        ("geo=EU \\ providerId=PL", 2, "PL"),
    ],
)
async def test_what_is_not_certain_keeps_the_list_of_providers_alone(
    labelled: Space, expression: str, copies: int, value: str
) -> None:
    assert await _answer(expression, replicas_num=copies) == _unknown(value)
    assert labelled.sent == []


@pytest.mark.asyncio
async def test_the_call_is_not_shown_when_the_labels_or_the_count_cannot_be_read(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def nothing(*_: object) -> None:
        return None

    monkeypatch.setattr(qos, "_matching_storages", nothing)
    assert await _answer("geo=EU & providerId=*", replicas_num=2) == _unknown("*")
    assert await _answer("providerId=EU", replicas_num=2) == _unknown("EU")
    monkeypatch.setattr(qos, "_space_labels", nothing)
    assert await _answer("providerId=EU", replicas_num=2) == _unknown("EU")


@pytest.mark.asyncio
async def test_a_long_list_of_providers_is_cut_and_the_call_is_not(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def many(_: str) -> list[tuple[str | None, str]]:
        return [(f"site-{i}", f"{i:032x}") for i in range(60)]

    monkeypatch.setattr(qos, "_providers_of_space", many)
    text = await _answer("providerId=EU", replicas_num=2)
    assert len(text) <= qos.MAX_ERROR_CHARS
    assert text.endswith(f'... {EU} With it, the call is: expression="geo=EU", replicas_num=2.')


@pytest.mark.asyncio
async def test_a_long_expression_is_not_repeated(labelled: Space) -> None:
    long = " | ".join(["geo=EU", *(f"site=place-{i}" for i in range(200))])
    text = await _answer(f"({long}) & providerId=*", replicas_num=2)
    assert text == _unknown("*") and len(text) <= qos.MAX_ERROR_CHARS


# --- a label's value under a key that is not there (M-150, design/47) ---------------------------

SET = "The labels its storages carry, as their administrators set them: country=DK, country=PL, "
CARRIED = f"{SET}geo=EU, tier=1."


def _not_labels(*operands: str) -> str:
    each = "is not a label of a storage of the file's space."
    return NO + " ".join(f"'{operand}' {each}" for operand in operands) + f" {CARRIED}"


def _with_label(expression: str, copies: int = 2) -> str:
    return (
        " geo=EU is the label with that value. With it, the call is: "
        f'expression="{expression}", replicas_num={copies}.'
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "asked", "shown"),
    [
        # as Gemma E4B, LFM3, GLM-4.7 and DeepSeek wrote them
        ("country=EU", "country=EU", "geo=EU"),
        ("region=EU", "region=EU", "geo=EU"),
        ("providerCountry=EU", "providerCountry=EU", "geo=EU"),
        ("provider_region = eu", "provider_region=eu", "geo=EU"),
        # in a larger expression, only that operand changes
        ("country=EU & anyStorage", "country=EU", "geo=EU & anyStorage"),
        # one storage matches it already, of the two that are asked for (M-182)
        ("(country=EU) | country=DK", "country=EU", "(geo=EU) | country=DK"),
        ("geo=EU & country=EU", "country=EU", "geo=EU"),
    ],
)
async def test_a_labels_value_under_another_place_is_shown_with_its_label(
    labelled: Space, expression: str, asked: str, shown: str
) -> None:
    text = await _answer(expression, replicas_num=2)
    assert text == _not_labels(asked) + _with_label(shown)
    assert labelled.sent == [] and labelled.asked.count("LABELS") == 1


@pytest.mark.asyncio
async def test_two_values_under_other_places(labelled: Space) -> None:
    text = await _answer("region=PL | region=DK", replicas_num=2)
    assert text == _not_labels("region=PL", "region=DK") + (
        " country=PL and country=DK are the labels with those values. With them, the call is: "
        'expression="country=PL | country=DK", replicas_num=2.'
    )
    text = await _answer("region=EU | zone=eu", replicas_num=2)
    assert text == _not_labels("region=EU", "zone=eu") + (
        " geo=EU is the label with those values. With it, the call is: "
        'expression="geo=EU", replicas_num=2.'
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        # one copy: models put it at a site that was not meant
        ("country=EU", 1),
        # the label is no place, or the key given is none: a user may have meant that label only
        ("tier=EU", 2),
        ("type=eu", 2),
        ("region=fast", 2),
        # no label has the value, or the storages could not meet it
        ("country=SK", 2),
        ("region=PL", 2),
        ("country=EU", 3),
        ("country=EU & region=SK", 2),
        # an exclusion
        ("country=SK \\ region=EU", 2),
    ],
)
async def test_what_may_be_another_label_keeps_the_list(
    labelled: Space, monkeypatch: pytest.MonkeyPatch, expression: str, copies: int
) -> None:
    async def labels(*_: object) -> dict[str, list]:
        return {**LABELS, "speed": ["fast"]}

    monkeypatch.setattr(qos, "_space_labels", labels)
    text = await _answer(expression, replicas_num=copies)
    if copies == 1 or expression in ("tier=EU", "type=eu", "region=fast", "country=SK"):
        # no other rule is counted: what it costs is what it did
        assert len([a for a in labelled.asked if "evaluate" in a]) == 1
    assert text.startswith("No QoS requirement was added: its expression matches 0 storages")
    assert "the label" not in text and "the call is" not in text and labelled.sent == []


@pytest.mark.asyncio
async def test_a_value_that_two_labels_have_is_not_chosen_between(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def labels(*_: object) -> dict[str, list]:
        return {"geo": ["EU"], "zone": ["eu"]}

    monkeypatch.setattr(qos, "_space_labels", labels)
    assert "the call is" not in await _answer("country=EU", replicas_num=2)
    assert "the call is" not in await _answer("storageId=EU", replicas_num=2)


# --- a storage's id that is none (M-151, design/47) ---------------------------------------------


def _no_storage(*values: str) -> str:
    each = "is not the id of a storage of the file's space."
    return NO + " ".join(f"{value!r} {each}" for value in values) + f" {CARRIED}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "answer"),
    [
        ("storageId=EU", 2, _no_storage("EU") + _with_label("geo=EU")),
        ("storageId=eu", 2, _no_storage("eu") + _with_label("geo=EU")),
        ("storageId=EU & geo=EU", 2, _no_storage("EU") + _with_label("geo=EU")),
        # no call: one copy, no label with the value, too few storages with it
        ("storageId=EU", 1, _no_storage("EU")),
        ("storageId=posix", 2, _no_storage("posix")),
        ("storageId=PL", 2, _no_storage("PL")),
        (
            "storageId=EU | storageId=PL",
            2,
            _no_storage("EU", "PL") + " geo=EU and country=PL are the labels with those values. "
            'With them, the call is: expression="geo=EU | country=PL", replicas_num=2.',
        ),
        (f"storageId=st-0 & {V} & storageId=x", 1, _no_storage("x")),
    ],
)
async def test_a_value_that_is_no_storage_is_refused_before_the_rule_is_made(
    labelled: Space, expression: str, copies: int, answer: str
) -> None:
    assert await _answer(expression, replicas_num=copies) == answer
    assert labelled.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "evaluations"),
    [
        ("storageId=st-0", 1, 2),  # counted, and asked for its sites; not after the rule too
        ("storageId=st-0 | storageId=st-1", 2, 2),
        ("storageId=EU | geo=EU", 2, 2),  # it can be met as it is
    ],
)
async def test_a_storages_id_makes_the_rule_as_before(
    labelled: Space, expression: str, copies: int, evaluations: int
) -> None:
    answer = json.loads(await _answer(expression, replicas_num=copies))
    assert labelled.sent == [(expression, copies)] and "read_as" not in answer
    assert len([a for a in labelled.asked if "evaluate" in a]) == evaluations


@pytest.mark.asyncio
async def test_without_labels_the_refusal_is_the_fact_alone(space: Space) -> None:
    assert await _answer("storageId=EU", replicas_num=2) == (
        f"{NO}'EU' is not the id of a storage of the file's space."
    )


@pytest.mark.asyncio
async def test_storages_that_cannot_be_told_refuse_nothing(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def nothing(*_: object) -> None:
        return None

    monkeypatch.setattr(qos, "_storages", nothing)
    assert '"qosRequirementId":"q1"' in await _answer("storageId=EU", replicas_num=2)


# --- quotes around a value (M-152, design/47) ---------------------------------------------------
#
# With the gate UnquoteRuleValues the rule is made without them; off, the default, it is refused,
# and the call without them shown, under the same conditions (design/49).

QUOTES = "a value is written without quotes"
QUOTED = [
    ("geo='EU'", 2, "geo=EU"),
    ('geo="EU"', 1, "geo=EU"),
    ("(country='PL' | country= \"DK\")", 2, "(country=PL | country= DK)"),
    ("geo='EU' & anyStorage", 2, "geo=EU & anyStorage"),
]


@pytest.fixture
def unquotes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GATES_ENV, "UnquoteRuleValues=true")


@pytest.mark.asyncio
@pytest.mark.parametrize(("expression", "copies", "stored"), QUOTED)
async def test_quotes_around_a_value_are_left_out_and_it_is_said(
    labelled: Space, unquotes: None, expression: str, copies: int, stored: str
) -> None:
    answer = json.loads(await _answer(expression, replicas_num=copies))
    # with the number of copies, which LFM3 leaves out and then tells the user wrongly
    assert answer["read_as"] == (
        f'expression="{stored}", replicas_num={copies}: the quotes around a value were left out.'
    )
    # only after Onedata refused the rule as it was given
    assert labelled.sent == [(expression, copies), (stored, copies)]
    assert "cannot be met" not in answer["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("expression", "copies", "stored"), QUOTED)
async def test_off_the_rule_is_not_made_and_the_call_without_quotes_is_shown(
    labelled: Space, expression: str, copies: int, stored: str
) -> None:
    assert await _answer(expression, replicas_num=copies) == (
        f"{UNREAD}{QUOTES}.{_call(stored, copies)}"
    )
    assert labelled.sent == [(expression, copies)]  # as it was given, once; nothing after it


@pytest.mark.asyncio
async def test_off_a_name_is_read_and_the_call_shown_has_its_id(labelled: Space) -> None:
    assert await _answer(f"{V} | geo='EU'", replicas_num=2) == (
        f"{UNREAD}{QUOTES}.{_call(f'providerId={A} | geo=EU')}"
    )
    assert labelled.sent == [(f"providerId={A} | geo='EU'", 2)]


@pytest.mark.asyncio
async def test_off_the_call_shown_is_one_that_is_made(labelled: Space) -> None:
    refused = await _answer("geo='EU'", replicas_num=2)
    expression, copies = re.search(r'expression="(.+)", replicas_num=(\d+)\.$', refused).groups()
    answer = json.loads(await _answer(expression, replicas_num=int(copies)))
    assert answer["qosRequirementId"] and "read_as" not in answer
    assert "cannot be met" not in answer["note"]


@pytest.mark.asyncio
async def test_a_name_and_quotes_are_both_said(labelled: Space, unquotes: None) -> None:
    answer = json.loads(await _answer(f"{V} | geo='EU'", replicas_num=2))
    assert answer["read_as"] == (
        f'expression="providerId={A} | geo=EU", replicas_num=2: the provider\'s name was read as '
        "its id, and the quotes around a value were left out."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        ("geo='EU", 1),  # an odd number of them
        ("geo='EU\"", 1),
        ("geo='E'U'", 1),  # inside a value
        ("geo=E'U'", 1),
        ("'geo'='EU'", 1),  # around a key
        ("'geo=EU'", 1),  # around an operand
        ("geo=''", 1),
        ("geo='EU'", 3),  # the storages could not meet it
        ("country='SK'", 1),
        ("geo='EU' AND country='PL'", 1),  # not the only change needed
        ("providerCount>='2' & geo='EU'", 2),
    ],
)
@pytest.mark.parametrize("gate", ["", "UnquoteRuleValues=true"])
async def test_any_other_quote_is_refused_as_before(
    labelled: Space, monkeypatch: pytest.MonkeyPatch, expression: str, copies: int, gate: str
) -> None:
    monkeypatch.setenv(GATES_ENV, gate)
    assert await _answer(expression, replicas_num=copies) == TODAY
    assert labelled.sent == [(expression, copies)]


# --- a provider's id or name in quotes (M-157, design/50) ----------------------------------------
#
# As a label's value: it was refused as "neither the id nor the name of a provider", which is false.

QUOTED_PROVIDERS = [
    (f"providerId='{A}'", 1, f"providerId='{A}'", f"providerId={A}", 0),
    ("providerId='vistula-dc'", 1, f"providerId='{A}'", f"providerId={A}", 1),
    (
        "(providerId='vistula-dc' | providerId = 'nordic-marine-dc')",
        2,
        f"(providerId='{A}' | providerId = '{B}')",
        f"(providerId={A} | providerId = {B})",
        2,
    ),
    (
        f"(providerId='{A}' | providerId='{B}') & geo='EU'",
        2,
        f"(providerId='{A}' | providerId='{B}') & geo='EU'",
        f"(providerId={A} | providerId={B}) & geo=EU",
        0,
    ),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("expression", "copies", "sent", "stored", "names"), QUOTED_PROVIDERS)
async def test_quotes_around_a_provider_are_left_out_and_it_is_said(
    labelled: Space,
    unquotes: None,
    expression: str,
    copies: int,
    sent: str,
    stored: str,
    names: int,
) -> None:
    answer = json.loads(await _answer(expression, replicas_num=copies))
    said = ["", "provider's name was read as its id, and the "][min(names, 1)]
    said = said if names < 2 else "providers' names were read as their ids, and the "
    assert answer["read_as"] == (
        f'expression="{stored}", replicas_num={copies}: the {said}quotes around a value were '
        "left out."
    )
    assert labelled.sent == [(sent, copies), (stored, copies)]
    assert "cannot be met" not in answer["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("expression", "copies", "sent", "stored", "names"), QUOTED_PROVIDERS)
async def test_off_a_provider_in_quotes_is_refused_for_its_quotes_with_the_call(
    labelled: Space, expression: str, copies: int, sent: str, stored: str, names: int
) -> None:
    assert await _answer(expression, replicas_num=copies) == (
        f"{UNREAD}{QUOTES}.{_call(stored, copies)}"
    )
    assert labelled.sent == [(sent, copies)]  # what Onedata refused; no rule after it


@pytest.mark.asyncio
@pytest.mark.parametrize("gate", ["", "UnquoteRuleValues=true"])
@pytest.mark.parametrize(
    ("expression", "copies", "answer"),
    [
        # no provider: the refusal of the value without its quotes, with its call where there is one
        ("providerId='EU'", 2, "EU"),
        ("providerId=\"EU\" & geo='EU'", 2, "EU"),
        ("providerId='EU'", 1, None),
        ("providerId='oder-dc'", 2, None),
        (f"providerId='{OTHER}'", 1, None),
    ],
)
async def test_a_quoted_value_that_is_no_provider_is_refused_without_its_quotes(
    labelled: Space,
    monkeypatch: pytest.MonkeyPatch,
    gate: str,
    expression: str,
    copies: int,
    answer: str | None,
) -> None:
    monkeypatch.setenv(GATES_ENV, gate)
    text = await _answer(expression, replicas_num=copies)
    if answer:
        call = 'the call is: expression="geo=EU", replicas_num=2.'
        assert text == f"{_unknown('EU')} {EU} With it, {call}"
    else:
        assert text == _unknown(re.search("'(.+)'", expression)[1])
    assert labelled.sent == []
    # the same words as for the value written without quotes
    assert text == await _answer(re.sub("['\"]", "", expression), replicas_num=copies)


@pytest.mark.asyncio
async def test_two_quoted_providers_joined_by_and_are_refused_as_without_quotes(
    labelled: Space,
) -> None:
    text = await _answer(f"providerId='{A}' & providerId='{B}'", replicas_num=2)
    assert text == f"{NO.strip()}{_at_each()}" and labelled.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize("gate", ["", "UnquoteRuleValues=true"])
@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        # as LFM3 wrote them: the words are wrong too, and the operators are named, as with labels
        (f"(providerId='{A}' OR providerId='{B}') AND geo=EU", 2),
        ("(providerId='vistula-dc' OR providerId='nordic-marine-dc') AND geo=EU", 2),
        (f"providerId='{A}' AND providerId='{B}'", 2),
        (f"providerId='{A}'", 2),  # the storages could not meet it
    ],
)
async def test_a_quoted_provider_that_is_not_all_that_is_wrong(
    labelled: Space, monkeypatch: pytest.MonkeyPatch, gate: str, expression: str, copies: int
) -> None:
    monkeypatch.setenv(GATES_ENV, gate)
    assert await _answer(expression, replicas_num=copies) == TODAY


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [f"'{A}", f"{A}'", f"'{A}\"", f"''{A}''", "'vistula-dc", "''"])
async def test_an_odd_quote_is_no_provider_as_before(labelled: Space, value: str) -> None:
    """Around a whole id it is a slip in its copy, and the call is shown (M-214)."""
    said = _unknown(value)
    if A in value:
        said += (
            " The id of vistula-dc was not copied exactly. A provider's name stands for its id, so "
            'the call is: expression="providerId=vistula-dc", replicas_num=1.'
        )
    assert await _answer(f"providerId={value}", replicas_num=1) == said


# --- with the tool's own input in it too (M-124) ----------------------------------------------

INPUT = NO + "replicas_num is an input of this tool, not part of the expression"
LEAVE_OUT = (
    f"{INPUT}: leave it out of the expression and give the number of copies as replicas_num."
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "answer"),
    [
        (f"({A} | {B}) & replicas_num=2", f"{INPUT}, and {KEY}." + _call(f"({EITHER})")),
        (
            f"replicas_num>=2 && ({A} || {B})",
            f"{INPUT}, and {OPERATORS}, and {KEY}." + _call(f"({EITHER})"),
        ),
        # it showed `A & B` for 2 copies, which no storage matches
        (f"providerId={A} & providerId={B} & replicas_num>=2", f"{INPUT}." + _at_each()),
        # corrected, still a rule that cannot be met
        (f"({A} | {B}) & storagePath=/space/f & replicas_num=2", LEAVE_OUT),
        ("replicas_num=2 & (EU)", LEAVE_OUT),
        ("providerId=EU & providerId=PL & replicas_num=2", LEAVE_OUT),
    ],
)
async def test_the_tools_input_and_another_mistake_are_corrected_together(
    space: Space, expression: str, answer: str
) -> None:
    assert await _answer(expression) == answer
    assert space.sent == []  # as before: such a rule is not sent


@pytest.mark.asyncio
async def test_the_apis_other_callers_ask_nothing_more(space: Space) -> None:
    with pytest.raises(qos.OnedataApiError) as caught:
        await qos.add_qos_requirement(FILE_ID, f"providerId={A} OR providerId={B}", 2)
    assert str(caught.value).startswith("Onedata API request failed")
    assert space.asked == ["POST /qos_requirements"]


# --- the tool's own input in it, and no call by M-127 (M-156, design/50) --------------------------

HELD = (
    "The labels the storages of the file's space carry are: country=DK, country=PL, geo=EU, tier=1."
)


def _held(expression: str | None = None, copies: int = 2, *, more: str = "") -> str:
    call = f' Corrected, the call is: expression="{expression}", replicas_num={copies}.'
    return f"{INPUT}{more}. {HELD}{call if expression else ''}"


def _nothing_left(copies: int = 2) -> str:
    return (
        f"{INPUT}. The expression names the storages for the copies, by a label. {HELD} The call "
        f'is: expression="<the label your task asks for>", replicas_num={copies}.'
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "rule"),
    [
        # as LFM3 wrote them
        ("providerId=EU AND replicas_num>=2", "geo=EU"),
        ("providerId=EU & replicas_num=2", "geo=EU"),
        ("replicas_num>=2 && providerId=EU", "geo=EU"),
        ("replicas_num>=2 & providerCountry=EU", "geo=EU"),
        ("replicas_num=2 && region=EU", "geo=EU"),
        ("replicas_num=2 && country=EU", "geo=EU"),
        # in a larger one, only what no storage carries changes
        ("(country=PL | region=DK) & replicas_num=2", "(country=PL | country=DK)"),
        ("providerId=EU & geo=EU & replicas_num=2", "geo=EU"),
        (f"({V} | storageId=eu) & replicas_num=2", f"(providerId={A} | geo=EU)"),
        ("replicas_num=2 & storageId=EU", "geo=EU"),
        ("(replicas_num=2) & providerId='EU'", "geo=EU"),
    ],
)
async def test_the_label_with_the_value_beside_the_input_is_shown(
    labelled: Space, expression: str, rule: str
) -> None:
    more = f", and {QUOTES}" if "'" in expression else ""
    assert await _answer(expression, replicas_num=2) == _held(rule, more=more)
    # the number only in the expression
    assert await _answer(expression) == _held(rule, more=more)
    assert labelled.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "rule"),
    [
        # as LFM3 wrote them
        ("geo=EU|replicas_num=2", 2, "geo=EU"),
        (f"{EITHER}|replicas_num=2".replace(" ", ""), 2, EITHER.replace(" ", "")),
        # joined by a comma, or in brackets of its own
        ("geo=EU, replicas_num=2", 2, "geo=EU"),
        ("replicas_num=2, geo=EU", 2, "geo=EU"),
        ("geo=EU & (replicas_num>=2)", 2, "geo=EU"),
        (f"{V} | {N} | replicas_num=2", 2, EITHER),
        # one copy, as asked: a rule as it stands, nothing in it read as a label
        (f"providerId={A} | replicas_num=1", 1, f"providerId={A}"),
        # it can be met as it is, though one label in it is none
        ("geo=EU | country=EU | replicas_num=2", 2, "geo=EU | country=EU"),
        ("geo=EU \\ country=SK | replicas_num=2", 2, "geo=EU \\ country=SK"),
    ],
)
async def test_a_rule_beside_the_input_that_can_be_met_is_shown_as_it_stands(
    labelled: Space, expression: str, copies: int, rule: str
) -> None:
    assert await _answer(expression) == _held(rule, copies)
    assert labelled.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "rule"),
    [
        # as LFM3 wrote them, the providers' ids in quotes too
        (f"replicas_num=2 && (providerId='{A}' || providerId='{B}')", f"({EITHER})"),
        (
            f"(replicas_num=2 && providerId='{A}') || (replicas_num=2 && providerId='{B}')",
            f"(providerId={A}) | (providerId={B})",
        ),
        ("geo='EU' & replicas_num=2", "geo=EU"),
        ("providerId='vistula-dc' | providerId='nordic-marine-dc' | replicas_num=2", EITHER),
    ],
)
async def test_quotes_beside_the_input_are_left_out_of_the_call_and_named(
    labelled: Space, expression: str, rule: str
) -> None:
    assert await _answer(expression) == _held(rule, more=f", and {QUOTES}")
    assert labelled.sent == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "expression",
    [
        "replicas_num>=2",
        "replicas_num=2",
        "(replicas_num == 2)",
        "replicas_num>=2 AND",
        '"replicasNum=2"',
    ],
)
async def test_with_nothing_beside_the_input_no_label_is_chosen(
    labelled: Space, expression: str
) -> None:
    assert await _answer(expression, replicas_num=2) == _nothing_left()
    assert await _answer(expression) == _nothing_left()
    assert labelled.sent == [] and labelled.asked == ["LABELS", "LABELS"]


@pytest.mark.asyncio
async def test_the_texts_as_they_were_probed(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def labels(*_: object) -> dict[str, list]:
        return {"geo": ["EU"], "country": ["PL", "DK"]}

    monkeypatch.setattr(qos, "_space_labels", labels)
    assert await _answer("providerId=EU AND replicas_num>=2", replicas_num=2) == (
        "No QoS requirement was added. replicas_num is an input of this tool, not part of the "
        "expression. The labels the storages of the file's space carry are: country=DK, "
        'country=PL, geo=EU. Corrected, the call is: expression="geo=EU", replicas_num=2.'
    )
    assert await _answer("replicas_num>=2") == (
        "No QoS requirement was added. replicas_num is an input of this tool, not part of the "
        "expression. The expression names the storages for the copies, by a label. The labels the "
        "storages of the file's space carry are: country=DK, country=PL, geo=EU. The call is: "
        'expression="<the label your task asks for>", replicas_num=2.'
    )


@pytest.mark.asyncio
async def test_the_number_shown_is_the_callers(labelled: Space) -> None:
    assert await _answer("replicas_num>=1") == _nothing_left(1)
    assert await _answer("replicas_num=3") == _nothing_left(3)
    assert await _answer("replicas_num=3", replicas_num=3) == _nothing_left(3)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        # no label has the value, two have it, or the keys need not mean the same
        ("providerId=SK & replicas_num=2", 2),
        ("providerId=EU_PROVIDERS|storageId=checkpoint.bin&replicas_num=2", 2),  # LFM3's
        ("type=eu & replicas_num=2", 2),
        ("tier=EU & replicas_num=2", 2),
        # the storages could not meet it
        ("providerId=PL & replicas_num=2", 2),
        ("country=EU & replicas_num=3", 3),
        (f"providerId={A} & replicas_num=2", 2),
        # one copy: it could be put at a site that was not meant
        ("providerId=EU & replicas_num=1", 1),
        ("country=EU & replicas_num=1", 1),
        # it may be a provider's name with a slip
        ("providerId=vistula & replicas_num=2", 2),
        # an exclusion
        ("country=SK \\ region=EU & replicas_num=2", 2),
        ("replicas_num=2 \\ country=EU", 2),
        # what is left is no rule
        (f"providerId={A}|{B}, replicas_num=2", 1),  # LFM3's
        ("replicas_num=2 & (geo=EU", 2),
        ("replicas_num >= 2 & providerId in (eu1,eu2)", 2),
        ("geo=EU replicas_num=2", 2),
        # the number of copies is not certain
        ("replicas_num=2 & geo=EU", 3),
        ("replicas_num>2 & geo=EU", 2),
        ("replicas_num<=2", 1),
        ("replicas_num=0", 1),
        ("replicas_num=2 | replicas_num=3", 1),
    ],
)
async def test_what_is_not_certain_beside_the_input_gets_the_labels_alone(
    labelled: Space, expression: str, copies: int
) -> None:
    assert await _answer(expression, replicas_num=copies) == _held()
    assert labelled.sent == []


@pytest.mark.asyncio
async def test_a_value_beside_the_input_that_two_labels_have_is_not_chosen_between(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def labels(*_: object) -> dict[str, list]:
        return {"geo": ["EU"], "zone": ["eu"]}

    monkeypatch.setattr(qos, "_space_labels", labels)
    for expression in ("country=EU & replicas_num=2", "providerId=EU & replicas_num=2"):
        text = await _answer(expression)
        assert text.endswith("carry are: geo=EU, zone=eu.") and "the call is" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("known", [None, {}, {"geo": ["a,b"]}])
async def test_labels_that_cannot_be_read_or_listed_leave_the_sentence_as_it_was(
    labelled: Space, monkeypatch: pytest.MonkeyPatch, known: dict[str, list] | None
) -> None:
    async def labels(*_: object) -> dict[str, list] | None:
        return known

    monkeypatch.setattr(qos, "_space_labels", labels)
    for expression in (
        "replicas_num>=2",
        "providerId=EU & replicas_num=2",
        "geo=EU|replicas_num=2",
    ):
        assert await _answer(expression) == LEAVE_OUT


@pytest.mark.asyncio
async def test_providers_that_cannot_be_listed_leave_the_labels_alone(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def nothing(_: str) -> None:
        return None

    monkeypatch.setattr(qos, "_providers_of_space", nothing)
    assert await _answer("providerId=EU & replicas_num=2") == _held()


@pytest.mark.asyncio
async def test_where_m127_shows_the_call_it_stays(labelled: Space) -> None:
    for expression in ("replicas_num>=2 && geo=EU", "geo=EU & replicas_num=2"):
        assert await _answer(expression) == (
            f'{INPUT}. Without it, the call is: expression="geo=EU", replicas_num=2.'
        )
    assert "LABELS" not in labelled.asked


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "expression",
    [
        "providerId=EU AND replicas_num>=2",
        "geo=EU|replicas_num=2",
        f"replicas_num=2 && (providerId='{A}' || providerId='{B}')",
        "replicas_num=2 && country=EU",
    ],
)
async def test_the_call_shown_beside_the_input_is_one_that_is_made(
    labelled: Space, expression: str
) -> None:
    shown = re.search(r'expression="(.+)", replicas_num=(\d+)\.$', await _answer(expression))
    answer = json.loads(await _answer(shown[1], replicas_num=int(shown[2])))
    assert answer["qosRequirementId"] and "read_as" not in answer
    assert "cannot be met" not in answer["note"]


@pytest.mark.asyncio
async def test_many_labels_are_cut_and_the_call_is_not(
    labelled: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def labels(*_: object) -> dict[str, list]:
        return {"geo": ["EU"], "area": [f"{i:03}-{'x' * 50}" for i in range(200)]}

    monkeypatch.setattr(qos, "_space_labels", labels)
    text = await _answer("providerId=EU & replicas_num=2")
    assert len(text) <= qos.MAX_ERROR_CHARS and "geo=EU, " in text.partition("Corrected")[0]
    assert ", and 181 more. Corrected, the call is" in text
    assert text.endswith('Corrected, the call is: expression="geo=EU", replicas_num=2.')


@pytest.mark.asyncio
async def test_a_long_rule_beside_the_input_is_not_repeated(labelled: Space) -> None:
    long = " | ".join(["geo=EU", *(f"site=place-{i}" for i in range(200))])
    assert await _answer(f"{long} | replicas_num=2") == _held()
