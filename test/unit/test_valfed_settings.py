"""Another federation than the layout's own (`valfed.settings`): a second one on a machine, or one
on another machine. No Docker, no network."""

from __future__ import annotations

import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmark.k2val import gate
from benchmark.k2val.longjob import meter
from benchmark.valfed import valfed

SECOND = """
project = "omcp-val2"
[zone]
port = 28443
cpus = 2
[local]
port = 28444
memory_limit = "6g"
cpus = 3.5
[owner]
port = 28445
"""
ELSEWHERE = "ssh://panel@other-machine"


@pytest.fixture
def home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Writes the settings of a home and makes it the environment's."""

    def make(text: str) -> valfed.Home:
        (tmp_path / "valfed.toml").write_text(text)
        monkeypatch.setenv("VALFED_HOME", str(tmp_path))
        return valfed.Home.from_environment()

    return make


@pytest.fixture
def argv(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Every command that would be run."""
    ran: list[list[str]] = []

    def run(command, **_):
        ran.append(list(command))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(valfed.subprocess, "run", run)
    return ran


def test_without_the_file_everything_is_as_the_layout_has_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argv
) -> None:
    monkeypatch.delenv("VALFED_HOME", raising=False)
    plain = (valfed.layout(), valfed.service_cpus())
    monkeypatch.setenv("VALFED_HOME", str(tmp_path))  # a home without the file
    assert (valfed.layout(), valfed.service_cpus()) == plain
    assert plain[0] == tomllib.loads(valfed.LAYOUT.read_text())
    assert plain[1] == {"zone": 1.0, "vistula-dc": 1.5, "nordic-marine-dc": 1.5}
    assert valfed.written(valfed.PANEL_CONFIG) == valfed.PANEL_CONFIG
    valfed.docker("ps")
    assert argv == [["docker", "ps"]]
    valfed.require_same_machine()


def test_a_second_one_has_its_own_project_ports_and_limits_and_the_same_sites(home, argv) -> None:
    own = tomllib.loads(valfed.LAYOUT.read_text())
    place = home(SECOND)
    spec = valfed.layout()
    assert spec["project"] == "omcp-val2"
    assert spec["zone"] == {"port": 28443, "memory_limit": own["zone"]["memory_limit"]}
    local, owner = spec["providers"]["vistula-dc"], spec["providers"]["nordic-marine-dc"]
    assert local == {"port": 28444, "memory_limit": "6g"}
    assert owner == {"port": 28445, "memory_limit": "3584m"}  # what is not set stays
    assert valfed.service_cpus() == {"zone": 2, "vistula-dc": 3.5, "nordic-marine-dc": 1.5}
    # what a model can see is the same: names, domain, spaces, labels
    assert valfed.roles() == valfed.roles(own)
    for key in ("domain", "spaces", "principals", valfed.LABELS_TABLE):
        assert spec[key] == own[key]
    # its files lie in its home, and the checkout's stay those of the layout's own
    assert valfed.written(valfed.PANEL_CONFIG) == place.root / "k2val.valfed.toml"
    assert valfed.core_layout() == place.root / "layout.toml"
    assert tomllib.loads((place.root / "layout.toml").read_text())["project"] == "omcp-val2"
    valfed.containers()
    assert "label=com.docker.compose.project=omcp-val2" in argv[-1]


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ('[zone]\nport = 28443\n', "`project` must name another"),
        ('project = "omcp-val"\n', "`project` must name another"),
        ('project = "../x"\n', "`project` must name another"),
        ('project = "b"\ndomain = "x"\n', "`domain` is not known"),
        ('project = "b"\n[local]\nport = 80\n', "[local] port = 80"),
        ('project = "b"\n[owner]\ncpus = true\n', "[owner] cpus = True"),
        ('project = "b"\n[zone]\nmemory_limit = "lots"\n', "[zone] memory_limit"),
        ('project = "b"\n[zone]\nname = "x"\n', "[zone] name"),
        ('project = "b"\ndocker_host = "tcp://10.0.0.1:2375"\n', "`docker_host` must begin"),
    ],
)  # fmt: skip
def test_what_is_wrong_in_the_file_is_refused_and_named(home, text, said) -> None:
    home(text)
    with pytest.raises(valfed.ValfedError, match="valfed.toml") as refused:
        valfed.layout()
    assert said in str(refused.value)


def test_on_another_machine_every_docker_call_goes_there(home, argv, monkeypatch) -> None:
    home(f'docker_host = "{ELSEWHERE}"\n{SECOND}')
    valfed.docker("inspect", "abc")
    valfed.exec_in("abc", "true")
    meter._sizes("abc")
    there = ["docker", "--host", ELSEWHERE]
    assert [a[:3] for a in argv] == [there] * 3
    assert argv[1][3:] == ["exec", "abc", "bash", "-c", "true"]


def test_the_load_is_read_where_the_federation_runs(home, monkeypatch) -> None:
    home(f'docker_host = "{ELSEWHERE}"\n{SECOND}')
    monkeypatch.setattr(valfed, "containers", lambda: [("abc", "zone")])
    asked = []
    monkeypatch.setattr(
        valfed, "docker", lambda *a: asked.append(a) or "0.10 7.25 3.00 1/200 4242\n"
    )
    assert valfed.load5() == 7.25
    assert asked == [("exec", "abc", "cat", "/proc/loadavg")]
    monkeypatch.setattr(valfed, "containers", lambda: [])
    with pytest.raises(valfed.ValfedError, match="no container"):
        valfed.load5()


@pytest.mark.parametrize("command", ["up", "reset", "down"])
def test_what_works_on_its_directories_is_refused_from_another_machine(
    home, argv, capsys, command
) -> None:
    place = home(f'docker_host = "{ELSEWHERE}"\n{SECOND}')
    tokens = place.token_file("tools")
    tokens.parent.mkdir()
    tokens.write_text("not a token")
    assert valfed.main([command]) == 1
    assert "do this on its machine" in capsys.readouterr().err
    assert argv == [] and tokens.exists()


def test_the_gate_knows_a_federation_by_its_home(home, monkeypatch) -> None:
    def config(zone: int, local: int, owner: int):
        at, keys = "https://127.0.0.1:{}".format, valfed.roles()
        return SimpleNamespace(
            onezone_host=at(zone),
            local=SimpleNamespace(host=at(local), name=keys["local"]),
            owner=SimpleNamespace(host=at(owner), name=keys["owner"]),
        )

    first, second = config(27443, 27444, 27445), config(28443, 28444, 28445)
    monkeypatch.delenv("VALFED_HOME", raising=False)
    assert gate.validation_federation_problem(first) is None
    assert "port 27443" in gate.validation_federation_problem(second)
    home(SECOND)
    assert gate.validation_federation_problem(second) is None
    assert "port 28443" in gate.validation_federation_problem(first)
