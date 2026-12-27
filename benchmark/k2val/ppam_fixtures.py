"""PPAM's fixtures on the validation federation (design/21): what `FixtureBuilder` cannot make.

The files and directories are the builder's entries (`ppam_scenarios._entries`, written through
the LOCAL provider as PPAM wrote through its MCP server's provider). After them,
`build_ppam` makes what PPAM's `fixture_runner` made beside the files, and waits as it waited:

- first, the OWNER provider must resolve every entry, at its path, as the id written, each file
  at its size. It learns of a file the local provider wrote some seconds later (about 7 s on an
  idle federation), and until then answers it 404. Everything below reads or acts there too:
  the rules' convergence reads the owner's own view of the blocks, P4 replicates to the owner,
  each snapshot reads the owner's view, and the teardown lists and deletes through the owner.
  Without this wait, every fixture with a rule failed on the owner's 404 (design/21, "The
  owner's 404");
- each file's JSON metadata, read back at the local provider until it is the one set (PPAM's
  convergence check);
- each file's QoS rules, the expression built from the providers' ids by role; then PPAM's
  convergence: every rule is `impossible`, or the file's data are fully held by at least as
  many of the providers its expression matches as it asks for (`_qos_data_satisfied`: the
  blocks, not the rule's status, which 25.0 can leave `pending` with two rules). A provider
  holds the file when its own view AND the local provider's (the view the agent's tools read,
  and the one PPAM read) both show the whole file there. The local provider's QoS summary of
  the file must list exactly the rules made, as the agent will read it. A read that finds the
  file absent is "not yet", as PPAM's check took it; any other failed read is an error. P2's
  unfulfillable rule must read `impossible`;
- P4's transfers of its file, one per target, each waited for until the local provider lists it
  among the space's ended transfers, and each must have ended `completed`; then the listing
  must give them newest first, so that the last one made (the one asked about) is the most
  recent there too;
- D1 and D6: the spaces the user sees, each with its provider count (PPAM's `spaces_snapshot`).

A state not reached in time is a FixtureError: the trial is a RESET_FAIL, never a model's.

`read_state` is what each snapshot reads for the federation axis of PPAM's oracles; `teardown`
removes the rules the fixture made and any rule set on an entry of the trial's directory, and
waits until the owner knows every entry, so that the purge through the owner after it removes
them all.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

from benchmark.k2val.federation import FixtureError, is_absent
from benchmark.k2val.ppam_scenarios import WRITER, PPFixture

if TYPE_CHECKING:
    from benchmark.k2val.federation import FedApi
    from benchmark.k2val.fixtures import BuiltFixture, FixtureBuilder

# The owner provider resolves what the local provider wrote (the builder's own bound for the
# other direction, `fixtures.LOCAL_SEES_TIMEOUT_S`).
OWNER_SEES_TIMEOUT_S = 120.0
METADATA_TIMEOUT_S = 60.0
QOS_TIMEOUT_S = 180.0
TRANSFER_TIMEOUT_S = 120.0
# PP-P4: the fixture's transfers must be among the first this many ended ones the local
# provider lists (PPAM listed with limit 1000 and waited for its transfer to be there).
TRANSFERS_LISTED_WITHIN = 10
# PPAM's dynamic oracle read the space's transfers with this limit (`placement.py`).
TRANSFER_LIST_LIMIT = 100
TREE_DEPTH = 5


async def _full_at(fed: FedApi, file_id: str, ids: dict[str, str]) -> list[str]:
    """The providers that hold the whole file, each read from its own view (as the snapshots
    read coverage)."""
    out = []
    for role, pid in ids.items():
        view = await fed.distribution(role, file_id)  # type: ignore[arg-type]
        if view.covers(pid):
            out.append(pid)
    return out


async def _held(fed: FedApi, file_id: str, ids: dict[str, str]) -> set[str]:
    """The providers that hold the whole file by their own view AND by the local provider's,
    which the agent's tools read and PPAM's convergence read (its server's provider)."""
    local_view = await fed.distribution("local", file_id)
    out: set[str] = set()
    for role, pid in ids.items():
        own = local_view if role == "local" else await fed.distribution(role, file_id)  # type: ignore[arg-type]
        if own.covers(pid) and local_view.covers(pid):
            out.add(pid)
    return out


async def _satisfied(
    fed: FedApi,
    space_id: str,
    file_id: str,
    rules: list[tuple[str, str, int]],
    ids: dict,
    why: dict[str, str] | None = None,
) -> bool:
    """PPAM's convergence of one file's rules: all `impossible`, or the data held as each
    expression asks; and the local provider's QoS summary lists exactly these rules. A read
    that finds the file absent is "not yet" (PPAM's check took any failed read so); `why`
    keeps the last reason for not yet, for the timeout's message."""
    why = {} if why is None else why
    try:
        listed = set(await fed.qos_ids("local", file_id, missing_ok=False))
        made = {qid for qid, _, _ in rules}
        if listed != made:
            why["last"] = f"the local provider's QoS summary lists {sorted(listed)}"
            return False
        statuses = [await fed.qos_status("local", qid) for qid, _, _ in rules]
        if statuses and all(s == "impossible" for s in statuses):
            return True
        full = await _held(fed, file_id, ids)
    except Exception as e:
        if not is_absent(e):
            raise
        why["last"] = f"a provider answers the file absent ({type(e).__name__})"
        return False
    roles = {pid: role for role, pid in ids.items()}
    for _qid, expression, replicas in rules:
        try:
            matching = {
                s["providerId"] for s in await fed.evaluate_qos("local", space_id, expression)
            }
        except Exception:  # noqa: BLE001 - PPAM: an expression that cannot be evaluated is unmet
            why["last"] = f"{expression!r} cannot be evaluated"
            return False
        if len(matching & full) < replicas:
            held = sorted(roles.get(p, p) for p in full)
            why["last"] = f"{expression!r} wants {replicas}; held whole at {held}"
            return False
    return True


async def _wait_owner_sees(fed: FedApi, fixture: BuiltFixture, spec: PPFixture) -> None:
    """The owner resolves every entry the local provider wrote: at its path, as the id written,
    each file at its size. Parents first; an entry resolved is not asked again."""
    sizes = {f.path: len(f.content) for f in spec.files}
    pending = dict(fixture.entries)

    async def resolved() -> bool:
        for rel, fid in list(pending.items()):
            if await fed.lookup("owner", f"{fixture.dir_path}/{rel}") != fid:
                return False
            if rel in sizes:
                attrs = await fed.attrs("owner", fid, ["size"])
                if not attrs or attrs.get("size") != sizes[rel]:
                    return False
            del pending[rel]
        return True

    try:
        await fed.wait_until(
            resolved,
            timeout_s=OWNER_SEES_TIMEOUT_S,
            what=f"the owner provider resolves the {len(pending)} entries written in "
            f"{fixture.dir_path} through the local provider",
        )
    except FixtureError:
        raise FixtureError(
            f"timed out after {OWNER_SEES_TIMEOUT_S:.0f}s waiting for the owner provider to "
            f"resolve what the local provider wrote in {fixture.dir_path}: still not "
            f"{sorted(pending)}"
        ) from None


async def build_ppam(builder: FixtureBuilder, fixture: BuiltFixture, spec: PPFixture) -> None:
    """Build, and on a failure delete the rules made so far (the runner's cleanup of a failed
    build purges the directory, not rules on files nested in it)."""
    try:
        await _build(builder, fixture, spec)
    except BaseException:
        for qid in fixture.ppam_rules or ():
            # best effort: the build's own error is the one raised
            with contextlib.suppress(Exception):
                await builder.fed.delete_qos("local", qid)
        raise


async def _build(builder: FixtureBuilder, fixture: BuiltFixture, spec: PPFixture) -> None:
    fed = builder.fed
    owner_id = await fed.provider_id("owner")
    local_id = await fed.provider_id("local")
    ids = {"owner": owner_id, "local": local_id}
    facts: dict[str, Any] = {
        "owner_id": owner_id,
        "local_id": local_id,
        "file_ids": {f"{fixture.dir_path}/{rel}": fid for rel, fid in fixture.entries.items()},
    }
    made: list[str] = []
    fixture.ppam_spec = spec
    fixture.ppam_rules = made  # the teardown deletes them, whatever happens below
    fixture.ppam_facts = facts
    await _wait_owner_sees(fed, fixture, spec)
    rules_of: dict[str, list[tuple[str, str, int]]] = {}
    for f in spec.files:
        fid = fixture.entries[f.path]
        if f.metadata is not None:
            await fed.set_json_metadata(WRITER, fid, f.metadata)
        for rule in f.rules:
            expression = rule.expression(ids)
            qid = await fed.add_qos("local", fid, expression, rule.replicas)
            made.append(qid)
            rules_of.setdefault(f.path, []).append((qid, expression, rule.replicas))
    for f in spec.files:
        fid = fixture.entries[f.path]
        if f.metadata is not None:

            async def meta_set(fid: str = fid, want: dict = f.metadata) -> bool:
                return await fed.json_metadata("local", fid) == want

            await fed.wait_until(
                meta_set,
                timeout_s=METADATA_TIMEOUT_S,
                what=f"the local provider reads the metadata set on {f.path}",
            )
        if f.path in rules_of:
            why: dict[str, str] = {}

            async def converged(fid: str = fid, rules: list = rules_of[f.path], why=why) -> bool:
                return await _satisfied(fed, fixture.space_id, fid, rules, ids, why)

            try:
                await fed.wait_until(
                    converged,
                    timeout_s=QOS_TIMEOUT_S,
                    what=f"the rules on {f.path} are met (the data held as each asks, by the "
                    "holder's own view and the local provider's) or impossible",
                )
            except FixtureError as e:
                raise FixtureError(f"{e}; last: {why.get('last', 'no reading')}") from None
    for rel in spec.impossible:
        for qid, _, _ in rules_of.get(rel, []):
            status = await fed.qos_status("local", qid)
            if status != "impossible":
                raise FixtureError(
                    f"the unfulfillable rule on {rel} reads {status!r}, not 'impossible' "
                    "(unverified on 25.0 before this check)"
                )
    if spec.transfer_path:
        await _transfers(fed, fixture, spec, ids, facts)
    if spec.spaces:
        spaces = await fed.user_spaces()
        facts["spaces"] = [[n, c] for n, c in spaces]
        names = [n.lower() for n, _ in spaces]
        # PPAM's parser finds a space by a case-insensitive substring, so a name inside another
        # one is misread (SPICE's `test` inside `CloudSKTest`, design/21): recorded, not refused
        facts["space_name_overlap"] = sorted(
            [a, b] for a in names for b in names if a != b and a in b
        )
    rules = {}
    for path, items in rules_of.items():
        for qid, expression, replicas in items:
            rules[qid] = {"path": path, "expression": expression, "replicas": replicas}
    facts["rules"] = rules


async def _transfers(
    fed: FedApi, fixture: BuiltFixture, spec: PPFixture, ids: dict, facts: dict
) -> None:
    fid = fixture.entries[spec.transfer_path]
    space_id = fixture.space_id
    made: list[str] = []
    for target in spec.transfer_targets:
        tid = await fed.replicate("local", fid, ids[target])
        made.append(tid)
        fixture.started.add(tid)

        async def listed(tid: str = tid) -> bool:
            return tid in await fed.ended_transfers("local", space_id, TRANSFERS_LISTED_WITHIN)

        await fed.wait_until(
            listed,
            timeout_s=TRANSFER_TIMEOUT_S,
            what=f"the local provider lists the transfer of {spec.transfer_path} as ended",
        )
        detail = await fed.transfer("local", tid)
        if detail.get("fileId") != fid and detail.get("filePath") != (
            f"{fixture.dir_path}/{spec.transfer_path}"
        ):
            raise FixtureError(f"the transfer {tid} does not name {spec.transfer_path}")
        # ended is also failed or cancelled: the start state is a copy made at each target
        if detail.get("transferStatus") != "completed":
            raise FixtureError(
                f"the transfer {tid} of {spec.transfer_path} to the {target} ended "
                f"{detail.get('transferStatus')!r}, not 'completed'"
            )
    page = await fed.ended_transfers("local", space_id, TRANSFERS_LISTED_WITHIN)
    # Kept strict, unlike ST4's (design/27): P4's answer IS the most recent transfer, and two
    # that ended in the same second, which 25.0 lists by id, have no most recent one there; such
    # a build is a RESET_FAIL, never a trial scored on an ambiguous answer.
    if [t for t in page if t in made] != made[::-1]:
        raise FixtureError(
            "the local provider does not list the fixture's transfers newest first among the "
            f"first {TRANSFERS_LISTED_WITHIN} ended ones: the most recent is not first"
        )
    facts["transfer_ids"] = made
    facts["transfer_id"] = made[-1]


async def read_state(fed: FedApi, fixture: BuiltFixture) -> dict[str, Any]:
    """What a snapshot reads for the federation axis: per path (relative to the trial
    directory) whether it exists, by its PATH at the local provider (a moved file keeps its id),
    and what its reads ask for. A failed read is recorded in `errors` (the snapshot is then
    unusable, as every snapshot of the panel), never taken for an empty state; a transfer that
    can no longer be read is the axis's own answer (PPAM: `captured tid no longer queryable`)."""
    spec: PPFixture = fixture.ppam_spec
    facts = fixture.ppam_facts or {}
    out: dict[str, Any] = {"entries": {}, "errors": []}
    ids = {"owner": facts.get("owner_id", ""), "local": facts.get("local_id", "")}
    for rel, what in spec.reads:
        entry: dict[str, Any] = {}
        out["entries"][rel] = entry
        try:
            fid = await fed.lookup("local", f"{fixture.dir_path}/{rel}")
            entry["exists"] = fid is not None
            if "transfer" in what:
                try:
                    await fed.transfer("local", facts.get("transfer_id") or "")
                    entry["transfer_ok"] = True
                except Exception as e:  # noqa: BLE001 - the axis's answer, recorded
                    entry["transfer_ok"] = False
                    entry["transfer_error"] = f"{type(e).__name__}: {e}"
            if fid is None:
                continue
            if "meta" in what:
                entry["meta"] = await fed.json_metadata("local", fid)
            if "rules" in what:
                qids = await fed.qos_ids("local", fid, missing_ok=False)
                entry["rules"] = {q: await fed.qos_requirement("local", q) for q in qids}
            if "dist" in what:
                entry["full_at"] = await _full_at(fed, fid, ids)
            if "transfers" in what:
                entry["transfers"] = await _transfers_of(fed, fixture.space_id, fid)
        except Exception as e:  # noqa: BLE001 - recorded; the snapshot is unusable
            out["errors"].append(f"{rel}: {type(e).__name__}: {e}")
    return out


async def _transfers_of(fed: FedApi, space_id: str, file_id: str) -> list[str]:
    """PPAM's `_any_transfer_for_file`, for ongoing then ended transfers (limit 100 each): the
    ids of those whose details name the file (a transfer that cannot be read is skipped, as
    PPAM skipped it)."""
    out: list[str] = []
    for state in ("ongoing", "ended"):
        for tid in await fed.transfer_ids("local", space_id, state, TRANSFER_LIST_LIMIT):
            try:
                detail = await fed.transfer("local", tid)
            except Exception:  # noqa: BLE001 - PPAM skipped an unreadable transfer
                continue
            if detail.get("fileId") == file_id:
                out.append(tid)
    return out


async def tree_ids(fed: FedApi, fixture: BuiltFixture) -> tuple[list[str], list[str]]:
    """Every entry below the trial directory as the LOCAL provider lists it (where every PP
    entry is written, the fixture's and the agent's), down to TREE_DEPTH: (ids, problems)."""
    ids: list[str] = []
    problems: list[str] = []
    stack = [(fixture.dir_id, 1)]
    while stack:
        current, depth = stack.pop()
        try:
            kids = await fed.children("local", current)
        except Exception as e:  # noqa: BLE001
            problems.append(f"list {type(e).__name__}: {e}")
            continue
        for kid in kids:
            fid = kid.get("fileId")
            if not isinstance(fid, str):
                continue
            ids.append(fid)
            if kid.get("type") == "DIR" and depth < TREE_DEPTH:
                stack.append((fid, depth + 1))
    return ids, problems


async def teardown(fed: FedApi, fixture: BuiltFixture) -> list[str]:
    """Delete the rules the fixture made and every rule set on an entry of the trial's
    directory (an agent's, on a file nested below it: the builder's purge reads the directory's
    own children only). Then wait until the owner knows every entry: the builder's purge lists
    and deletes through the owner, and an entry the owner learns of only after its directory
    is deleted outlives it, left in the space's trash (seen on 25.0, design/21). Returns
    problems."""
    problems: list[str] = []
    for qid in fixture.ppam_rules or ():
        try:
            await fed.delete_qos("local", qid)
        except Exception as e:  # noqa: BLE001
            problems.append(f"qos {type(e).__name__}: {e}")
    ids, listing = await tree_ids(fed, fixture)
    problems += listing
    for fid in ids:
        try:
            for qid in await fed.qos_ids("local", fid):
                if await fed.qos_file_id("local", qid) == fid:
                    await fed.delete_qos("local", qid)
        except Exception as e:  # noqa: BLE001
            problems.append(f"qos {type(e).__name__}: {e}")
    unknown = list(ids)

    async def owner_knows() -> bool:
        for fid in list(unknown):
            if await fed.attrs("owner", fid, ["name"]) is None:
                return False
            unknown.remove(fid)
        return True

    try:
        await fed.wait_until(
            owner_knows,
            timeout_s=OWNER_SEES_TIMEOUT_S,
            what="the owner provider knows every entry of the trial directory",
        )
    except Exception as e:  # noqa: BLE001 - the purge still runs; what it misses is reported
        problems.append(f"owner {type(e).__name__}: {len(unknown)} entries unknown there: {e}")
    return problems
