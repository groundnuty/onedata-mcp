"""The validation federation's driver (benchmark/valfed): its layout, its caps and the panel
config it writes. No Docker, no network."""

from __future__ import annotations

import copy
import dataclasses
import io
import json
import re
import tarfile
import tomllib
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from openai import AsyncOpenAI

from benchmark.k2val.config import load_config, parse_config
from benchmark.k2val.legs import make_api_adapter_factory
from benchmark.k2val.scenarios import SR_ELSEWHERE
from benchmark.valfed import valfed
from test.unit.llm_adapters.fakes import FakeMcpApp

LAYOUT = valfed.layout()
SPACES = set(LAYOUT["spaces"])


def test_every_panel_config_has_its_own_declared_space() -> None:
    assert set(valfed.PANEL.values()) <= SPACES
    assert len(set(valfed.PANEL.values())) == len(valfed.PANEL)
    assert {valfed.LIVE_SPACE, valfed.SMOKE_SPACE} <= SPACES
    declared = {*valfed.PANEL.values(), valfed.LIVE_SPACE, valfed.SMOKE_SPACE}
    assert declared == SPACES


SITES = {"local": "vistula-dc", "owner": "nordic-marine-dc"}  # role -> provider (#42)


def test_data_are_written_at_owner_and_read_at_local() -> None:
    assert valfed.roles() == SITES
    assert set(LAYOUT["providers"]) == set(SITES.values())
    assert set(valfed.TOKENS.values()) == set(valfed.ROLES) == set(SITES)
    for space in LAYOUT["spaces"].values():
        assert space["owner"] == SITES["owner"]
        assert space["mirrors"] == [SITES["local"]]
        assert space["baseline"] is False


# The core's own rule for a provider's key, which is its Compose service, its domain label and
# its name in Onezone (deploy/compose-federation/fedspec.py, SERVICE_NAME and RESERVED_SERVICES).
CORE_SERVICE_NAME = re.compile(r"[a-z](?:[a-z0-9-]{0,30}[a-z0-9])?")


def test_the_providers_are_named_like_sites_not_after_their_roles() -> None:
    """#42: a provider called `local` or `owner` let a model read SR1n's site, which no provider
    has, as another name of it. Each name is a valid key for the core and none is a role."""
    for name in LAYOUT["providers"]:
        assert CORE_SERVICE_NAME.fullmatch(name), name
        assert name not in {valfed.ZONE, valfed.JANITOR, *valfed.ROLES}
        assert name.endswith("-dc")
    assert SR_ELSEWHERE not in LAYOUT["providers"]
    assert SR_ELSEWHERE.endswith("-dc")  # shaped like the federation's own sites


def test_the_example_panel_config_names_the_sites_as_the_layout_does() -> None:
    """design/08's briefs and the readers' defaults assume these two names."""
    example = load_config(valfed.PANEL_EXAMPLE).federation
    assert {"local": example.local.name, "owner": example.owner.name} == SITES


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda s: s["spaces"]["omcp-glm"].update(owner="vistula-dc"), "same owner"),
        (lambda s: s["spaces"]["omcp-glm"].update(mirrors=[]), "same one mirror"),
        (
            lambda s: [v.update(mirrors=["vistula-dc", "x-dc"]) for v in s["spaces"].values()],
            "same one mirror",
        ),
        (
            lambda s: [v.update(owner="vistula-dc") for v in s["spaces"].values()],
            "must be exactly",
        ),
        (lambda s: s["providers"].update({"third-dc": {"port": 27446}}), "must be exactly"),
        (lambda s: s["spaces"].clear(), "same owner"),
    ],
)
def test_roles_refuse_a_layout_without_one_owner_and_one_mirror(change, message) -> None:
    spec = copy.deepcopy(LAYOUT)
    change(spec)
    with pytest.raises(valfed.ValfedError, match=message):
        valfed.roles(spec)


def test_the_role_named_layout_of_before_maps_the_same_way() -> None:
    """The mapping is read from the layout, not from the names: the layout before #42 gave the
    same roles to the providers it named after them."""
    spec = copy.deepcopy(LAYOUT)
    spec["providers"] = {"local": {}, "owner": {}}
    for space in spec["spaces"].values():
        space.update(owner="owner", mirrors=["local"])
    assert valfed.roles(spec) == {"local": "local", "owner": "owner"}


def test_the_user_is_a_member_of_every_space_with_the_panel_rights() -> None:
    user = LAYOUT["principals"][valfed.USER]
    assert set(user["spaces"]) == SPACES
    assert set(user["privileges"]) == {
        "space_view",
        "space_read_data",
        "space_write_data",
        "space_view_qos",
        "space_manage_qos",
        "space_view_transfers",
        "space_schedule_replication",
        "space_schedule_eviction",
    }


def test_caps_fit_the_host_budget() -> None:
    caps = valfed.service_cpus()
    assert set(caps) == {"zone", *LAYOUT["providers"]}  # keyed by Compose service, not by role
    assert caps == {"zone": 1.0, "vistula-dc": 1.5, "nordic-marine-dc": 1.5}
    assert sum(caps.values()) <= 4
    assert valfed.layout_memory(LAYOUT) <= 10 << 30
    ports = [LAYOUT["zone"]["port"], *(p["port"] for p in LAYOUT["providers"].values())]
    assert ports == [27443, 27444, 27445]


def test_memory_units() -> None:
    assert valfed.memory_bytes("3g") == 3 << 30
    assert valfed.memory_bytes("3584m") == 3584 << 20
    with pytest.raises(AttributeError):
        valfed.memory_bytes("3.5g")


# facts.json keys its providers by their layout keys (the core's fedfacts)
FACTS = {
    "zone": {"url": "https://127.0.0.1:27443"},
    "providers": {
        "vistula-dc": {"url": "https://127.0.0.1:27444", "id": "p-local"},
        "nordic-marine-dc": {"url": "https://127.0.0.1:27445", "id": "p-owner"},
    },
    "credentials": {"admin_access_token_file": "secrets/admin.token"},
}
# ... and so did those of the federation before #42
OLD_FACTS = {
    **FACTS,
    "providers": {
        "local": {"url": "https://127.0.0.1:27444", "id": "p-local"},
        "owner": {"url": "https://127.0.0.1:27445", "id": "p-owner"},
    },
}


def _config(tmp_path: Path, key_dir: str = "", loopback_key_dir: str = "") -> str:
    home = valfed.Home(tmp_path)
    return valfed.panel_config(FACTS, SITES, home, key_dir, loopback_key_dir)


def test_provider_facts_maps_each_role_to_its_site() -> None:
    assert valfed.provider_facts(FACTS, "local")["id"] == "p-local"
    assert valfed.provider_facts(FACTS, "owner")["id"] == "p-owner"


@pytest.mark.parametrize("role", ["local", "owner"])
def test_provider_facts_refuse_the_facts_of_the_role_named_federation(role: str) -> None:
    with pytest.raises(valfed.ValfedError, match="brought up from another layout.*README"):
        valfed.provider_facts(OLD_FACTS, role)


def test_panel_config_passes_the_panels_own_checks(tmp_path: Path) -> None:
    text = _config(tmp_path, key_dir="/keys", loopback_key_dir="/svc-keys")
    cfg = parse_config(tomllib.loads(text))
    assert cfg.federation.allow_insecure_tls is False
    # the names the briefs give, under the panel's role keys
    assert cfg.federation.local.name == "vistula-dc"
    assert cfg.federation.owner.name == "nordic-marine-dc"
    assert cfg.federation.owner.host == "https://127.0.0.1:27445"
    assert cfg.federation.local.host == "https://127.0.0.1:27444"
    assert cfg.federation.owner.token_file == str(tmp_path / "tokens" / "writer.token")
    assert cfg.federation.local.token_file == str(tmp_path / "tokens" / "tools.token")
    assert cfg.federation.onezone_token_file == cfg.federation.local.token_file
    assert {m.name: m.space for m in cfg.models.values()} == valfed.PANEL
    # the Claude configs run on the subscription (claude_sdk) and the CLI legs on their CLI's
    # login: neither has a key file
    keyed = [m for m in cfg.models.values() if m.backend == "openai_compat"]
    assert keyed and all(m.key_file.startswith(("/keys/", "/svc-keys/")) for m in keyed)
    assert all(not m.key_file for m in cfg.models.values() if m.is_claude_sdk or m.is_cli)
    # the loopback key file serves the small-model probes, the HPC four, PPAM's own models and LFM3
    served = {m.name for m in keyed if m.key_file.startswith("/svc-keys/")}
    assert served == set(SMALL) | set(HPC4) | set(PHASE_C) | set(LFM)


def test_panel_config_keeps_the_example_settings(tmp_path: Path) -> None:
    example = load_config(valfed.PANEL_EXAMPLE)
    cfg = parse_config(tomllib.loads(_config(tmp_path)))
    assert cfg.limits == example.limits
    assert cfg.spend == example.spend
    for name, model in cfg.models.items():
        # every setting of the example's config, its space aside (the layout's here)
        assert dataclasses.replace(model, space=example.models[name].space) == example.models[name]
        assert model.key_file == example.models[name].key_file  # the placeholder stays


# --- the seventh config: Gemma (design/10, "The standing panel") ----------------------------


def test_gemma_is_a_panel_config_with_its_own_space_owned_and_mirrored_like_the_others() -> None:
    assert valfed.PANEL["gemma"] == "omcp-gemma"
    # the seventh; then the small-model probes, the PPAM re-run's legs, the LLM Lab trio, the
    # HPC four, PPAM's own models of phase C, round 3's newest and LFM3
    assert len(valfed.PANEL) == (
        7
        + len(SMALL)
        + len(PPAM_LEGS)
        + len(TRIO)
        + len(HPC4)
        + len(PHASE_C)
        + len(NEWEST)
        + len(LFM)
    )
    space = LAYOUT["spaces"]["omcp-gemma"]
    assert space == {"owner": "nordic-marine-dc", "mirrors": ["vistula-dc"], "baseline": False}
    assert "omcp-gemma" in LAYOUT["principals"][valfed.USER]["spaces"]
    assert valfed.roles() == SITES  # one owner and one mirror for every space still


def test_the_generated_panel_config_runs_gemma_as_ppam_did_in_its_own_space(
    tmp_path: Path,
) -> None:
    """PPAM's Gemma leg sent temperature 1.0 and max_tokens 4096; top_p 0.95 and top_k 64 were
    the model's own defaults, pinned here (k2val.toml.example)."""
    cfg = parse_config(tomllib.loads(_config(tmp_path, key_dir="/keys")))
    gemma = cfg.models["gemma"]
    assert (gemma.backend, gemma.api_id) == ("openai_compat", "google/gemma-4-31B")
    assert gemma.space == "omcp-gemma"
    assert gemma.base_url == cfg.models["glm"].base_url == "https://llmlab.plgrid.pl/api/v1"
    assert gemma.key_file == cfg.models["glm"].key_file == "/keys/lk"
    assert (gemma.temperature, gemma.top_p, gemma.extra_body) == (1.0, 0.95, {"top_k": 64})
    assert gemma.max_tokens == 4096
    # a probe like the other LLM Lab configs: not the control, no spend ledger, not a CLI leg
    assert not (gemma.control or gemma.is_anthropic or gemma.is_claude_sdk or gemma.is_cli)
    assert cfg.limits.concurrency_per_model == 1


# --- the small-model probes: Qwen4, Nanbeige, Inkling (design/10, "The small-model probes") --

SMALL = {"qwen4": "omcp-qwen4", "nanbeige": "omcp-nanbeige", "inkling": "omcp-inkling"}


@pytest.mark.parametrize(("config", "space"), sorted(SMALL.items()))
def test_each_small_model_has_its_own_space_owned_and_mirrored_like_the_others(
    config: str, space: str
) -> None:
    assert valfed.PANEL[config] == space
    assert LAYOUT["spaces"][space] == {
        "owner": "nordic-marine-dc",
        "mirrors": ["vistula-dc"],
        "baseline": False,
    }
    assert space in LAYOUT["principals"][valfed.USER]["spaces"]
    assert valfed.roles() == SITES


def test_the_tokens_user_is_a_member_of_every_declared_space_twenty_eight_now() -> None:
    assert sorted(LAYOUT["principals"][valfed.USER]["spaces"]) == sorted(SPACES)
    assert len(SPACES) == 28  # the token check's "sees all 28 spaces" (README, "Adding a space")


# The spaces whose name began another's before this was checked: PPAM's D1 reader matches a
# space's name as a substring (design/21, "D1's space match"). No space added since may join.
OLD_PREFIX_PAIRS = {
    ("omcp-deepseek", "omcp-deepseek41"),
    ("omcp-gemma", "omcp-gemma-e4b"),
    ("omcp-glm", "omcp-glm47"),
    ("omcp-granite", "omcp-granite41"),
    ("omcp-sonnet", "omcp-sonnet-default"),
    ("omcp-sonnet", "omcp-sonnet-low"),
}


def test_no_new_space_name_begins_another_spaces_name() -> None:
    pairs = {(a, b) for a in SPACES for b in SPACES if a != b and b.startswith(a)}
    assert pairs == OLD_PREFIX_PAIRS


# --- the PPAM re-run's legs: two Sonnet efforts and agy (design/21, "The run plan") ---------

PPAM_LEGS = {
    "sonnet-low": "omcp-sonnet-low",
    "sonnet-default": "omcp-sonnet-default",
    "agy-gemini-low": "omcp-agy-gemini-low",
}


@pytest.mark.parametrize(("config", "space"), sorted(PPAM_LEGS.items()))
def test_each_ppam_leg_has_its_own_space_owned_and_mirrored_like_the_others(
    config: str, space: str
) -> None:
    assert valfed.PANEL[config] == space
    assert LAYOUT["spaces"][space] == {
        "owner": "nordic-marine-dc",
        "mirrors": ["vistula-dc"],
        "baseline": False,
    }
    assert space in LAYOUT["principals"][valfed.USER]["spaces"]


def test_the_generated_config_holds_the_ppam_legs_as_the_example_sets_them(
    tmp_path: Path,
) -> None:
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    low, default, agy = (cfg.models[n] for n in PPAM_LEGS)
    assert (low.backend, low.api_id, low.effort) == ("claude_sdk", "claude-sonnet-5-5", "low")
    assert (default.backend, default.api_id) == ("claude_sdk", "claude-sonnet-5-5")
    assert default.effort == "default"  # no --effort: the CLI's own default (design/21)
    assert (agy.backend, agy.api_id, agy.effort) == ("agy", "gemini-4-hydrogen-low", "low")
    assert {m.name: m.space for m in (low, default, agy)} == PPAM_LEGS
    assert not any(m.control for m in (low, default, agy))


def test_the_generated_config_runs_the_cli_legs_jailed_and_scanned(tmp_path: Path) -> None:
    """The jail is always named (a CLI leg never runs without it); the scan's lists only when
    given, since they are the operator's private files. Without a token list the scan refuses
    to run, so no CLI leg can have the clean scan it needs: both gates stay."""
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    assert cfg.jail.wrapper == "benchmark/k2val/jail/cli-jail.sh"
    assert (cfg.scan.tokens_file, cfg.scan.patterns_file) == ("", "")

    text = valfed.panel_config(
        FACTS,
        SITES,
        valfed.Home(tmp_path),
        "/keys",
        "/svc-keys",
        scan_tokens_file="/scan/tokens.txt",
        scan_patterns_file="/scan/patterns.txt",
    )
    scanned = parse_config(tomllib.loads(text))
    assert scanned.jail.wrapper == "benchmark/k2val/jail/cli-jail.sh"
    assert (scanned.scan.tokens_file, scanned.scan.patterns_file) == (
        "/scan/tokens.txt",
        "/scan/patterns.txt",
    )


def test_write_panel_config_takes_the_scan_lists_from_their_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(valfed, "onezone_names", lambda _home, _found: SITES)
    monkeypatch.setattr(valfed, "REPO", tmp_path)
    monkeypatch.setattr(valfed, "PANEL_CONFIG", tmp_path / "panel.toml")
    monkeypatch.setenv("VALFED_SCAN_TOKENS_FILE", "/scan/tokens.txt")
    monkeypatch.delenv("VALFED_SCAN_PATTERNS_FILE", raising=False)
    monkeypatch.setenv("VALFED_SCAN_ALLOW_FILE", "/scan/allow-public.txt")

    valfed.write_panel_config(valfed.Home(tmp_path), FACTS)

    cfg = load_config(tmp_path / "panel.toml")
    assert (cfg.scan.tokens_file, cfg.scan.patterns_file) == ("/scan/tokens.txt", "")
    assert cfg.scan.allow_file == "/scan/allow-public.txt"  # the allow-list of public tokens
    assert cfg.jail.wrapper == "benchmark/k2val/jail/cli-jail.sh"


# --- the LLM Lab trio: Bielik, Llama 3.3, DeepSeek V4.1-Flash (design/10, "The LLM Lab trio") --

TRIO = {"bielik": "omcp-bielik", "llama33": "omcp-llama33", "deepseek41": "omcp-deepseek41"}


@pytest.mark.parametrize(("config", "space"), sorted(TRIO.items()))
def test_each_trio_model_has_its_own_space_owned_and_mirrored_like_the_others(
    config: str, space: str
) -> None:
    assert valfed.PANEL[config] == space
    assert LAYOUT["spaces"][space] == {
        "owner": "nordic-marine-dc",
        "mirrors": ["vistula-dc"],
        "baseline": False,
    }
    assert space in LAYOUT["principals"][valfed.USER]["spaces"]
    assert valfed.roles() == SITES


def test_the_generated_config_runs_the_trio_on_llm_lab_in_their_own_spaces(
    tmp_path: Path,
) -> None:
    """Same base URL and key file as the other LLM Lab configs (`<key dir>`, not the loopback
    key); each model's sampling is its card's or generation config's (k2val.toml.example)."""
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    glm = cfg.models["glm"]
    bielik, llama33, deepseek41 = (cfg.models[n] for n in ("bielik", "llama33", "deepseek41"))
    assert {m.name: m.space for m in (bielik, llama33, deepseek41)} == TRIO
    for model in (bielik, llama33, deepseek41):
        assert model.backend == "openai_compat"
        assert (model.base_url, model.key_file) == (glm.base_url, "/keys/lk")
        assert not (model.control or model.is_anthropic or model.is_claude_sdk or model.is_cli)
        assert model.max_tokens == 16000  # the panel's default, as for the earlier LLM Lab configs
        # LLM Lab's listing gives no max_model_len for them; Bielik's server stated its own (32768,
        # the refusal in phase A; design/21)
        assert model.served_context == (32768 if model is bielik else None)
        assert model.extra_body == {}
    assert (bielik.api_id, bielik.temperature, bielik.top_p) == (
        "speakleash/Bielik-11B-v3.2-Instruct",
        0.3,
        None,
    )
    assert (llama33.api_id, llama33.temperature, llama33.top_p) == (
        "meta-llama/Llama-3.3-70B-Instruct",
        0.6,
        0.9,
    )
    assert (deepseek41.api_id, deepseek41.temperature, deepseek41.top_p) == (
        "deepseek-ai/DeepSeek-V4.1-Flash-1017",
        1.0,
        1.0,
    )
    # the older DeepSeek config is as it was (design/08: temperature 1.0, top_p 0.95)
    assert cfg.models["deepseek"].api_id == "deepseek-ai/DeepSeek-V4-Flash-0731"
    assert cfg.models["deepseek"].top_p == 0.95


# --- the HPC four: Granite, Ministral, Gemma 4 E4B, Phi-4-mini (design/10, "The HPC four") ----

HPC4 = {
    "granite": "omcp-granite",
    "ministral": "omcp-ministral",
    "gemma-e4b": "omcp-gemma-e4b",
    "phi4mini": "omcp-phi4mini",
}


@pytest.mark.parametrize(("config", "space"), sorted(HPC4.items()))
def test_each_hpc_model_has_its_own_space_owned_and_mirrored_like_the_others(
    config: str, space: str
) -> None:
    assert valfed.PANEL[config] == space
    assert LAYOUT["spaces"][space] == {
        "owner": "nordic-marine-dc",
        "mirrors": ["vistula-dc"],
        "baseline": False,
    }
    assert space in LAYOUT["principals"][valfed.USER]["spaces"]
    assert valfed.roles() == SITES


def test_every_panel_config_has_a_distinct_space_in_the_layout() -> None:
    """One space per config, so trials never meet: no two share one, and each is declared."""
    spaces = list(valfed.PANEL.values())
    assert len(spaces) == len(set(spaces))
    assert set(spaces) <= SPACES


def test_the_generated_config_runs_the_hpc_four_on_the_loopback_endpoint(tmp_path: Path) -> None:
    """Same base URL and key file as qwen4, nanbeige and inkling (the loopback key dir, never
    LLM Lab's); each model's sampling, max_tokens and stated context are in k2val.toml.example."""
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    qwen4 = cfg.models["qwen4"]
    models = {name: cfg.models[name] for name in HPC4}
    assert {m.name: m.space for m in models.values()} == HPC4
    for model in models.values():
        assert model.backend == "openai_compat"
        assert (model.base_url, model.key_file) == (qwen4.base_url, "/svc-keys/study.key")
        assert not (model.control or model.is_anthropic or model.is_claude_sdk or model.is_cli)
        assert model.max_tokens == 16000
    granite, ministral, gemma, phi = (models[n] for n in HPC4)
    assert (granite.api_id, granite.temperature, granite.top_p, granite.extra_body) == (
        "ibm-granite/granite-4.2-8b",
        1.0,
        0.95,
        {},
    )
    assert (ministral.api_id, ministral.temperature, ministral.top_p, ministral.extra_body) == (
        "mistralai/Ministral-3-8B-Instruct-2512",
        0.05,
        None,
        {},
    )
    assert (gemma.api_id, gemma.temperature, gemma.top_p, gemma.extra_body) == (
        "google/gemma-4-E4B-it",
        1.0,
        0.95,
        {"top_k": 64},
    )
    assert (phi.api_id, phi.temperature, phi.top_p, phi.extra_body) == (
        "microsoft/Phi-4-mini-instruct",
        0.0,
        None,
        {},
    )
    # served_context: stated where the framework gave it, unset where it did not
    assert (granite.served_context, ministral.served_context) == (65536, 65536)
    assert (gemma.served_context, phi.served_context) == (None, None)
    # the earlier loopback configs are as they were
    assert (qwen4.max_tokens, qwen4.served_context) == (8192, 65536)


# --- PPAM's own models, for phase C (design/23, "Phase C") ------------------------------------

PHASE_C = {
    "glm47": "omcp-glm47",
    "granite41": "omcp-granite41",
    "devstral2": "omcp-devstral2",
}


@pytest.mark.parametrize(("config", "space"), sorted(PHASE_C.items()))
def test_each_phase_c_model_has_its_own_space_owned_and_mirrored_like_the_others(
    config: str, space: str
) -> None:
    assert valfed.PANEL[config] == space
    assert LAYOUT["spaces"][space] == {
        "owner": "nordic-marine-dc",
        "mirrors": ["vistula-dc"],
        "baseline": False,
    }
    assert space in LAYOUT["principals"][valfed.USER]["spaces"]
    assert valfed.roles() == SITES


def test_the_generated_config_runs_ppams_own_models_on_the_loopback_endpoint(
    tmp_path: Path,
) -> None:
    """Same base URL and key file as the HPC four (the loopback key dir, never LLM Lab's);
    PPAM's sampling (temperature 1.0 alone), caps and stated contexts are in
    k2val.toml.example."""
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    qwen4 = cfg.models["qwen4"]
    models = {name: cfg.models[name] for name in PHASE_C}
    assert {m.name: m.space for m in models.values()} == PHASE_C
    for model in models.values():
        assert model.backend == "openai_compat"
        assert (model.base_url, model.key_file) == (qwen4.base_url, "/svc-keys/study.key")
        assert not (model.control or model.is_anthropic or model.is_claude_sdk or model.is_cli)
        assert (model.temperature, model.top_p, model.extra_body) == (1.0, None, {})
    glm, granite, devstral = (models[n] for n in PHASE_C)
    assert glm.api_id == "zai-org/GLM-4.7-Flash"
    assert granite.api_id == "ibm-granite/granite-4.1-30b"
    assert devstral.api_id == "mistralai/Devstral-2-123B-Instruct-2512"
    assert (glm.max_tokens, granite.max_tokens, devstral.max_tokens) == (16000, 4096, 8192)
    # served_context: as agreed with the serving side
    assert (glm.served_context, granite.served_context, devstral.served_context) == (
        65536,
        32768,
        32768,
    )


# --- the newest models, for round 3 (design/23, "Round 3") --------------------------------------

NEWEST = {"sonnet56": "omcp-claude-sonnet56", "qwen38": "omcp-qwen38"}


@pytest.mark.parametrize(("config", "space"), sorted(NEWEST.items()))
def test_each_newest_model_has_its_own_space_owned_and_mirrored_like_the_others(
    config: str, space: str
) -> None:
    assert valfed.PANEL[config] == space
    assert LAYOUT["spaces"][space] == {
        "owner": "nordic-marine-dc",
        "mirrors": ["vistula-dc"],
        "baseline": False,
    }
    assert space in LAYOUT["principals"][valfed.USER]["spaces"]
    assert valfed.roles() == SITES


@pytest.mark.parametrize("space", sorted(NEWEST.values()))
def test_a_newest_models_space_name_begins_no_other_and_begins_with_no_other(space: str) -> None:
    """PPAM's D1 reader matches a space's name as a substring (design/21, "D1's space match"):
    `omcp-deepseek` is read on `omcp-deepseek41`'s line. `omcp-sonnet56` would begin with
    `omcp-sonnet`, so `sonnet56`'s space is named otherwise."""
    others = [name for name in SPACES if name != space]
    assert not [n for n in others if n.startswith(space) or space.startswith(n)]
    assert "omcp-sonnet56".startswith("omcp-sonnet") and "omcp-sonnet" in SPACES


def test_the_generated_config_runs_the_newest_models_in_their_own_spaces(
    tmp_path: Path,
) -> None:
    """`qwen38` on LLM Lab's base URL and key file, `sonnet56` on the subscription with no key
    and no effort set, as `sonnet-default`."""
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    sonnet, qwen = cfg.models["sonnet56"], cfg.models["qwen38"]
    assert {m.name: m.space for m in (sonnet, qwen)} == NEWEST
    assert (sonnet.backend, sonnet.api_id, sonnet.effort) == (
        "claude_sdk",
        "claude-sonnet-5-6",
        "default",
    )
    assert (sonnet.key_file, sonnet.price, sonnet.control) == ("", None, False)
    glm = cfg.models["glm"]
    assert (qwen.backend, qwen.api_id) == ("openai_compat", "Qwen/Qwen3.8-27B")
    assert (qwen.base_url, qwen.key_file) == (glm.base_url, "/keys/lk")
    assert (qwen.max_tokens, qwen.served_context, qwen.control) == (32768, None, False)


# --- LFM3-1.7B on the HPC endpoint (design/23, "Phase C") ---------------------------------------

LFM = {"lfm3": "omcp-lfm3"}


def test_lfm3_has_its_own_space_owned_and_mirrored_like_the_others() -> None:
    assert valfed.PANEL["lfm3"] == "omcp-lfm3"
    assert LAYOUT["spaces"]["omcp-lfm3"] == {
        "owner": "nordic-marine-dc",
        "mirrors": ["vistula-dc"],
        "baseline": False,
    }
    assert "omcp-lfm3" in LAYOUT["principals"][valfed.USER]["spaces"]
    assert valfed.roles() == SITES


@pytest.mark.asyncio
async def test_lfm3s_request_from_the_generated_config_sets_no_top_p_top_k_or_penalty(
    tmp_path: Path,
) -> None:
    """From the config `make valfed-up` writes to the body on the wire, through the real OpenAI
    SDK on a mock transport. The server applies the checkpoint's generation_config.json to what a
    request does not set (top_k 50, repetition_penalty 1.1), so nothing here may set them."""
    keys = tmp_path / "svc"
    keys.mkdir()
    (keys / "study.key").write_text("loopback-SECRET\n")
    cfg = parse_config(tomllib.loads(_config(tmp_path, loopback_key_dir=str(keys))))
    conf = cfg.models["lfm3"]
    assert (conf.space, conf.key_file) == ("omcp-lfm3", str(keys / "study.key"))
    adapter = make_api_adapter_factory(cfg, None)(conf, lambda cost: None)
    bodies: list[dict] = []

    def serve(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        choice = {
            "index": 0,
            "finish_reason": "stop",
            "message": {"role": "assistant", "content": "ok"},
        }
        return httpx.Response(
            200,
            json={
                "id": "c",
                "object": "chat.completion",
                "created": 0,
                "model": conf.api_id,
                "choices": [choice],
            },
        )

    adapter._client = AsyncOpenAI(
        api_key="loopback-SECRET",
        base_url=conf.base_url,
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(serve)),
    )
    out = await adapter.dispatch(
        system_prompt="s", user_prompt="u", mcp_app=FakeMcpApp(), allowed_tools=frozenset({"echo"})
    )

    assert out.final_answer == "ok"
    (body,) = bodies
    sent = {k: v for k, v in body.items() if k not in ("messages", "tools", "tool_choice")}
    assert sent == {"model": "LiquidAI/LFM3-1.7B", "temperature": 0.1, "max_tokens": 16000}


def test_the_generated_config_reads_the_small_models_key_from_the_loopback_key_dir(
    tmp_path: Path,
) -> None:
    """`<loopback key dir>` is filled in from its own directory; `<key dir>` (LLM Lab's) is not
    touched by it, and each stays a placeholder when its directory is not given."""
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    for config, space in SMALL.items():
        model = cfg.models[config]
        assert model.space == space
        assert model.key_file == "/svc-keys/study.key"
        assert model.base_url == "http://127.0.0.1:29920/v1"
    assert cfg.models["glm"].key_file == "/keys/lk"

    only_llmlab = parse_config(tomllib.loads(_config(tmp_path, "/keys")))
    assert only_llmlab.models["qwen4"].key_file == "<loopback key dir>/study.key"
    only_loopback = parse_config(tomllib.loads(_config(tmp_path, "", "/svc-keys")))
    assert only_loopback.models["glm"].key_file == "<key dir>/lk"


def test_write_panel_config_takes_each_key_dir_from_its_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(valfed, "onezone_names", lambda _home, _found: SITES)
    monkeypatch.setattr(valfed, "REPO", tmp_path)
    monkeypatch.setattr(valfed, "PANEL_CONFIG", tmp_path / "panel.toml")
    monkeypatch.setenv("VALFED_KEY_DIR", "/keys")
    monkeypatch.setenv("VALFED_LOOPBACK_KEY_DIR", "/svc-keys")

    valfed.write_panel_config(valfed.Home(tmp_path), FACTS)

    cfg = load_config(tmp_path / "panel.toml")
    assert cfg.models["glm"].key_file == "/keys/lk"
    assert {cfg.models[n].key_file for n in SMALL} == {"/svc-keys/study.key"}


def test_the_generated_config_keeps_the_small_models_sampling_and_caps(tmp_path: Path) -> None:
    cfg = parse_config(tomllib.loads(_config(tmp_path, "/keys", "/svc-keys")))
    qwen4, nanbeige, inkling = (cfg.models[n] for n in ("qwen4", "nanbeige", "inkling"))
    assert (qwen4.temperature, qwen4.top_p, qwen4.max_tokens) == (1.0, 0.95, 8192)
    assert qwen4.extra_body == {
        "top_k": 20,
        "min_p": 0.0,
        "presence_penalty": 0.0,
        "repetition_penalty": 1.0,
    }
    assert (nanbeige.temperature, nanbeige.top_p, nanbeige.max_tokens) == (1.0, 0.95, 16000)
    assert nanbeige.extra_body == {"top_k": 20}
    assert (inkling.temperature, inkling.top_p, inkling.max_tokens) == (1.0, None, 16000)
    assert inkling.extra_body == {}
    contexts = (qwen4.served_context, nanbeige.served_context, inkling.served_context)
    assert contexts == (65536, 131072, 262144)
    assert cfg.models["gemma"].served_context is None  # no earlier config states one
    for model in (qwen4, nanbeige, inkling):
        assert not (model.control or model.is_anthropic or model.is_claude_sdk or model.is_cli)


def test_core_env_drops_inherited_federation_settings(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EXPCORE_FED_CA_DIR", "/elsewhere/ca")
    monkeypatch.setenv("EXPCORE_FED_STUDY_ARTIFACTS", "/elsewhere/study")
    monkeypatch.setenv("VIRTUAL_ENV", "/elsewhere/venv")
    env = valfed.core_env(valfed.Home(tmp_path))
    assert env["EXPCORE_FED_CA_DIR"] == str(tmp_path / "ca")
    assert env["EXPCORE_FED_ROOT"] == str(tmp_path / "fed")
    assert env["EXPCORE_FED_ROOT_PARENT"] == str(tmp_path)
    assert "EXPCORE_FED_STUDY_ARTIFACTS" not in env
    assert "VIRTUAL_ENV" not in env


def test_extract_strips_the_tarball_top_directory(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in (("top/README.md", b"core"), ("top/deploy/x.py", b"x = 1")):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    buffer.seek(0)
    valfed._extract(buffer, tmp_path, strip=1)
    assert (tmp_path / "README.md").read_bytes() == b"core"
    assert (tmp_path / "deploy" / "x.py").read_bytes() == b"x = 1"


@pytest.mark.parametrize(
    ("command", "test", "enable", "space"),
    [
        (
            "readiness-live",
            "test/live/test_readiness_live.py",
            "ONEDATA_MCP_LIVE_READINESS",
            "ONEDATA_MCP_LIVE_READINESS_SPACE",
        ),
        (
            "qos-live",
            "test/live/test_qos_live.py",
            "ONEDATA_MCP_LIVE_QOS",
            "ONEDATA_MCP_LIVE_QOS_SPACE",
        ),
        (
            "files-live",
            "test/live/test_files_live.py",
            "ONEDATA_MCP_LIVE_FILES",
            "ONEDATA_MCP_LIVE_FILES_SPACE",
        ),
        (
            "protection-live",
            "test/live/test_delete_protection_live.py",
            "ONEDATA_MCP_LIVE_PROTECTION",
            "ONEDATA_MCP_LIVE_PROTECTION_SPACE",
        ),
    ],
)
def test_a_live_test_runs_in_the_live_space_with_the_token_in_the_environment_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    test: str,
    enable: str,
    space: str,
) -> None:
    """No federation: `facts` and `subprocess.run` are faked."""
    token = "tok-tools-SECRET-1f2e3d"
    home = valfed.Home(tmp_path)
    home.tokens.mkdir()
    home.token_file("tools").write_text(token + "\n")
    monkeypatch.setattr(valfed, "facts", lambda _home: FACTS)
    runs: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(argv, cwd, env):
        runs.append((argv, env))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(valfed.subprocess, "run", fake_run)

    valfed.COMMANDS[command](home)

    ((argv, env),) = runs
    assert argv[-3:] == [test, "-v", "-s"]
    assert not any(token in part for part in argv)
    assert env[enable] == "1" and env[space] == valfed.LIVE_SPACE
    assert env["ONEDATA_ONEPROVIDER_HOST"] == FACTS["providers"]["vistula-dc"]["url"]
    assert env["ONEDATA_ONEZONE_HOST"] == FACTS["zone"]["url"]
    assert env["ONEDATA_ONEPROVIDER_TOKEN"] == env["ONEDATA_ONEZONE_TOKEN"] == token
    assert env["ONEDATA_ALLOW_INSECURE_TLS"] == "false"
    assert env["SSL_CERT_FILE"] == str(home.ca_pem)
    assert env["ONEDATA_MCP_DOTENV"] == "0"


@pytest.mark.parametrize(
    ("command", "test", "name"),
    [
        ("transfer-live", "test/live/test_transfer_live.py", "TRANSFER"),
        ("owner-freed-live", "test/live/test_owner_freed_live.py", "OWNER_FREED"),
    ],
)
def test_the_transfer_live_test_gets_the_owner_and_the_writer_token_in_the_environment_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, test: str, name: str
) -> None:
    """Its probe files are written through the owner (`nordic-marine-dc`), so that a copy to the
    local provider (`vistula-dc`) has data to move."""
    tools, writer = "tok-tools-SECRET-1f2e3d", "tok-writer-SECRET-9a8b7c"
    home = valfed.Home(tmp_path)
    home.tokens.mkdir()
    home.token_file("tools").write_text(tools + "\n")
    home.token_file("writer").write_text(writer + "\n")
    monkeypatch.setattr(valfed, "facts", lambda _home: FACTS)
    runs: list[tuple[list[str], dict[str, str]]] = []

    def fake_run(argv, cwd, env):
        runs.append((argv, env))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(valfed.subprocess, "run", fake_run)

    valfed.COMMANDS[command](home)

    ((argv, env),) = runs
    assert argv[-3:] == [test, "-v", "-s"]
    assert not any(tools in part or writer in part for part in argv)
    assert env[f"ONEDATA_MCP_LIVE_{name}"] == "1"
    assert env[f"ONEDATA_MCP_LIVE_{name}_SPACE"] == valfed.LIVE_SPACE
    assert env["ONEDATA_ONEPROVIDER_HOST"] == FACTS["providers"]["vistula-dc"]["url"]
    assert env["ONEDATA_ONEPROVIDER_TOKEN"] == tools
    owner_url = FACTS["providers"]["nordic-marine-dc"]["url"]
    assert env["ONEDATA_MCP_LIVE_TRANSFER_SOURCE_HOST"] == owner_url
    assert env["ONEDATA_MCP_LIVE_TRANSFER_SOURCE_TOKEN"] == writer
    assert env["SSL_CERT_FILE"] == str(home.ca_pem)


def test_a_failed_live_test_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = valfed.Home(tmp_path)
    home.tokens.mkdir()
    home.token_file("tools").write_text("tok\n")
    monkeypatch.setattr(valfed, "facts", lambda _home: FACTS)
    monkeypatch.setattr(valfed.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1))

    with pytest.raises(valfed.ValfedError, match="the live qos test failed"):
        valfed.qos_live(home)


def test_a_live_test_refuses_the_facts_of_the_role_named_federation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run from this layout against the federation of before #42: refused, nothing run."""
    home = valfed.Home(tmp_path)
    home.tokens.mkdir()
    home.token_file("tools").write_text("tok\n")
    monkeypatch.setattr(valfed, "facts", lambda _home: OLD_FACTS)
    runs: list[object] = []
    monkeypatch.setattr(valfed.subprocess, "run", lambda *a, **k: runs.append(a))

    with pytest.raises(valfed.ValfedError, match="another layout"):
        valfed.files_live(home)
    assert runs == []


# --- the rebuild's guards (README.md, "Rebuilding the federation") ---------------------------

OLD_SERVICES = [("c1", "zone"), ("c2", "local"), ("c3", "owner")]
NEW_SERVICES = [("c1", "zone"), ("c2", "vistula-dc"), ("c3", "nordic-marine-dc")]


def test_the_layouts_own_services_and_the_janitor_pass_the_service_guard() -> None:
    valfed.require_layout_services([])
    valfed.require_layout_services(NEW_SERVICES)
    valfed.require_layout_services([*NEW_SERVICES, ("c4", "janitor")])


@pytest.mark.parametrize("command", ["up", "reset"])
def test_up_and_reset_refuse_the_role_named_federation_before_touching_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    """The routine `make valfed-up` / `valfed-reset` from this checkout against the federation
    of before #42 would make the core add the new providers beside the old ones, on the same
    ports. Refused before the load guard, the core or Docker is reached."""
    monkeypatch.setattr(valfed, "containers", lambda: OLD_SERVICES)

    def touched(*_a, **_k):
        raise AssertionError("reached past the guard")

    for name in ("guard", "fetch_core", "federation", "federation_watched", "docker"):
        monkeypatch.setattr(valfed, name, touched)

    with pytest.raises(valfed.ValfedError, match=r"\['local', 'owner'\].*README"):
        valfed.COMMANDS[command](valfed.Home(tmp_path))


def test_down_is_not_guarded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Taking any federation of the project down stays possible from this checkout."""
    home = valfed.Home(tmp_path)
    (home.core).mkdir()
    (home.core / valfed.CORE_MARK).write_text(valfed.CORE_COMMIT + "\n")
    monkeypatch.setattr(valfed, "containers", lambda: OLD_SERVICES)
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(valfed, "federation", lambda _home, *args: calls.append(args))
    monkeypatch.setattr(valfed, "PANEL_CONFIG", tmp_path / "k2val.valfed.toml")

    valfed.down(home)
    assert calls == [("down",)]


def _onezone(names: dict[str, str]):
    return lambda _home, url, _token, *a, **k: {"name": names[url.rsplit("/", 1)[-1]]}


def test_onezone_names_are_the_layouts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = valfed.Home(tmp_path)
    (home.fed / "secrets").mkdir(parents=True)
    (home.fed / "secrets" / "admin.token").write_text("admin\n")
    names = {"p-local": "vistula-dc", "p-owner": "nordic-marine-dc"}
    monkeypatch.setattr(valfed, "call", _onezone(names))
    assert valfed.onezone_names(home, FACTS) == SITES

    monkeypatch.setattr(valfed, "call", _onezone({**names, "p-owner": "owner"}))
    with pytest.raises(valfed.ValfedError, match="Onezone names the owner provider 'owner'"):
        valfed.onezone_names(home, FACTS)


def _federation(local: str, owner: str) -> SimpleNamespace:
    return SimpleNamespace(local=SimpleNamespace(name=local), owner=SimpleNamespace(name=owner))


def test_a_panel_config_of_the_role_named_federation_is_refused() -> None:
    """The config is gitignored and per checkout: one written before #42 still connects (the
    same hosts and token files) but would give `local` as the agent's site in every brief."""
    valfed.require_panel_names(_federation("vistula-dc", "nordic-marine-dc"))
    with pytest.raises(valfed.ValfedError, match="written for another federation"):
        valfed.require_panel_names(_federation("local", "owner"))


# --- the user's Onezone admin privilege for PPAM's snapshot server (design/21) ----------------


class _Zone:
    """Onezone's privileges and space listings, as `valfed.call` reaches them."""

    def __init__(self, held: list[str], listed: list[str], own: list[str], grant: bool = True):
        self.held, self.listed, self.own, self.grant = list(held), listed, own, grant
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, _home, url, token, method="GET", body=None):
        self.calls.append((method, url.split("/api/v3/onezone", 1)[1], token))
        if url.endswith("/privileges"):
            if method == "PATCH":
                if self.grant:
                    self.held += [p for p in body["grant"] if p not in self.held]
                return None
            return {"privileges": self.held}
        if url.endswith("/user/effective_spaces"):
            return {"spaces": self.own}
        if url.endswith("/onezone/spaces"):
            return {"spaces": self.listed}
        raise AssertionError(url)


def _zone_home(tmp_path: Path) -> valfed.Home:
    home = valfed.Home(tmp_path)
    (home.fed / "secrets").mkdir(parents=True)
    (home.fed / "secrets" / "admin.token").write_text("admin\n")
    home.tokens.mkdir(parents=True)
    home.token_file("tools").write_text("tools\n")
    return home


ZONE_FACTS = {**FACTS, "principals": {valfed.USER: {"user_id": "u1"}}}


def test_valfed_grants_oz_spaces_list_once_and_reads_it_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    home = _zone_home(tmp_path)
    zone = _Zone([], ["s1", "s2"], ["s1", "s2"])
    monkeypatch.setattr(valfed, "call", zone)
    valfed.ensure_zone_privileges(home, ZONE_FACTS)
    patches = [c for c in zone.calls if c[0] == "PATCH"]
    assert patches == [("PATCH", "/users/u1/privileges", "admin")]
    assert "granted ['oz_spaces_list']" in capsys.readouterr().out
    # the listings are read with the user's own token, never the admin's
    assert {c[2] for c in zone.calls if "spaces" in c[1]} == {"tools"}
    # idempotent: a second run grants nothing
    zone.calls.clear()
    valfed.ensure_zone_privileges(home, ZONE_FACTS)
    assert not [c for c in zone.calls if c[0] == "PATCH"]
    out = capsys.readouterr().out
    assert "holds ['oz_spaces_list']" in out and "the user's own 2 spaces" in out


def test_valfed_refuses_a_grant_that_does_not_hold(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(valfed, "call", _Zone([], [], [], grant=False))
    with pytest.raises(valfed.ValfedError, match="did not grant"):
        valfed.ensure_zone_privileges(_zone_home(tmp_path), ZONE_FACTS)


def test_valfed_reports_an_admin_listing_wider_than_the_users_spaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setattr(valfed, "call", _Zone(["oz_spaces_list"], ["s1", "x"], ["s1"]))
    valfed.ensure_zone_privileges(_zone_home(tmp_path), ZONE_FACTS)
    assert "WARNING the admin listing has 1 space(s)" in capsys.readouterr().out


def test_finish_grants_the_zone_privilege_after_the_tokens(monkeypatch) -> None:
    order: list[str] = []
    for name in ("apply_caps", "require_caps", "write_bundle", "status"):
        monkeypatch.setattr(valfed, name, lambda *a, n=name: order.append(n))
    monkeypatch.setattr(valfed, "facts", lambda home: {})
    monkeypatch.setattr(valfed, "ensure_tokens", lambda *a: order.append("tokens"))
    monkeypatch.setattr(valfed, "ensure_zone_privileges", lambda *a: order.append("zone"))
    monkeypatch.setattr(valfed, "write_panel_config", lambda *a: order.append("config"))
    monkeypatch.setattr(valfed, "ensure_labels", lambda *a: order.append("labels"))
    valfed.finish(None)
    assert order.index("tokens") < order.index("zone") < order.index("config")
