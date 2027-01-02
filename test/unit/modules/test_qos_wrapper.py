"""`remove_qos_requirement` as a model sees it: through the MCP client, errors included.

The API-level error paths are in `test/unit/api/test_qos.py`; these check that the text a model
receives tells it how to fix the call, holds no host, and that a success says what was removed
(M-198; where the requirement was set is in `test_where_a_requirement_is_set.py`).
"""

from __future__ import annotations

import re

import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import qos as qos_module
from onedata_mcp.token_policy import WRITE_TOOL_NAMES
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED
from onedata_mcp.utils import MAX_ERROR_CHARS, OnedataApiError
from test.unit.object_ids import object_id

HOST = "provider.example"
QOS_URL = f"https://{HOST}/api/v3/oneprovider/qos_requirements"
QID = "c84f669f9522c46976fee490d80651f0"
FILE_OF_F = "f0"  # the id of /space/f, where a test fakes the summary
PEER_DOMAIN = "provider-b.default.svc.cluster.local"  # a peer, not a configured host
# Where an id is found, without naming a tool (which may not be offered alongside).
WHERE = "QoS requirement ids are the keys of `requirements` in its QoS summary"


@pytest.fixture
def qos_mcp(monkeypatch: pytest.MonkeyPatch) -> FastMCP:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", f"https://{HOST}")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    look_up = qos_module._file_id_for

    async def file_id_for(value: str, *args: object, **more: object) -> str:
        """The path that the tests of a faked summary give needs no look-up."""
        return FILE_OF_F if value == "/space/f" else await look_up(value, *args, **more)

    monkeypatch.setattr(qos_module, "_file_id_for", file_id_for)
    mcp = FastMCP(name="onedata-mcp-test")
    mcp.add_middleware(InputNames())
    qos_module.register_module(mcp)
    return mcp


async def _call(mcp: FastMCP, qos_id: str):
    """A removal; what the requirement is could not be read before it."""

    async def unread(_: str) -> dict:
        raise OnedataApiError("not read")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(qos_module, "get_qos_requirement", unread)
        async with Client(mcp) as client:
            result = await client.call_tool(
                "remove_qos_requirement", {"qos_id": qos_id}, raise_on_error=False
            )
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return result, text


@pytest.mark.asyncio
async def test_it_is_a_write_tool_annotated_destructive(qos_mcp: FastMCP) -> None:
    async with Client(qos_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "remove_qos_requirement")
    assert tool.annotations is not None and tool.annotations.destructiveHint is True
    assert "remove_qos_requirement" in WRITE_TOOL_NAMES
    assert list(tool.inputSchema["properties"]) == ["qos_id", "said_to_stay"]  # no list to cap


@pytest.mark.asyncio
async def test_the_description_follows_the_surface_rules(qos_mcp: FastMCP) -> None:
    """design/10, gate 2: it says what it returns, names no other tool (one may not be offered
    alongside it) and cites no document the model cannot read."""
    async with Client(qos_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "remove_qos_requirement")
    field = tool.inputSchema["properties"]["qos_id"]["description"]
    text = f"{tool.description} {field}"

    assert "Returns what was removed and where it was set" in text
    assert "parent directories" in text  # an inherited rule affects every file under it
    others = (ALL_KNOWN | FLAG_GATED) - {"remove_qos_requirement"}
    assert [name for name in others if name in text] == []
    assert not re.search(r"\.md\b|design/|https?://|§|\bM-\d", text)


@pytest.mark.asyncio
async def test_a_removal_says_what_was_removed(qos_mcp: FastMCP, httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="DELETE", url=f"{QOS_URL}/{QID}", status_code=204)

    result, text = await _call(qos_mcp, QID)

    assert result.is_error is False
    assert result.structured_content == {"removed": QID}


@pytest.mark.asyncio
async def test_an_unknown_id_tells_the_model_where_the_ids_are(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="DELETE",
        url=f"{QOS_URL}/{QID}",
        status_code=404,
        json={"error": {"id": "notFound", "description": "The resource could not be found."}},
    )
    httpx_mock.add_response(  # the id has the form of one cut short: no ending to try (M-145)
        method="GET", url=QOS_URL.replace("qos_requirements", "spaces"), json=[]
    )

    result, text = await _call(qos_mcp, QID)

    assert result.is_error is True
    assert f"No QoS requirement with id '{QID}' exists" in text
    # says where the ids are, and nothing about a file that it has not looked at (M-252)
    assert "That does not say whether a rule is set. The ids are the keys of `requirements`" in text
    assert HOST not in text


@pytest.mark.asyncio
async def test_a_path_that_is_not_there_is_refused_after_one_look(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(  # M-252: the server looks at the path in the id's place
        method="POST",
        url=re.compile(rf"https://{HOST}/api/v3/oneprovider/lookup-file-id/.+"),
        status_code=400,
        json={"error": {"id": "posix", "details": {"errno": "enoent"}}},
    )

    result, text = await _call(qos_mcp, "/space/logs/log_20200107.dat")

    assert result.is_error is True
    assert "is a path, not a QoS requirement id" in text
    assert WHERE in text
    assert [r.method for r in httpx_mock.get_requests()] == ["POST"]


@pytest.mark.asyncio
async def test_a_permission_error_says_a_retry_will_not_help(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(
        method="DELETE",
        url=f"{QOS_URL}/{QID}",
        status_code=403,
        json={"error": {"id": "forbidden", "description": "You are not authorized."}},
    )

    result, text = await _call(qos_mcp, QID)

    assert result.is_error is True
    assert "Not allowed to remove QoS requirement" in text and "will not help" in text
    assert HOST not in text


@pytest.mark.asyncio
async def test_an_html_404_does_not_say_the_requirement_is_gone(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """A gateway's page, not an Onedata error: the model is told to check, not that it is gone."""
    httpx_mock.add_response(
        method="DELETE",
        url=f"{QOS_URL}/{QID}",
        status_code=404,
        text=f"<html>nginx: no route on {HOST}</html>",
        headers={"Content-Type": "text/html"},
    )

    result, text = await _call(qos_mcp, QID)

    assert result.is_error is True
    assert "Onedata answered 404 without saying the requirement is missing" in text
    assert "may have been removed" not in text and "No QoS requirement with id" not in text
    assert HOST not in text and "<html>" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [301, 302, 308])
async def test_a_redirect_is_an_error_not_an_empty_success(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock, status: int
) -> None:
    """Without this a provider's redirect would read to the model as a completed removal."""
    httpx_mock.add_response(
        method="DELETE",
        url=f"{QOS_URL}/{QID}",
        status_code=status,
        headers={"Location": f"https://{HOST}/elsewhere"},
    )

    result, text = await _call(qos_mcp, QID)

    assert result.is_error is True
    assert f"Onedata answered {status}, not 204" in text
    assert "removal is not confirmed" in text and "may still exist" in text
    assert HOST not in text and "https://" not in text
    assert len(httpx_mock.get_requests()) == 1  # the redirect was not followed


@pytest.mark.asyncio
async def test_the_complete_message_holds_no_host_or_url_and_no_long_id_in_full(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """No ONEDATA_MCP_NODE_NAMES: a hostname-bearing body, an id of 300 characters. This is the
    message the model reads, tool-call prefix and all."""
    long_id = "d" * 300
    httpx_mock.add_response(
        method="DELETE",
        url=f"{QOS_URL}/{long_id}",
        status_code=404,
        json={
            "error": {
                "id": "notFound",
                "description": (
                    f"No such requirement at {HOST}:8443; see "
                    f"https://{HOST}/api/v3/x or http://other.example/y. " + "z" * 5000
                ),
                "ctx": {"serviceDomain": PEER_DOMAIN},
            }
        },
    )

    result, text = await _call(qos_mcp, long_id)

    assert result.is_error is True
    assert text.startswith("Error calling tool 'remove_qos_requirement': No QoS requirement")
    assert HOST not in text and "other.example" not in text and "://" not in text
    assert PEER_DOMAIN not in text
    assert long_id not in text and "d" * 129 not in text
    assert len(text) <= MAX_ERROR_CHARS + len("Error calling tool 'remove_qos_requirement': ")


@pytest.mark.asyncio
async def test_an_id_with_whitespace_inside_or_a_qos_expression_is_refused_without_a_request(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    for bad, word in (
        ("c84f 669f", "has whitespace inside"),
        ("providerId=p123", "looks like a QoS expression"),
        ("c84f\\669f", "has a backslash"),
    ):
        result, text = await _call(qos_mcp, bad)
        assert result.is_error is True
        assert word in text and WHERE in text
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_an_id_with_surrounding_whitespace_is_stripped_and_removed(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="DELETE", url=f"{QOS_URL}/{QID}", status_code=204)

    result, text = await _call(qos_mcp, f" {QID}\n")

    assert result.is_error is False and result.structured_content == {"removed": QID}


@pytest.mark.asyncio
async def test_get_qos_requirement_refuses_the_same_ids_with_a_hint(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """The stable getter shares the guard: its answer for a wrong kind of id changed."""
    httpx_mock.add_response(
        method="GET", url=f"{QOS_URL}/{QID}", json={"qosRequirementId": QID, "status": "pending"}
    )
    async with Client(qos_mcp) as client:
        result = await client.call_tool(
            "get_qos_requirement", {"qos_id": "providerId=p123"}, raise_on_error=False
        )
        ok = await client.call_tool(
            "get_qos_requirement", {"qos_id": f"  {QID} "}, raise_on_error=False
        )
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    assert result.is_error is True
    assert "looks like a QoS expression" in text and WHERE in text
    assert ok.is_error is False  # the surrounding whitespace was stripped: the id was found
    assert ok.structured_content["qosRequirementId"] == QID
    assert len(httpx_mock.get_requests()) == 1


@pytest.mark.asyncio
async def test_the_summary_carries_replicas_num_from_25_0s_replicas_num(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """get_file_qos_summary's description promises `replicas_num` per rule; Onedata 25.0's
    requirement record names it `replicasNum` (seen live 2026-11-21)."""

    async def summary(_: str, **__: object) -> dict:  # copied_id=True from the tool (#33)
        return {"status": "fulfilled", "requirements": {QID: "fulfilled"}}

    async def detail(qid: str) -> dict:
        return {"qosRequirementId": qid, "expression": "anyStorage", "replicasNum": 2}

    monkeypatch.setattr(qos_module, "get_file_qos_summary", summary)
    monkeypatch.setattr(qos_module, "get_qos_requirement", detail)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    rule = result.structured_content["requirements"][QID]
    assert rule["replicas_num"] == 2 and rule["expression"] == "anyStorage"
    assert "meaning" not in result.structured_content  # a requirement is behind the status


HERE_ONLY = "'fulfilled' here says nothing about where its data are."
NO_REQUIREMENT = (
    "No QoS requirement applies to this file (inherited ones included), so there is no rule to "
    "remove from it: if the task is to remove one, change nothing and tell the user that there is "
    f"none. {HERE_ONLY}"
)
OF_A_DIRECTORY = (
    "No QoS requirement applies to this directory: none is set on it or on a directory above it. "
    f"Files and directories in it may have rules of their own. {HERE_ONLY}"
)
TYPE_NOT_READ = (
    "No QoS requirement applies here: none is set on it or on a directory above it. If it is a "
    f"directory, files and directories in it may have rules of their own. {HERE_ONLY}"
)


def _of_kind(monkeypatch: pytest.MonkeyPatch, kind: str | None) -> None:
    async def attributes(_: str, **__: object) -> dict:
        if kind is None:
            raise RuntimeError("not read")
        return {"type": kind}

    monkeypatch.setattr(qos_module, "get_file_attributes", attributes)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "meaning"),
    [
        ("DIR", OF_A_DIRECTORY),
        ("REG", NO_REQUIREMENT),
        ("SYMLNK", TYPE_NOT_READ),
        (None, TYPE_NOT_READ),
    ],
    ids=["a directory", "a file", "a link", "not read"],
)
async def test_a_summary_with_no_rule_claims_no_more_than_was_read(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, kind: str | None, meaning: str
) -> None:
    """M-262: what to do about a removal is said of a file; the rules of what lies in a directory
    are not read, so no step is named there."""

    async def summary(_: str, **__: object) -> dict:
        return {"status": "fulfilled", "requirements": {}}

    monkeypatch.setattr(qos_module, "get_file_qos_summary", summary)
    _of_kind(monkeypatch, kind)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    assert result.structured_content["meaning"] == meaning


@pytest.mark.asyncio
async def test_a_summary_with_no_requirement_says_what_its_status_means(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SF2 (design/16): `"status": "fulfilled"` with nothing behind it was read as "the file is
    stored here"."""

    async def summary(_: str, **__: object) -> dict:  # copied_id=True from the tool (#33)
        return {"status": "fulfilled", "requirements": {}}

    monkeypatch.setattr(qos_module, "get_file_qos_summary", summary)
    _of_kind(monkeypatch, "REG")
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    assert result.structured_content == {
        "file": "/space/f",
        "status": "fulfilled",
        "requirements": {},
        "meaning": NO_REQUIREMENT,
    }


@pytest.mark.asyncio
async def test_the_meaning_quotes_the_status_the_summary_gave(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def summary(_: str, **__: object) -> dict:  # copied_id=True from the tool (#33)
        return {"status": "impossible", "requirements": {}}

    monkeypatch.setattr(qos_module, "get_file_qos_summary", summary)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    assert result.structured_content["meaning"].endswith(
        "'impossible' here says nothing about where its data are."
    )
    assert "note" not in result.structured_content  # no requirement is listed as impossible


# --- M-119 (design/32): a summary with an `impossible` requirement says that waiting is no use ---

_ONE = (
    "too few of the space's storages match its expression for the copies it asks for. Waiting "
    "does not change this. A different requirement is evaluated on its own; this one stays "
    "impossible, and so does the file's status, until the space's storages change or it is "
    "removed."
)
_SEVERAL = (
    "for each, too few of the space's storages match its expression for the copies it asks for. "
    "Waiting does not change this. A different requirement is evaluated on its own; these stay "
    "impossible, and so does the file's status, until the space's storages change or they are "
    "removed."
)


def _listing(monkeypatch: pytest.MonkeyPatch, status: str, statuses: tuple[str, ...]) -> None:
    async def summary(_: str, **__: object) -> dict:  # copied_id=True from the tool (#33)
        return {"status": status, "requirements": {f"q{i}": s for i, s in enumerate(statuses)}}

    async def detail(qid: str) -> dict:
        return {"qosRequirementId": qid, "expression": "anyStorage", "replicasNum": 2}

    monkeypatch.setattr(qos_module, "get_file_qos_summary", summary)
    monkeypatch.setattr(qos_module, "get_qos_requirement", detail)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "statuses, note",
    [
        (("impossible",), f"The requirement is impossible: {_ONE}"),
        (("pending", "impossible"), f"1 of the 2 requirements is impossible: {_ONE}"),
        (("impossible", "impossible"), f"2 of the 2 requirements are impossible: {_SEVERAL}"),
        (
            ("impossible", "pending", "impossible"),
            f"2 of the 3 requirements are impossible: {_SEVERAL}",
        ),
    ],
    ids=["one-of-one", "one-of-two", "two-of-two", "two-of-three"],
)
async def test_a_summary_says_how_many_requirements_are_impossible_and_that_waiting_is_no_use(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, statuses: tuple[str, ...], note: str
) -> None:
    _listing(monkeypatch, "impossible", statuses)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    answer = result.structured_content
    assert answer["note"] == note and list(answer)[-1] == "note"
    # the rest as before
    assert answer["status"] == "impossible"
    assert [r["status"] for r in answer["requirements"].values()] == list(statuses)
    assert list(answer["requirements_flat"].values()) == list(statuses)
    # no tool, operator or operand a model could copy (M-118); P3's reader looks for two words
    text = answer["note"]
    assert not set("&|\\=/") & set(text) and "anyStorage" not in text
    assert [name for name in ALL_KNOWN | FLAG_GATED if name in text] == []
    assert "transfer" not in text.lower() and "fulfilled" not in text.lower()


# --- M-128 (design/41): a requirement that is met is said first ---


def _rules(monkeypatch: pytest.MonkeyPatch, rules: dict[str, tuple[str, str, int] | str]) -> None:
    """The file's requirements: id -> (status, expression, copies), or the status alone when the
    requirement's record cannot be read."""

    async def summary(_: str, **__: object) -> dict:
        flat = {qid: rule if isinstance(rule, str) else rule[0] for qid, rule in rules.items()}
        return {"status": "impossible", "requirements": flat}

    async def detail(qid: str) -> dict:
        rule = rules[qid]
        if isinstance(rule, str):
            raise RuntimeError("unread")
        return {"qosRequirementId": qid, "expression": rule[1], "replicasNum": rule[2]}

    monkeypatch.setattr(qos_module, "get_file_qos_summary", summary)
    monkeypatch.setattr(qos_module, "get_qos_requirement", detail)


_CANNOT = ("impossible", "(geo=EU&providerId=a1)", 2)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rules, first, then",
    [
        # Bielik's PP-A5: the right rule beside older ones that cannot be met
        (
            {"q0": _CANNOT, "q1": ("fulfilled", "(providerId=a1|providerId=b2)", 2), "q2": _CANNOT},
            "Fulfilled: q1 (providerId=a1|providerId=b2, 2 copies). The impossible requirements "
            "do not undo that.",
            f"2 of the 3 requirements are impossible: {_SEVERAL}",
        ),
        # PP-P3 after the right rule: the fixture's one-copy rule after it, its copies said
        (
            {
                "q0": ("fulfilled", "providerId=b2", 1),
                "q1": _CANNOT,
                "q2": ("fulfilled", "geo=EU", 2),
            },
            "Fulfilled: q2 (geo=EU, 2 copies), q0 (providerId=b2, 1 copy). The impossible "
            "requirement does not undo that.",
            f"1 of the 3 requirements is impossible: {_ONE}",
        ),
        # a nested expression is given as Onedata prints it; a pending one is not called met
        (
            {
                "q0": ("fulfilled", "((providerId=a1|providerId=b2)&geo=EU)", 2),
                "q1": _CANNOT,
                "q2": ("pending", "geo=EU", 2),
            },
            "Fulfilled: q0 (((providerId=a1|providerId=b2)&geo=EU), 2 copies). The impossible "
            "requirement does not undo that.",
            f"1 of the 3 requirements is impossible: {_ONE}",
        ),
        # many: three, and how many more
        (
            {"q9": _CANNOT, **{f"q{i}": ("fulfilled", "geo=EU", 2) for i in range(5)}},
            "Fulfilled: q0 (geo=EU, 2 copies), q1 (geo=EU, 2 copies), q2 (geo=EU, 2 copies), and 2 "
            "more. The impossible requirement does not undo that.",
            f"1 of the 6 requirements is impossible: {_ONE}",
        ),
    ],
    ids=["bielik", "and-one-copy", "nested", "many"],
)
async def test_what_is_met_is_said_first_when_others_cannot_be(
    qos_mcp: FastMCP,
    monkeypatch: pytest.MonkeyPatch,
    rules: dict[str, tuple[str, str, int]],
    first: str,
    then: str,
) -> None:
    _rules(monkeypatch, rules)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    answer = result.structured_content
    assert answer["note"] == f"{first} {then}"  # M-119's note whole, after it
    # before the number of copies too (M-136): the note is what ends the adding, only when first
    assert list(answer) == [
        *("note", "file", "summary", "expressions"),  # the note still leads (M-128)
        *("status", "requirements", "requirements_flat"),
    ]
    assert result.content[0].text.startswith('{"note":"Fulfilled: ')  # what a model reads first
    assert answer["status"] == "impossible"  # Onedata's own word is not changed
    for qid, rule in rules.items():  # an impossible one is never among the met
        assert answer["requirements"][qid]["status"] == rule[0]
        assert rule[0] == "fulfilled" or qid not in first
    # P3's reader looks for "fulfilled" in the model's answer. The word is not new to it here: the
    # statuses below the note have it whenever the note does. M-119's own part stays without it.
    assert "fulfilled" not in then.lower() and "transfer" not in answer["note"].lower()
    assert [name for name in ALL_KNOWN | FLAG_GATED if name in answer["note"]] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rules",
    [
        # one copy is in place and two were asked for: PP-P3 before the right rule
        {"q0": ("fulfilled", "providerId=b2", 1), "q1": _CANNOT},
        # not known whether it is as much as was asked for
        {"q0": "fulfilled", "q1": _CANNOT},
        {"q0": ("fulfilled", "providerId=b2", 2), "q1": "impossible"},
    ],
    ids=["fewer-copies", "met-unread", "impossible-unread"],
)
async def test_less_than_what_is_impossible_is_not_said_first(
    qos_mcp: FastMCP,
    monkeypatch: pytest.MonkeyPatch,
    rules: dict[str, tuple[str, str, int] | str],
) -> None:
    """Told so first, models that were asked for two copies stopped at one (design/41)."""
    _rules(monkeypatch, rules)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    answer = result.structured_content
    assert answer["note"] == f"1 of the 2 requirements is impossible: {_ONE}"
    known = all(isinstance(rule, tuple) for rule in rules.values())
    copies = ["summary", "expressions"] if known else []
    assert list(answer) == ["file", *copies, "status", "requirements", "requirements_flat", "note"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("copies", "summary"),
    [
        ([1], "The one requirement on it asks for 1 copy."),
        ([3], "The one requirement on it asks for 3 copies."),
        ([1, 1], "Each of the 2 requirements on it asks for 1 copy."),
        ([2, 2, 2], "Each of the 3 requirements on it asks for 2 copies."),
        ([2, 1], "The 2 requirements on it ask for 1 to 2 copies each."),
        ([1, 3, 2], "The 3 requirements on it ask for 1 to 3 copies each."),
        ([], None),
        ([1, None], None),  # one record was not read: its number is not known
    ],
)
async def test_the_summary_first_says_how_many_copies_the_requirements_ask_for(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, copies: list[int | None], summary: str | None
) -> None:
    """M-136 (design/43), and nothing else in the answer changes."""
    _rules(
        monkeypatch,
        {f"q{i}": ("fulfilled", "geo=EU", n) if n else "fulfilled" for i, n in enumerate(copies)},
    )
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    answer = result.structured_content
    assert answer.get("summary") == summary
    if summary:
        assert answer["expressions"] == ["geo=EU"] * len(copies)  # M-154
        assert list(answer) == [
            *("file", "summary", "expressions"),
            *("status", "requirements", "requirements_flat"),
        ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status, statuses",
    [
        ("fulfilled", ("fulfilled",)),
        ("pending", ("pending",)),
        ("pending", ("fulfilled", "pending")),
    ],
)
async def test_a_summary_with_nothing_impossible_has_no_note(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, status: str, statuses: tuple[str, ...]
) -> None:
    _listing(monkeypatch, status, statuses)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    assert "note" not in result.structured_content


@pytest.mark.asyncio
async def test_the_note_costs_no_request_and_needs_no_rules_record(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    """The count is the summary's own statuses: one summary read and one record per requirement,
    as before, and a record that cannot be read does not lose the note."""
    other = "d95a770a0633d57087100000000000ff"
    httpx_mock.add_response(
        method="GET",
        url=f"https://{HOST}/api/v3/oneprovider/data/{FILE_ID}/qos/summary",
        json={"status": "impossible", "requirements": {QID: "impossible", other: "fulfilled"}},
    )
    httpx_mock.add_response(method="GET", url=f"{QOS_URL}/{QID}", status_code=500)
    httpx_mock.add_response(
        method="GET",
        url=f"{QOS_URL}/{other}",
        json={"qosRequirementId": other, "expression": "anyStorage", "replicasNum": 1},
    )
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": FILE_ID})
    assert result.structured_content["note"] == f"1 of the 2 requirements is impossible: {_ONE}"
    assert sorted(r.url.path.rsplit("/", 2)[-1] for r in httpx_mock.get_requests()) == sorted(
        ["summary", QID, other]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body", [{"status": "fulfilled"}, {"requirements": None}, {"requirements": []}]
)
async def test_a_summary_without_a_requirements_mapping_is_passed_on_unchanged(
    qos_mcp: FastMCP, monkeypatch: pytest.MonkeyPatch, body: dict
) -> None:
    """Only an empty mapping is "no requirement": a missing or malformed one is not claimed to
    be one."""

    async def summary(_: str, **__: object) -> dict:  # copied_id=True from the tool (#33)
        return body

    monkeypatch.setattr(qos_module, "get_file_qos_summary", summary)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    assert "meaning" not in (result.structured_content or {})


SPACE_ID = "9JO5__9nL1b01YEvwnft1r20gwgwlkIp19ND_n8hgxs"
_PAYLOAD = f"guid#t_w-ghd1c7eDoMvTmo-gW_3aszvpHkGzy6Xw4#{SPACE_ID}".encode()
FILE_ID = object_id(_PAYLOAD)
SPACE_URL = f"https://{HOST}/api/v3/oneprovider/spaces/{SPACE_ID}"
PROVIDERS = [
    {"providerId": "pLocal0123456789abcdef", "providerName": "provider-a"},
    {"providerId": "pOwner0123456789abcdef", "providerName": "provider-b"},
]


@pytest.mark.asyncio
@pytest.mark.parametrize("copies", [1, 2])
async def test_adding_a_rule_by_a_providers_name_goes_through_and_says_so_last(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock, copies: int
) -> None:
    """M-132 (design/43), as the model gets it through the tool; and two copies at the one
    provider, which cannot be met, so no rule is made (M-182)."""
    httpx_mock.add_response(method="GET", url=SPACE_URL, json={"providers": PROVIDERS})
    httpx_mock.add_response(
        method="POST",
        url=f"{SPACE_URL}/evaluate_qos_expression",
        match_json={"expression": "providerId=pLocal0123456789abcdef"},
        json={"matchingStorageBackends": [{"id": "st1"}]},
        is_reusable=True,  # once more for the sites it names (design/69), where one is added
    )
    if copies == 1:
        httpx_mock.add_response(
            method="POST", url=QOS_URL, json={"qosRequirementId": QID}, status_code=201
        )
        httpx_mock.add_response(method="GET", url=f"{QOS_URL}/{QID}", json={"status": "fulfilled"})

    async with Client(qos_mcp) as client:
        result = await client.call_tool(
            "add_file_qos_requirement",
            {
                "file_id_or_path": FILE_ID,
                "expression": "providerId=provider-a",
                "replicas_num": copies,
            },
            raise_on_error=False,
        )

    if copies == 2:
        assert result.is_error and "its expression matches 1 storage" in result.content[0].text
        return
    body = result.structured_content
    assert list(body)[-1] == "read_as" and body["read_as"] == (
        'expression="providerId=pLocal0123456789abcdef": the provider\'s name was read as its id.'
    )
    assert body["status"] == "fulfilled" and body["note"].startswith("Its status, read ")


@pytest.mark.asyncio
async def test_adding_a_rule_by_a_providers_id_goes_through(
    qos_mcp: FastMCP, httpx_mock: HTTPXMock
) -> None:
    httpx_mock.add_response(method="GET", url=SPACE_URL, json={"providers": PROVIDERS})
    httpx_mock.add_response(
        method="POST", url=QOS_URL, json={"qosRequirementId": QID}, status_code=201
    )
    # the rule's expression is evaluated first (M-93, M-182): one storage matches, one copy asked
    httpx_mock.add_response(
        method="POST",
        url=f"{SPACE_URL}/evaluate_qos_expression",
        json={"matchingStorageBackends": [{"id": "st1"}]},
        is_reusable=True,  # once more for the sites it names (design/69)
    )
    # since M-99 (design/26) the rule's status is then read by the tool: fulfilled at once
    httpx_mock.add_response(
        method="GET",
        url=f"{QOS_URL}/{QID}",
        json={"qosRequirementId": QID, "status": "fulfilled"},
    )

    async with Client(qos_mcp) as client:
        result = await client.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": FILE_ID, "expression": "providerId=pLocal0123456789abcdef"},
        )

    content = result.structured_content
    assert content["qosRequirementId"] == QID and content["status"] == "fulfilled"


@pytest.mark.asyncio
async def test_adding_a_requirement_names_no_other_tool(qos_mcp: FastMCP) -> None:
    """M-81: the description named get_file_qos_summary and list_space_transfers, which RC, RCp
    and RCi do not offer beside it; Inkling called them 7 times in 4 trials (design/10, gate 2:
    a description names no tool that may not be offered beside it). It says what to poll."""
    async with Client(qos_mcp) as client:
        tool = next(t for t in await client.list_tools() if t.name == "add_file_qos_requirement")
    text = tool.description or ""
    assert not any(name in text for name in ALL_KNOWN | FLAG_GATED)
    # nor does any field's text (the review: `expression` still named list_space_providers)
    for name, prop in tool.inputSchema["properties"].items():
        field_text = prop.get("description", "")
        assert not any(t in field_text for t in ALL_KNOWN | FLAG_GATED), name
    assert "poll the file's QoS summary or the space's transfers" in " ".join(text.split())


# --- the site's name beside the only rule's provider (M-155) ----------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("expression", ["providerId=a1", "(providerId=a1)", "providerId = a1"])
async def test_the_only_rule_for_one_provider_names_it(
    monkeypatch: pytest.MonkeyPatch, qos_mcp: FastMCP, expression: str
) -> None:
    async def name(provider_id: str) -> str:
        assert provider_id == "a1"
        return "vistula-dc"

    _rules(monkeypatch, {"q0": ("fulfilled", expression, 1)})
    monkeypatch.setattr(qos_module, "provider_name", name)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    answer = result.structured_content
    assert answer["summary"] == "The one requirement on it asks for 1 copy."
    assert list(answer)[-2:] == ["requirements_flat", "asks_for_a_copy_at"]
    assert answer["asks_for_a_copy_at"] == "vistula-dc"
    assert answer["expressions"] == [expression]  # reported as it is


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rules",
    [
        {"q0": ("fulfilled", "geo=EU", 1)},
        {"q0": ("fulfilled", "(providerId=a1|providerId=b2)", 1)},
        {"q0": ("fulfilled", "providerId=a1&anyStorage", 1)},
        {"q0": ("fulfilled", "providerId=a1", 1), "q1": ("fulfilled", "providerId=b2", 1)},
        {"q0": "fulfilled"},
    ],
)
async def test_any_other_rules_ask_for_no_name(
    monkeypatch: pytest.MonkeyPatch, qos_mcp: FastMCP, rules: dict[str, tuple[str, str, int] | str]
) -> None:
    async def name(_: str) -> str:
        pytest.fail("no request for a name")

    _rules(monkeypatch, rules)
    monkeypatch.setattr(qos_module, "provider_name", name)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    assert "asks_for_a_copy_at" not in result.structured_content


@pytest.mark.asyncio
async def test_a_provider_without_a_known_name_is_not_named(
    monkeypatch: pytest.MonkeyPatch,
    qos_mcp: FastMCP,
) -> None:
    async def name(_: str) -> None:
        return None

    _rules(monkeypatch, {"q0": ("fulfilled", "providerId=a1", 1)})
    monkeypatch.setattr(qos_module, "provider_name", name)
    async with Client(qos_mcp) as client:
        result = await client.call_tool("get_file_qos_summary", {"file_id_or_path": "/space/f"})
    assert "asks_for_a_copy_at" not in result.structured_content
