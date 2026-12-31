"""A stateful fake of the local Compose federation (Onedata 25.0 shapes) for the panel's tests.

One zone, two providers (owner and local) behind pytest-httpx, answering by host. Files hold
blocks per provider; a write through a provider puts blocks at that provider; a replication
(a transfer, or a QoS rule `providerId=<local>`) copies the owner's blocks to the local
provider after `replication_ticks` calls of `tick()`. `FakeClock.sleep` ticks, so every wait
in the panel's code moves the fake world on without real time.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import unquote

import httpx

from test.unit.k2val.whole_ids import SPACE as WHOLE_ID_SPACE

OWNER_HOST = "https://owner.k2val.datahub.test"
LOCAL_HOST = "https://local.k2val.datahub.test"
ZONE_HOST = "https://zone.k2val.datahub.test"
OWNER_ID = "pOwner"
LOCAL_ID = "pLocal"
API = "/api/v3/oneprovider"
LAST_PAGE_TOKEN = "tok-last"  # 25.0 gives a last page of `/children` a token too
# The names 25.0 takes as `attributes`, as its refusal of any other lists them (asked of a real
# provider on 2026-12-28; test_fakefed_as_25_0.py holds the fake against its answers).
ATTRIBUTES = (
    "fileId",
    "parentFileId",
    "index",
    "type",
    "activePermissionsType",
    "posixPermissions",
    "acl",
    "originProviderId",
    "directShareIds",
    "ownerUserId",
    "hardlinkCount",
    "symlinkValue",
    "name",
    "conflictingName",
    "path",
    "displayGid",
    "displayUid",
    "creationTime",
    "atime",
    "mtime",
    "ctime",
    "size",
    "isFullyReplicatedLocally",
    "localReplicationRate",
    "hasCustomMetadata",
    "hasJsonMetadata",
    "jsonMetadata",
    "effDatasetInheritancePath",
    "effDatasetProtectionFlags",
    "effProtectionFlags",
    "effQosInheritancePath",
    "aggregateQosStatus",
    "archiveRecallRootFileId",
    "xattr.*",
)


def error(status: int, errno: str = "enoent") -> httpx.Response:
    return httpx.Response(
        status, json={"error": {"id": "posix", "details": {"errno": errno}, "description": errno}}
    )


@dataclass
class Node:
    fid: str
    name: str
    parent: str | None
    kind: str  # REG or DIR
    size: int = 0
    blocks: dict[str, list[list[int]]] = field(default_factory=dict)
    local_lag: int = 0  # lookups at the local provider that still fail
    # the file-tool scenarios (design/13-15)
    mode: str = "664"
    data: bytes = b""
    meta: Any = None  # JSON metadata (design/39)


class FakeClock:
    def __init__(self, fed: FakeFed | None = None) -> None:
        self.now = 1_000_000.0
        self.fed = fed
        self.sleeps = 0

    def time(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.sleeps += 1
        if self.fed:
            self.fed.tick()
        await asyncio.sleep(0)


class FakeFed:
    def __init__(self) -> None:
        self.nodes: dict[str, Node] = {}
        self.roots: dict[str, str] = {}  # space name -> root node id
        self.rules: dict[str, dict] = {}
        self.transfers: dict[str, dict] = {}
        self.puts: list[dict] = []  # every PUT content: file, provider, offset (None), length
        self.requests: list[tuple[str, str, str]] = []  # (method, host, path)
        self.size_field = "logicalSize"
        self.replication_ticks = 1
        self.local_lag = 0  # lag given to every new node at the local provider
        self.unexpected: list[str] = []
        self.fail_owner_distribution = False
        self.offset_with_token = 0  # listings that sent both (25.0 rejects them)
        # The stable tools' smoke scenarios (design/16): the order `GET /spaces/{id}/transfers`
        # lists ended transfers in ("newest" first, or "oldest"), and whether the user's spaces
        # can be listed (Oneprovider `GET /spaces` and Onezone `GET /spaces/{id}`), so that a
        # tool given a space NAME resolves it. Off by default: the earlier tests expect none.
        self.ended_order = "newest"
        # A completed transfer's `finishTime` (whole seconds), by its id; None: the detail has
        # no finishTime, as the earlier tests expect (design/27's same-second ST4 tests set it).
        self.finish_time: Any = None
        self.list_spaces = False
        # As 25.0 does: a provider asked for the content of a file it does not hold copies it
        # there. Off by default: the earlier tests expect no such copy.
        self.copy_on_read = False
        # A space's id where it is not its name (RCi): name -> id, in `GET /spaces`.
        self.space_ids: dict[str, str] = {}
        # the storages' QoS labels (design/33): provider id -> {key: value}; none by default
        self.labels: dict[str, dict[str, str]] = {}
        # the whole federation is stopped: every request is refused, as a stopped container does
        self.down = False
        self._seq = 0

    # --- helpers --------------------------------------------------------

    def new_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}{self._seq:06d}"

    def add_space(self, name: str) -> str:
        rid = self.new_id("root")
        self.nodes[rid] = Node(rid, name, None, "DIR")
        self.roots[name] = rid
        return rid

    def path_of(self, node: Node) -> str:
        parts = []
        cur: Node | None = node
        while cur is not None:
            parts.append(cur.name)
            cur = self.nodes.get(cur.parent) if cur.parent else None
        return "/" + "/".join(reversed(parts))

    def find(self, path: str) -> Node | None:
        for n in self.nodes.values():
            if self.path_of(n) == path:
                return n
        return None

    def kids(self, fid: str) -> list[Node]:
        return [n for n in self.nodes.values() if n.parent == fid]

    def by_path(self, path: str) -> Node:
        node = self.find(path)
        assert node is not None, path
        return node

    @staticmethod
    def covered(blocks: list[list[int]], size: int) -> int:
        reach = total = 0
        for off, length in sorted(blocks):
            start, end = max(off, reach), min(off + length, size)
            if end > start:
                total += end - start
                reach = end
        return total

    def tick(self) -> None:
        """Advance pending replications and rules by one step."""
        for obj in [*self.transfers.values(), *self.rules.values()]:
            if obj["status"] in ("completed", "fulfilled"):
                continue
            obj["ticks"] += 1
            if obj["ticks"] >= self.replication_ticks:
                node = self.nodes.get(obj["fileId"])
                is_transfer = any(obj is t for t in self.transfers.values())
                # A transfer copies to its target. A copy to a provider that already holds the
                # data changes nothing, but for the owner's to the local one. A rule is met on
                # `replicasNum` of the storages its expression matches (`matching`): fewer than
                # that can never meet it ("impossible"); it copies to the local provider only when
                # it must, that is when the storages it matches beside the local one are too few
                # (the owner's copy meets the rest).
                if is_transfer:
                    target = obj.get("replicatingProviderId", LOCAL_ID)
                else:
                    found = self.matching(str(obj.get("expression", ""))) or []
                    replicas = int(obj.get("replicasNum", 1))
                    others = [st for st in found if st["providerId"] != LOCAL_ID]
                    if len(found) < replicas:
                        obj["status"] = "impossible"
                        continue
                    target = LOCAL_ID if len(others) < replicas else OWNER_ID
                # PPAM's files and the tasks' are written at the local provider (design/21): a rule
                # or transfer for the owner, or a rule for both, copies them there
                both = not is_transfer and int(obj.get("replicasNum", 1)) > 1
                for held in self._files_under(node):
                    if target == LOCAL_ID and held.blocks.get(OWNER_ID):
                        held.blocks[LOCAL_ID] = [list(b) for b in held.blocks[OWNER_ID]]
                    if (target == OWNER_ID or both) and not held.blocks.get(OWNER_ID):
                        held.blocks[OWNER_ID] = [list(b) for b in held.blocks.get(LOCAL_ID, [])]
                obj["status"] = "completed" if is_transfer else "fulfilled"

    def _files_under(self, node: Node | None) -> list[Node]:
        """The file itself; of a directory, every file below it (a rule set on it covers them)."""
        if node is None or node.kind == "REG":
            return [node] if node is not None else []
        return [
            n for n in self.nodes.values() if n.kind == "REG" and node.fid in self.lineage(n.fid)
        ]

    # --- routing --------------------------------------------------------

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        host = f"{request.url.scheme}://{request.url.host}"
        self.requests.append((request.method, host, request.url.path))
        if self.down:
            raise httpx.ConnectError("connection refused")
        if host == ZONE_HOST and (request.method, request.url.path) == (
            "GET",
            "/api/v3/onezone/configuration",
        ):
            return httpx.Response(200, json={"name": "zone"})
        # Onezone's details of a provider (the readiness tools ask whether it is online)
        if (
            host == ZONE_HOST
            and request.method == "GET"
            and (mm := re.fullmatch(r"/api/v3/onezone/providers/([^/]+)", request.url.path))
            and mm[1] in self.PROVIDER_NAMES
        ):
            name = self.PROVIDER_NAMES[mm[1]]
            return httpx.Response(200, json={"providerId": mm[1], "name": name, "online": True})
        if host == ZONE_HOST and self.list_spaces:
            return self._zone(request)
        provider = {OWNER_HOST: OWNER_ID, LOCAL_HOST: LOCAL_ID}.get(host)
        path = request.url.path
        if provider == LOCAL_ID and request.method == "PUT" and path.startswith("/cdmi/"):
            asked = json.loads(request.content)
            take = self._cdmi_move if "move" in asked else self._cdmi_copy
            return take(path.removeprefix("/cdmi"), asked)
        if provider is None or not path.startswith(API):
            self.unexpected.append(f"{request.method} {request.url}")
            return error(404)
        rest = path[len(API) :]
        body = (
            json.loads(request.content)
            if request.headers.get("content-type", "").startswith("application/json")
            and request.content
            else {}
        )
        q = dict(request.url.params)
        m = request.method
        await asyncio.sleep(0)
        # the local provider does not know a new file yet: by id, as by path, it answers enoent
        if provider == LOCAL_ID and (fid := self._file_id_of(rest, body)) in self.nodes:
            node = self.nodes[fid]
            if node.local_lag > 0:
                node.local_lag -= 1
                return error(400)

        if m == "GET" and rest == "/configuration":
            return httpx.Response(200, json={"providerId": provider, "name": provider})
        if m == "GET" and rest == "/spaces":
            # get_file_distribution enriches provider names from the user's spaces, at the local
            # provider: none here, unless `list_spaces` (design/16). The owner, which only the
            # panel's own client asks (a space's id from its name), always lists them.
            listing = provider == OWNER_ID or self.list_spaces
            listed = (
                [{"spaceId": self.space_ids.get(n, n), "name": n} for n in self.roots]
                if listing
                else []
            )
            return httpx.Response(200, json=listed)
        if m == "POST" and rest.startswith("/lookup-file-id/"):
            return self._lookup(provider, unquote(rest[len("/lookup-file-id/") :]))
        raw_rest = request.url.raw_path.decode().split("?", 1)[0][len(API) :]
        if m == "PUT" and (mm := re.fullmatch(r"/data/([^/]+)/path/(.+)", raw_rest)):
            return self._create_at_path(provider, unquote(mm[1]), mm[2], q, request.content)
        if mm := re.fullmatch(r"/data/([^/]+)/children", rest):
            if m == "POST":
                return self._create(mm[1], q, request.content, provider)
            return self._children(mm[1], body)
        if mm := re.fullmatch(r"/data/([^/]+)/content", rest):
            if m == "GET":
                return self._content(provider, mm[1])
            return self._put(provider, mm[1], q, request.content)
        if mm := re.fullmatch(r"/data/([^/]+)/metadata/json", rest):
            return self._json_metadata(mm[1], request)
        if m == "GET" and (mm := re.fullmatch(r"/data/([^/]+)/metadata/(rdf|xattrs)", rest)):
            if mm[1] not in self.nodes:
                return error(400)
            return error(400, "enodata") if mm[2] == "rdf" else httpx.Response(200, json={})
        if m == "GET" and (mm := re.fullmatch(r"/data/([^/]+)/files", rest)):
            return self._files(mm[1], body)
        if mm := re.fullmatch(r"/data/([^/]+)/distribution", rest):
            return self._distribution(provider, mm[1])
        if mm := re.fullmatch(r"/data/([^/]+)/qos/summary", rest):
            return self._qos_summary(mm[1])
        if mm := re.fullmatch(r"/data/([^/]+)", rest):
            if m == "DELETE":
                return self._delete(mm[1])
            if m == "PUT":
                return self._set_attrs(mm[1], body)
            return self._attrs(mm[1], body)
        if m == "POST" and rest == "/qos_requirements":
            return self._qos_post(body)
        if mm := re.fullmatch(r"/qos_requirements/([^/]+)", rest):
            return self._qos_one(m, mm[1])
        if m == "POST" and rest == "/transfers":
            return self._transfer_post(body)
        if mm := re.fullmatch(r"/transfers/([^/]+)", rest):
            return self._transfer_get(mm[1])
        if m == "GET" and (mm := re.fullmatch(r"/spaces/([^/]+)/transfers", rest)):
            return self._space_transfers(mm[1], q)
        if m == "POST" and (mm := re.fullmatch(r"/spaces/([^/]+)/evaluate_qos_expression", rest)):
            return self._evaluate(mm[1], body)
        # A space by its name, or by the id the whole file ids carry (`whole_ids`): the tools
        # list a file's space's providers from that id before they schedule (design/12, M-46).
        if (
            m == "GET"
            and (mm := re.fullmatch(r"/spaces/([^/]+)", rest))
            and (mm[1] in self.roots or mm[1] == WHOLE_ID_SPACE)
        ):
            return self._space(mm[1])
        self.unexpected.append(f"{m} {request.url}")
        return error(404)

    @staticmethod
    def _file_id_of(rest: str, body: dict) -> str | None:
        """The file id a request is about (in the path or the body), if any."""
        if mm := re.match(r"/data/([^/]+)", rest):
            return mm[1]
        if rest in ("/qos_requirements", "/transfers"):
            return body.get("fileId")
        return None

    # --- handlers -------------------------------------------------------

    def _lookup(self, provider: str, path: str) -> httpx.Response:
        node = self.find(path)
        if node is None:
            upper = path.rpartition("/")[0]
            while upper and (on_the_way := self.find(upper)) is None:
                upper = upper.rpartition("/")[0]
            # a path that goes on behind a regular file (a live run of 2026-12-27)
            return error(400, "enotdir" if upper and on_the_way.kind == "REG" else "enoent")
        if provider == LOCAL_ID and node.local_lag > 0:
            node.local_lag -= 1
            return error(400)
        return httpx.Response(200, json={"fileId": node.fid})

    def _create(
        self, parent: str, q: dict, data: bytes = b"", provider: str = LOCAL_ID
    ) -> httpx.Response:
        if parent not in self.nodes:
            return error(400)
        if any(k.name == q["name"] for k in self.kids(parent)):
            return error(400, "eexist")
        kind = q.get("type", "REG")
        fid = self.new_id("dir" if kind == "DIR" else "file")
        self.nodes[fid] = Node(fid, q["name"], parent, kind, local_lag=self.local_lag)
        if kind == "REG" and data:
            self.nodes[fid].data = data
            self.nodes[fid].size = len(data)
            self.nodes[fid].blocks = {provider: [[0, len(data)]]}  # held where it was written
        return httpx.Response(201, json={"fileId": fid})

    def _children(self, fid: str, body: dict) -> httpx.Response:
        """One page, in name order, as 25.0 documents it: `limit`, then `token` (from the
        previous page) or `offset`, never both. A regular file lists itself as its only entry,
        not an error (measured on 25.0)."""
        node = self.nodes.get(fid)
        if node is None:
            return error(400)
        if refused := self._unknown_attribute(body):
            return refused
        if node.kind != "DIR":
            attributes = body.get("attributes") or ["fileId", "name", "type"]
            return httpx.Response(
                200,
                json={
                    "children": [{a: self._attr(node, a) for a in attributes}],
                    "isLast": True,
                    "nextPageToken": LAST_PAGE_TOKEN,
                },
            )
        if "token" in body and "offset" in body:
            self.offset_with_token += 1
            return httpx.Response(
                400, json={"error": {"id": "badValue", "details": {"key": "offset"}}}
            )
        kids = sorted(self.kids(fid), key=lambda k: k.name)
        start = (
            int(body["token"].removeprefix("tok-")) if "token" in body else body.get("offset", 0)
        )
        limit = body.get("limit", 1000)
        page = kids[start : start + limit]
        attributes = body.get("attributes") or ["fileId", "name", "type"]
        children = [{a: self._attr(k, a) for a in attributes} for k in page]
        last = start + limit >= len(kids)
        token = LAST_PAGE_TOKEN if last else f"tok-{start + limit}"
        return httpx.Response(
            200, json={"children": children, "isLast": last, "nextPageToken": token}
        )

    def _put(self, provider: str, fid: str, q: dict, data: bytes) -> httpx.Response:
        node = self.nodes.get(fid)
        if node is None or node.kind != "REG":
            return error(400)
        offset = int(q["offset"]) if "offset" in q else None
        self.puts.append(
            {
                "file": fid,
                "name": node.name,
                "provider": provider,
                "offset": offset,
                "length": len(data),
            }
        )
        if offset is None:  # no offset: truncate to 0, then write
            node.size = len(data)
            node.data = data
            node.blocks = {provider: [[0, len(data)]] if data else []}
        elif not data:  # empty write at an offset: sets the size, writes no block
            node.size = max(node.size, offset)
        else:
            node.size = max(node.size, offset + len(data))
            if node.data and offset <= len(node.data):  # a file made with its content
                node.data = node.data[:offset] + data + node.data[offset + len(data) :]
            node.blocks.setdefault(provider, []).append([offset, len(data)])
        return httpx.Response(204)

    def _distribution(self, provider: str, fid: str) -> httpx.Response:
        node = self.nodes.get(fid)
        if node is None:
            return error(400)
        if self.fail_owner_distribution and provider == OWNER_ID:
            return error(500, "internalServerError")
        per = {}
        for pid in (OWNER_ID, LOCAL_ID):
            blocks = node.blocks.get(pid, [])
            per[pid] = {
                "success": True,
                self.size_field: node.size,
                "distributionPerStorageBackend": {
                    f"st-{pid}": {
                        "success": True,
                        "blocks": blocks,
                        "physicalSize": sum(b[1] for b in blocks),
                    }
                },
            }
        return httpx.Response(200, json={"type": "REG", "distributionPerProvider": per})

    def _attr(self, node: Node, name: str):
        """One attribute, of the type 25.0 gives it. A directory's size is 0, whether it is
        replicated is not said, and an extended attribute that is not there is null."""
        regular, held = node.kind == "REG", self.covered(node.blocks.get(LOCAL_ID, []), node.size)
        full = {
            "fileId": node.fid,
            "parentFileId": node.parent,
            "index": f"index-{node.fid}",
            "name": node.name,
            "type": node.kind,
            "size": node.size if regular else 0,
            "path": self.path_of(node),
            "activePermissionsType": "posix",
            "posixPermissions": node.mode,
            "acl": [],
            "ownerUserId": "uOwner",
            "originProviderId": OWNER_ID if OWNER_ID in node.blocks else LOCAL_ID,
            "directShareIds": [],
            "hardlinkCount": 1,
            "displayUid": 1000,
            "displayGid": 1000,
            "hasCustomMetadata": node.meta is not None,
            "hasJsonMetadata": node.meta is not None,
            "jsonMetadata": node.meta,
            "effDatasetInheritancePath": "none",
            "effDatasetProtectionFlags": [],
            "effProtectionFlags": [],
            "effQosInheritancePath": self._rules_from(node),
            "aggregateQosStatus": self._rules_status(node.fid),
            "creationTime": 1_700_000_000,
            "atime": 1_700_000_000,
            "mtime": 1_700_000_000,
            "ctime": 1_700_000_000,
            "isFullyReplicatedLocally": held >= node.size if regular else None,
            "localReplicationRate": min(1.0, held / node.size) if regular and node.size else 1.0,
        }
        return full.get(name)

    @staticmethod
    def _unknown_attribute(body: dict) -> httpx.Response | None:
        """25.0's refusal of a name it does not know, with the list of those it does."""
        asked = [str(name) for name in body.get("attributes") or []]
        if all(name in ATTRIBUTES or name.startswith("xattr.") for name in asked):
            return None
        said = f'Bad value: provided "attributes" must be one of: {", ".join(ATTRIBUTES)}.'
        details = {"key": "attributes", "allowed": list(ATTRIBUTES)}
        refused = {"id": "badValueNotAllowed", "details": details, "description": said}
        return httpx.Response(400, json={"error": refused})

    def _rules_from(self, node: Node) -> str:
        """Whether the file's QoS rules are its own or a directory's above it, in 25.0's words."""
        ruled = {rule["fileId"] for rule in self.rules.values()}
        above = ruled & (set(self.lineage(node.fid)) - {node.fid})
        said = {(True, False): "direct", (False, True): "ancestor", (False, False): "none"}
        return said.get((node.fid in ruled, bool(above)), "direct_and_ancestor")

    def _rules_status(self, fid: str) -> str | None:
        """What the QoS rules in effect for a node come to; None without any."""
        lineage = self.lineage(fid)
        has = {rule["status"] for rule in self.rules.values() if rule["fileId"] in lineage}
        return next((s for s in ("impossible", "pending", "fulfilled") if s in has), None)

    def _attrs(self, fid: str, body: dict) -> httpx.Response:
        node = self.nodes.get(fid)
        if node is None:
            return error(400)
        if refused := self._unknown_attribute(body):
            return refused
        names = body.get("attributes") or ["fileId", "name", "type", "size", "path"]
        return httpx.Response(200, json={a: self._attr(node, a) for a in names})

    # --- the file-tool scenarios (design/13-15) ---------------------------

    def _files(self, fid: str, body: dict) -> httpx.Response:
        """`GET /data/{id}/files`: every regular file under the directory, at any depth, with
        its path relative to it (one page; no directories, as on 25.0). A regular file lists
        itself, with the path "." (M-226)."""
        root = self.nodes.get(fid)
        if root is None:
            return error(400)
        if refused := self._unknown_attribute(body):
            return refused
        if root.kind != "DIR":
            attributes = body.get("attributes") or ["path", "name", "type", "size"]
            itself = {**{a: self._attr(root, a) for a in attributes}, "path": "."}
            return self._listed([itself])
        prefix = self.path_of(root) + "/"
        found = [
            n for n in self.nodes.values() if n.kind == "REG" and self.path_of(n).startswith(prefix)
        ]
        attributes = body.get("attributes") or ["path", "name", "type", "size"]
        files = []
        for node in sorted(found, key=self.path_of):
            entry = {a: self._attr(node, a) for a in attributes}
            entry["path"] = self.path_of(node).removeprefix(prefix)
            files.append(entry)
        return self._listed(files)

    @staticmethod
    def _listed(files: list[dict]) -> httpx.Response:
        """A last page of `/files`: no `isLast`, unlike `/children`, and what could not be read."""
        page = {"files": files, "inaccessiblePaths": [], "nextPageToken": None}
        return httpx.Response(200, json=page)

    def _set_attrs(self, fid: str, body: dict) -> httpx.Response:
        node = self.nodes.get(fid)
        if node is None:
            return error(400)
        if set(body) != {"posixPermissions"}:
            return httpx.Response(400, json={"error": {"id": "badValue"}})
        node.mode = body["posixPermissions"]
        return httpx.Response(204)

    def _json_metadata(self, fid: str, request: httpx.Request) -> httpx.Response:
        node = self.nodes.get(fid)
        if node is None:
            return error(400)
        if request.method == "PUT":
            node.meta = json.loads(request.content)
            return httpx.Response(204)
        return error(400, "enodata") if node.meta is None else httpx.Response(200, json=node.meta)

    def _cdmi_copy(self, target: str, body: dict) -> httpx.Response:
        """25.0's copy (Onedata finding 30): the source by its id, never over an existing file."""
        source = self.nodes.get(body["copy"].removeprefix("/cdmi_objectid/"))
        parent = self.find(target.rsplit("/", 1)[0])
        if source is None or parent is None:
            return error(400)
        if self.find(target) is not None:
            return error(400, "eexist")
        fid = self.new_id("file")
        self.nodes[fid] = replace(source, fid=fid, name=target.rsplit("/", 1)[1], parent=parent.fid)
        return httpx.Response(201, text=json.dumps({"objectID": fid}))

    def _cdmi_move(self, target: str, body: dict) -> httpx.Response:
        """25.0's move (`move_file`): the source by its path without the first `/`; the entry
        keeps its id."""
        source = self.find("/" + body["move"])
        parent = self.find(target.rsplit("/", 1)[0])
        if source is None or parent is None:
            return error(404)
        there = self.find(target)
        if there is not None and there is not source:  # a file: deleted, without a word (M-185)
            del self.nodes[there.fid]
        source.name, source.parent = target.rsplit("/", 1)[1], parent.fid
        return httpx.Response(201, text="{}")

    def _content(self, provider: str, fid: str) -> httpx.Response:
        node = self.nodes.get(fid)
        if node is None or node.kind != "REG":
            return error(400)
        if self.copy_on_read and node.data:
            node.blocks[provider] = [[0, len(node.data)]]
        return httpx.Response(
            200, content=node.data, headers={"Content-Type": "application/octet-stream"}
        )

    def _create_at_path(
        self, provider: str, base: str, raw: str, q: dict, data: bytes
    ) -> httpx.Response:
        """`PUT /data/{base}/path/{rel}?type=..&create_parents=..` (swagger
        create_file_at_path): parents made when asked, eexist on any existing last segment,
        eacces when a parent on the path is a regular file (measured on 25.0, which does not
        send enotdir)."""
        if base not in self.nodes:
            return error(400)
        names = [unquote(part) for part in raw.split("/")]
        if any(n in ("", ".", "..") for n in names):
            return httpx.Response(
                400, json={"error": {"id": "badValue", "details": {"key": "path"}}}
            )
        current = base
        for name in names[:-1]:
            found = next((k for k in self.kids(current) if k.name == name), None)
            if found is None:
                if q.get("create_parents") != "true":
                    return error(400, "enoent")
                found = Node(self.new_id("dir"), name, current, "DIR")
                self.nodes[found.fid] = found
            elif found.kind != "DIR":
                return error(400, "eacces")
            current = found.fid
        if any(k.name == names[-1] for k in self.kids(current)):
            return error(400, "eexist")
        kind = q.get("type", "REG")
        fid = self.new_id("dir" if kind == "DIR" else "file")
        node = Node(fid, names[-1], current, kind, local_lag=self.local_lag)
        if kind == "REG":
            node.data = data
            node.size = len(data)
            node.blocks = {provider: [[0, len(data)]] if data else []}
        self.nodes[fid] = node
        return httpx.Response(201, json={"fileId": fid})

    def _delete(self, fid: str) -> httpx.Response:
        if fid not in self.nodes:
            return error(400)
        stack = [fid]
        while stack:
            cur = stack.pop()
            stack.extend(k.fid for k in self.kids(cur))
            self.nodes.pop(cur, None)
        return httpx.Response(204)

    def lineage(self, fid: str) -> set[str]:
        """The node and its ancestors, up to the space root."""
        out: set[str] = set()
        cur = self.nodes.get(fid)
        while cur is not None and cur.fid not in out:
            out.add(cur.fid)
            cur = self.nodes.get(cur.parent) if cur.parent else None
        return out

    def _qos_summary(self, fid: str) -> httpx.Response:
        if fid not in self.nodes:
            return error(400)
        # effective, as Onedata's: the node's own rules and those inherited from its ancestors
        lineage = self.lineage(fid)
        reqs = {q: r["status"] for q, r in self.rules.items() if r["fileId"] in lineage}
        status = self._rules_status(fid) or "fulfilled"  # 25.0's word without any rule, too
        return httpx.Response(200, json={"requirements": reqs, "status": status})

    def _qos_post(self, body: dict) -> httpx.Response:
        qid = self.new_id("q")
        self.rules[qid] = {**body, "status": "pending", "ticks": 0}
        return httpx.Response(201, json={"qosRequirementId": qid})

    def _qos_one(self, method: str, qid: str) -> httpx.Response:
        rule = self.rules.get(qid)
        if rule is None:
            return error(404, "enoent")
        if method == "DELETE":
            del self.rules[qid]
            return httpx.Response(204)
        return httpx.Response(
            200,
            json={
                "qosRequirementId": qid,
                "fileId": rule["fileId"],
                "expression": rule["expression"],  # 25.0's name, not the swagger's
                "replicasNum": rule["replicasNum"],
                "status": rule["status"],
            },
        )

    # Provider names, as the space's providers list them (`GET /spaces/{id}`); here a space's
    # id is its name.
    PROVIDER_NAMES = {LOCAL_ID: "vistula-dc", OWNER_ID: "nordic-marine-dc"}

    def space_of(self, fid: str) -> str | None:
        root = next((n for n in map(self.nodes.get, self.lineage(fid)) if n and not n.parent), None)
        return root.name if root is not None else None

    def _space(self, space: str) -> httpx.Response:
        providers = [{"providerId": p, "providerName": n} for p, n in self.PROVIDER_NAMES.items()]
        return httpx.Response(200, json={"spaceId": space, "name": space, "providers": providers})

    def _transfer_post(self, body: dict) -> httpx.Response:
        """As 25.0 is expected to answer (unverified; the live test prints the real bodies): an
        unknown file is a 404, a target outside the space's providers a 400 naming the space."""
        if body.get("fileId") not in self.nodes:
            return error(404)
        evicts = body.get("type") == "eviction"
        target = body.get("evictingProviderId" if evicts else "replicatingProviderId")
        if target not in self.PROVIDER_NAMES:
            details = {"spaceId": self.space_of(body["fileId"]), "providerId": target}
            return httpx.Response(
                400,
                json={
                    "error": {
                        "id": "spaceNotSupportedBy",
                        "details": details,
                        "description": f"Space is not supported by provider {target}.",
                    }
                },
            )
        # The shape op-worker 25.0 gives a transfer: hex, "ch", four hex (get_transfer refuses
        # a value no transfer id can be, M-68).
        self.new_id("t")  # advances the sequence, as every new object does
        tid = f"{self._seq:032x}ch{self._seq % 0x10000:04x}"
        node = self.nodes[body["fileId"]]
        if evicts:  # done at once, of each file that is whole at the other site (design/64)
            for held in self._files_under(node):
                rest = [b for pid, bs in held.blocks.items() if pid != target for b in bs]
                if self.covered(rest, held.size) >= held.size:
                    held.blocks[target] = []
        self.transfers[tid] = {
            **body,
            "status": "completed" if evicts else "pending",
            "ticks": 0,
            # kept as at scheduling: a transfer outlives its file, as on 25.0
            "filePath": self.path_of(node),
            "spaceId": self.space_of(body["fileId"]),
            "scheduleTime": 1_700_000_000 + self._seq,
        }
        return httpx.Response(201, json={"transferId": tid})

    def _transfer_get(self, tid: str) -> httpx.Response:
        """The swagger's TransferStatus fields the tools and tests read (25.0's real body is
        unverified)."""
        t = self.transfers.get(tid)
        if t is None:
            return error(404)
        ended = t["status"] == "completed"
        size = self.nodes[t["fileId"]].size if t["fileId"] in self.nodes else 0
        body = {
            "type": t.get("type", "replication"),
            "spaceId": t.get("spaceId"),
            "dataSourceType": t.get("dataSourceType", "file"),
            "fileId": t["fileId"],
            "filePath": t.get("filePath"),
            "transferStatus": "completed" if ended else "scheduled",
            "replicationStatus": t["status"],
            "replicatingProviderId": t.get("replicatingProviderId"),
            "bytesReplicated": size if ended else 0,
            "scheduleTime": t.get("scheduleTime"),
        }
        if ended and self.finish_time is not None:
            body["finishTime"] = self.finish_time(tid)
        return httpx.Response(200, json=body)

    def _space_transfers(self, space: str, q: dict) -> httpx.Response:
        """`GET /spaces/{id}/transfers?state=..&limit=..&page_token=..` (swagger
        get_all_transfers): ids only. `ended` lists completed transfers in `ended_order`;
        `ongoing` the pending ones; `waiting` none. The token is the next offset."""
        if space not in self.roots:
            return error(404)
        state = q.get("state", "ongoing")
        mine = [(tid, t) for tid, t in self.transfers.items() if t.get("spaceId") == space]
        if state == "ended":
            ids = [tid for tid, t in mine if t["status"] == "completed"]
            if self.ended_order == "newest":
                ids.reverse()
        elif state == "ongoing":
            ids = [tid for tid, t in mine if t["status"] != "completed"]
        else:
            ids = []
        start = int(q.get("page_token") or 0)
        limit = int(q.get("limit", 100))
        page = ids[start : start + limit]
        token = str(start + limit) if start + limit < len(ids) else None
        return httpx.Response(200, json={"transfers": page, "nextPageToken": token})

    # --- QoS expressions (design/16) ------------------------------------------------------

    # One storage per provider, as in the distribution answers (`st-<provider id>`).
    STORAGES = (
        {"id": f"st-{OWNER_ID}", "providerId": OWNER_ID},
        {"id": f"st-{LOCAL_ID}", "providerId": LOCAL_ID},
    )

    def matching(self, expression: str) -> list[dict] | None:
        """The storages an expression matches, or None when it does not parse. A small form of
        Onedata's grammar: `anyStorage`, `providerId=<id>`, `storageId=<id>`, any other
        `key=value` (matched against the provider's `labels`), parentheses, and the operators
        `|` (union), `&` (intersection) and `\\` (difference), left to right."""
        tokens = re.findall(r"\(|\)|\||&|\\|[^()|&\\]+", expression)
        tokens = [t.strip() for t in tokens if t.strip()]
        pos = 0

        def term() -> set[str] | None:
            nonlocal pos
            if pos >= len(tokens):
                return None
            tok = tokens[pos]
            pos += 1
            if tok == "(":
                inner = expr()
                if inner is None or pos >= len(tokens) or tokens[pos] != ")":
                    return None
                pos += 1
                return inner
            if tok == "anyStorage":
                return {st["id"] for st in self.STORAGES}
            key, eq, value = (part.strip() for part in tok.partition("="))
            if not eq or not key or not value or "=" in value:
                return None
            if field_name := {"providerId": "providerId", "storageId": "id"}.get(key):
                return {st["id"] for st in self.STORAGES if st[field_name] == value}
            return {
                st["id"]
                for st in self.STORAGES
                if self.labels.get(st["providerId"], {}).get(key) == value
            }

        def expr() -> set[str] | None:
            nonlocal pos
            left = term()
            while left is not None and pos < len(tokens) and tokens[pos] in ("|", "&", "\\"):
                op = tokens[pos]
                pos += 1
                right = term()
                if right is None:
                    return None
                left = left | right if op == "|" else left & right if op == "&" else left - right
            return left

        found = expr()
        if found is None or pos != len(tokens):
            return None
        return [dict(st) for st in self.STORAGES if st["id"] in found]

    def _evaluate(self, space: str, body: dict) -> httpx.Response:
        """`POST /spaces/{id}/evaluate_qos_expression` (swagger evaluate_qos_expression)."""
        if space not in self.roots and space not in self.space_ids.values():
            return error(404)
        found = self.matching(str(body.get("expression", "")))
        if found is None:
            return httpx.Response(400, json={"error": {"id": "invalidQosExpression"}})
        named = [{**st, "name": st["id"]} for st in found]
        return httpx.Response(
            200, json={"matchingStorageBackends": named, "matchingStorages": named}
        )

    def _zone(self, request: httpx.Request) -> httpx.Response:
        """Onezone `GET /spaces/{id}` (with `list_spaces`): a space's details, by its name, so
        that a tool given one finds the id, or by the id the whole file ids carry, as `_space`.
        Anything else at the zone is unexpected."""
        mm = re.fullmatch(r"/api/v3/onezone/spaces/([^/]+)", request.url.path)
        if request.method == "GET" and mm and mm[1] in (*self.roots, WHOLE_ID_SPACE):
            providers = dict.fromkeys(self.PROVIDER_NAMES, 2_147_483_648)
            return httpx.Response(
                200, json={"spaceId": mm[1], "name": mm[1], "providers": providers}
            )
        self.unexpected.append(f"{request.method} {request.url}")
        return error(404)
