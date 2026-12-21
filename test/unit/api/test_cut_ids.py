"""M-108 (batch 8, design/28): an Onedata id cut short of its `ch…` ending, said so after a
not-found, never refused for its shape.

Onedata 25.0's transfer, QoS requirement, space and provider ids are 32 hex characters, "ch" and
four more (cluster-worker's `datastore_key`); a key with no label is 32 characters and can be real
(a QoS requirement of a space whose id has none: `qos_entry:create` makes it adjacent to the
space's id). Ministral wrote such ids cut to their first 32 characters, Granite to 33 (its `c`
kept); Gemma E4B sent one transfer id cut so 15 times after the general mis-copy words. The values
here are the recorded ones (`hpc4-backfill-stable-ministral` ST2 #1 and ST4 #0,
`hpc4-backfill-readiness-granite` REo #0).
"""

from __future__ import annotations

import re

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos, transfers
from onedata_mcp.modules import qos as qos_module
from onedata_mcp.modules import transfers as transfers_module
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import OnedataApiError, cut_key_fact

HOST = "provider.example"
BASE = f"https://{HOST}/api/v3/oneprovider"
QOS_URL = f"{BASE}/qos_requirements"

# ST2 #1: the brief's rule id, and the 32 characters Ministral sent
RULE = "77be68849074d249356c5132c45c40c8checbc"
RULE_CUT = RULE[:32]
# ST4 #0: the listing's transfer id, and the 32 characters Ministral sent
TRANSFER = "e1010e852ed7432e96bd9ddca78cdce7ch6ee3"
TRANSFER_CUT = TRANSFER[:32]
# REo #0: the local provider's id, and the 33 characters Granite sent
PROVIDER = "ac76d1873069fae136a2c734be3fac66ch3003"

# Onedata 25.0's answer to a GET of an id nothing has, as recorded (ST2 #1)
NOT_FOUND = {
    "error": {"id": "notFound", "description": "The requested resource could not be found."}
}
FACT_32 = (
    "This value is 32 characters and does not end with 'ch' and four hex characters, as "
    "Onedata's 38-character ids do."
)
COPY_AGAIN = "Copy the id exactly as it was given to you or as an earlier answer showed it."
TRANSFER_COPY_AGAIN = "Copy it exactly as it was given to you or as an earlier answer showed it."
# PPAM's P3 reads "transfer" or "fulfilled" in an answer as the rule's effect, and P5 its
# conflict words; models echo a hint's words, so the QoS hint holds none of them
PPAM_WORDS = ("transfer", "fulfilled", "conflict", "mutual", "exclusive", "incompatible", "cannot")


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


@pytest.fixture
def mcp() -> FastMCP:
    server = FastMCP(name="onedata-mcp-test")
    qos_module.register_module(server)
    transfers_module.register_module(server)
    return server


async def _error(mcp: FastMCP, tool: str, arguments: dict) -> str:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments, raise_on_error=False)
    assert result.is_error is True
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    prefix = f"Error calling tool '{tool}': "
    assert text.startswith(prefix)
    return text[len(prefix) :]


# --- the fact itself ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        RULE_CUT,  # Ministral: the 32 random characters
        PROVIDER[:33],  # Granite: its `c` kept, 33 characters, all hex
        PROVIDER[:34],  # "...ch"
        PROVIDER[:35],
        PROVIDER[:37],
        RULE_CUT.upper(),
    ],
)
def test_a_38_character_id_cut_at_or_after_its_32nd_character_is_said_so(value: str) -> None:
    assert cut_key_fact(value) == (
        f"This value is {len(value)} characters and does not end with 'ch' and four hex "
        "characters, as Onedata's 38-character ids do."
    )


@pytest.mark.parametrize(
    "value",
    [
        RULE,  # whole
        RULE_CUT[:31],  # shorter than the random part: another slip, not this shape
        RULE + "a",
        RULE_CUT + "x",
        RULE_CUT + "chx",
        f" {RULE_CUT}",  # judged as sent: the stated length would not be the value's
        "providerId=" + RULE_CUT,
        "",
        "g" * 32,
    ],
)
def test_any_other_value_draws_no_fact(value: str) -> None:
    assert cut_key_fact(value) is None


def test_the_fact_names_no_tool_says_nothing_of_a_fault_and_holds_no_ppam_keyword() -> None:
    """M-69: words read as "the id I was given is malformed" sent models to the user."""
    fact = cut_key_fact(RULE_CUT) or ""
    assert [name for name in ALL_KNOWN | FLAG_GATED if name in fact] == []
    assert not re.search(r"malformed|invalid|not valid|typo|wrong|given", fact, re.I)
    assert not [w for w in PPAM_WORDS if w in fact.lower()]


# --- get_qos_requirement -----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_st2s_cut_rule_id_is_answered_with_what_it_lacks(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """ST2 #1 and #4: Onedata's raw 404 came back, and Ministral answered that the rule does not
    exist. One request, as before; the hint first, then Onedata's own message."""
    httpx_mock.add_response(
        method="GET", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "get_qos_requirement", {"qos_id": RULE_CUT})

    assert text.startswith(f"No QoS requirement has the id '{RULE_CUT}'. {FACT_32} {COPY_AGAIN} [")
    assert "The requested resource could not be found." in text
    assert "(status=404)" in text and HOST not in text
    assert len(httpx_mock.get_requests()) == 1
    hint = text.split(" [", 1)[0]
    assert not [w for w in PPAM_WORDS if w in hint.lower()]
    assert [name for name in ALL_KNOWN | FLAG_GATED if name in hint] == []


@pytest.mark.asyncio
async def test_the_whole_id_is_read_as_before(mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    body = {"qosRequirementId": RULE, "replicasNum": 2, "status": "fulfilled"}
    httpx_mock.add_response(method="GET", url=f"{QOS_URL}/{RULE}", json=body)

    async with Client(mcp) as client:
        result = await client.call_tool("get_qos_requirement", {"qos_id": RULE})

    assert result.structured_content == body


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("value", "status", "body"),
    [
        # a whole-length id with one digit changed: not this shape, Onedata's answer as before
        (RULE[:5] + ("0" if RULE[5] != "0" else "1") + RULE[6:], 404, NOT_FOUND),
        # the cut shape, but no structured not-found: nothing is claimed
        (RULE_CUT, 403, {"error": {"id": "forbidden", "description": "Not allowed."}}),
        (RULE_CUT, 404, {"unexpected": True}),
        (RULE_CUT, 500, NOT_FOUND),
    ],
)
async def test_any_other_answer_passes_on_as_onedata_gave_it(
    mcp: FastMCP, httpx_mock: HTTPXMock, value: str, status: int, body: dict
) -> None:
    httpx_mock.add_response(method="GET", url=f"{QOS_URL}/{value}", status_code=status, json=body)

    text = await _error(mcp, "get_qos_requirement", {"qos_id": value})

    assert text.startswith("Onedata API request failed: GET /qos_requirements/")
    assert "38-character" not in text and "Copy the id" not in text


@pytest.mark.asyncio
async def test_the_apis_other_callers_get_onedatas_answer_unchanged(httpx_mock: HTTPXMock) -> None:
    """The status wait, the summary's records and the benchmark pass ids Onedata gave them."""
    httpx_mock.add_response(
        method="GET", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )

    with pytest.raises(OnedataApiError) as excinfo:
        await qos.get_qos_requirement(RULE_CUT)

    assert str(excinfo.value).startswith("Onedata API request failed")


@pytest.mark.asyncio
async def test_the_surrounding_whitespace_is_stripped_before_the_length_is_stated(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "get_qos_requirement", {"qos_id": f"  {RULE_CUT}\n"})

    assert text.startswith(f"No QoS requirement has the id '{RULE_CUT}'. {FACT_32}")


# --- remove_qos_requirement --------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_removal_of_a_cut_id_keeps_removed_already_and_adds_the_fact(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """A 32-character id can be real (a space whose id has no label), so "removed already" is
    still one of the possibilities; the fact about the value is added to it."""
    httpx_mock.add_response(
        method="DELETE", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "remove_qos_requirement", {"qos_id": RULE_CUT})

    assert text.startswith(
        f"No QoS requirement with id '{RULE_CUT}' exists: it may have been removed already, or "
        f"the value is not a QoS requirement id (a file id is not one). {FACT_32} A file's "
        "current QoS requirement ids are the keys of `requirements` in its QoS summary. ["
    )


@pytest.mark.asyncio
async def test_a_removal_of_a_whole_id_not_found_reads_as_before(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="DELETE", url=f"{QOS_URL}/{RULE}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "remove_qos_requirement", {"qos_id": RULE})

    assert text.startswith(
        f"No QoS requirement with id '{RULE}' exists: it may have been removed already, or "
        "the value is not a QoS requirement id (a file id is not one). A file's current QoS "
        "requirement ids are the keys of `requirements` in its QoS summary. ["
    )


# --- get_transfer --------------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [TRANSFER_CUT, TRANSFER[:33]])
async def test_a_cut_transfer_id_is_answered_with_what_it_lacks(
    mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    """ST4 #0 (Ministral) and PP-P4 #0 (Gemma E4B, 15 times): the general mis-copy words, then
    the same 32 characters again from Gemma. The fact comes first now."""
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{value}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "get_transfer", {"transfer_id": value})

    fact = cut_key_fact(value)
    assert text.startswith(
        f"This provider reports no transfer with id '{value}'. {fact} The id may be "
        f"mis-copied. {TRANSFER_COPY_AGAIN} ["
    )
    assert "The requested resource could not be found." in text and HOST not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [TRANSFER[:34], TRANSFER[:36]])
async def test_a_transfer_id_cut_inside_its_ending_is_refused_before_any_request_with_the_fact(
    mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    text = await _error(mcp, "get_transfer", {"transfer_id": value})

    assert text == (
        f"'{value}' is not a valid Onedata transfer id: a character may be missing, extra or "
        f"changed. {cut_key_fact(value)} {TRANSFER_COPY_AGAIN}"
    )
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_a_refused_value_of_another_shape_reads_as_before(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    text = await _error(mcp, "get_transfer", {"transfer_id": TRANSFER + "-x"})

    assert text == (
        f"'{TRANSFER}-x' is not a valid Onedata transfer id: a character may be missing, extra "
        f"or changed. {TRANSFER_COPY_AGAIN}"
    )


@pytest.mark.asyncio
async def test_the_transfer_apis_other_callers_get_onedatas_answer_unchanged(
    httpx_mock: HTTPXMock,
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{TRANSFER_CUT}", status_code=404, json=NOT_FOUND
    )

    with pytest.raises(OnedataApiError) as excinfo:
        await transfers.get_transfer(TRANSFER_CUT)

    assert str(excinfo.value).startswith("Onedata API request failed")


# --- the surface ---------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_description_or_input_schema_changed(mcp: FastMCP) -> None:
    async with Client(mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    description = tools["get_qos_requirement"].description
    assert description == "Get detail for a single QoS requirement by its id."
    assert list(tools["get_qos_requirement"].inputSchema["properties"]) == ["qos_id"]
    assert list(tools["get_transfer"].inputSchema["properties"]) == ["transfer_id"]
    assert list(tools["remove_qos_requirement"].inputSchema["properties"]) == ["qos_id"]


# --- after the external review: the branches left untested ------------------------------------


def test_a_33_character_value_not_ending_in_c_draws_no_fact() -> None:
    assert cut_key_fact(RULE_CUT + "a") is None
    assert cut_key_fact(RULE_CUT + "c") is not None


@pytest.mark.asyncio
async def test_a_whole_transfer_id_not_found_reads_as_before(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{TRANSFER}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "get_transfer", {"transfer_id": TRANSFER})

    assert text.startswith(
        f"This provider reports no transfer with id '{TRANSFER}'; the id may be mis-copied. "
        f"{TRANSFER_COPY_AGAIN} ["
    )
    assert "38-character" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body", "opening"),
    [
        (403, {"error": {"id": "forbidden", "description": "No."}}, "Not allowed to remove"),
        (404, {"unexpected": True}, "Onedata answered 404 without saying"),
    ],
)
async def test_a_removal_of_a_cut_id_without_a_structured_not_found_states_no_fact(
    mcp: FastMCP, httpx_mock: HTTPXMock, status: int, body: dict, opening: str
) -> None:
    httpx_mock.add_response(
        method="DELETE", url=f"{QOS_URL}/{RULE_CUT}", status_code=status, json=body
    )

    text = await _error(mcp, "remove_qos_requirement", {"qos_id": f" {RULE_CUT} "})

    assert text.startswith(opening)
    assert "38-character" not in text


@pytest.mark.asyncio
async def test_the_removal_hint_names_no_tool_and_holds_no_ppam_keyword(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="DELETE", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "remove_qos_requirement", {"qos_id": f"  {RULE_CUT}"})

    hint = text.split(" [", 1)[0]
    assert FACT_32 in hint  # the stripped value's length
    assert not [w for w in PPAM_WORDS if w in hint.lower()]
    assert [name for name in ALL_KNOWN | FLAG_GATED if name in hint] == []
