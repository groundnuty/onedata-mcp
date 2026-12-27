"""Building a task's start state (design/53): the entries are the builder's, written through the
local site; here come the metadata, the second copies and the placement rules, each waited for, as
PPAM's fixtures are (`ppam_fixtures`, whose teardown this shares). A state that is not reached in
time is a FixtureError: a RESET_FAIL, never a model's."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from benchmark.k2val.fixtures import EntrySpec, FixtureSpec
from benchmark.k2val.tasks.model import Case

if TYPE_CHECKING:
    from benchmark.k2val.fixtures import BuiltFixture, FixtureBuilder

WRITER = "local"


def fixture_spec(case: Case) -> FixtureSpec:
    """The case's files and folders as the builder's entries (parents first)."""
    folders: dict[str, None] = {}
    for path in (*(f.path for f in case.files), *(f"{d}/" for d in case.folders)):
        parts = path.split("/")[:-1]
        for n in range(1, len(parts) + 1):
            folders.setdefault("/".join(parts[:n]))
    entries = [EntrySpec(d, "dir", writer=WRITER) for d in folders]
    entries += [EntrySpec(f.path, "file", f.content, writer=WRITER) for f in case.files]
    return FixtureSpec((), entries=tuple(entries), task=case)


async def build_task(builder: FixtureBuilder, fixture: BuiltFixture, case: Case) -> None:
    from benchmark.k2val import ppam_fixtures as pf

    fed = builder.fed
    ids = {site: await fed.provider_id(site) for site in ("owner", "local")}
    facts: dict[str, Any] = {
        "owner_id": ids["owner"],
        "local_id": ids["local"],
        "file_ids": {f"{fixture.dir_path}/{rel}": fid for rel, fid in fixture.entries.items()},
        "rules": {},
    }
    made: list[str] = []
    fixture.ppam_rules = made  # the teardown deletes them, and any on a nested entry
    fixture.ppam_facts = facts
    # the owner learns of what the local site wrote some seconds later (design/21)
    await pf._wait_owner_sees(fed, fixture, case)  # type: ignore[arg-type]
    for file in case.files:
        if file.metadata is not None:
            await fed.set_json_metadata(WRITER, fixture.entries[file.path], dict(file.metadata))
        if file.both_sites:
            tid = await fed.replicate("local", fixture.entries[file.path], ids["owner"])
            fixture.started.add(tid)
    for rule in case.rules:
        fid = fixture.dir_id if rule.on == "." else fixture.entries[rule.on]
        qid = await fed.add_qos("local", fid, rule.expression(ids), rule.replicas)
        made.append(qid)
        facts["rules"][qid] = {
            "path": rule.on,
            "expression": rule.expression(ids),
            "replicas": rule.replicas,
        }
    for file in case.files:
        fid = fixture.entries[file.path]
        if file.metadata is not None:
            want = dict(file.metadata)

            async def meta_set(fid: str = fid, want: dict = want) -> bool:
                return await fed.json_metadata("local", fid) == want

            await fed.wait_until(
                meta_set,
                timeout_s=pf.METADATA_TIMEOUT_S,
                what=f"the local provider reads the metadata set on {file.path}",
            )
        over = {
            qid
            for qid, r in facts["rules"].items()
            if r["path"] == "." or file.path == r["path"] or file.path.startswith(r["path"] + "/")
        }
        sites = {"owner", "local"} if file.both_sites else set()
        for rule in case.rules:
            if rule.on in {facts["rules"][q]["path"] for q in over} and rule.replicas >= len(
                rule.sites
            ):
                sites |= set(rule.sites)
        if not over and not sites:
            continue

        async def settled(fid: str = fid, over: set = over, sites: set = sites) -> bool:
            if set(await fed.qos_ids("local", fid, missing_ok=False)) != over:
                return False
            held = await pf._held(fed, fid, ids)
            return all(ids[s] in held for s in sites)

        await fed.wait_until(
            settled,
            timeout_s=pf.QOS_TIMEOUT_S,
            what=f"{file.path} is whole at {sorted(sites)} and under its {len(over)} rule(s)",
        )
    for qid in made:

        async def met(qid: str = qid) -> bool:
            return await fed.qos_status("local", qid) == "fulfilled"

        await fed.wait_until(met, timeout_s=pf.QOS_TIMEOUT_S, what="a rule of the task is met")
