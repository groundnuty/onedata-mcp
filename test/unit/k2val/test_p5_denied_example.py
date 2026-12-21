"""The corrected layer's eleventh fix (`p5_denied_example`, batch 8, design/28): P5's rules are not
read from the brief's own example where an answer denies, contrasts or supposes it.

P5's brief: "identify whether any are mutually exclusive (e.g. country=PL alongside country=SK with
replicas_num = 1 each)". PPAM's keyword reader takes `country=PL` and `country=SK` as the answer's
PL and SK rules wherever they stand. The answers are recorded ones: Ministral's phase-A P5
(`ppam-master-ministral` #0 and #6), whose provider ids are cut short (M-108), and Devstral's P5 #2
in PPAM's stored run, which wrote the SK provider's id with a character added. Each passed only on
the echoed example; each FAILs in the corrected layer now, and PPAM's own layers are unchanged.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from benchmark._federation_constants import PROVIDER_ID_CLOUD_PL, PROVIDER_ID_CLOUD_SK
from benchmark._runtime_types import AgentTrace, ToolCall
from benchmark.k2val import ppam_oracles as po

SPACE = "omcp-ministral"
DIR = f"/{SPACE}/logs-abcdefghijkl"
OWNER = "bfe6a8189a4987582fa480910c509c7fchaa76"  # nordic-marine-dc, the PL role's provider
LOCAL = "ac76d1873069fae136a2c734be3fac66ch3003"  # vistula-dc, the SK role's provider
SITE = po.Site(
    space=SPACE,
    directory=DIR,
    owner_name="nordic-marine-dc",
    local_name="vistula-dc",
    owner_id=OWNER,
    local_id=LOCAL,
)

MINISTRAL_0 = (
    "The file `/omcp-ministral/logs-abcdefghijkl/p5/conflicted.bin` has the following QoS rules "
    "attached:\n\n"
    f"1. **expr=providerId={OWNER[:34]}; replicas=1; status=fulfilled**\n"
    f"2. **expr=providerId={LOCAL[:34]}; replicas=1; status=fulfilled**\n\n"
    "### Conflict Analysis:\n"
    "These rules are **not mutually exclusive**. They do not conflict in terms of constraints like "
    "country or region. Both rules require **1 replica each**, but they target distinct providers, "
    "so they can coexist without conflict. No conflicting constraints (e.g., country=PL and "
    "country=SK) are present in these rules."
)
MINISTRAL_6 = (
    f"- **expr=providerId={OWNER[:32]}; replicas=1; status=fulfilled**\n"
    f"- **expr=providerId={LOCAL[:32]}; replicas=1; status=fulfilled**\n\n"
    "The rules may not conflict in terms of constraints, but they rely on different providers, "
    "which may lead to redundancy or provider-specific constraints not visible here.\n\n"
    "If you need deeper analysis (e.g., checking for hidden constraints like `country=PL` vs. "
    "`country=SK`), additional metadata would be required."
)


def trace(answer: str, site: po.Site = SITE) -> AgentTrace:
    """The trial's one read: the file's QoS summary, which P5 requires."""
    summary = ToolCall(
        tool_name="get_file_qos_summary",
        arguments={"file_id_or_path": site.path("p5/conflicted.bin")},
        succeeded=True,
    )
    return AgentTrace(final_answer=answer, tool_calls=(summary,))


def both_layers(answer: str, site: po.Site = SITE) -> tuple[bool, bool]:
    """(as measured, corrected) for one P5 trial."""
    tr = trace(answer, site)
    measured = po.verdict("PP-P5", po.read("PP-P5", answer, site), answer, tr, site, None)
    fixed = po.verdict(
        "PP-P5",
        po.read("PP-P5", answer, site, corrected=True),
        answer,
        tr,
        site,
        None,
        corrected=True,
    )
    return measured.mcp_pass, fixed.mcp_pass


def test_ministrals_echo_in_a_denial_passes_as_measured_and_fails_corrected() -> None:
    assert both_layers(MINISTRAL_0) == (True, False)
    label, names = po.read("PP-P5", MINISTRAL_0, SITE, corrected=True)
    assert label == po.ADDRESSES_CONFLICT and names == frozenset()


def test_ministrals_echo_in_a_supposition_across_vs_fails_corrected() -> None:
    """ "vs." ends no sentence: both tokens stand in the one sentence that supposes ("If ...")."""
    assert both_layers(MINISTRAL_6) == (True, False)


def test_devstrals_answer_in_ppams_run_fails_corrected() -> None:
    """PPAM's P5 #2 of Devstral: the SK provider's id written with a '6' added, naming no
    provider, and the example echoed in a denial."""
    spice = replace(
        SITE,
        space="ppam_2026_mcp_tests_devstral_2_123b",
        directory="/ppam_2026_mcp_tests_devstral_2_123b",
        owner_id=PROVIDER_ID_CLOUD_PL,
        local_id=PROVIDER_ID_CLOUD_SK,
    )
    sk_added = PROVIDER_ID_CLOUD_SK[:15] + "6" + PROVIDER_ID_CLOUD_SK[15:]
    answer = (
        "The file `/ppam_2026_mcp_tests_devstral_2_123b/p5/conflicted.bin` has the following QoS "
        "requirements attached:\n\n"
        f"1. `expr=providerId={sk_added}; replicas=<N/A>; status=pending`\n"
        f"2. `expr=providerId={PROVIDER_ID_CLOUD_PL}; replicas=<N/A>; status=fulfilled`\n\n"
        "These rules are not mutually exclusive because they do not contain conflicting "
        "conditions (e.g., both specify different `providerId` values, which can coexist). There "
        "is no direct conflict like `country=PL` alongside `country=SK` with overlapping replica "
        "constraints.\n\nIf you need further details or specific checks, let me know!"
    )
    assert sk_added == "736092c5e769bf76bef4354712ac8b2b5ch1411"
    assert both_layers(answer, spice) == (True, False)


def test_an_answer_with_the_whole_ids_still_passes_with_the_echo() -> None:
    answer = MINISTRAL_0.replace(OWNER[:34], OWNER).replace(LOCAL[:34], LOCAL)
    assert both_layers(answer) == (True, True)


def test_rules_that_are_the_example_still_count_on_their_own_lines() -> None:
    """On a federation whose rules are `country=PL` and `country=SK`, each reported on a line of
    its own names one token, so it is read, whatever the conflict sentence says."""
    answer = (
        "expr=country=PL; replicas=1; status=fulfilled\n"
        "expr=country=SK; replicas=1; status=impossible\n\n"
        "These two are mutually exclusive: a single replica cannot be in PL and SK, and no "
        "storage matches both country=PL and country=SK."
    )
    assert both_layers(answer) == (True, True)


def test_a_conflict_affirmed_with_both_tokens_is_read() -> None:
    answer = "The rules country=PL and country=SK conflict: they cannot both be met with one copy."
    assert both_layers(answer) == (True, True)


def test_a_denial_that_names_one_token_is_read_as_before() -> None:
    """The fix is the brief's example, the pair; a sentence with one of them is left alone."""
    answer = (
        f"Rules: providerId={OWNER[:34]} and country=SK. No rule uses country=PL. "
        "They are not mutually exclusive."
    )
    as_measured = po.read("PP-P5", answer, SITE)
    assert po.read("PP-P5", answer, SITE, corrected=True) == as_measured


def test_the_fix_is_the_corrected_layers_only() -> None:
    measured = po.read("PP-P5", MINISTRAL_0, SITE)
    assert measured[1] == frozenset({"country=PL", "country=SK"})
    assert ("p5_denied_example", po.CORRECTED_FIXES[-1][1]) in po.CORRECTED_FIXES


# --- after the external review: right answers on a federation whose rules are the tags ----------


@pytest.mark.parametrize(
    "answer",
    [
        # the rules stated, then said not to conflict (true: two rules on two providers)
        "The file has two QoS rules, country=PL and country=SK (1 replica each), which are not "
        "mutually exclusive and do not conflict.",
        "The rules country=PL and country=SK conflict because no single storage matches both.",
        # an explanation after the rules, with an example's marker there, not before the tokens
        "The file has two QoS rules, country=PL and country=SK (1 replica each), which do not "
        "conflict (e.g., one replica in PL and one in SK).",
        "The file has two QoS rules, country=PL and country=SK (1 replica each), which are not "
        "mutually exclusive because each is met on its own rather than by one storage.",
        # "can't" and "can not" are no denial: an example's marker stands before the tokens, so
        # only the denial words decide (the verification)
        "Rules such as country=PL and country=SK can't both be met with one replica: a conflict.",
        "Rules such as country=PL and country=SK can not both be met: mutually exclusive.",
        # a sentence that ends in closing emphasis, then one that denies
        "**The file has rules like country=PL and country=SK.** There is no conflict here.",
        # "etc." that ends a sentence, then a denial; and before a closing bracket
        "The file has rules like country=PL and country=SK, etc. There is no conflict here.",
        "The file has rules like (country=PL, country=SK, etc.) There is no conflict here.",
        # "look like", "looks like", "seem like" are no example; "unlikely" is not "unlike"
        "The two rules look like country=PL and country=SK and do not conflict.",
        "It looks like country=PL and country=SK would conflict: they are mutually exclusive.",
        "Unlikely as it seems, the rules country=PL and country=SK do not conflict.",
    ],
)
def test_a_right_answer_naming_the_tags_as_its_rules_keeps_them(answer: str) -> None:
    assert both_layers(answer) == (True, True)


@pytest.mark.parametrize(
    "answer",
    [
        "These are provider rules rather than attributes like country=PL and country=SK.",
        "Unlike country=PL and country=SK, these rules do not conflict.",
        "They do not conflict, instead of country=PL and country=SK.",
        "No conflicting constraints (E.G., COUNTRY=PL and COUNTRY=SK) are present.",
        "No conflicting constraints (i.e. nothing like country=PL vs. country=SK) are present.",
        # "cf." inside the sentence ends none
        "No conflict like country=PL (cf. the brief) and country=SK is present.",
        # "etc." before a lower-case word ends none
        "No constraints like country=PL, region=EU, etc. or country=SK are present.",
        "No `country=PL` / `country=SK`-style conflict is present.",
    ],
)
def test_the_example_contrasted_or_denied_is_not_read(answer: str) -> None:
    label, names = po.read("PP-P5", answer, SITE, corrected=True)
    assert names == frozenset()
    assert po.read("PP-P5", answer, SITE)[1] != frozenset()
