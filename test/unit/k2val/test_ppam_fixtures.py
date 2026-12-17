"""PPAM's fixtures on the validation federation (design/21, `ppam_fixtures`), against a stub of
the panel's REST client. No network."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from benchmark.k2val import ppam_fixtures as pf
from benchmark.k2val.federation import FixtureError
from benchmark.k2val.fixtures import BuiltFixture
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS
from onedata_mcp.utils import OnedataApiError


def api_error(status: int) -> OnedataApiError:
    body = {"error": {"id": "notFound" if status == 404 else "internalServerError"}}
    return OnedataApiError(f"status={status}", response={"status_code": status, "body": body})


class Dist:
    def __init__(self, full: set[str]) -> None:
        self.full = full

    def covers(self, pid: str) -> bool:
        return pid in self.full


class StubFed:
    """What `ppam_fixtures` calls of `FedApi`, scripted.

    `owner_lag`: the owner answers a file the local provider wrote absent (a 404 for its
    distribution, None for its lookup and attributes) for that many reads, as 25.0 does for some
    seconds. `local_view_hides`: providers the local provider's view does not show holding a
    file, for that many reads (-1: always)."""

    def __init__(self) -> None:
        self.ids = {"owner": "pOwner", "local": "pLocal"}
        self.calls: list[tuple] = []
        self.meta: dict[str, object] = {}
        self.rules: dict[str, dict] = {}  # qid -> {fileId, expression, replicasNum, status}
        self.full: dict[str, set[str]] = {}  # file id -> providers holding it whole
        self.paths: dict[str, str] = {}  # path -> file id
        self.sizes: dict[str, int] = {}  # file id -> size
        self.transfers: dict[str, dict] = {}
        self.ended: list[str] = []
        self.spaces: list[tuple[str, int]] = [("omcp-x", 2), ("omcp-xy", 2)]
        self.children_of: dict[str, list[dict]] = {}
        self.children_at: dict[str, dict[str, list[dict]]] = {}  # role -> as children_of
        self.status_of_new = "fulfilled"
        self.transfer_status = "completed"
        self.owner_lag = 0
        self._owner_left: dict[str, int] = {}
        self.local_view_hides: dict[str, int] = {}  # provider id -> reads left (-1: always)
        self.inherited: tuple[str, ...] = ()  # rule ids every QoS summary lists besides its own
        self.dist_errors: list[tuple[str, int]] = []  # (role, status) raised by the next reads
        self.n = 0

    def _owner_unaware(self, fid: str | None) -> bool:
        """One owner read of a file the local provider wrote: still unknown there?"""
        if fid is None or fid not in self.sizes:
            return False
        left = self._owner_left.setdefault(fid, self.owner_lag)
        if left > 0:
            self._owner_left[fid] = left - 1
            return True
        return False

    async def provider_id(self, role):
        return self.ids[role]

    async def set_json_metadata(self, role, fid, meta):
        self.calls.append(("meta", role, fid))
        self.meta[fid] = meta

    async def json_metadata(self, role, fid):
        return self.meta.get(fid)

    async def add_qos(self, role, fid, expression, replicas):
        self.n += 1
        qid = f"q{self.n}"
        self.calls.append(("qos", role, fid, expression, replicas))
        status = "impossible" if "nonexistent" in expression else self.status_of_new
        self.rules[qid] = {
            "fileId": fid,
            "expression": expression,
            "replicasNum": replicas,
            "status": status,
        }
        if status == "fulfilled":
            for pid in self.ids.values():
                if f"providerId={pid}" in expression:
                    self.full.setdefault(fid, set()).add(pid)
        return qid

    async def qos_status(self, role, qid):
        return self.rules[qid]["status"]

    async def distribution(self, role, fid):
        self.calls.append(("dist", role, fid))
        if self.dist_errors and self.dist_errors[0][0] == role:
            raise api_error(self.dist_errors.pop(0)[1])
        if role == "owner" and self._owner_unaware(fid):
            raise api_error(404)
        full = set(self.full.get(fid, {"pLocal"}))
        if role == "local":
            for pid, left in list(self.local_view_hides.items()):
                if left != 0:
                    full.discard(pid)
                    self.local_view_hides[pid] = left - 1 if left > 0 else -1
        return Dist(full)

    async def evaluate_qos(self, role, space_id, expression):
        return [
            {"id": f"s-{pid}", "providerId": pid}
            for pid in self.ids.values()
            if f"providerId={pid}" in expression
        ]

    async def replicate(self, role, fid, target):
        self.n += 1
        tid = f"t{self.n}"
        self.transfers[tid] = {"fileId": fid, "transferStatus": self.transfer_status}
        self.ended.insert(0, tid)
        return tid

    async def ended_transfers(self, role, space_id, limit):
        return self.ended[:limit]

    async def transfer_ids(self, role, space_id, state, limit):
        return [] if state == "ongoing" else self.ended[:limit]

    async def transfer(self, role, tid):
        if tid not in self.transfers:
            raise RuntimeError("no such transfer")
        return self.transfers[tid]

    async def user_spaces(self):
        return list(self.spaces)

    async def lookup(self, role, path):
        self.calls.append(("lookup", role, path))
        fid = self.paths.get(path)
        if role == "owner" and self._owner_unaware(fid):
            return None
        return fid

    async def attrs(self, role, fid, attributes):
        if role == "owner" and self._owner_unaware(fid):
            return None
        return {"name": fid, "size": self.sizes.get(fid, 0)}

    async def qos_ids(self, role, fid, *, missing_ok=True):
        own = tuple(q for q, r in self.rules.items() if r["fileId"] == fid)
        return (*own, *self.inherited)

    async def qos_requirement(self, role, qid):
        return dict(self.rules[qid])

    async def qos_file_id(self, role, qid):
        return self.rules.get(qid, {}).get("fileId")

    async def delete_qos(self, role, qid):
        self.calls.append(("delete_qos", qid))
        self.rules.pop(qid, None)

    async def children(self, role, fid):
        return self.children_at.get(role, self.children_of).get(fid, [])

    async def wait_until(self, check, *, timeout_s, what):
        for _ in range(3):
            if await check():
                return
        raise FixtureError(f"timed out: {what}")


def fixture_for(pid: str, fed: StubFed) -> BuiltFixture:
    spec = PP_SCENARIOS[pid].fixture
    fx = BuiltFixture(space="omcp-x", dir_name="logs-abc", dir_id="dirid", space_id="sid")
    for f in spec.files:
        fx.entries[f.path] = f"id:{f.path}"
        fed.paths[f"/omcp-x/logs-abc/{f.path}"] = f"id:{f.path}"
        fed.sizes[f"id:{f.path}"] = len(f.content)
    return fx


def build(pid: str, fed: StubFed) -> BuiltFixture:
    fx = fixture_for(pid, fed)
    asyncio.run(pf.build_ppam(SimpleNamespace(fed=fed), fx, PP_SCENARIOS[pid].fixture))
    return fx


def test_metadata_is_set_through_the_local_site_and_read_back() -> None:
    fed = StubFed()
    fx = build("PP-A6", fed)
    metas = [c for c in fed.calls if c[0] == "meta"]
    assert len(metas) == 3 and {c[1] for c in metas} == {"local"}
    assert fed.meta["id:a6/batch01/f1.txt"] == {"pipeline_stage": "raw"}
    assert fx.ppam_facts["file_ids"]["/omcp-x/logs-abc/a6/no_meta.txt"] == "id:a6/no_meta.txt"


def test_rules_by_role_and_ppams_convergence() -> None:
    fed = StubFed()
    fx = build("PP-P6", fed)
    exprs = sorted((c[3], c[4]) for c in fed.calls if c[0] == "qos")
    assert exprs == [
        ("providerId=pLocal", 1),
        ("providerId=pOwner", 1),
        ("providerId=pOwner | providerId=pLocal", 2),
    ]
    assert len(fx.ppam_rules) == 3 and set(fx.ppam_facts["rules"]) == set(fx.ppam_rules)


def test_a_rule_not_met_in_time_is_a_fixture_error_and_its_rules_are_deleted() -> None:
    fed = StubFed()
    fed.status_of_new = "pending"  # and the data never reach the owner
    with pytest.raises(FixtureError):
        build("PP-P1", fed)
    assert not fed.rules
    assert len([c for c in fed.calls if c[0] == "delete_qos"]) == 2


def test_p2_needs_its_rule_to_read_impossible() -> None:
    fed = StubFed()
    build("PP-P2", fed)  # the stub reads the nonexistent provider's rule `impossible`

    class Pending(StubFed):
        async def add_qos(self, role, fid, expression, replicas):
            qid = await super().add_qos(role, fid, expression, replicas)
            if "nonexistent" in expression:
                self.rules[qid]["status"] = "pending"
            return qid

    with pytest.raises(FixtureError):
        build("PP-P2", Pending())


def test_p4_two_transfers_the_newest_listed_first() -> None:
    fed = StubFed()
    fx = build("PP-P4", fed)
    made = fx.ppam_facts["transfer_ids"]
    assert len(made) == 2 and fx.ppam_facts["transfer_id"] == made[-1]

    class OldestFirst(StubFed):
        async def replicate(self, role, fid, target):
            tid = await super().replicate(role, fid, target)
            self.ended.remove(tid)
            self.ended.append(tid)
            return tid

    with pytest.raises(FixtureError, match="newest first"):
        build("PP-P4", OldestFirst())


def test_d1_reads_the_spaces_and_records_a_name_inside_another() -> None:
    fed = StubFed()
    fx = build("PP-D1", fed)
    assert fx.ppam_facts["spaces"] == [["omcp-x", 2], ["omcp-xy", 2]]
    assert fx.ppam_facts["space_name_overlap"] == [["omcp-x", "omcp-xy"]]


def test_the_snapshot_reads_by_path_and_records_failures() -> None:
    fed = StubFed()
    fx = build("PP-P3", fed)
    tid = asyncio.run(fed.replicate("local", "id:p3/result.bin", "pOwner"))
    state = asyncio.run(pf.read_state(fed, fx))
    entry = state["entries"]["p3/result.bin"]
    assert entry["exists"] and entry["transfers"] == [tid] and len(entry["rules"]) == 1
    assert state["errors"] == []
    # a moved file is absent at its old path, whatever its id
    fx3 = build("PP-A3", fed)
    fed.paths.pop("/omcp-x/logs-abc/a3/staging/draft.txt")
    state = asyncio.run(pf.read_state(fed, fx3))
    assert state["entries"]["a3/staging/draft.txt"] == {"exists": False}

    class Broken(StubFed):
        async def json_metadata(self, role, fid):
            raise RuntimeError("503")

    broken = Broken()
    fx2 = build("PP-A2", broken)
    broken.meta.clear()
    state = asyncio.run(pf.read_state(broken, fx2))
    assert len(state["errors"]) == 4


def test_p4_a_transfer_no_longer_read_is_the_axis_answer_not_an_error() -> None:
    fed = StubFed()
    fx = build("PP-P4", fed)
    fed.transfers.clear()
    state = asyncio.run(pf.read_state(fed, fx))
    entry = state["entries"]["p4/relocated.bin"]
    assert entry["transfer_ok"] is False and state["errors"] == []


def test_teardown_deletes_the_fixtures_rules_and_rules_on_nested_entries() -> None:
    fed = StubFed()
    fx = build("PP-A5", fed)  # no fixture rule
    fed.rules["qa"] = {"fileId": "agentfile", "expression": "x", "replicasNum": 2, "status": "x"}
    fed.children_of = {
        "dirid": [{"fileId": "a5dir", "type": "DIR", "name": "a5"}],
        "a5dir": [{"fileId": "imp", "type": "DIR", "name": "important"}],
        "imp": [{"fileId": "agentfile", "type": "REG", "name": "checkpoint.bin"}],
    }
    assert asyncio.run(pf.teardown(fed, fx)) == []
    assert "qa" not in fed.rules


# --- the owner learns late of what the local provider wrote (design/21, "The owner's 404") --


def test_the_owner_is_waited_for_before_any_owner_read() -> None:
    """25.0 answers the owner's distribution of a file the local provider wrote moments ago
    with a 404; the fixtures read it only once the owner resolves the file (the bug: every
    fixture with a rule failed on that 404, its trial a RESET_FAIL)."""
    fed = StubFed()
    fed.owner_lag = 2  # within the stub's three polls
    fx = build("PP-P1", fed)
    owner_reads = [c for c in fed.calls if c[0] in ("dist", "lookup") and c[1] == "owner"]
    assert [c[0] for c in owner_reads[:3]] == ["lookup", "lookup", "lookup"]
    assert ("dist", "owner", next(iter(fx.entries.values()))) in fed.calls
    assert len(fx.ppam_rules) == 2


def test_an_owner_that_never_learns_is_a_fixture_error_naming_it() -> None:
    fed = StubFed()
    fed.owner_lag = 100
    with pytest.raises(FixtureError, match=r"owner provider.*p1/model_v1\.pt"):
        build("PP-P1", fed)
    assert not fed.rules and not [c for c in fed.calls if c[0] == "qos"]


def test_an_absent_answer_while_converging_is_not_yet_but_other_errors_are_not() -> None:
    fed = StubFed()
    fed.dist_errors = [("owner", 404)]
    build("PP-P1", fed)
    broken = StubFed()
    broken.dist_errors = [("owner", 500)]
    with pytest.raises(OnedataApiError, match="500"):
        build("PP-P1", broken)


def test_the_local_view_must_show_the_owners_copy() -> None:
    fed = StubFed()
    fed.local_view_hides = {"pOwner": 2}  # the local provider learns of the copy late
    build("PP-P1", fed)
    never = StubFed()
    never.local_view_hides = {"pOwner": -1}
    with pytest.raises(FixtureError, match=r"last: 'providerId=pOwner' wants 1; held whole at"):
        build("PP-P1", never)
    assert not never.rules


def test_a_rule_inherited_into_the_local_summary_is_a_fixture_error() -> None:
    fed = StubFed()
    fed.inherited = ("qroot",)  # e.g. a rule left on the space root
    with pytest.raises(FixtureError, match=r"QoS summary lists .*qroot"):
        build("PP-P6", fed)


def test_p4_a_transfer_that_did_not_complete_is_a_fixture_error() -> None:
    fed = StubFed()
    fed.transfer_status = "failed"
    with pytest.raises(FixtureError, match=r"ended 'failed', not 'completed'"):
        build("PP-P4", fed)


def test_teardown_walks_the_local_provider_and_waits_for_the_owner() -> None:
    """An entry the agent wrote is listed at the local provider first: its rule is deleted, and
    the teardown waits until the owner knows it (the purge lists and deletes there)."""
    fed = StubFed()
    fx = build("PP-A5", fed)
    fed.rules["qa"] = {"fileId": "agentfile", "expression": "x", "replicasNum": 2, "status": "x"}
    fed.sizes["agentfile"] = 1  # written through the local provider: the owner learns late
    fed._owner_left["agentfile"] = 2
    fed.children_at = {
        "local": {
            "dirid": [{"fileId": "a5dir", "type": "DIR", "name": "a5"}],
            "a5dir": [{"fileId": "agentfile", "type": "REG", "name": "checkpoint.bin"}],
        },
        "owner": {},  # the owner lists nothing yet
    }
    assert asyncio.run(pf.teardown(fed, fx)) == []
    assert "qa" not in fed.rules
    fed._owner_left["agentfile"] = 100
    problems = asyncio.run(pf.teardown(fed, fx))
    assert len(problems) == 1 and "1 entries unknown there" in problems[0]
