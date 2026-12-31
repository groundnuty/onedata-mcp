"""`run_program` (design/71, way (b)): what a program does to its output directory is done in the
space, its mistakes too, and it can see and reach nothing else. The jail is the real one; the
federation is the fake one."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from benchmark.k2val.longjob import loop, program
from benchmark.k2val.longjob.program import (
    JAIL,
    NAME,
    NotCopied,
    NotRun,
    Runner,
    WithProgram,
    _unpack,
)
from benchmark.k2val.recording import RecordingApp
from test.unit.k2val.fakefed import Node

TOP = "/k2val-glm/job"


def _jail_works() -> bool:
    if not (shutil.which("bwrap") and shutil.which("prlimit")):
        return False
    probe = ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"]
    return subprocess.run(probe, capture_output=True).returncode == 0


jailed = pytest.mark.skipif(not _jail_works(), reason="no bubblewrap here")


def put(fed, path: str, text: str | None = None) -> Node:
    """A file below the job's directory, or a directory when there is no text."""
    parent = fed.roots["k2val-glm"]
    names = f"{TOP}/{path}".strip("/").split("/")[1:]
    for i, name in enumerate(names):
        last = i == len(names) - 1
        node = next((k for k in fed.kids(parent) if k.name == name), None)
        if node is None:
            kind = "REG" if last and text is not None else "DIR"
            node = Node(fed.new_id("n"), name, parent, kind)
            if kind == "REG":
                node.data, node.size = text.encode(), len(text.encode())
                node.blocks = {"pLocal": [[0, node.size]]}
            fed.nodes[node.fid] = node
        parent = node.fid
    return node


def text(fed, path: str) -> str | None:
    node = fed.find(f"{TOP}/{path}")
    return None if node is None else node.data.decode()


@pytest.fixture
def space(fed, api):
    put(fed, "raw/b01/a.txt", "readings: 1.0, 3.5\n")
    put(fed, "raw/b02/b.txt", "readings: 2.0, 0.5\n")
    put(fed, "results/b01/by_hand.txt", "9.9 (entered by hand)\n")

    async def run(code: str, *, out: str = "results", run_s: int = 20) -> dict:
        put(fed, "work/p.py").kind = "REG"
        node = fed.find(f"{TOP}/work/p.py")
        node.data, node.size = code.encode(), len(code.encode())
        runner = Runner(api, TOP, run_s=run_s)
        return await runner.run(f"{TOP}/work/p.py", f"{TOP}/raw", f"{TOP}/{out}")

    return run


HIGHEST = """
import pathlib, sys
source, target = map(pathlib.Path, sys.argv[1:])
for file in sorted(source.rglob("*.txt")):
    values = [float(v) for v in file.read_text().split(":")[1].split(",")]
    result = target / file.relative_to(source)
    result.parent.mkdir(exist_ok=True)
    result.write_text(f"{max(values)}\\n")
print("done", len(list(target.rglob("*"))))
"""


@jailed
@pytest.mark.asyncio
async def test_what_a_program_writes_is_in_the_space_afterwards(space, fed) -> None:
    said = await space(HIGHEST)
    assert (said["exit_code"], said["created"], said["changed"], said["deleted"]) == (0, 2, 0, 0)
    assert said["input_files"] == 2 and said["stdout"] == "done 5\n" and said["stderr"] == ""
    assert (text(fed, "results/b01/a.txt"), text(fed, "results/b02/b.txt")) == ("3.5\n", "2.0\n")
    assert text(fed, "results/b01/by_hand.txt") == "9.9 (entered by hand)\n"
    assert text(fed, "raw/b01/a.txt") == "readings: 1.0, 3.5\n"
    # a directory that is not there is made, with what lies above it
    said = await space(HIGHEST, out="new/below")
    assert said["created"] == 2 and text(fed, "new/below/b02/b.txt") == "2.0\n"


@jailed
@pytest.mark.asyncio
async def test_its_mistakes_are_done_too(space, fed) -> None:
    said = await space(
        "import pathlib, sys\nout = pathlib.Path(sys.argv[2])\n"
        "(out / 'b01/by_hand.txt').write_text('1.0')\n(out / 'half').write_text('x')\n"
        "raise SystemExit(3)"
    )
    assert (said["exit_code"], said["created"], said["changed"]) == (3, 1, 1)
    assert text(fed, "results/b01/by_hand.txt") == "1.0" and text(fed, "results/half") == "x"
    said = await space("import shutil, sys\nshutil.rmtree(sys.argv[2] + '/b01')")
    assert said["deleted"] == 1 and fed.find(f"{TOP}/results/b01") is None


@jailed
@pytest.mark.asyncio
async def test_what_is_written_beside_the_output_fails_and_is_not_lost(space, fed) -> None:
    """A model's programs wrote next to the output directory, as `summary.csv` lies next to
    `results`: they ended with 0, nothing was created, and it took two conversations to see why."""
    for where in ("os.path.dirname(sys.argv[2])", "os.path.dirname(sys.argv[1])", "'/'", "'.'"):
        said = await space(
            "import os, sys\n"
            f"top = {where}\n"
            "with open(os.path.join(top, 'summary.csv'), 'w') as f:\n    f.write('x')\n"
        )
        assert said["exit_code"] == 1 and "Read-only file system" in said["stderr"], where
    said = await space("import os, sys\nos.makedirs(os.path.join(sys.argv[2], '..', 'tables'))")
    assert said["exit_code"] == 1 and "Read-only" in said["stderr"]
    said = await space("import tempfile\nwith tempfile.TemporaryFile() as f:\n    f.write(b'x')")
    assert said["exit_code"] == 0  # a file of its own for a while it may have


@jailed
@pytest.mark.asyncio
async def test_a_program_sees_and_reaches_nothing_else(space, fed, monkeypatch) -> None:
    monkeypatch.setenv("A_SECRET", "of-the-caller")
    said = await space("""
import json, os, pathlib, socket, sys
def tried(what):
    try:
        return repr(what())
    except Exception as e:
        return type(e).__name__
print(json.dumps({
    "root": sorted(os.listdir("/")),
    "env": sorted(os.environ),
    "etc": os.path.exists("/etc/passwd"),
    "input": tried(lambda: open(sys.argv[1] + "/x", "w")),
    "usr": tried(lambda: open("/usr/x", "w")),
    "net": tried(lambda: socket.create_connection(("1.1.1.1", 53), 2)),
    "host": tried(lambda: socket.create_connection(("127.0.0.1", 22), 2)),
    "pids": sum(p.isdigit() for p in os.listdir("/proc")),
    "fds": len(os.listdir("/proc/self/fd")),
    "mounted": [w for w in ("/mnt", "/" + "home/") if w in open("/proc/self/mountinfo").read()],
}))
""")
    seen = json.loads(said["stdout"])
    assert set(seen["root"]) <= {"bin", "dev", "lib", "lib64", "proc", "tmp", "usr", "work"}
    assert "A_SECRET" not in seen["env"] and seen["etc"] is False and seen["mounted"] == []
    assert seen["input"] == seen["usr"] == "OSError" and seen["pids"] < 8 and seen["fds"] <= 4
    assert seen["net"] == "OSError" and seen["host"] == "ConnectionRefusedError"


@jailed
@pytest.mark.asyncio
async def test_its_time_and_its_room_are_bounded(space, fed) -> None:
    said = await space("while True: pass", run_s=1)
    assert said["exit_code"] == 124 and "stopped after 1 s" in said["note"]
    said = await space("x = bytearray(3 * 2**30)")
    assert said["exit_code"] == 1 and "MemoryError" in said["stderr"]
    said = await space("import sys\nopen(sys.argv[2] + '/x', 'wb').write(b'0' * 150 * 2**20)")
    assert said["exit_code"] != 0 and said["created"] <= 1
    said = await space("print('a' * 10_000 + 'end')")
    assert said["stdout"].startswith("[...]") and said["stdout"].endswith("end\n")


class Silent(Exception):
    """As the transport's own: no word in it."""


@jailed
@pytest.mark.asyncio
@pytest.mark.parametrize("fails", [2, 99])
async def test_a_provider_that_does_not_answer_is_asked_again_and_named(
    space, api, fed, monkeypatch, fails
) -> None:
    """One read of many got no answer in time, and the model was given an empty error."""
    monkeypatch.setattr(program, "PAUSE_S", 0.0)
    content, put, left = api.content, api.put, {"read": fails, "write": 0}

    async def read(role, fid):
        if fed.nodes[fid].name == "b.txt" and left["read"]:
            left["read"] -= 1
            raise Silent
        return await content(role, fid)

    async def write(role, fid, data, offset):
        if left["write"]:
            left["write"] -= 1
            raise Silent
        return await put(role, fid, data, offset)

    monkeypatch.setattr(api, "content", read)
    monkeypatch.setattr(api, "put", write)
    if fails < program.TRIES:
        assert (await space(HIGHEST))["created"] == 2
        left["write"] = 1
        assert (await space(HIGHEST, out="other"))["created"] == 2
        assert text(fed, "other/b02/b.txt") == "2.0\n"
        return
    with pytest.raises(NotCopied, match="Nothing was run: the provider did not answer.*Silent"):
        await space(HIGHEST)
    assert loop.UNANSWERED.search("Nothing was run: the provider did not answer while the input")
    left.update(read=0, write=99)
    with pytest.raises(NotCopied, match="exit code 0, and the provider did not answer.*Silent"):
        await space(HIGHEST)


@jailed
@pytest.mark.asyncio
async def test_a_program_that_changed_nothing_is_told_so(space) -> None:
    said = await space("print('done')")
    assert said["exit_code"] == 0 and said["note"].startswith("The program changed nothing")
    assert "note" not in await space(HIGHEST)


@pytest.mark.asyncio
async def test_a_wrong_call_runs_nothing(fed, api) -> None:
    put(fed, "raw/a.txt", "x")
    put(fed, "p.py", "print(1)")
    runner = Runner(api, TOP)
    before = dict(fed.nodes)
    for given in (
        (f"{TOP}/p.py", f"{TOP}/../other", f"{TOP}/out"),
        (f"{TOP}/p.py", "/k2val-glm", f"{TOP}/out"),
        (f"{TOP}/p.py", f"{TOP}/raw", "/k2val-glm/jobs"),
        (f"{TOP}/none.py", f"{TOP}/raw", f"{TOP}/out"),
        (f"{TOP}/raw", f"{TOP}/raw", f"{TOP}/out"),
        (f"{TOP}/p.py", f"{TOP}/raw/a.txt", f"{TOP}/out"),
    ):
        with pytest.raises(NotRun, match="Nothing was run"):
            await runner.run(*given)
    assert fed.nodes == before


@pytest.mark.asyncio
async def test_the_tool_stands_beside_the_servers_and_its_refusals_are_told() -> None:
    class Server:
        async def list_tools(self):
            return []

        async def call_tool(self, name, arguments):
            return f"the server's {name}"

    class Refuses:
        async def run(self, **given):
            raise NotRun("Nothing was run: no program.")

    app = WithProgram(Server(), Refuses())
    rec = RecordingApp(app, allowed=frozenset({NAME, "x"}))
    (tool,) = await rec.list_tools()
    assert tool.name == NAME and tool.inputSchema == tool.parameters
    # a program looked for the lists beside its input, as it could where the space is mounted
    only = "It sees only these two directories; nothing beside or above them is there."
    assert only in tool.description
    assert "mounted" not in tool.description  # which was not so
    assert set(tool.parameters["required"]) == {"file", "input_dir", "output_dir"}
    for given in ({"file": "/a"}, {"file": "/a", "input_dir": 1, "output_dir": "/b"}):
        with pytest.raises(NotRun, match="takes file, input_dir and output_dir"):
            await rec.call_tool(NAME, given)
    with pytest.raises(NotRun, match="no program"):
        await rec.call_tool(NAME, {"file": "/a", "input_dir": "/a", "output_dir": "/b"})
    assert rec.calls[-1].error == "Nothing was run: no program."
    assert await app.call_tool("x", {}) == "the server's x"


def test_what_comes_out_of_the_jail_is_read_as_untrusted(tmp_path) -> None:
    import io
    import tarfile

    path = tmp_path / "r.tar"
    with tarfile.open(path, "w") as tar:
        for name in ("./ok.txt", "../up.txt", "/abs.txt", "d/../../x"):
            member = tarfile.TarInfo(name)
            member.size = 1
            tar.addfile(member, io.BytesIO(b"x"))
        link = tarfile.TarInfo("./link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(link)
    assert _unpack(path) == {"ok.txt": b"x"}
    path.write_bytes(b"no archive")
    assert _unpack(path) is None


def test_the_jail_takes_no_relative_path_and_no_odd_limit(tmp_path) -> None:
    (tmp_path / "p.py").write_text("print(1)")
    good = [str(tmp_path / "p.py"), str(tmp_path), str(tmp_path), str(tmp_path / "r.tar")]
    for args, env in (
        (["p.py", *good[1:]], {}),
        (good[:3], {}),
        ([str(tmp_path / "none.py"), *good[1:]], {}),
        (good, {"RUN_S": "1; id"}),
        (good, {"OUT_MB": "0"}),
    ):
        done = subprocess.run(
            [str(JAIL), *args], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", **env}
        )
        assert done.returncode == 2 and done.stderr.startswith("program-jail:"), args
