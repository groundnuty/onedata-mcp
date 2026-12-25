"""The storages' QoS labels in force when a trial ran, as its record holds them (design/33).

A user's token reads no storage's parameters in 25.0: REST only evaluates an expression
(`POST /spaces/{sid}/evaluate_qos_expression`). So the labels in force are read as the sites whose
storages each probed `key=value` matches, and what a rule the model added could be met on is
Onedata's own evaluation of its expression. Neither is rebuilt here, or taken from the layout.

A record without `site_labels` is from before them: it ran without labels.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

from benchmark.valfed import valfed

# PPAM's attribute tokens (its oracle's EU_TOKENS), asked about beside the layout's labels
PPAM_ATTRIBUTES = ("country=PL", "country=SK", "country=AT", "country=DE", "geo=EU")


def probes() -> tuple[str, ...]:
    """Every `key=value` a pass asks the federation about."""
    return tuple(dict.fromkeys([*valfed.label_expressions(), *PPAM_ATTRIBUTES]))


# `read_as` of `add_file_qos_requirement`'s answer: the tool takes a provider's name in
# `providerId=` (M-132, design/43) and quotes around a value (M-152, design/47), and says the
# expression it stored (a test pins the two together).
_READ_AS = re.compile(
    r'expression="(.*)"(?:, replicas_num=\d+)?: '
    r"the (?:providers?'s? names? |quotes around a value )"
)


def stored_expression(expression: str, answer: str | None) -> str:
    """The expression a rule was stored with: the one its call's answer gives when the tool did
    not store it as it was given, else the call's own."""
    try:
        body = json.loads(answer or "")
    except ValueError:
        return expression
    read = body.get("read_as") if isinstance(body, dict) else None
    found = _READ_AS.match(read) if isinstance(read, str) else None
    return found[1] if found else expression


async def _matching(fed: Any, space_id: str, expression: str, names: Mapping) -> list[str]:
    """The site of each storage of the space that the expression matches."""
    found = await fed.evaluate_qos("local", space_id, expression)
    return sorted(names.get(s["providerId"], s["providerId"]) for s in found)


async def read_labels(fed: Any, space_id: str, names: Mapping) -> dict[str, list[str]]:
    """Each probe -> the sites it matches in the space (`names`: provider id -> site). All empty
    when the storages carry no label. A read that fails raises: it is never "no labels"."""
    return {probe: await _matching(fed, space_id, probe, names) for probe in probes()}


async def read_rule_matches(
    fed: Any, space_id: str, calls: Iterable[Any], names: Mapping
) -> dict[str, list[str] | None]:
    """For the expression of each successful `add_file_qos_requirement` among the calls, the
    sites of the storages it matches in the space (as the rule was stored: `stored_expression`),
    or None when the federation did not say."""
    out: dict[str, list[str] | None] = {}
    for call in calls:
        expression = (call.arguments or {}).get("expression")
        if not (call.tool == "add_file_qos_requirement" and call.ok):
            continue
        if not isinstance(expression, str) or expression in out:
            continue
        try:
            stored = stored_expression(expression, call.result_text)
            out[expression] = await _matching(fed, space_id, stored, names)
        except Exception:  # noqa: BLE001 - unread is said as such; the trial stands
            out[expression] = None
    return out


def labelled(labels: Mapping | None) -> bool:
    """Whether any storage carried a label (a record's `site_labels`; None: from before)."""
    return bool(labels) and any(labels.values())


def describe(labels: Mapping | None) -> str:
    """A record's labels by site, for a report: "none", or "<site>: k=v, k=v; <site>: ..."."""
    if not labelled(labels):
        return "none"
    by_site: dict[str, list[str]] = {}
    for expression, sites in labels.items():
        for site in sites:
            by_site.setdefault(site, []).append(expression)
    return "; ".join(f"{site}: {', '.join(sorted(has))}" for site, has in sorted(by_site.items()))
