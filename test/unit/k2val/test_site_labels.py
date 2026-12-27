"""The storages' QoS labels in a trial's record and in the reports (design/33): what is read from
the federation, what a record holds, whether an added rule can be met, and what the phase reports
say of each arm. The fake federation; no network, no model."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark._runtime_types import AgentTrace, ToolCall
from benchmark.k2val import phaseb, phasec, ppam_oracles, ppam_report, site_labels
from benchmark.k2val.artefact import read_trials
from benchmark.k2val.fixtures import QOS_KINDS
from benchmark.k2val.ppam_scenarios import NO_SUCH_PROVIDER, SYSTEM_PROMPT
from benchmark.k2val.runner import RunDeps, run_sweep, run_trial
from benchmark.k2val.scenarios import SCENARIOS
from benchmark.llm_adapters import LLMConfig, TrialDispatch
from test.unit.k2val.fakefed import LOCAL_ID, OWNER_ID
from test.unit.k2val.test_phaseb_report import ROUNDS, SNAP, passes, put, rec
from test.unit.k2val.test_phasec_report import TREE, glm_replay, put_rerun

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"
NAMES = {LOCAL_ID: LOCAL, OWNER_ID: OWNER}
LABELS = {LOCAL_ID: {"geo": "EU", "country": "PL"}, OWNER_ID: {"geo": "EU", "country": "DK"}}
BOTH = [OWNER, LOCAL]
IN_FORCE = {
    "geo=EU": BOTH,
    "country=PL": [LOCAL],
    "country=DK": [OWNER],
    "country=SK": [],
    "country=AT": [],
    "country=DE": [],
}
UNLABELLED = dict.fromkeys(IN_FORCE, [])
SAID = f"{OWNER}: country=DK, geo=EU; {LOCAL}: country=PL, geo=EU"


class Placer:
    """PPAM's A5: creates the file and adds a rule with the given expression."""

    def __init__(self, conf, expression: str) -> None:
        self.config = LLMConfig(name=conf.name, model_id=conf.api_id)
        self.expression = expression

    async def dispatch(self, *, system_prompt, user_prompt, mcp_app, allowed_tools):
        assert system_prompt == SYSTEM_PROMPT
        directory = user_prompt.split("`")[1].split("/a5/")[0]
        path = f"{directory}/a5/important/checkpoint.bin"
        await mcp_app.call_tool("create_file", {"path": path, "content": "x"})
        await mcp_app.call_tool(
            "add_file_qos_requirement",
            {"file_id_or_path": path, "expression": self.expression, "replicas_num": 2},
        )
        return TrialDispatch(
            final_answer="done",
            tool_calls=(),
            rounds_used=1,
            finish_reason="stop",
            raw_trace={"rounds": []},
        )


class App:
    async def list_tools(self):
        names = {t for s in SCENARIOS.values() if s.id.startswith("PP-") for t in s.tools}
        return [SimpleNamespace(name=n) for n in sorted(names)]

    async def call_tool(self, name, arguments):
        return SimpleNamespace(structured_content={"done": name})


def deps_for(cfg, api, clock, tmp_path: Path, expression: str = "geo=EU") -> RunDeps:
    return RunDeps(
        cfg=cfg,
        run_id="20261222T000000",
        run_dir=tmp_path / "run",
        fed=api,
        app=App(),
        adapter_factory=lambda conf, on_cost: Placer(conf, expression),
        clock=clock,
        surfaces=None,
    )


async def a5_record(cfg, api, clock, tmp_path: Path, expression: str = "geo=EU") -> dict:
    deps = deps_for(cfg, api, clock, tmp_path, expression)
    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["PP-A5"], 0)
    assert art.outcome not in ("RESET_FAIL", "HARNESS_ERROR", "ORACLE_ERROR"), art.error
    return read_trials(deps.run_dir)[0]


# --- what is read from the federation ------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_labels_in_force_are_what_the_federation_matches(api, fed) -> None:
    space = await api.space_id("owner", "k2val-glm")
    assert await site_labels.read_labels(api, space, NAMES) == UNLABELLED
    fed.labels = LABELS
    assert await site_labels.read_labels(api, space, NAMES) == IN_FORCE
    # not the layout's: a label the layout does not declare shows as the federation has it
    fed.labels = {OWNER_ID: {"country": "DE"}}
    got = await site_labels.read_labels(api, space, NAMES)
    assert got["country=DE"] == [OWNER] and got["geo=EU"] == []


def test_the_probes_are_the_layouts_labels_and_ppams_attributes() -> None:
    assert site_labels.probes() == (
        "geo=EU",
        "country=PL",
        "country=DK",
        "country=SK",
        "country=AT",
        "country=DE",
    )
    assert site_labels.describe(None) == site_labels.describe(UNLABELLED) == "none"
    assert site_labels.describe(IN_FORCE) == SAID


# --- what a record holds -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_trial_records_the_labels_and_onedatas_answer_for_its_rule(
    cfg, api, fed, clock, tmp_path
) -> None:
    fed.labels = LABELS
    row = await a5_record(cfg, api, clock, tmp_path)
    assert row["site_labels"] == IN_FORCE
    assert row["rule_matches"] == {"geo=EU": BOTH}
    assert ppam_report.rule_unmeetable(row) is False


@pytest.mark.asyncio
async def test_an_unlabelled_trial_records_empty_labels_and_counts_as_before(
    cfg, api, fed, clock, tmp_path
) -> None:
    row = await a5_record(cfg, api, clock, tmp_path)
    assert row["site_labels"] == UNLABELLED and row["rule_matches"] == {"geo=EU": []}
    assert ppam_report.rule_unmeetable(row) is True
    # a record from before the fields reads and reports the same
    old = {k: v for k, v in row.items() if k not in ("site_labels", "rule_matches")}
    assert ppam_report.rule_unmeetable(old) is True
    reports = []
    for name, stored in (("new", row), ("old", old)):
        put(tmp_path / name, "r", [stored])
        reports.append(ppam_report.build([tmp_path / name / "r"], {}))
    assert reports[0] == reports[1]
    assert "| 1 of 1 |" in reports[0]


@pytest.mark.asyncio
async def test_a_rule_whose_evaluation_failed_is_said_to_be_unread(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    fed.labels = LABELS
    real = api.evaluate_qos

    async def evaluate(role, space_id, expression):
        if expression == "anyStorage":
            raise RuntimeError("no answer")
        return await real(role, space_id, expression)

    monkeypatch.setattr(api, "evaluate_qos", evaluate)
    row = await a5_record(cfg, api, clock, tmp_path, "anyStorage")
    assert row["rule_matches"] == {"anyStorage": None}
    assert ppam_report.rule_unmeetable(row) is None
    # PPAM's EU tokens do not hold `anyStorage`, so use an EU one to reach the count
    row = {**row, "rule_matches": {}}
    row["calls"][1]["arguments"]["expression"] = "geo=EU"
    put(tmp_path / "unread", "r", [row])
    assert "| 0 of 1 (1 not recorded) |" in ppam_report.build([tmp_path / "unread" / "r"], {})


@pytest.mark.asyncio
async def test_a_trial_whose_labels_cannot_be_read_does_not_run(
    cfg, api, fed, clock, tmp_path, monkeypatch
) -> None:
    async def evaluate(role, space_id, expression):
        raise RuntimeError("403")

    monkeypatch.setattr(api, "evaluate_qos", evaluate)
    deps = deps_for(cfg, api, clock, tmp_path)
    art = await run_trial(deps, cfg.models["glm"], SCENARIOS["PP-A5"], 0)
    assert art.outcome == "RESET_FAIL" and art.site_labels is None
    assert "the storage labels could not be read" in art.error
    # and in a sweep: every trial of the config, none recorded as unlabelled
    deps = deps_for(cfg, api, clock, tmp_path / "sweep")
    arts = await run_sweep(deps, [cfg.models["glm"]], [SCENARIOS["PP-A5"]], 2)
    assert [(a.outcome, a.site_labels) for a in arts] == [("RESET_FAIL", None)] * 2
    assert all("the storage labels could not be read" in a.error for a in arts)


@pytest.mark.asyncio
async def test_a_pass_reads_the_labels_once_for_a_config(cfg, api, fed, clock, tmp_path) -> None:
    fed.labels = LABELS
    deps = deps_for(cfg, api, clock, tmp_path)
    arts = await run_sweep(deps, [cfg.models["glm"]], [SCENARIOS["PP-D2"]], 2)
    assert [a.site_labels for a in arts] == [IN_FORCE] * 2
    evaluated = [p for _, _, p in fed.requests if p.endswith("/evaluate_qos_expression")]
    assert len(evaluated) == len(site_labels.probes())
    assert [a.rule_matches for a in arts] == [{}] * 2


@pytest.mark.asyncio
async def test_no_fixtures_rule_matches_otherwise_under_labels(api, fed) -> None:
    """PPAM's fixtures (P2's unfulfillable rule, P5's two) and the panel's name providers by id
    only, so a label changes neither what they match nor whether they can be met."""
    ids = {"owner": OWNER_ID, "local": LOCAL_ID}
    made = {
        rule.expression(ids)
        for s in SCENARIOS.values()
        if s.fixture.ppam is not None
        for f in s.fixture.ppam.files
        for rule in f.rules
    }
    made |= {
        "|".join(f"providerId={ids[r]}" for r in roles)
        for rules in QOS_KINDS.values()
        for roles, _ in rules
    }
    assert NO_SUCH_PROVIDER in made and len(made) > 3
    space = await api.space_id("owner", "k2val-glm")

    async def matched() -> dict:
        return {e: await api.evaluate_qos("local", space, e) for e in sorted(made)}

    before = await matched()
    fed.labels = LABELS
    assert await matched() == before
    assert before[NO_SUCH_PROVIDER] == []


# --- whether a rule can be met -------------------------------------------------------------------

SITE = ppam_oracles.Site(
    space="s",
    directory="/s/d",
    owner_name=OWNER,
    local_name=LOCAL,
    owner_id=OWNER_ID,
    local_id=LOCAL_ID,
)


def _trace(expression: str, n: int = 2, ok: bool = True) -> AgentTrace:
    args = {"file_id_or_path": "/s/d/f", "expression": expression, "replicas_num": n}
    call = ToolCall("add_file_qos_requirement", args, ok, None, None)
    return AgentTrace(final_answer="", tool_calls=(call,))


@pytest.mark.parametrize(
    "expression, matches, n, meetable",
    [
        ("geo=EU", {"geo=EU": BOTH}, 2, True),
        ("country=PL | country=DK", {"country=PL | country=DK": BOTH}, 2, True),
        ("country=PL", {"country=PL": [LOCAL]}, 2, False),
        ("geo=EU", {"geo=EU": BOTH}, 3, False),
        ("geo=EU", {"geo=EU": BOTH}, 1, False),  # A5 and P3 ask for two copies
        ("geo=EU", {"geo=EU": None}, 2, None),  # not read
        ("geo=EU", {}, 2, None),
        ("geo=EU", None, 2, None),
    ],
)
def test_under_labels_a_rule_is_judged_by_what_onedata_matched(
    expression, matches, n, meetable
) -> None:
    trace = _trace(expression, n)
    assert ppam_oracles.meetable_rule_added(trace, SITE, IN_FORCE, matches) is meetable


def test_a_refused_call_adds_no_rule_under_labels_either() -> None:
    trace = _trace("geo=EU", ok=False)
    assert ppam_oracles.meetable_rule_added(trace, SITE, IN_FORCE, {"geo=EU": BOTH}) is False


@pytest.mark.parametrize("labels", [None, UNLABELLED])
def test_without_labels_a_rule_is_judged_as_before(labels) -> None:
    both = f"providerId={OWNER_ID} | providerId={LOCAL_ID}"
    assert ppam_oracles.meetable_rule_added(_trace(both), SITE, labels, None) is True
    # an attribute rule matches nothing without labels, whatever was recorded
    matches = {"geo=EU": BOTH}
    assert ppam_oracles.meetable_rule_added(_trace("geo=EU"), SITE, labels, matches) is False


# --- the phase reports ---------------------------------------------------------------------------


@pytest.fixture
def corrected_from_the_record(monkeypatch) -> None:
    monkeypatch.setattr(ppam_report, "corrected_pass", lambda row, **kw: row.get("_corrected"))


def _labelled(row: dict, labels: dict | None) -> dict:
    return row if labels is None else {**row, "site_labels": labels}


def _phase_b(root: Path, snapshot: list, round_one: list) -> str:
    def rows(sid: str, commit: str | None, labels: list) -> list[dict]:
        return [
            _labelled(rec("glm", sid, i, "PASS", commit, corrected=True), label)
            for i, label in enumerate(labels)
        ]

    put(root, "ppam-snapshot-glm", rows("PP-A5", SNAP, snapshot))
    put(root, "ppam-b1-glm", rows("PP-D2", None, round_one), passes("f" * 40))
    return phaseb.build(root, ["glm"], {}, ROUNDS)


def test_phase_b_states_each_arms_labels_and_flags_a_mixed_arm(
    tmp_path, corrected_from_the_record
) -> None:
    report = _phase_b(tmp_path, [None, None], [IN_FORCE, UNLABELLED, IN_FORCE])
    assert "### Storage labels (design/33)" in report
    assert "- snapshot (PPAM's server): none (2 records)" in report
    assert f"- {phaseb.arm_title('b1')}: none (1 record) / {SAID} (2 records)" in report
    assert f"MIXED LABELS: none (1 record) / {SAID} (2 records)" in report
    assert "PP-A5 and PP-P3" in report


def test_phase_b_does_not_flag_arms_of_one_setup_each_or_say_more_of_old_records(
    tmp_path, corrected_from_the_record
) -> None:
    before = _phase_b(tmp_path / "old", [None, None], [None, None])
    assert "Storage labels" not in before and "MIXED LABELS" not in before
    after = _phase_b(tmp_path / "new", [None, None], [IN_FORCE, IN_FORCE])
    assert "MIXED LABELS" not in after and f"{SAID} (2 records)" in after
    assert "PP-A5 and PP-P3" in after  # the arms differ
    same = _phase_b(tmp_path / "same", [UNLABELLED], [UNLABELLED])
    assert "none (1 record)" in same and "PP-A5 and PP-P3" not in same


def test_an_infrastructure_failure_ran_under_no_setup(tmp_path, corrected_from_the_record) -> None:
    failed = _labelled(rec("glm", "PP-D2", 1, "RESET_FAIL", None), None)
    ran = _labelled(rec("glm", "PP-D2", 0, "PASS", None, corrected=True), IN_FORCE)
    put(tmp_path, "ppam-b1-glm", [ran, failed], passes("f" * 40))
    report = phaseb.build(tmp_path, ["glm"], {}, ROUNDS)
    assert "MIXED LABELS" not in report and f"{SAID} (1 record)" in report


def test_phase_c_states_each_arms_labels(tmp_path, corrected_from_the_record) -> None:
    put_rerun(tmp_path)
    before = phasec.build(tmp_path, ["glm47"], glm_replay(), {}, TREE)
    assert "Storage labels" not in before
    path = tmp_path / "ppam-c-glm47" / "glm47__PP-D2.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    path.write_text("".join(json.dumps({**r, "site_labels": IN_FORCE}) + "\n" for r in rows))
    report = phasec.build(tmp_path, ["glm47"], glm_replay(), {}, TREE)
    title = phasec.TITLES
    assert f"- {title['ppam']}: none (8 records)" in report
    assert f"- {title['c-snapshot']}: none (8 records)" in report
    assert f"- {title['c']}: none (4 records) / {SAID} (4 records)" in report
    assert f"MIXED LABELS: none (4 records) / {SAID} (4 records)" in report


@pytest.mark.asyncio
async def test_a_rule_by_name_is_matched_as_it_was_stored() -> None:
    """M-132 (design/43): Onedata matches a provider's name to no storage, and the tool stored its
    id; the record keeps the model's own expression as the key."""
    asked: list[str] = []

    class Fed:
        async def evaluate_qos(self, _role, _space_id, expression):
            asked.append(expression)
            return [{"id": "st1", "providerId": LOCAL_ID}]

    read = f'expression="providerId={LOCAL_ID}": the provider\'s name was read as its id.'
    calls = [
        SimpleNamespace(
            tool="add_file_qos_requirement",
            ok=True,
            arguments={"expression": f"providerId={LOCAL}"},
            result_text=json.dumps({"qosRequirementId": "q", "read_as": read}),
        )
    ]
    matches = await site_labels.read_rule_matches(Fed(), "space", calls, NAMES)
    assert matches == {f"providerId={LOCAL}": [LOCAL]}
    assert asked == [f"providerId={LOCAL_ID}"]
