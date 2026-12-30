"""The trash of a space, as the harness reads and empties it (design/69).

`delete_file` moves what it deletes to a place of its own, `/<space>/.mcp-trash/<place>/<name>`; the
JSON metadata of that place says where it was (`deleted_from`, a full path). What is moved keeps
its id, its metadata and the rules set on it. So a file in the trash still answers by its id, and a
reading by id has to ask where the file is.

A place's name says when it was made: `<until>--<time>--<random>`, where `until` is the end that the
server gave it, or `never`. (The first drafts of the server wrote `<time>-<random>`; such places may
still lie in a test federation.) After a deletion the server removes places that are past their end.
In a run that is 30 days (`app.configure_environment` hands over no other time), so none of them is
a running trial's; but one may go while the trash is read (`places`).

A place is a trial's when what lies in it was deleted from the trial's directory. Where the
metadata could not be set, it is the trial's when a file that the trial knows lies in it."""

from __future__ import annotations

import asyncio
import contextlib
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from benchmark.k2val.federation import FedApi

TRASH = ".mcp-trash"
DEPTH = 8  # levels below a place that are read
KEPT_S = 24 * 3600.0  # what is older goes before a run
READS_AT_ONCE = 6
_TIME = r"\d{8}-\d{6}"
_NAMES = (re.compile(rf"({_TIME})-\w+"), re.compile(rf"(?:{_TIME}|never)--({_TIME})--\w+"))
_UNTIL = re.compile(rf"({_TIME})--{_TIME}--\w+")


def _past_its_end(name: str) -> bool:
    """Whether a server with levels may be removing this place now: never a running trial's."""
    now = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return bool((dated := _UNTIL.fullmatch(name)) and dated[1] < now)


def in_trash(path: Any) -> bool:
    parts = str(path or "").strip("/").split("/")
    return len(parts) > 1 and parts[1] == TRASH


@dataclass(frozen=True)
class Place:
    """One deletion: a directory in the trash."""

    file_id: str
    path: str
    deleted_from: str | None  # None: it does not say
    tree: dict[str, dict[str, Any]] = field(default_factory=dict)  # `FedApi.tree`'s form

    @property
    def made_at(self) -> float | None:
        """When, by its name (UTC); None: the name does not say."""
        name = self.path.rsplit("/", 1)[-1]
        if not (made := next((m for form in _NAMES if (m := form.fullmatch(name))), None)):
            return None
        try:
            return datetime.strptime(made[1], "%Y%m%d-%H%M%S").replace(tzinfo=UTC).timestamp()
        except ValueError:
            return None

    def is_of(self, directory: str, known: Collection[str] = ()) -> bool:
        if self.deleted_from is None:
            return any(e["fileId"] in known for e in self.tree.values())
        return f"{self.deleted_from.rstrip('/')}/".startswith(f"{directory.rstrip('/')}/")

    def was_at(self, rel: str) -> str:
        """The full path that an entry of the place (`<name>/...`) had."""
        above = (self.deleted_from or "").rstrip("/").rpartition("/")[0]
        return f"{above}/{rel}"


async def places(fed: FedApi, space: str) -> tuple[list[Place], list[str]]:
    """(every place in the trash of a space, as the local provider shows it, what could not be
    read). The local one: it is where the server deletes, and the other learns of it later. A place
    that goes while it is read is no longer there, and no error; nor is one that is past its end
    and only half there."""
    root = await fed.lookup("local", f"/{space}/{TRASH}")
    if root is None:
        return [], []
    errors: list[str] = []
    turn = asyncio.Semaphore(READS_AT_ONCE)

    async def read(kid: dict[str, Any]) -> Place | None:
        path = f"/{space}/{TRASH}/{kid.get('name')}"
        async with turn:
            try:
                said = await fed.json_metadata("local", kid["fileId"])
                where = said.get("deleted_from") if isinstance(said, dict) else None
                tree = await fed.tree("local", kid["fileId"], max_depth=DEPTH)
            except Exception as e:  # noqa: BLE001 - said by the caller
                if _past_its_end(str(kid.get("name"))):
                    return None
                with contextlib.suppress(Exception):
                    if await fed.attrs("local", kid["fileId"], ["name"]) is None:
                        return None  # the server has emptied it by now
                errors.append(f"{path}: {type(e).__name__}: {e}")
                return None
        return Place(kid["fileId"], path, where if isinstance(where, str) else None, tree)

    kids = [k for k in await fed.children("local", root) if k.get("type") == "DIR"]
    return [p for p in await asyncio.gather(*map(read, kids)) if p is not None], errors


async def lies_there(fed: FedApi, file_id: str) -> bool:
    """Whether an entry that answers by its id lies in the trash."""
    seen = await fed.attrs("local", file_id, ["path"])
    return in_trash((seen or {}).get("path"))
