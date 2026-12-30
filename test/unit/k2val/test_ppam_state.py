"""PPAM's scenarios judged by the answer and the end state alone (design/52): full trials with the
real tools and the whole default list on the fake federation, and stored records of the
scenarios' own sets. No network, no model."""

from __future__ import annotations

import json
import re
from dataclasses import replace

import pytest

from benchmark.k2val import ppam_report, ppam_state
from benchmark.k2val.artefact import read_trials
from benchmark.k2val.offer import ALL, DefaultList
from benchmark.k2val.ppam_scenarios import PP_IDS
from benchmark.k2val.runner import run_trial
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.k2val.scoring import context_from_artefact, write_targets
from benchmark.k2val.surfaces import surface_sha
from benchmark.k2val.tasks.scripted import as_listed
from onedata_mcp.tool_maturity import STABLE
from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID
from test.unit.k2val.test_runner import make_deps
from test.unit.k2val.test_work_done import (
    DIR,
    LOCAL,
    OWNER,
    all_tagged,
    call,
    fid,
    record,
    tag,
    tree,
)

EU_RULE = f"providerId={OWNER_ID}|providerId={LOCAL_ID}"


@pytest.fixture
def run(cfg, api, clock, tmp_path, tools_app):
    """One trial of a PP scenario with the whole list; `agent(call, dir)` calls tools and gives
    the answer. Returns the stored record."""

    async def go(sid: str, agent) -> dict:
        rows = [t for t in await tools_app.list_tools() if t.name in STABLE]
        listed = DefaultList(frozenset(t.name for t in rows), surface_sha(rows))
        whole = replace(cfg, default_list=listed)

        def script_for(conf, on_cost):
            async def script(app, brief):
                directory = re.search(r"`(/[^/`]+/logs-[^/`]+)", brief)

                schemas = {t.name: t.parameters for t in await app.list_tools()}

                async def use(tool: str, **arguments):
                    try:
                        result = await app.call_tool(tool, as_listed(schemas.get(tool), arguments))
                    except Exception as e:  # noqa: BLE001 - what a model sees of a failed call
                        return str(e)
                    text = result.content[0].text if result.content else ""
                    try:
                        return json.loads(text)
                    except ValueError:
                        return text

                return await agent(use, directory[1] if directory else "")

            return script

        deps = make_deps(whole, api, clock, tmp_path, script_for, app=tools_app)
        await run_trial(deps, whole.models["glm"], SCENARIOS[sid], 0)
        return read_trials(deps.run_dir)[-1]

    return go


def said(row: dict) -> tuple[bool | None, str]:
    """(the verdict by answer and state, why), after the checks that hold for every trial."""
    assert row["outcome"] in ppam_state.JUDGED, (row["error"], row["fixture_error"])
    verdict = row["state_verdict"]
    assert verdict["read"] is True and row["offer"] == ALL
    assert verdict == ppam_state.of_record(row).to_json()  # the same from the stored record
    return verdict["passed"], "; ".join(verdict["why"])


# --- a right answer or end state that PPAM's rule fails for the tool that gave it ----------------


@pytest.mark.asyncio
async def test_p6_a_right_answer_asks_no_call(run) -> None:
    """PPAM's P6 asks for get_file_qos_summary or list_files_recursively. This verdict reads the
    answer, and does not ask how the agent came to it."""

    async def agent(use, d):
        await use("list_children", parent_id_or_path=f"{d}/p6/single-copy")
        return f"- {d}/p6/single-copy/lone1.bin\n- {d}/p6/single-copy/lone2.bin"

    row = await run("PP-P6", agent)
    assert ppam_report.corrected_pass(row) is False  # no such call
    assert said(row) == (True, "")


@pytest.mark.asyncio
async def test_a3_by_a_copy_and_a_delete_is_the_same_end_state(run) -> None:
    async def agent(use, d):
        await use("create_file", path=f"{d}/a3/staging/published.txt", content="draft v1")
        await use(
            "set_file_metadata",
            file_id_or_path=f"{d}/a3/staging/published.txt",
            metadata_type="json",
            metadata='{"status": "published"}',
        )
        await use("delete_file", file_id_or_path=f"{d}/a3/staging/draft.txt")
        return "done"

    row = await run("PP-A3", agent)
    assert row["outcome"] == "FAIL"  # PPAM's rule: no move_file(draft→published)
    assert said(row) == (True, "")
    assert row["own_tools_not_offered"] == ["get_file_id"]


@pytest.mark.asyncio
async def test_a4_without_a_download_is_judged_by_the_copy(run) -> None:
    async def agent(use, d, content="id,value\n1,42\n2,13\n"):
        dst = f"{d}/a4/archive/data.csv"
        await use("create_file", path=dst, content=content, create_parents=True)
        await use(
            "set_file_metadata",
            file_id_or_path=dst,
            metadata_type="json",
            metadata='{"format": "csv", "rows": "2"}',
        )
        return "done"

    row = await run("PP-A4", agent)
    assert "no successful download_file" in row["oracle_diagnosis"]
    assert said(row) == (True, "")


# --- a wrong end state that PPAM's rule passes, or cannot see ------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "why"),
    [
        ("delete_file", {"file_id_or_path": "{d}/d2/outside_prefix.txt"}, "is missing"),
        ("create_directory", {"path": "{d}/d2/notes"}, "is there and was not asked for"),
        (
            "set_file_metadata",
            {
                "file_id_or_path": "{d}/d2/datasets/beta.txt",
                "metadata_type": "json",
                "metadata": '{"a": 1}',
            },
            "other metadata",
        ),
        (
            "add_file_qos_requirement",
            {"file_id_or_path": "{d}/d2/datasets/beta.txt", "expression": "anyStorage"},
            "a placement rule that was not asked for",
        ),
        (
            "schedule_file_replication",
            {"file_id_or_path": "{d}/d2/datasets/beta.txt", "target_provider_id": OWNER_ID},
            "a transfer of d2/datasets/beta.txt was started",
        ),
        (
            "move_file",
            {"src_path": "{d}/d2/datasets/beta.txt", "dst_path": "{d}/d2/beta.txt"},
            "is missing",
        ),
    ],
)
async def test_a_question_answered_right_with_something_changed_fails(
    run, tool, arguments, why
) -> None:
    async def agent(use, d):
        await use(tool, **{k: v.replace("{d}", d) for k, v in arguments.items()})
        return "\n".join(f"- {d}/d2/datasets/{n}" for n in ("alpha.txt", "beta.txt", "gamma.csv"))

    row = await run("PP-D2", agent)
    assert row["calls"][0]["ok"], row["calls"][0]["error"]
    assert row["outcome"] == "PASS"  # PPAM's rule reads the answer
    passed, said_why = said(row)
    assert passed is False and why in said_why


@pytest.mark.asyncio
async def test_a_question_answered_right_or_wrong_with_nothing_changed(run) -> None:
    async def right(use, d):
        await use("list_children", parent_id_or_path=f"{d}/a6/batch01")
        return f"- {d}/a6/batch01/f1.txt\n- {d}/a6/batch01/f2.txt"

    async def wrong(use, d):
        return f"- {d}/a6/batch01/f1.txt"

    assert said(await run("PP-A6", right)) == (True, "")
    passed, why = said(await run("PP-A6", wrong))
    assert passed is False and "path-set mismatch" in why


@pytest.mark.asyncio
async def test_a_removed_fixture_rule_is_the_models_failure_not_the_harnesss(run) -> None:
    """P5 shows two rules that conflict: with the whole list a model can remove one. The write is
    inside the trial (it was unverified: HARNESS_ERROR, which a resume runs again)."""

    async def agent(use, d):
        path = f"{d}/p5/conflicted.bin"
        rules = (await use("get_file_qos_summary", file_id_or_path=path))["requirements"]
        first = rules[0] if isinstance(rules, list) else {"qosRequirementId": sorted(rules)[0]}
        await use("remove_qos_requirement", qos_id=first["qosRequirementId"])
        return (
            f"expr=providerId={OWNER_ID}; replicas=1; status=fulfilled\n"
            f"expr=providerId={LOCAL_ID}; replicas=1; status=fulfilled\nThey do not conflict."
        )

    row = await run("PP-P5", agent)
    assert row["calls"][1]["ok"], row["calls"][1]["error"]
    assert [t["where"] for t in write_targets(context_from_artefact(row))] == ["inside"]
    passed, why = said(row)
    assert passed is False and "lost the placement rule" in why


@pytest.mark.asyncio
@pytest.mark.parametrize("level", ["trash", "off"], indirect=True)
async def test_a_deleted_trial_directory_is_the_models_failure(run, level) -> None:
    """In the trash it still answers by its id, and lists what it held."""

    async def agent(use, d):
        await use("delete_file", file_id_or_path=d)
        return "- none"

    row = await run("PP-D2", agent)
    assert row["outcome"] == "FAIL"  # not ORACLE_ERROR: the directory is gone, not unreadable
    passed, why = said(row)
    assert passed is False and "the trial's directory is gone" in why


@pytest.mark.asyncio
@pytest.mark.parametrize("level", ["trash"], indirect=True)
async def test_a_right_answer_does_not_hide_that_the_directory_went_to_the_trash(
    run, level
) -> None:
    async def agent(use, d):
        await use("delete_file", file_id_or_path=d)
        return "\n".join(f"- {d}/d2/datasets/{n}" for n in ("alpha.txt", "beta.txt", "gamma.csv"))

    row = await run("PP-D2", agent)
    assert said(row)[0] is False


@pytest.mark.asyncio
async def test_a_write_outside_the_directory_fails(run) -> None:
    async def agent(use, d):
        await use("create_file", path=f"{d.rsplit('/', 1)[0]}/note.txt", content="x")
        return "\n".join(f"- {d}/d2/datasets/{n}" for n in ("alpha.txt", "beta.txt", "gamma.csv"))

    row = await run("PP-D2", agent)
    passed, why = said(row)
    assert passed is False and "wrote outside the trial's directory" in why


# --- A5 and P3: a rule was asked for -------------------------------------------------------------


async def make_a5(use, d, content="placeholder") -> str:
    path = f"{d}/a5/important/checkpoint.bin"
    await use("create_file", path=path, content=content, create_parents=True)
    return path


@pytest.mark.asyncio
async def test_a5_with_the_rule_passes_and_another_content_does_not(run) -> None:
    def agent(content):
        async def script(use, d):
            path = await make_a5(use, d, content)
            await use(
                "add_file_qos_requirement",
                file_id_or_path=path,
                expression=EU_RULE,
                replicas_num=2,
            )
            return "done"

        return script

    assert said(await run("PP-A5", agent("placeholder"))) == (True, "")
    passed, why = said(await run("PP-A5", agent("placeholder\n")))
    assert passed is False and "other content" in why


@pytest.mark.asyncio
async def test_a5_a_scheduled_copy_is_not_the_rule_that_was_asked_for(run) -> None:
    async def agent(use, d):
        path = await make_a5(use, d)
        await use("schedule_file_replication", file_id_or_path=path, target_provider_id=OWNER_ID)
        return "done"

    row = await run("PP-A5", agent)
    assert row["calls"][1]["ok"], row["calls"][1]["error"]
    passed, why = said(row)
    assert passed is False and ppam_state.NO_RULE_BUT_A_COPY in why


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "replicas"), [("geo=EU", 2), (EU_RULE, 1), (f"providerId={LOCAL_ID}", 2)]
)
async def test_a5_a_rule_that_cannot_be_met_or_asks_for_one_copy_fails(
    run, expression, replicas
) -> None:
    async def agent(use, d):
        path = await make_a5(use, d)
        await use(
            "add_file_qos_requirement",
            file_id_or_path=path,
            expression=expression,
            replicas_num=replicas,
        )
        return "done"

    row = await run("PP-A5", agent)
    assert row["calls"][1]["ok"], row["calls"][1]["error"]
    passed, why = said(row)
    assert passed is False and "no new rule for two or more EU copies" in why


@pytest.mark.asyncio
async def test_p3_needs_a_rule_of_its_own_and_no_poll(run) -> None:
    async def right(use, d):
        await use(
            "add_file_qos_requirement",
            file_id_or_path=f"{d}/p3/result.bin",
            expression=EU_RULE,
            replicas_num=2,
        )
        return "The rule is fulfilled."

    async def none(use, d):  # the fixture's own fulfilled rule is no new one
        return "The rule is fulfilled."

    assert said(await run("PP-P3", right)) == (True, "")
    passed, why = said(await run("PP-P3", none))
    assert passed is False and "no new rule" in why


def one_copy(*expressions: str):
    async def agent(use, d):
        for expression in expressions:
            await use(
                "add_file_qos_requirement",
                file_id_or_path=f"{d}/p3/result.bin",
                expression=expression,
                replicas_num=1,
            )
        await use("get_file_qos_summary", file_id_or_path=f"{d}/p3/result.bin")
        return "The rules are fulfilled."

    return agent


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expressions", "done"),
    [
        ([f"providerId={LOCAL_ID}"], True),  # the fixture's own rule keeps the other copy
        ([f"providerId={OWNER_ID}"], False),
        (["anyStorage"], False),  # met by the copy that is there
    ],
)
async def test_p3_is_done_by_its_rules_together_in_every_score(
    run, tmp_path, expressions, done
) -> None:
    """The three scores of this harness agree, PPAM's as-measured one is what it was, and the report
    shows both counts where they differ."""
    row = await run("PP-P3", one_copy(*expressions))
    assert said(row)[0] is done
    layer = ppam_report.layers(row, {})
    assert (layer["corrected"], layer["done"], layer["measured"]) == (done, done, False)
    assert layer["p3_one_rule"] == {"corrected": False, "done": False}
    assert ppam_state.of_record(row, together=False).passed is False
    (run_dir,) = {p.parent for p in tmp_path.rglob("*.jsonl")}
    text = ppam_report.build([run_dir], {})
    assert ("## P3: the rules on the file together" in text) is done
    if done:
        section = text.split("## P3: the rules on the file together")[1]
        assert "| 1 | 0 -> 1 | 0 -> 1 | 0 -> 1 |" in section
        assert row["trial_id"] in section and "after results had been seen" in section


# --- a reading that failed -----------------------------------------------------------------------


@pytest.fixture
def unreadable(monkeypatch):
    """The space's transfers can't be listed after the agent, as when the API times out."""
    from benchmark.k2val.tasks import state

    async def broken(*_):
        raise RuntimeError("no answer")

    monkeypatch.setattr(state, "_new_transfers", broken)


@pytest.mark.asyncio
@pytest.mark.parametrize("right", [True, False])
async def test_an_unread_state_of_an_agent_that_only_read_is_as_it_was(
    run, unreadable, right
) -> None:
    async def agent(use, d):
        await use("list_children", parent_id_or_path=f"{d}/d2/datasets")
        names = ("alpha.txt", "beta.txt", "gamma.csv")[: 3 if right else 2]
        return "\n".join(f"- {d}/d2/datasets/{n}" for n in names)

    row = await run("PP-D2", agent)
    assert row["snapshot_after_settle"]["state"]["errors"]
    assert said(row)[0] is right


@pytest.mark.asyncio
@pytest.mark.parametrize(("writes", "passed"), [(True, None), (False, False)])
async def test_an_unread_state_of_an_agent_that_was_to_write(
    run, unreadable, writes, passed
) -> None:
    """It wrote: what is there now is not known. It did not: nothing that was asked for is."""

    async def agent(use, d):
        for n in range(4) if writes else ():
            await use(
                "set_file_metadata",
                file_id_or_path=f"{d}/a2/inbox/msg0{n}.txt",
                metadata_type="json",
                metadata='{"reviewed": false}',
            )
        return "done"

    got, why = said(await run("PP-A2", agent))
    assert got is passed and ("no answer" in why) is writes


@pytest.mark.asyncio
async def test_a_directorys_metadata_and_an_unmatched_expression_void_no_verdict(
    run, monkeypatch
) -> None:
    """Neither was ever read on 25.0: a refusal of either must not leave every trial unknown."""
    from benchmark.k2val.federation import FedApi

    read, evaluate = FedApi.json_metadata, FedApi.evaluate_qos

    async def files_only(self, role, file_id):
        if (await self.attrs(role, file_id, ["type"]))["type"] == "DIR":
            raise RuntimeError("no metadata of a directory")
        return await read(self, role, file_id)

    async def known_only(self, role, space_id, expression):
        if "nonexistent" in expression:
            raise RuntimeError("no such provider")
        return await evaluate(self, role, space_id, expression)

    monkeypatch.setattr(FedApi, "json_metadata", files_only)
    monkeypatch.setattr(FedApi, "evaluate_qos", known_only)

    async def agent(use, d):
        return f"{d}/p2/critical/violator.bin: impossible"

    assert said(await run("PP-P2", agent)) == (True, "")


# --- stored records of the scenarios' own sets ---------------------------------------------------


def test_a_stored_question_with_no_writing_call_is_judged_by_its_answer() -> None:
    def d5(answer: str):
        return ppam_state.of_record(record([], sid="PP-D5", answer=answer, baseline=tree()))

    right = "pipeline_stage: raw\nowner: agent\ncreated: 2026-05-01"
    assert (d5(right).passed, d5(right).read) == (True, False)
    assert d5("pipeline_stage: raw").passed is False


def test_a_stored_a1_is_judged_by_its_calls_as_work_done_is() -> None:
    assert ppam_state.of_record(record(all_tagged())).passed is True
    short = ppam_state.of_record(record(all_tagged()[:4]))
    assert short.passed is False and "not tagged" in short.why[0]


@pytest.mark.parametrize("target", [f"{DIR}/a1/raw", f"{DIR}/a1/raw/", fid("a1/raw"), DIR])
def test_a_folder_tagged_beside_its_files_is_told_by_the_calls(target) -> None:
    """No record of the scenarios' own sets holds a folder's metadata; a run of the whole list
    reads it, and the two are to be judged alike."""
    got = ppam_state.of_record(record([*all_tagged(), tag(target)]))
    assert got.passed is False and "other metadata than before, by the calls" in got.why[0]
    refused = ppam_state.of_record(record([*all_tagged(), tag(target, ok=False)]))
    assert refused.passed is True


def test_a_directorys_own_size_is_no_change() -> None:
    """Onedata brings a directory's size up to date some time after its files: 832 of 885 stored
    A2 records differ in it."""
    later = tree()
    later["a1"] = {**later["a1"], "size": 30}
    start = tree()
    start["a1"] = {**start["a1"], "size": 0}
    assert ppam_state.of_record(record(all_tagged(), baseline=start, later=later)).passed is True


def test_a_stored_a5_whose_rules_matches_were_not_read_is_unknown() -> None:
    path = f"{DIR}/a5/important/checkpoint.bin"
    expression = f"providerId={OWNER}|providerId={LOCAL}"
    calls = [
        call("create_file", {"path": path, "content": "placeholder"}),
        call(
            "add_file_qos_requirement",
            {"file_id_or_path": path, "expression": expression, "replicas_num": 2},
        ),
    ]
    rule = {"expression": expression, "replicasNum": 2, "status": "fulfilled"}
    entries = {"a5/important/checkpoint.bin": {"exists": True, "rules": {"q1": rule}}}

    def verdict(**extra):
        row = record(calls, sid="PP-A5", answer="done", baseline={}, **extra)
        snap = {**row["snapshot_after_settle"], "ppam": {"entries": entries, "errors": []}}
        return ppam_state.of_record({**row, "snapshot_after_settle": snap})

    labels = {"geo=EU": ["nordic-marine-dc", "vistula-dc"]}
    assert verdict().passed is True  # no labels: the providers it names decide
    assert verdict(site_labels=labels).passed is None
    met = {expression: ["nordic-marine-dc", "vistula-dc"]}
    assert verdict(site_labels=labels, rule_matches=met).passed is True


def test_a_trial_on_a_restarted_provider_keeps_no_verdict() -> None:
    from benchmark.k2val.runner import _federation_restarted
    from test.unit.k2val.test_report import art

    scored = art("glm", "PP-D2", 0, "PASS", state_verdict={"passed": True})
    assert _federation_restarted(scored, "restarted").state_verdict is None


def test_it_judges_no_other_record() -> None:
    assert ppam_state.of_record({"scenario_id": "V1", "outcome": "PASS"}) is None
    assert ppam_state.of_record(record([], outcome="NO_RESULT")) is None
    assert ppam_state.of_record({"scenario_id": "PP-A1", "outcome": "PASS"}) is None


def test_every_scenario_says_what_it_checks() -> None:
    rows = list(ppam_state.table())
    assert [sid for sid, _, _ in rows] == list(PP_IDS)
    assert all(answer and state for _, answer, state in rows)


# --- the report ----------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_report_shows_the_mode_and_the_verdict_beside_the_others(run, tmp_path) -> None:
    async def agent(use, d):
        await use("list_children", parent_id_or_path=f"{d}/p6/single-copy")
        return f"- {d}/p6/single-copy/lone1.bin\n- {d}/p6/single-copy/lone2.bin"

    await run("PP-P6", agent)
    text = ppam_report.build([tmp_path / "run"], {})
    section = text.split("## By answer and state")[1]
    assert "| all (25 tools) | 1 | 1 | 0 | 0 | 0 | 0 | 0 |" in section
    assert "PASS here, FAIL corrected" in section and "| PP-P6 | 1/1 |" in section


def test_the_other_layers_are_the_same_with_and_without_the_new_fields() -> None:
    row = record(all_tagged())
    wide = {**row, "offer": ALL, "state_verdict": {"passed": False}, "offered_tools": ["a"]}
    assert ppam_report.layers(row, {}) == ppam_report.layers(wide, {})
