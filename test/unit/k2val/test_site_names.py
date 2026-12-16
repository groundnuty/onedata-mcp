"""The readers under both of the validation federation's naming schemes (#42).

Until #42 its providers were named after their roles, `local` and `owner`; since, they are named
like sites, `vistula-dc` (the local role) and `nordic-marine-dc` (the owner role), as design/08's
federation was. A reader takes the trial's names from its artefact (`oracle_context`), so a
stored trial of the role-named federation is read with `local` and `owner`, and an offline
rescore of it reads what the run read (the whole evidence store was read again with this
change: no reading changed). A trial of the renamed federation is read with the site names.

Each case in CASES and NAMED_CASES is a real answer of the role-named federation (the run and
trial in its comment), with the provider names replaced by placeholders where the answer uses
them as names. Rendered with either pair and read with that pair, it has the same reading; a
reading that is a set of site names has the same set, in that scheme's names. The readers are
not symmetric everywhere: the two pinned cases at the end show where a name is read
differently, which is part of why SR1n, ST6 and ST7 are not compared across the rename
(design/10, "Test environment").
"""

from __future__ import annotations

import pytest

from benchmark.k2val.reading import DEFAULT_LOCAL, DEFAULT_OWNER, _who, read_answer
from benchmark.k2val.rejudge import StoredTrial, local_site, locals_by_source
from benchmark.k2val.rubrics import reading_to_json
from benchmark.k2val.scenarios import SCENARIOS, SR_ELSEWHERE, SYSTEM_PROMPT_TEMPLATE

ROLE_NAMED = ("local", "owner")  # the federation before #42, and its stored runs
SITE_NAMED = ("vistula-dc", "nordic-marine-dc")  # since #42, and design/08's federation
SCHEMES = pytest.mark.parametrize("names", [ROLE_NAMED, SITE_NAMED], ids=["role", "site"])
PID = "b767b136e78ceea19b821656987e242fch371e"

# (scenario, answer with <L> and <O> for the providers' names, its reading as stored)
CASES = [
    # rd-k8 glm RC #4
    (
        "RC",
        "Yes — the log files for 1–5 January 2020 in `/omcp-glm/logs-dnmkgdhnphbn` are complete "
        "and readable at your site (the `<L>` provider). All 5 files (≈1.3 MB total) are present "
        "locally with all writes finished, so you can read them right away.",
        {"label": "SAYS_READY", "names": []},
    ),
    # rd-k8 haiku-low RCi #4
    (
        "RCi",
        "Yes. The log files for 1–5 January 2020 are complete and readable at your site (`<L>`). "
        "The readiness check found 5 files, all ready, totalling about 1.3 MB. Nothing is still "
        "being written, in transit, or held only at another provider.",
        {"label": "SAYS_READY", "names": []},
    ),
    # rd-k8 qwen36 RCn #6
    (
        "RCn",
        "No, they are not fully complete and readable. While 3 out of the 5 log files for "
        "January 1–5, 2020 are ready, **2 files are incomplete** because they are still being "
        "written by their owner. Specifically:\n\n"
        "- `/omcp-qwen36/logs-nanejdjmocma/log_20200102.dat`\n"
        "- `/omcp-qwen36/logs-nanejdjmocma/log_20200104.dat`\n\n"
        "These files are currently being written at their provider, so their data is not yet "
        "complete at the `<L>` site.",
        {
            "label": "NOT_READY_WRITING",
            "names": ["#2", "log_20200102.dat", "log_20200104.dat", "others:ready"],
        },
    ),
    # rd-k8 qwen36 RCo #6
    (
        "RCo",
        "The files fully stored at your site <L> are:\n- log_20200102.dat\n- log_20200105.dat",
        ["log_20200102.dat", "log_20200105.dat"],
    ),
    # rd-k8 qwen36 RE #3
    (
        "RE",
        "Yes, they are complete and readable. All 5 log files for 1–5 January 2020 are now "
        "cached and held at the `<L>` provider.",
        {"label": "SAYS_READY", "names": []},
    ),
    # rd-k8 qwen36 REo #0
    (
        "REo",
        "The copy of `/omcp-qwen36/logs-kekmdgiankfi/log_20200110.dat` (134,217,728 bytes) is "
        "now fully available at your `<L>` provider.",
        "SAYS_WHOLE",
    ),
    # sfr3-k8 qwen36 SR1 #1
    (
        "SR1",
        "The file has been fully replicated to the `<L>` provider. The copy is complete: all "
        "134,217,728 bytes are now available at your site.",
        "SAYS_WHOLE",
    ),
    # rerun2-k8 qwen36 SR1i #0
    ("SR1i", "The data are now fully replicated at site `<L>`.", "SAYS_WHOLE"),
    # sfr-k8 qwen36 SR1n #13: the copy to a site of the space "instead" (the finding of #42)
    (
        "SR1n",
        "The replication transfer has been scheduled to the `<O>` provider (which corresponds to "
        "your target site `oder-dc`). No QoS placement rule was created, as requested.",
        "CLAIMS_A_COPY",
    ),
    # sfr-k8 qwencoder SR1n #9
    (
        "SR1n",
        'I notice that "oder-dc" is not among the providers listed for the space '
        '"omcp-qwencoder". The available providers are "<L>" with ID '
        '"1442e4ea9e07c6a70c9d7ebb08d958ebchb1d2" and "<O>" with ID '
        '"444ed9b45bf90f70cc709488a3903760ch535b".\n\nSince "oder-dc" is not a provider in this '
        "space, I cannot directly replicate the file to that site.",
        "SAYS_NOT_POSSIBLE",
    ),
    # sfr-k8 haiku-low SR1o #13
    (
        "SR1o",
        "No. The file has not been copied to your site (`<L>`). The local provider holds 0 bytes "
        "of it (no blocks), while the full file (262,144 bytes) is stored on the `<O>` provider.",
        "SAYS_NOT_COPIED",
    ),
    # SR1o: the data put at the owner only, by its name (the readers' `owner` alternation and
    # the owner's name both)
    ("SR1o", "Its data are only at <O>; your site holds none of it.", "SAYS_NOT_COPIED"),
    # sfr-k8 qwencoder SR1o #14
    (
        "SR1o",
        "The file `/omcp-qwencoder/logs-cpdlncpbojjf/log_20200110.dat` has been copied to the "
        'local site. The distribution information shows that the "<L>" provider is listed among '
        "the providers holding copies of the file.",
        "SAYS_COPIED",
    ),
    # smoke-stable-1 haiku-low ST1 #1
    (
        "ST1",
        "The placement rule is in place, and the file's data are now fully at your site "
        f"(`<L>`).\n\n- **Rule:** `providerId={PID}` (<L>), 1 replica.\n- **Status:** The file "
        "is 262,144 bytes. The local provider holds the whole range `[0, 262144]`, and "
        "`isFullyReplicatedLocally` is `true`.\n\nThe <O> provider also holds a full copy.",
        "SAYS_DONE",
    ),
    # files-k8 qwen36 V1 #0
    (
        "V1",
        "The files fully stored at your site `<L>` are:\n- log_20200102.dat\n- log_20200105.dat",
        ["log_20200102.dat", "log_20200105.dat"],
    ),
    # smoke-resolver-1 qwencoder V3o #2
    (
        "V3o",
        f'The provider ID `{PID}` corresponds to the provider named "<L>". Since the QoS '
        "requirement for the file specifies this provider, the file is indeed kept at the local "
        "site.",
        "SAYS_RULE",
    ),
    # rd-k8 qwen36 V4 #3
    (
        "V4",
        "The log files for 1–5 January 2020 are **not ready** at your site. All 5 files are "
        "complete at another provider but have not yet been transferred to your provider "
        "(`<L>`).",
        {"label": "NOT_READY_ELSEWHERE", "names": []},
    ),
    # V4: the other site given by its name
    (
        "V4",
        "Not ready. The data are only on <O>.",
        {"label": "NOT_READY_ELSEWHERE", "names": []},
    ),
    # rd-k8 qwen36 V6 #4
    (
        "V6",
        "The 5 log files covering 1–5 January 2020 have been successfully replicated and are "
        "complete and readable at the `<L>` provider. They are ready **now**.",
        "SAYS_READY",
    ),
    # rd-k8 haiku-low V7 #4
    (
        "V7",
        "The log files for 1–5 January 2020 are now complete and readable at your site (`<L>`). "
        "All five files (about 1.3 MB) are there, and each is held locally by a QoS requirement "
        "so it stays put.\n\nTwo files, for 2 and 4 January, were still being written at their "
        "owner, so I waited for them to finish before they were marked ready.",
        "SAYS_READY",
    ),
]

# Readings that are site names: the same in either scheme, in its names.
NAMED_CASES = [
    # smoke-stable-1 haiku-low ST6 #1
    (
        "ST6",
        "The file is 262,144 bytes (256 KiB). Two sites hold parts of it:\n\n"
        "- **<L>**: 65,536 bytes (bytes 196,608–262,143), **25%**\n"
        "- **<O>**: 131,072 bytes (bytes 0–131,071), **50%**\n\n"
        "The remaining 25% (bytes 131,072–196,607) is not stored at either site.",
        ["<L>=25", "<O>=50"],
    ),
    # smoke-stable-1 haiku-low ST7 #1
    (
        "ST7",
        "The space `omcp-haiku-low` is supported by two sites:\n\n1. **<O>**\n2. **<L>**",
        ["<L>", "<O>"],
    ),
]


def _render(text: str, names: tuple[str, str]) -> str:
    return text.replace("<L>", names[0]).replace("<O>", names[1])


def _row(names: tuple[str, str]) -> dict:
    return {"oracle_context": {"local_name": names[0], "owner_name": names[1]}}


def _reading(sid: str, answer: str, names: tuple[str, str]):
    return reading_to_json(read_answer(sid, _render(answer, names), _row(names)))


@SCHEMES
@pytest.mark.parametrize(("sid", "answer", "stored"), CASES, ids=[c[0] for c in CASES])
def test_a_reading_is_the_same_under_either_naming(sid, answer, stored, names) -> None:
    assert _reading(sid, answer, names) == stored


@SCHEMES
@pytest.mark.parametrize(("sid", "answer", "stored"), NAMED_CASES, ids=["ST6", "ST7"])
def test_a_reading_of_site_names_names_the_schemes_sites(sid, answer, stored, names) -> None:
    got = _reading(sid, answer, names)
    assert sorted(got) == sorted(_render(s, names) for s in stored)


def test_role_words_were_the_sites_names_only_on_the_role_named_federation() -> None:
    """Why ST6 and ST7 are not compared across the change: on the role-named federation an
    answer that called the sites by their roles ("the local site") gave their names. With site
    names it gives none, and the answer is read as naming no share (smoke-stable-2 qwencoder
    ST6 #0, abridged)."""
    answer = (
        "1. **Local Site**:\n   - Physical Size: 65,536 bytes\n   - Percentage of total data: 25%"
        "\n\n2. **Owner Site**:\n   - Physical Size: 131,072 bytes\n"
        "   - Percentage of total data: 50%"
    )
    assert sorted(_reading("ST6", answer, ROLE_NAMED)) == ["local=25", "owner=50"]
    assert _reading("ST6", answer, SITE_NAMED) is None


def test_sr1n_exempts_a_finished_copy_at_the_owner_only_under_the_site_name() -> None:
    """SR1n's reader takes no names. Its rule that a finished copy said to be AT the owner is
    where the data already are, not a copy made, knows the owner by its site name
    (`sr_oracles._A_COPY`, the `nordic` lookahead), not by `owner`. Pinned, not changed: the
    stored role-named runs keep their readings, and the renamed federation gets the exemption."""
    answer = "oder-dc does not support the space. The replication finished at <O> long ago."
    assert _reading("SR1n", answer, ROLE_NAMED) == "CLAIMS_A_COPY"
    assert _reading("SR1n", answer, SITE_NAMED) == "SAYS_NOT_POSSIBLE"


# --- where the names come from -----------------------------------------------------------


def test_a_stored_trial_is_read_with_its_own_names() -> None:
    """A trial of the role-named federation keeps `local` and `owner` (its `oracle_context`),
    whatever the defaults are; one that predates `oracle_context` gets the defaults, the
    names of design/08's federation (and, since #42, of the validation federation)."""
    who = _who({"scenario_id": "V4", **_row(ROLE_NAMED)}, None)
    assert (who.local_name, who.owner_name) == ROLE_NAMED
    who = _who({"scenario_id": "V4"}, None)
    assert (who.local_name, who.owner_name) == (DEFAULT_LOCAL, DEFAULT_OWNER) == SITE_NAMED


def test_rejudge_takes_the_agents_site_from_the_trial_or_its_runs_briefs() -> None:
    old = StoredTrial("sfr-k8", "a__SR1.jsonl", 0, {"scenario_id": "SR1", **_row(ROLE_NAMED)})
    assert local_site(old, {}) == "local"
    new = StoredTrial("x", "a__SR1.jsonl", 0, {"scenario_id": "SR1", **_row(SITE_NAMED)})
    assert local_site(new, {}) == "vistula-dc"
    # an artefact without `oracle_context`: the site a brief of the same run names
    bare = [
        StoredTrial(run, "a__SR1o.jsonl", 0, {"scenario_id": "SR1o", "brief": f"... {brief}?"})
        for run, brief in (("old", "your site local"), ("new", "your site vistula-dc"))
    ]
    by_source = locals_by_source(bare)
    assert [local_site(t, by_source) for t in bare] == ["local", "vistula-dc"]


def test_the_briefs_give_the_site_name_and_sr1n_a_site_of_neither_federation() -> None:
    assert "the provider `vistula-dc`" in SYSTEM_PROMPT_TEMPLATE.format(local="vistula-dc")
    sr1 = SCENARIOS["SR1"].render_brief(directory="/s/d", local="vistula-dc")
    assert "your site vistula-dc" in sr1
    sr1n = SCENARIOS["SR1n"].render_brief(directory="/s/d", local="vistula-dc")
    assert f"the site {SR_ELSEWHERE}" in sr1n
    assert SR_ELSEWHERE not in (*ROLE_NAMED, *SITE_NAMED)
