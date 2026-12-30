"""
Metadata query API.

Composes existing primitives (`list_files_recursively` + `get_file_metadata`)
into a depth- and result-bounded recursive predicate evaluator over JSON
metadata. No harvester / OpenSearch dependency — see
`design/02-query-by-metadata-no-harvester.md` for the rationale.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import time
from collections.abc import AsyncGenerator
from typing import Any

import anyio

from onedata_mcp.api.files import get_file_metadata, list_files_recursively
from onedata_mcp.limits import SEARCH_ENV, SEARCH_TIME_ENV, limit_of
from onedata_mcp.tool_call import offers

DEFAULT_MAX_DEPTH = 5
DEFAULT_MAX_RESULTS = 50
MAX_FILES_VISITED = 1000  # hard cap regardless of caller-supplied bounds; SEARCH_ENV sets it
LIST_PAGE_LIMIT = 100  # max per request to list_files_recursively
# Files whose metadata are read at once. A search never has more requests than these at work: the
# next page is listed when the reads of the last one are over.
READS_AT_ONCE = 8
MAX_S = 45  # seconds; many clients give a call 60 (M-40). SEARCH_TIME_ENV sets it

_monotonic = time.monotonic


class _OutOfTime(Exception):
    """The search's time is over before the next file was read."""


class _OtherSign(ValueError):
    """A clause has another sign in the place of one '=', and the call is shown (M-227)."""


class _Compares(ValueError):
    """A clause asks for more, less or other than a value, which this tool cannot do (M-227)."""


_FINDS_ONLY = (
    "this tool cannot compare. In the JSON metadata set on files, 'key=value' finds those with "
    "exactly that value and 'key=*' those with any"
)
# `stage!=raw`, `energy >= 5`, `energy>5`. Behind the first "=" such a sign is the value's own.
_COMPARES = re.compile(r"([^=<>]*?)([!~<>]=)|([\w.:-]*)\s*(<>|<|>)\s*[^\s=]")
# `stage:raw`, `dc:creator: x`. Not `http://x/y`, nor what has more than one colon to choose from.
_COLON = re.compile(r"([\w.:-]*[\w.-])\s*:\s+(\S.*)|([\w.-]+)\s*:([^\s:/\\][^:]*)")
_QUOTED = re.compile(r"""(["'])((?:(?!\1).)*)\1""")


def _parse_predicate(predicate: str) -> list[tuple[str, str | None]]:
    """Parse 'key=value & key=* & ...' into [(key, value_or_None), ...].

    None marks 'key=*' (match-any). Whitespace around clauses is allowed.
    Empty clauses raise ValueError, and so does another sign than one '=': `stage==raw` was read as
    the value `=raw`, and found nothing (M-227). A value that begins with '=' is given in quotes.
    """
    if not predicate or not predicate.strip():
        raise ValueError("predicate must be a non-empty string")

    parsed: list[tuple[str, str | None]] = []
    corrected: list[str] = []
    wrong = ""
    for raw in predicate.split("&"):
        clause = raw.strip()
        if not clause:
            raise ValueError(f"empty predicate clause in: {predicate!r}")
        key, sign, value = _signed(clause)
        if not sign:
            raise ValueError(
                f"predicate clause {clause!r} must be 'key=value' or 'key=*' "
                f"(use single '=', not '==')"
            )
        if not key:
            raise ValueError(f"predicate clause {clause!r} has empty key")
        if sign == "==":
            wrong = wrong or (
                f"{clause!r} has more than one '='. A value that itself begins with '=' is given "
                "in quotes. With one '='"
            )
        elif sign in (":", ":="):
            wrong = wrong or f"{clause!r} has '{sign}' in place of '='. With '='"
        elif sign != "=":
            raise _Compares(f"{clause!r} asks with '{sign}', and {_FINDS_ONLY}")
        corrected.append(_written(key, value))
        parsed.append((key, None if value == "*" else value))
    if wrong:
        call = _quoted(" & ".join(corrected))
        raise _OtherSign(f"{wrong}, the call is: predicate={call}")
    return parsed


def _written(key: str, value: str | None) -> str:
    """A clause as this tool takes it: a value that begins with '=' is given in quotes."""
    quote = ("'" if '"' in value else '"') if value and value.startswith("=") else ""
    return f"{key}=" + ("*" if value is None else f"{quote}{value}{quote}")


def _signed(clause: str) -> tuple[str, str, str]:
    """A clause's key, its sign and its value: '=', or what stands in its place, such as '==', ':'
    or '>='. The sign is "" where there is none, or where the value behind another than '=' is
    missing or has one more '=' in it, so that no call for it is certain."""
    if compares := _COMPARES.match(clause):
        key, sign = compares[1] or compares[3] or "", compares[2] or compares[4]
        return key.strip(), sign, ""
    key, sign, value = (part.strip() for part in clause.partition("="))
    if not sign:
        if not (colon := _COLON.fullmatch(clause)):
            return key, "", ""
        key, sign, value = colon[1] or colon[3], ":", (colon[2] or colon[4]).strip()
    elif (quoted := _QUOTED.fullmatch(value)) and quoted[2].startswith("="):
        return key, sign, quoted[2]
    elif more := re.match(r"[=\s]+", value):
        sign, value = "==", value[more.end() :]
    elif key.endswith(":"):
        key, sign = key[:-1].rstrip(), ":="
    if sign == "=":
        return key, sign, value
    if quoted := _QUOTED.fullmatch(value):  # a program's quotes, or JSON's, go with its sign
        value = quoted[2]
    elif not value or "=" in value:
        return key, "", ""
    return key, sign, value


def _depth_of(file_path: str, root_path: str) -> int:
    """Number of path segments below root_path; 25.0's recursive listing gives paths relative to
    the listed directory (M-6)."""
    root = root_path.rstrip("/")
    if file_path.startswith(root + "/"):
        file_path = file_path[len(root) :]
    return len([part for part in file_path.split("/") if part])


# M-89: said when the path was read as absolute. It names no path.
READ_AS = (
    "The path starts with the space's name and names nothing under the space, so it was read "
    "as an absolute path."
)
# M-190: said when `space` was a whole path as well: the two were joined to a path that is not
# there, and the refusal was drawn 40 times running.
PATH_SEARCHED = "space and path each give a whole path; the one in path was searched."


# --- a search for what is no metadata (M-191, M-192, design/62) -----------------------------------
#
# With every tool on offer, models take this one for a search over anything: `qosStatus=impossible`,
# `path=/…/inbox/`, `true`. The empty answer was read as "there are none", and the refusal, which
# named no other way, was drawn again and again.


async def _other_tools(root: str | None, files: str) -> str:
    """Which tools give what this one does not, of those that are offered: with the call that lists
    the `files` under `root`, where it is known."""
    ways = []
    if await offers("list_files_recursively"):
        call = f"list_files_recursively(parent_id_or_path={_quoted(root)})" if root else ""
        ways.append(f"To list {files}, call {call or 'list_files_recursively'}.")
    if await offers("get_file_qos_summary"):
        ways.append("A file's QoS rules are read with get_file_qos_summary, one file at a time.")
    return " ".join(ways)


def _quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _a_or_b(names: list[str]) -> str:
    shown = [repr(n if len(n) <= 60 else n[:60] + "…") for n in names]
    return " or ".join([", ".join(shown[:-1]), shown[-1]] if len(shown) > 1 else shown)


async def _never_set_note(
    clauses: list[tuple[str, str | None]], set_keys: set[str], read: int
) -> str | None:
    """What an answer without a match says when a key it asked for is on none of the files read:
    that it is on none, what this tool does not look at, and which tools do (M-191)."""
    unset = list(dict.fromkeys(key for key, _ in clauses if key not in set_keys))
    if not unset or not read:
        return None
    none = "The one file read has no" if read == 1 else f"None of the {read} files read has a"
    their = "its" if read == 1 else "their"
    ways = []
    if await offers("list_files_recursively"):
        ways.append("files are listed with list_files_recursively")
    if await offers("get_file_qos_summary"):
        ways.append(f"a file's QoS rules {'' if ways else 'are '}read with get_file_qos_summary")
    way = ", ".join(ways)
    return (
        f"{none} JSON metadata key {_a_or_b(unset)}, so this says nothing about {their} QoS rules, "
        "copies, names or sizes." + (f" {way[0].upper()}{way[1:]}." if way else "")
    )


# `stage=raw and owner=x`: a second clause that the first one's value holds.
_JOINED = re.compile(r"\s+(and|or)\s+(?=[\w.:-]+\s*=)", re.IGNORECASE)


def _read_whole_note(clauses: list[tuple[str, str | None]]) -> str | None:
    """What an answer without a match says where quotes, or another clause, were looked for as part
    of a value: a file on which it is so written is a match, and without one it was probably not
    meant (M-227)."""
    parts: list[str] = []
    whole = quotes = ""
    for key, value in clauses:
        first, *rest = _JOINED.split("*" if value is None else value)
        if rest:
            whole = whole or f"{value!r} was looked for as one value."
            if "or" in (word.lower() for word in rest[::2]):
                return f"{whole} This tool has no 'or': each side of it is a search of its own."
        elif _QUOTED.fullmatch(first):
            quotes = quotes or f"The quotes in {_written(key, value)!r} were looked for as part of"
        parts += [_written(key, first), *rest[1::2]]
    if not whole and not quotes:
        return None
    lead = f"{whole} Clauses are joined by '&'" if whole else f"{quotes} the value. Without them"
    try:
        meant = [
            (key, value and _unquoted(value)) for key, value in _parse_predicate("&".join(parts))
        ]
    except ValueError:
        return f"{lead}."
    call = _quoted(" & ".join(_written(key, value) for key, value in meant))
    return f"{lead}, {'so ' if whole else ''}the call is: predicate={call}."


def _unquoted(value: str) -> str:
    quoted = _QUOTED.fullmatch(value)
    return quoted[2] if quoted else value


def _given_root(space: str, path: str) -> str | None:
    """The directory that `space` and `path` give, as an absolute path; None when they give none."""
    try:
        name, parts = _checked(space, path)
        trailing = path.endswith("/")
        return _as_absolute(name, parts, trailing) or _joined(name, parts, trailing)
    except ValueError:
        return None


async def _no_predicate(refused: ValueError, space: str, path: str) -> ValueError:
    """The refusal of what is no predicate, with the tools that do what was meant (M-192). Another
    sign than one '=' is said to be that, with the call; what compares may be meant of the files
    and not of their metadata, such as `size>100`, so it gets the other tools too (M-227)."""
    ways = [f"Nothing was searched: {refused}."]
    if isinstance(refused, _OtherSign):
        return ValueError(ways[0])
    if not isinstance(refused, _Compares):
        ways.append("This tool finds files by the JSON metadata set on them.")
    elif await offers("get_file_metadata"):
        ways.append("The value itself is read with get_file_metadata, one file at a time.")
    ways.append(await _other_tools(_given_root(space, path), "the files under a directory"))
    return ValueError(" ".join(filter(None, ways)))


def _parts(value: str) -> list[str]:
    """The non-empty '/'-separated parts of a value: '//' and a leading or trailing '/' add none."""
    return [part for part in value.split("/") if part]


def _checked(space: str, path: str) -> tuple[str, list[str]]:
    """The space and the path as parts. Refuses, before any request, an empty space and any '.'
    or '..' part, which could search outside the space (M-89)."""
    space_parts = _parts(space)
    if not space_parts:
        raise ValueError(f"space {space!r} names no space: give the space's name.")
    if any(part in (".", "..") for part in space_parts):
        raise ValueError(f"space {space!r} has a '.' or '..' part: give the space's name.")
    path_parts = _parts(path)
    if any(part in (".", "..") for part in path_parts):
        raise ValueError(
            f"path {path!r} has a '.' or '..' part: give the subtree under the space without them."
        )
    return "/".join(space_parts), path_parts


def _joined(space: str, parts: list[str], trailing: bool) -> str:
    """The subtree `path` names under the space, joined with one '/' (M-89)."""
    if not parts:
        return f"/{space}"
    return f"/{space}/" + "/".join(parts) + ("/" if trailing else "")


def _as_absolute(space: str, parts: list[str], trailing: bool) -> str | None:
    """The path read as absolute, when its first part is the space itself; else None (M-89). The
    space may be given as a path too: then its first part is the space (M-190)."""
    if not parts or parts[0] != space.split("/")[0]:
        return None
    return "/" + "/".join(parts) + ("/" if trailing else "")


def _is_value(value: Any, asked: str) -> bool:
    """Whether a value is the one asked for: as Python prints it, or, for true, false and null, as
    JSON writes them, which is how they were given and how a reading shows them (M-221)."""
    if str(value) == asked:
        return True
    return (value is None or isinstance(value, bool)) and json.dumps(value) == asked


# Of a list by which a file matched: how many of its items the match shows, and how much of a text.
ITEMS_SHOWN, TEXT_SHOWN = 10, 40


def _in_list(value: Any, asked: str | None) -> bool:
    """Whether the value is a list that has the one asked for in it, as a MongoDB query for a value
    finds it in an array (M-220). A list given whole, as Python prints it, is no such match."""
    if asked is None or not isinstance(value, list) or _is_value(value, asked):
        return False
    return any(_is_value(item, asked) for item in value)


def _lists(metadata: dict[str, Any], clauses: list[tuple[str, str | None]]) -> dict[str, Any]:
    """The lists by which a file matched, by key. A match shows them whole, since a file with other
    values beside the one asked for is not a file with that one alone; what is cut says so."""
    shown = {}
    for key, asked in clauses:
        if not _in_list(value := metadata[key], asked):
            continue
        items = [
            f"{item[: TEXT_SHOWN - 1]}…"
            if isinstance(item, str) and len(item) > TEXT_SHOWN
            else item
            for item in value[:ITEMS_SHOWN]
        ]
        more = len(value) - len(items)
        shown[key] = [*items, f"… and {more} more"] if more else items
    return shown


def _matches(metadata: Any, clauses: list[tuple[str, str | None]]) -> tuple[bool, list[str]]:
    """Return (all_clauses_matched, list_of_matched_keys).

    Only top-level keys of a JSON object are considered. Non-object metadata
    (None, str, list) never matches a key=value clause.
    """
    if not isinstance(metadata, dict):
        return False, []
    matched: list[str] = []
    for key, expected in clauses:
        if key not in metadata:
            return False, []
        value = metadata[key]
        if expected is not None and not (_is_value(value, expected) or _in_list(value, expected)):
            return False, []
        matched.append(key)
    return True, matched


async def _read_in_order(
    entries: list[dict[str, Any]], wanted: list[bool], deadline: float
) -> AsyncGenerator[tuple[dict[str, Any], dict[str, Any] | None], None]:
    """Each entry, in the order given, with the answer of the read of its JSON metadata where it is
    `wanted`. Up to READS_AT_ONCE are read at a time, ahead of the one that is due. A read's error
    is raised when its file is due, so one behind where the caller stops is never seen.
    `_OutOfTime` when the file that is due is not read by the deadline. Reads still at work when
    this is closed, or cancelled, are cancelled and waited for."""
    reads: dict[int, asyncio.Task[dict[str, Any]]] = {}
    ahead = 0
    try:
        for index, entry in enumerate(entries):
            while ahead < len(entries) and len(reads) < READS_AT_ONCE and _monotonic() < deadline:
                if wanted[ahead]:
                    read = get_file_metadata(entries[ahead]["fileId"], ["json"])
                    reads[ahead] = asyncio.create_task(read)
                ahead += 1
            if not wanted[index]:
                yield entry, None
                continue
            if index not in reads:
                raise _OutOfTime
            done, _ = await asyncio.wait({reads[index]}, timeout=max(0, deadline - _monotonic()))
            if not done:
                raise _OutOfTime
            yield entry, reads.pop(index).result()
    finally:
        for task in reads.values():
            task.cancel()
        with anyio.CancelScope(shield=True):  # a cancelled call waits for its reads to end too
            await asyncio.gather(*reads.values(), return_exceptions=True)


async def query_by_metadata(
    space: str,
    predicate: str,
    *,
    path: str = "/",
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_results: int = DEFAULT_MAX_RESULTS,
) -> dict[str, Any]:
    """Find files in a space whose JSON metadata matches a predicate.

    Strategy: recursive `list_files_recursively` from `space + path`, then
    per-file `get_file_metadata(['json'])`, READS_AT_ONCE at a time, with
    client-side filtering; the answer is as if one file were read after another.
    Bounded by `max_depth` (path depth from `path`), `max_results` (cap on
    returned matches), the module-level `MAX_FILES_VISITED` (hard cap) and
    `MAX_S` seconds: past them the answer is what was read by then.

    Args:
        space: Onedata space name.
        predicate: 'key=value' or 'key=*' clauses, '&'-joined for AND.
            Examples: 'pipeline_stage=anonymised',
            'pipeline_stage=raw & reviewed=*'.
            Note: only single '=' is accepted (Python-trained-LLMs typing
            'key==value' will see a clear ValueError).
        path: subtree under the space to search. Default '/'.
        max_depth: path-depth cap below `path`.
        max_results: cap on returned matches.

    Returns:
        {
          "matches": [{"path": str, "fileId": str, "matched_keys": [str],
                       "values": {key: list}}],  # only where a list has the value in it (M-220)
          "truncated": bool,    # True if any cap fired
          "files_visited": int, # actual count
          "read_as": str,       # only when `path` was read as an absolute path (M-89)
          "note": str,          # only without a match: a key asked for is on no file (M-191), or
                                # quotes or a second clause were read as part of a value (M-227)
        }

    A `path` that names nothing under the space, and whose first part is the space, is read as
    absolute, said in `read_as` (M-89); so it is when `space` is a path itself (M-190).
    """
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")
    if max_results < 1:
        raise ValueError("max_results must be >= 1")

    try:
        clauses = _parse_predicate(predicate)
    except ValueError as refused:
        raise await _no_predicate(refused, space, path) from None
    space_name, path_parts = _checked(space, path)
    trailing = path.endswith("/")
    root_path = _joined(space_name, path_parts, trailing)
    read_as: str | None = None

    matches: list[dict[str, Any]] = []
    files_visited = 0
    too_deep = 0
    read, set_keys = 0, set[str]()  # files whose metadata was read, and the keys on them
    truncated = False
    next_token: str | None = None
    first_page = True

    most = limit_of(SEARCH_ENV, MAX_FILES_VISITED)
    seconds = limit_of(SEARCH_TIME_ENV, MAX_S)
    deadline = _monotonic() + seconds
    out_of_time = False

    async def listed(where: str, limit: int, copied_id: bool) -> dict[str, Any]:
        page = list_files_recursively(
            where,
            attributes=["fileId", "path"],
            limit=limit,
            token=next_token,
            copied_id=copied_id,
            accepts_id=False,  # a space and a subtree under it: no advice mentions an id
        )
        try:
            return await asyncio.wait_for(page, max(0, deadline - _monotonic()))
        except TimeoutError:
            raise _OutOfTime from None

    try:
        while files_visited < most and len(matches) < max_results:
            page_limit = min(
                LIST_PAGE_LIMIT,
                most - files_visited,
            )
            absolute = _as_absolute(space_name, path_parts, trailing) if first_page else None
            try:
                # copied_id: no other reading of it is left
                page = await listed(root_path, page_limit, first_page and absolute is None)
            except FileNotFoundError:
                if absolute is None:
                    raise
                root_path = absolute
                read_as = PATH_SEARCHED if "/" in space_name else READ_AS
                page = await listed(root_path, page_limit, True)
            first_page = False
            files = page.get("files", [])
            if not files:
                break

            wanted = [
                bool(entry.get("fileId"))
                and not (max_depth and _depth_of(entry.get("path", ""), root_path) > max_depth)
                for entry in files
            ]
            async with contextlib.aclosing(_read_in_order(files, wanted, deadline)) as results:
                async for entry, metadata_payload in results:
                    files_visited += 1
                    file_path = entry.get("path", "")
                    if max_depth and _depth_of(file_path, root_path) > max_depth:
                        too_deep += 1
                        continue

                    file_id = entry.get("fileId")
                    if not file_id:
                        continue

                    json_meta = metadata_payload.get("json")
                    read += 1
                    if isinstance(json_meta, dict):
                        set_keys.update(json_meta)
                    ok, matched_keys = _matches(json_meta, clauses)
                    if ok:
                        # Onedata's list_files_recursively returns paths relative
                        # to the search root (e.g. 'batch01/f1.txt' when called
                        # from `/<space>/a6`, or 'a6/batch01/f1.txt' when called
                        # from `/<space>`). Normalize to absolute by prepending
                        # `root_path` so the response is consistent regardless of
                        # the `path` argument. See research/empirical-mcp-server-
                        # findings.md M-1.
                        if file_path.startswith("/"):
                            abs_path = file_path
                        else:
                            abs_path = f"{root_path.rstrip('/')}/{file_path.lstrip('/')}"
                        match = {"path": abs_path, "fileId": file_id, "matched_keys": matched_keys}
                        if lists := _lists(json_meta, clauses):
                            match["values"] = lists
                        matches.append(match)
                        if len(matches) >= max_results:
                            truncated = True
                            break

            next_token = page.get("nextPageToken")
            if not next_token or page.get("isLast"):
                break
    except _OutOfTime:
        out_of_time = True

    if files_visited >= most:
        truncated = True

    result: dict[str, Any] = {
        "matches": matches,
        "truncated": truncated,
        "files_visited": files_visited,
    }
    not_searched = []  # not looked at, so "none" is no answer for them
    if too_deep:
        files_deep = f"{too_deep} file{'' if too_deep == 1 else 's'}"
        not_searched.append(f"{files_deep} deeper than max_depth={max_depth}")
    if out_of_time:
        which = f"the files after the first {files_visited}" if files_visited else "any file"
        not_searched.append(f"{which}, not reached within {seconds} s")
    if not_searched:
        result["truncated"] = True
        result["not_searched"] = "; ".join(not_searched)
    if read_as is not None:
        result["read_as"] = read_as
    if not matches and read:
        note = await _never_set_note(clauses, set_keys, read) or _read_whole_note(clauses)
        if note:
            result["note"] = note
    return result
