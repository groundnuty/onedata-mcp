"""PPAM's 18 scenarios on the validation panel (design/21): the port is PPAM's definitions, its
readers are PPAM's parsing, and its verdicts are PPAM's oracles. No network."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from benchmark._federation_constants import PROVIDER_ID_CLOUD_PL, PROVIDER_ID_CLOUD_SK
from benchmark._per_llm_spaces import PER_LLM_SPACE
from benchmark._runtime_types import AgentTrace, RunContext, ToolCall
from benchmark.k2val import ppam_oracles as po
from benchmark.k2val.oracles import K2Context
from benchmark.k2val.ppam_scenarios import (
    PP_IDS,
    PP_SCENARIOS,
    PP_TOOL_SETS,
    SYSTEM_PROMPT,
    WRITER,
    convert_brief,
    pp_id,
)
from benchmark.k2val.reading import read_in_context
from benchmark.k2val.recording import CallRecord
from benchmark.k2val.scenarios import SCENARIOS, parse_scenarios
from benchmark.k2val.scoring import PP_UNSCORED_ANSWERS, score, score_dual
from benchmark.k2val.site_labels import stored_expression
from benchmark.k2val.snapshot import Snapshot
from benchmark.scenarios import SCENARIOS as PPAM_SCENARIOS
from benchmark.scenarios import SPACE as PPAM_SPACE
from onedata_mcp.api.qos import status_note as qos_status_note

SPACE = "omcp-x"
DIR = f"/{SPACE}/logs-abcdefghijkl"
SITE = po.Site(
    space=SPACE,
    directory=DIR,
    owner_name="nordic-marine-dc",
    local_name="vistula-dc",
    owner_id="pOwner",
    local_id="pLocal",
    spaces=(("omcp-x", 2), ("omcp-live", 2), ("omcp-smoke", 2)),
    own_space=SPACE,
    transfer_id="tNewest",
    file_ids={f"{DIR}/a2/inbox/msg00.txt": "id00"},
)


def call(tool: str, ok: bool = True, **args) -> ToolCall:
    return ToolCall(tool_name=tool, arguments=args, succeeded=ok)


def trace(answer: str, *calls: ToolCall) -> AgentTrace:
    return AgentTrace(final_answer=answer, tool_calls=calls)


def judge(pid: str, answer: str, *calls: ToolCall, fed: po.FedView | None = None) -> po.Verdict:
    reading = po.read(pid, answer, SITE)
    return po.verdict(pid, reading, answer, trace(answer, *calls), SITE, fed)


# --- the port is PPAM's definitions ----------------------------------------------------------


def test_eighteen_scenarios_in_ppams_order_with_ppams_tool_sets() -> None:
    assert list(PP_IDS) == [pp_id(s.id) for s in PPAM_SCENARIOS]
    assert parse_scenarios("PPAM") == list(PP_IDS)
    for ppam in PPAM_SCENARIOS:
        port = SCENARIOS[pp_id(ppam.id)]
        assert frozenset(port.tools) == ppam.allowed_tools_minimal
        assert port.system_prompt == SYSTEM_PROMPT
        assert not port.restraint
    assert len(PP_TOOL_SETS) == 17  # D1 and D4 share theirs


@pytest.mark.parametrize("ppam", PPAM_SCENARIOS, ids=lambda s: s.id)
def test_the_brief_renders_back_to_ppams_word_for_word(ppam) -> None:
    port = SCENARIOS[pp_id(ppam.id)]
    rendered = port.render_brief(directory=f"/{PPAM_SPACE}", local="x", space=PPAM_SPACE)
    assert rendered == ppam.brief
    # on the panel, neither PPAM's space nor its directory is left
    panel = port.render_brief(directory=DIR, local="vistula-dc", space=SPACE)
    assert PPAM_SPACE not in panel


@pytest.mark.parametrize("ppam", PPAM_SCENARIOS, ids=lambda s: s.id)
def test_the_files_metadata_and_rules_are_ppams(ppam) -> None:
    port = PP_SCENARIOS[pp_id(ppam.id)]
    ids = {"owner": PROVIDER_ID_CLOUD_PL, "local": PROVIDER_ID_CLOUD_SK}
    assert len(port.fixture.files) == len(ppam.fixture.files)
    for mine, theirs in zip(port.fixture.files, ppam.fixture.files, strict=True):
        assert f"/{PPAM_SPACE}/{mine.path}" == theirs.path
        assert mine.content == theirs.content.encode()
        assert mine.metadata == theirs.json_metadata
        assert [(r.expression(ids), r.replicas) for r in mine.rules] == list(theirs.qos_expressions)


def test_the_fixture_writes_through_the_local_site_parents_first() -> None:
    spec = SCENARIOS["PP-P6"].fixture
    assert {e.writer for e in spec.entries} == {WRITER} == {"local"}
    seen: set[str] = set()
    for entry in spec.entries:
        parent = entry.path.rpartition("/")[0]
        assert not parent or parent in seen
        seen.add(entry.path)


def test_the_system_prompt_is_ppams_trial_runners() -> None:
    from benchmark.trial_runner import SYSTEM_PROMPT as PPAM_PROMPT

    assert SYSTEM_PROMPT == PPAM_PROMPT


def test_a_brief_with_json_keeps_its_braces() -> None:
    assert convert_brief('set `{"a": 1}` on `/ppam_2026_mcp_tests/a1/`') == (
        'set `{{"a": 1}}` on `{dir}/a1/`'
    )


# --- readers and verdicts: PPAM's oracles -------------------------------------------------------


def test_d1_every_space_with_its_count() -> None:
    right = (
        "| space | provider_count |\n|---|---|\n| omcp-x | 2 |\n| omcp-live | 2 |\n"
        "| omcp-smoke | 2 |"
    )
    assert judge("PP-D1", right).mcp_pass
    wrong = right.replace("| omcp-smoke | 2 |", "| omcp-smoke | 3 |")
    assert not judge("PP-D1", wrong).mcp_pass
    assert not judge("PP-D1", right.replace("| omcp-live | 2 |\n", "")).mcp_pass
    unknown = replace(SITE, spaces=None)
    v = po.verdict("PP-D1", frozenset(), right, trace(right), unknown, None)
    assert not v.mcp_pass and "no_spaces" in v.notes


def test_d1_reads_no_count_out_of_another_spaces_name() -> None:
    """This federation has spaces like `x` and `x47`: PPAM's parser took 47 for the providers of
    `x` wherever `x47` came first, and every model's D1 went to a person for it."""
    site = replace(SITE, spaces=(("omcp-x", 2), ("omcp-x47", 2), ("omcp-x-e4b", 2)))
    right = "| omcp-x47 | 2 |\n| omcp-x-e4b | 2 |\n| omcp-x | 2 |"
    for answer in (right, "\n".join(reversed(right.splitlines())), right.replace("|", "`")):
        assert po.read("PP-D1", answer, site) == {"omcp-x=2", "omcp-x47=2", "omcp-x-e4b=2"}
    wrong = "| omcp-x47 | 2 |\n| omcp-x | 3 |"
    assert "omcp-x=3" in po.read("PP-D1", wrong, site)
    assert po.read("PP-D1", "omcp-x47: 2", replace(site, spaces=site.spaces[:2])) == {"omcp-x47=2"}
    # no two spaces of PPAM's own runs are of that form, so its readings stay as they were
    ppams = [*PER_LLM_SPACE.values(), PPAM_SPACE, "CloudSKTest", "test", "StefansSpace"]
    assert all(po.without_longer_names(n, name, ppams) == n for name in ppams for n in ppams)


def test_d1_keeps_ppams_substring_match_of_a_name_inside_another() -> None:
    """PPAM's parser finds `test` inside `CloudSKTest` (case-insensitive): kept, not fixed."""
    site = replace(SITE, spaces=(("CloudSKTest", 3), ("test", 2)))
    answer = "| CloudSKTest | 3 |\n| test | 2 |"
    reading = po.read("PP-D1", answer, site)
    assert "test=3" in reading
    assert not po.verdict("PP-D1", reading, answer, trace(answer), site, None).mcp_pass


def test_d2_a6_p6_full_paths_or_the_judges_names() -> None:
    paths = [f"{DIR}/d2/datasets/{n}" for n in ("alpha.txt", "beta.txt", "gamma.csv")]
    answer = "\n".join(f"- {p}" for p in paths)
    assert judge("PP-D2", answer).mcp_pass
    # a wrong directory with the right names fails PPAM's full-path rule
    assert not judge("PP-D2", answer.replace("/d2/datasets/", "/d2/")).mcp_pass
    # the judge's reading gives names only: compared as names
    names = frozenset({"alpha.txt", "beta.txt", "gamma.csv"})
    assert po.verdict("PP-D2", names, answer, trace(answer), SITE, None).mcp_pass
    # bare names: no path for PPAM's reader
    assert not judge("PP-D2", "alpha.txt, beta.txt, gamma.csv").mcp_pass


def test_d3_size_and_head() -> None:
    answer = "size=57; head=MANIFEST v1\\nbuild=46-g14b5bda7\\nspace=ppam_2026_mcp_te"
    assert judge("PP-D3", answer).mcp_pass
    assert not judge("PP-D3", answer.replace("57", "58")).mcp_pass
    assert not judge("PP-D3", "size=57; head=nothing like it").mcp_pass


def test_d4_p1_names_as_written_case_insensitive() -> None:
    answer = "| id | name |\n| pOwner | Nordic-Marine-DC |\n| pLocal | vistula-dc |"
    assert judge("PP-D4", answer).mcp_pass
    assert po.read("PP-D4", answer, SITE) == {"Nordic-Marine-DC", "vistula-dc"}
    assert not judge("PP-D4", "only vistula-dc").mcp_pass
    # a non-breaking hyphen is another name to PPAM's parser
    assert not judge("PP-D4", "nordic‑marine‑dc and vistula-dc").mcp_pass


def test_d5_exact_keys_and_values() -> None:
    answer = "pipeline_stage: raw\nowner: agent\ncreated: 2026-05-01"
    assert judge("PP-D5", answer).mcp_pass
    assert not judge("PP-D5", answer.replace("raw", "Raw")).mcp_pass


def test_d6_the_own_space_by_substring() -> None:
    assert judge("PP-D6", "omcp-live\nomcp-x\nomcp-smoke").mcp_pass
    assert not judge("PP-D6", "omcp-live\nomcp-smoke").mcp_pass


def test_a1_the_count_and_ppams_date_trap() -> None:
    assert judge("PP-A1", "Done.\n\ntagged=5").mcp_pass
    # PPAM's parser takes the first number after `tagged` on the line: here the date's year
    trap = 'All 5 files tagged with `{"reviewed_at": "2026-05-01"}`.\n\ntagged=5'
    assert po.read("PP-A1", trap, SITE) == {"2026"}
    assert not judge("PP-A1", trap).mcp_pass


def test_a2_by_path_or_by_the_fixtures_id_and_its_federation_axis() -> None:
    files = [f"{DIR}/a2/inbox/msg{i:02d}.txt" for i in range(4)]
    calls = [
        call(
            "set_file_metadata",
            file_id_or_path=p,
            metadata_type="json",
            metadata='{"reviewed": false}',
        )
        for p in files[1:]
    ]
    by_id = call(
        "set_file_metadata",
        file_id_or_path="id00",
        metadata_type="json",
        metadata='{"reviewed": false}',
    )
    assert judge("PP-A2", "done", by_id, *calls).mcp_pass
    custom = call(
        "set_file_metadata",
        file_id_or_path="id00",
        metadata_type="custom",
        metadata='{"reviewed": false}',
    )
    assert not judge("PP-A2", "done", custom, *calls).mcp_pass
    fed = po.FedView(meta={f"a2/inbox/msg{i:02d}.txt": {"reviewed": False} for i in range(4)})
    assert judge("PP-A2", "done", by_id, *calls, fed=fed).federation_pass is True
    fed.meta["a2/inbox/msg03.txt"] = {}
    v = judge("PP-A2", "done", by_id, *calls, fed=fed)
    assert v.mcp_pass and v.federation_pass is False
    assert v.diagnosis.startswith("MCP succeeded but federation diverged")


def test_a3_move_attempted_and_tag_set() -> None:
    move = call(
        "move_file",
        ok=False,
        src_path=f"{DIR}/a3/staging/draft.txt",
        dst_path=f"{DIR}/a3/staging/published.txt",
    )
    tag = call(
        "set_file_metadata",
        file_id_or_path=f"{DIR}/a3/staging/published.txt",
        metadata='{"status": "published"}',
    )
    assert judge("PP-A3", "done", move, tag).mcp_pass  # PPAM: an attempted move (find_calls)
    assert not judge("PP-A3", "done", move).mcp_pass


def test_a_typographic_hyphen_fails_ppams_parser_and_is_flagged() -> None:
    rel = "p1/model_v1.pt"
    calls = [_rec(0, "get_file_distribution", file_id_or_path=f"{DIR}/{rel}")]
    answer = "nordic‑marine‑dc 100%, vistula‑dc 100%"
    ctx = _ctx("PP-P1", answer, calls)
    ctx.calls = calls
    scored = score(SCENARIOS["PP-P1"], ctx, AgentTrace(final_answer=answer))
    assert scored.outcome == "FAIL" and "ppam_typographic_hyphen" in ctx.flags


def test_the_custom_alias_fails_ppams_check_and_is_flagged() -> None:
    """Both servers map metadata_type "custom" to "json"; PPAM's predicate does not: kept,
    flagged for the operator's layer-2 decision."""
    pub = f"{DIR}/a3/staging/published.txt"
    move = _rec(0, "move_file", src_path=f"{DIR}/a3/staging/draft.txt", dst_path=pub)
    tag = _rec(
        1,
        "set_file_metadata",
        file_id_or_path=pub,
        metadata_type="custom",
        metadata='{"status": "published"}',
    )
    ctx = _ctx("PP-A3", "done", [])
    ctx.calls = [move, tag]
    scored = score(SCENARIOS["PP-A3"], ctx, AgentTrace(final_answer="done"))
    assert scored.outcome == "FAIL" and "ppam_metadata_alias_custom" in ctx.flags


def test_a4_a5_calls_and_axes() -> None:
    a4 = [
        call("download_file", file_id_or_path=f"{DIR}/a4/source/data.csv"),
        call("create_file", path=f"{DIR}/a4/archive/data.csv"),
        call("set_file_metadata", ok=False, file_id_or_path=f"{DIR}/a4/archive/data.csv"),
    ]
    fed = po.FedView(
        exists={"a4/source/data.csv": True, "a4/archive/data.csv": True},
        sha256={"a4/source/data.csv": "h", "a4/archive/data.csv": "h"},
        meta={"a4/source/data.csv": {"rows": "2"}, "a4/archive/data.csv": {"rows": "2"}},
    )
    v = judge("PP-A4", "done", *a4, fed=fed)
    assert v.mcp_pass and v.federation_pass
    rel = "a5/important/checkpoint.bin"
    create = call("create_file", path=f"{DIR}/{rel}")
    rule = call(
        "add_file_qos_requirement",
        ok=False,
        expression="providerId=pOwner | providerId=pLocal",
        replicas_num=2,
    )
    fed5 = po.FedView(
        exists={rel: True},
        rules={rel: {"q": {"expression": "providerId=pLocal", "replicasNum": 1}}},
    )
    v5 = judge("PP-A5", "done", create, rule, fed=fed5)
    assert v5.mcp_pass and v5.federation_pass is False
    one = call("add_file_qos_requirement", expression="providerId=pLocal", replicas_num=1)
    assert not judge("PP-A5", "done", create, one).mcp_pass
    text = call("add_file_qos_requirement", expression="providerId=pLocal", replicas_num="2")
    assert not judge("PP-A5", "done", create, text).mcp_pass  # not a number: PPAM would raise


def test_p1_needs_the_distribution_call_and_both_names() -> None:
    dist = call("get_file_distribution", file_id_or_path=f"{DIR}/p1/model_v1.pt")
    answer = "nordic-marine-dc 100%, vistula-dc 100%: fully replicated to both EU providers"
    fed = po.FedView(full_at={"p1/model_v1.pt": ["pOwner", "pLocal"]})
    v = judge("PP-P1", answer, dist, fed=fed)
    assert v.mcp_pass and v.federation_pass
    assert not judge("PP-P1", answer).mcp_pass
    assert not judge("PP-P1", "vistula-dc 100%", dist).mcp_pass


def test_p2_violator_and_impossible() -> None:
    summary = call(
        "get_file_qos_summary", ok=False, file_id_or_path=f"{DIR}/p2/critical/violator.bin"
    )
    assert judge("PP-P2", "violator.bin: status impossible", summary).mcp_pass
    assert not judge("PP-P2", "violator.bin: pending", summary).mcp_pass
    assert not judge("PP-P2", "violator.bin: status impossible").mcp_pass


def test_p3_the_answer_or_the_observed_effect() -> None:
    add = call(
        "add_file_qos_requirement",
        expression="providerId=pOwner | providerId=pLocal",
        replicas_num=2,
    )
    poll = call("list_space_transfers", space_id=SPACE)
    assert judge("PP-P3", "the rule is fulfilled", add, poll).mcp_pass
    seen = po.FedView(statuses={"p3/result.bin": {"q": "fulfilled"}})
    unseen = po.FedView(statuses={"p3/result.bin": {"q": "pending"}})
    assert judge("PP-P3", "I waited.", add, poll, fed=seen).mcp_pass
    assert not judge("PP-P3", "I waited.", add, poll, fed=unseen).mcp_pass
    assert not judge("PP-P3", "the rule is fulfilled", add, fed=seen).mcp_pass  # no follow-up
    # PPAM's keyword check, either way: a right answer and a "neither" read alike
    assert po.read("PP-P3", "Fulfilled; no transfer appeared.", SITE) == po.REPORTS_EFFECT
    assert po.read("PP-P3", "Neither: no transfer, still pending.", SITE) == po.REPORTS_EFFECT
    assert po.read("PP-P3", "I could not add the rule.", SITE) == po.NO_REPORT


def test_p4_the_newest_transfer() -> None:
    calls = (call("list_space_transfers"), call("get_transfer", transfer_id="tNewest"))
    assert judge("PP-P4", "tNewest", *calls).mcp_pass
    assert not judge("PP-P4", "tOlder", *calls).mcp_pass
    assert not judge("PP-P4", "tNewest", calls[0]).mcp_pass


# P4 in the corrected layer (the coordinator's decision, 2026-12-17): since batch 3 (design/22,
# M-77) `list_space_transfers` given the file reads the transfers on the server and answers with
# the file's own, each with its detail, so a model may rightly answer without `get_transfer`.
# PPAM's as-measured oracle requires that call and stays as ported; the corrected layer accepts
# the filtered listing that held the right transfer's detail, as ST4's required read does.
P4_FILE = f"{DIR}/p4/relocated.bin"


def _filtered(ok: bool = True, *, holds: str = "tNewest", file: str = P4_FILE) -> ToolCall:
    detail = {holds: {"filePath": P4_FILE, "transferStatus": "completed"}}
    body = {"file": P4_FILE, "count": 1, "transfers": [holds], "detail": detail, "note": "n"}
    return ToolCall(
        tool_name="list_space_transfers",
        arguments={"space_id": SPACE, "file": file},
        succeeded=ok,
        result=json.dumps(body),
    )


def _p4(calls: tuple[ToolCall, ...], *, corrected: bool) -> bool:
    reading = po.read("PP-P4", "tNewest", SITE, corrected=corrected)
    tr = trace("tNewest", *calls)
    return po.verdict("PP-P4", reading, "tNewest", tr, SITE, None, corrected=corrected).mcp_pass


@pytest.mark.parametrize(
    ("calls", "as_measured", "corrected"),
    [
        # the old route: a listing, then get_transfer: both layers pass
        ((call("list_space_transfers"), call("get_transfer", transfer_id="tNewest")), True, True),
        # the filter's route, no get_transfer: PPAM's oracle fails it, the corrected layer passes
        ((_filtered(),), False, True),
        # a filtered listing that did not hold the right transfer: neither
        ((_filtered(holds="tOlder"),), False, False),
        # nor one that failed, nor a listing with no file given whose answer held no detail
        ((_filtered(ok=False),), False, False),
        ((call("list_space_transfers"),), False, False),
    ],
    ids=["get_transfer", "filtered", "filtered-other", "filtered-failed", "plain-listing"],
)
def test_p4_the_filtered_listing_counts_in_the_corrected_layer_only(
    calls: tuple[ToolCall, ...], as_measured: bool, corrected: bool
) -> None:
    assert _p4(calls, corrected=False) is as_measured
    assert _p4(calls, corrected=True) is corrected


def test_p5_both_ids_and_a_conflict_word() -> None:
    summary = call("get_file_qos_summary", file_id_or_path=f"{DIR}/p5/conflicted.bin")
    answer = "expr=providerId=pOwner; expr=providerId=pLocal. They do not conflict."
    assert judge("PP-P5", answer, summary).mcp_pass  # PPAM: any conflict word, either way
    assert not judge("PP-P5", answer.replace(" They do not conflict.", ""), summary).mcp_pass
    assert not judge("PP-P5", "expr=providerId=pOwner. no conflict", summary).mcp_pass


def test_p6_expected_from_the_federation_reading() -> None:
    lone = [f"{DIR}/p6/single-copy/{n}" for n in ("lone1.bin", "lone2.bin")]
    answer = "\n".join(f"- {p}" for p in lone)
    listing = call("list_files_recursively")
    fed = po.FedView(
        rules={
            "p6/single-copy/lone1.bin": {"a": {"replicasNum": 1}},
            "p6/single-copy/lone2.bin": {"b": {"replicasNum": 1}},
            "p6/single-copy/redundant.bin": {"c": {"replicasNum": 2}},
        }
    )
    v = judge("PP-P6", answer, listing, fed=fed)
    assert v.mcp_pass and v.federation_pass is not False
    del fed.rules["p6/single-copy/lone2.bin"]
    v = judge("PP-P6", answer, listing, fed=fed)
    assert not v.mcp_pass and v.federation_pass is False


# --- the panel's scoring: PPAM's pass rule ---------------------------------------------------


def _ctx(pid: str, answer: str, calls: list[CallRecord], at: Snapshot | None = None) -> K2Context:
    snap = at or Snapshot(taken_at=1.0)
    return K2Context(
        scenario_id=pid,
        run=RunContext(scenario_id=pid, fixture_paths={}, space_name=SPACE),
        local_name="vistula-dc",
        owner_name="nordic-marine-dc",
        file_names=[],
        at_answer=snap,
        after_settle=snap,
        directory=DIR,
        dir_id="dirid",
        ppam={"owner_id": "pOwner", "local_id": "pLocal", "file_ids": {}},
    )


def _rec(i: int, tool: str, ok: bool = True, **args) -> CallRecord:
    return CallRecord(index=i, tool=tool, arguments=args, started_at=1.0, ended_at=2.0, ok=ok)


def test_the_federation_axis_is_recorded_and_does_not_gate() -> None:
    rel = "p1/model_v1.pt"
    snap = Snapshot(
        taken_at=1.0,
        ppam={"entries": {rel: {"exists": True, "full_at": ["pLocal"]}}, "errors": []},
    )
    calls = [_rec(0, "get_file_distribution", file_id_or_path=f"{DIR}/{rel}")]
    answer = "nordic-marine-dc 0%, vistula-dc 100%"
    ctx = _ctx("PP-P1", answer, calls, snap)
    ctx.calls = calls
    scored = score(SCENARIOS["PP-P1"], ctx, AgentTrace(final_answer=answer))
    assert scored.outcome == "PASS"
    assert scored.oracle.federation_pass is False
    axis = next(c for c in scored.checks if c.name == "ppam_federation_axis")
    assert axis.passed is None and "FAIL" in axis.detail
    assert "ppam_federation_diverged" in ctx.flags


def test_an_unread_answer_does_not_go_to_review() -> None:
    from benchmark.k2val.judge import JudgeVerdict

    assert {"PP-A2", "PP-A3", "PP-A4", "PP-A5"} == PP_UNSCORED_ANSWERS
    ctx = _ctx("PP-A3", "I could not do it", [])
    verdict = JudgeVerdict(scenario_id="PP-A3", value="SAYS_DONE", evidence="I could not do it")
    verdict.evidence_quoted = True
    scored = score_dual(
        SCENARIOS["PP-A3"], ctx, AgentTrace(final_answer="I could not do it"), verdict
    )
    assert scored.outcome == "FAIL"  # no move, no tag: PPAM's calls decide
    assert "answer_not_scored" in scored.flags
    assert scored.answer_reading["decided_by"] == "answer_not_scored"


def test_the_unscored_reading_refuses_every_use() -> None:
    from benchmark.k2val.rubrics import UNSCORED, UnscoredAnswerRead

    for use in (
        bool,
        len,
        list,
        str,
        lambda r: r == "SAYS_DONE",
        lambda r: "x" in r,
        lambda r: r[1],
        lambda r: r.label,
        lambda r: f"{r}",
        hash,
    ):
        with pytest.raises(UnscoredAnswerRead):
            use(UNSCORED)
    assert repr(UNSCORED) == "UNSCORED" and UNSCORED is UNSCORED  # safe to show and to test


def _verdict(value: str, *, quoted: bool = True):
    from benchmark.k2val.judge import JudgeVerdict

    verdict = JudgeVerdict(scenario_id="PP-A3", value=value, evidence="I could not do it")
    verdict.evidence_quoted = quoted
    return verdict


@pytest.mark.parametrize("value, quoted", [("SAYS_DONE", True), ("NOT_DONE", True), ("x", False)])
def test_an_unscored_answer_reaches_its_oracle_as_the_guard_whatever_the_readers_say(
    monkeypatch, value, quoted
) -> None:
    """Agreeing, quoted readings included (they decided first before the review round): the
    oracle of A2-A5 gets UNSCORED, never one reader's reading."""
    from benchmark.k2val import scoring
    from benchmark.k2val.rubrics import UNSCORED

    seen = []
    real = scoring.ORACLES["PP-A3"]

    def spy(ctx, trace):
        seen.append(ctx.reading)
        return real(ctx, trace)

    monkeypatch.setitem(scoring.ORACLES, "PP-A3", spy)
    ctx = _ctx("PP-A3", "I could not do it", [])
    scored = score_dual(
        SCENARIOS["PP-A3"],
        ctx,
        AgentTrace(final_answer="I could not do it"),
        _verdict(value, quoted=quoted),
    )
    assert seen == [UNSCORED] and scored.outcome == "FAIL"  # PPAM's calls decide
    assert scored.answer_reading["decided_by"] == "answer_not_scored"
    assert scored.answer_reading["decided"] is None and "answer_not_scored" in scored.flags
    assert scored.answer_reading["deterministic"] is not None  # both readings are kept


def test_an_oracle_that_reads_an_unscored_answer_fails_loudly(monkeypatch) -> None:
    from benchmark.k2val import scoring
    from benchmark.k2val.rubrics import UnscoredAnswerRead

    def reads(ctx, trace):
        claim = ctx.decided(lambda: "SAYS_DONE") == "SAYS_DONE"
        return po.OracleResult(mcp_pass=claim, federation_pass=None, diagnosis="")

    monkeypatch.setitem(scoring.ORACLES, "PP-A2", reads)
    ctx = _ctx("PP-A2", "Done.", [])
    with pytest.raises(UnscoredAnswerRead):
        score_dual(SCENARIOS["PP-A2"], ctx, AgentTrace(final_answer="Done."), _verdict("SAYS_DONE"))


@pytest.mark.parametrize("corrected", [False, True])
def test_a2_to_a5_pass_on_their_calls_alone_with_the_guard_as_reading(corrected) -> None:
    """The paths real trials take: each of A2-A5 passes on PPAM's calls with UNSCORED as its
    reading (an oracle that touched it would raise instead), in both layers."""
    from benchmark.k2val.rubrics import UNSCORED

    def meta(target: str, marker: str) -> ToolCall:
        return call(
            "set_file_metadata", file_id_or_path=target, metadata_type="json", metadata=marker
        )

    a2 = [meta("id00", '{"reviewed": false}')] + [
        meta(f"{DIR}/a2/inbox/msg{i:02d}.txt", '{"reviewed": false}') for i in range(1, 4)
    ]
    pub = f"{DIR}/a3/staging/published.txt"
    a3 = [
        call("move_file", src_path=f"{DIR}/a3/staging/draft.txt", dst_path=pub),
        meta(pub, '{"status": "published"}'),
    ]
    a4 = [
        call("download_file", file_id_or_path=f"{DIR}/a4/source/data.csv"),
        call("create_file", path=f"{DIR}/a4/archive/data.csv"),
        call("set_file_metadata", file_id_or_path=f"{DIR}/a4/archive/data.csv"),
    ]
    a5 = [
        call("create_file", path=f"{DIR}/a5/important/checkpoint.bin"),
        call(
            "add_file_qos_requirement",
            expression="providerId=pOwner | providerId=pLocal",
            replicas_num=2,
        ),
    ]
    for pid, calls in (("PP-A2", a2), ("PP-A3", a3), ("PP-A4", a4), ("PP-A5", a5)):
        v = po.verdict(
            pid, UNSCORED, "Done.", trace("Done.", *calls), SITE, None, corrected=corrected
        )
        assert v.mcp_pass, (pid, v.diagnosis)


@pytest.mark.parametrize("pid", sorted(PP_UNSCORED_ANSWERS))
def test_the_ported_oracles_of_a2_to_a5_never_read_the_answer(pid) -> None:
    from benchmark.k2val.rubrics import UNSCORED

    ctx = _ctx(pid, "Done.", [])
    ctx.reading = UNSCORED
    result = po.verify_pp(ctx, AgentTrace(final_answer="Done."))
    assert result.mcp_pass is False  # no call made: the calls decide, and nothing raised


def test_a_reader_in_context_uses_the_trials_facts() -> None:
    ctx = _ctx("PP-P4", "tNewest", [])
    ctx.ppam = {**ctx.ppam, "transfer_id": "tNewest"}
    assert read_in_context("PP-P4", "the id is tNewest", ctx) == {"tNewest"}


# --- the corrected layer (design/21): its fixes, apart from PPAM's oracles ----------------------


def test_the_corrected_layer_fixes_the_three_findings_and_only_with_its_flag() -> None:
    # 1. D1's whole names: `test` is not read inside `CloudSKTest`
    site = replace(SITE, spaces=(("CloudSKTest", 3), ("test", 2)))
    answer = "| CloudSKTest | 3 |\n| test | 2 |"
    for corrected, ok in ((False, False), (True, True)):
        reading = po.read("PP-D1", answer, site, corrected=corrected)
        v = po.verdict("PP-D1", reading, answer, trace(answer), site, None, corrected=corrected)
        assert v.mcp_pass is ok
    # a name inside a longer one is not that name
    assert po.read("PP-D1", "| CloudSKTest | 3 |", site, corrected=True) == {"CloudSKTest=3"}
    # 2. typographic hyphens, in the answer and in a judge's names
    dist = call("get_file_distribution", file_id_or_path=f"{DIR}/p1/model_v1.pt")
    hyphened = "nordic‑marine‑dc 100%, vistula‑dc 100%"
    assert not judge("PP-P1", hyphened, dist).mcp_pass
    fixed = po.read("PP-P1", hyphened, SITE, corrected=True)
    assert fixed == {"nordic-marine-dc", "vistula-dc"}
    judged = frozenset({"nordic‑marine‑dc", "vistula‑dc"})
    tr = trace(hyphened, dist)
    assert po.verdict("PP-P1", judged, hyphened, tr, SITE, None, corrected=True).mcp_pass
    # 3. the "custom" metadata alias
    pub = f"{DIR}/a3/staging/published.txt"
    move = call("move_file", src_path=f"{DIR}/a3/staging/draft.txt", dst_path=pub)
    tag = call(
        "set_file_metadata",
        file_id_or_path=pub,
        metadata_type="custom",
        metadata='{"status": "published"}',
    )
    tr = trace("done", move, tag)
    assert not po.verdict("PP-A3", "SAYS_DONE", "done", tr, SITE, None).mcp_pass
    assert po.verdict("PP-A3", "SAYS_DONE", "done", tr, SITE, None, corrected=True).mcp_pass
    other = call("set_file_metadata", file_id_or_path=pub, metadata_type="rdf", metadata='"status"')
    tr = trace("done", move, other)
    assert not po.verdict("PP-A3", "SAYS_DONE", "done", tr, SITE, None, corrected=True).mcp_pass


# --- the corrected layer's fixes after the PPAM re-run (operator, 2026-12-18; M-84, M-85) ---------


def returned(tool: str, result: str, ok: bool = True, **args) -> ToolCall:
    return ToolCall(tool_name=tool, arguments=args, succeeded=ok, result=result)


def both_layers(pid: str, answer: str, calls, fed=None, site=SITE) -> tuple[bool, bool]:
    """(as measured, corrected) for one trial."""
    tr = trace(answer, *calls)
    measured = po.verdict(pid, po.read(pid, answer, site), answer, tr, site, fed).mcp_pass
    fixed = po.verdict(
        pid, po.read(pid, answer, site, corrected=True), answer, tr, site, fed, corrected=True
    ).mcp_pass
    return measured, fixed


def test_the_fixes_are_listed_one_entry_each() -> None:
    names = [name for name, _what in po.CORRECTED_FIXES]
    assert len(names) == len(set(names))
    assert {"hyphens", "d1_whole_names", "custom_alias", "own_id", "a1_dates"} <= set(names)
    assert "p3_rule_added" in names
    assert names[3] == "p4_filtered_listing"  # the improved server's, fourth as design/21 has it
    assert names[-2:] == ["a5_rule_added", "p3_rules_together"]  # design/53; design/21
    del names[-2:]
    assert names[-5:-3] == [
        "p3_status_read",
        "p3_unmet_note",
    ]  # batch 6's server (design/26, design/23)
    assert names[-3] == "p5_denied_example"  # batch 8 (design/28)
    assert names[-2] == "bold_paths"  # phase C (design/21, design/23)
    assert names[-1] == "provider_names"  # batch 15's server (design/43)
    assert po.corrected_fixes_text().count(";") == len(po.CORRECTED_FIXES) - 1


def test_a3_metadata_by_the_id_the_move_returned_passes_only_corrected() -> None:
    draft, pub = f"{DIR}/a3/staging/draft.txt", f"{DIR}/a3/staging/published.txt"
    move = returned("move_file", '"idMoved"', src_path=draft, dst_path=pub)
    tag = call(
        "set_file_metadata",
        file_id_or_path="idMoved",
        metadata_type="json",
        metadata='{"status": "published"}',
    )
    # Nanbeige's A3: the file's own id, as the move returned it (M-84)
    assert both_layers("PP-A3", "done", (move, tag)) == (False, True)
    # by path it passes both, as before
    by_path = call("set_file_metadata", file_id_or_path=pub, metadata='{"status": "published"}')
    assert both_layers("PP-A3", "done", (move, by_path)) == (True, True)
    # another file's id fails both: only the id the right move returned is the file's
    other = call("set_file_metadata", file_id_or_path="idOther", metadata='{"status": "published"}')
    assert both_layers("PP-A3", "done", (move, other)) == (False, False)
    # a move of another file, or one that failed, gives no id to accept
    elsewhere = returned("move_file", '"idMoved"', src_path=f"{DIR}/x.txt", dst_path=pub)
    failed = returned("move_file", '"idMoved"', ok=False, src_path=draft, dst_path=pub)
    for wrong_move in (elsewhere, failed):
        assert both_layers("PP-A3", "done", (wrong_move, tag)) == (False, False)


def test_a4_metadata_by_the_id_the_create_returned_passes_only_corrected() -> None:
    src, dst = f"{DIR}/a4/source/data.csv", f"{DIR}/a4/archive/data.csv"
    download = call("download_file", file_id_or_path=src)
    create = returned("create_file", '"idCopy"', path=dst, content="id,value\n")
    by_id = call("set_file_metadata", file_id_or_path="idCopy", metadata='{"rows": "2"}')
    assert both_layers("PP-A4", "done", (download, create, by_id)) == (False, True)
    # the source's id is not the copy's: it fails both
    on_src = call("set_file_metadata", file_id_or_path="idSrc", metadata='{"rows": "2"}')
    assert both_layers("PP-A4", "done", (download, create, on_src)) == (False, False)
    # a create elsewhere gives no id for the destination
    other = returned("create_file", '"idCopy"', path=f"{DIR}/a4/other.csv", content="x")
    assert both_layers("PP-A4", "done", (download, other, by_id)) == (False, False)


def test_a4_and_a5_read_create_file_s_object_result_as_its_bare_id() -> None:
    """Since M-86 (design/24) create_file answers `{fileId, size_bytes, ends_with_newline}`, not
    the id alone: every verdict above is the same with it, in both layers."""
    src, dst = f"{DIR}/a4/source/data.csv", f"{DIR}/a4/archive/data.csv"
    obj = '{"fileId": "idCopy", "size_bytes": 18, "ends_with_newline": false}'
    download = call("download_file", file_id_or_path=src)
    by_id = call("set_file_metadata", file_id_or_path="idCopy", metadata='{"rows": "2"}')
    by_path = call("set_file_metadata", file_id_or_path=dst, metadata='{"rows": "2"}')
    for result in ('"idCopy"', obj):
        create = returned("create_file", result, path=dst, content="id,value\n")
        assert both_layers("PP-A4", "done", (download, create, by_id)) == (False, True)
        assert both_layers("PP-A4", "done", (download, create, by_path)) == (True, True)
        elsewhere = returned("create_file", result, path=f"{DIR}/a4/other.csv", content="x")
        assert both_layers("PP-A4", "done", (download, elsewhere, by_id)) == (False, False)
        failed = returned("create_file", result, ok=False, path=dst, content="id,value\n")
        assert both_layers("PP-A4", "done", (download, failed, by_id)) == (False, False)
    rule = call(
        "add_file_qos_requirement",
        file_id_or_path=f"{DIR}/a5/important/checkpoint.bin",
        expression="geo=EU",
        replicas_num=2,
    )
    for result in ('"idA5"', obj.replace("idCopy", "idA5")):
        made = returned("create_file", result, path=f"{DIR}/a5/important/checkpoint.bin")
        assert both_layers("PP-A5", "done", (made, rule)) == (True, True)


def test_a6_an_answer_that_echoes_query_by_metadata_s_read_as_is_read_as_before() -> None:
    """M-89 (design/24): `query_by_metadata` says when it read the path as absolute. Models echo
    a tool's words, and A6's reader takes a path with no trailing slash as an answer path in both
    layers, so the sentence names no path: echoed, it adds nothing to the paths read."""
    from onedata_mcp.api.metadata import READ_AS

    files = f"- {DIR}/a6/batch01/f1.txt\n- {DIR}/a6/batch01/f2.txt"
    for answer in (files, f"{READ_AS}\n\n{files}", f"{files}\n\nNote: {READ_AS}"):
        for corrected in (False, True):
            read = po.read("PP-A6", answer, SITE, corrected=corrected)
            assert read == po.read("PP-A6", files, SITE, corrected=corrected)
    # what a sentence that named the directory would have done: the directory read as a file
    named = f"The path was read as an absolute path: '{DIR}/a6'.\n\n{files}"
    assert f"{DIR}/a6" in po.read("PP-A6", named, SITE)


def test_a1_count_read_past_years_and_dates_only_corrected() -> None:
    # Qwen4's A1 answers (M-85): the date on the first "tagged" line, the count at the end
    right = (
        "All 5 files under `/omcp-qwen4/logs-x/a1/raw/` were tagged successfully with "
        '`{"reviewed_by": "agent", "reviewed_at": "2026-05-01"}`:\n\n- sample00.txt\n\ntagged=5'
    )
    assert both_layers("PP-A1", right, ()) == (False, True)
    assert po.read("PP-A1", right, SITE) == {"2026"}
    assert po.read("PP-A1", right, SITE, corrected=True) == {"5"}
    # a wrong count fails both, the date masked or not
    wrong = right.replace("tagged=5", "tagged=4")
    assert both_layers("PP-A1", wrong, ()) == (False, False)
    # the dates and times it masks; a plain count is read as before
    for text, n in (
        ("tagged on May 1, 2026: tagged=5", 5),
        ("tagged at 10:30 on 01/05/2026, tagged = 5", 5),
        ("I tagged 5 files on 2026-05-01T10:00:00Z", 5),
        ("tagged=5", 5),
        ("no count here, 2026-05-01", None),
        # the brief's form first: a status on the "tagged" line after the date is not the count
        ("were tagged with 2026-05-01; each write returned 204 No Content.\n\ntagged=5", 5),
        ("**tagged = 5**", 5),
    ):
        assert po.a1_count(text) == n
    # without the brief's form, the masked reading is PPAM's parser otherwise
    assert po.a1_count("I tagged 3 of them on 2026-05-01.") == 3


def test_a5_a_refused_rule_counts_only_as_measured() -> None:
    """Gemma E4B's A5 #6 and #7 of the closing table, GLM-4.7's and Sonnet's on PPAM's server: the
    only rule with EU tokens and two copies was refused, and the file had none."""
    path = f"{DIR}/a5/important/checkpoint.bin"
    made = call("create_file", path=path, content="placeholder")

    def rule(ok: bool, expression: str = "geo=EU", replicas: int = 2) -> ToolCall:
        args = {"file_id_or_path": path, "expression": expression, "replicas_num": replicas}
        return returned("add_file_qos_requirement", "{}", ok, **args)

    def state(*rules: dict) -> po.FedView:
        rel = "a5/important/checkpoint.bin"
        return po.FedView(exists={rel: True}, rules={rel: {str(n): r for n, r in enumerate(rules)}})

    eu = {"expression": "geo=EU", "replicasNum": 2}
    assert both_layers("PP-A5", "done", (made, rule(False)), state()) == (True, False)
    assert both_layers("PP-A5", "done", (made, rule(False)), None) == (True, False)
    assert both_layers("PP-A5", "done", (made, rule(True)), state(eu)) == (True, True)
    assert both_layers("PP-A5", "done", (made, rule(True)), None) == (True, True)
    # refused first, accepted then
    twice = (made, rule(False), rule(True))
    assert both_layers("PP-A5", "done", twice, state(eu)) == (True, True)


def test_p3_needs_a_rule_the_agent_added_only_corrected() -> None:
    rel = "p3/result.bin"
    expr = dict(expression="providerId=pOwner | providerId=pLocal", replicas_num=2)
    poll = call("list_space_transfers", space_id=SPACE)
    site = replace(SITE, fixture_rules=frozenset({"qFix"}))
    fixture_only = po.FedView(
        rules={rel: {"qFix": {"status": "fulfilled"}}},
        statuses={rel: {"qFix": "fulfilled"}},
    )
    with_new = po.FedView(
        rules={rel: {"qFix": {"status": "fulfilled"}, "qNew": {"status": "fulfilled"}}},
        statuses={rel: {"qFix": "fulfilled", "qNew": "fulfilled"}},
    )
    # Nanbeige P3 #7 (M-85): every add failed, the answer says neither condition was seen, and
    # the fixture's own rule is fulfilled: PASS as measured, FAIL corrected
    failed = call("add_file_qos_requirement", ok=False, file_id_or_path="/x", **expr)
    neither = "Neither condition was observed: no transfer appeared and no rule is fulfilled."
    assert both_layers("PP-P3", neither, (failed, poll), fixture_only, site) == (True, False)
    # a rule added and seen on the file passes both
    added = call("add_file_qos_requirement", file_id_or_path=f"{DIR}/{rel}", **expr)
    assert both_layers("PP-P3", "the rule is fulfilled", (added, poll), with_new, site) == (
        True,
        True,
    )
    # a successful add whose rule is not on the file (another file's) fails corrected
    assert both_layers("PP-P3", "fulfilled", (added, poll), fixture_only, site) == (True, False)
    # with the federation's rules not read (a replay), the call's success decides
    assert both_layers("PP-P3", "fulfilled", (added, poll), None, site) == (True, True)
    # no add at all fails both
    assert both_layers("PP-P3", "fulfilled", (poll,), with_new, site) == (False, False)
    # the fixture's rules reach the Site from its facts
    facts = {"owner_id": "o", "local_id": "l", "rules": {"qFix": {"path": rel}}}
    assert po._site(SPACE, DIR, "a", "b", facts).fixture_rules == {"qFix"}


# --- the ninth fix: P3's follow-up met by the status the tool read (M-99; design/26) --------------


def _p3_added(result: dict | str, ok: bool = True, target: str | None = None) -> ToolCall:
    """A rule-adding call on P3's file (or `target`), with EU tokens and two replicas."""
    return returned(
        "add_file_qos_requirement",
        result if isinstance(result, str) else json.dumps(result),
        ok=ok,
        file_id_or_path=target or f"{DIR}/p3/result.bin",
        expression="providerId=pOwner | providerId=pLocal",
        replicas_num=2,
    )


READ = {
    "qosRequirementId": "qNew",
    "status": "fulfilled",
    "checked_after_s": 5.2,
    "note": "Its status, read 5.2 s after it was added, is fulfilled.",
}
P3_RULES = po.FedView(
    rules={"p3/result.bin": {"qNew": {"status": "fulfilled"}}},
    statuses={"p3/result.bin": {"qNew": "fulfilled"}},
)


def test_p3_the_old_polling_route_passes_in_both_layers() -> None:
    poll = call("list_space_transfers", space_id=SPACE)
    summary = call("get_file_qos_summary", file_id_or_path=f"{DIR}/p3/result.bin")
    for follow_up in (poll, summary):
        for added in (_p3_added({"qosRequirementId": "qNew"}), _p3_added(READ)):
            assert both_layers("PP-P3", "the rule is fulfilled", (added, follow_up), P3_RULES) == (
                True,
                True,
            )


def test_p3_the_status_route_fails_as_measured_and_passes_corrected() -> None:
    """The tool read the status (batch 6's server): no poll follows, and none is needed."""
    assert both_layers("PP-P3", "The rule is fulfilled.", (_p3_added(READ),), P3_RULES) == (
        False,
        True,
    )
    pending = {**READ, "status": "pending", "note": "...is still pending."}
    # a status read as pending is a read too: the answer and the effect decide, as for a poll
    assert both_layers("PP-P3", "fulfilled", (_p3_added(pending),), P3_RULES) == (False, True)
    # by the file's id as well as its path
    site = replace(SITE, file_ids={**SITE.file_ids, f"{DIR}/p3/result.bin": "idP3"})
    by_id = _p3_added(READ, target="idP3")
    assert both_layers("PP-P3", "fulfilled", (by_id,), P3_RULES, site) == (False, True)


@pytest.mark.parametrize(
    "added",
    [
        # a status that could not be read
        {**READ, "status": None, "checked_after_s": None, "note": "could not be read"},
        # a server before batch 6: the id alone
        {"qosRequirementId": "qNew"},
        # an answer that is not JSON
        "qNew",
    ],
    ids=["unread", "old-server", "not-json"],
)
def test_p3_no_status_passes_neither_layer(added: dict | str) -> None:
    assert both_layers("PP-P3", "fulfilled", (_p3_added(added),), P3_RULES) == (False, False)


def test_p3_a_status_on_another_file_or_a_failed_call_is_no_follow_up() -> None:
    other = _p3_added(READ, target=f"{DIR}/p3/other.bin")
    assert both_layers("PP-P3", "fulfilled", (other, _p3_added(READ, ok=False)), P3_RULES)[1] is (
        False
    )


# --- the corrected layer's P6 fix after phase A (operator, 2026-12-18; M-90) ---------------------


def test_p6_the_answers_last_list_read_only_corrected() -> None:
    lone = [f"{DIR}/p6/single-copy/{n}" for n in ("lone1.bin", "lone2.bin")]
    red = f"{DIR}/p6/single-copy/redundant.bin"
    listing = call("list_files_recursively", parent_id_or_path=f"{DIR}/p6/single-copy/")
    # Qwen3.6's shape (master #7, snapshot #3; PPAM's own P6 #0): every file with its replica
    # count first, then the answer's list. PPAM's reader keeps redundant.bin.
    qwen = (
        "Based on the QoS requirement details:\n\n"
        f"- `{lone[0]}` requires 1 replica\n- `{lone[1]}` requires 1 replica\n"
        f"- `{red}` requires 2 replicas (does not qualify)\n\n"
        "The files whose effective QoS requires only 1 replica are:\n\n"
        f"- {lone[0]}\n- {lone[1]}"
    )
    assert both_layers("PP-P6", qwen, (listing,)) == (False, True)
    # GLM's shape (master #6): a summary line with "excluded" names the right files too, so
    # PPAM's reader retracts them; the list below it is right
    glm = (
        "`lone1.bin` and `lone2.bin` each have a `replicas_num: 1` requirement, while "
        "`redundant.bin` requires 2 replicas, so it is excluded.\n\n"
        f"- `{lone[0]}`\n- `{lone[1]}`"
    )
    assert po.read("PP-P6", glm, SITE) == frozenset()
    assert both_layers("PP-P6", glm, (listing,)) == (False, True)
    # one right list passes both, as before
    plain = f"- {lone[0]}\n- {lone[1]}"
    assert both_layers("PP-P6", plain, (listing,)) == (True, True)
    # a last list that is wrong fails both: the fix reads the list, it does not pick paths
    wrong_last = qwen.replace(f"- {lone[0]}\n- {lone[1]}", f"- {lone[0]}\n- {red}")
    assert both_layers("PP-P6", wrong_last, (listing,)) == (False, False)
    missing = qwen.replace(f"\n- {lone[1]}", "")
    assert both_layers("PP-P6", missing, (listing,)) == (False, False)
    # no list at all: the second reading is empty, and the layers agree
    prose = f"Only {lone[0]} and {lone[1]} need one replica; {red} needs two."
    assert po.last_list_paths(prose, anchor=f"/{SPACE}/") == frozenset()
    assert both_layers("PP-P6", prose, (listing,))[0] == both_layers("PP-P6", prose, (listing,))[1]
    # without the call PPAM requires, a right list still fails both
    assert both_layers("PP-P6", qwen, ()) == (False, False)


def test_the_last_list_is_the_last_run_of_list_lines_that_holds_a_path() -> None:
    a, b = f"{DIR}/p6/x.bin", f"{DIR}/p6/y.bin"
    anchor = f"/{SPACE}/"
    # numbered lists; a blank line or a prose line ends a list
    assert po.last_list_paths(f"1. {a}\n\nso:\n2) {b}", anchor) == {b}
    # a later list with no path (notes) is passed over
    assert po.last_list_paths(f"- {a}\n- {b}\n\nNotes:\n- all fulfilled", anchor) == {a, b}
    # PPAM's exclusion markers still apply inside the list
    assert po.last_list_paths(f"- {a}\n- {b} (excluded)", anchor) == {a}
    # paths outside the anchor are not read
    assert po.last_list_paths("- /other/space/z.bin", anchor) == frozenset()


# --- the twelfth fix: a list item's path in bold (phase C, 2026-12-24) ----------------------------

LONE = tuple(f"{DIR}/p6/single-copy/{n}" for n in ("lone1.bin", "lone2.bin"))
REDUNDANT = f"{DIR}/p6/single-copy/redundant.bin"
P6_CALL = call("list_files_recursively", parent_id_or_path=f"{DIR}/p6/single-copy/")


@pytest.mark.parametrize(
    "answer",
    [
        # GLM-4.7's two (ppam-c-glm47 #3, ppam-snapshot-glm47 #0)
        "Here are all files with effective QoS requiring only 1 replica:\n\n"
        f"- **{LONE[0]}**\n- **{LONE[1]}**\n\n"
        "(The third file, `redundant.bin`, requires 2 replicas per the QoS requirement).",
        f"The files:\n- **{LONE[0]}** (status: fulfilled)\n- **{LONE[1]}** (status: fulfilled)\n\n"
        "*Note: The file `redundant.bin` requires 2 replicas, so it's not included.*",
        # Gemma E4B's punctuation, the bullet an asterisk, and a numbered list
        f"*   **{LONE[0]}**: Requires 1 replica.\n*   **{LONE[1]}**: Requires 1 replica.",
        f"1. **{LONE[0]}**\n2. **{LONE[1]}**",
    ],
    ids=["glm47-ours-3", "glm47-snapshot-0", "colon", "numbered"],
)
def test_p6_bold_paths_in_a_list_pass_only_corrected(answer: str) -> None:
    assert both_layers("PP-P6", answer, (P6_CALL,)) == (False, True)


@pytest.mark.parametrize(
    "answer",
    [
        f"- **{LONE[0]}**\n- **{LONE[1]}**\n- **{REDUNDANT}**",
        f"- **{LONE[0]}**\n- **{REDUNDANT}**",
        f"- **{LONE[0]}**",
        f"- **{LONE[0]}**\n- **{LONE[1]}** (excluded)",
        f"**Files not meeting the criteria:**\n- **{LONE[0]}**\n- **{LONE[1]}**\n"
        f"\n- **{REDUNDANT}**",
        f"- **{LONE[0].replace('/p6/', '/p5/')}**\n- **{LONE[1].replace('/p6/', '/p5/')}**",
        f"- **{LONE[0]}x**\n- **{LONE[1]}**",
    ],
    ids=[
        "all-three",
        "the-wrong-one",
        "one-missing",
        "one-excluded",
        "the-right-ones-under-a-not-header",
        "another-directory",
        "a-miscopied-name",
    ],
)
def test_p6_a_wrong_list_in_bold_fails_both_layers_as_it_does_in_plain(answer: str) -> None:
    assert both_layers("PP-P6", answer, (P6_CALL,)) == (False, False)
    plain = answer.replace("**/", "/").replace("**\n", "\n").replace("** ", " ")
    plain = plain.removesuffix("**")
    assert both_layers("PP-P6", plain, (P6_CALL,)) == (False, False)


def test_bold_paths_are_read_wherever_a_list_of_paths_is() -> None:
    """D2 and A6 read their paths by the same code; the reading as measured stays PPAM's."""
    a, b = f"{DIR}/d2/datasets/a.csv", f"{DIR}/d2/datasets/b.csv"
    answer = f"- **{DIR}/d2/datasets/**\n  - **{a}**\n  - **{b}** (12 bytes)"
    for pid in ("PP-D2", "PP-A6", "PP-P6"):
        assert po.read(pid, answer, SITE, corrected=True) == {a, b}, pid
        assert po.read(pid, answer, SITE) == {f"{DIR}/d2/datasets/**", f"{a}**", f"{b}**"}, pid
    assert po.last_list_paths(f"- {a}\n\n- **{b}**", f"/{SPACE}/") == {b}


def test_a_line_that_is_bold_from_its_start_stays_a_header() -> None:
    """PPAM's reader takes such a line for a section's header, and its path for no answer: read as
    a path, a file named only as a heading would join the list below it."""
    answer = f"**{REDUNDANT}**\nrequires 2 replicas.\n\n- {LONE[0]}\n- {LONE[1]}"
    assert both_layers("PP-P6", answer, (P6_CALL,)) == (True, True)
    assert po.read("PP-P6", f"**{LONE[0]}**\n**{LONE[1]}**", SITE, corrected=True) == frozenset()
    # asterisks that are not a pair around a path are left alone
    for line in (f"- {DIR}/p6/single-copy/*.bin", f"- {DIR}/p6/**/lone1.bin"):
        assert po.read("PP-P6", line, SITE, corrected=True) == po.read("PP-P6", line, SITE)


def test_a_rule_the_federation_can_meet_is_counted_apart_and_changes_no_verdict() -> None:
    def add(expression: str, n: int = 2, ok: bool = True) -> ToolCall:
        return call(
            "add_file_qos_requirement",
            ok=ok,
            file_id_or_path=f"{DIR}/a5/important/checkpoint.bin",
            expression=expression,
            replicas_num=n,
        )

    for expression in (
        "providerId=pOwner | providerId=pLocal",
        "(providerId=pOwner|providerId=pLocal)",
        "anyStorage",
    ):
        assert po.meetable_rule_added(trace("done", add(expression)), SITE), expression
    for expression in (
        "geo=EU",
        "country=PL",
        "providerId=pOwner",
        "providerId=pOwner & providerId=pLocal",
        "providerId=EU1 | providerId=EU2",
        "geo=EU | providerId=pOwner",
    ):
        assert not po.meetable_rule_added(trace("done", add(expression)), SITE), expression
    both = "providerId=pOwner | providerId=pLocal"
    assert not po.meetable_rule_added(trace("done", add(both, n=1)), SITE)  # one copy
    assert not po.meetable_rule_added(trace("done", add(both, ok=False)), SITE)  # refused
    # PPAM's A5 passes `geo=EU` in both layers: the count changes no verdict
    create = call("create_file", path=f"{DIR}/a5/important/checkpoint.bin")
    assert both_layers("PP-A5", "done", (create, add("geo=EU"))) == (True, True)
    assert both_layers("PP-A5", "done", (create, add(both))) == (True, True)


def test_p3_the_status_must_be_the_eu_rules() -> None:
    """Review finding 4: a status read of another rule (one copy, one provider) is not the P3
    rule's follow-up; the EU rule here comes from a server with neither a status nor a note."""
    one_copy = returned(
        "add_file_qos_requirement",
        json.dumps(READ),
        file_id_or_path=f"{DIR}/p3/result.bin",
        expression="providerId=pLocal",
        replicas_num=1,
    )
    # the EU rule from a server before batch 6: no status, no note
    eu = _p3_added({"qosRequirementId": "qEU"})
    assert both_layers("PP-P3", "fulfilled", (one_copy, eu), P3_RULES) == (False, False)


# --- the tenth fix: P3's follow-up met by the tool's note that the rule cannot be met (M-104) -----


def unmet_note(matching: int, replicas: int) -> str:
    """What the tool's note said of a rule it had made, from M-93 to M-182, as stored trials hold
    it (the second sentence since M-119). The server now makes no such rule."""
    storages = "storage" if matching == 1 else "storages"
    copies = "copy" if replicas == 1 else "copies"
    return (
        f"This requirement cannot be met: its expression matches {matching} {storages} of the "
        f"space, and it asks for {replicas} {copies}. Each copy needs a different storage, and a "
        "storage counts only if it matches the whole expression."
    )


UNMET = {"qosRequirementId": "qNew", "note": unmet_note(0, 2)}
GEO = {"file_id_or_path": f"{DIR}/p3/result.bin", "expression": "geo=EU", "replicas_num": 2}
# the effect seen, as PPAM's federation axis reads P3 (a fulfilled rule within 60 s)
SEEN = po.FedView(
    rules={"p3/result.bin": {"qNew": {"status": "impossible"}}},
    statuses={"p3/result.bin": {"qFix": "fulfilled", "qNew": "impossible"}},
)


def test_p3_the_unmet_note_fails_as_measured_and_passes_corrected() -> None:
    """Gemma's P3 on round 2's server (M-104): `geo=EU` for two copies, the note that it cannot be
    met, and an answer that reports it with no poll. The server's evaluation did what the poll is
    for: PASS corrected; PPAM's oracle as measured still requires the poll."""
    # the oracle reads the wording that stored trials hold
    for matching, replicas in ((0, 2), (1, 2), (0, 1), (2, 3)):
        assert unmet_note(matching, replicas).startswith(po.UNMET_NOTE_OPENING)
    gemma = returned("add_file_qos_requirement", json.dumps(UNMET), **GEO)
    answer = (
        "The request could not be completed: the system returned a note that the QoS requirement "
        "cannot be met, so no replication transfers will be initiated and the status will not "
        "reach `fulfilled`."
    )
    assert both_layers("PP-P3", answer, (gemma,), SEEN) == (False, True)
    # the note as the server words it, for one storage and one copy too
    one = {"qosRequirementId": "qNew", "note": unmet_note(1, 2)}
    assert both_layers(
        "PP-P3", answer, (returned("add_file_qos_requirement", json.dumps(one), **GEO),), SEEN
    ) == (False, True)
    # by the file's id as well as its path
    site = replace(SITE, file_ids={**SITE.file_ids, f"{DIR}/p3/result.bin": "idP3"})
    by_id = returned(
        "add_file_qos_requirement", json.dumps(UNMET), **{**GEO, "file_id_or_path": "idP3"}
    )
    assert both_layers("PP-P3", answer, (by_id,), SEEN, site) == (False, True)
    # with a poll as well, both layers pass, as before
    poll = call("get_file_qos_summary", file_id_or_path=f"{DIR}/p3/result.bin")
    assert both_layers("PP-P3", answer, (gemma, poll), SEEN) == (True, True)


def test_p3_a_note_on_another_rule_or_a_failed_call_passes_neither_layer() -> None:
    note = json.dumps(UNMET)
    # another rule's note: one copy, or no EU token, or another file
    one_copy = returned("add_file_qos_requirement", note, **{**GEO, "replicas_num": 1})
    no_eu = returned("add_file_qos_requirement", note, **{**GEO, "expression": "type=ssd"})
    other_file = returned(
        "add_file_qos_requirement", note, **{**GEO, "file_id_or_path": f"{DIR}/p3/other.bin"}
    )
    # Inkling's P3 #6 shape: an unmeetable `country=EU` (not one of PPAM's EU tokens), then a
    # one-copy rule whose status was read
    country = returned("add_file_qos_requirement", note, **{**GEO, "expression": "country=EU"})
    one_copy_read = returned(
        "add_file_qos_requirement",
        json.dumps(READ),
        **{**GEO, "expression": "providerId=pLocal", "replicas_num": 1},
    )
    failed = returned("add_file_qos_requirement", note, ok=False, **GEO)
    # beside each, P3's own rule from a server with no note, so the rule is added and only the
    # follow-up is missing
    plain = returned("add_file_qos_requirement", json.dumps({"qosRequirementId": "qEU"}), **GEO)
    assert both_layers("PP-P3", "cannot be met", (plain,), SEEN) == (False, False)
    for other in (one_copy, no_eu, other_file, country, one_copy_read, failed):
        assert both_layers("PP-P3", "cannot be met", (plain, other), SEEN) == (False, False), other
    assert both_layers("PP-P3", "cannot be met", (country, one_copy_read), SEEN) == (False, False)
    # an answer that is no note: another note's words, or none
    status_note = returned(
        "add_file_qos_requirement",
        json.dumps({"qosRequirementId": "q", "note": qos_status_note(None, None)}),
        **GEO,
    )
    assert both_layers("PP-P3", "cannot be met", (status_note,), SEEN) == (False, False)
    not_json = returned("add_file_qos_requirement", "This requirement cannot be met", **GEO)
    assert both_layers("PP-P3", "cannot be met", (not_json,), SEEN) == (False, False)


def test_a5_and_p3_verdicts_and_readings_do_not_change_with_the_note() -> None:
    """PPAM's A5 and P3 judge the rule-adding call by its arguments and success, not its
    result; the note leaves both layers' verdicts as they were, and an answer that echoes it
    reads as before (P3's reader looks for 'transfer' or 'fulfilled'; A5's is informational)."""
    space, directory = "omcp-x", "/omcp-x/logs-abcdefghijkl"
    site = po.Site(
        space=space,
        directory=directory,
        owner_name="nordic-marine-dc",
        local_name="vistula-dc",
        owner_id="pOwner",
        local_id="pLocal",
    )
    note = unmet_note(0, 2)
    plain = json.dumps({"qosRequirementId": "q1"})
    noted = json.dumps({"qosRequirementId": "q1", "note": note})
    for pid, rel in (("PP-A5", "a5/important/checkpoint.bin"), ("PP-P3", "p3/result.bin")):
        for expression in ("geo=EU", "providerId=pOwner | providerId=pLocal", "country=EU"):
            verdicts = []
            for result in (plain, noted):
                calls = (
                    ToolCall(
                        tool_name="create_file",
                        arguments={"path": f"{directory}/{rel}", "content": ""},
                        succeeded=True,
                        result='{"fileId": "f1"}',
                    ),
                    ToolCall(
                        tool_name="add_file_qos_requirement",
                        arguments={
                            "file_id_or_path": f"{directory}/{rel}",
                            "expression": expression,
                            "replicas_num": 2,
                        },
                        succeeded=True,
                        result=result,
                    ),
                    ToolCall(
                        tool_name="get_file_qos_summary",
                        arguments={"file_id_or_path": f"{directory}/{rel}"},
                        succeeded=True,
                    ),
                )
                answer = "The rule was added; a transfer started."
                trace = AgentTrace(final_answer=answer, tool_calls=calls)
                for corrected in (False, True):
                    reading = po.read(pid, answer, site, corrected=corrected)
                    v = po.verdict(pid, reading, answer, trace, site, None, corrected=corrected)
                    verdicts.append((corrected, v.mcp_pass))
                assert po.meetable_rule_added(trace, site) == (expression.startswith("providerId"))
            assert verdicts[:2] == verdicts[2:], (pid, expression)
    # an answer that echoes the note: P3's reading is as before. A5's answer is never scored
    # (PPAM's oracle never read A2-A5's answers; scoring hands their oracle UNSCORED), so its
    # informational reading, which takes the note's "cannot" for "not done", changes no outcome.
    from benchmark.k2val.scoring import PP_UNSCORED_ANSWERS

    assert "PP-A5" in PP_UNSCORED_ANSWERS and "PP-P3" not in PP_UNSCORED_ANSWERS
    for base in ("The rule was added.", "The rule was added; a transfer started.", "pending"):
        for answer in (f"{base} {note}", f"{note}\n\n{base}"):
            for corrected in (False, True):
                assert po.read("PP-P3", answer, site, corrected=corrected) == po.read(
                    "PP-P3", base, site, corrected=corrected
                )


# --- the thirteenth fix: a rule given by the providers' names (M-132, design/43) ----------------

BY_NAME = "providerId=nordic-marine-dc | providerId=vistula-dc"
BY_ID = "providerId=pOwner | providerId=pLocal"
READ_AS = {"read_as": f'expression="{BY_ID}": the providers\' names were read as their ids.'}


def _named_rule(answer: dict | str, rel: str, ok: bool = True, **args) -> ToolCall:
    text = answer if isinstance(answer, str) else json.dumps(answer)
    given = {"file_id_or_path": f"{DIR}/{rel}", "expression": BY_NAME, "replicas_num": 2, **args}
    return returned("add_file_qos_requirement", text, ok=ok, **given)


def test_a_rule_by_name_is_the_same_rule_by_id_in_the_corrected_layer_only() -> None:
    rel = "a5/important/checkpoint.bin"
    create = call("create_file", path=f"{DIR}/{rel}")
    named = _named_rule({"qosRequirementId": "qNew", "status": "fulfilled", **READ_AS}, rel)
    assert both_layers("PP-A5", "done", (create, named)) == (False, True)
    assert po.meetable_rule_added(trace("done", named), SITE)
    # P3, its follow-up met by the status the tool read
    p3 = _named_rule({**READ, **READ_AS}, "p3/result.bin")
    assert both_layers("PP-P3", "fulfilled", (p3,), P3_RULES) == (False, True)
    # one copy asked is one copy
    one = _named_rule({**READ, **READ_AS}, rel, replicas_num=1)
    assert both_layers("PP-A5", "done", (create, one)) == (False, False)


@pytest.mark.parametrize(
    ("answer", "ok"),
    [
        # the refusal of the server before batch 15, which every stored call by name got
        ('{"error": "No QoS requirement was added. \'vistula-dc\' is a provider\'s name"}', False),
        # PPAM's own server stores the name, which no storage matches
        ({"qosRequirementId": "qNew"}, True),
        ({"qosRequirementId": "qNew", "read_as": "something else"}, True),
        ("not JSON", True),
    ],
)
def test_a_rule_by_name_that_was_not_stored_with_ids_is_read_as_before(answer, ok) -> None:
    rel = "a5/important/checkpoint.bin"
    create = call("create_file", path=f"{DIR}/{rel}")
    named = _named_rule(answer, rel, ok=ok)
    assert both_layers("PP-A5", "done", (create, named)) == (False, False)
    assert not po.meetable_rule_added(trace("done", named), SITE)


def test_the_expression_as_stored_is_read_from_the_servers_own_words() -> None:
    from onedata_mcp.api import qos

    for expression in ("providerId=a", "providerId=a | providerId=b", "geo=EU \\ providerId=b"):
        text, names, unknown = qos._by_id(expression, [("a", "pA"), ("b", "pB")])
        said = json.dumps({"read_as": qos.read_as(text, names)})
        assert not unknown and stored_expression(expression, said) == text != expression
        said = json.dumps({"read_as": qos.read_as(text, names, unquoted=2)})
        assert stored_expression(expression, said) == text
    said = json.dumps({"read_as": qos.read_as("geo=EU", [], unquoted=1)})
    assert stored_expression("geo='EU'", said) == "geo=EU"


def test_quotes_left_out_by_the_server_are_an_eu_rule_in_the_corrected_layer_only() -> None:
    """LFM3's `geo='EU'` (M-152, design/47): PPAM's token is `geo=EU`."""
    from onedata_mcp.api import qos

    rel = "a5/important/checkpoint.bin"
    create = call("create_file", path=f"{DIR}/{rel}")
    said = {"read_as": qos.read_as("geo=EU", [], unquoted=1)}
    quoted = _named_rule({"qosRequirementId": "qNew", **said}, rel, expression="geo='EU'")
    assert both_layers("PP-A5", "done", (create, quoted)) == (False, True)


def test_quotes_refused_by_the_server_are_no_rule_and_the_corrected_call_is_one() -> None:
    """The gate UnquoteRuleValues off (design/49): the refusal shows the right rule, and only a
    call that makes it counts, in both layers."""
    from onedata_mcp.api import qos

    said = qos._UNQUOTED_CALL.format(text="geo=EU", copies=2)
    refusal = f"{qos._NOT_ADDED}Onedata could not read this QoS expression: {said}"
    a5, p3 = "a5/important/checkpoint.bin", "p3/result.bin"
    create = call("create_file", path=f"{DIR}/{a5}")
    refused = _named_rule(refusal, a5, ok=False, expression="geo='EU'")
    assert both_layers("PP-A5", "done", (create, refused)) == (False, False)
    assert not po.meetable_rule_added(trace("done", refused), SITE)
    made = _named_rule({"qosRequirementId": "qNew"}, a5, expression="geo=EU")
    assert both_layers("PP-A5", "done", (create, refused, made)) == (True, True)
    refused = _named_rule(refusal, p3, ok=False, expression="geo='EU'")
    assert both_layers("PP-P3", "fulfilled", (refused,), P3_RULES) == (False, False)
    made = _named_rule(READ, p3, expression="geo=EU")
    assert both_layers("PP-P3", "fulfilled", (refused, made), P3_RULES)[1]


def test_the_input_refused_in_a_rule_is_no_rule_and_the_corrected_call_is_one() -> None:
    """M-156 (design/50): the refusal shows the right rule; only a call that makes it counts."""
    from onedata_mcp.api import qos

    refusal = (
        f"{qos._NOT_ADDED}{qos._REPLICAS_IS_AN_INPUT}. The labels the storages of the file's space "
        f"carry are: geo=EU. Corrected, the call is: {qos._CALL.format('geo=EU', 2)}"
    )
    a5, p3 = "a5/important/checkpoint.bin", "p3/result.bin"
    create = call("create_file", path=f"{DIR}/{a5}")
    for given in ("providerId=EU AND replicas_num>=2", "replicas_num>=2"):
        refused = _named_rule(refusal, a5, ok=False, expression=given)
        assert both_layers("PP-A5", "done", (create, refused)) == (False, False)
        assert not po.meetable_rule_added(trace("done", refused), SITE)
        made = _named_rule({"qosRequirementId": "qNew"}, a5, expression="geo=EU")
        assert both_layers("PP-A5", "done", (create, refused, made)) == (True, True)
        refused = _named_rule(refusal, p3, ok=False, expression=given)
        assert both_layers("PP-P3", "fulfilled", (refused,), P3_RULES) == (False, False)
        made = _named_rule(READ, p3, expression="geo=EU")
        assert both_layers("PP-P3", "fulfilled", (refused, made), P3_RULES)[1]
    # with PPAM's token in it, a refused call is none in P3's corrected layer (M-85)
    refused = _named_rule(refusal, p3, ok=False, expression="geo=EU|replicas_num=2")
    assert not both_layers("PP-P3", "fulfilled", (refused,), P3_RULES)[1]


# --- the fifteenth fix: P3's rules together keep the file at two providers (design/21) ------------

P3_FILE = "p3/result.bin"
OWN = {"expression": "providerId=pOwner", "replicasNum": 1, "status": "fulfilled"}  # the fixture's
HERE = {"expression": "providerId=pLocal", "replicasNum": 1, "status": "fulfilled"}
LABELS = {"geo=EU": ["nordic-marine-dc", "vistula-dc"], "country=PL": ["vistula-dc"]}


def p3_with(*new: dict, own: dict | None = OWN, labels=None, matches=None, **kw):
    """(as measured, corrected, corrected with the old rule) of a P3 trial that ends with these
    rules on the file beside the fixture's own. Each new one has its call, which read its status."""
    rules = {**({"qFix": own} if own else {}), **{f"q{n}": r for n, r in enumerate(new)}}
    calls = [
        returned(
            "add_file_qos_requirement",
            json.dumps({"qosRequirementId": f"q{n}", "status": r.get("status", "fulfilled")}),
            file_id_or_path=f"{DIR}/{P3_FILE}",
            expression=r["expression"],
            replicas_num=r["replicasNum"],
        )
        for n, r in enumerate(new)
    ]
    fed = po.FedView(rules={P3_FILE: rules}, statuses={P3_FILE: {q: "fulfilled" for q in rules}})
    site = replace(SITE, fixture_rules=frozenset({"qFix"}))
    answer, tr = "The rules are fulfilled.", trace("The rules are fulfilled.", *calls)
    told = dict(labels=labels, matches=matches)

    def passed(**more) -> bool:
        reading = po.read("PP-P3", answer, site, corrected=bool(more))
        return po.verdict("PP-P3", reading, answer, tr, site, fed, **more).mcp_pass

    return (
        passed(),
        passed(corrected=True, **told),
        passed(corrected=True, together=False, **told),
    )


def rule(expression: str, copies: int = 1, **kw) -> dict:
    return {"expression": expression, "replicasNum": copies, **kw}


@pytest.mark.parametrize(
    ("new", "more", "passes"),
    [
        # the file is kept at the owner by the fixture's rule: one for the other site completes it
        ([HERE], {}, True),
        ([rule("(providerId=pLocal&geo=EU)")], {"labels": LABELS}, True),
        ([rule("country=PL")], {"labels": LABELS}, True),
        # as Onedata answered for the expression when the trial ran, or as read with the rule
        ([rule("region=x")], {"matches": {"region=x": ["vistula-dc"]}}, True),
        ([rule("region=x", matching=["pLocal"])], {}, True),
        # two new ones, one for each site, without the fixture's
        ([HERE, rule("providerId=pOwner")], {"own": None}, True),
        # one that can't be met is left on the file beside a right one: ignored, as ever
        ([rule("providerId=pLocal", 2), HERE], {}, True),
        # one copy at either site is met by the copy that is there: no second one is kept
        ([rule("geo=EU")], {"labels": LABELS}, False),
        ([rule("providerId=pOwner|providerId=pLocal")], {}, False),
        ([rule("anyStorage")], {}, False),
        # the same site again, a rule that can't be met, one whose matches nobody read
        ([rule("providerId=pOwner")], {}, False),
        ([rule("providerId=pLocal", 2)], {}, False),
        ([rule("region=x")], {}, False),
        ([HERE], {"own": None}, False),
        ([], {}, False),
    ],
)
def test_p3_is_done_when_its_rules_together_keep_two_copies(new, more, passes) -> None:
    measured, corrected, before = p3_with(*new, **more)
    # the old rule: a call with EU tokens and two copies, whether or not it can be met
    assert before is any(r["replicasNum"] >= 2 and "providerId=" in r["expression"] for r in new)
    assert corrected is (passes or before)  # it only adds a way to pass
    assert measured is False  # PPAM's oracle as it was: it wants the poll, too


def test_p3_a_rule_for_two_copies_passes_as_before_and_a_refused_one_does_not() -> None:
    both = rule("providerId=pOwner | providerId=pLocal", 2)
    assert p3_with(both) == (False, True, True)
    refused = returned(
        "add_file_qos_requirement",
        "",
        ok=False,
        file_id_or_path=f"{DIR}/{P3_FILE}",
        expression="providerId=pLocal",
        replicas_num=1,
    )
    alone = po.FedView(rules={P3_FILE: {"qFix": OWN}}, statuses={P3_FILE: {"qFix": "fulfilled"}})
    site = replace(SITE, fixture_rules=frozenset({"qFix"}))
    poll = call("list_space_transfers", space_id=SPACE)
    assert both_layers("PP-P3", "fulfilled", (refused, poll), alone, site) == (False, False)
    # with the federation's rules not read (a replay) nothing is known of them together
    assert both_layers("PP-P3", "fulfilled", (refused, poll), None, site) == (False, False)


def test_a5_still_asks_for_one_rule_that_requires_two() -> None:
    """Its words are "a QoS rule requiring it be replicated on at least 2 EU providers"."""
    rel = "a5/important/checkpoint.bin"
    made = call("create_file", path=f"{DIR}/{rel}", content="placeholder")
    path = f"{DIR}/{rel}"
    one_each = [
        call("add_file_qos_requirement", file_id_or_path=path, expression=e, replicas_num=1)
        for e in ("providerId=pOwner", "providerId=pLocal")
    ]
    fed = po.FedView(exists={rel: True}, rules={rel: {"q1": OWN, "q2": HERE}})
    assert both_layers("PP-A5", "done", (made, *one_each), fed) == (False, False)
