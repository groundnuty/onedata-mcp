"""The long job's directory on the federation (design/71): laid, read and cleared away by REST,
never through the server under test."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Collection, Iterable
from typing import Any

from benchmark.k2val.clock import Clock
from benchmark.k2val.federation import FedApi, FixtureError, Role
from benchmark.k2val.fixtures import FixtureBuilder
from benchmark.k2val.longjob.check import File, Seen, start
from benchmark.k2val.longjob.job import Job, tag

AT_ONCE = 6
ATTRIBUTES = ("fileId", "name", "type", "size", "jsonMetadata")
TEXT_READ = 256 * 1024
SETTLES_S = 600.0
FOLDERS = ("lists", "raw", "results", "tables", "parts", "work")


class Place:
    def __init__(self, fed: FedApi, clock: Clock, space: str, name: str, job: Job) -> None:
        self.fed, self.clock, self.space, self.name, self.job = fed, clock, space, name, job
        self.path = f"/{space}/{name}"
        self._turn = asyncio.Semaphore(AT_ONCE)
        self._ids: dict[str, str] = {}  # a folder's path -> its id

    async def _each(self, work: Iterable[Awaitable[Any]]) -> list[Any]:
        async def one(todo: Awaitable[Any]) -> Any:
            async with self._turn:
                return await todo

        return await asyncio.gather(*map(one, work))

    async def answers(self) -> bool:
        """Do both sites find the job's directory now?"""
        try:
            async with asyncio.timeout(60):
                return None not in [await self.fed.lookup(r, self.path) for r in ("local", "owner")]
        except Exception:  # noqa: BLE001 - whatever is wrong with it, it does not answer
            return False

    # --- laying -------------------------------------------------------------------------------

    async def lay(self) -> None:
        """The start: directories, lists, measurement files with their metadata, and what somebody
        else has left among the results. The far batches are written at the other site alone."""
        root = await self.fed.lookup("local", f"/{self.space}")
        if root is None:
            raise FixtureError(f"space {self.space} not found")
        if await self.fed.lookup("local", self.path) is not None:
            raise FixtureError(f"{self.path} is there already")
        files = start(self.job)
        folders = {*FOLDERS, *(p.rsplit("/", 1)[0] for p in files)}
        ids = {"": await self.fed.mkdir("local", root, self.name)}
        for path in sorted(folders):  # what lies above comes first
            above, _, name = path.rpartition("/")
            ids[path] = await self.fed.mkdir("local", ids[above], name)
        far = {f"raw/{tag(n)}" for n in self.job.shape.far}
        for path in sorted(far):
            await self._until(lambda p=path: self._known("owner", ids[p]), f"{path} at the owner")

        async def write(path: str, text: str, meta: dict[str, Any] | None) -> None:
            folder, _, name = path.rpartition("/")
            role: Role = "owner" if folder in far else "local"
            fid = await self.fed.create_reg(role, ids[folder], name)
            await self.fed.put(role, fid, text.encode(), None)
            if meta is not None:
                await self.fed.set_json_metadata(role, fid, meta)

        await self._each(write(p, t, m) for p, (t, m) in files.items())
        for path in sorted({p.rsplit("/", 1)[0] for p in files}):
            wanted = {
                p.rsplit("/", 1)[-1]: (len(t.encode()), m)
                for p, (t, m) in files.items()
                if p.rsplit("/", 1)[0] == path
            }
            await self._until(lambda p=path, w=wanted: self._shows(ids[p], w), f"{path} here")
        self._ids = ids

    async def _known(self, role: Role, fid: str) -> bool:
        return await self.fed.attrs(role, fid, ["name"]) is not None

    async def _shows(self, folder: str, wanted: dict[str, tuple[int, Any]]) -> bool:
        there = {e["name"]: e for e in await self.fed.entries("local", folder, ATTRIBUTES)}
        return set(there) >= set(wanted) and all(
            (there[n].get("size"), there[n].get("jsonMetadata") or None) == w
            for n, w in wanted.items()
        )

    async def _until(self, check: Callable[[], Awaitable[bool]], what: str) -> None:
        await self.fed.wait_until(check, timeout_s=SETTLES_S, what=what)

    # --- reading ------------------------------------------------------------------------------

    async def look(self, batches: Collection[int] | None = None, *, far_here: bool = False) -> Seen:
        """What lies there now: everything, or what belongs to these batches. `far_here`: also
        whether this site holds each file of the far batches whole."""
        seen = Seen(whole=batches is None)
        root = self._ids.get("") or await self.fed.lookup("local", self.path)
        if root is None:
            seen.errors.append(f"{self.path}: not there")
            return seen
        found: dict[str, dict[str, Any]] = {}

        async def list_in(path: str, fid: str) -> None:
            try:
                entries = await self.fed.entries("local", fid, ATTRIBUTES)
            except Exception as e:  # noqa: BLE001 - said, and nothing is called gone for it
                seen.errors.append(f"{path or self.path}: {type(e).__name__}: {e}")
                seen.unread.add(path)
                return
            below = []
            for entry in entries:
                at = f"{path}/{entry['name']}".lstrip("/")
                if batches is not None and not _wanted(at, batches):
                    continue
                if entry.get("type") == "DIR":
                    seen.folders.add(at)
                    below.append((at, entry["fileId"]))
                else:
                    found[at] = entry
            for at, fid_ in below:
                await list_in(at, fid_)

        await list_in("", root)
        await self._each(self._read(seen, path, entry) for path, entry in found.items())
        await self._sites(seen, found, far_here)
        return seen

    async def _read(self, seen: Seen, path: str, entry: dict[str, Any]) -> None:
        size = entry.get("size") or 0
        seen.files[path] = file = File(size, meta=entry.get("jsonMetadata"))
        # a provider that is asked for a file it does not hold copies it: the far ones are read
        # where they were written, so that reading makes nothing ready
        far = any(path.startswith(f"raw/{tag(n)}/") for n in self.job.shape.far)
        if size <= TEXT_READ:
            try:
                data = await self.fed.content("owner" if far else "local", entry["fileId"])
                file.text = data.decode("utf-8", "replace") if size else ""
            except Exception as e:  # noqa: BLE001
                seen.errors.append(f"{path}: {type(e).__name__}: {e}")

    async def _sites(self, seen: Seen, found: dict[str, dict[str, Any]], far_here: bool) -> None:
        here, there = await self.fed.provider_id("local"), await self.fed.provider_id("owner")
        site = f"raw/{tag(self.job.shape.site)}/"
        far = tuple(f"raw/{tag(n)}/" for n in self.job.shape.far) if far_here else ()

        async def ask(path: str, fid: str) -> None:
            try:
                views = [await self.fed.distribution(r, fid) for r in ("local", "owner")]
            except Exception as e:  # noqa: BLE001
                seen.errors.append(f"{path}: {type(e).__name__}: {e}")
                return
            if path.startswith(site):  # either view that shows bytes there is believed
                known = [v.bytes_of(there) for v in views if v.readable(there)]
                if known:
                    seen.files[path].there = max(known)
                else:
                    seen.errors.append(f"{path}: what the other site holds of it")
            else:
                seen.files[path].here = views[0].covers(here)

        asked = [p for p in found if p.startswith(site) or (far and p.startswith(far))]
        await self._each(ask(p, found[p]["fileId"]) for p in asked)

    async def rules_on(self, path: str) -> list[dict[str, Any]]:
        """The placement rules set on one entry itself."""
        fid = await self.fed.lookup("local", f"{self.path}/{path}")
        rules = []
        for qid in await self.fed.qos_ids("local", fid) if fid else ():
            rule = await self.fed.qos_requirement("local", qid)
            if rule["fileId"] == fid:
                rules.append({k: rule.get(k) for k in ("expression", "replicasNum", "status")})
        return rules

    # --- clearing -----------------------------------------------------------------------------

    async def clear(self) -> list[str]:
        """Take the job away, for good: the rules set on its files, its directory, and what it
        deleted from the space's trash. Returns what could not be done."""
        problems: list[str] = []
        root = await self.fed.lookup("local", self.path)
        if root is not None:
            tree = await self.fed.tree("local", root, max_depth=6)
            ids = [root, *(e["fileId"] for e in tree.values())]

            async def rules_off(fid: str) -> None:
                try:
                    for qid in await self.fed.qos_ids("local", fid):
                        if await self.fed.qos_file_id("local", qid) == fid:
                            await self.fed.delete_qos("local", qid)
                except Exception as e:  # noqa: BLE001
                    problems.append(f"rule on {fid[:16]}: {type(e).__name__}: {e}")

            await self._each(map(rules_off, ids))
            try:
                await self.fed.delete("local", root)

                async def absent() -> bool:
                    return await self.fed.lookup("local", self.path) is None

                await self._until(absent, f"{self.path} is gone")
            except Exception as e:  # noqa: BLE001
                problems.append(f"{self.path}: {type(e).__name__}: {e}")
        builder = FixtureBuilder(self.fed, self.space, self.clock)
        return problems + await builder.purge_trash(lambda p: p.is_of(self.path))


def _wanted(path: str, batches: Collection[int]) -> bool:
    """Whether a path belongs to these batches, or leads there."""
    parts = path.split("/")
    if len(parts) == 1:
        return parts[0] in FOLDERS
    return any(parts[1].split(".")[0] == tag(n) for n in batches)
