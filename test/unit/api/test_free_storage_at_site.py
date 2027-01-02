"""free_storage_at_site (design/64) against a fake that evicts as Onedata 25.0 was seen to
(finding 31): the transfer says `completed` whether or not anything went, an eviction shortly after
a copy does nothing, a rule keeps its copy without a word, and an eviction that works takes 10 s."""

from __future__ import annotations

import json
import re

import httpx
import pytest
from fastmcp import Client, FastMCP
from pytest_httpx import HTTPXMock

from onedata_mcp.api import lost_writes, site_storage
from onedata_mcp.inputs import InputNames
from onedata_mcp.modules import files as file_tools
from onedata_mcp.modules import qos as qos_tools
from onedata_mcp.modules import transfers as transfer_tools
from onedata_mcp.tool_call import ToolCalls
from onedata_mcp.tool_maturity import ALL_KNOWN, FLAG_GATED, maturity_of, origin_of
from test.unit.object_ids import file_id

HERE, THERE = "a" * 32 + "ch0001", "b" * 32 + "ch0002"
NAMES = {HERE: "vistula-dc", THERE: "nordic-marine-dc"}
SPACE = "d" * 32 + "ch00aa"
TOOL = "free_storage_at_site"
DIR = "/sp/run"
READING = "Reading a file's content at vistula-dc copies it back there"


class Clock:
    now = 0.0

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


class Fed:
    """Files by path, with the blocks each site holds, and evictions on the fake clock."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.ids = {DIR: self._id(1)}
        self.held: dict[str, dict[str, list[list[int]]]] = {}
        self.sizes: dict[str, int] = {}
        self.rules: dict[str, dict] = {}
        self.transfers: list[dict] = []
        self.synced_at = 0.0  # an eviction before this does nothing
        self.takes = 10.0
        self.posts: list[dict] = []
        self.answers: list = []  # to the next POSTs; in a tuple: made, and its answer lost
        self.unread: set[str] = set()  # providers whose entries cannot be read
        self.inaccessible: list[str] = []

    @staticmethod
    def _id(n: int) -> str:
        return file_id(f"{n:032x}", SPACE)

    def file(
        self, name: str, size: int = 100, *, here: int | None = None, there=None, under: str = DIR
    ) -> str:
        path = f"{under}/{name}"
        self.ids[path], self.sizes[path] = self._id(len(self.ids) + 1), size
        spans = {HERE: size if here is None else here, THERE: size if there is None else there}
        self.held[path] = {p: [[0, n]] if n else [] for p, n in spans.items()}
        return path

    def rule(self, path: str, expression: str, matches: list[str], copies: int = 1) -> str:
        """A rule that Onedata meets with this site's storage."""
        qos_id = f"{len(self.rules) + 1:032x}ch00aa"
        self.rules[qos_id] = {
            "path": path,
            "expression": expression,
            "matches": matches,
            "replicasNum": copies,
        }
        return qos_id

    def _rules_on(self, path: str) -> list[str]:
        return [
            q
            for q, r in self.rules.items()
            if path == r["path"] or path.startswith(r["path"] + "/")
        ]

    def evict(self, body: dict) -> str:
        path = next(p for p, i in self.ids.items() if i == body["fileId"])
        site = body["evictingProviderId"]
        goes = []
        for f, held in self.held.items():
            inside = f == path or f.startswith(path + "/")
            elsewhere = any(held[o] == held[site] for o in NAMES if o != site)
            ruled = site == HERE and self._rules_on(f)
            if inside and held[site] and elsewhere and not ruled:
                goes.append(f)
        if self.clock.now < self.synced_at:
            goes = []
        ends = self.clock.now + (self.takes if goes else 0.4)
        tid = f"{len(self.transfers) + 1:032x}ch0000"
        self.transfers.append(
            {"id": tid, "site": site, "files": goes, "status": "evicting", "ends": ends}
        )
        return tid

    def _settle(self) -> None:
        for t in self.transfers:
            if t["status"] == "evicting" and self.clock.now >= t["ends"]:
                for path in t["files"]:
                    self.held[path][t["site"]] = []
                t["status"] = "completed"

    def _post(self, body: dict) -> httpx.Response:
        self.posts.append(body)
        answer = self.answers.pop(0) if self.answers else None
        if isinstance(answer, tuple):
            self.evict(body)
            answer = answer[0]
        if isinstance(answer, Exception):
            raise answer
        return answer or httpx.Response(201, json={"transferId": self.evict(body)})

    def _files(self, entry: str, asked: dict) -> httpx.Response:
        inside = [f for f in sorted(self.held) if f.startswith(entry + "/")]
        start = int(asked.get("token") or 0)
        page = [
            {
                "path": f.removeprefix(entry + "/"),
                "fileId": self.ids[f],
                "type": "REG",
                "size": self.sizes[f],
            }
            for f in inside[start : start + asked["limit"]]
        ]
        end = start + len(page)
        body = {
            "files": page,
            "inaccessiblePaths": self.inaccessible,
            "nextPageToken": str(end) if end < len(inside) else None,
            "isLast": end >= len(inside),
        }
        return httpx.Response(200, json=body)

    def _distribution(self, entry: str) -> httpx.Response:
        per: dict[str, dict] = {}
        for p in NAMES:
            stored = {f"st{p[:4]}": {"success": True, "blocks": self.held[entry][p]}}
            per[p] = {
                "success": True,
                "virtualSize": self.sizes[entry],
                "distributionPerStorageBackend": stored,
            }
            if p in self.unread:
                per[p] = {"success": False, "error": {"id": "internalServerError"}}
        return httpx.Response(200, json={"type": "REG", "distributionPerProvider": per})

    def _data(self, entry: str, rest: str, request: httpx.Request) -> httpx.Response:
        if rest == "/qos/summary":
            rules = dict.fromkeys(self._rules_on(entry), "pending")
            return httpx.Response(200, json={"requirements": rules, "status": "pending"})
        if rest == "/files":
            return self._files(entry, json.loads(request.content))
        if rest == "/distribution":
            return self._distribution(entry)
        kind = "REG" if entry in self.held else "DIR"
        size = self.sizes.get(entry, sum(self.sizes.values()))
        return httpx.Response(200, json={"path": entry, "type": kind, "size": size})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self._settle()
        path = request.url.path.split("/api/v3/oneprovider", 1)[-1]
        if path.startswith("/lookup-file-id/"):
            wanted = path.removeprefix("/lookup-file-id/").rstrip("/")
            wanted = wanted if wanted.startswith("/") else f"/{wanted}"
            if wanted in self.ids:
                return httpx.Response(200, json={"fileId": self.ids[wanted]})
            missing = {"error": {"id": "posix", "details": {"errno": "enoent"}}}
            return httpx.Response(400, json=missing)
        if path == f"/spaces/{SPACE}":
            providers = [{"providerId": p, "providerName": n} for p, n in NAMES.items()]
            return httpx.Response(200, json={"spaceId": SPACE, "providers": providers})
        if path == f"/spaces/{SPACE}/evaluate_qos_expression":
            asked = json.loads(request.content)["expression"]
            rule = next(r for r in self.rules.values() if r["expression"] == asked)
            found = [{"id": f"st{p[:4]}", "providerId": p} for p in rule["matches"]]
            return httpx.Response(200, json={"matchingStorageBackends": found})
        if path == "/transfers":
            return self._post(json.loads(request.content))
        if m := re.fullmatch(r"/transfers/([^/]+)", path):
            status = next(t["status"] for t in self.transfers if t["id"] == m[1])
            return httpx.Response(200, json={"type": "eviction", "transferStatus": status})
        if m := re.fullmatch(r"/qos_requirements/([^/]+)", path):
            rule = self.rules[m[1]]
            body = {k: rule[k] for k in ("expression", "replicasNum")}
            return httpx.Response(200, json={**body, "qosRequirementId": m[1], "status": "pending"})
        m = re.fullmatch(r"/data/([^/]+)(/.*)?", path)
        entry = next((p for p, i in self.ids.items() if m and i == m[1]), None)
        if entry is None:
            return httpx.Response(404, json={"error": {"id": "notFound"}})
        return self._data(entry, m[2] or "", request)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(site_storage, "_monotonic", lambda: clock.now)
    monkeypatch.setattr(site_storage, "_sleep", clock.sleep)
    monkeypatch.setattr(lost_writes, "SETTLE_S", 0.0)
    return clock


@pytest.fixture
def fed(clock: Clock, httpx_mock: HTTPXMock, monkeypatch: pytest.MonkeyPatch) -> Fed:
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")
    fed = Fed(clock)
    httpx_mock.add_callback(fed, is_reusable=True, is_optional=True)
    return fed


@pytest.fixture
def app() -> FastMCP:
    app = FastMCP(name="test")
    app.add_middleware(InputNames())
    app.add_middleware(ToolCalls())
    file_tools.register_module(app)
    qos_tools.register_module(app)
    transfer_tools.register_module(app)
    return app


async def _free(app: FastMCP, what: str = DIR, site: str = "vistula-dc") -> tuple[bool, dict | str]:
    async with Client(app) as client:
        result = await client.call_tool(
            TOOL, {"file_id_or_path": what, "site": site}, raise_on_error=False
        )
    text = result.content[0].text
    return result.is_error, text if result.is_error else json.loads(text)


# --- what it is asked for ------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_directorys_files_are_freed_in_one_call_and_the_answer_says_where_they_stay(
    fed: Fed, app: FastMCP, clock: Clock
) -> None:
    for i in range(4):
        fed.file(f"step_{i}.dat", 100 + i)
    is_error, answer = await _free(app)
    assert not is_error
    assert answer == {
        "site": "vistula-dc",
        "freed_files": 4,
        "freed_bytes": 406,
        "complete_copies_at": ["nordic-marine-dc"],
        "note": "vistula-dc no longer holds data of these 4 files. The files themselves stay: each "
        f"is complete at nordic-marine-dc. {READING}; get_file_distribution shows where its data "
        "are without that.",
    }
    (sent,) = fed.posts
    assert (sent["type"], sent["dataSourceType"]) == ("eviction", "file")
    assert (sent["fileId"], sent["evictingProviderId"]) == (fed.ids[DIR], HERE)
    assert "replicatingProviderId" not in sent
    assert 10 <= clock.now < 14


@pytest.mark.asyncio
async def test_the_answer_names_no_tool_that_is_not_offered(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    fed.file("a.dat")
    alone = FastMCP(name="alone")
    alone.add_middleware(InputNames())
    alone.add_middleware(ToolCalls())
    transfer_tools.register_module(alone)
    _, answer = await _free(alone)
    assert answer["note"].endswith(f"{READING}.")


@pytest.mark.asyncio
@pytest.mark.parametrize("site", ["vistula-dc", HERE, " vistula-dc "])
@pytest.mark.parametrize("by_id", [False, True])
async def test_one_file_by_path_or_id_and_a_site_by_name_or_id(
    fed: Fed, app: FastMCP, site: str, by_id: bool
) -> None:
    path, other = fed.file("a.dat"), fed.file("b.dat")
    is_error, answer = await _free(app, fed.ids[path] if by_id else path, site)
    assert not is_error and (answer["freed_files"], answer["site"]) == (1, "vistula-dc")
    assert "no longer holds data of this file. The file itself stays: it is" in answer["note"]
    assert fed.held[path][HERE] == [] and fed.held[other][HERE]


@pytest.mark.asyncio
async def test_after_a_copy_just_made_it_tries_again_by_itself(
    fed: Fed, app: FastMCP, clock: Clock
) -> None:
    """Onedata does nothing for some 8 s after a replication and says `completed` (finding 31)."""
    fed.file("a.dat")
    fed.synced_at = 9.0
    is_error, answer = await _free(app)
    assert not is_error and answer["freed_files"] == 1
    assert len(fed.posts) >= 3 and clock.now < 30
    assert all(t["status"] == "completed" for t in fed.transfers)  # one at a time


@pytest.mark.asyncio
async def test_a_status_of_failed_is_no_proof_either(fed: Fed, app: FastMCP) -> None:
    """Of two evictions at once the second fails, and the copy is gone (finding 31)."""
    path = fed.file("a.dat")
    evict = fed.evict

    def twin(body: dict) -> str:
        made = evict(body)
        fed.held[path][HERE] = []  # another eviction took it meanwhile
        fed.transfers[-1] |= {"status": "failed", "files": []}
        return made

    fed.evict = twin  # type: ignore[method-assign]
    is_error, answer = await _free(app, path)
    assert not is_error and answer["freed_files"] == 1 and len(fed.posts) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("what", ["file", "directory", "empty directory"])
async def test_nothing_there_is_a_plain_answer(fed: Fed, app: FastMCP, what: str) -> None:
    path = DIR if what == "empty directory" else fed.file("a.dat", here=0)
    is_error, answer = await _free(app, path if what == "file" else DIR)
    assert not is_error and not fed.posts
    assert (answer["freed_files"], answer["freed_bytes"]) == (0, 0)
    assert "there was nothing to free" in answer["note"] and READING not in answer["note"]
    assert answer["complete_copies_at"] == ([] if what.startswith("empty") else [NAMES[THERE]])


@pytest.mark.asyncio
async def test_a_part_that_the_site_holds_goes_too_and_only_it_is_counted(
    fed: Fed, app: FastMCP
) -> None:
    part = fed.file("a.dat", 100, here=40)
    fed.file("b.dat", 70, here=0)
    evict = fed.evict

    def as_onedata(body: dict) -> str:  # it asks whether the other site has these blocks
        fed.held[part][THERE] = [[0, 40]]
        made = evict(body)
        fed.held[part][THERE] = [[0, 100]]
        return made

    fed.evict = as_onedata  # type: ignore[method-assign]
    _, answer = await _free(app)
    assert (answer["freed_files"], answer["freed_bytes"]) == (1, 40)


# --- refusals, before anything is changed --------------------------------------------------------


@pytest.mark.asyncio
async def test_the_only_complete_copy_is_refused_and_the_way_to_move_it_is_shown(
    fed: Fed, app: FastMCP
) -> None:
    path = fed.file("a.dat", there=0)
    is_error, said = await _free(app, path)
    assert is_error and not fed.posts
    assert f"Nothing was removed: vistula-dc has the only complete copy of '{path}'" in said
    assert "removing it would lose the data. Tell the user that." in said
    assert (
        f'schedule_file_replication(file_id_or_path="{path}", '
        'target_provider_id="nordic-marine-dc")' in said
    )
    assert "that is a deletion, which this tool does not do" in said
    assert "delete_file(" not in said  # never the call that would lose the data


@pytest.mark.asyncio
async def test_one_such_file_in_a_directory_refuses_the_whole_call(fed: Fed, app: FastMCP) -> None:
    kept = fed.file("a.dat")
    fed.file("b.dat", there=0)
    fed.file("c.dat", there=60)  # a part is no copy
    is_error, said = await _free(app)
    assert is_error and not fed.posts and fed.held[kept][HERE]
    assert "the only complete copy of 2 of the 3 files in '/sp/run' (b.dat, c.dat)" in said
    fed.held[kept][THERE] = []
    assert "copy of all 3 files in '/sp/run' (a.dat, b.dat, c.dat)" in (await _free(app))[1]


@pytest.mark.asyncio
async def test_a_half_that_both_sites_hold_is_not_a_copy(fed: Fed, app: FastMCP) -> None:
    """Onedata itself would take it: it compares the blocks only (finding 31)."""
    path = fed.file("a.dat", 100, here=50, there=50)
    is_error, said = await _free(app, path)
    assert is_error and not fed.posts
    assert "no site has a complete copy" in said and "vistula-dc holds 50 of 100 bytes" in said


@pytest.mark.asyncio
async def test_a_site_that_cannot_be_read_is_not_taken_for_one_without_a_copy(
    fed: Fed, app: FastMCP
) -> None:
    path = fed.file("a.dat")
    for unread in (THERE, HERE):
        fed.unread = {unread}
        is_error, said = await _free(app, path)
        assert is_error and not fed.posts
        assert f"{NAMES[unread]} could not be read" in said and "lose the data" not in said


@pytest.mark.asyncio
async def test_an_unknown_site_names_the_sites_and_shows_the_call(fed: Fed, app: FastMCP) -> None:
    path = fed.file("a.dat")
    is_error, said = await _free(app, path, "Vistula-DC")
    assert is_error and not fed.posts
    assert "'Vistula-DC' is not a site of this space" in said
    assert "vistula-dc" in said and "nordic-marine-dc" in said
    assert f'{TOOL}(file_id_or_path="{path}", site="vistula-dc")' in said
    is_error, said = await _free(app, path, "harbour-dc")
    assert is_error and f"{TOOL}(" not in said  # nothing is guessed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("what", "site", "words"),
    [
        ("", "vistula-dc", "file_id_or_path is empty"),
        ("run/a.dat", "vistula-dc", "Paths must start with '/'"),
        ("/sp", "vistula-dc", "a whole space"),
        (DIR, " ", "site is empty"),
        (DIR + "/none", "vistula-dc", "not found"),
    ],
)
async def test_what_cannot_be_meant_is_refused(
    fed: Fed, app: FastMCP, what: str, site: str, words: str
) -> None:
    fed.file("a.dat")
    is_error, said = await _free(app, what, site)
    assert is_error and words in said and not fed.posts


@pytest.mark.asyncio
async def test_over_the_limit_nothing_is_done_and_the_way_on_is_by_subdirectory(
    fed: Fed, app: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    for i in range(5):
        fed.file(f"day{i % 2}/f{i}")
    monkeypatch.setattr(site_storage, "MAX_FILES", 4)
    monkeypatch.setattr(site_storage, "LIST_PAGE", 2)  # three pages
    is_error, said = await _free(app)
    assert is_error and not fed.posts
    assert "Nothing was removed: '/sp/run' holds more than 4 files" in said
    assert f'{TOOL}(file_id_or_path="/sp/run/day0", site="vistula-dc")' in said
    monkeypatch.setattr(site_storage, "MAX_FILES", 5)
    assert (await _free(app))[1]["freed_files"] == 5


@pytest.mark.asyncio
async def test_files_that_cannot_be_seen_are_not_passed_over(fed: Fed, app: FastMCP) -> None:
    fed.file("a.dat")
    fed.inaccessible = ["secret"]
    is_error, said = await _free(app)
    assert is_error and not fed.posts and "secret" in said


@pytest.mark.asyncio
async def test_without_the_right_the_user_is_told_which_one(fed: Fed, app: FastMCP) -> None:
    fed.file("a.dat")
    fed.answers = [httpx.Response(403, json={"error": {"id": "forbidden"}})]
    is_error, said = await _free(app)
    assert is_error and "Nothing was removed: " in said
    assert "space_schedule_eviction" in said and "tell the user" in said


# --- what stays ----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_rule_that_needs_the_copy_is_named_and_not_offered_for_removal(
    fed: Fed, app: FastMCP, clock: Clock
) -> None:
    path = fed.file("a.dat")
    rule = fed.rule(DIR, f"providerId={HERE}", [HERE])  # inherited
    is_error, said = await _free(app, path)
    assert is_error and fed.held[path][HERE]
    assert "Nothing was removed: a placement rule holds the copy at vistula-dc" in said
    assert rule in said and "Tell the user" in said
    assert "Leave the rule as it is unless the user asks for its removal" in said
    assert "remove_qos_requirement" not in said
    assert clock.now < 5  # nothing to wait for


@pytest.mark.asyncio
async def test_a_rule_that_another_site_could_meet_may_hold_it_too(
    fed: Fed, app: FastMCP, clock: Clock
) -> None:
    """Onedata met the rule with this site's storage (finding 31). It is named once waiting has
    not helped, since a copy just made looks the same."""
    path = fed.file("a.dat")
    rule = fed.rule(path, "geo=EU", [HERE, THERE])
    is_error, said = await _free(app, path)
    assert is_error and rule in said and "geo=EU" in said and 20 < clock.now < 50


@pytest.mark.asyncio
async def test_the_time_that_the_blocks_take_to_read_comes_off_the_wait(
    fed: Fed, app: FastMCP, clock: Clock
) -> None:
    """Many files are read before and after: the call is over within its time all the same."""
    for i in range(10):
        fed.file(f"f{i}")
    fed.takes, read = 300.0, fed._distribution

    def slow(entry: str) -> httpx.Response:
        clock.now += 1.0
        return read(entry)

    fed._distribution = slow  # type: ignore[method-assign]
    is_error, answer = await _free(app)
    assert not is_error and answer["still_at_site"]["files"] == 10
    assert 45 <= clock.now <= site_storage.CALL_S


@pytest.mark.asyncio
async def test_a_mixture_says_what_went_and_what_stays_and_why(fed: Fed, app: FastMCP) -> None:
    fed.file("a.dat")
    ruled = fed.file("b.dat", 30)
    fed.file("c.dat", here=0)
    rule = fed.rule(ruled, f"providerId={HERE}", [HERE])
    is_error, answer = await _free(app)
    assert not is_error
    assert (answer["freed_files"], answer["freed_bytes"]) == (1, 100)
    assert answer["still_at_site"] == {
        "files": 1,
        "bytes": 30,
        "examples": [{"path": ruled, "bytes": 30, "held_by_rule": rule}],
    }
    assert "1 file is still at vistula-dc" in answer["note"] and rule in answer["note"]


@pytest.mark.asyncio
async def test_a_failure_after_some_have_gone_does_not_say_that_nothing_has(
    fed: Fed, app: FastMCP
) -> None:
    fed.file("a.dat")
    late = fed.file("b.dat", 30)
    evict = fed.evict

    def without_the_late_one(body: dict) -> str:
        made = evict(body)
        fed.transfers[-1]["files"] = [f for f in fed.transfers[-1]["files"] if f != late]
        fed.answers = [httpx.Response(500, json={"error": {"id": "x"}})] * 2
        return made

    fed.evict = without_the_late_one  # type: ignore[method-assign]
    is_error, answer = await _free(app)
    assert not is_error and (answer["freed_files"], answer["still_at_site"]["files"]) == (1, 1)
    assert "Nothing was removed" not in json.dumps(answer)
    assert (
        "1 file is still at vistula-dc. Another try failed: the provider failed" in answer["note"]
    )
    assert "gave no reason" not in answer["note"]


@pytest.mark.asyncio
async def test_what_does_not_go_within_the_call_is_said_with_what_to_do(
    fed: Fed, app: FastMCP, clock: Clock
) -> None:
    path = fed.file("a.dat")
    fed.synced_at = 1000.0  # every try does nothing
    is_error, said = await _free(app, path)
    assert is_error and clock.now <= site_storage.CALL_S
    assert "Nothing was removed yet: " in said and "Make the same call again" in said

    clock.now, fed.synced_at, fed.takes = 0.0, 0.0, 300.0  # one that is still at work
    is_error, answer = await _free(app, path)
    assert not is_error and clock.now <= site_storage.CALL_S
    assert answer["freed_files"] == 0 and answer["still_at_site"]["files"] == 1
    assert "still at work" in answer["note"] and "Make the same call again" in answer["note"]


# --- a lost answer (design/60) -------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("arrived", [False, True])
async def test_after_a_lost_answer_it_is_sent_once_more_which_does_no_harm(
    fed: Fed, app: FastMCP, arrived: bool
) -> None:
    path = fed.file("a.dat")
    lost = httpx.ReadTimeout("no answer")
    fed.answers = [(lost,) if arrived else lost]
    is_error, answer = await _free(app, path)
    assert not is_error and answer["freed_files"] == 1 and len(fed.posts) == 2
    assert "the provider did not answer" in answer["note"].lower()


@pytest.mark.asyncio
async def test_an_answer_lost_twice_says_so(fed: Fed, app: FastMCP) -> None:
    fed.file("a.dat")
    fed.answers = [httpx.ReadTimeout("a"), httpx.ReadTimeout("b")]
    is_error, said = await _free(app)
    assert is_error and "Nothing was removed: the provider did not answer, twice" in said
    assert "tell the user" in said


# --- the surface ---------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_surface(app: FastMCP) -> None:
    """The text that was probed, to the letter (design/64); on the default list since 2026-12-26;
    it names no other tool."""
    assert TOOL in ALL_KNOWN and (maturity_of(TOOL), origin_of(TOOL)) == ("stable", "ours")
    async with Client(app) as client:
        tool = next(t for t in await client.list_tools() if t.name == TOOL)
    assert tool.description == (
        "Free the space that a file, or all files in a directory, take up at one site. Only the "
        "copies at that site are removed: the files stay, with their copies at the other sites. It "
        "deletes no file, so it is not for files that are to be gone at every site. Nothing is "
        "removed unless another site holds all of each file.\n\nReturns how much was freed, and "
        "which sites hold the files in full."
    )
    assert set(tool.inputSchema["required"]) == {"file_id_or_path", "site", "said_to_stay"}
    texts = tool.description + json.dumps(tool.inputSchema)
    assert not [n for n in (ALL_KNOWN | FLAG_GATED) - {TOOL} if re.search(rf"\b{n}\b", texts)]
    hints = tool.annotations
    assert (hints.destructiveHint, hints.idempotentHint, hints.openWorldHint) == (True, True, False)


ENTRY = "/sp/.mcp-trash/20260101-000000-abcd/run"  # a directory that delete_file put there


@pytest.mark.asyncio
@pytest.mark.parametrize("what", ["the file", "its directory"])
async def test_what_lies_in_the_trash_loses_a_sites_copy_and_no_data(
    fed: Fed, app: FastMCP, what: str
) -> None:
    """A copy elsewhere stays, and so does the entry."""
    fed.ids[ENTRY] = fed._id(99)
    path = fed.file("a.dat", under=ENTRY)
    is_error, answer = await _free(app, path if what == "the file" else ENTRY)
    assert not is_error, answer
    assert fed.held[path] == {HERE: [], THERE: [[0, 100]]} and path in fed.ids
    assert [post["type"] for post in fed.posts] == ["eviction"]


@pytest.mark.asyncio
@pytest.mark.parametrize("what", ["the file", "its directory"])
async def test_the_only_complete_copy_in_the_trash_is_not_removed(
    fed: Fed, app: FastMCP, what: str
) -> None:
    """Lying in the trash makes it no less the only one."""
    fed.ids[ENTRY] = fed._id(99)
    path = fed.file("a.dat", under=ENTRY, there=0)
    is_error, said = await _free(app, path if what == "the file" else ENTRY)
    assert is_error and "the only complete copy of" in said
    assert not fed.posts and fed.held[path] == {HERE: [[0, 100]], THERE: []}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("level", "then"),
    [
        ("off", "It is removed for good: there is no trash, and it cannot be brought back."),
        ("trash_only", "It goes to /<space_name>/.mcp-trash, from where it can be put back."),
    ],
)
async def test_delete_file_says_that_it_acts_at_every_site(
    monkeypatch: pytest.MonkeyPatch, level: str, then: str
) -> None:
    """To the letter as it was probed (M-202): this tool must not be on a list without it. With
    "at every site" alone, or without, small models gave "delete all copies" to this one."""
    monkeypatch.setenv("ONEDATA_MCP_DELETE_PROTECTION", level)
    app = FastMCP(name="files")
    app.add_middleware(InputNames())
    file_tools.register_module(app)
    async with Client(app) as client:
        tool = next(t for t in await client.list_tools() if t.name == "delete_file")
    assert tool.description == (
        "Delete a given file or directory (recursively) by id or path: every copy of it, at every "
        f"site. {then}"
    )


@pytest.mark.asyncio
async def test_the_only_complete_copy_is_refused_without_a_tool_that_is_not_offered(
    fed: Fed, app: FastMCP
) -> None:
    app.local_provider.remove_tool("schedule_file_replication")
    path = fed.file("a.dat", there=0)
    is_error, said = await _free(app, path)
    assert is_error and not fed.posts
    assert (
        "It must first be copied to another site (nordic-marine-dc); then make this call again."
        in said
    )
    assert "schedule_file_replication" not in said
