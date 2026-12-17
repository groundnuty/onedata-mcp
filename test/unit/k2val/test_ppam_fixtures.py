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


class Dist:
    def __init__(self, full: set[str]) -> None:
        self.full = full

    def covers(self, pid: str) -> bool:
        return pid in self.full


class StubFed:
    """What `ppam_fixtures` calls of `FedApi`, scripted."""

    def __init__(self) -> None:
        self.ids = {"owner": "pOwner", "local": "pLocal"}
        self.calls: list[tuple] = []
        self.meta: dict[str, object] = {}
        self.rules: dict[str, dict] = {}  # qid -> {fileId, expression, replicasNum, status}
        self.full: dict[str, set[str]] = {}  # file id -> providers holding it whole
        self.paths: dict[str, str] = {}  # path -> file id
        self.transfers: dict[str, dict] = {}
        self.ended: list[str] = []
        self.spaces: list[tuple[str, int]] = [("omcp-x", 2), ("omcp-xy", 2)]
        self.children_of: dict[str, list[dict]] = {}
        self.status_of_new = "fulfilled"
        self.n = 0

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
        return Dist(self.full.get(fid, {"pLocal"}))

    async def evaluate_qos(self, role, space_id, expression):
        return [
            {"id": f"s-{pid}", "providerId": pid}
            for pid in self.ids.values()
            if f"providerId={pid}" in expression
        ]

    async def replicate(self, role, fid, target):
        self.n += 1
        tid = f"t{self.n}"
        self.transfers[tid] = {"fileId": fid}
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
        return self.paths.get(path)

    async def qos_ids(self, role, fid, *, missing_ok=True):
        return tuple(q for q, r in self.rules.items() if r["fileId"] == fid)

    async def qos_requirement(self, role, qid):
        return dict(self.rules[qid])

    async def qos_file_id(self, role, qid):
        return self.rules.get(qid, {}).get("fileId")

    async def delete_qos(self, role, qid):
        self.calls.append(("delete_qos", qid))
        self.rules.pop(qid, None)

    async def children(self, role, fid):
        return self.children_of.get(fid, [])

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
