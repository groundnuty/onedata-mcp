"""Configuration, the host guard, secrets and spend tracking."""

from __future__ import annotations

import copy
from dataclasses import replace
from pathlib import Path

import pytest

from benchmark.k2val.config import (
    ConfigError,
    HostGuardError,
    PriceTiers,
    check_hosts,
    hostname_of,
    is_local_host,
    load_config,
    parse_config,
    read_federation_secrets,
    read_model_key,
)
from benchmark.k2val.secrets import (
    MASK,
    MASKER,
    SecretFileError,
    SecretStr,
    read_secret_file,
    redact,
    say,
)
from benchmark.k2val.spend import SpendTracker
from benchmark.llm_adapters.anthropic_api import AdapterStop
from test.unit.k2val.conftest import KEY_ANTHROPIC, TOKEN_LOCAL, TOKEN_OWNER, raw_config

EXAMPLE = Path(__file__).resolve().parents[3] / "benchmark/k2val/k2val.toml.example"


# --- the host guard ----------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:8443",
        "http://localhost",
        "https://oneprovider.vistula.datahub.test",
        "https://ONEPROVIDER.VISTULA.DATAHUB.TEST.",
    ],
)
def test_local_hosts_pass(url: str) -> None:
    check_hosts({"x": url})


@pytest.mark.parametrize(
    "url",
    [
        "https://data.spice-platform.eu",
        "https://127.0.0.1.evil.example",
        "https://evil.example/.datahub.test",
        "https://evil.datahub.test.evil.example",
        "https://datahub.test",
        "https://user:pw@127.0.0.1",
        "127.0.0.1:8443",
        "https://[::1]:8443",
        "",
    ],
)
def test_non_local_hosts_are_refused(url: str) -> None:
    with pytest.raises(HostGuardError, match="refusing to run"):
        check_hosts({"federation.local.host": url})


def test_the_guard_names_the_key_and_never_echoes_credentials_in_a_url() -> None:
    with pytest.raises(HostGuardError) as err:
        check_hosts({"federation.owner.host": "https://user:supersecret@127.0.0.1"})
    assert "federation.owner.host" in str(err.value)
    assert "supersecret" not in str(err.value)


def test_helpers() -> None:
    assert hostname_of("https://A.b.example:99/x") == "a.b.example"
    assert hostname_of("ftp://127.0.0.1") is None
    assert is_local_host("localhost") and not is_local_host(None)


@pytest.mark.parametrize("which", ["onezone", "local", "owner"])
def test_every_federation_host_is_guarded_the_zone_too(secret_files, which: str) -> None:
    raw = raw_config(secret_files)
    if which == "onezone":
        raw["federation"]["onezone"]["host"] = "https://onezone.example.org"
    else:
        raw["federation"][which]["host"] = "https://op.example.org"
    with pytest.raises(HostGuardError):
        parse_config(raw)


# --- parsing --------------------------------------------------------------------------


def test_the_panel_models_and_their_settings(cfg) -> None:
    m = cfg.models
    assert m["glm"].top_p == 0.95 and m["glm"].temperature == 1.0
    assert m["glm"].extra_body == {}  # reasoning stays at the server default
    assert m["qwen36"].top_p is None and m["qwen36"].extra_body == {}
    assert m["haiku-low"].effort == "low" and m["haiku-high"].effort == "high"
    assert m["sonnet-medium"].control and m["sonnet-medium"].api_id == "claude-sonnet-5-5"
    assert m["gpt-luna-low"].is_cli


def test_qwencoder_sampling_goes_to_the_right_places(secret_files) -> None:
    raw = raw_config(secret_files)
    raw["models"]["qwencoder"] = {
        "backend": "openai_compat",
        "api_id": "Qwen/Qwen3-Coder-30B-A3B-Instruct",
        "space": "k2val-qwencoder",
        "base_url": "https://llmlab.example/api/v1",
        "key_file": str(secret_files["lk"]),
        "sampling": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "repetition_penalty": 1.05},
    }
    conf = parse_config(raw).models["qwencoder"]
    assert (conf.temperature, conf.top_p) == (0.7, 0.8)
    assert conf.extra_body == {"top_k": 20, "repetition_penalty": 1.05}


def test_the_example_config_is_valid_and_lists_every_config_and_space() -> None:
    cfg = load_config(EXAMPLE)
    assert set(cfg.models) == {
        "sonnet-medium",
        "glm",
        "qwen36",
        "qwencoder",
        "deepseek",
        "gemma",
        "qwen4",
        "nanbeige",
        "inkling",
        "bielik",
        "llama33",
        "deepseek41",
        "granite",
        "ministral",
        "gemma-e4b",
        "phi4mini",
        "glm47",
        "granite41",
        "devstral2",
        "haiku-low",
        "haiku-medium",
        "haiku-high",
        "gpt-luna-low",
        "gemini-flash-low",
        "sonnet-low",
        "sonnet-default",
        "agy-gemini-low",
        "sonnet56",
        "qwen38",
        "lfm3",
        "fake-nothing",
        "fake-done",
        "solver",
    }
    assert {m.space for m in cfg.models.values()} == {
        "k2val-fake-nothing",
        "k2val-fake-done",
        "k2val-solver",
        "k2val-sonnet",
        "k2val-glm",
        "k2val-qwen36",
        "k2val-qwencoder",
        "k2val-deepseek",
        "k2val-gemma",
        "k2val-qwen4",
        "k2val-nanbeige",
        "k2val-inkling",
        "k2val-bielik",
        "k2val-llama33",
        "k2val-deepseek41",
        "k2val-granite",
        "k2val-ministral",
        "k2val-gemma-e4b",
        "k2val-phi4mini",
        "k2val-glm47",
        "k2val-granite41",
        "k2val-devstral2",
        "k2val-haiku-low",
        "k2val-haiku-medium",
        "k2val-haiku-high",
        "k2val-gpt",
        "k2val-gemini",
        "k2val-sonnet-low",
        "k2val-sonnet-default",
        "k2val-agy-gemini-low",
        "k2val-claude-sonnet56",
        "k2val-qwen38",
        "k2val-lfm3",
    }
    assert cfg.models["deepseek"].api_id == "deepseek-ai/DeepSeek-V4-Flash-0731"
    assert cfg.models["deepseek"].top_p == 0.95
    assert cfg.models["qwencoder"].extra_body == {"top_k": 20, "repetition_penalty": 1.05}
    assert cfg.models["sonnet-medium"].control
    assert cfg.spend.cap_usd == 50.0 and cfg.spend.reserve_usd == 0.5
    assert cfg.limits.concurrency_per_model == 1
    assert cfg.jail.wrapper == ""  # the CLI legs are off until a wrapper is set
    # no secret in the example: only placeholder paths
    assert "SECRET" not in EXAMPLE.read_text()


def test_the_example_agy_config_is_the_cheapest_google_model_at_its_lowest_setting() -> None:
    """The PPAM re-run's Google leg (design/21): Gemini 4 Hydrogen, the lowest-priced of the
    Google models agy offers this sign-in, at Low, the slug agy's model listing gives. A CLI leg:
    jailed, no key file, its own space."""
    agy = load_config(EXAMPLE).models["agy-gemini-low"]
    assert (agy.backend, agy.binary, agy.api_id) == ("agy", "agy", "gemini-4-hydrogen-low")
    assert agy.effort == "low" and agy.reasoning_effort == ""
    assert agy.is_cli and not (agy.control or agy.key_file or agy.price)
    assert agy.space == "k2val-agy-gemini-low"


def test_the_example_gemma_config_is_ppams_gemma_on_llm_lab() -> None:
    """PPAM's Gemma leg sent temperature 1.0 and max_tokens 4096; the server's defaults (the
    model's generation_config.json) gave top_p 0.95 and top_k 64, pinned here. Same base URL and
    key file as the other LLM Lab configs."""
    cfg = load_config(EXAMPLE)
    gemma, glm = cfg.models["gemma"], cfg.models["glm"]
    assert (gemma.backend, gemma.api_id) == ("openai_compat", "google/gemma-4-31B")
    assert (gemma.base_url, gemma.key_file) == (glm.base_url, glm.key_file)
    assert (gemma.temperature, gemma.top_p) == (1.0, 0.95)
    assert gemma.extra_body == {"top_k": 64}  # vLLM's field, sent in extra_body
    assert gemma.max_tokens == 4096
    assert not gemma.control and not gemma.is_anthropic and not gemma.is_cli


def test_gemmas_settings_reach_its_adapter_and_no_spend_is_counted(secret_files) -> None:
    from benchmark.k2val.legs import make_api_adapter_factory
    from benchmark.llm_adapters import OpenAICompatAdapter

    raw = raw_config(secret_files)
    raw["models"]["gemma"] = {
        "backend": "openai_compat",
        "api_id": "google/gemma-4-31B",
        "space": "k2val-gemma",
        "base_url": "https://llmlab.example/api/v1",
        "key_file": str(secret_files["lk"]),
        "max_tokens": 4096,
        "sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 64},
    }
    cfg = parse_config(raw)
    costs: list[float] = []
    adapter = make_api_adapter_factory(cfg, None)(cfg.models["gemma"], costs.append)

    assert isinstance(adapter, OpenAICompatAdapter)
    llm = adapter.config
    assert (llm.model_id, llm.api_base) == ("google/gemma-4-31B", "https://llmlab.example/api/v1")
    assert (llm.temperature, llm.top_p, llm.extra) == (1.0, 0.95, {"top_k": 64})
    assert llm.max_tokens == 4096
    assert llm.max_tool_rounds == cfg.limits.max_tool_rounds
    assert costs == []  # an LLM Lab config: nothing is priced or put in the spend ledger


# --- the small-model probes (design/10, "The small-model probes") ---------------------------

LOOPBACK = "http://127.0.0.1:29920/v1"
LOOPBACK_KEY = "<loopback key dir>/study.key"


def test_the_example_qwen4_config_pins_the_cards_thinking_mode_sampling() -> None:
    """Qwen4's card, thinking mode: temperature 1.0, top_p 0.95, top_k 20, min_p 0.0,
    presence_penalty 0.0, repetition_penalty 1.0. max_tokens 8192 (a 65536 context)."""
    qwen4 = load_config(EXAMPLE).models["qwen4"]
    assert (qwen4.backend, qwen4.api_id) == ("openai_compat", "Qwen/Qwen4-35B-A3B")
    assert (qwen4.space, qwen4.base_url, qwen4.key_file) == ("k2val-qwen4", LOOPBACK, LOOPBACK_KEY)
    assert (qwen4.temperature, qwen4.top_p) == (1.0, 0.95)
    assert qwen4.extra_body == {
        "top_k": 20,
        "min_p": 0.0,
        "presence_penalty": 0.0,
        "repetition_penalty": 1.0,
    }
    assert (qwen4.max_tokens, qwen4.served_context) == (8192, 65536)
    assert not (qwen4.control or qwen4.is_anthropic or qwen4.is_cli or qwen4.thinking)


def test_the_example_nanbeige_config_is_the_cards_agentic_row_with_top_k_pinned() -> None:
    """The card's "Agentic and tool-use tasks" row: temperature 1.0, top_p 0.95; top_k 20 from
    the model's generation config (whose temperature, 0.6, is the chat setting: not sent)."""
    nanbeige = load_config(EXAMPLE).models["nanbeige"]
    assert (nanbeige.backend, nanbeige.api_id) == ("openai_compat", "Nanbeige/Nanbeige4.3-3B")
    assert (nanbeige.space, nanbeige.base_url) == ("k2val-nanbeige", LOOPBACK)
    assert nanbeige.key_file == LOOPBACK_KEY
    assert (nanbeige.temperature, nanbeige.top_p, nanbeige.extra_body) == (1.0, 0.95, {"top_k": 20})
    assert (nanbeige.max_tokens, nanbeige.served_context) == (16000, 131072)


def test_the_example_inkling_config_sends_temperature_only() -> None:
    """Inkling's card gives no sampling settings: temperature 1.0 and nothing else."""
    inkling = load_config(EXAMPLE).models["inkling"]
    assert (inkling.backend, inkling.api_id) == ("openai_compat", "thinkingmachines/Inkling-2-Mini")
    assert (inkling.space, inkling.base_url) == ("k2val-inkling", LOOPBACK)
    assert inkling.key_file == LOOPBACK_KEY
    assert (inkling.temperature, inkling.top_p, inkling.extra_body) == (1.0, None, {})
    assert (inkling.max_tokens, inkling.served_context) == (16000, 262144)


def test_no_earlier_config_states_a_served_context() -> None:
    """Unset, a `length` finish is never read as the context's limit: the earlier configs keep
    the reading they had, and so do two of the LLM Lab trio, whose context LLM Lab's listing does
    not give (max_model_len null, 2026-12-17). Bielik's was stated since by the server's own
    refusal ("maximum context length is 32768 tokens", phase A; design/21)."""
    models = load_config(EXAMPLE).models
    stated = {name for name, m in models.items() if m.served_context is not None}
    # the small-model probes, the two of the HPC four whose context the framework stated,
    # Bielik (the coordinator's decision, 2026-12-18), and the two of PPAM's own models that the
    # operator gave 32768 for (phase C, 2026-12-22), and glm47, agreed with the serving side since,
    # and lfm3 (the HPC team, 2026-12-24)
    assert stated == {
        "qwen4",
        "nanbeige",
        "inkling",
        "granite",
        "ministral",
        "bielik",
        "granite41",
        "devstral2",
        "glm47",
        "lfm3",
    }
    assert models["bielik"].served_context == 32768
    assert all(models[name].served_context is None for name in ("llama33", "deepseek41"))
    assert all(models[name].served_context is None for name in ("gemma-e4b", "phi4mini"))
    assert models["glm47"].served_context == 65536


@pytest.mark.parametrize("value", [0, -1, "65536", 6.5e4, True])
def test_a_served_context_must_be_a_positive_whole_number(secret_files, value) -> None:
    raw = raw_config(secret_files)
    raw["models"]["glm"]["served_context"] = value
    with pytest.raises(ConfigError, match="served_context must be a positive number of tokens"):
        parse_config(raw)


def test_min_p_and_presence_penalty_go_in_extra_body(secret_files) -> None:
    raw = raw_config(secret_files)
    raw["models"]["glm"]["sampling"] = {"temperature": 1.0, "min_p": 0.0, "presence_penalty": 1.5}
    conf = parse_config(raw).models["glm"]
    assert conf.temperature == 1.0 and conf.top_p is None
    assert conf.extra_body == {"min_p": 0.0, "presence_penalty": 1.5}


@pytest.mark.parametrize("name", ["qwen4", "nanbeige", "inkling"])
def test_the_small_models_settings_reach_their_adapter(secret_files, name) -> None:
    from benchmark.k2val.legs import make_api_adapter_factory
    from benchmark.llm_adapters import OpenAICompatAdapter

    example = load_config(EXAMPLE).models[name]
    raw = raw_config(secret_files)
    raw["models"][name] = {
        "backend": "openai_compat",
        "api_id": example.api_id,
        "space": example.space,
        "base_url": example.base_url,
        "key_file": str(secret_files["lk"]),
        "max_tokens": example.max_tokens,
        "served_context": example.served_context,
        "sampling": {
            "temperature": example.temperature,
            **({"top_p": example.top_p} if example.top_p is not None else {}),
            **example.extra_body,
        },
    }
    cfg = parse_config(raw)
    costs: list[float] = []
    adapter = make_api_adapter_factory(cfg, None)(cfg.models[name], costs.append)

    assert isinstance(adapter, OpenAICompatAdapter)
    llm = adapter.config
    assert (llm.model_id, llm.api_base) == (example.api_id, LOOPBACK)
    assert (llm.temperature, llm.top_p, llm.extra) == (
        example.temperature,
        example.top_p,
        example.extra_body,
    )
    assert (llm.max_tokens, llm.served_context) == (example.max_tokens, example.served_context)
    assert costs == []


# --- the HPC four (design/10, "The HPC four") ---------------------------------------------------

# config -> (served id, temperature, top_p, extra_body, served_context): each model's card
HPC4 = {
    "granite": ("ibm-granite/granite-4.2-8b", 1.0, 0.95, {}, 65536),
    "ministral": ("mistralai/Ministral-3-8B-Instruct-2512", 0.05, None, {}, 65536),
    "gemma-e4b": ("google/gemma-4-E4B-it", 1.0, 0.95, {"top_k": 64}, None),
    "phi4mini": ("microsoft/Phi-4-mini-instruct", 0.0, None, {}, None),
}


@pytest.mark.parametrize(("name", "expected"), sorted(HPC4.items()))
def test_the_example_hpc_four_configs_carry_each_cards_sampling_on_the_loopback(
    name, expected
) -> None:
    """The same base URL and key file as qwen4, nanbeige and inkling, each with its own space and
    the panel's 16000 `max_tokens`; the served context is stated for granite and ministral only
    (the framework gave 65536 for those), and thinking is left at each model's default."""
    models = load_config(EXAMPLE).models
    api_id, temperature, top_p, extra_body, served_context = expected
    conf = models[name]
    assert (conf.backend, conf.api_id, conf.space) == ("openai_compat", api_id, f"k2val-{name}")
    assert (conf.base_url, conf.key_file) == (LOOPBACK, LOOPBACK_KEY)
    assert (conf.temperature, conf.top_p, conf.extra_body) == (temperature, top_p, extra_body)
    assert (conf.max_tokens, conf.served_context) == (16000, served_context)
    assert not (conf.control or conf.is_anthropic or conf.is_claude_sdk or conf.is_cli)
    assert not conf.thinking


def test_granite_runs_as_served_with_thinking_on_and_nothing_sent_to_change_it() -> None:
    """Granite 4.2 reasons by default (`enable_thinking` true in its template). The config sends
    no `chat_template_kwargs`: `enable_thinking: false` is a possible second config, not this one
    (design/10, "The HPC four")."""
    granite = load_config(EXAMPLE).models["granite"]
    assert "chat_template_kwargs" not in granite.extra_body
    assert granite.extra_body == {} and not granite.thinking


def test_the_gemma_contrast_has_gemma_4_31bs_sampling_and_its_own_max_tokens() -> None:
    models = load_config(EXAMPLE).models
    big, small = models["gemma"], models["gemma-e4b"]
    assert (big.temperature, big.top_p, big.extra_body) == (
        small.temperature,
        small.top_p,
        small.extra_body,
    )
    assert (big.max_tokens, small.max_tokens) == (4096, 16000)  # PPAM's cap, and the panel's


def test_ministrals_temperature_is_below_the_cards_bound_and_phi_is_greedy() -> None:
    """The Ministral card: "a temperature below 0.1" (its examples use 0.15). The Phi-4-mini
    card gives no sampling and its examples use 0.0; the loader would default to 1.0, so it is
    set explicitly."""
    models = load_config(EXAMPLE).models
    assert 0.0 < models["ministral"].temperature < 0.1
    assert models["phi4mini"].temperature == 0.0


@pytest.mark.parametrize("name", sorted(HPC4))
def test_the_hpc_fours_settings_reach_their_adapter(secret_files, name) -> None:
    from benchmark.k2val.legs import make_api_adapter_factory
    from benchmark.llm_adapters import OpenAICompatAdapter

    example = load_config(EXAMPLE).models[name]
    raw = raw_config(secret_files)
    raw["models"][name] = {
        "backend": "openai_compat",
        "api_id": example.api_id,
        "space": example.space,
        "base_url": example.base_url,
        "key_file": str(secret_files["lk"]),
        "max_tokens": example.max_tokens,
        **({"served_context": example.served_context} if example.served_context else {}),
        "sampling": {
            "temperature": example.temperature,
            **({"top_p": example.top_p} if example.top_p is not None else {}),
            **example.extra_body,
        },
    }
    cfg = parse_config(raw)
    adapter = make_api_adapter_factory(cfg, None)(cfg.models[name], lambda c: None)

    assert isinstance(adapter, OpenAICompatAdapter)
    llm = adapter.config
    assert (llm.model_id, llm.api_base) == (example.api_id, LOOPBACK)
    assert (llm.temperature, llm.top_p, llm.extra) == (
        example.temperature,
        example.top_p,
        example.extra_body,
    )
    assert (llm.max_tokens, llm.served_context) == (example.max_tokens, example.served_context)


# --- PPAM's own models, for phase C (design/23, "Phase C") ----------------------------------

# config -> (served id, max_tokens, served_context): PPAM sent temperature 1.0 and nothing else
PPAM_OWN = {
    "glm47": ("zai-org/GLM-4.7-Flash", 16000, 65536),
    "granite41": ("ibm-granite/granite-4.1-30b", 4096, 32768),
    "devstral2": ("mistralai/Devstral-2-123B-Instruct-2512", 8192, 32768),
}


@pytest.mark.parametrize(("name", "expected"), sorted(PPAM_OWN.items()))
def test_the_example_phase_c_configs_send_ppams_sampling_on_the_loopback(name, expected) -> None:
    """The same base URL and key file as the HPC four, each with its own space; the sampling is
    what PPAM's request carried (temperature 1.0 and nothing else: no top_p, no top_k, no
    chat-template switch), and thinking is left at each model's default."""
    models = load_config(EXAMPLE).models
    api_id, max_tokens, served_context = expected
    conf = models[name]
    assert (conf.backend, conf.api_id, conf.space) == ("openai_compat", api_id, f"k2val-{name}")
    assert (conf.base_url, conf.key_file) == (LOOPBACK, LOOPBACK_KEY)
    assert (conf.temperature, conf.top_p, conf.extra_body) == (1.0, None, {})
    assert (conf.max_tokens, conf.served_context) == (max_tokens, served_context)
    assert not (conf.control or conf.is_anthropic or conf.is_claude_sdk or conf.is_cli)
    assert not conf.thinking


def test_phase_cs_temperature_is_the_default_of_ppams_own_config_class() -> None:
    """PPAM's panel entries set no temperature: `LLMConfig`'s default of 1.0 went on every
    request (benchmark/panel.py at 08e201b; this checkout keeps that class)."""
    from benchmark.llm_adapters import LLMConfig

    default = LLMConfig(name="x")
    models = load_config(EXAMPLE).models
    assert all(models[name].temperature == default.temperature == 1.0 for name in PPAM_OWN)


def test_phase_cs_caps_are_ppams_where_the_context_allows_and_stay_inside_it() -> None:
    """Granite's 4096 is the default of PPAM's local-vLLM cap and Devstral's 8192 its .env's
    setting; GLM's 32768 (`LLMConfig`'s default, no override in PPAM's panel) never bound, and the
    panel's 16000 is sent. Where a context is stated, the cap leaves at least half of it for the
    prompt."""
    from benchmark.llm_adapters import LLMConfig

    models = load_config(EXAMPLE).models
    assert LLMConfig(name="x").max_tokens == 32768  # what PPAM's GLM ran at
    assert models["glm47"].max_tokens == 16000 < LLMConfig(name="x").max_tokens
    assert (models["granite41"].max_tokens, models["devstral2"].max_tokens) == (4096, 8192)
    contexts = {"glm47": 65536, "granite41": 32768, "devstral2": 32768}
    for name, context in contexts.items():
        conf = models[name]
        assert conf.served_context == context
        assert conf.max_tokens <= conf.served_context // 2


@pytest.mark.parametrize("name", sorted(PPAM_OWN))
def test_the_phase_c_configs_settings_reach_their_adapter(secret_files, name) -> None:
    from benchmark.k2val.legs import make_api_adapter_factory
    from benchmark.llm_adapters import OpenAICompatAdapter

    example = load_config(EXAMPLE).models[name]
    raw = raw_config(secret_files)
    raw["models"][name] = {
        "backend": "openai_compat",
        "api_id": example.api_id,
        "space": example.space,
        "base_url": example.base_url,
        "key_file": str(secret_files["lk"]),
        "max_tokens": example.max_tokens,
        **({"served_context": example.served_context} if example.served_context else {}),
        "sampling": {"temperature": example.temperature},
    }
    cfg = parse_config(raw)
    adapter = make_api_adapter_factory(cfg, None)(cfg.models[name], lambda c: None)

    assert isinstance(adapter, OpenAICompatAdapter)
    llm = adapter.config
    assert (llm.model_id, llm.api_base) == (example.api_id, LOOPBACK)
    assert (llm.temperature, llm.top_p, llm.extra) == (1.0, None, {})
    assert (llm.max_tokens, llm.served_context) == (example.max_tokens, example.served_context)


# --- the newest models, for round 3 (design/23, "Round 3") ----------------------------------


def test_the_example_sonnet56_is_sonnet_default_with_the_model_and_the_space_changed() -> None:
    """No effort set, and nothing else differs: every other setting is `sonnet-default`'s."""
    models = load_config(EXAMPLE).models
    old, new = models["sonnet-default"], models["sonnet56"]
    assert (new.api_id, new.space, new.effort) == (
        "claude-sonnet-5-6",
        "k2val-claude-sonnet56",
        "default",
    )
    assert new == replace(old, name="sonnet56", api_id=new.api_id, space=new.space)


@pytest.mark.parametrize("name", ["sonnet56", "qwen38", "lfm3"])
def test_a_newest_models_example_space_begins_no_other_and_begins_with_no_other(name) -> None:
    models = load_config(EXAMPLE).models
    space = models[name].space
    others = [m.space for n, m in models.items() if n != name]
    assert not [o for o in others if o.startswith(space) or space.startswith(o)]


def test_the_example_qwen38_carries_the_cards_thinking_mode_sampling_on_llm_lab() -> None:
    """The card's thinking-mode set, all six (its generation_config.json agrees on the three it
    holds), its `max_tokens` of 32768, no served context (LLM Lab's list gives none), and no
    chat-template switch: thinking stays at the model's default."""
    models = load_config(EXAMPLE).models
    conf, glm = models["qwen38"], models["glm"]
    assert (conf.backend, conf.api_id, conf.space) == (
        "openai_compat",
        "Qwen/Qwen3.8-27B",
        "k2val-qwen38",
    )
    assert (conf.base_url, conf.key_file) == (LLM_LAB, glm.key_file)
    assert (conf.temperature, conf.top_p) == (1.0, 0.95)
    assert conf.extra_body == {
        "top_k": 20,
        "min_p": 0.0,
        "presence_penalty": 0.0,
        "repetition_penalty": 1.0,
    }
    assert (conf.max_tokens, conf.served_context) == (32768, None)
    assert not (conf.control or conf.is_anthropic or conf.is_claude_sdk or conf.is_cli)
    assert not conf.thinking


def test_qwen38s_settings_reach_its_adapter(secret_files) -> None:
    from benchmark.k2val.legs import make_api_adapter_factory
    from benchmark.llm_adapters import OpenAICompatAdapter

    example = load_config(EXAMPLE).models["qwen38"]
    raw = raw_config(secret_files)
    raw["models"]["qwen38"] = {
        "backend": "openai_compat",
        "api_id": example.api_id,
        "space": example.space,
        "base_url": example.base_url,
        "key_file": str(secret_files["lk"]),
        "max_tokens": example.max_tokens,
        "sampling": {
            "temperature": example.temperature,
            "top_p": example.top_p,
            **example.extra_body,
        },
    }
    cfg = parse_config(raw)
    adapter = make_api_adapter_factory(cfg, None)(cfg.models["qwen38"], lambda c: None)

    assert isinstance(adapter, OpenAICompatAdapter)
    llm = adapter.config
    assert (llm.model_id, llm.api_base) == ("Qwen/Qwen3.8-27B", LLM_LAB)
    assert (llm.temperature, llm.top_p, llm.extra) == (1.0, 0.95, example.extra_body)
    assert (llm.max_tokens, llm.served_context) == (32768, None)


# --- LFM3-1.7B on the HPC endpoint (design/23, "Phase C") -------------------------------------


def test_the_example_lfm3_sends_its_temperature_and_leaves_the_rest_to_the_server() -> None:
    """The request carries the card's temperature alone: the server applies the checkpoint's
    generation_config.json (top_k 50, repetition_penalty 1.1) to what a request does not set, so
    a top_p, top_k or penalty here would override it. The endpoint and key file of `glm47`, the
    served context 65536 and the panel's 16000 for a reply with its reasoning."""
    models = load_config(EXAMPLE).models
    conf, glm = models["lfm3"], models["glm47"]
    assert (conf.backend, conf.api_id, conf.space) == (
        "openai_compat",
        "LiquidAI/LFM3-1.7B",
        "k2val-lfm3",
    )
    assert (conf.base_url, conf.key_file) == (glm.base_url, glm.key_file)
    assert (conf.temperature, conf.top_p, conf.extra_body) == (0.1, None, {})
    assert (conf.max_tokens, conf.served_context) == (16000, 65536)
    assert not (conf.control or conf.thinking or conf.reasoning_effort or conf.is_cli)


# --- the LLM Lab trio (design/10, "The LLM Lab trio") ---------------------------------------

LLM_LAB = "https://llmlab.plgrid.pl/api/v1"
# config -> (served id, space, temperature, top_p): each model's card or generation config
TRIO = {
    "bielik": ("speakleash/Bielik-11B-v3.2-Instruct", "k2val-bielik", 0.3, None),
    "llama33": ("meta-llama/Llama-3.3-70B-Instruct", "k2val-llama33", 0.6, 0.9),
    "deepseek41": ("deepseek-ai/DeepSeek-V4.1-Flash-1017", "k2val-deepseek41", 1.0, 1.0),
}


@pytest.mark.parametrize(("name", "expected"), sorted(TRIO.items()))
def test_the_example_trio_configs_carry_each_models_sampling_on_llm_lab(name, expected) -> None:
    """Same base URL and key file as the other LLM Lab configs; each with its own space, the
    panel's 16000 `max_tokens`, no stated served context but Bielik's (LLM Lab's listing gives
    no max_model_len for them; Bielik's server stated its own in phase A) and nothing in
    extra_body."""
    models = load_config(EXAMPLE).models
    api_id, space, temperature, top_p = expected
    conf, glm = models[name], models["glm"]
    assert (conf.backend, conf.api_id, conf.space) == ("openai_compat", api_id, space)
    assert (conf.base_url, conf.key_file) == (LLM_LAB, glm.key_file)
    assert (conf.temperature, conf.top_p, conf.extra_body) == (temperature, top_p, {})
    # Bielik's context, stated by the server's own refusal in phase A (design/21)
    context = 32768 if name == "bielik" else None
    assert (conf.max_tokens, conf.served_context) == (16000, context)
    assert not (conf.control or conf.is_anthropic or conf.is_claude_sdk or conf.is_cli)
    assert not conf.thinking


def test_the_new_deepseek_keeps_the_old_one_unchanged_beside_it() -> None:
    """`deepseek` (V4-Flash-0731) stays for continuity; V4.1-Flash-1017's card says top_p 1.0."""
    models = load_config(EXAMPLE).models
    assert models["deepseek"].api_id == "deepseek-ai/DeepSeek-V4-Flash-0731"
    assert (models["deepseek"].temperature, models["deepseek"].top_p) == (1.0, 0.95)
    assert models["deepseek"].space == "k2val-deepseek"
    assert models["deepseek41"].api_id != models["deepseek"].api_id
    assert models["deepseek41"].space != models["deepseek"].space


@pytest.mark.parametrize(("name", "expected"), sorted(TRIO.items()))
def test_the_trios_settings_reach_their_adapter(secret_files, name, expected) -> None:
    from benchmark.k2val.legs import make_api_adapter_factory
    from benchmark.llm_adapters import OpenAICompatAdapter

    api_id, space, temperature, top_p = expected
    example = load_config(EXAMPLE).models[name]
    raw = raw_config(secret_files)
    raw["models"][name] = {
        "backend": "openai_compat",
        "api_id": example.api_id,
        "space": example.space,
        "base_url": example.base_url,
        "key_file": str(secret_files["lk"]),
        "max_tokens": example.max_tokens,
        "sampling": {
            "temperature": example.temperature,
            **({"top_p": example.top_p} if example.top_p is not None else {}),
        },
    }
    cfg = parse_config(raw)
    costs: list[float] = []
    adapter = make_api_adapter_factory(cfg, None)(cfg.models[name], costs.append)

    assert isinstance(adapter, OpenAICompatAdapter)
    llm = adapter.config
    assert (llm.model_id, llm.api_base) == (api_id, LLM_LAB)
    assert (llm.temperature, llm.top_p, llm.extra) == (temperature, top_p, {})
    assert (llm.max_tokens, llm.served_context) == (16000, None)
    assert costs == []  # an LLM Lab config: nothing is priced or put in the spend ledger


@pytest.mark.parametrize("value", [0, 2, 9])
def test_concurrency_per_config_is_one_and_cannot_be_raised(secret_files, value) -> None:
    raw = raw_config(secret_files)
    raw["run"]["concurrency_per_model"] = value
    with pytest.raises(ConfigError, match="concurrency_per_model must be 1"):
        parse_config(raw)
    raw["run"]["concurrency_per_model"] = 1
    assert parse_config(raw).limits.concurrency_per_model == 1
    del raw["run"]["concurrency_per_model"]
    assert parse_config(raw).limits.concurrency_per_model == 1


def test_the_spend_cap_is_a_config_value_with_a_default_of_50(secret_files) -> None:
    raw = raw_config(secret_files)
    del raw["spend"]
    assert parse_config(raw).spend.cap_usd == 50.0
    raw["spend"] = {"cap_usd": 7.5}
    assert parse_config(raw).spend.cap_usd == 7.5


@pytest.mark.parametrize(
    ("mutate", "needle"),
    [
        (lambda r: r["models"]["glm"].update(backend="nope"), "backend"),
        (lambda r: r["models"]["glm"].update(space="k2val-qwen36"), "own space"),
        (lambda r: r["models"]["glm"].pop("base_url"), "needs base_url"),
        (lambda r: r["models"]["haiku-low"].pop("price"), "needs key_file, effort and"),
        # min_p is known since Qwen4's config (it goes in extra_body); typical_p is not
        (lambda r: r["models"]["glm"]["sampling"].update(typical_p=0.9), "unknown keys"),
        (lambda r: r["models"].clear(), "empty"),
        (lambda r: r["federation"].pop("owner"), "federation.owner"),
    ],
)
def test_config_errors_name_the_key(secret_files, mutate, needle: str) -> None:
    raw = copy.deepcopy(raw_config(secret_files))
    mutate(raw)
    with pytest.raises(ConfigError, match=needle):
        parse_config(raw)


def test_price_tiers() -> None:
    p = PriceTiers(0.10, 0.50, 0.50, 2.50, 200_000)
    assert p.cost(100_000, 1_000_000) == pytest.approx(0.01 + 0.50)  # low tier
    assert p.cost(200_001, 1_000_000) == pytest.approx(0.50 * 0.200001 + 2.50)  # high tier
    assert p.cost(200_000, 0) == pytest.approx(0.02)  # the boundary is in the low tier


# --- secrets ----------------------------------------------------------------------------


def test_secret_files_are_read_at_run_time_and_masked(cfg) -> None:
    secrets = read_federation_secrets(cfg.federation)
    assert secrets.local_token.reveal() == TOKEN_LOCAL
    assert secrets.onezone_token.reveal() == TOKEN_LOCAL  # defaults to the local provider's
    assert TOKEN_OWNER not in repr(secrets) and TOKEN_LOCAL not in repr(secrets)
    assert (
        redact(f"auth {TOKEN_LOCAL} failed for {TOKEN_OWNER}") == f"auth {MASK} failed for {MASK}"
    )
    assert read_model_key(cfg.models["haiku-low"]).reveal() == KEY_ANTHROPIC
    assert KEY_ANTHROPIC not in redact(f"key={KEY_ANTHROPIC}")


def test_masker_catches_escaped_and_url_encoded_forms() -> None:
    MASKER.register('tok"en/with spaces&more')
    assert "with spaces" not in redact('{"k": "tok\\"en/with spaces&more"}')
    assert "with%20spaces" not in redact("?t=tok%22en%2Fwith%20spaces%26more")


def test_short_values_are_not_registered_so_text_is_not_corrupted() -> None:
    MASKER.register("abc")
    assert redact("abc abc") == "abc abc"


def test_secret_str_shows_nothing() -> None:
    s = SecretStr("hunter2hunter2")
    assert "hunter2" not in repr(s) and "hunter2" not in str(s) and "hunter2" not in f"{s}"


def test_a_bad_secret_file_error_never_holds_content(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.write_text("  \n")
    with pytest.raises(SecretFileError, match="empty"):
        read_secret_file(empty)
    with pytest.raises(SecretFileError, match="cannot read"):
        read_secret_file(tmp_path / "missing")


def test_say_redacts(capsys, cfg) -> None:
    read_federation_secrets(cfg.federation)
    say(f"the token is {TOKEN_LOCAL}")
    out = capsys.readouterr().out
    assert TOKEN_LOCAL not in out and MASK in out


# --- spend ------------------------------------------------------------------------------

PRICE = PriceTiers(0.10, 0.50, 0.50, 2.50)


def test_spend_is_recorded_per_call_and_the_run_total_is_kept(tmp_path: Path) -> None:
    t = SpendTracker(50.0, 0.5, tmp_path)

    c1 = t.record("haiku-low", "msg_1", 100_000, 0, PRICE)
    t.record("sonnet-medium", "msg_2", 0, 100_000, PRICE)

    assert c1 == pytest.approx(0.01)
    assert t.spent_usd == pytest.approx(0.06)
    assert t.per_model == {"haiku-low": pytest.approx(0.01), "sonnet-medium": pytest.approx(0.05)}
    rows = (tmp_path / "spend.jsonl").read_text().splitlines()
    assert len(rows) == 2 and '"run_total_usd"' in rows[1]
    # a resumed run reloads its spend: the cap is per run id, not per process
    assert SpendTracker(50.0, 0.5, tmp_path).spent_usd == pytest.approx(0.06)


def test_a_trial_is_refused_when_spend_plus_the_reserve_would_exceed_the_cap() -> None:
    t = SpendTracker(cap_usd=1.0, reserve_usd=0.5)
    assert t.try_begin_trial()  # 0 + 0.5 <= 1.0
    t.end_trial()
    t.record("m", "r", 0, 1_000_000, PriceTiers(0, 0.6, 0, 0.6))  # spend 0.6
    assert not t.try_begin_trial()  # 0.6 + 0.5 > 1.0
    assert t.in_flight == 0  # a refusal reserves nothing


def test_exactly_the_cap_with_the_reserve_still_starts() -> None:
    t = SpendTracker(cap_usd=1.0, reserve_usd=0.5)
    t.record("m", "r", 0, 1_000_000, PriceTiers(0, 0.5, 0, 0.5))  # spend 0.5
    assert t.try_begin_trial()  # 0.5 + 0.5 == 1.0, not above


def test_trials_in_flight_count_against_the_cap() -> None:
    t = SpendTracker(cap_usd=1.0, reserve_usd=0.5)
    assert t.try_begin_trial()
    assert t.try_begin_trial()  # 2 x 0.5 == 1.0
    assert not t.try_begin_trial()  # a third would not fit
    t.end_trial()
    assert t.try_begin_trial()


def test_no_call_is_made_once_the_cap_is_reached() -> None:
    t = SpendTracker(cap_usd=1.0, reserve_usd=0.5)
    t.before_call()
    t.record("m", "r", 0, 1_000_000, PriceTiers(0, 1.0, 0, 1.0))
    with pytest.raises(AdapterStop) as stop:
        t.before_call()
    assert stop.value.reason == "budget_exhausted"


def test_the_judge_section_defaults_to_sonnet_at_medium_and_is_configurable(secret_files) -> None:
    raw = raw_config(secret_files)
    raw.pop("judge", None)
    judge = parse_config(raw).judge
    assert (judge.model, judge.effort, judge.concurrency) == ("claude-sonnet-5-5", "medium", 2)
    raw["judge"] = {"model": "another-model", "effort": "high", "concurrency": 1}
    judge = parse_config(raw).judge
    assert (judge.model, judge.effort, judge.concurrency) == ("another-model", "high", 1)
    raw["judge"] = {"effort": "huge"}
    with pytest.raises(ConfigError, match="judge.effort"):
        parse_config(raw)
