"""`run_program`: a stand-in for a job on a machine that has the space mounted (design/71, way (b)).

The worker writes a Python program into the space and has it run over a directory there. The
harness copies the input from the federation, runs the program in a jail (`jail/program-jail.sh`: no
network, no token, nothing to see but its own work folder) and writes what it did to its output
directory back by REST. The program, its files and its mistakes are real: what it writes over is
written over, what it deletes is deleted. The mount is not: a cluster would have it, and the time
for copying, which is given apart, would be the mount's.
"""

from __future__ import annotations

import asyncio
import io
import posixpath
import shutil
import tarfile
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from benchmark.k2val.federation import FedApi
from benchmark.k2val.longjob.place import AT_ONCE
from benchmark.k2val.mcp_http import new_scratch

NAME = "run_program"
JAIL = Path(__file__).resolve().parents[1] / "jail" / "program-jail.sh"
RUN_S, MEM_MB, OUT_MB = 600, 2048, 100
MOST_FILES, MOST_BYTES = 6000, 100 * 2**20
PROGRAM_BYTES = 256 * 1024
SAID_CHARS = 3000  # of each of the two outputs, the end
DEPTH = 6
TRIES, PAUSE_S = 4, 1.0

DESCRIPTION = f"""Run a Python program that lies in the space over the files of a directory.

The program is started once, with two arguments: `sys.argv[1]` is the input directory and \
`sys.argv[2]` the output directory. It sees them as ordinary directories, the output with what is \
in it already, and may write to the output alone. It sees only these two directories; nothing \
beside or above them is there. It has the standard library of Python 3, no \
network and none of these tools, and it does not see JSON metadata. It may take {RUN_S // 60} \
minutes, {MEM_MB // 1024} GB of memory and {OUT_MB} MB of output.

What it did in the output directory is done in the space when the call ends, also when the program \
failed on the way. Returns its `exit_code`, the end of what it printed (`stdout`, `stderr`), and \
how many files were `created`, `changed` and `deleted`."""
PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "file": {"type": "string", "description": "Path of the program, /<space_name>/<path>"},
        "input_dir": {"type": "string", "description": "Path of the directory it reads"},
        "output_dir": {
            "type": "string",
            "description": "Path of the directory it writes to; made when it is not there",
        },
    },
    "required": ["file", "input_dir", "output_dir"],
    "additionalProperties": False,
}


class NotRun(ValueError):
    """The call was wrong: nothing was run and nothing changed."""


class NotCopied(RuntimeError):
    """The provider gave no answer while the harness copied: said in words, since an exception of
    the transport has none of its own, and a model once got an empty error."""


@dataclass(frozen=True)
class Tool:
    """As the server's own tools are listed (`RemoteTool`)."""

    name: str = NAME
    description: str = DESCRIPTION
    parameters: dict[str, Any] = field(default_factory=lambda: PARAMETERS)

    @property
    def inputSchema(self) -> dict[str, Any]:  # noqa: N802 - the protocol's name
        return self.parameters


@dataclass
class Result:
    """What `RecordingApp` and the workers read of a tool's result."""

    structured_content: dict[str, Any]

    @property
    def content(self) -> list[Any]:
        import json
        from types import SimpleNamespace

        return [SimpleNamespace(text=json.dumps(self.structured_content, ensure_ascii=False))]


class WithProgram:
    """The server's tools, and `run_program` beside them."""

    remote = True  # no call's audit is recorded in this process

    def __init__(self, app: Any, runner: Runner) -> None:
        self._app, self._runner = app, runner

    async def list_tools(self) -> list[Any]:
        return [*await self._app.list_tools(), Tool()]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name != NAME:
            return await self._app.call_tool(name, arguments)
        wrong = set(PARAMETERS["required"]) ^ set(arguments)
        if wrong or not all(isinstance(v, str) for v in arguments.values()):
            raise NotRun(
                f"Nothing was run: {NAME} takes file, input_dir and output_dir, each a path."
            )
        return Result(await self._runner.run(**arguments))


class Runner:
    """Runs a program over directories below `top`, the only place it may be given."""

    def __init__(self, fed: FedApi, top: str, *, jail: Path = JAIL, run_s: int = RUN_S) -> None:
        self.fed, self.top, self.jail, self.run_s = fed, top.rstrip("/"), jail, run_s
        self._turn = asyncio.Semaphore(AT_ONCE)

    async def run(self, file: str, input_dir: str, output_dir: str) -> dict[str, Any]:
        program = await self._program(self._inside(file))
        source = await self._directory(self._inside(input_dir), "input_dir")
        target = self._inside(output_dir)
        began = time.monotonic()
        target_id = await self._made(target)
        try:
            inside = await self._files(source)
            before = inside if target_id == source else await self._files(target_id)
        except NotRun:
            raise
        except Exception as e:
            raise NotCopied(
                f"Nothing was run: the provider did not answer while the input was copied "
                f"({_name(e)}). Make the same call again."
            ) from e
        copied = time.monotonic() - began
        # a neutral path: it can show inside the jail
        scratch = new_scratch("k2val-prog-")
        try:
            (scratch / "program.py").write_bytes(program)
            _lay(scratch / "in", inside)
            _lay(scratch / "out", before)
            began = time.monotonic()
            code, out, err = await self._jailed(scratch)
            ran = time.monotonic() - began
            after = _unpack(scratch / "result.tar")
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        began = time.monotonic()
        done = {"created": 0, "changed": 0, "deleted": 0}
        if after is not None:
            try:
                done = await self._write_back(target_id, before, after)
            except Exception as e:
                raise NotCopied(
                    f"The program ran and ended with exit code {code}, and the provider did not "
                    f"answer while what it wrote was copied back ({_name(e)}). A part of it may be "
                    f"in the space: look what is in the output directory."
                ) from e
        answer = {
            "exit_code": code,
            "stdout": _end_of(out),
            "stderr": _end_of(err),
            **done,
            "input_files": sum(d is not None for d in inside.values()),
            "ran_s": round(ran, 1),
            "copied_s": round(copied + time.monotonic() - began, 1),
        }
        if code == 124:
            answer["note"] = f"The program was stopped after {self.run_s} s."
        elif after is None:
            answer["note"] = "What the program wrote could not be read. Nothing was changed."
        elif not any(done.values()):
            answer["note"] = "The program changed nothing in the output directory."
        return answer

    # --- the federation -----------------------------------------------------------------------

    def _inside(self, path: str) -> str:
        whole = posixpath.normpath(path)
        if whole != self.top and not whole.startswith(f"{self.top}/"):
            raise NotRun(f"Nothing was run: {path} is not below {self.top}.")
        return whole

    async def _program(self, path: str) -> bytes:
        fid = await self.fed.lookup("local", path)
        attrs = await self.fed.attrs("local", fid, ["type", "size"]) if fid else None
        if not fid or not attrs or attrs.get("type") != "REG":
            raise NotRun(f"Nothing was run: there is no program at {path}.")
        if (attrs.get("size") or 0) > PROGRAM_BYTES:
            raise NotRun(f"Nothing was run: {path} is larger than a program may be.")
        return await self.fed.content("local", fid) if attrs.get("size") else b""

    async def _directory(self, path: str, what: str) -> str:
        fid = await self.fed.lookup("local", path)
        attrs = await self.fed.attrs("local", fid, ["type"]) if fid else None
        if not fid or not attrs or attrs.get("type") != "DIR":
            raise NotRun(f"Nothing was run: {what} {path} is no directory.")
        return fid

    async def _made(self, path: str) -> str:
        """The id of a directory, made with what is above it where it is not there."""
        if await self.fed.lookup("local", path) is not None:
            return await self._directory(path, "output_dir")
        above, _, name = path.rpartition("/")
        return await self.fed.mkdir("local", await self._made(above), name)

    async def _files(self, top: str) -> dict[str, bytes | None]:
        """Every file below a directory with its content; a directory has None. Read at this site,
        as a mount here would: a file that is not here is copied by that."""
        tree = await self.fed.tree("local", top, max_depth=DEPTH)
        files = {p: e for p, e in tree.items() if e["type"] == "REG"}
        if len(files) > MOST_FILES or sum(e["size"] or 0 for e in files.values()) > MOST_BYTES:
            raise NotRun(
                f"Nothing was run: more than {MOST_FILES} files or {OUT_MB} MB. Take a part of it."
            )

        async def read(path: str, entry: dict[str, Any]) -> tuple[str, bytes]:
            size, fid = entry["size"], entry["fileId"]
            return path, await _again(lambda: self.fed.content("local", fid)) if size else b""

        out: dict[str, bytes | None] = {p: None for p, e in tree.items() if e["type"] == "DIR"}
        out.update(await self._each(read(p, e) for p, e in files.items()))
        return out

    async def _each(self, work: Iterable[Awaitable[Any]]) -> list[Any]:
        async def one(todo: Awaitable[Any]) -> Any:
            async with self._turn:
                return await todo

        return await asyncio.gather(*map(one, work))

    async def _write_back(
        self, target: str, before: dict[str, bytes | None], after: dict[str, bytes | None]
    ) -> dict[str, int]:
        tree = await self.fed.tree("local", target, max_depth=DEPTH)
        ids = {"": target, **{p: e["fileId"] for p, e in tree.items()}}
        gone = [p for p in before if p not in after]
        tops = [p for p in gone if posixpath.dirname(p) not in gone]
        await self._each(self.fed.delete("local", ids[p]) for p in tops if p in ids)
        for path in sorted(p for p, data in after.items() if data is None and p not in before):
            above, name = posixpath.split(path)
            ids[path] = await self.fed.mkdir("local", ids[above], name)
        new = {p: d for p, d in after.items() if d is not None and p not in before}
        other = {p: d for p, d in after.items() if d is not None and before.get(p, d) != d}

        async def create(path: str, data: bytes) -> None:
            above, name = posixpath.split(path)
            fid = await self.fed.create_reg("local", ids[above], name)
            if data:
                await write(fid, data)

        async def write(fid: str, data: bytes) -> None:  # the whole content: again does no harm
            await _again(lambda: self.fed.put("local", fid, data, None))

        await self._each(create(p, d) for p, d in new.items())
        await self._each(write(ids[p], d) for p, d in other.items())
        deleted = sum(before[p] is not None for p in gone)
        return {"created": len(new), "changed": len(other), "deleted": deleted}

    # --- the jail -----------------------------------------------------------------------------

    async def _jailed(self, scratch: Path) -> tuple[int, bytes, bytes]:
        args = [str(scratch / n) for n in ("program.py", "in", "out", "result.tar")]
        limits = {"RUN_S": self.run_s, "MEM_MB": MEM_MB, "OUT_MB": OUT_MB}
        with (scratch / "stdout").open("wb") as out, (scratch / "stderr").open("wb") as err:
            proc = await asyncio.create_subprocess_exec(
                str(self.jail),
                *args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                env={"PATH": "/usr/bin:/bin", **{k: str(v) for k, v in limits.items()}},
            )
        try:
            code = await proc.wait()
        except BaseException:
            proc.kill()
            raise
        return code, _tail(scratch / "stdout"), _tail(scratch / "stderr")


async def _again(what: Callable[[], Awaitable[Any]]) -> Any:
    """A request that may be made twice, up to `TRIES` times: among a thousand files one gets no
    answer in time on a busy host."""
    for n in range(1, TRIES + 1):
        try:
            return await what()
        except Exception:
            if n == TRIES:
                raise
            await asyncio.sleep(PAUSE_S * n)
    return None


def _name(e: Exception) -> str:
    return (str(e) or type(e).__name__)[:200]


def _tail(path: Path) -> bytes:
    """The end of what the program printed, however much that was."""
    with path.open("rb") as f:
        f.seek(0, io.SEEK_END)
        f.seek(max(0, f.tell() - 4 * SAID_CHARS))
        return f.read()


def _end_of(data: bytes) -> str:
    text = data.decode("utf-8", "replace")
    return text if len(text) <= SAID_CHARS else f"[...]{text[-SAID_CHARS:]}"


def _lay(folder: Path, files: dict[str, bytes | None]) -> None:
    folder.mkdir()
    for path in sorted(p for p, data in files.items() if data is None):
        (folder / path).mkdir(parents=True, exist_ok=True)
    for path, data in files.items():
        if data is not None:
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_bytes(data)


def _unpack(packed: Path) -> dict[str, bytes | None] | None:
    """What the program left in its output directory, read as the untrusted data it is: files and
    directories with a plain relative path, and no more than the jail lets through."""
    out: dict[str, bytes | None] = {}
    left = MOST_BYTES
    try:
        with tarfile.open(packed) as tar:
            for member in tar:
                path = PurePosixPath(member.name)
                if path.is_absolute() or ".." in path.parts or not path.parts:
                    continue
                if member.isdir():
                    out[str(path)] = None
                elif member.isreg():
                    if member.size > left or len(out) >= 2 * MOST_FILES:
                        return None
                    left -= member.size
                    source = tar.extractfile(member)
                    out[str(path)] = source.read() if source else b""
    except (tarfile.TarError, OSError, EOFError):
        return None
    return out
