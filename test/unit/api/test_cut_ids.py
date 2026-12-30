"""M-108 (batch 8, design/28): an Onedata id cut short of its `ch…` ending, said so after
get_qos_requirement's not-found, never refused for its shape. get_transfer and
remove_qos_requirement say nothing of it (design/31).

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
from onedata_mcp.inputs import InputNames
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
    server.add_middleware(InputNames())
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
    exist. The hint first, then Onedata's own message; the second request looks for its ending."""
    httpx_mock.add_response(
        method="GET", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=[])  # no ending to try (M-145)

    text = await _error(mcp, "get_qos_requirement", {"qos_id": RULE_CUT})

    assert text.startswith(f"No QoS requirement has the id '{RULE_CUT}'. {FACT_32} {COPY_AGAIN} [")
    assert "The requested resource could not be found." in text
    assert "(status=404)" in text and HOST not in text
    assert len(httpx_mock.get_requests()) == 2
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
async def test_a_whole_id_of_no_rule_says_where_the_ids_are(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """One digit changed, or a rule that is gone: nothing about the value says which (design/60)."""
    value = RULE[:5] + ("0" if RULE[5] != "0" else "1") + RULE[6:]
    httpx_mock.add_response(url=f"{QOS_URL}/{value}", status_code=404, json=NOT_FOUND)

    text = await _error(mcp, "get_qos_requirement", {"qos_id": value})

    assert text.startswith(
        f"No QoS requirement has the id '{value}' now. A file's current QoS requirement ids are "
        "the keys of `requirements` in its QoS summary. [Onedata API request failed: GET "
    )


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
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=[])  # no ending to try (M-145)

    text = await _error(mcp, "get_qos_requirement", {"qos_id": f"  {RULE_CUT}\n"})

    assert text.startswith(f"No QoS requirement has the id '{RULE_CUT}'. {FACT_32}")


# --- remove_qos_requirement and get_transfer say nothing of a cut id (design/31) -----------------


@pytest.mark.asyncio
async def test_a_removal_of_a_cut_id_states_no_fact_about_it(
    mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="DELETE", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )
    httpx_mock.add_response(  # read before the removal, to say what was removed (M-198)
        method="GET", url=f"{QOS_URL}/{RULE_CUT}", status_code=404, json=NOT_FOUND
    )
    httpx_mock.add_response(method="GET", url=f"{BASE}/spaces", json=[])  # no ending to try (M-145)

    text = await _error(mcp, "remove_qos_requirement", {"qos_id": RULE_CUT})

    assert text.startswith(f"No QoS requirement with id '{RULE_CUT}' exists")
    assert "38-character" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [TRANSFER_CUT, TRANSFER[:33]])
async def test_a_cut_transfer_id_reads_as_any_id_not_found(
    mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{BASE}/transfers/{value}", status_code=404, json=NOT_FOUND
    )

    text = await _error(mcp, "get_transfer", {"transfer_id": value})

    assert text.startswith(
        f"This provider reports no transfer with id '{value}'; the id may be mis-copied. "
        f"{TRANSFER_COPY_AGAIN} ["
    )
    assert "The requested resource could not be found." in text and HOST not in text
    assert "38-character" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [TRANSFER[:34], TRANSFER[:36], TRANSFER + "-x"])
async def test_a_value_no_transfer_id_can_be_is_refused_before_any_request(
    mcp: FastMCP, httpx_mock: HTTPXMock, value: str
) -> None:
    text = await _error(mcp, "get_transfer", {"transfer_id": value})

    assert text == (
        f"'{value}' is not a valid Onedata transfer id: a character may be missing, extra or "
        f"changed. {TRANSFER_COPY_AGAIN}"
    )
    assert httpx_mock.get_requests() == []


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
    removal = list(tools["remove_qos_requirement"].inputSchema["properties"])
    assert removal == ["qos_id", "said_to_stay"]


# --- after the external review: the branches left untested ------------------------------------


def test_a_33_character_value_not_ending_in_c_draws_no_fact() -> None:
    assert cut_key_fact(RULE_CUT + "a") is None
    assert cut_key_fact(RULE_CUT + "c") is not None
