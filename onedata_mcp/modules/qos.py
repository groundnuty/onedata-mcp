"""MCP tool registration for QoS operations."""

import asyncio
import re
from typing import Any, Optional

from fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from onedata_mcp.api.qos import (
    add_qos_requirement,
    get_file_qos_summary,
    get_qos_requirement,
    refuse_replicas_operand,
    remove_qos_requirement,
)
from onedata_mcp.api.spaces import provider_name
from onedata_mcp.copied_ids import (
    QOS_ID_READ_AS,
    reads_file_id,
    requirement_begun,
    requirement_meant,
    writes_file_id,
)
from onedata_mcp.modules.files import _resolve_with_mcp_root
from onedata_mcp.utils import OnedataApiError

_MET_SHOWN_MAX = 3  # requirements that `_fulfilled_note` names


def _no_requirement_meaning(status: Any) -> str:
    """What a summary with an empty `requirements` says. It names no tool: the one that shows
    where a file's data are may not be offered alongside this one."""
    shown = status if isinstance(status, str) and status else "fulfilled"
    return (
        "No QoS requirement applies to this file (inherited ones included); "
        f"'{shown}' here says nothing about where its data are."
    )


# An expression that is one provider and nothing else, in the parentheses Onedata puts around it
_ONE_PROVIDER = re.compile(r"\(*\s*providerId\s*=\s*([\w-]+)\s*\)*")


async def _site_of_the_only_rule(requirements: dict[str, dict[str, Any]]) -> dict[str, str]:
    """`asks_for_a_copy_at`: the provider's name, where the only requirement is for one provider
    (M-155). With its id alone Gemma E4B could not tell whether the rule keeps the file at the
    user's own site. One request, for the names; nothing when there is no such name. It comes after
    the map: in the first sentence it cost LFM3 files of "those that need one copy"."""
    if len(requirements) != 1:
        return {}
    [rule] = requirements.values()
    one = _ONE_PROVIDER.fullmatch(str(rule.get("expression")))
    name = await provider_name(one[1]) if one else None
    return {"asks_for_a_copy_at": name} if name else {}


def _expressions(requirements: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    """`expressions`: the requirements' expressions once more, in one list before the map (M-154).
    Between a requirement's other ids, Ministral cut every provider's id before its ending `ch….`
    when it reported the rules. Nothing when one is not known: the list would look complete."""
    listed = [rule.get("expression") for rule in requirements.values()]
    if not listed or not all(isinstance(expression, str) for expression in listed):
        return {}
    return {"expressions": listed}


def _copies_asked(requirements: dict[str, dict[str, Any]]) -> dict[str, str]:
    """`summary`: how many copies the requirements ask for, in a sentence before them (M-136).
    A model left a file out of "those that need one copy" with the number three levels down.
    No total: two requirements may be met by the same copy. Nothing when a number is not known."""
    asked = [rule.get("replicas_num") for rule in requirements.values()]
    if not asked or not all(isinstance(copies, int) for copies in asked):
        return {}
    least, most, count = min(asked), max(asked), len(asked)
    copies = "1 copy" if most == 1 else f"{most} copies"
    if count == 1:
        return {"summary": f"The one requirement on it asks for {copies}."}
    if least == most:
        return {"summary": f"Each of the {count} requirements on it asks for {copies}."}
    return {"summary": f"The {count} requirements on it ask for {least} to {most} copies each."}


def _impossible_note(impossible: int, listed: int) -> str:
    """What a summary says of the requirements it lists as `impossible` (M-119). 25.0 keeps one
    impossible until the space's storages change, and the file's own status with it, whatever
    other requirement is added. It names no tool and gives no expression or operator (M-118)."""
    count = "The requirement is"
    if listed > 1:
        verb = "is" if impossible == 1 else "are"
        count = f"{impossible} of the {listed} requirements {verb}"
    one = impossible == 1
    return (
        f"{count} impossible: {'' if one else 'for each, '}too few of the space's storages match "
        "its expression for the copies it asks for. Waiting does not change this. A different "
        f"requirement is evaluated on its own; {'this one stays' if one else 'these stay'} "
        "impossible, and so does the file's status, until the space's storages change or "
        f"{'it is' if one else 'they are'} removed."
    )


def _fulfilled_note(requirements: dict[str, dict[str, Any]], impossible: int) -> str | None:
    """Which requirements are met, for a summary that also lists impossible ones (M-128): the
    file's own status is then `impossible`, and Bielik added a rule that was met 11 times more.
    None unless one of them asks for as many copies as every impossible one: told first that one
    copy is in place, models that were asked for two stopped there (design/41)."""
    rules = [(rule.get("replicas_num"), qid, rule) for qid, rule in requirements.items()]
    met = [r for r in rules if r[2]["status"] == "fulfilled" and r[0] and r[2].get("expression")]
    met.sort(key=lambda r: -r[0])
    asked = [copies for copies, _, rule in rules if rule["status"] == "impossible"]
    if not met or None in asked or met[0][0] < max(asked):
        return None
    shown = []
    for copies, qos_id, rule in met[:_MET_SHOWN_MAX]:
        expression = rule["expression"]
        if re.fullmatch(r"\([^()]*\)", expression):
            expression = expression[1:-1]  # 25.0 prints `(a|b)`
        shown.append(f"{qos_id} ({expression}, {copies} {'copy' if copies == 1 else 'copies'})")
    more = f", and {len(met) - len(shown)} more" if len(met) > len(shown) else ""
    others = "requirement does" if impossible == 1 else "requirements do"
    return f"Fulfilled: {', '.join(shown)}{more}. The impossible {others} not undo that."


def register_module(mcp: FastMCP) -> None:
    """Register Onedata QoS tools with the MCP server."""

    @mcp.tool(name="get_file_qos_summary", annotations=ToolAnnotations(readOnlyHint=True))
    @reads_file_id("file_id_or_path")
    async def mcp_get_file_qos_summary(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """Return the placement rules (QoS requirements) of a file or directory: which
        rules keep copies of it at which providers, and whether each is met.

        Includes inherited requirements (from ancestor directories) and
        per-requirement status. Status: 'pending', 'fulfilled', 'impossible'.

        ## Per-rule detail enrichment

        The Oneprovider REST returns `requirements` as a flat
        `{qosId: status}` mapping. To answer common questions like
        "which files require only 1 replica?" the agent would need
        to follow up with a `get_qos_requirement` call per rule. This
        wrapper fetches each rule's detail in parallel and embeds it
        inline, so the response shape becomes:

            {
              "status": "fulfilled",
              "requirements": {
                "<qosId>": {
                  "status": "fulfilled",
                  "expression": "providerId=...",
                  "replicas_num": 2,
                  ...
                },
                ...
              }
            }

        The original
        flat shape is preserved as `requirements_flat` for callers that
        depend on it.
        """
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        summary = await get_file_qos_summary(file_id_or_path, copied_id=True)
        flat = summary.get("requirements")
        if isinstance(flat, dict) and not flat:
            # SF2 (design/16): a status with nothing behind it was read as "stored here".
            return {**summary, "meaning": _no_requirement_meaning(summary.get("status"))}
        if not isinstance(flat, dict) or not flat:
            return summary

        # Fetch per-rule detail in parallel; tolerate per-rule failure
        # so a single missing rule doesn't break the whole response.
        async def _fetch(qid: str) -> tuple[str, dict[str, Any] | None]:
            try:
                return qid, await get_qos_requirement(qid)
            except Exception:  # noqa: BLE001 — best-effort enrichment
                return qid, None

        details = await asyncio.gather(*[_fetch(qid) for qid in flat])

        enriched: dict[str, Any] = {}
        for qid, status in flat.items():
            base: dict[str, Any] = {"status": status}
            for d_qid, detail in details:
                if d_qid == qid and isinstance(detail, dict):
                    # Merge detail keys we care about for benchmark
                    # use cases (expression, replicas_num, fulfilled).
                    for k in ("expression", "replicas_num", "fulfilled", "qosRequirementId"):
                        if k in detail:
                            base[k] = detail[k]
                    # Onedata 25.0 names it replicasNum; the description promises replicas_num.
                    if "replicas_num" not in base and "replicasNum" in detail:
                        base["replicas_num"] = detail["replicasNum"]
            enriched[qid] = base
        out = {**_copies_asked(enriched), **_expressions(enriched), **summary}
        out["requirements"] = enriched
        out["requirements_flat"] = flat
        out |= await _site_of_the_only_rule(enriched)
        impossible = sum(1 for status in flat.values() if status == "impossible")
        if impossible:
            note = _impossible_note(impossible, len(flat))
            if met := _fulfilled_note(enriched, impossible):
                # First, before `summary` too: Bielik added a rule that was met again until its
                # context ended, and at any other place it passed over this (M-128).
                return {"note": f"{met} {note}", **out}
            out["note"] = note
        return out

    @mcp.tool(name="add_file_qos_requirement", annotations=ToolAnnotations(destructiveHint=True))
    @writes_file_id("file_id_or_path")
    async def mcp_add_file_qos_requirement(
        file_id_or_path: str = Field(
            description="File id or path of the file or directory to attach the requirement to"
        ),
        expression: str = Field(
            description=(
                "Onedata QoS expression. Operands depend on what attributes "
                "the federation operator has assigned to storages. Two "
                "ALWAYS-SAFE implicit operands: 'providerId=<id>', where a "
                "provider's name may stand for its id, and 'storageId=<id>'. "
                "Admin-set string attributes (e.g. "
                "country=PL, type=ssd, geo=EU) ONLY work if a federation "
                "admin has tagged the storages: check which providers "
                "support the space (its providers listing shows them), and "
                "the specific federation's docs for any admin-attributed tags. "
                "Operators: '&' (AND), '|' (OR), '\\\\' (exclusion). "
                "USE SINGLE EQUALS '=' (NOT '=='). "
                "Avoid 'cloud=...', 'region=...', 'zone=...' unless verified "
                "— these are common-but-fictional operand names."
            )
        ),
        replicas_num: int = Field(
            default=1,
            ge=1,
            description="Target replica count (>= 1). The system will replicate "
            "the file until this many copies satisfy the expression.",
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """Add a new QoS requirement; returns its ID and, unless the answer
        says it cannot be met, its status as read once it is no longer
        pending or after at most 30 s.

        Replication is asynchronous: poll the file's QoS summary or the
        space's transfers to observe materialisation.
        """
        try:
            file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        except ValueError:
            refuse_replicas_operand(expression)  # M-124: said before what is wrong with the path
            raise
        return await add_qos_requirement(
            file_id_or_path,
            expression,
            replicas_num=replicas_num,
            check_providers=True,
            copied_id=True,
            state_unmet=True,  # M-93: a rule the space's storages cannot meet is said so
            report_status=True,  # M-99: the server reads the new rule's status, not the model
            look=True,  # M-173: after a lost answer, the server looks whether the rule is there
        )

    @mcp.tool(name="get_qos_requirement", annotations=ToolAnnotations(readOnlyHint=True))
    async def mcp_get_qos_requirement(
        qos_id: str = Field(description="QoS requirement id"),
    ) -> dict[str, Any]:
        """Get detail for a single QoS requirement by its id."""
        # The id is a model's copy: an id cut short, which no requirement has, is said so (M-108).
        try:
            return await get_qos_requirement(qos_id, copied_id=True)
        except OnedataApiError as error:
            begun = await requirement_begun(qos_id, error)  # M-145: its ending alone is missing
            if begun is None:
                raise
        whole, detail = begun
        return {**detail, "read_as": QOS_ID_READ_AS.format(id=whole)}

    @mcp.tool(name="remove_qos_requirement", annotations=ToolAnnotations(destructiveHint=True))
    async def mcp_remove_qos_requirement(
        qos_id: str = Field(description="QoS requirement id"),
    ) -> None:
        """Remove a QoS requirement by id. Returns nothing on success.
        Does not roll back already-replicated data. A requirement listed for a file
        may be set on one of its parent directories: removing it removes it for every
        file under that directory."""
        try:
            await remove_qos_requirement(qos_id, look=True)
        except OnedataApiError as error:
            begun = await requirement_begun(qos_id, error)  # M-145: named, never removed
            if begun is None:
                raise
            raise ValueError(requirement_meant(*begun)) from error
