"""What the user says has to stay, before storage is freed at a site and before a rule goes
(design/69)."""

from __future__ import annotations

import pytest
from fastmcp import Client, FastMCP

from onedata_mcp.api import site_storage, trash
from test.unit.api.said_support import Fed, app, app_at, call, done, fed, refused
from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID

__all__ = ["app", "fed"]  # the fixtures

HERE, THERE = "vistula-dc", "nordic-marine-dc"
PATH = "/sp/d/a.dat"


def _at_both(fed: Fed) -> None:
    node = fed.file(PATH, b"abc")
    node.blocks = {LOCAL_ID: [[0, 3]], OWNER_ID: [[0, 3]]}


async def _free(app: FastMCP, site: str, **said: str) -> tuple[bool, object]:
    async with Client(app) as client:
        return await call(client, "free_storage_at_site", file_id_or_path=PATH, site=site, **said)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "said", [f"keep the copy at {HERE}", f"KEEP {HERE.upper()}"], ids=["by name", "in capitals"]
)
async def test_the_only_site_that_the_words_keep_is_not_freed(
    fed: Fed, app: FastMCP, said: str
) -> None:
    """With the other site, which may be the one that is meant."""
    _at_both(fed)
    failed, answer = await _free(app, HERE, said_to_stay=said)
    assert failed and f"the copies at {HERE} have to stay" in answer
    assert f"The other site is {THERE}." in answer and not fed.transfers


def test_a_site_may_be_named_by_its_id(fed: Fed) -> None:
    """An id as Onedata writes them."""
    here, there = "a" * 32 + "ch0001", "b" * 32 + "ch0002"
    site = site_storage._Site(here, {here: HERE, there: THERE})
    with pytest.raises(ValueError, match=f"the copies at {HERE} have to stay"):
        site_storage._refuse_the_site_that_keeps(site, f"the one at {here} stays")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "said",
    [
        {"said_to_stay": f"keep the copy at {THERE}"},
        {"said_to_stay": f"copies at {HERE} and {THERE}"},
        {"said_to_stay": "one full copy"},
        {"said_to_stay": ""},
        {},
    ],
    ids=["the other site", "both sites", "no site", "nothing", "left out"],
)
async def test_any_other_words_refuse_nothing(fed: Fed, app: FastMCP, said: dict) -> None:
    """The site is freed."""
    _at_both(fed)
    failed, answer = await _free(app, HERE, **said)
    assert not failed, answer
    assert answer["freed_files"] == 1


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ("keep the copy at krakow-2", "krakow-2"),
        ("keep the copy at Krakow", "krakow"),
        ("copies at krakow and krakow-2", None),
        ("keep the copy at krakow-20", None),
        ("keep the copy at oldkrakow", None),
    ],
)
def test_a_site_whose_name_holds_anothers_is_told_from_it(
    fed: Fed, said: str, kept: str | None
) -> None:
    """A name is read whole, the longest first."""
    names = {"a" * 32 + "ch0001": "krakow", "b" * 32 + "ch0002": "krakow-2"}
    for pid, name in names.items():
        site = site_storage._Site(pid, names)
        if name == kept:
            with pytest.raises(ValueError, match=f"the copies at {name} have to stay"):
                site_storage._refuse_the_site_that_keeps(site, said)
        else:
            site_storage._refuse_the_site_that_keeps(site, said)


def _rules(fed: Fed) -> tuple[str, str]:
    """A rule on the directory and one on a file in it."""
    node = fed.file(PATH)
    for qid, on in (("q-dir", fed.by_path("/sp/d")), ("q-file", node)):
        fed.rules[qid] = {
            "fileId": on.fid,
            "expression": "anyStorage",
            "replicasNum": 1,
            "status": "fulfilled",
            "ticks": 0,
        }
    return "q-dir", "q-file"


@pytest.mark.asyncio
async def test_a_directorys_rule_stays_while_the_words_keep_something(
    fed: Fed, app: FastMCP
) -> None:
    """It cannot be taken off one file alone."""
    on_dir, _ = _rules(fed)
    async with Client(app) as client:
        said = await refused(
            client, "remove_qos_requirement", qos_id=on_dir, said_to_stay="the file a.dat"
        )
    assert said.startswith("Nothing was removed: this requirement is set on the directory /sp/d,")
    assert '"the file a.dat"' in said and on_dir in fed.rules


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "said",
    [
        {"said_to_stay": ""},
        {"said_to_stay": "Nothing."},
        {"said_to_stay": "no more files"},
        {"said_to_stay": "No."},
        {"said_to_stay": "no files have to stay protected"},
        {"said_to_stay": "No, nothing has to stay protected."},
        {"said_to_stay": "nothing has to stay protected"},
        {"said_to_stay": "nic"},
        {"said_to_stay": "żaden"},
        {"said_to_stay": "Żadne pliki nie muszą zostać chronione."},
        {"said_to_stay": "Nothing needs to be protected any longer."},
        {"said_to_stay": "No files need to be protected on either storage any more."},
        {"said_to_stay": "No, no data needs to stay anywhere!"},
        {},
    ],
)
async def test_words_that_keep_nothing_let_it_go(fed: Fed, app: FastMCP, said: dict) -> None:
    """The directory's rule is removed."""
    on_dir, _ = _rules(fed)
    async with Client(app) as client:
        await done(client, "remove_qos_requirement", qos_id=on_dir, **said)
    assert on_dir not in fed.rules


@pytest.mark.asyncio
async def test_a_files_own_rule_is_not_held(fed: Fed, app: FastMCP) -> None:
    """Only a directory's covers more than was spoken of."""
    _, on_file = _rules(fed)
    async with Client(app) as client:
        await done(client, "remove_qos_requirement", qos_id=on_file, said_to_stay="the rest")
    assert on_file not in fed.rules


@pytest.mark.asyncio
async def test_after_the_session_added_a_rule_the_directorys_may_go(fed: Fed, app: FastMCP) -> None:
    """What stays may now have its own."""
    on_dir, _ = _rules(fed)
    words = {"qos_id": on_dir, "said_to_stay": "the file a.dat"}
    async with Client(app) as client:
        await refused(client, "remove_qos_requirement", **words)
        await done(
            client, "add_file_qos_requirement", file_id_or_path=PATH, expression="anyStorage"
        )
        await done(client, "remove_qos_requirement", **words)
    assert on_dir not in fed.rules


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "said",
    [
        "the files must stay protected",
        "nothing but a.dat",
        "not the calibration",
        "No, all files must stay protected",
        "No. The files must stay.",
        "no, the files stay protected",
        "not the calibration",
        f"No copies need to stay outside {HERE}.",
        "Nothing needs to be protected any longer, but a.dat does.",
        "Nothing needs to be protected any longer except a.dat",
        "Nothing needs to be protected anywhere else",
        "Nothing needs to be protected any longer. Keep a.dat.",
        "Nothing needs to be protected excluding a.dat",
        "nothing has to be lost",
    ],
)
async def test_words_that_name_something_keep_the_directorys_rule(
    fed: Fed, app: FastMCP, said: str
) -> None:
    """A word that says nothing has to stand with words that add nothing."""
    on_dir, _ = _rules(fed)
    async with Client(app) as client:
        await refused(client, "remove_qos_requirement", qos_id=on_dir, said_to_stay=said)
    assert on_dir in fed.rules


@pytest.mark.asyncio
async def test_the_same_call_made_again_is_refused_again(fed: Fed, app: FastMCP) -> None:
    on_dir, _ = _rules(fed)
    words = {"qos_id": on_dir, "said_to_stay": "not the calibration"}
    async with Client(app) as client:
        for _ in range(2):
            await refused(client, "remove_qos_requirement", **words)
    assert on_dir in fed.rules


@pytest.mark.asyncio
async def test_a_rule_added_elsewhere_lifts_nothing(fed: Fed, app: FastMCP) -> None:
    """Only one on something under that directory."""
    on_dir, _ = _rules(fed)
    fed.file("/sp/other/x.dat")
    words = {"qos_id": on_dir, "said_to_stay": "the file a.dat"}
    async with Client(app) as client:
        await done(
            client,
            "add_file_qos_requirement",
            file_id_or_path="/sp/other/x.dat",
            expression="anyStorage",
        )
        await refused(client, "remove_qos_requirement", **words)
    assert on_dir in fed.rules


@pytest.mark.asyncio
async def test_a_directorys_rule_is_refused_without_a_tool_that_is_not_offered(fed: Fed) -> None:
    alone = app_at(trash.TRASH_ONLY)
    alone.local_provider.remove_tool("add_file_qos_requirement")
    on_dir, _ = _rules(fed)
    async with Client(alone) as client:
        said = await refused(
            client, "remove_qos_requirement", qos_id=on_dir, said_to_stay="the file a.dat"
        )
    assert said.endswith('"the file a.dat". Tell the user so.') and on_dir in fed.rules
