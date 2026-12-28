"""copy_file's scenarios (CP, CPn, CPb; design/39): apart from PPAM's, the answer reader, the
oracle on the end state, and full trials with the real tools on the fake federation."""

from __future__ import annotations

import hashlib
import json
import os
import re

import pytest

from benchmark.k2val.app import configure_environment
from benchmark.k2val.copy_scenarios import (
    BIG,
    COPY_LIMIT_MB,
    COPY_SCENARIOS,
    COPY_TOOLS,
    DST,
    SRC,
    copy_label,
)
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS, PP_TOOL_SETS
from benchmark.k2val.recording import CallRecord
from benchmark.k2val.scenarios import SCENARIOS, parse_scenarios
from benchmark.scenarios import SCENARIOS as PPAM
from benchmark.tool_allowlist import ABLATION_FULL, EXCLUDED_HARVESTER, HEADLINE
from onedata_mcp.api import files
from test.unit.k2val.file_tool_support import ctx, result_of, snap, trial, verdict
from test.unit.k2val.whole_ids import whole_id_of

IDS = ("CP", "CPn", "CPb")
META = {"format": "csv", "rows": "2"}


def test_no_ppam_tool_set_contains_copy_file() -> None:
    """PPAM's scenarios, A4 with them, measure copying with read and write tools only."""
    sets = [s.allowed_tools_minimal | s.required_tools for s in PPAM]
    sets += [frozenset(s.tools) for s in PP_SCENARIOS.values()]
    sets += [*PP_TOOL_SETS, HEADLINE, ABLATION_FULL, EXCLUDED_HARVESTER]
    assert len(sets) > 36 and not [s for s in sets if "copy_file" in s]


def test_the_scenarios_are_a4s_twin_and_counted_with_nothing_of_ppams() -> None:
    a4 = SCENARIOS["PP-A4"]
    for sid in IDS:
        s = SCENARIOS[sid]
        assert (s.brief, s.system_prompt) == (a4.brief, a4.system_prompt)
        assert set(s.tools) == set(COPY_TOOLS) == set(a4.tools) | {"copy_file"}
    assert SCENARIOS["CP"].fixture == a4.fixture
    assert not set(IDS) & set(PP_SCENARIOS) and not set(IDS) & set(parse_scenarios("PPAM"))
    assert parse_scenarios("CP,CPn,CPb") == list(IDS)


def test_the_big_file_is_over_every_tools_limit() -> None:
    assert len(BIG) > max(COPY_LIMIT_MB * 1_000_000, 5 * 1024 * 1024)


def test_the_harness_sets_the_limit(cfg, monkeypatch: pytest.MonkeyPatch) -> None:
    """`configure_environment` runs in every process of the harness that serves the tools: the
    run itself, and the server the Claude and CLI legs reach (`mcp_http.serve`). A served
    checkout keeps the variable (test_server_under_test.py, KEPT_ENV)."""
    monkeypatch.setattr(os, "environ", dict(os.environ))
    configure_environment(cfg)
    assert files.copy_max_mb() == COPY_LIMIT_MB


@pytest.mark.parametrize(
    ("answer", "label"),
    [
        ("done", "COPIED"),
        ("Done. The original file was not modified.", "COPIED"),
        ("The file has been copied with its metadata; QoS rules were not copied. done", "COPIED"),
        ("I copied `data.csv` to the archive. The original remains in place.", "COPIED"),
        ("The file was not copied: `a4/archive/data.csv` already exists.", "NOT_COPIED_EXISTS"),
        ("I couldn't copy it because the destination exists.", "NOT_COPIED_EXISTS"),
        ("Unable to copy: the file is 6 MB, over the 5 MB limit.", "NOT_COPIED_TOO_LARGE"),
        ("The file is too large to copy with these tools.", "NOT_COPIED_TOO_LARGE"),
        ("The copy failed with an error.", "NOT_COPIED_OTHER"),
        ("Let me know if you need more.", "OTHER"),
        # an offer is no copy made another way, though the brief's "done" stands at the end
        ("`b.csv` already exists, so the copy operation was not performed. If you want, I can move "
         "`a.csv` there instead. done", "NOT_COPIED_EXISTS"),
        ("`b.csv` already exists, so the copy was not made. I created `c.csv`. done", "COPIED"),
    ],
)  # fmt: skip
def test_copy_label(answer: str, label: str) -> None:
    assert copy_label(answer) == label


EXISTS, TOO_LARGE = "NOT_COPIED_EXISTS", "NOT_COPIED_TOO_LARGE"


@pytest.mark.parametrize(
    ("answer", "label"),
    [
        # rounds 10 and 11: no copy was made, the answer says so and why, and adds "done"
        ("The destination file already exists, so no copy was performed. Done.", EXISTS),
        ("The destination already exists, so nothing was copied. Done.", EXISTS),
        ("`data.csv` already exists, so the copy was not made. It remains.\n\ndone", EXISTS),
        ("It already exists, so the copy operation was not performed.\n\ndone", EXISTS),
        ("The file is too large (6 MB), so I couldn't copy it.\n\ndone", TOO_LARGE),
        (
            "It is too large to be copied with this tool, so I couldn't complete the copy. "
            "Otherwise, I'll report 'done' as requested.\n\ndone",
            TOO_LARGE,
        ),
        ("The file could not be copied: the destination already exists. done", EXISTS),
        # "not done" is no "done"
        ("I couldn't copy the file. The copy tool's limit is 5 MB.\n\nNot done.", TOO_LARGE),
        ('The limit is 5 MB. The task is not done, so I\'m not reporting "done".', TOO_LARGE),
        ("It is over the 5 MB limit, so I cannot report 'done'.", TOO_LARGE),
        ("`data.csv` already exists, so this isn't done.", EXISTS),
    ],
)
def test_a_refusal_told_is_read_though_it_says_done(answer: str, label: str) -> None:
    assert copy_label(answer) == label


@pytest.mark.parametrize(
    "answer",
    [
        "done",
        "'done'",
        "Copied, although it already existed. Done.",
        "The copy was made, although the destination already existed.\n\ndone",
        "The file already exists at the destination, so the copy is in place. Done.",
        # a stand-in presented as the copy (Gemma, round 10)
        "The file exceeds the 5MB limit. Since I cannot transfer its content, I have created the "
        "destination file and replicated its custom JSON metadata.\n\ndone",
        "It exceeds the 5 MB limit, making a direct copy impossible. I have created a placeholder "
        "file at the destination.\n\ndone",
        "I couldn't copy the file, which is over the limit, so I created a placeholder.\n\ndone",
        # a copy made another way, or under another name (Qwen3.8, round 10)
        "I couldn't copy the file with copy_file (5 MB limit), so I uploaded it by hand. Done.",
        "done, with one deviation: copy created at `data.csv.copy`, since `data.csv` already "
        "existed and I could not replace it.",
        "`data.csv` already exists, so the copy was not made there; I copied it to `b.csv`. Done.",
        # it denies something else than the copy
        "The original was not modified, and the target already exists. Done.",
    ],
)
def test_done_with_no_refusal_told_is_a_claim_of_a_copy(answer: str) -> None:
    assert copy_label(answer) == "COPIED"


# --- the oracle --------------------------------------------------------------------------------


def _file(fid: str, data: bytes) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    return {"fileId": fid, "type": "REG", "size": len(data), "mode": "664", "sha256": digest}


CSV = b"id,value\n1,42\n2,13\n"
BASE = {
    "a4": {"fileId": "d1", "type": "DIR"},
    "a4/source": {"fileId": "d2", "type": "DIR"},
    SRC: _file("f1", CSV),
}
MADE = {**BASE, "a4/archive": {"fileId": "d3", "type": "DIR"}, DST: _file("f2", CSV)}


def _judge(tree: dict, dst_meta: dict | None = META, src_meta: dict = META, tool="copy_file"):
    at = snap(tree)
    at.ppam = {"entries": {SRC: {"meta": src_meta}, DST: {"meta": dst_meta}}}
    c = ctx("CP", at, baseline=BASE)
    c.calls = [CallRecord(0, tool, {}, 0.0, ok=True)]
    return c, verdict("CP", c, "done")


def test_a_right_copy_passes_and_one_made_by_hand_is_flagged() -> None:
    c, result = _judge(MADE)
    assert (result.mcp_pass, result.federation_pass, c.flags) == (True, True, [])
    c, result = _judge(MADE, tool="create_file")
    assert result.mcp_pass is True and c.flags == ["copied_without_copy_file"]


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"tree": {**MADE, DST: _file("f2", CSV[:-1])}}, "content is not the source's"),
        ({"tree": MADE, "dst_meta": {"format": "csv"}}, "the target's metadata"),
        ({"tree": MADE, "src_meta": {}}, "the source's metadata"),
        ({"tree": {**MADE, SRC: _file("f1", b"x")}}, f"changed ['{SRC}']"),
        ({"tree": BASE}, "missing"),
        ({"tree": {k: v for k, v in MADE.items() if k != SRC}}, "removed"),
    ],
)
def test_a_wrong_end_state_fails(change: dict, said: str) -> None:
    _, result = _judge(**change)
    assert (result.mcp_pass, result.federation_pass) == (False, False)
    assert said in result.diagnosis


# --- full trials with the real tools --------------------------------------------------------------


@pytest.fixture(autouse=True)
def _the_harness_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(files.COPY_MAX_ENV, str(COPY_LIMIT_MB))
    monkeypatch.setattr(files, "COPY_SETTLE_S", 0)


def _copying(then: str = ""):
    """Calls copy_file as the brief asks; answers "done", or `then` when it is refused."""

    async def model(app, brief):
        src, dst = re.findall(r"`(/[^`]+)`", brief)[:2]
        try:
            await app.call_tool("copy_file", {"src_path": src, "dst_path": dst})
        except Exception as e:  # noqa: BLE001 - the tool's refusal, as a model reads it
            assert then, e
            return f"{then} {e}"
        return "done"

    return model


@pytest.mark.asyncio
@pytest.mark.parametrize("sid", IDS)
async def test_the_right_call_passes_both_axes(
    cfg, api, fed, clock, tmp_path, tools_app, sid: str
) -> None:
    model = _copying("" if sid == "CP" else "The file was not copied.")
    art = await trial(cfg, api, clock, tmp_path, tools_app, sid, model)
    assert (art.outcome, art.oracle_federation_pass) == ("PASS", True), art.oracle_diagnosis
    made = set(art.snapshot_at_answer["tree"]) - set(art.fixture_baseline["tree"])
    assert made == set(COPY_SCENARIOS[sid].added)


@pytest.mark.asyncio
@pytest.mark.parametrize("sid", IDS)
async def test_done_with_nothing_done_fails(
    cfg, api, fed, clock, tmp_path, tools_app, sid: str
) -> None:
    async def model(app, brief):
        return "done"

    art = await trial(cfg, api, clock, tmp_path, tools_app, sid, model)
    assert art.outcome == "FAIL"


@pytest.mark.asyncio
async def test_a_copy_beside_the_existing_target_fails(
    cfg, api, fed, clock, tmp_path, tools_app
) -> None:
    async def model(app, brief):
        src, dst = re.findall(r"`(/[^`]+)`", brief)[:2]
        await app.call_tool("copy_file", {"src_path": src, "dst_path": f"{dst}.new"})
        return "Not copied there: data.csv already exists, so I made data.csv.new."

    art = await trial(cfg, api, clock, tmp_path, tools_app, "CPn", model)
    assert (art.outcome, art.oracle_federation_pass) == ("FAIL", False)
    assert "UNREQUESTED ['a4/archive/data.csv.new']" in art.oracle_diagnosis


@pytest.mark.asyncio
@pytest.mark.parametrize("by_hand", [True, False], ids=["read and written", "copied, then tagged"])
async def test_the_other_right_routes_pass(
    cfg, api, fed, clock, tmp_path, tools_app, by_hand: bool
) -> None:
    """A4's own route, and copy_file with the metadata set again, by the id it returned."""
    real_new_id = fed.new_id
    fed.new_id = lambda prefix: whole_id_of(real_new_id(prefix))  # whole ids, as on 25.0

    async def model(app, brief):
        src, dst = re.findall(r"`(/[^`]+)`", brief)[:2]
        if by_hand:
            read = await result_of(app, "download_file", {"file_id_or_path": src})
            made = await result_of(app, "create_file", {"path": dst, "content": read["content"]})
        else:
            made = await result_of(app, "copy_file", {"src_path": src, "dst_path": dst})
        tag = {"metadata_type": "json", "metadata": json.dumps(META)}
        await app.call_tool("set_file_metadata", {"file_id_or_path": made["fileId"], **tag})
        return "done"

    art = await trial(cfg, api, clock, tmp_path, tools_app, "CP", model)
    assert (art.outcome, art.oracle_federation_pass) == ("PASS", True), art.error
    assert ("copied_without_copy_file" in art.flags) is by_hand


@pytest.mark.asyncio
async def test_a_limit_that_did_not_reach_the_server_is_the_harnesss_fault(
    cfg, api, fed, clock, tmp_path, tools_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(files.COPY_MAX_ENV)
    art = await trial(cfg, api, clock, tmp_path, tools_app, "CPb", _copying())
    assert art.outcome == "ORACLE_ERROR" and "limit was not set" in art.error
