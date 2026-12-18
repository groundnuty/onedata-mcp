"""
Metadata query API.

Composes existing primitives (`list_files_recursively` + `get_file_metadata`)
into a depth- and result-bounded recursive predicate evaluator over JSON
metadata. No harvester / OpenSearch dependency — see
`design/02-query-by-metadata-no-harvester.md` for the rationale.
"""

from __future__ import annotations

from typing import Any

from onedata_mcp.api.files import get_file_metadata, list_files_recursively

DEFAULT_MAX_DEPTH = 5
DEFAULT_MAX_RESULTS = 50
MAX_FILES_VISITED = 1000  # hard cap regardless of caller-supplied bounds
LIST_PAGE_LIMIT = 100  # max per request to list_files_recursively


def _parse_predicate(predicate: str) -> list[tuple[str, str | None]]:
    """Parse 'key=value & key=* & ...' into [(key, value_or_None), ...].

    None marks 'key=*' (match-any). Whitespace around clauses is allowed.
    Empty clauses raise ValueError.
    """
    if not predicate or not predicate.strip():
        raise ValueError("predicate must be a non-empty string")

    parsed: list[tuple[str, str | None]] = []
    for raw in predicate.split("&"):
        clause = raw.strip()
        if not clause:
            raise ValueError(f"empty predicate clause in: {predicate!r}")
        if "=" not in clause:
            raise ValueError(
                f"predicate clause {clause!r} must be 'key=value' or 'key=*' "
                f"(use single '=', not '==')"
            )
        key, _, value = clause.partition("=")
        key = key.strip()
        value = value.strip()
        if not key:
            raise ValueError(f"predicate clause {clause!r} has empty key")
        parsed.append((key, None if value == "*" else value))
    return parsed


def _depth_of(file_path: str, root_path: str) -> int:
    """Number of path segments below root_path: /space/a/b given /space → 2, and a file directly
    in root_path → 1. 25.0's recursive listing gives a path relative to the listed directory
    (M-6: 'a/b' listing /space), which is its own depth; an absolute path is counted below the
    root, or from the top when it is not under it (never less than its depth). Before design/24
    a relative path was sliced by the root's length, so `max_depth` never dropped a file."""
    root = root_path.rstrip("/")
    if file_path.startswith(root + "/"):
        file_path = file_path[len(root) :]
    return len([part for part in file_path.split("/") if part])


# What the answer says when the path was read as absolute (M-89). It names no path: a model that
# echoes it in an answer must not have the searched directory read as one of its files (PPAM's A6
# reader takes a path with no trailing slash as an answer path, in both layers; design/24). The
# model has the path it gave, and the matches are absolute paths.
READ_AS = (
    "The path starts with the space's name and names nothing under the space, so it was read "
    "as an absolute path."
)


def _parts(value: str) -> list[str]:
    """The non-empty '/'-separated parts of a value: '//' and a leading or trailing '/' add none."""
    return [part for part in value.split("/") if part]


def _checked(space: str, path: str) -> tuple[str, list[str]]:
    """The space as a path of its parts, and the path's parts, refused before any request when the
    space names nothing or either has a '.' or '..' part: such a value could search outside the
    space, in either reading (the external review of design/24; the file tools refuse such parts
    the same way, C-7). A space with a '/' inside is kept as a path, as the join has always taken
    it; empty parts are dropped, so the path looked up, `read_as` and the matches are canonical."""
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
    """The subtree `path` names under the space, as the tool's field says: no parts ('/', '') is
    the whole space; any other path is put under it with one '/' between them, its trailing '/'
    kept. (Before M-89's fix the join put none: 'a6' under 'omcp-x' was '/omcp-xa6', and '41'
    under 'omcp-deepseek' another space, '/omcp-deepseek41'.)"""
    if not parts:
        return f"/{space}"
    return f"/{space}/" + "/".join(parts) + ("/" if trailing else "")


def _as_absolute(space: str, parts: list[str], trailing: bool) -> str | None:
    """The path read as an absolute path, when its first part is the space itself (M-89): Bielik
    gave the brief's '/omcp-x/<dir>/a6/', which the join made '/omcp-x/omcp-x/<dir>/a6/'. The
    space's own path, with a leading '/' and the trailing one kept as given. None for any other
    first part; '.' and '..' parts are refused before (`_checked`)."""
    if not parts or parts[0] != space:
        return None
    return "/" + "/".join(parts) + ("/" if trailing else "")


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
        if expected is not None and str(metadata[key]) != expected:
            return False, []
        matched.append(key)
    return True, matched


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
    per-file `get_file_metadata(['json'])`, with client-side filtering.
    Bounded by `max_depth` (path depth from `path`), `max_results` (cap on
    returned matches), and the module-level `MAX_FILES_VISITED` (hard cap).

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
          "matches": [{"path": str, "fileId": str, "matched_keys": [str]}],
          "truncated": bool,    # True if any cap fired
          "files_visited": int, # actual count
          "read_as": str,       # only when `path` was read as an absolute path (M-89)
        }

    A `path` is first read under the space, as the field says. When that names nothing (its
    lookup answers a structured not-found) and the path's first part is the space, it is read as
    an absolute path, the space's own, and the answer says so in `read_as` (M-89; as batch 3
    reads a path given as a space, M-76). A space with a top-level directory named like itself
    keeps the reading under the space. Any other failure of the lookup is raised as before. A
    space that names nothing, and a '.' or '..' part in the space or the path, are refused before
    any request; empty parts ('//') are dropped (`_checked`).
    """
    if max_depth < 1:
        raise ValueError("max_depth must be >= 1")
    if max_results < 1:
        raise ValueError("max_results must be >= 1")

    clauses = _parse_predicate(predicate)
    space_name, path_parts = _checked(space, path)
    trailing = path.endswith("/")
    root_path = _joined(space_name, path_parts, trailing)
    read_as: str | None = None

    matches: list[dict[str, Any]] = []
    files_visited = 0
    truncated = False
    next_token: str | None = None
    first_page = True

    while files_visited < MAX_FILES_VISITED and len(matches) < max_results:
        page_limit = min(
            LIST_PAGE_LIMIT,
            MAX_FILES_VISITED - files_visited,
        )
        try:
            page = await list_files_recursively(
                root_path,
                attributes=["fileId", "path"],
                limit=page_limit,
                token=next_token,
                accepts_id=False,  # a space and a subtree under it: no advice mentions an id
            )
        except FileNotFoundError:
            absolute = _as_absolute(space_name, path_parts, trailing) if first_page else None
            if absolute is None:
                raise
            root_path = absolute
            read_as = READ_AS
            page = await list_files_recursively(
                root_path,
                attributes=["fileId", "path"],
                limit=page_limit,
                token=next_token,
                accepts_id=False,
            )
        first_page = False
        files = page.get("files", [])
        if not files:
            break

        for entry in files:
            files_visited += 1
            file_path = entry.get("path", "")
            if max_depth and _depth_of(file_path, root_path) > max_depth:
                continue

            file_id = entry.get("fileId")
            if not file_id:
                continue

            metadata_payload = await get_file_metadata(file_id, ["json"])
            json_meta = metadata_payload.get("json")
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
                matches.append(
                    {
                        "path": abs_path,
                        "fileId": file_id,
                        "matched_keys": matched_keys,
                    }
                )
                if len(matches) >= max_results:
                    truncated = True
                    break

        next_token = page.get("nextPageToken")
        if not next_token or page.get("isLast"):
            break

    if files_visited >= MAX_FILES_VISITED:
        truncated = True

    result: dict[str, Any] = {
        "matches": matches,
        "truncated": truncated,
        "files_visited": files_visited,
    }
    if read_as is not None:
        result["read_as"] = read_as
    return result
