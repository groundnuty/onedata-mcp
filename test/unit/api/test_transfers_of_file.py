"""list_space_transfers' file filter (M-77): the server reads the transfers and answers with one
file's only, newest first, with a count.

The motivating behaviour: the listing gave bare ids, so every model read the transfers one by
one to find the file's, and read on past it (Nanbeige ST4 #0 and #1, 80 and 90 get_transfer
calls, until the served context ran out; Qwen4 and Inkling 44 and 285 on PPAM's P4). The fake
federation below lists transfers by state and answers each one's detail, as Onedata 25.0's
`GET /spaces/{id}/transfers` and `GET /transfers/{id}` do.
"""

from __future__ import annotations

from typing import Any

import pytest

from onedata_mcp.api import transfers
from onedata_mcp.utils import OnedataApiError, OnedataError
from test.unit.object_ids import file_id

SPACE = "9742830720c0ef94496dad1d96595736ch776e"
OTHER_SPACE = "1111111111c0ef94496dad1d96595736ch1111"
PATH = "/omcp-x/logs-a/log_20200116.dat"
FILE = file_id("uuid-asked", SPACE)
OTHER_FILE = file_id("uuid-other", SPACE)


class Fed:
    """A space's transfers by state (newest first, as listed) and their details."""

    def __init__(self) -> None:
        self.by_state: dict[str, list[str]] = {"waiting": [], "ongoing": [], "ended": []}
        self.details: dict[str, dict[str, Any]] = {}
        self.unreadable: set[str] = set()
        self.failing: dict[str, list[OnedataApiError]] = {}  # raised one per read, then it reads
        self.listed: list[tuple[str, int, str | None]] = []
        self.read: list[str] = []
        self.files = {PATH: (FILE, PATH), FILE: (FILE, PATH)}

    def add(
        self,
        state: str,
        tid: str,
        *,
        fid: str = OTHER_FILE,
        path: str = "/omcp-x/logs-a/x.dat",
        when: int = 0,
        **extra: Any,
    ) -> None:
        self.by_state[state].append(tid)
        self.details[tid] = {
            "type": "replication",
            "fileId": fid,
            "filePath": path,
            "transferStatus": "completed" if state == "ended" else "active",
            "replicatingProviderId": "p-local",
            "scheduleTime": when,
            "startTime": when + 1,
            "finishTime": when + 2,
            "bytesReplicated": 1024,
            "minHist": {"p-remote": [1, 2, 3]},
            **extra,
        }

    async def list_space_transfers(
        self, space_id: str, *, state: str, limit: int, page_token: str | None = None
    ) -> dict[str, Any]:
        assert space_id == SPACE
        assert 1 <= limit <= 1000
        self.listed.append((state, limit, page_token))
        ids = self.by_state[state]
        start = int(page_token) if page_token else 0
        page = ids[start : start + limit]
        more = start + limit < len(ids)
        return {"transfers": page, "nextPageToken": str(start + limit) if more else None}

    async def get_transfer(self, transfer_id: str, *, copied_id: bool = False) -> dict[str, Any]:
        self.read.append(transfer_id)
        if transfer_id in self.unreadable:
            raise OnedataApiError("Onedata API request failed: GET /transfers/x - timeout", {})
        if self.failing.get(transfer_id):
            raise self.failing[transfer_id].pop(0)
        return dict(self.details[transfer_id])

    async def get_file_attributes(
        self, value: str, *, attributes: Any = None, copied_id: bool = False
    ) -> dict[str, Any]:
        fid, path = self.files[value]
        return {"fileId": fid, "path": path}


@pytest.fixture
def fed(monkeypatch: pytest.MonkeyPatch) -> Fed:
    fake = Fed()
    monkeypatch.setattr(transfers, "list_space_transfers", fake.list_space_transfers)
    monkeypatch.setattr(transfers, "get_transfer", fake.get_transfer)
    monkeypatch.setattr(transfers, "get_file_attributes", fake.get_file_attributes)
    return fake


@pytest.mark.asyncio
async def test_only_the_files_transfers_newest_first_with_a_count(fed: Fed) -> None:
    for i in range(30):  # other files' transfers, as a space's history grows
        fed.add("ended", f"t-other-{i}", when=1000 - i)
    fed.add("ended", "t-asked-old", fid=FILE, path=PATH, when=100)
    fed.add("ended", "t-asked-new", fid=FILE, path=PATH, when=900)
    fed.add("ongoing", "t-dir", fid="dir-id", path="/omcp-x/logs-a", when=950)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-dir", "t-asked-new", "t-asked-old"]
    assert answer["count"] == 3
    assert answer["file"] == PATH
    detail = answer["detail"]["t-asked-new"]
    assert detail["transferStatus"] == "completed"
    assert detail["replicatingProviderId"] == "p-local"
    assert "minHist" not in detail and "bytesReplicated" not in detail
    assert "newest first (the newest is t-dir): 3 of the 33 transfers" in answer["note"]
    assert "1 of them is of a directory that holds the file" in answer["note"]
    assert "nextPageToken" not in answer
    assert {state for state, _, _ in fed.listed} == {"waiting", "ongoing", "ended"}


@pytest.mark.asyncio
async def test_a_file_given_by_id_is_matched_by_its_id_and_path(fed: Fed) -> None:
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=5)
    fed.add("ended", "t-other", when=6)

    answer = await transfers.transfers_of_file(SPACE, FILE)

    assert answer["transfers"] == ["t-asked"]
    assert answer["count"] == 1


@pytest.mark.asyncio
async def test_no_transfer_of_the_file_says_how_many_were_read(fed: Fed) -> None:
    for i in range(4):
        fed.add("ended", f"t-other-{i}")

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == [] and answer["count"] == 0
    assert answer["note"].startswith(f"No transfer of {PATH} is among the 4 transfers")
    assert "could not be read" not in answer["note"]


@pytest.mark.asyncio
async def test_an_earlier_file_at_the_same_path_is_another_file(fed: Fed) -> None:
    """A file is matched by its id (25.0 gives the transfer's fileId as the file's id): a
    transfer of a file deleted earlier at the same path is not this file's."""
    fed.add("ended", "t-earlier", fid=file_id("uuid-gone", SPACE), path=PATH, when=1)
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=2)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-asked"] and answer["count"] == 1


@pytest.mark.asyncio
async def test_an_unread_transfer_is_never_answered_as_none(fed: Fed) -> None:
    fed.add("ended", "t-other", when=2)
    fed.add("ended", "t-unread", fid=FILE, path=PATH, when=1)
    fed.unreadable.add("t-unread")

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["count"] == 0
    assert (
        "1 of the transfers could not be read, so one of the file's may be among them"
        in (answer["note"])
    )
    assert "call again" not in answer["note"]  # no loop invited on a transfer never readable


@pytest.mark.asyncio
async def test_with_the_files_transfers_found_an_unread_one_invites_no_call(fed: Fed) -> None:
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-unread", when=1)
    fed.unreadable.add("t-unread")

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-asked"]
    assert answer["note"].endswith(
        "1 of the transfers could not be read, so the list may miss one."
    )


def stopped(read: int) -> str:
    """The note's end when the read stopped at a bound (design/31)."""
    return (
        f"This call reads at most {transfers.MAX_FILE_SCAN} transfers, for at most "
        f"{transfers.FILE_SCAN_BUDGET_S:.0f} s: it read {read} of the newest transfers, and older "
        "ones were not read."
    )


@pytest.mark.asyncio
async def test_the_read_is_bounded_and_says_older_ones_were_not_read(fed: Fed) -> None:
    n = transfers.MAX_FILE_SCAN + 500
    for i in range(n):
        if i == transfers.MAX_FILE_SCAN + 200:
            fed.add("ended", "t-asked", fid=FILE, path=PATH, when=-i)
        else:
            fed.add("ended", f"t-{i}", when=-i)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert len(fed.read) == transfers.MAX_FILE_SCAN
    assert answer["count"] == 0 and "nextPageToken" not in answer
    assert answer["note"].startswith(f"No transfer of {PATH} is among the 1000 transfers")
    assert answer["note"].endswith(stopped(1000))


@pytest.mark.asyncio
async def test_limit_caps_the_list_and_count_is_all(fed: Fed) -> None:
    for i in range(5):
        fed.add("ended", f"t-asked-{i}", fid=FILE, path=PATH, when=i)

    answer = await transfers.transfers_of_file(SPACE, PATH, limit=2)

    assert answer["transfers"] == ["t-asked-4", "t-asked-3"]
    assert answer["count"] == 5
    assert set(answer["detail"]) == {"t-asked-4", "t-asked-3"}
    assert "The newest 2 are listed (limit)." in answer["note"]


@pytest.mark.asyncio
async def test_a_file_of_another_space_is_refused_before_any_listing(fed: Fed) -> None:
    fed.files["/omcp-y/f.dat"] = (file_id("u", OTHER_SPACE), "/omcp-y/f.dat")

    with pytest.raises(ValueError, match=r"not in the space given as space_id.*\(/omcp-y/f\.dat\)"):
        await transfers.transfers_of_file(SPACE, "/omcp-y/f.dat")
    assert fed.listed == []


@pytest.mark.asyncio
async def test_a_page_token_with_file_is_refused_before_any_request(fed: Fed) -> None:
    with pytest.raises(ValueError, match="leave page_token out"):
        await transfers.transfers_of_file(SPACE, PATH, page_token="g2gDZAAKbGlua190b2tl")
    assert fed.listed == []


def first_sentence(newest: str | None, found: int, read: int) -> str:
    """The note's first sentence: it names the newest transfer only where it is certain."""
    named = f" (the newest is {newest})" if newest else ""
    return (
        f"The transfers of {PATH}, newest first{named}: {found} of the {read} transfers of this "
        "space read (waiting, ongoing and ended)."
    )


@pytest.mark.asyncio
async def test_with_two_transfers_of_the_file_the_note_names_the_newest(fed: Fed) -> None:
    """Asked for the most recent transfer, a small model gave the second id of the list."""
    fed.add("ended", "t-older", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-newest", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-other", when=3)  # the space's newest is another file's

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-newest", "t-older"]
    assert answer["note"] == first_sentence("t-newest", 2, 3)


@pytest.mark.asyncio
async def test_the_newest_is_named_where_the_limit_lists_it_alone(fed: Fed) -> None:
    for i in range(3):
        fed.add("ended", f"t-asked-{i}", fid=FILE, path=PATH, when=i)

    answer = await transfers.transfers_of_file(SPACE, PATH, limit=1)

    assert answer["transfers"] == ["t-asked-2"]
    assert answer["note"].startswith(first_sentence("t-asked-2", 3, 3))


@pytest.mark.asyncio
async def test_one_transfer_of_the_file_is_not_called_the_newest(fed: Fed) -> None:
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=1)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["note"] == first_sentence(None, 1, 1)


@pytest.mark.asyncio
async def test_a_tie_at_the_top_names_no_newest(fed: Fed) -> None:
    fed.add("ended", "t-a", fid=FILE, path=PATH, when=5)
    fed.add("ended", "t-b", fid=FILE, path=PATH, when=5)
    fed.add("ended", "t-c", fid=FILE, path=PATH, when=1)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["note"] == first_sentence(None, 3, 3)


@pytest.mark.asyncio
async def test_a_tie_below_the_top_still_names_the_newest(fed: Fed) -> None:
    fed.add("ended", "t-a", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-b", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-newest", fid=FILE, path=PATH, when=5)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["note"] == first_sentence("t-newest", 3, 3)


@pytest.mark.asyncio
async def test_an_unread_transfer_names_no_newest(fed: Fed) -> None:
    """The unread one may be the file's and newer."""
    fed.add("ended", "t-older", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-newer", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-unread", when=3)
    fed.unreadable.add("t-unread")

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["note"].startswith(first_sentence(None, 2, 3))
    assert "the newest is" not in answer["note"]


@pytest.mark.asyncio
@pytest.mark.parametrize("untimed", ["t-b", "t-c"])
async def test_a_transfer_with_no_time_names_no_newest(fed: Fed, untimed: str) -> None:
    """One whose time the provider does not give may be the newest."""
    for when, transfer_id in enumerate(("t-c", "t-b", "t-a"), start=1):
        fed.add("ended", transfer_id, fid=FILE, path=PATH, when=when)
    for key in ("scheduleTime", "startTime"):
        fed.details[untimed].pop(key, None)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"][0] == "t-a" and answer["transfers"][-1] == untimed
    assert answer["note"] == first_sentence(None, 3, 3)


@pytest.mark.asyncio
async def test_a_listing_that_repeats_its_token_names_no_newest(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The listing ended early, so a newer transfer may not have been listed."""
    fed.add("ended", "t-older", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-newer", fid=FILE, path=PATH, when=2)
    listing = fed.list_space_transfers

    async def repeats(space_id: str, *, state: str, limit: int, page_token: str | None = None):
        page = await listing(space_id, state=state, limit=limit)
        return {**page, "nextPageToken": "0"} if state == "ended" else page

    monkeypatch.setattr(transfers, "list_space_transfers", repeats)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert set(answer["transfers"]) == {"t-newer", "t-older"}
    assert "the newest is" not in answer["note"]


@pytest.mark.asyncio
async def test_a_cut_read_names_no_newest(fed: Fed, monkeypatch: pytest.MonkeyPatch) -> None:
    """What was not read may hold a newer one."""
    monkeypatch.setattr(transfers, "MAX_FILE_SCAN", 2)
    fed.add("ended", "t-newer", fid=FILE, path=PATH, when=3)
    fed.add("ended", "t-older", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-other", when=1)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-newer", "t-older"]
    assert answer["note"].endswith(stopped(2))
    assert "the newest is" not in answer["note"]


def _emulated_wait_for(now: list[float], deadlines: list[float]):
    """`asyncio.wait_for` on the fake clock: the work runs, and when it took longer than the
    timeout the result is dropped and the clock set to the cut, as a real cut would. Each call's
    end of time (its start plus its timeout) is recorded."""

    async def wait_for(aw, timeout):
        began = now[0]
        deadlines.append(began + timeout)
        result = await aw
        if now[0] - began > timeout:
            now[0] = began + timeout
            raise TimeoutError
        return result

    return wait_for


@pytest.mark.asyncio
async def test_the_read_is_bounded_in_time_too(fed: Fed, monkeypatch: pytest.MonkeyPatch) -> None:
    """A loaded provider must not hold the call past what a client allows: every request is
    given only what is left of FILE_SCAN_BUDGET_S (the review of batches 2 and 3: the first form
    checked the time between pages only, and its test accepted 75 s)."""
    now = [0.0]
    deadlines: list[float] = []
    monkeypatch.setattr(transfers, "_monotonic", lambda: now[0])
    monkeypatch.setattr(transfers, "_wait_for", _emulated_wait_for(now, deadlines))
    listing = fed.list_space_transfers

    async def slow_listing(*args, **kwargs):
        page = await listing(*args, **kwargs)
        if page["transfers"]:
            now[0] += 25.0  # a slow provider: each page of transfers takes 25 s to list
        return page

    monkeypatch.setattr(transfers, "list_space_transfers", slow_listing)
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=10_000)  # the newest
    for i in range(500):
        fed.add("ended", f"t-{i}", when=-i)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert max(deadlines) <= transfers.FILE_SCAN_BUDGET_S and now[0] <= 60.0
    assert len(fed.read) == 2 * transfers.FILE_SCAN_PAGE  # pages at 0 and 25 s; the third cut
    assert answer["transfers"] == ["t-asked"] and "nextPageToken" not in answer
    assert answer["note"].endswith(stopped(2 * transfers.FILE_SCAN_PAGE))


@pytest.mark.asyncio
async def test_slow_details_keep_the_budget(fed: Fed, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each detail read takes 20 s: the reads not started by the end of the budget are not made
    and not counted as read; the call ends within 60 s."""
    now = [0.0]
    deadlines: list[float] = []
    monkeypatch.setattr(transfers, "_monotonic", lambda: now[0])
    monkeypatch.setattr(transfers, "_wait_for", _emulated_wait_for(now, deadlines))
    real = fed.get_transfer

    async def slow(transfer_id: str, *, copied_id: bool = False):
        now[0] += 20.0
        return await real(transfer_id)

    monkeypatch.setattr(transfers, "get_transfer", slow)
    for i in range(300):
        fed.add("ended", f"t-{i}", when=-i)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert now[0] <= transfers.FILE_SCAN_BUDGET_S and max(deadlines) <= 60.0
    assert answer["count"] == 0 and "nextPageToken" not in answer
    assert answer["note"].startswith(f"No transfer of {PATH} is among the 3 transfers")
    assert answer["note"].endswith(stopped(3)) and "could not be read" not in answer["note"]


@pytest.mark.asyncio
async def test_the_files_lookup_is_within_the_budget(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [0.0]
    deadlines: list[float] = []
    monkeypatch.setattr(transfers, "_monotonic", lambda: now[0])
    monkeypatch.setattr(transfers, "_wait_for", _emulated_wait_for(now, deadlines))
    lookup = fed.get_file_attributes

    async def slow_lookup(*args, **kwargs):
        now[0] += 90.0
        return await lookup(*args, **kwargs)

    monkeypatch.setattr(transfers, "get_file_attributes", slow_lookup)

    with pytest.raises(OnedataError, match="could not be looked up within 60 s"):
        await transfers.transfers_of_file(SPACE, PATH)
    assert deadlines == [60.0] and fed.listed == []


@pytest.mark.asyncio
async def test_an_empty_page_with_a_token_is_followed(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Onedata may answer a page with no ids and a token: the listing goes on, never reading the
    page as the end and the file as having no transfer."""
    real = fed.list_space_transfers

    async def listing(space_id, *, state, limit, page_token=None):
        if state == "ended" and page_token is None:
            return {"transfers": [], "nextPageToken": "0"}
        return await real(space_id, state=state, limit=limit, page_token=page_token)

    monkeypatch.setattr(transfers, "list_space_transfers", listing)
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=1)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-asked"] and "nextPageToken" not in answer


@pytest.mark.asyncio
async def test_empty_pages_are_bounded(fed: Fed, monkeypatch: pytest.MonkeyPatch) -> None:
    async def listing(space_id, *, state, limit, page_token=None):
        fed.listed.append((state, limit, page_token))
        return {"transfers": [], "nextPageToken": str(int(page_token or 0) + 1)}

    monkeypatch.setattr(transfers, "list_space_transfers", listing)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert len(fed.listed) == transfers.MAX_FILE_SCAN_PAGES
    assert answer["count"] == 0 and answer["note"].endswith(stopped(0))


@pytest.mark.asyncio
async def test_a_repeated_page_token_ends_that_listing(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A provider that gives the same token again would be read again and again: the state's
    listing ends there, said, with no token that repeats it."""
    real = fed.list_space_transfers

    async def listing(space_id, *, state, limit, page_token=None):
        page = await real(space_id, state=state, limit=limit, page_token=None)
        if state == "ended":
            page["nextPageToken"] = "same"
        return page

    monkeypatch.setattr(transfers, "list_space_transfers", listing)
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=1)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["count"] == 1 and answer["transfers"] == ["t-asked"]
    assert len([x for x in fed.listed if x[0] == "ended"]) == 2
    assert "nextPageToken" not in answer
    assert "gave the same page token twice" in answer["note"]


@pytest.mark.asyncio
async def test_a_transfer_listed_in_two_states_is_counted_once(fed: Fed) -> None:
    fed.add("ongoing", "t-asked", fid=FILE, path=PATH, when=1)
    fed.by_state["ended"].append("t-asked")  # it ended while the scan went on

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-asked"] and answer["count"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("file_path", ["", "/", "//", "omcp-x"])
async def test_no_holding_directory_but_an_absolute_one_below_the_root(
    fed: Fed, file_path: str
) -> None:
    fed.add("ended", "t-odd", fid="other-id", path=file_path, when=1)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == []


@pytest.mark.asyncio
async def test_the_space_root_is_a_holding_directory_and_said_so(fed: Fed) -> None:
    fed.add("ended", "t-root", fid="root-id", path="/omcp-x", when=1, type="eviction")

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-root"]
    assert "a directory's transfer covers the files in it" in answer["note"]
    assert "its type and transferStatus say what it did" in answer["note"]
    assert "copied the file" not in answer["note"]


@pytest.mark.asyncio
async def test_the_file_id_is_compared_in_either_case_and_the_space_checked(fed: Fed) -> None:
    fed.add("ended", "t-lower", fid=FILE.lower(), path="/omcp-x/renamed.dat", when=2)
    fed.add("ended", "t-elsewhere", fid=FILE, path=PATH, when=1, spaceId=OTHER_SPACE)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-lower"]


@pytest.mark.asyncio
async def test_the_note_names_the_states_read(fed: Fed) -> None:
    for i in range(transfers.MAX_FILE_SCAN + 10):
        fed.add("ended", f"t-{i}", when=-i)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert "(waiting, ongoing and ended)" in answer["note"]


@pytest.mark.asyncio
async def test_a_page_cut_by_the_budget_lists_the_matches_read_before_the_cut(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [0.0]
    monkeypatch.setattr(transfers, "_monotonic", lambda: now[0])
    monkeypatch.setattr(transfers, "_wait_for", _emulated_wait_for(now, []))
    page = transfers.FILE_SCAN_PAGE
    real = fed.get_transfer
    reads = [0]

    async def slow_on_the_second_page(transfer_id: str, *, copied_id: bool = False):
        reads[0] += 1
        if reads[0] > page:  # the second page's reads take 30 s each
            now[0] += 30.0
        return await real(transfer_id)

    monkeypatch.setattr(transfers, "get_transfer", slow_on_the_second_page)
    for i in range(2 * page):
        mine = i == page  # the first transfer of the second page is the file's
        fed.add("ended", f"t-{i}", fid=FILE if mine else OTHER_FILE, path=PATH, when=-i)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == [f"t-{page}"]
    assert answer["note"].endswith(stopped(page + 2))


@pytest.mark.asyncio
async def test_an_id_repeated_on_one_page_is_read_once(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scan's contract, items 3 and 7 (the second verification): an id the provider lists
    twice on one page is read and listed once."""
    real = fed.list_space_transfers

    async def listing(space_id, *, state, limit, page_token=None):
        page = await real(space_id, state=state, limit=limit, page_token=page_token)
        if state == "ended":
            page["transfers"] = page["transfers"] * 2
        return page

    monkeypatch.setattr(transfers, "list_space_transfers", listing)
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=1)

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-asked"] and answer["count"] == 1
    assert fed.read == ["t-asked"]


# --- the order: newest first, then by id -------------------------------------------------------
#
# 25.0 gives a transfer's times in whole seconds. The answer's order is the server's own: by
# schedule time, and within one second by id, not the order the scan met the transfers in.


def _file_transfer(fed: Fed, state: str, tid: str, *, sched: int, finish: int) -> None:
    fed.add(state, tid, fid=FILE, path=PATH, when=sched, startTime=sched, finishTime=finish)


@pytest.mark.parametrize("scan", [("t-b", "t-a"), ("t-a", "t-b")])
@pytest.mark.asyncio
async def test_one_second_s_transfers_come_by_id_whatever_the_scan_and_their_end(
    fed: Fed, scan: tuple[str, str]
) -> None:
    finishes = {"t-a": 101, "t-b": 103}
    for tid in scan:
        _file_transfer(fed, "ended", tid, sched=100, finish=finishes[tid])
    answer = await transfers.transfers_of_file(SPACE, PATH)
    assert answer["transfers"] == ["t-a", "t-b"]


@pytest.mark.asyncio
async def test_the_schedule_time_still_decides_newest_first(fed: Fed) -> None:
    """The paired negative: transfers scheduled in different seconds keep the schedule order,
    whatever their finish times and ids, and whatever order 25.0's ended listing gives them."""
    _file_transfer(fed, "ended", "t-a", sched=100, finish=120)  # listed first by finish time
    _file_transfer(fed, "ended", "t-z", sched=110, finish=111)
    answer = await transfers.transfers_of_file(SPACE, PATH)
    assert answer["transfers"] == ["t-z", "t-a"]
    assert "newest first" in answer["note"]


def test_one_with_no_time_comes_last() -> None:
    done = ("t-a", {"scheduleTime": 100})
    no_time = ("t-0", {"finishTime": 1})
    for items in ([no_time, done], [done, no_time]):
        assert [t for t, _ in sorted(items, key=transfers._newest_first)] == ["t-a", "t-0"]


# --- a read that failed in a way that may pass is made once more (M-121) ------------------------
#
# The note names the newest only when every transfer of the space was read, and one or two of
# some hundred reads failing on a busy host withheld it.


def _transport(kind: str) -> OnedataApiError:
    """As `utils.transport_failure` raises it: a kind and no response."""
    return OnedataApiError(f"Onedata API request failed: GET /transfers/x - {kind}", kind=kind)


def _answered(status: int) -> OnedataApiError:
    """As `utils.request` raises it for a non-2xx answer: a response and no kind."""
    return OnedataApiError(
        f"Onedata API request failed: GET /transfers/x (status={status})",
        response={"status_code": status, "body": {}},
    )


NOT_READ_ONE = "1 of the transfers could not be read, so the list may miss one."


@pytest.mark.parametrize(
    "failure",
    [
        _transport("timeout"),
        _transport("connection_error"),
        _answered(500),
        _answered(503),
        _answered(429),
    ],
    ids=["timeout", "connection_error", "500", "503", "429"],
)
@pytest.mark.asyncio
async def test_a_failed_read_that_passes_on_the_retry_takes_its_place(
    fed: Fed, failure: OnedataApiError
) -> None:
    """Read after all the others, it is still first where it is the newest, and named."""
    fed.add("ongoing", "t-newest", fid=FILE, path=PATH, when=3)
    fed.add("ended", "t-middle", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-oldest", fid=FILE, path=PATH, when=1)
    fed.failing["t-newest"] = [failure]

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-newest", "t-middle", "t-oldest"]
    assert list(answer["detail"]) == answer["transfers"] and answer["count"] == 3
    assert answer["note"] == first_sentence("t-newest", 3, 3)
    assert fed.read == ["t-newest", "t-middle", "t-oldest", "t-newest"]  # after the first pass


@pytest.mark.asyncio
async def test_a_read_that_fails_twice_is_counted_unread_as_before(fed: Fed) -> None:
    fed.add("ended", "t-older", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-newer", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-unread", when=3)
    fed.failing["t-unread"] = [_transport("timeout") for _ in range(3)]

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["note"] == f"{first_sentence(None, 2, 3)} {NOT_READ_ONE}"
    assert fed.read.count("t-unread") == 2  # one retry, no more


@pytest.mark.parametrize(
    "failure",
    [
        _answered(400),
        _answered(403),
        _answered(404),
        _transport("tls_error"),
        _transport("request_error"),
    ],
    ids=["400", "403", "404", "tls_error", "request_error"],
)
@pytest.mark.asyncio
async def test_a_failure_that_would_come_again_is_not_retried(
    fed: Fed, failure: OnedataApiError
) -> None:
    fed.add("ended", "t-older", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-newer", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-unread", when=3)
    fed.failing["t-unread"] = [failure]

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["note"] == f"{first_sentence(None, 2, 3)} {NOT_READ_ONE}"
    assert fed.read.count("t-unread") == 1


@pytest.mark.asyncio
async def test_without_failures_each_transfer_is_read_once(fed: Fed) -> None:
    for i in range(transfers.FILE_SCAN_PAGE + 8):
        fed.add("ended", f"t-{i}", when=-i)

    await transfers.transfers_of_file(SPACE, PATH)

    assert fed.read == [f"t-{i}" for i in range(transfers.FILE_SCAN_PAGE + 8)]


@pytest.mark.asyncio
async def test_a_budget_spent_before_the_retry_makes_no_request(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [0.0]
    monkeypatch.setattr(transfers, "_monotonic", lambda: now[0])
    monkeypatch.setattr(transfers, "_wait_for", _emulated_wait_for(now, []))
    real = fed.get_transfer

    async def the_budget_ends_with_the_failure(transfer_id: str, *, copied_id: bool = False):
        if transfer_id == "t-unread":
            now[0] = transfers.FILE_SCAN_BUDGET_S
        return await real(transfer_id)

    monkeypatch.setattr(transfers, "get_transfer", the_budget_ends_with_the_failure)
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-unread", when=2)
    fed.failing["t-unread"] = [_transport("timeout")]

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert fed.read == ["t-asked", "t-unread"]
    assert answer["note"] == f"{first_sentence(None, 1, 2)} {NOT_READ_ONE}"  # not a cut read


@pytest.mark.asyncio
async def test_a_retry_cut_by_the_budget_leaves_the_transfer_unread(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The retry is given only what is left of the 60 s, and its late answer is not taken."""
    now = [0.0]
    deadlines: list[float] = []
    monkeypatch.setattr(transfers, "_monotonic", lambda: now[0])
    monkeypatch.setattr(transfers, "_wait_for", _emulated_wait_for(now, deadlines))
    real = fed.get_transfer

    async def slow_the_second_time(transfer_id: str, *, copied_id: bool = False):
        if transfer_id == "t-late" and transfer_id in fed.read:
            now[0] += 90.0
        return await real(transfer_id)

    monkeypatch.setattr(transfers, "get_transfer", slow_the_second_time)
    fed.add("ended", "t-asked", fid=FILE, path=PATH, when=1)
    fed.add("ended", "t-late", fid=FILE, path=PATH, when=2)
    fed.failing["t-late"] = [_transport("timeout")]

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert now[0] == max(deadlines) == transfers.FILE_SCAN_BUDGET_S
    assert fed.read == ["t-asked", "t-late", "t-late"]
    assert answer["transfers"] == ["t-asked"]
    assert answer["note"] == f"{first_sentence(None, 1, 2)} {NOT_READ_ONE}"


@pytest.mark.asyncio
async def test_a_read_cut_at_a_bound_still_retries_and_names_no_newest(
    fed: Fed, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transfers, "MAX_FILE_SCAN", 2)
    fed.add("ended", "t-newer", fid=FILE, path=PATH, when=3)
    fed.add("ended", "t-older", fid=FILE, path=PATH, when=2)
    fed.add("ended", "t-other", when=1)
    fed.failing["t-newer"] = [_transport("timeout")]

    answer = await transfers.transfers_of_file(SPACE, PATH)

    assert answer["transfers"] == ["t-newer", "t-older"]
    assert answer["note"] == f"{first_sentence(None, 2, 2)} {stopped(2)}"
    assert fed.read == ["t-newer", "t-older", "t-newer"]
