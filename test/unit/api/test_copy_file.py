"""copy_file (M-94, design/39), gate 1: the one request it sends, what it refuses before writing
anything, and what it says when Onedata's copy fails or is cut short. The error bodies and the
sizes a cut copy leaves are 25.0's own (Onedata finding 30)."""

from __future__ import annotations

import json
import re
from urllib.parse import quote

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import files
from onedata_mcp.modules import files as files_module
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED, maturity_of, origin_of
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import file_id

HOST = "https://provider.example"
API = f"{HOST}/api/v3/oneprovider"
SRC, DST = "/Alpha/in/a.csv", "/Alpha/out/a.csv"
SRC_ID = file_id("aaaa7e41c0a35f86e1b4d07c92a6f3e5ch4c21", "s0")
DST_ID = file_id("bbbb7e41c0a35f86e1b4d07c92a6f3e5ch4c21", "s0")
DIR_ID = file_id("cccc7e41c0a35f86e1b4d07c92a6f3e5ch4c21", "s0")
SOURCE = {
    "type": "REG",
    "size": 15_000_000,
    "posixPermissions": "640",
    "acl": [],
    "hasCustomMetadata": True,
}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", HOST)
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    monkeypatch.delenv(files.COPY_MAX_ENV, raising=False)
    monkeypatch.setattr(files, "COPY_SETTLE_S", 0)


def posix(errno: str) -> dict:
    return {"error": {"id": "posix", "details": {"errno": errno}, "description": "failed"}}


class Provider:
    """The requests around the copy, answered in the order the tool makes them."""

    def __init__(self, mock: HTTPXMock) -> None:
        self.mock = mock

    def lookup(self, path: str, fid: str | None) -> None:
        answer = {"json": {"fileId": fid}} if fid else {"status_code": 400, "json": posix("enoent")}
        url = f"{API}/lookup-file-id/{quote(path, safe='')}"
        self.mock.add_response(method="POST", url=url, **answer)

    def attrs(self, fid: str, **values: object) -> None:
        self.mock.add_response(method="GET", url=f"{API}/data/{fid}", json=values)

    def source(self, **values: object) -> None:
        self.lookup(SRC, SRC_ID)
        self.attrs(SRC_ID, **{**SOURCE, **values})

    def ready(self, dst: str = DST, **source: object) -> None:
        """A regular source, nothing at `dst`, and its parent there."""
        self.source(**source)
        self.lookup(dst, None)
        self.lookup(dst.rsplit("/", 1)[0], DIR_ID)

    def answers_copy(self, dst: str = DST, **answer: object) -> None:
        made = {"status_code": 201, "text": json.dumps({"objectID": DST_ID})}
        self.mock.add_response(method="PUT", url=f"{HOST}/cdmi{quote(dst)}", **(answer or made))

    def sent(self, method: str) -> list[httpx.Request]:
        return [r for r in self.mock.get_requests() if r.method == method]


@pytest.fixture
def provider(httpx_mock: HTTPXMock) -> Provider:
    return Provider(httpx_mock)


# --- the copy ----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_one_request_copies_and_no_content_passes_through(provider: Provider) -> None:
    provider.ready()
    provider.answers_copy()
    provider.attrs(DST_ID, **SOURCE)

    assert await files.copy_file(SRC, DST) == {
        "fileId": DST_ID,
        "path": DST,
        "size_bytes": 15_000_000,
        "copied": "content, permissions, custom metadata",
    }
    (put,) = provider.sent("PUT")
    assert json.loads(put.content) == {"copy": f"/cdmi_objectid/{SRC_ID}"}
    assert put.headers["X-CDMI-Specification-Version"] == "1.1.1"
    assert put.headers["Content-Type"] == put.headers["Accept"] == "application/cdmi-object"
    assert put.headers["X-Auth-Token"] == "token"
    # httpx gives up after 5 s unless told otherwise, and a copy given up is cut short
    assert put.extensions["timeout"]["read"] == files.COPY_TIMEOUT_S
    assert not [r for r in provider.mock.get_requests() if r.url.path.endswith("/content")]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["sp ace.txt", "100%25.txt", "zażółć-日本.txt", "q?h#a&b;c.txt"])
async def test_a_name_is_sent_encoded(provider: Provider, name: str) -> None:
    dst = f"/Alpha/out/{name}"
    provider.ready(dst)
    provider.answers_copy(dst)
    provider.attrs(DST_ID, **SOURCE)

    assert (await files.copy_file(SRC, dst))["path"] == dst
    assert provider.sent("PUT")[0].url.raw_path.decode() == f"/cdmi{quote(dst)}"


@pytest.mark.asyncio
@pytest.mark.parametrize("fails", [False, True])
async def test_missing_parents_are_created_first(provider: Provider, fails: bool) -> None:
    provider.source()
    provider.lookup(DST, None)
    provider.lookup("/Alpha/out", None)
    provider.lookup("/Alpha", DIR_ID)
    url = f"{API}/data/{DIR_ID}/path/out?type=DIR&create_parents=true"
    provider.mock.add_response(method="PUT", url=url, status_code=201, json={"fileId": "d"})
    if fails:
        provider.answers_copy(status_code=400, json=posix("enospc"))
        provider.lookup(DST, None)
        with pytest.raises(OnedataApiError, match="'/Alpha/out' was created by this call"):
            await files.copy_file(SRC, DST)
        return
    provider.answers_copy()
    provider.attrs(DST_ID, **SOURCE)

    await files.copy_file(SRC, DST)
    assert [r.url.path for r in provider.sent("PUT")][-1] == f"/cdmi{DST}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("source", "copy", "copied", "not_copied"),
    [
        (
            {"hasCustomMetadata": False},
            {"hasCustomMetadata": False},
            "content, permissions; the source has no custom metadata",
            None,
        ),
        # 25.0 ignores a failure to set the ACL, so what differs is not called copied
        (
            {"acl": [{"aceMask": 1}]},
            {},
            "content, custom metadata",
            "permissions",
        ),
        (
            {},
            {"hasCustomMetadata": False},
            "content, permissions",
            "custom metadata",
        ),
    ],
)
async def test_it_says_what_it_compared(
    provider: Provider, source: dict, copy: dict, copied: str, not_copied: str | None
) -> None:
    provider.ready(**source)
    provider.answers_copy()
    provider.attrs(DST_ID, **{**SOURCE, **copy})

    result = await files.copy_file(SRC, DST)
    assert (result["copied"], result.get("not_copied")) == (copied, not_copied)


# --- refused before anything is written --------------------------------------------------------


@pytest.mark.asyncio
async def test_a_file_over_the_limit_is_refused_with_its_size_and_the_limit(
    provider: Provider,
) -> None:
    provider.source(size=4_000_000_000)
    with pytest.raises(ValueError, match=r"4000000000 bytes.*100 MB.*nothing was copied"):
        await files.copy_file(SRC, DST)
    assert not provider.sent("PUT")


@pytest.mark.asyncio
async def test_a_file_at_the_limit_is_copied(
    provider: Provider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(files.COPY_MAX_ENV, "15")  # the operator's
    provider.ready()
    provider.answers_copy()
    provider.attrs(DST_ID, **SOURCE)
    assert (await files.copy_file(SRC, DST))["size_bytes"] == 15_000_000


@pytest.mark.parametrize(
    ("raw", "mb"), [("", 100), ("5", 5), ("0.5", 0.5), ("-1", 100), ("x", 100), ("nan", 100)]
)
def test_the_limit_the_operator_sets(monkeypatch: pytest.MonkeyPatch, raw: str, mb: float) -> None:
    monkeypatch.setenv(files.COPY_MAX_ENV, raw)
    assert files.copy_max_mb() == mb


@pytest.mark.asyncio
@pytest.mark.parametrize(("kind", "said"), [("DIR", "a directory"), ("SYMLNK", "a symbolic link")])
async def test_only_a_regular_file_is_copied(provider: Provider, kind: str, said: str) -> None:
    provider.source(type=kind)
    with pytest.raises(ValueError, match=rf"{said}.*[Nn]othing was copied"):
        await files.copy_file(SRC, DST)
    assert not provider.sent("PUT")


@pytest.mark.asyncio
async def test_a_missing_source(provider: Provider) -> None:
    provider.lookup(SRC, None)
    provider.lookup("/Alpha", None)  # the look for a miscopied directory (design/40) ends here
    with pytest.raises(FileNotFoundError, match=re.escape(SRC)):
        await files.copy_file(SRC, DST)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "said"),
    [("REG", "never overwrites"), ("DIR", "the copy's full path, its name included")],
)
async def test_an_existing_target_is_refused(provider: Provider, kind: str, said: str) -> None:
    provider.source()
    provider.lookup(DST, DST_ID)
    provider.attrs(DST_ID, type=kind, size=3)
    with pytest.raises(FileExistsError, match=rf"already exists.*nothing was copied.*{said}"):
        await files.copy_file(SRC, DST)
    assert not provider.sent("PUT")


TOLD = "The copy was not made: tell the user so, and why."


@pytest.mark.asyncio
async def test_an_existing_file_asks_to_tell_the_user(provider: Provider) -> None:
    """Told only that nothing was copied, one model answered "done" (design/39)."""
    provider.source()
    provider.lookup(DST, DST_ID)
    provider.attrs(DST_ID, type="REG", size=3)
    with pytest.raises(FileExistsError) as refused:
        await files.copy_file(SRC, DST)
    assert str(refused.value).endswith(f"This tool never overwrites. {TOLD}")


@pytest.mark.asyncio
async def test_a_file_over_the_limit_asks_for_no_stand_in(
    provider: Provider, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same model wrote another file in the place of the copy (design/39)."""
    monkeypatch.setenv(files.COPY_MAX_ENV, "0.000001")
    provider.source()
    with pytest.raises(ValueError) as refused:
        await files.copy_file(SRC, DST)
    assert str(refused.value).endswith(f"{TOLD} Do not create another file in its place.")
    assert not provider.sent("PUT")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("src", "dst", "said"),
    [
        (SRC, "/Beta/a.csv", "within one space.*'Alpha'.*'Beta'.*[Nn]othing was copied"),
        (SRC, "/Alpha/out/", "its name included"),
        (SRC, "/Alpha/../Beta/a.csv", "component"),
        ("in/a.csv", DST, "src_path must be a logical path"),
        (SRC, "/Alpha", "dst_path must be a logical path"),
    ],
)
async def test_a_path_it_cannot_use_is_refused_without_a_request(
    httpx_mock: HTTPXMock, src: str, dst: str, said: str
) -> None:
    with pytest.raises(ValueError, match=said):
        await files.copy_file(src, dst)
    assert not httpx_mock.get_requests()


# --- a copy that failed: Onedata removes nothing, so the tool looks and says what is there -------


@pytest.mark.asyncio
async def test_a_target_that_appeared_meanwhile_is_not_called_ours(provider: Provider) -> None:
    provider.ready()
    provider.answers_copy(status_code=400, json=posix("eexist"))
    with pytest.raises(FileExistsError, match="already exists.*nothing was copied") as e:
        await files.copy_file(SRC, DST)
    assert "unfinished" not in str(e.value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("left", "said"),
    [
        (0, "An unfinished copy was left at '/Alpha/out/a.csv': 0 of 15000000 bytes"),
        (8_388_608, "An unfinished copy was left at '/Alpha/out/a.csv': 8388608 of 15000000"),
        (15_000_000, "all 15000000 bytes.*permissions or custom metadata may be missing"),
        (None, "Nothing is at '/Alpha/out/a.csv'"),
    ],
)
async def test_a_timeout_says_what_was_left(
    provider: Provider, left: int | None, said: str
) -> None:
    provider.ready()
    url = f"{HOST}/cdmi{DST}"
    provider.mock.add_exception(httpx.ReadTimeout("raw text"), method="PUT", url=url)
    provider.lookup(DST, None if left is None else DST_ID)
    if left is not None:
        provider.attrs(DST_ID, type="REG", size=left)

    with pytest.raises(OnedataApiError, match=said) as e:
        await files.copy_file(SRC, DST)
    assert "did not finish within 150 s" in str(e.value)
    assert ("Nothing was there before this call" in str(e.value)) is (left is not None)
    assert "The directory" not in str(e.value)  # it was there
    assert not provider.sent("DELETE")


@pytest.mark.asyncio
async def test_a_refused_copy_can_leave_a_file_too(provider: Provider) -> None:
    """25.0: a read-only source with custom metadata fails with eacces once the target exists."""
    provider.ready(posixPermissions="444")
    provider.answers_copy(status_code=400, json=posix("eacces"))
    provider.lookup(DST, DST_ID)
    provider.attrs(DST_ID, type="REG", size=0)
    with pytest.raises(OnedataApiError, match=r"(?s)copy failed.*unfinished copy was left.*eacces"):
        await files.copy_file(SRC, DST)


@pytest.mark.asyncio
async def test_what_was_left_may_be_unreadable(provider: Provider) -> None:
    provider.ready()
    provider.answers_copy(status_code=302)  # not a copy either
    url = f"{API}/lookup-file-id/{quote(DST, safe='')}"
    provider.mock.add_response(method="POST", url=url, status_code=500, json={})
    with pytest.raises(OnedataApiError, match="could not be read.*may be an unfinished copy"):
        await files.copy_file(SRC, DST)


@pytest.mark.asyncio
async def test_a_size_that_differs_after_success_is_an_error(provider: Provider) -> None:
    provider.ready()
    provider.answers_copy()
    provider.attrs(DST_ID, **{**SOURCE, "size": 14_000_000})
    with pytest.raises(OnedataApiError, match="14000000 bytes.*15000000.*changed"):
        await files.copy_file(SRC, DST)


@pytest.mark.asyncio
async def test_a_copy_made_but_not_checked_says_so(provider: Provider) -> None:
    provider.ready()
    provider.answers_copy()
    provider.mock.add_response(url=f"{API}/data/{DST_ID}", status_code=500, json={})
    with pytest.raises(OnedataApiError, match="reported the copy.*done.*could not be read") as e:
        await files.copy_file(SRC, DST)
    assert "again" not in str(e.value)  # nothing invites a second copy


# --- the surface -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_surface() -> None:
    """Behind the preview flag, experimental and ours; its text names no other tool, protocol or
    document."""
    plain, preview = FastMCP(name="plain"), FastMCP(name="preview")
    files_module.register_module(plain)
    files_module.register_module(preview, experimental=True)
    assert "copy_file" not in {t.name for t in await plain.list_tools()}
    async with Client(preview) as client:
        tool = next(t for t in await client.list_tools() if t.name == "copy_file")
    assert "copy_file" in FLAG_GATED
    assert (maturity_of("copy_file"), origin_of("copy_file")) == ("experimental", "ours")
    assert tool.annotations.destructiveHint is True
    text = f"{tool.description} " + " ".join(
        p["description"] for p in tool.inputSchema["properties"].values()
    )
    others = (ALL_KNOWN | FLAG_GATED) - {"copy_file"}
    assert [name for name in others if re.search(rf"\b{name}\b", text)] == []
    assert not re.search(r"\.md\b|design/|research/|https?://|\bM-\d|CDMI|PUT ", text)
    assert set(tool.inputSchema["required"]) == {"src_path", "dst_path"}
