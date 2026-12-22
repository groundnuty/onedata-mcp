"""The storages' QoS labels of the validation federation (design/33): the layout's table, the copy
of the layout the core tool gets, and the driver's apply, verify, check and status, over a fake
Onepanel and Oneprovider. No Docker, no network."""

from __future__ import annotations

import copy
import io
import json
import re
import tomllib
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

from benchmark.valfed import valfed

LOCAL, OWNER = "vistula-dc", "nordic-marine-dc"
IDS = {LOCAL: "p-local", OWNER: "p-owner"}
PORTS = {27444: LOCAL, 27445: OWNER}
LABELS = {LOCAL: {"geo": "EU", "country": "PL"}, OWNER: {"geo": "EU", "country": "DK"}}
NONE: dict[str, dict[str, str]] = {LOCAL: {}, OWNER: {}}
FACTS = {
    "zone": {"url": "https://127.0.0.1:27443"},
    "providers": {
        site: {"url": f"https://127.0.0.1:{port}", "id": IDS[site]} for port, site in PORTS.items()
    },
    "spaces": {name: {"id": f"sid-{name}"} for name in valfed.layout()["spaces"]},
    "credentials": {"admin_access_token_file": "secrets/admin.token"},
}


def _http_error(url: str, code: int, body: bytes = b"") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, "error", {}, io.BytesIO(body))


class Federation:
    """Onepanel and Oneprovider of the two providers, as `valfed.call` reaches them, behaving as
    25.0's sources say: a storage modification replaces the whole set of QoS parameters, Onezone
    adds `providerId` and `storageId` and refuses another value of either, and Oneprovider
    matches `key=value` against each storage's parameters."""

    def __init__(self, labels: dict[str, dict[str, str]] | None = None) -> None:
        labels = labels or NONE
        self.params = {
            site: {"providerId": pid, "storageId": f"st-{site}", **labels[site]}
            for site, pid in IDS.items()
        }
        self.calls: list[tuple[str, str, str, str]] = []  # method, site, path, token
        self.patches: list[tuple[str, dict]] = []
        # providers that still evaluate the parameters of before (the change not yet arrived)
        self.stale: dict[str, dict] = {}
        self.fail: list[int] = []  # HTTP codes the next calls answer
        self.old_reads = 0  # reads of a storage that still give what it had before a change
        self.before: dict[str, dict] = {}

    def __call__(self, home, url: str, token: str, method: str = "GET", body=None):
        parsed = urlparse(url)
        site, path = PORTS[parsed.port], parsed.path
        self.calls.append((method, site, path, token))
        if self.fail:
            raise _http_error(url, self.fail.pop(0))
        if path.startswith("/api/v3/onepanel/"):
            assert token == "admin", path  # the panel is the admin's
            return self._panel(url, site, method, path.removeprefix("/api/v3/onepanel"), body)
        space = re.fullmatch(r"/api/v3/oneprovider/spaces/(.+)/evaluate_qos_expression", path)
        assert space and method == "POST", path
        assert token == {LOCAL: "tools", OWNER: "writer"}[site]  # never the admin's
        key, value = body["expression"].split("=")
        seen = self.stale.get(site, self.params)
        found = [
            {"id": f"st-{s}", "name": "posix", "providerId": IDS[s]}
            for s, params in seen.items()
            if params.get(key) == value
        ]
        return {"matchingStorageBackends": found, "matchingStorages": found}

    def _panel(self, url: str, site: str, method: str, path: str, body):
        if m := re.fullmatch(r"/provider/spaces/(sid-.+)", path):
            return {"storageId": f"st-{site}", "id": m[1]}
        assert path == f"/provider/storages/st-{site}", path
        if method == "PATCH":
            ((name, change),) = body.items()
            assert name == "posix" and change["type"] == "posix"
            self.patches.append((site, change["qosParameters"]))
            new = dict(change["qosParameters"])
            for key, value in (("providerId", IDS[site]), ("storageId", f"st-{site}")):
                if new.get(key, value) != value:
                    raise _http_error(url, 400, b"qosParameters.providerId")
                new[key] = value
            self.before[site] = self.params[site]
            self.params[site] = new
            return {"verificationPassed": True}
        params = self.params[site]
        if site in self.before and self.old_reads:
            self.old_reads -= 1
            params = self.before[site]
        return {"id": f"st-{site}", "name": "posix", "type": "posix", "qosParameters": {**params}}


def _home(tmp_path: Path) -> valfed.Home:
    home = valfed.Home(tmp_path)
    (home.fed / "secrets").mkdir(parents=True)
    (home.fed / "secrets" / "admin.token").write_text("admin\n")
    home.tokens.mkdir(parents=True)
    home.token_file("tools").write_text("tools\n")
    home.token_file("writer").write_text("writer\n")
    return home


@pytest.fixture
def no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(valfed.time, "sleep", lambda s: None)
    monkeypatch.setattr(valfed, "LABEL_WAIT_S", 0.0)


def _fake(monkeypatch: pytest.MonkeyPatch, labels=None) -> Federation:
    fake = Federation(labels)
    monkeypatch.setattr(valfed, "call", fake)
    return fake


def _spec(*, enabled: bool = True, providers: dict | None = None) -> dict:
    spec = valfed.layout()
    spec["site_labels"] = {
        "enabled": enabled,
        "providers": copy.deepcopy(LABELS) if providers is None else providers,
    }
    return spec


# --- the layout ----------------------------------------------------------------------------------


def test_the_layout_labels_each_site() -> None:
    assert valfed.wanted_labels() == LABELS
    assert valfed.label_expressions() == ["geo=EU", "country=PL", "country=DK"]


def test_the_switch_wants_no_labels_and_still_asks_about_the_declared_ones() -> None:
    spec = _spec(enabled=False)
    assert valfed.wanted_labels(spec) == NONE
    assert valfed.label_expressions(spec) == ["geo=EU", "country=PL", "country=DK"]
    del spec["site_labels"]  # a layout without the table labels nothing
    assert valfed.wanted_labels(spec) == NONE and valfed.label_expressions(spec) == []


@pytest.mark.parametrize(
    "providers",
    [
        {LOCAL: {"providerId": "x"}},  # Onedata's own
        {LOCAL: {"storageId": "x"}},
        {LOCAL: {"tier": "1"}},  # Onepanel reads JSON values as numbers, booleans or null
        {LOCAL: {"tier": "true"}},
        {LOCAL: {"tier": 1}},
        {LOCAL: {"geo area": "EU"}},
        {"oder-dc": {"geo": "EU"}},  # no such provider
    ],
)
def test_a_label_onedata_would_not_keep_as_written_is_refused(providers: dict) -> None:
    with pytest.raises(valfed.ValfedError, match="site_labels"):
        valfed.wanted_labels(_spec(providers=providers))


def test_a_table_with_another_key_or_a_switch_that_is_no_boolean_is_refused() -> None:
    spec = _spec()
    spec["site_labels"]["enable"] = True
    with pytest.raises(valfed.ValfedError, match="site_labels"):
        valfed.wanted_labels(spec)
    spec = _spec()
    spec["site_labels"]["enabled"] = "yes"
    with pytest.raises(valfed.ValfedError, match="site_labels"):
        valfed.wanted_labels(spec)


# the keys the core tool at CORE_COMMIT accepts (deploy/compose-federation/fedspec.py, TOP_KEYS,
# SERVICE_KEYS): it refuses any other, so the copy it gets must hold only these
CORE_TOP_KEYS = {
    "project",
    "domain",
    "address",
    "study_space",
    "memory_limit",
    "support_bytes",
    "platform_template",
    "probe_space",
    "zone",
    "providers",
    "spaces",
    "principals",
    "hpc",
}
CORE_SERVICE_KEYS = {"port", "memory_limit"}


def test_the_core_gets_the_layout_without_the_labels(tmp_path: Path, monkeypatch) -> None:
    copy_path = tmp_path / ".core" / "layout.toml"
    monkeypatch.setattr(valfed, "CORE_LAYOUT", copy_path)
    cmd = valfed.core_cmd(valfed.Home(tmp_path), "up")
    assert cmd[cmd.index("--layout") + 1] == str(copy_path)
    # the same name, which facts.json records
    assert copy_path.name == valfed.LAYOUT.name
    got = tomllib.loads(copy_path.read_text())
    want = valfed.layout()
    del want["site_labels"]
    assert got == want
    assert set(got) <= CORE_TOP_KEYS
    for service in [got["zone"], *got["providers"].values()]:
        assert set(service) <= CORE_SERVICE_KEYS
    before = copy_path.stat().st_mtime_ns
    valfed.core_cmd(valfed.Home(tmp_path), "status")  # unchanged: not written again
    assert copy_path.stat().st_mtime_ns == before


def test_the_cores_copy_is_gitignored() -> None:
    ignore = (valfed.REPO / ".gitignore").read_text().splitlines()
    assert f"{valfed.CORE_LAYOUT.parent.relative_to(valfed.REPO)}/" in ignore


# --- apply ---------------------------------------------------------------------------------------


def test_up_gives_each_sites_storage_its_labels_once_and_verifies(
    tmp_path: Path, monkeypatch, no_wait, capsys
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch)
    valfed.ensure_labels(home, FACTS)
    # one modification per provider, of the storage its spaces' supports name, with Onedata's
    # own two parameters sent along as they are
    assert fake.patches == [
        (site, {**LABELS[site], "providerId": IDS[site], "storageId": f"st-{site}"})
        for site in (LOCAL, OWNER)
    ]
    asked = {c[2] for c in fake.calls if c[2].endswith("/evaluate_qos_expression")}
    assert asked == {"/api/v3/oneprovider/spaces/sid-omcp-smoke/evaluate_qos_expression"}
    assert {c[1] for c in fake.calls if c[2] in asked} == {LOCAL, OWNER}  # both providers
    out = capsys.readouterr().out
    assert f"labels {LOCAL}: set to country=PL, geo=EU (was none)" in out
    assert "geo=EU matches 2, country=PL matches 1, country=DK matches 1" in out
    # idempotent: a storage that has its labels is not modified again (a modification checks
    # the storage and re-evaluates its spaces' impossible rules)
    fake.patches.clear()
    valfed.ensure_labels(home, FACTS)
    assert fake.patches == []
    assert f"labels {OWNER}: country=DK, geo=EU (kept)" in capsys.readouterr().out


def test_every_declared_spaces_support_is_asked_for_its_storage(
    tmp_path: Path, monkeypatch, no_wait
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch)
    valfed.ensure_labels(home, FACTS)
    asked = {(c[1], c[2].rsplit("/", 1)[1]) for c in fake.calls if "/provider/spaces/" in c[2]}
    assert asked == {(s, f"sid-{n}") for s in (LOCAL, OWNER) for n in valfed.layout()["spaces"]}


def test_a_switched_off_layout_removes_the_labels(
    tmp_path: Path, monkeypatch, no_wait, capsys
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch, LABELS)
    monkeypatch.setattr(valfed, "layout", lambda real=valfed.layout: {**real(), **_off(real())})
    valfed.ensure_labels(home, FACTS)
    assert fake.params == {
        s: {"providerId": IDS[s], "storageId": f"st-{s}"} for s in (LOCAL, OWNER)
    }
    out = capsys.readouterr().out
    assert f"labels {OWNER}: set to none (was country=DK, geo=EU)" in out
    assert "geo=EU matches 0, country=PL matches 0, country=DK matches 0" in out


def _off(spec: dict) -> dict:
    return {"site_labels": {**spec["site_labels"], "enabled": False}}


def test_a_modification_replaces_the_whole_set_and_says_what_it_removed(
    tmp_path: Path, monkeypatch, no_wait, capsys
) -> None:
    home = _home(tmp_path)
    fake = _fake(monkeypatch, {LOCAL: {**LABELS[LOCAL], "tier": "old"}, OWNER: LABELS[OWNER]})
    valfed.ensure_labels(home, FACTS)
    assert [site for site, _ in fake.patches] == [LOCAL]
    assert "tier" not in fake.params[LOCAL]
    assert "(was country=PL, geo=EU, tier=old)" in capsys.readouterr().out


def test_a_change_still_on_its_way_to_the_panel_is_waited_for(tmp_path: Path, monkeypatch) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch)
    fake.old_reads = 2
    monkeypatch.setattr(valfed.time, "sleep", lambda s: None)
    valfed.ensure_labels(home, FACTS)
    assert fake.old_reads == 0 and len(fake.patches) == 2  # no second modification


def test_a_storage_that_never_reads_the_change_is_refused(
    tmp_path: Path, monkeypatch, no_wait
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch)
    fake.old_reads = 99
    with pytest.raises(valfed.ValfedError, match=f"labels {LOCAL}: after the change"):
        valfed.ensure_labels(home, FACTS)
    assert len(fake.patches) == 1


def test_a_provider_that_does_not_see_the_labels_fails_the_verification(
    tmp_path: Path, monkeypatch, no_wait
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch)
    fake.stale[OWNER] = copy.deepcopy(fake.params)  # the owner still evaluates the old ones
    with pytest.raises(valfed.ValfedError, match=rf"geo=EU at {OWNER} matches \[\]"):
        valfed.ensure_labels(home, FACTS)


def test_a_provider_that_learns_of_them_in_time_passes(tmp_path: Path, monkeypatch) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch)
    fake.stale[OWNER] = copy.deepcopy(fake.params)
    monkeypatch.setattr(valfed.time, "sleep", lambda s: fake.stale.clear())
    valfed.ensure_labels(home, FACTS)


def test_a_panel_read_is_tried_again_and_a_write_is_not(
    tmp_path: Path, monkeypatch, no_wait
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch)
    fake.fail = [500, 503]  # a panel answers so for a while after its provider starts
    assert valfed.panel(home, FACTS, LOCAL, "GET", "/provider/storages/st-vistula-dc")["name"]
    assert len(fake.calls) == 3
    fake.calls.clear()
    fake.fail = [500]
    with pytest.raises(valfed.ValfedError, match="PATCH .*HTTP 500"):
        valfed.panel(home, FACTS, LOCAL, "PATCH", "/provider/storages/st-vistula-dc", {})
    assert len(fake.calls) == 1
    fake.calls.clear()
    fake.fail = [403]  # a refusal is not tried again
    with pytest.raises(valfed.ValfedError, match="GET .*HTTP 403"):
        valfed.panel(home, FACTS, LOCAL, "GET", "/provider/storages/st-vistula-dc")
    assert len(fake.calls) == 1


# --- check, status, finish -----------------------------------------------------------------------


def test_check_passes_on_the_layouts_labels_and_changes_nothing(
    tmp_path: Path, monkeypatch, no_wait, capsys
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch, LABELS)
    valfed.require_labels(home, FACTS)
    assert fake.patches == []
    assert "storage labels: as layout.toml" in capsys.readouterr().out


@pytest.mark.parametrize("labels", [NONE, {LOCAL: LABELS[LOCAL], OWNER: {"geo": "EU"}}])
def test_check_fails_when_the_labels_differ_from_the_layout(
    tmp_path: Path, monkeypatch, no_wait, labels
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch, labels)
    with pytest.raises(valfed.ValfedError, match=rf"{OWNER}.*layout\.toml.*make valfed-up"):
        valfed.require_labels(home, FACTS)
    assert fake.patches == []


def test_check_fails_when_a_provider_evaluates_other_labels(
    tmp_path: Path, monkeypatch, no_wait
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch, LABELS)
    fake.stale[LOCAL] = Federation().params
    with pytest.raises(valfed.ValfedError, match=rf"at {LOCAL}.*make valfed-up"):
        valfed.require_labels(home, FACTS)


def test_check_stops_before_the_fixtures_when_the_labels_differ(
    tmp_path: Path, monkeypatch, no_wait
) -> None:
    home, _ = _home(tmp_path), _fake(monkeypatch)
    home.facts_file.write_text(json.dumps(FACTS))
    panel = tmp_path / "panel.toml"
    panel.write_text("")
    monkeypatch.setattr(valfed, "PANEL_CONFIG", panel)
    cfg = SimpleNamespace(federation=SimpleNamespace())
    monkeypatch.setattr("benchmark.k2val.config.load_config", lambda path: cfg)
    monkeypatch.setattr(valfed, "require_panel_names", lambda federation: None)
    monkeypatch.setattr(valfed, "ROLES", ())
    monkeypatch.setattr(valfed, "report_pools", lambda: [])
    monkeypatch.setattr(valfed, "_fixture_check", lambda cfg: pytest.fail("no fixture built"))
    with pytest.raises(valfed.ValfedError, match="storage labels.*make valfed-up"):
        valfed.check(home)


def test_status_shows_each_storages_labels_and_never_fails(
    tmp_path: Path, monkeypatch, no_wait, capsys
) -> None:
    home, fake = _home(tmp_path), _fake(monkeypatch, {LOCAL: LABELS[LOCAL], OWNER: {}})
    home.facts_file.write_text(json.dumps(FACTS))
    valfed.report_labels(home)
    out = capsys.readouterr().out
    assert len(fake.calls) == 4  # one space's support and one storage per provider
    assert f"labels {LOCAL}: country=PL, geo=EU\n" in out
    assert f"labels {OWNER}: none (layout.toml: country=DK, geo=EU)" in out
    fake.fail = [500]  # one try only, and a report does not fail
    fake.calls.clear()
    valfed.report_labels(home)
    assert "labels: not read (" in capsys.readouterr().out and len(fake.calls) == 1
    home.facts_file.unlink()
    valfed.report_labels(home)
    assert "labels: not read (the federation is not up" in capsys.readouterr().out


def test_finish_labels_the_storages_after_the_tokens_and_config(monkeypatch) -> None:
    order: list[str] = []
    for name in ("apply_caps", "require_caps", "write_bundle", "status"):
        monkeypatch.setattr(valfed, name, lambda *a: None)
    monkeypatch.setattr(valfed, "facts", lambda home: {})
    for name in ("ensure_tokens", "ensure_zone_privileges", "write_panel_config", "ensure_labels"):
        monkeypatch.setattr(valfed, name, lambda *a, n=name: order.append(n))
    valfed.finish(None)
    assert order == [
        "ensure_tokens",
        "ensure_zone_privileges",
        "write_panel_config",
        "ensure_labels",
    ]
