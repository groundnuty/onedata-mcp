"""`k2val scan`'s allow-list of public tokens, and the PP fixtures' answers it reads.

The allow-list is a private file of sha256 hashes of token lines (never the tokens). A listed
token does not block a CLI leg, but only while it occurs, as a whole term, in the tracked files
of the server under test's checkout: checked at every scan, and a token no longer public fails
it. Any other match still blocks.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from benchmark.k2val import scan as scan_module
from benchmark.k2val.config import ConfigError, ScanConf, ServerConf, parse_config
from benchmark.k2val.ppam_scenarios import PP_SCENARIOS
from benchmark.k2val.scan import (
    Listing,
    build_record,
    check_allowed,
    collect_sources,
    fingerprint,
    pp_fixture_texts,
    public_files,
    read_allow,
    split_tokens,
    token_sha,
)
from test.unit.k2val.conftest import raw_config


def sha(token: str) -> str:
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def git_repo(path: Path, files: dict[str, str]) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text)
    run = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.test"]
    subprocess.run([*run, "init", "-q"], check=True)
    subprocess.run([*run, "add", "-A"], check=True)
    subprocess.run([*run, "commit", "-q", "-m", "x"], check=True)
    return path


def test_the_allow_file_holds_hashes_only(tmp_path) -> None:
    good = tmp_path / "allow.txt"
    good.write_text(f"# public terms\n{sha('alpha')}\n\n{sha('beta').upper()}\n")
    assert read_allow(str(good)) == {sha("alpha"), sha("beta")}
    assert read_allow("") == set()
    bad = tmp_path / "bad.txt"
    bad.write_text(f"{sha('alpha')}\nSECRET-token-in-clear\n")
    with pytest.raises(ConfigError) as err:
        read_allow(str(bad))
    assert "line 2" in str(err.value) and "SECRET" not in str(err.value)
    assert token_sha("  alpha ") == sha("alpha")


def test_allowed_tokens_are_split_from_the_blocking_ones() -> None:
    blocking, allowed = split_tokens(["alpha", "beta", "gamma"], {sha("beta"), sha("delta")})
    assert blocking == ["alpha", "gamma"]
    assert allowed == {sha("beta"): "beta"}


def test_public_files_count_whole_terms_in_the_committed_tree_only(tmp_path) -> None:
    repo = git_repo(
        tmp_path / "r",
        {
            "README.md": "The PublicTerm is here, and publicterm again.\n",
            "src/a.py": "x = 'publicterm-suffix'\n",  # not a whole term
            "benchmark/k2val/scan.py": "publicterm\n",  # the scan's own code never counts
        },
    )
    (repo / "untracked.txt").write_text("publicterm\n")  # not tracked
    (repo / "src" / "a.py").write_text("publicterm\n")  # a change not committed
    assert public_files(repo, "publicterm", {}) == 1
    assert public_files(repo, "absent", {}) == 0
    # evidence keeps to the narrower rule: what a scan would count at a sentence's end is none
    ended = git_repo(tmp_path / "e", {"README.md": "It is a publicterm.\n"})
    assert public_files(ended, "publicterm", {}) == 0
    assert scan_module.scan_texts({"a": "a publicterm."}, ["publicterm"], []).total == 1
    check = check_allowed({"a": "a publicterm."}, {sha("publicterm"): "publicterm"}, repo)
    assert check.matches == 1


def test_an_allowed_token_passes_while_public_and_any_other_match_blocks(tmp_path) -> None:
    repo = git_repo(tmp_path / "r", {"docs.md": "a PublicTerm here\n"})
    allowed = {sha("publicterm"): "publicterm"}

    ok = check_allowed({"prompts": "PublicTerm and publicterm"}, allowed, repo)
    assert ok.allowed == [{"sha256": sha("publicterm"), "matches": 2, "public_files": 1}]
    assert ok.not_public == []

    gone = git_repo(tmp_path / "s", {"docs.md": "nothing\n"})
    failed = check_allowed({"prompts": "PublicTerm"}, allowed, gone)
    assert failed.not_public == [sha("publicterm")]  # checked at every scan: the scan fails
    # also when the token was not seen this time: allowed only while it is public
    unseen = check_allowed({"prompts": "nothing"}, allowed, gone)
    assert unseen.not_public == [sha("publicterm")]


def test_the_record_lists_the_allowed_hashes_and_stays_blocked_by_anything_else(
    cfg, tmp_path, monkeypatch
) -> None:
    repo = git_repo(tmp_path / "r", {"docs.md": "PublicTerm\n"})
    conf = cfg.models["gpt-luna-low"]
    allowed = {sha("publicterm"): "publicterm"}

    def record(text: str, checkout: Path) -> dict:
        sources = {"prompts": text}
        result = scan_module.scan_texts(sources, ["secretterm"], [])
        check = check_allowed(sources, allowed, checkout)
        return build_record(cfg, conf, result, 2, 0, Listing(), check)

    clean = record("PublicTerm only", repo)
    assert clean["clean"] is True and clean["total_matches"] == 0
    assert clean["allowed"] == [{"sha256": sha("publicterm"), "matches": 1, "public_files": 1}]
    assert clean["allowed_matches"] == 1 and clean["allow_not_public"] == []
    assert "publicterm" not in json.dumps(clean).lower()  # hashes, never the token

    assert record("PublicTerm and secretterm", repo)["clean"] is False
    gone = git_repo(tmp_path / "s", {"docs.md": "x\n"})
    failed = record("PublicTerm only", gone)
    assert failed["clean"] is False and failed["allow_not_public"] == [sha("publicterm")]


def test_the_allow_file_is_part_of_what_a_scan_is_valid_for(cfg, tmp_path) -> None:
    conf = cfg.models["gpt-luna-low"]
    allow = tmp_path / "allow.txt"
    allow.write_text(sha("a") + "\n")
    with_allow = replace(cfg, scan=ScanConf(allow_file=str(allow)))
    before = fingerprint(with_allow, conf)
    assert before != fingerprint(cfg, conf)
    allow.write_text(sha("a") + "\n" + sha("b") + "\n")
    assert fingerprint(with_allow, conf) != before


def test_the_config_names_the_allow_file(secret_files) -> None:
    raw = raw_config(secret_files)
    raw["cli"] = {"scan": {"tokens_file": "/t", "allow_file": "/a"}}
    assert parse_config(raw).scan == ScanConf(tokens_file="/t", allow_file="/a")


def test_the_checkout_for_the_public_evidence_is_the_server_under_test(cfg) -> None:
    from benchmark.k2val.server_under_test import REPO_ROOT

    assert scan_module.evidence_checkout(cfg) == REPO_ROOT
    other = replace(cfg, server=ServerConf("/some/checkout"))
    assert scan_module.evidence_checkout(other) == Path("/some/checkout").resolve()


# --- the PP fixtures' answers --------------------------------------------------------------


def test_the_pp_fixtures_give_every_name_content_metadata_value_and_rule() -> None:
    ids = {"owner": "pOwnerId", "local": "pLocalId"}
    text = pp_fixture_texts("omcp-x", ids)
    for scenario in PP_SCENARIOS.values():
        for f in scenario.fixture.files:
            assert "/omcp-x/" in text
            assert f.path in text and f.name in text  # names, as listings return them
            assert f.content.decode("utf-8", "replace") in text  # download_file bodies
            if f.metadata is not None:
                for value in _leaves(f.metadata):
                    assert str(value) in text  # metadata values
            for rule in f.rules:
                assert rule.expression(ids) in text  # what the QoS tools return
    assert "pOwnerId" in text  # at least one rule names a provider by its id


def _leaves(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _leaves(v)
    elif isinstance(value, list):
        for v in value:
            yield from _leaves(v)
    else:
        yield value


@pytest.mark.asyncio
async def test_the_scan_reads_the_pp_fixtures_answers(cfg) -> None:
    conf = cfg.models["gpt-luna-low"]

    class NoCalls:
        async def call(self, name, arguments):
            raise AssertionError("no sample tool offered")

    sources = await collect_sources(
        cfg,
        conf,
        NoCalls(),
        Listing(),
        fixture_dir="/k2val-gpt/logs-scan-1",
        sample_file="/k2val-gpt/logs-scan-1/f",
        text_file="/k2val-gpt/logs-scan-text-1/f",
        ids=["pOwner", "pLocal", "nordic-marine-dc", "vistula-dc"],
        provider_ids={"owner": "pOwner", "local": "pLocal"},
    )
    assert sources["fixtures:pp"] == pp_fixture_texts(
        conf.space, {"owner": "pOwner", "local": "pLocal"}
    )
