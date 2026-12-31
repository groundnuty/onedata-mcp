"""Before data go to another site, the sites that the files' own metadata name (design/69): one
refusal, and the same call again goes through."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import files, named_sites
from onedata_mcp.session_memory import SessionMemory
from test.unit.api.said_support import Fed, app, call, done, fed, refused
from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID

__all__ = ["app", "fed"]  # the fixtures

HERE, THERE = "vistula-dc", "nordic-marine-dc"
PATH = "/sp/d/a.dat"
TO_THERE = {"file_id_or_path": PATH, "target_provider_id": THERE}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "value",
    [[HERE], HERE, LOCAL_ID, [LOCAL_ID], " Vistula-DC "],
    ids=["a list", "one value", "an id", "a list of ids", "case and spaces"],
)
async def test_a_copy_to_a_site_that_is_not_named_is_refused_once(
    fed: Fed, app: FastMCP, value: Any
) -> None:
    """The key, the value, the site, and that the same call goes through."""
    fed.file(PATH, meta={"sites": value})
    async with Client(app) as client:
        said = await refused(client, "schedule_file_replication", **TO_THERE)
        assert not fed.transfers
        await done(client, "schedule_file_replication", **TO_THERE)
    assert len(fed.transfers) == 1
    assert said.startswith("Nothing was copied yet: the metadata of a.dat say sites = ")
    assert f"sites = {json.dumps(value)}" in said
    assert THERE in said and "make the same call again" in said


@pytest.mark.asyncio
async def test_a_file_given_by_id_is_checked_too(fed: Fed, app: FastMCP) -> None:
    """The same refusal."""
    node = fed.file(PATH, meta={"allowed": [HERE]})
    async with Client(app) as client:
        said = await refused(
            client, "schedule_file_replication", file_id_or_path=node.fid, target_provider_id=THERE
        )
    assert f'allowed = ["{HERE}"]' in said and not fed.transfers


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "meta",
    [
        None,
        {"owner": "ala", "tags": ["raw"], "count": 3, "flags": []},
        {"sites": [HERE, "tape"]},
        {"sites": [HERE, THERE]},
        {"note": f"keep at {HERE}"},
        [HERE],
    ],
    ids=["none", "other keys", "not only sites", "the target too", "in a sentence", "no object"],
)
async def test_what_names_no_other_site_refuses_nothing(fed: Fed, app: FastMCP, meta: Any) -> None:
    """Only a key that holds names of sites and nothing else is read so."""
    fed.file(PATH, meta=meta)
    async with Client(app) as client:
        await done(client, "schedule_file_replication", **TO_THERE)
    assert len(fed.transfers) == 1


@pytest.mark.asyncio
async def test_a_directory_is_read_file_by_file(fed: Fed, app: FastMCP) -> None:
    """The number of files that name other sites, and one of them."""
    fed.file("/sp/d/run/a.dat", meta={"sites": HERE})
    fed.file("/sp/d/run/b.dat", meta={"sites": HERE})
    fed.file("/sp/d/run/c.dat", meta={"sites": [HERE, THERE]})
    fed.file("/sp/d/run/d.dat")
    arguments = {"file_id_or_path": "/sp/d/run", "target_provider_id": THERE}
    async with Client(app) as client:
        said = await refused(client, "schedule_file_replication", **arguments)
    assert "the metadata of 2 files, such as a.dat," in said


@pytest.mark.asyncio
async def test_each_target_is_told_of_once(fed: Fed, app: FastMCP) -> None:
    """A yes for one site is none for another."""
    fed.file(PATH, meta={"sites": "nowhere-else"})  # no site of the space: not read as sites
    fed.file("/sp/d/b.dat", meta={"sites": HERE})
    async with Client(app) as client:
        await done(client, "schedule_file_replication", **TO_THERE)
        b = {"file_id_or_path": "/sp/d/b.dat"}
        await refused(client, "schedule_file_replication", **b, target_provider_id=THERE)
        await done(client, "schedule_file_replication", **b, target_provider_id=HERE)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies", "refusal"),
    [
        ("anyStorage", 2, True),
        ("anyStorage", 1, False),
        (f"providerId={OWNER_ID}", 1, True),
        (f"providerId={LOCAL_ID}", 1, False),
    ],
)
async def test_a_rule_whose_copies_fit_in_the_named_sites_is_added(
    fed: Fed, app: FastMCP, expression: str, copies: int, refusal: bool
) -> None:
    """Refused only when too few of the named sites are among those that the rule may use."""
    fed.file(PATH, meta={"sites": [HERE]})
    arguments = {"file_id_or_path": PATH, "expression": expression, "replicas_num": copies}
    async with Client(app) as client:
        failed, answer = await call(client, "add_file_qos_requirement", **arguments)
        assert failed is refusal, answer
        if refusal:
            assert answer.startswith("No QoS requirement was added yet: ") and not fed.rules
            assert f'sites = ["{HERE}"]' in answer and THERE in answer
            assert "make the same call again" in answer
            await done(client, "add_file_qos_requirement", **arguments)
    assert len(fed.rules) == 1


async def _refuse(fed: Fed, memory: SessionMemory | None, targets: list[str]) -> None:
    node = fed.file(PATH, meta={"sites": HERE})
    await named_sites.refuse_once(node.fid, targets, memory, done="Nothing was copied")


@pytest.mark.asyncio
async def test_without_a_session_nothing_is_refused(fed: Fed) -> None:
    """The same call could not go through later."""
    await _refuse(fed, None, [OWNER_ID])
    assert not fed.requests


@pytest.mark.asyncio
async def test_in_a_space_of_one_site_nothing_is_read(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """There is nowhere else to go."""
    monkeypatch.setattr(Fed, "PROVIDER_NAMES", {LOCAL_ID: HERE})
    await _refuse(fed, SessionMemory(), [OWNER_ID])
    assert not [path for _, _, path in fed.requests if "metadata" in path]


@pytest.mark.asyncio
async def test_metadata_that_cannot_be_read_refuse_nothing(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A check that cannot be made is not made."""

    async def broken(*_: object) -> None:
        raise OSError("no answer")

    monkeypatch.setattr(files, "get_file_metadata", broken)
    await _refuse(fed, SessionMemory(), [OWNER_ID])


@pytest.mark.asyncio
async def test_the_refusal_is_raised_once_by_the_session(fed: Fed) -> None:
    """Also outside the tools."""
    memory = SessionMemory()
    node = fed.file(PATH, meta={"sites": HERE})
    with pytest.raises(ValueError, match="Nothing was copied yet"):
        await named_sites.refuse_once(node.fid, [OWNER_ID], memory, done="Nothing was copied")
    await named_sites.refuse_once(node.fid, [OWNER_ID], memory, done="Nothing was copied")


@pytest.mark.asyncio
async def test_a_yes_for_one_site_is_none_for_a_third(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each site that is not named is asked about."""
    names = {**Fed.PROVIDER_NAMES, "pThird": "third-dc"}
    monkeypatch.setattr(Fed, "PROVIDER_NAMES", names)
    fed.file(PATH, meta={"sites": [HERE]})
    async with Client(app) as client:
        await refused(client, "schedule_file_replication", **TO_THERE)
        await done(client, "schedule_file_replication", **TO_THERE)
        third = {**TO_THERE, "target_provider_id": "third-dc"}
        said = await refused(client, "schedule_file_replication", **third)
    assert "third-dc is not among them" in said


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "refusal"),
    [(f"providerId={LOCAL_ID}", False), ("anyStorage", False), (f"providerId={OWNER_ID}", True)],
)
async def test_two_storages_at_the_named_site(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, expression: str, refusal: bool
) -> None:
    """Two copies can both be there."""
    local = next(s for s in Fed.STORAGES if s["providerId"] == LOCAL_ID)
    monkeypatch.setattr(Fed, "STORAGES", [*Fed.STORAGES, {**local, "id": "st-second"}])
    fed.file(PATH, meta={"sites": [HERE]})
    copies = 1 if refusal else 2
    arguments = {"file_id_or_path": PATH, "expression": expression, "replicas_num": copies}
    async with Client(app) as client:
        failed, answer = await call(client, "add_file_qos_requirement", **arguments)
    assert failed is refusal, answer
    if refusal:
        assert f"and {THERE} is not among them" in answer


@pytest.mark.asyncio
async def test_a_rule_whose_quotes_are_left_out_is_checked_too(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gate's own way to the rule."""
    monkeypatch.setenv("ONEDATA_MCP_SMALL_MODEL_GATES", "UnquoteRuleValues=true")
    fed.file(PATH, meta={"sites": [HERE]})
    fed.refuse(
        lambda r: (
            r.method == "POST"
            and r.url.path.endswith(("/evaluate_qos_expression", "/qos_requirements"))
            and b'\\"' in r.content
        ),
        httpx.Response(400, json={"error": {"id": "invalidQosExpression"}}),
    )
    arguments = {"file_id_or_path": PATH, "expression": f'providerId="{OWNER_ID}"'}
    async with Client(app) as client:
        said = await refused(client, "add_file_qos_requirement", **arguments)
        assert said.startswith("No QoS requirement was added yet: ") and not fed.rules
        await done(client, "add_file_qos_requirement", **arguments)
    assert [r["expression"] for r in fed.rules.values()] == [f"providerId={OWNER_ID}"]


@pytest.mark.asyncio
async def test_a_directorys_own_metadata_name_sites_too(fed: Fed, app: FastMCP) -> None:
    """Its files have none."""
    fed.file("/sp/d/run/a.dat")
    fed.folder("/sp/d/run").meta = {"sites": [HERE]}
    async with Client(app) as client:
        said = await refused(
            client, "schedule_file_replication", **{**TO_THERE, "file_id_or_path": "/sp/d/run"}
        )
    assert "the metadata of run say sites" in said and not fed.transfers


@pytest.mark.asyncio
async def test_a_file_that_cannot_be_read_is_passed_over(fed: Fed, app: FastMCP) -> None:
    """The others are still checked."""
    fed.file("/sp/d/run/a.dat", meta={"sites": [HERE]})
    bad = fed.file("/sp/d/run/b.dat", meta={"x": 1}).fid
    fed.refuse(lambda r: r.url.path.endswith(f"/data/{bad}/metadata/json"))
    async with Client(app) as client:
        said = await refused(
            client, "schedule_file_replication", **{**TO_THERE, "file_id_or_path": "/sp/d/run"}
        )
    assert "the metadata of a.dat say sites" in said


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "said"),
    [
        ("unread", "1 could not be read"),
        ("many", "only the first 50 files were looked at"),
    ],
)
async def test_what_could_not_be_checked_is_said(
    fed: Fed, app: FastMCP, case: str, said: str
) -> None:
    """In the answer of what was done."""
    if case == "unread":
        bad = fed.file("/sp/d/run/a.dat", meta={"x": 1}).fid
        fed.refuse(lambda r: r.url.path.endswith(f"/data/{bad}/metadata/json"))
    else:
        for i in range(60):
            fed.file(f"/sp/d/run/a{i:02}.dat")
    async with Client(app) as client:
        answer = await done(
            client, "schedule_file_replication", **{**TO_THERE, "file_id_or_path": "/sp/d/run"}
        )
    assert answer["sites_not_checked"].endswith(f"{said}.")


@pytest.mark.asyncio
async def test_the_refusal_says_what_it_says(fed: Fed, app: FastMCP) -> None:
    """The ban comes first. With the user's permission first, models made the call again unasked."""
    fed.file(PATH, meta={"sites": [HERE]})
    async with Client(app) as client:
        said = await refused(client, "schedule_file_replication", **TO_THERE)
    assert said == (
        f'Nothing was copied yet: the metadata of a.dat say sites = ["{HERE}"], and {THERE} is not '
        "among them. If that is the list of sites allowed for this file, do not bring it there, "
        "and tell the user. If the user has told you that it is allowed all the same, make the "
        "same call again, and leave the metadata as they are."
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(("files_there", "asked"), [(230, True), (260, False)])
async def test_a_long_directory_is_listed_in_pages(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, files_there: int, asked: bool
) -> None:
    """250 are to be looked at, 200 to a request: the file that names another site is the 230th."""
    monkeypatch.setenv("ONEDATA_MCP_SITE_CHECK_FILES", "250")
    for n in range(files_there):
        named = [HERE] if n == (229 if asked else 255) else [HERE, THERE]
        fed.file(f"/sp/d/run/{n:03}.dat", meta={"sites": named})
    arguments = {"file_id_or_path": "/sp/d/run", "target_provider_id": THERE}
    async with Client(app) as client:
        if asked:
            said = await refused(client, "schedule_file_replication", **arguments)
            assert "the metadata of 229.dat say" in said
        else:
            answer = await done(client, "schedule_file_replication", **arguments)
            assert "only the first 250 files were looked at" in str(answer)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("schedule_file_replication", TO_THERE),
        ("add_file_qos_requirement", {"file_id_or_path": PATH, "expression": "anyStorage"}),
    ],
)
async def test_with_the_question_off_nothing_is_asked_read_or_said(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch, tool: str, arguments: dict[str, Any]
) -> None:
    """M-249: whoever runs a server whose data may go anywhere."""
    monkeypatch.setenv(named_sites.QUESTION_ENV, "off")
    fed.file(PATH, meta={"sites": [HERE]})
    async with Client(app) as client:
        answer = await done(client, tool, **arguments)
    assert "sites" not in json.dumps(answer)
    assert not [path for method, _, path in fed.requests if "/metadata/" in path]


@pytest.mark.parametrize(("value", "on"), [("", True), ("on", True), (" OFF ", False)])
def test_the_question_is_on_unless_it_is_turned_off(value: str, on: bool) -> None:
    assert named_sites.asked({named_sites.QUESTION_ENV: value}) is on
    assert named_sites.asked({}) is True


def test_a_value_that_is_neither_on_nor_off_is_refused() -> None:
    with pytest.raises(ValueError, match="must be on or off"):
        named_sites.asked({named_sites.QUESTION_ENV: "directory"})
