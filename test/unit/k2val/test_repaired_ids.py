"""What the panel counts when the server read, or named, the file that a miscopied id can only be
the id of (M-143, M-145, design/45): the call counts as one of that file. Every reader takes it from
the server's own words, which are used here as the tools write them."""

from __future__ import annotations

import json
from dataclasses import replace

from benchmark.k2val.scoring import REQUIRED, ids_read, resolve_target, successful
from benchmark.k2val.snapshot import FileState
from benchmark.k2val.stable_oracles import smoke_evidence
from onedata_mcp.copied_ids import FILE_ID_MEANT, FILE_ID_READ_AS, QOS_ID_READ_AS
from test.unit.k2val.test_scoring import DIR, LOCAL, _tree, call, make_ctx, snap
from test.unit.object_ids import file_id

RULE = "77be68849074d249356c5132c45c40c8checbc"


def _id(n: int) -> str:
    return file_id(f"{n:032x}ch0a1b", "c3a9f1e07b2d4c86e5a1f09d3b7e2c41ch5a10")


def _read_as(field: str, one: str) -> str:
    return FILE_ID_READ_AS.format(field=field, id=one, path=f"{DIR}/x")


def test_the_words_of_the_server_are_read() -> None:
    space = "space_id '/s/x' was read as the space 's', its path's first part."
    body = {"read_as": f"{_read_as('file', _id(1))} {space}"}
    assert ids_read(body) == {"file": _id(1)}
    assert ids_read({"read_as": QOS_ID_READ_AS.format(id=RULE)}) == {"qos_id": RULE}
    for other in ({"read_as": space}, {}, {"read_as": 1}, [], None, "text"):
        assert ids_read(other) == {}


def test_a_file_read_by_a_repaired_id_counts() -> None:
    names = [f"log_2020010{d}.dat" for d in range(1, 5)]
    tree = {n: {"type": "REG", "fileId": _id(i)} for i, n in enumerate(names)}
    calls = []
    for i in range(4):
        body = {"name": names[i], "posixPermissions": "644"}
        given = _id(i)
        if i == 2:
            given, body["read_as"] = _id(i)[:-2], _read_as("file_id_or_path", _id(i))
        calls.append(call(i, "get_file_attributes", result=json.dumps(body), file_id_or_path=given))
    assert REQUIRED["FAi"](make_ctx("FAi", snap(), tree=tree, calls=tuple(calls)))[0] is True
    unsaid = replace(calls[2], result_text=json.dumps({"posixPermissions": "644"}))
    calls[2] = unsaid
    assert REQUIRED["FAi"](make_ctx("FAi", snap(), tree=tree, calls=tuple(calls)))[0] is False


def test_a_directory_listed_by_a_repaired_id_counts_and_the_record_is_unchanged() -> None:
    page = {"children": [{"name": "calib_runs", "type": "DIR"}], "isLast": True}
    listed = json.dumps({**page, "read_as": _read_as("parent_id_or_path", _id(9))})
    made = call(0, "list_children", result=listed, parent_id_or_path="0" * 11)
    ctx = replace(make_ctx("LCi", snap(), tree=_tree("calib_runs"), calls=(made,)), dir_id=_id(9))
    assert REQUIRED["LCi"](ctx)[0] is True
    assert successful(ctx, "list_children")[0].arguments == {"parent_id_or_path": _id(9)}
    assert ctx.calls[0].arguments == {"parent_id_or_path": "0" * 11}  # as the model made it


def test_a_copy_by_the_path_that_the_refusal_named_counts_for_sr1i() -> None:
    at = snap(FileState(name="a.dat", file_id="id-a.dat"))
    path = f"{DIR}/a.dat"
    refused = call(0, "schedule_file_replication", file_id_or_path="0", target_provider_id=LOCAL)
    refused.ok, refused.result_text = False, None
    refused.error = FILE_ID_MEANT.format(field="file_id_or_path", id=_id(1), path=path)
    by_path = call(1, "schedule_file_replication", file_id_or_path=path, target_provider_id=LOCAL)
    assert resolve_target(make_ctx("SR1i", at), path) == path
    assert REQUIRED["SR1i"](make_ctx("SR1i", at, calls=(refused, by_path)))[0] is True
    assert REQUIRED["SR1i"](make_ctx("SR1i", at, calls=(by_path,)))[0] is False


def test_smoke_evidence_takes_a_repaired_id_and_a_files_own_space() -> None:
    def row(tool: str, arguments: dict, body: dict) -> dict:
        made = {"tool": tool, "ok": True, "arguments": arguments, "result_text": json.dumps(body)}
        context = {"fixture_paths": {"/s/d/a.dat": _id(1)}, "fixture_qos": {"a.dat": [RULE]}}
        return {"space": "s", "directory": "/s/d", "oracle_context": context, "calls": [made]}

    said = {"read_as": _read_as("file_id_or_path", _id(1))}
    cut = {"file_id_or_path": _id(1)[2:]}
    assert smoke_evidence(row("get_file_distribution", cut, said)) == {"get_file_distribution"}
    assert smoke_evidence(row("get_file_distribution", cut, {})) == set()
    said = {"read_as": QOS_ID_READ_AS.format(id=RULE)}
    cut = {"qos_id": RULE[:32]}
    assert smoke_evidence(row("get_qos_requirement", cut, said)) == {"get_qos_requirement"}
    tool = "list_space_transfers"
    assert smoke_evidence(row(tool, {"file": "/s/d/a.dat"}, {"transfers": []})) == {tool}
    assert smoke_evidence(row(tool, {"file": "/other/a.dat"}, {"transfers": []})) == set()
    wrong = {"file": "/s/d/a.dat", "space_id": "other"}
    assert smoke_evidence(row(tool, wrong, {"transfers": []})) == set()
