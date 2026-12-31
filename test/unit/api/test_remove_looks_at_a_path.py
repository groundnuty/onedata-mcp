"""remove_qos_requirement with a path in the id's place: the server looks (M-252).

Told to remove a rule that the file did not have, a small model put the file's path where the id
belongs and, told only that this is no id, went on to free a site's copy."""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import qos
from test.unit.api.said_support import Fed, app, call, done, fed, refused
from test.unit.k2val.fakefed import Node

__all__ = ["app", "fed"]  # the fixtures

PATH = "/sp/d/a.dat"
PUBLISHED = "is a path, not a QoS requirement id"
LOOKED = "and the server has just looked there: no QoS requirement applies to this"
INSIDE = "Files in it may have rules of their own."


def _requests(fed: Fed) -> int:
    return len(fed.requests)


def _rule(fed: Fed, node: Node, qid: str = "q1") -> None:
    fed.rules[qid] = {
        "fileId": node.fid,
        "expression": "anyStorage",
        "replicasNum": 1,
        "status": "fulfilled",
        "ticks": 0,
    }


async def _refusal(app: FastMCP, qos_id: str) -> str:
    async with Client(app) as client:
        return await refused(client, "remove_qos_requirement", qos_id=qos_id, said_to_stay="")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "written",
    [
        PATH,
        PATH.lstrip("/"),
        f"placement_rule_for_{PATH}",
        f"placement_rule_id_for_{PATH}",
        f"the rule of {PATH}",
        f"  {PATH}\n",
    ],
    ids=["a path", "no leading slash", "behind words", "behind more", "a space", "padded"],
)
async def test_where_nothing_applies_the_server_says_so(
    fed: Fed, app: FastMCP, written: str
) -> None:
    fed.file(PATH)
    said = await _refusal(app, written)
    assert said.startswith("Nothing was removed: qos_id '")
    assert f"It holds the path '{PATH}', {LOOKED} file, neither set on it nor on" in said
    assert said.endswith("There is no rule to remove: tell the user so.")
    assert fed.removals() == []
    assert _requests(fed) == 2  # the file's id, and its attributes


@pytest.mark.asyncio
async def test_of_a_directory_it_says_that_files_in_it_may_have_rules(
    fed: Fed, app: FastMCP
) -> None:
    fed.file(PATH)
    said = await _refusal(app, "rule_of_/sp/d")
    assert f"{LOOKED} directory" in said
    assert said.endswith(f"tell the user so. {INSIDE}")


@pytest.mark.asyncio
@pytest.mark.parametrize("on", ["the file", "a directory above"])
async def test_a_rule_that_applies_leaves_the_refusal_as_it_was(
    fed: Fed, app: FastMCP, on: str
) -> None:
    """And no id is handed out: a directory's rule is to be read before it goes."""
    node = fed.file(PATH)
    _rule(fed, node if on == "the file" else fed.by_path("/sp/d"), "q-held")
    said = await _refusal(app, f"placement_rule_for_{PATH}")
    assert PUBLISHED in said and "q-held" not in said and "looked" not in said
    assert "q-held" in fed.rules


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "written",
    [
        f"placement_rule_for_{PATH}_at_vistula-dc",  # nothing is trimmed
        "placement_rule_for_/sp/d/A.dat",  # no near name is taken
        f"{PATH}/",
        "/sp",
        "/sp/d/../d/a.dat",
        "/sp//d/a.dat",
        "/other/d/a.dat",
        "placement_rule_for/sp/d/a.dat",  # a path without its leading "/", of no space
        "/sp/d/a\nb.dat",
        "/sp/d/" + "a" * qos._LOOKED_PATH_MAX,
    ],
)
async def test_what_holds_no_path_that_exists_is_refused_as_it_was(
    fed: Fed, app: FastMCP, written: str
) -> None:
    fed.file(PATH)
    said = await _refusal(app, written)
    assert "not a QoS requirement id" in said and "looked" not in said


@pytest.mark.asyncio
async def test_the_end_of_a_path_is_not_another_spaces_file(fed: Fed, app: FastMCP) -> None:
    """A path without its leading "/" is read as that alone."""
    fed.add_space("d")
    node = Node(fed.new_id("file"), "a.dat", fed.roots["d"], "REG")
    fed.nodes[node.fid] = node
    said = await _refusal(app, "gone/d/a.dat")
    assert PUBLISHED in said and "looked" not in said


@pytest.mark.asyncio
async def test_a_file_with_another_name_is_not_spoken_for(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other name may stand under a directory with a rule."""
    fed.file(PATH)
    attr = fed._attr
    monkeypatch.setattr(
        fed, "_attr", lambda node, name: 2 if name == "hardlinkCount" else attr(node, name)
    )
    assert PUBLISHED in await _refusal(app, PATH)


@pytest.mark.asyncio
async def test_a_read_that_fails_leaves_the_refusal_as_it_was(fed: Fed, app: FastMCP) -> None:
    fed.file(PATH)
    fed.refuse(lambda request: request.method == "GET")
    said = await _refusal(app, PATH)
    assert PUBLISHED in said and "looked" not in said


@pytest.mark.asyncio
async def test_where_the_session_has_just_added_a_rule_nothing_is_said_of_it(
    fed: Fed, app: FastMCP
) -> None:
    """Though the read should not see it yet."""
    fed.file(PATH)
    async with Client(app) as client:
        await done(
            client, "add_file_qos_requirement", file_id_or_path=PATH, expression="anyStorage"
        )
        fed.rules.clear()  # as a provider that does not report it yet
        said = await refused(client, "remove_qos_requirement", qos_id=PATH, said_to_stay="")
    assert PUBLISHED in said and "looked" not in said


@pytest.mark.asyncio
@pytest.mark.parametrize("written", ["", "providerId=vistula-dc", "the rule of a.dat"])
async def test_a_value_without_a_path_costs_no_request(
    fed: Fed, app: FastMCP, written: str
) -> None:
    async with Client(app) as client:
        failed, _ = await call(client, "remove_qos_requirement", qos_id=written, said_to_stay="")
    assert failed and _requests(fed) == 0
