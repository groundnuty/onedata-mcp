import asyncio
import contextlib
import json
import logging
import os
import re
from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any, Optional
from urllib.parse import urlparse

from fastmcp import Context, FastMCP
from mcp.shared.exceptions import McpError
from pydantic import BeforeValidator, Field, WithJsonSchema

from onedata_mcp.answers import about_file
from onedata_mcp.api import json_text, names_there, rdf_text, trash
from onedata_mcp.api.files import (
    _ID_HEADER_ZEROS,
    _ID_PAYLOAD_STARTS,
    LISTING_MOST,
    METADATA_TYPES,
    Only,
    _looks_like_directory_intent,
    _shown,
    _starts_as_file_id,
    aims_at,
    complete_own_file,
    completed_note,
    copy_file,
    create_file,
    download_file_with_meta,
    file_exists_message,
    get_file_attributes,
    get_file_distribution,
    get_file_id,
    get_file_metadata,
    grep_file_content,
    list_children,
    list_files_recursively,
    listing_parent_id,
    lost_newline_note,
    move_file,
    read_start_of_file,
    remember_made,
    remember_read,
    remember_written,
    set_file_metadata_and_kind,
    set_file_xattrs,
    set_json_metadata,
    told_as_a_file,
    unchanged_note,
)
from onedata_mcp.api.files import (
    create_directory as api_create_directory,
)
from onedata_mcp.api.readiness import parse_distribution
from onedata_mcp.api.spaces import site_names
from onedata_mcp.copied_ids import reads_file_id, writes_file_id
from onedata_mcp.first_characters import (
    FirstCharacters,
    bytes_needed,
    number_of_characters,
    start_of_text,
)
from onedata_mcp.inputs import LEFT_OUT, PageToken, no_value
from onedata_mcp.page_tokens import Listing, with_token_read_as
from onedata_mcp.session_memory import session_memory
from onedata_mcp.small_model_gates import NAME_DIRECTORY_FILES, gate_on
from onedata_mcp.tool_call import offers
from onedata_mcp.tool_hints import ADDS_ONCE, MOVES, READS, REPLACES_OR_REMOVES
from onedata_mcp.tool_maturity import is_offered
from onedata_mcp.utils import OnedataError

logger = logging.getLogger(__name__)

# --- `holds_whole_file` in get_file_distribution's provider entries (SF3, design/16) ----------

WHOLE_FILE_SIZE_NOTE = (
    "The file's size is 0 or not reported, so whether this provider holds the whole file "
    "cannot be told from its blocks."
)
WHOLE_FILE_BLOCKS_NOTE = (
    "This provider's blocks could not be read in full, so whether it holds the whole file "
    "is not known."
)


def _add_holds_whole_file(result: dict[str, Any]) -> None:
    """Say, on each readable provider entry of a regular file's distribution, whether that
    provider's blocks cover the whole file: `holds_whole_file` true or false, so that an entry
    with a size and no blocks cannot be read as a copy.

    The file's size is the largest `virtualSize` or `logicalSize` any provider reports, or a
    block's end if that is larger: a smaller, stale size must not make a partial replica look
    whole. When no provider reports a size above 0, or a provider's blocks could not be read in
    full (and what was read does not cover the file), the field is null with a note: no guess.
    A directory has no blocks, so its entries are left as they are, as are the failed entries
    (they hold only an error).
    """
    per_provider = result.get("distributionPerProvider")
    if result.get("type") == "DIR" or not isinstance(per_provider, dict):
        return
    reported = [
        value
        for info in per_provider.values()
        if isinstance(info, dict) and info.get("success") is not False
        for value in (info.get("virtualSize"), info.get("logicalSize"))
        if isinstance(value, int) and not isinstance(value, bool)
    ]
    size_known = bool(reported) and max(reported) > 0
    dist = parse_distribution(result)
    for provider_id, info in per_provider.items():
        if not isinstance(info, dict) or info.get("success") is False:
            continue
        if not size_known:
            info["holds_whole_file"], info["holds_whole_file_note"] = None, WHOLE_FILE_SIZE_NOTE
        elif provider_id in dist.covering:
            info["holds_whole_file"] = True
        elif provider_id in dist.failed:
            info["holds_whole_file"], info["holds_whole_file_note"] = None, WHOLE_FILE_BLOCKS_NOTE
        else:
            info["holds_whole_file"] = False


def _whole_file_by_provider(result: dict[str, Any]) -> dict[str, bool | None] | None:
    """Each provider's `holds_whole_file` by its name (else its id), for the top of a regular
    file's distribution (M-98): null when not known, never false for a failed entry; None for a
    directory."""
    per_provider = result.get("distributionPerProvider")
    if result.get("type") == "DIR" or not isinstance(per_provider, dict) or not per_provider:
        return None

    def name_of(info: Any) -> str | None:
        name = info.get("providerName") if isinstance(info, dict) else None
        return name if isinstance(name, str) and name else None

    names = [name_of(info) for info in per_provider.values()]
    out: dict[str, bool | None] = {}
    for provider_id, info in per_provider.items():
        name = name_of(info)
        unique = name is not None and names.count(name) == 1 and name not in per_provider
        held = info.get("holds_whole_file") if isinstance(info, dict) else None
        if not isinstance(info, dict) or info.get("success") is False or not isinstance(held, bool):
            held = None
        out[name if unique else str(provider_id)] = held
    return out


def _held_now(result: dict[str, Any], whole: dict[str, bool | None]) -> dict[str, str]:
    """What each provider holds of a regular file, in words, for the top of its distribution
    (M-139): `whole`'s false says the same of a part and of nothing, and an entry of 0 bytes was
    read as a part copy. `whole` is `_whole_file_by_provider`'s, whose keys follow the entries.

    The share is of the file's size, from the blocks of all the provider's storages, a block that
    two of them hold counted once. What `whole` does not know is "not known", never "nothing"."""
    dist = parse_distribution(result)

    def words(provider_id: str, verdict: bool | None) -> str:
        held = dist.covered.get(provider_id)
        if verdict:
            return "the whole file"
        if verdict is None or held is None:
            return "not known"
        if held == 0:
            return "nothing"
        share = round(100 * held / dist.size, 1)
        if share == 0:
            return "less than 0.1 % of the file"
        if share == 100:
            return "more than 99.9 % of the file, not all of it"
        return f"{share:g} % of the file"

    per_provider = result["distributionPerProvider"]
    return {
        name: words(provider_id, verdict)
        for provider_id, (name, verdict) in zip(per_provider, whole.items(), strict=True)
    }


# --- the `attributes` input of get_file_attributes and list_children ---------------------------

MAX_ATTRIBUTES = 64  # the swagger names 34 attributes; `xattr.<key>` adds any number
ATTRIBUTE_NAMES_DOC = (
    "(Optional) Names of the attributes to return, at most 64. Allowed names:\n"
    "- identity and location: fileId, parentFileId, index, name, conflictingName, path, type\n"
    "- permissions: activePermissionsType, posixPermissions, acl\n"
    "- ownership, provider and shares: ownerUserId, originProviderId, directShareIds\n"
    "- links: hardlinkCount, symlinkValue\n"
    "- display ids: displayUid, displayGid\n"
    "- times and size: creationTime, atime, mtime, ctime, size\n"
    "- replication: isFullyReplicatedLocally, localReplicationRate\n"
    "- metadata: hasCustomMetadata, hasJsonMetadata, jsonMetadata, and xattr.<key> for one "
    "extended attribute"
)
DEFAULT_ATTRIBUTES_DOC = (
    "path, name, type (REG for a regular file, DIR for a directory, SYMLNK for a symbolic "
    "link), size, posixPermissions, atime and mtime"
)


# The longest JSON text read as a list of names: 64 names of 128 characters, quoted and
# separated. Anything longer is refused before it is decoded.
MAX_ATTRIBUTES_TEXT = MAX_ATTRIBUTES * 132


# M-115: one name or names joined by commas, each part shaped like an attribute name: letters,
# digits, '_' and '.', or an `xattr.<key>`. Any other string keeps the refusal below.
_NAME = r"(?:xattr\.[^\s,\"'\[\]{}]+|[A-Za-z0-9_.]+)"
_NAME_LIST = re.compile(rf"{_NAME}(?:\s*,\s*{_NAME})*")


def _attribute_list(value: Any) -> Any:
    """Read a list sent as its JSON text, one name, or names joined by commas as that list
    (M-115); refuse any other string with what to send. The published schema stays a list."""
    if not isinstance(value, str):
        return value
    parsed: Any = None
    if len(value) <= MAX_ATTRIBUTES_TEXT:
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            # not JSON: a bare name or names joined by commas are read as their list (M-115)
            if _NAME_LIST.fullmatch(value.strip()):
                return [part.strip() for part in value.split(",")]
            parsed = None
    if isinstance(parsed, list) and all(isinstance(item, str) for item in parsed):
        return parsed
    raise ValueError(
        'attributes must be a list of attribute names, for example ["size", "mtime"]; '
        f"got the string {value[:80]!r}" + ("..." if len(value) > 80 else "")
    )


AttributeNames = Annotated[
    Optional[Annotated[list[str], Field(max_length=MAX_ATTRIBUTES)]],
    BeforeValidator(_attribute_list),
]
# list_files_recursively's `attributes` reads the same forms, with its schema as it was (no
# maximum: the validator adds nothing to a schema).
RecursiveAttributeNames = Annotated[Optional[list[str]], BeforeValidator(_attribute_list)]


# list_files_recursively's note: it lists files only, so it cannot show that a directory has no
# subdirectories (M-48, M-70). It names no tool.
FILES_ONLY_NOTE = (
    "Files only: subdirectories are walked for the files in them, but are not listed "
    "themselves, so no directory appears in this listing. This listing cannot show that a "
    "directory has no subdirectories, because a directory, empty or not, never appears in it. "
    "A directory's subdirectories are among its own entries, which a listing of that "
    "directory's entries shows."
)
# On a page with a token and not marked last: more files may follow (M-70).
MORE_FILES_NOTE = (
    "More files may follow: this page ends with a nextPageToken. Call again with token set to "
    "nextPageToken for the next page; the listing ends at a page with isLast true or with "
    "nextPageToken absent or null."
)


# --- list_files_recursively's `prefix` when it repeats the directory's path (M-12, design/25) ---
#
# Onedata 25.0 keeps the files whose path, relative to the listed directory, begins with `prefix`
# (a string prefix, its last part the start of a name). Bielik-11B listed `/<space>/<dir>/d2/
# datasets/` with `prefix` `d2/datasets/`, the directory's own tail, in all 16 of its PPAM D2
# trials, and got an empty listing with no error: M-89's join, one level down. The literal
# reading still comes first. It "names nothing" when a first page (no token) is a whole,
# readable, empty listing (`_names_nothing`): there is no not-found to key on. Only then, and only
# in the cases seen (`_repeats_the_directory`: the prefix is exactly the directory's own
# last parts, two or more, closed by a '/', with nothing after them and no leading '/' (or, with
# one, its whole path: M-126), and no
# start_after is given), is the prefix read as no prefix, and the answer says so (`read_as`). A
# later page decides the same way by one listing of one entry of the literal prefix from the
# start, so every page of one listing takes one reading and nothing is remembered between calls;
# the token goes with the prefix that made it. The directory is looked up once for all of a
# call's listings (`listing_parent_id`). The first form read any repeated run, kept the rest,
# read rooted paths and start_after; a narrow external review showed it misread ordinary
# prefixes (a filter inside a subdirectory named like the tail, a rooted path elsewhere, a
# name's start with a stray '/'), so it was narrowed to this (design/25).
PREFIX_READ_AS = (
    "The prefix starts with the directory's own path, or its last parts, and matches no file "
    "under the directory, so it was read without them."
)
PREFIX_DOT_PARTS = (
    "prefix {shown} has a '.' or '..' part, which no listed path has: give the start of the "
    "paths under the directory without them."
)


def _checked_prefix(prefix: str) -> tuple[list[str], bool]:
    """The prefix's non-empty parts, and whether its last part is closed by a '/'. Empty parts
    are dropped (no listed path begins with '/' or holds '//', so this changes only prefixes
    that named nothing); a whole '.' or '..' part is refused before any request, since no
    listed path has one. A last part not closed by a '/' is the start of a name and kept:
    '.' lists the files whose names begin with a dot."""
    parts = [part for part in prefix.split("/") if part]
    closed = prefix.endswith("/")
    whole = parts if closed else parts[:-1]
    if any(part in (".", "..") for part in whole):
        raise ValueError(PREFIX_DOT_PARTS.format(shown=repr(prefix)))
    return parts, closed


def _prefix_of(parts: list[str], closed: bool) -> str | None:
    """The prefix to send: its parts joined by '/', a closing '/' kept; None for no part."""
    if not parts:
        return None
    return "/".join(parts) + ("/" if closed else "")


def _repeats_the_directory(directory: str, parts: list[str], closed: bool, rooted: bool) -> bool:
    """Whether the prefix is exactly the directory's own last parts, two or more, closed by a
    '/', given without a leading '/' and with nothing after them: Bielik's `d2/datasets/`
    listing `/s/x/d2/datasets` (M-12), or more of the path up to all of it. With a leading '/' it
    is an absolute path, which names a place, not this one's tail: only the directory's whole
    path, as LFM3 and Gemma E4B gave it (M-126). Nothing else is read another way: a part after
    the repeated ones may be a filter inside a subdirectory named like the tail; an unclosed last
    part may be the start of names; one part alone is too often a common name (the narrow review
    of design/25)."""
    if not closed or len(parts) < 2:
        return False
    dir_parts = [part for part in directory.split("/") if part]
    if rooted:
        return parts == dir_parts
    return len(parts) <= len(dir_parts) and parts == dir_parts[-len(parts) :]


def _names_nothing(page: Any) -> bool:
    """A whole, readable, empty listing: no file, no directory it could not read (whose files
    might begin with the prefix), and no page after it (isLast true, or no next-page token:
    25.0 answered a null token and no isLast in the phase-A records)."""
    if not isinstance(page, dict) or page.get("files") != []:
        return False
    if page.get("inaccessiblePaths"):
        return False
    if page.get("isLast") is True:
        return True
    if page.get("isLast") is False:  # more follow, whatever the token says (the review)
        return False
    return "nextPageToken" in page and page.get("nextPageToken") in (None, "")


async def _listed_by_prefix(
    parent: str,
    prefix: str | None,
    *,
    attributes: list[str] | None,
    limit: int,
    token: str | None,
    start_after: str | None,
) -> tuple[dict[str, Any], str | None]:
    """One page of the recursive listing, and `read_as` when the prefix was read as no prefix
    (M-12; the rules above). `parent` is the resolved directory, a path or an id; the other
    reading needs its path, so a directory given by id gets the literal one, as does a call with
    `start_after`, whose value would be compared with paths read the other way."""

    parent_id: str | None = None  # one lookup for every listing of this call (the review)

    async def listed(sent: str | None, **override: Any) -> dict[str, Any]:
        args: dict[str, Any] = {"limit": limit, "token": token, "start_after": start_after}
        args.update(override)
        return await list_files_recursively(
            parent, attributes=attributes, prefix=sent, copied_id=True, parent_id=parent_id, **args
        )

    if prefix is None:
        return await listed(None), None
    parts, closed = _checked_prefix(prefix)
    literal = _prefix_of(parts, closed)
    repeats = (
        start_after is None
        and parent.startswith("/")
        and _repeats_the_directory(parent, parts, closed, prefix.startswith("/"))
    )
    if not repeats:
        return await listed(literal), None
    parent_id = await listing_parent_id(parent, attributes=attributes, copied_id=True)
    if token is None:
        page = await listed(literal)
        if not _names_nothing(page):
            return page, None
    elif not _names_nothing(await listed(literal, token=None, limit=1)):
        return await listed(literal), None
    return await listed(None), PREFIX_READ_AS


def _nothing_begins_with(prefix: str) -> str:
    """The note of a whole listing that a prefix left empty (M-247): a model that took `prefix` for
    the start of a file's name made the same call 37 times, and one gave it a star."""
    said = (
        f"No file found whose path below this directory begins with {json.dumps(prefix)}. prefix "
        "is compared with the whole path, such as sub/name.txt, from its start: a file in a "
        "subdirectory is not found by its name."
    )
    return f'{said} "*" is no pattern here.' if "*" in prefix else said


def _with_files_only_note(result: Any) -> Any:
    """list_files_recursively's answer with FILES_ONLY_NOTE on every page, and `more` on a page
    with a token not marked last (M-48, M-70)."""
    if isinstance(result, dict):
        result["note"] = FILES_ONLY_NOTE
        token = result.get("nextPageToken")
        if isinstance(token, str) and token and result.get("isLast") is not True:
            result["more"] = MORE_FILES_NOTE
    return result


def _with_name(attributes: list[str] | None) -> list[str] | None:
    """`attributes` with `name` among them, for get_file_attributes' answer (M-33).

    A model that asks a file's attributes by id for other attributes only (its mode, say) gets
    no name back and then cannot say which file it means: Qwen3-Coder did so in 4 of 8 FAi
    trials. So `name` is asked for beside whatever the caller asked for, even when the caller
    left it out. No attributes (or an empty list) means the default set, which has it. Only the
    MCP tool does this: the API function's other callers keep the attributes they ask for."""
    if not attributes or "name" in attributes:
        return attributes
    return [*attributes, "name"]


def _with_path(attributes: list[str] | None) -> list[str] | None:
    """`attributes` with `path` among them, for list_files_recursively's entries (M-158).

    Asked for `size` and `mtime` only, its entries held those two and did not say which file each
    was: GLM-4.7-Flash gave a task up over it. As `_with_name`: no attributes (or an empty list)
    means the default set, which has the path, and the API function's other callers keep the
    attributes they ask for."""
    if not attributes or "path" in attributes:
        return attributes
    return [*attributes, "path"]


GET_FILE_ATTRIBUTES_DOC = (
    "Get the attributes of a file or directory, given by path or file id.\n\n"
    "Returns an object that maps each requested attribute name to its value. Without "
    f"`attributes`, it returns {DEFAULT_ATTRIBUTES_DOC}."
)
LIST_CHILDREN_DOC = (
    "List the entries of a directory (its files and subdirectories), given by path or file "
    "id.\n\n"
    "To find the subdirectories (or the files) of a directory without paging through it, set "
    '`only` to "directories" (or "files").\n\n'
    "Without `only`, it returns one page: `children`, the requested attributes of each entry; "
    "`isLast`, true when no entries follow; and `nextPageToken`. Without `attributes`, each "
    "entry has its "
    f"{DEFAULT_ATTRIBUTES_DOC}. When `isLast` is false, call again with `token` set to "
    "`nextPageToken` to get the next page."
)
ONLY_DOC = (
    '(Optional) "directories" or "files": the server reads the directory itself and returns '
    "only the entries of that type (symbolic links are neither), with `count`, how many it "
    "found. It reads at most 10,000 entries, for at most 30 s; `allEntriesRead` says whether "
    "that was the whole directory."
)


# --- create_directory fails safe on what may be a file id ----------------------------------------
#
# create_directory is a write tool: a relative value taken for a name under the client's root is
# CREATED. The polish round decided its ids by their shape alone (`_starts_as_file_id`), as the
# read tools do, where a wrong reading only misses a lookup; its external review showed that a
# copied id with a non-hex typo, a truncated one, one with a hyphen or brackets in it, or one with
# a `/` and a name after it then became a directory. So a relative value is refused when it may
# be, or contain, a file id, and the refusal says how to make such a name anyway: its absolute
# path, which is never checked this way. A name refused here that is really a name (an MD5 sum, a
# long run of letters and digits) can still be created by that path.

# The rule create_directory was validated with: 20 or more letters and digits (design/15).
_LONG_PLAIN_NAME = re.compile(r"[A-Za-z0-9]{20,}")
_AROUND_A_COMPONENT = " \t\r\n'\"`()<>[]{}"
_AFTER_A_COMPONENT = ".,;:"
_EXTENSION = re.compile(r"\.([A-Za-z0-9]{1,8})$")
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
MAY_BE_AN_ID = (
    "Nothing was created: {shown} may be, or contain, a file id rather than a directory name. "
    "To create a directory with that name, give its absolute path, "
    "/<space_name>/<path_to_directory>."
)


def _mostly_hex(core: str) -> bool:
    """20 or more characters, at least 90% of them hex digits: an id with a typo or two."""
    return len(core) >= 20 and sum(c in _HEX_DIGITS for c in core) >= 0.9 * len(core)


def _component_may_be_an_id(component: str) -> bool:
    """One `/`-separated part, without surrounding quotes, backticks, brackets and whitespace
    and a sentence's punctuation after it: no extension (`.log`, `.csv`), and mostly hex, with
    either the hex of a payload's start (`guid#`, `shareGuid#`, the older id's term) inside or
    the header's ten zeros at its start."""
    core = component.strip(_AROUND_A_COMPONENT).rstrip(_AFTER_A_COMPONENT)
    core = core.strip(_AROUND_A_COMPONENT)
    extension = _EXTENSION.search(core)
    if not core or (extension and any(c.isalpha() for c in extension.group(1))):
        return False
    lowered = core.lower()
    marked = any(start in lowered for start in _ID_PAYLOAD_STARTS)
    return _mostly_hex(core) and (marked or lowered.startswith(_ID_HEADER_ZEROS))


def _may_be_a_file_id(value: str) -> bool:
    """A relative value create_directory must not take for a directory name: one that matches
    the rule it was validated with (20 or more letters and digits), has an id's shape
    (`_starts_as_file_id`), or has a part that may be an id (`_component_may_be_an_id`)."""
    return bool(
        _LONG_PLAIN_NAME.fullmatch(value.strip())
        or _starts_as_file_id(value)
        or any(_component_may_be_an_id(part) for part in value.split("/"))
    )


# M-92: said when the metadata was set on a directory, not on the files in it. M-122: a model
# read that and stopped, the files untagged, so the second sentence says how to reach them.
DIRECTORY_METADATA_NOTE = (
    "This is a directory: the metadata was set on the directory itself, not on the files in it. "
    "To set it on the files, set it on each file by its own path."
)
# M-195, behind the gate NameDirectoryFiles: with every tool on offer the same model then looked for
# the files with the metadata search, up to 40 times. So the server counts the files, and names them
# where they are few. LFM3 set the metadata on files so named that it was to leave alone.
FILES_NAMED = 10
FILES_COUNTED = 100  # one page of the listing
LOOK_S = 5.0  # for that look: the write is done, and its answer must not wait long


async def _files_in(directory: str) -> tuple[str, str] | None:
    """How many files are in a directory ("5 files"), and how to set metadata on them: by their
    paths where they are few, else by the call that lists them; ("", "") when there are none, and
    None when they cannot be listed."""
    try:
        async with asyncio.timeout(LOOK_S):
            page = await list_files_recursively(directory, attributes=["path"], limit=FILES_COUNTED)
        paths = [str(entry["path"]) for entry in page["files"]]
    except Exception:  # noqa: BLE001 - what is said of the files must not fail the call
        return None
    if not paths:
        return "", ""
    if (more := bool(page.get("nextPageToken"))) or len(paths) > FILES_NAMED or directory[0] != "/":
        how = "To set it on the files, set it on each file by its own path."
        if await offers("list_files_recursively"):
            how += f' list_files_recursively(parent_id_or_path="{directory}") lists them.'
        return f"{'more than ' if more else ''}{len(paths)} files", how
    named = ", ".join(p if p.startswith("/") else f"{directory.rstrip('/')}/{p}" for p in paths)
    if len(paths) == 1:
        return "one file", f"To set it on the file, set it by the file's path: {named}"
    return (
        f"{len(paths)} files",
        f"To set it on the files, set it on each of them by its own path: {named}",
    )


async def _about_a_directory(directory: str) -> tuple[str, str]:
    """DIRECTORY_METADATA_NOTE in two parts, with the files that are in the directory; as it was
    when they cannot be listed: the write happened."""
    if (files := await _files_in(directory)) is None:
        return DIRECTORY_METADATA_NOTE, ""
    count, how = files
    if not count:
        return f"{_WITHOUT_FILES} the metadata was set on the directory itself.", ""
    return f"{_ON_IT} {count} in it.", how


_WITHOUT_FILES = "This is a directory without files:"
_ON_IT = "This is a directory: the metadata was set on the directory itself, not on the"


# M-11: create_file's refusal of what looks like a directory. The sentence after it names a tool, so
# it is added only where that is offered (M-81).
DIRECTORY_INTENT = (
    "Nothing was created: {shown} with empty content and no file extension looks like a "
    "directory, but this creates a regular file, not a directory, and every later operation "
    "under that path would fail with enotdir. An empty file needs a name with an extension."
)
DIRECTORY_INSTEAD = " To make a directory, call create_directory with this path."


def _content_facts(raw: bytes) -> dict[str, Any]:
    """The size in bytes and whether the last byte is a newline, as download_file states of what
    it read and create_file of what it wrote (M-86)."""
    return {"size_bytes": len(raw), "ends_with_newline": raw.endswith(b"\n")}


def _object_as_text(value: Any) -> Any:
    """An object or a list as its JSON text."""
    return json.dumps(value, ensure_ascii=False) if isinstance(value, dict | list) else value


# M-178: the metadata given as the object it is, not as its text, is taken all the same. The
# published schema stays a text.
MetadataText = Annotated[str, BeforeValidator(_object_as_text)]
EMPTY_METADATA = (
    "Nothing was changed: metadata is empty. Give what is to be set, such as '{\"a\": 1}'."
)
READ_METADATA = " To read the file's metadata, call get_file_metadata(file_id_or_path={shown})."


# Not one word here that `trash.wants_it_replaced` takes for the user's.
SAID_OF_EXISTING = Field(
    description=(
        "What the user says of a file that is at dst_path already, copied from the request word "
        "for word. Give '' when the request does not speak of such a file: never write it yourself."
    ),
)
_COPY_DOC = """Copy a file, text or binary, to a new path in the same space, with its permissions
and custom metadata (JSON, RDF, xattrs). The source stays as it is.

Onedata makes the copy itself, so the content need not be read or written. Missing
parent directories are created. QoS rules set on the source are not copied. {existing}

Returns `fileId`, `path` and `size_bytes` of the copy, and `copied`: what it has from
the source. `not_copied` is there only when something is missing."""
# With a trash. Without one (`off`) copy_file is the published tool, by its own docstring.
COPY_DOC = _COPY_DOC.format(
    existing="""An existing
`dst_path` is refused unless the user's own words, handed on in `said_of_existing`, ask
for it to make way. A directory and a file over the size limit are refused."""
)
# To the letter as it was probed (M-202, design/64): with "at every site" alone, small models still
# answered "delete all copies" with the tool that frees one site.
DELETE_DOC = (
    "Delete a given file or directory (recursively) by id or path: every copy of it, at every "
    "site. It goes to /<space_name>/.mcp-trash, from where it can be put back."
)
DELETE_DOC_OFF = (
    "Delete a given file or directory (recursively) by id or path: every copy of it, at every "
    "site. It is removed for good: there is no trash, and it cannot be brought back."
)
# W1: of two wordings tried, the one after which `forever` was set unasked less often (design/69).
Forever = Annotated[
    bool | None,
    BeforeValidator(no_value),
    WithJsonSchema(
        {
            "type": "boolean",
            "description": (
                "(Optional) true: removed for good, at every site, with no way back. Left out or "
                "false: moved to the trash."
            ),
        }
    ),
]

# M-183: published as it was tried on models.
Replace = Annotated[
    bool | None,
    BeforeValidator(no_value),
    WithJsonSchema(
        {
            "type": "boolean",
            "description": (
                "(Optional) true: all JSON metadata of the file is replaced with what you give; "
                "its other keys are removed."
            ),
        }
    ),
]
XATTRS_STAY = (
    "Nothing was changed: replace is for JSON metadata. Xattrs that you do not give stay as they "
    "are."
)


# M-160: some tool-call formats never let a content's last newline through, so the caller can say
# that there is one. Published as it was tried on models.
EndsWithNewline = Annotated[
    bool | None,
    BeforeValidator(no_value),
    WithJsonSchema(
        {
            "type": "boolean",
            "description": (
                "(Optional) true: the file must end with a newline. The server adds it if the "
                "content came without it, as the last newline is easily lost in a tool call. Only "
                "for a copy: as download_file gives it. Leave it out for a new file."
            ),
        }
    ),
]
NEWLINE_ADDED = (
    "The content came without its last newline; it was added, as ends_with_newline asked."
)
EMPTY_CONTENT = "The content is empty, so no newline was added."
# M-241: a model's server handed line breaks on as two characters, and the model did not see it. The
# fact alone is said: no call is named, and nothing is changed, since a content may mean them.
ENDS_IN_BACKSLASH_N = (
    "The content you gave ends with a backslash and the letter n, two characters, not with a line "
    "break."
)


def _lacking_newline(content: str) -> str:
    """What makes `content` end with a newline: CRLF where every line break in it is one, else LF,
    which also makes whole a CRLF that lost its second half. Nothing for an empty content: a file
    made empty is to be filled, and must stay a beginning of what is sent then."""
    if not content or content.endswith("\n"):
        return ""
    breaks = content.count("\n")
    crlf = 0 < breaks == content.count("\r\n") and not content.endswith("\r")
    return "\r\n" if crlf else "\n"


def _root_uri_to_path(root_uri: str) -> str | None:
    parsed = urlparse(root_uri)
    if parsed.scheme == "onedata":
        space_id = parsed.netloc.strip()
        if not space_id:
            return None
        return f"/{space_id}"

    path = parsed.path.strip()
    if not path:
        return None
    return path if path.startswith("/") else f"/{path}"


FILE_FORM = "/<space_name>/<path_to_file>"
DIRECTORY_FORM = "/<space_name>/<path_to_directory>"


# --- copy_file taken for a copy at a site (M-251) -------------------------------------------------
#
# Asked to "make a copy at your site", models called copy_file, were refused and ended there: the
# refusal of such a call says which tool makes a further copy of a file's data.

SAME_PATH = (
    "Nothing was done: src_path and dst_path are the same. copy_file makes a second file at "
    "another path."
)
FURTHER_COPY = (
    "A further copy of a file's data at one more site is made by schedule_file_replication, which "
    "makes no new file."
)
# "x_copy.dat", "x (copy 2).dat", "copy_of_x.dat"
_COPY_MARK = re.compile(r"(?i)^copy[ _-]of[ _-]|[ _.-]?\(?(?<![a-z])copy(?![a-z])(?:[ _-]?\d+)?\)?")


def _same_path(src: str, dst: str) -> bool:
    return src.strip("/") == dst.strip("/")


def _named_as_a_copy(src: str, dst: str) -> bool:
    """Whether `dst` lies beside `src` and is its name with a mark of a copy."""
    (src_in, _, name), (dst_in, _, new) = (p.strip("/").rpartition("/") for p in (src, dst))
    return src_in == dst_in and new != name and _COPY_MARK.sub("", new).lower() == name.lower()


@contextlib.asynccontextmanager
async def _a_copy_at_a_site_said(src: str, dst: str, offered: bool) -> AsyncIterator[None]:
    """A refusal of a copy that shows the wish for one at a site ends with the fact on how that is
    made. The signs: a site's name where the space's belongs, or a target beside the source that is
    named as its copy."""
    try:
        yield
    except (ValueError, OSError, OnedataError) as error:
        if offered:
            said = []
            firsts = dict.fromkeys(path.strip("/").split("/")[0] for path in (src, dst))
            sites = await site_names()
            for site in (first for first in firsts if first in sites):
                said.append(
                    f"{json.dumps(site)} is a site, not a space: a path begins with a space."
                )
            # by its name alone: of what this tool itself refuses, not of a request that failed
            if said or (isinstance(error, (ValueError, OSError)) and _named_as_a_copy(src, dst)):
                said.append(FURTHER_COPY)
                error.args = (" ".join((str(error), *said)), *error.args[1:])
        raise


async def _resolve_with_mcp_root(
    path_or_id: str,
    ctx: Optional[Context],
    *,
    form: str = FILE_FORM,
    no_roots_form: str = FILE_FORM,
    is_id: Callable[[str], bool] = _starts_as_file_id,
) -> str:
    """The value as the API layer takes it: a path (absolute, or relative to the client's first
    MCP root) or a file id. The one MCP-side resolver of every tool that takes a path (issue
    #33); the API side is `files.get_file_id`.

    - An absolute path, an empty value, or an id (`is_id`) is passed on as given.
    - A value is an id when it has an id's shape (`_starts_as_file_id`): a long plain name is
      resolved under the root, and a copied id with punctuation in it goes on as an id, for the
      copy check (`files._require_complete_id`), not looked up as a path. create_directory, a
      write tool, first refuses any relative value that may be, or contain, a file id
      (`_may_be_a_file_id`), so nothing that reaches this step from it is id-like.
    - A client that offers no roots gets "Paths must start with '/'" in `no_roots_form`: the
      file form, the words it always had (seen in agent traces: the client's "List roots not
      supported" ended the agent's use of the tools), except for create_directory, which names
      the directory form there too since the polish round.
    - With no MCP session at all, as in the validation panel's in-process legs, `list_roots()`
      raises a RuntimeError ("session is not available"), which said nothing about the path: the
      same hint, in `form`.
    - An empty list of roots leaves the value as given."""
    if not path_or_id or path_or_id.startswith("/"):
        return path_or_id

    # Preserve explicit file identifiers; only relative paths are root-resolved.
    if is_id(path_or_id):
        return path_or_id

    if ctx is None:
        return path_or_id

    try:
        roots = await ctx.list_roots()
    except McpError:
        raise ValueError(
            f"Paths must start with '/': use {no_roots_form} (got {path_or_id!r})."
        ) from None
    except RuntimeError:  # only the roots request: the API errors come later, outside this try
        raise ValueError(f"Paths must start with '/': use {form} (got {path_or_id!r}).") from None
    if not roots:
        return path_or_id

    root_path = _root_uri_to_path(str(roots[0].uri))
    if not root_path:
        return path_or_id

    return f"{root_path.rstrip('/')}/{path_or_id.lstrip('/')}"


def register_module(mcp: FastMCP, *, experimental: bool = False) -> None:
    """Register onedata files module tools and prompts with the MCP server.

    When ``experimental`` is set, additionally registers the preview tools
    ``set_file_xattrs``, ``get_file_id``, ``grep_file_content`` and ``copy_file``, gated behind
    ONEDATA_MCP_EXPERIMENTAL — see onedata_mcp/experimental.py and
    design/10-tool-maturity.md.
    """

    if experimental:

        @mcp.tool(name="set_file_xattrs", annotations=REPLACES_OR_REMOVES)
        async def mcp_set_file_xattrs(
            file_id_or_path: str = Field(
                description="File id or path to the file in format /<space_name>/<path_to_file>"
            ),
            xattrs: dict[str, str] | str = Field(
                description=(
                    "Extended attributes: keys map to string values only "
                    "(omitted keys are left unchanged). Use this rather than "
                    "`set_file_metadata` for extended attributes. You may send a "
                    'JSON object string instead, e.g. \'{"license": "CC-0"}\'.'
                ),
            ),
        ) -> None:
            """Merge file extended attributes without replacing JSON/RDF metadata."""
            return await set_file_xattrs(file_id_or_path, xattrs, look=True)

        @mcp.tool(name="get_file_id", annotations=READS)
        async def mcp_get_file_id(
            path: str = Field(
                description="Path to the file in format /<space_name>/<path_to_file>"
            ),
            ctx: Optional[Context] = None,
        ) -> str:
            """
            Get the file id for a given path.
            """
            path = await _resolve_with_mcp_root(path, ctx)
            return await get_file_id(path, near=True, existing=True)

    @mcp.tool(
        name="get_file_attributes",
        description=GET_FILE_ATTRIBUTES_DOC,
        annotations=READS,
    )
    @reads_file_id("file_id_or_path")
    async def mcp_get_file_attributes(
        file_id_or_path: str = Field(
            description=(
                "Path of the file or directory, /<space_name>/<path_to_file>, or its file id"
            )
        ),
        attributes: AttributeNames = Field(default=None, description=ATTRIBUTE_NAMES_DOC),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        return await get_file_attributes(
            file_id_or_path, attributes=_with_name(attributes), copied_id=True
        )

    @mcp.tool(
        name="list_children",
        description=LIST_CHILDREN_DOC,
        annotations=READS,
    )
    @reads_file_id("parent_id_or_path")
    async def mcp_list_children(
        parent_id_or_path: str = Field(
            description=("Path of the directory, /<space_name>/<path_to_directory>, or its file id")
        ),
        *,
        attributes: AttributeNames = Field(default=None, description=ATTRIBUTE_NAMES_DOC),
        limit: int = Field(
            default=LISTING_MOST,  # M-210: at 10, models stopped at the first page
            ge=1,
            le=LISTING_MOST,
            description="Maximum number of entries returned (1 to 100)",
        ),
        offset: int = Field(
            default=0,
            ge=0,
            le=500,
            description=(
                "Number of entries to skip from the start of the directory (0 to 500). Not "
                "used with `token` or `only`."
            ),
        ),
        token: PageToken = Field(
            default=None,
            description=(
                "The `nextPageToken` of the previous page, to get the next page. Not used with "
                "`only`."
            ),
        ),
        only: Optional[Only] = Field(default=None, description=ONLY_DOC),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        parent_id_or_path = await _resolve_with_mcp_root(
            parent_id_or_path, ctx, form=DIRECTORY_FORM
        )
        # M-199: a miscopied page token is the one this session was given last
        memory = session_memory(ctx)
        where = parent_id_or_path.strip("/")
        listing = Listing("list_children", "token", where, only)
        token, token_read_as = listing.token(memory, token)
        listed = await list_children(
            parent_id_or_path,
            attributes=attributes,
            limit=limit,
            offset=offset,
            token=token,
            only=only,
        )
        listing.answered(memory, listed)
        return with_token_read_as(listed, token_read_as)

    @mcp.tool(name="list_files_recursively", annotations=READS)
    @reads_file_id("parent_id_or_path")
    async def mcp_list_files_recursively(
        parent_id_or_path: str = Field(
            description="File id or path to the parent file in format /<space_name>/<path_to_file>"
        ),
        *,
        attributes: RecursiveAttributeNames = Field(
            default=None,
            description="""
            (Optional) List of attribute names to request from Oneprovider. 
            Use the same allowed values as in get_file_attributes.
            """,
        ),
        limit: int = Field(
            default=LISTING_MOST,  # M-210, as list_children's
            ge=1,
            le=LISTING_MOST,
            description="Maximum number of files to return",
        ),
        token: PageToken = Field(
            default=None,
            description="Token to continue listing from the next page of results",
        ),
        start_after: Optional[str] = Field(
            default=None,
            description=(
                "Start listing from first file path lexicographically greater than this value"
            ),
        ),
        prefix: Optional[str] = Field(
            default=None,
            description=(
                "Filter by relative path prefix under parent_id_or_path. "
                "Onedata's recursive listing returns RELATIVE paths "
                "(e.g. 'alpha.txt' under '/space/d2/datasets/'), so the "
                "prefix MUST be relative too — pass 'alpha' to match "
                "'alpha.txt'."
            ),
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """
        Recursively list non-directory files under a given file id or path.

        ## Path-format normalization

        Onedata's recursive listing returns paths *relative to the
        listed parent* (e.g. 'msg00.txt' when listing `/space/a2/inbox/`).
        This wrapper rewrites each entry's `path` to be absolute
        (e.g. '/space/a2/inbox/msg00.txt') for consistency with every
        other tool in the surface and with how briefs phrase paths.

        Only applied when `parent_id_or_path` was passed as a path
        (starts with '/'). When called with a fileId, the relative
        paths are passed through unchanged — the caller chose the id
        form and presumably knows what to compose with.
        """
        if prefix is not None:
            _checked_prefix(prefix)  # a '.' or '..' part: refused before anything else (M-12)
        original_arg = parent_id_or_path
        parent_id_or_path = await _resolve_with_mcp_root(parent_id_or_path, ctx)
        # M-199: a miscopied page token is the one this session was given last
        memory = session_memory(ctx)
        where = parent_id_or_path.strip("/")
        listing = Listing("list_files_recursively", "token", where, prefix, start_after)
        token, token_read_as = listing.token(memory, token)
        result, read_as = await _listed_by_prefix(
            parent_id_or_path,
            prefix,
            attributes=_with_path(attributes),
            limit=limit,
            token=token,
            start_after=start_after,
        )
        if await told_as_a_file(result, parent_id_or_path):
            return result if read_as is None else {**result, "read_as": read_as}
        listing.answered(memory, result)
        # Enrich each returned file with absolute path when the caller
        # gave us a path to begin with. We use the caller's original
        # absolute path (after MCP root resolution) as the prefix.
        if isinstance(original_arg, str) and original_arg.startswith("/"):
            prefix_path = original_arg.rstrip("/")
            files = result.get("files")
            if isinstance(files, list):
                for entry in files:
                    if isinstance(entry, dict):
                        rel = entry.get("path")
                        if isinstance(rel, str) and not rel.startswith("/"):
                            entry["path"] = f"{prefix_path}/{rel.lstrip('/')}"
        result = _with_files_only_note(result)
        whole = token is None and start_after is None and isinstance(result, dict)
        if prefix and whole and read_as is None and _names_nothing(result):
            result["note"] = _nothing_begins_with(_prefix_of(*_checked_prefix(prefix)))
        if read_as is not None and isinstance(result, dict):
            result["read_as"] = read_as  # said only when the prefix was read the other way
        return with_token_read_as(result, token_read_as)

    @mcp.tool(name="download_file", annotations=READS)
    @reads_file_id("file_id_or_path")
    async def mcp_download_file(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        first_characters: FirstCharacters = LEFT_OUT,
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """
        Download the content of a given file id or path.

        Returns ``{content, size_bytes, ends_with_newline, content_type}``. ``size_bytes`` is the
        authoritative byte length of the file — prefer it over
        ``len(content)`` because the latter measures characters (after UTF-8
        decoding) not bytes, and for multi-byte text the two differ.

        ``content`` is the file content decoded as UTF-8 (with replacement
        on invalid sequences). ``content_type`` is the upstream
        ``Content-Type`` if known by the server, otherwise ``None``.
        """
        first = number_of_characters(first_characters, file_id_or_path)
        given = file_id_or_path
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        # M-239: the answer names its file first, so that several answers of one round can be told
        # apart: by the path the call gave; for an id, by the path the read gives, else the id
        about: dict[str, str] = {}

        def named() -> str:
            # a path as given: the read's may be another name of the same file, a hard link
            if file_id_or_path.startswith("/"):
                return file_id_or_path
            return about.get("path", given)

        if first is not None:  # M-159: the server cuts the text and says what it gives
            raw, size = await read_start_of_file(
                file_id_or_path, bytes_needed(first), copied_id=True, about=about
            )
            answer, all_given = start_of_text(raw, size, first)
            if all_given:  # a cut is no reading of the file: a copy is compared with whole ones
                remember_read(session_memory(ctx), file_id_or_path, raw)
            return {"file": named(), **answer}
        # M-10, M-86: the size and the final newline, counted from the bytes
        raw, content_type = await download_file_with_meta(
            file_id_or_path, copied_id=True, about=about
        )
        content = raw.decode("utf-8", errors="replace")
        remember_read(session_memory(ctx), file_id_or_path, raw)
        # The facts first: a small model then copies the last newline more often (M-86, design/42)
        answer = {
            "file": named(),
            **_content_facts(raw),
            "content": content,
            "content_type": content_type,
        }
        if there := await names_there.named_and_there(file_id_or_path, raw):
            answer["files_named"] = there
        return answer

    if experimental:

        @mcp.tool(name="grep_file_content", annotations=READS)
        async def mcp_grep_file_content(
            file_id_or_path: str = Field(
                description="File id or path to the file in format /<space_name>/<path_to_file>"
            ),
            pattern: str = Field(
                description="Pattern to search for in the file content",
            ),
            ctx: Optional[Context] = None,
        ) -> str:
            """
            Search for a pattern in the content of a given file id or path.
            """
            file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
            return await grep_file_content(file_id_or_path, pattern, copied_id=True)

    # How much is kept of what is deleted is read once, as the tools are registered (design/69).
    settings = trash.protection()
    if settings.level == trash.OFF:
        if os.environ.get(trash.KEEP_ENV, "").strip():
            logger.warning(
                "%s is set, but %s is off: there is no trash, so it does nothing.",
                trash.KEEP_ENV,
                trash.LEVEL_ENV,
            )

        @mcp.tool(name="copy_file", annotations=ADDS_ONCE)
        async def mcp_copy_file(
            src_path: str = Field(description="File to copy, /<space_name>/<path_to_file>"),
            dst_path: str = Field(
                description="Full path of the copy, its name included, in the same space"
            ),
            ctx: Optional[Context] = None,
        ) -> dict[str, Any]:
            """Copy a file, text or binary, to a new path in the same space, with its permissions
            and custom metadata (JSON, RDF, xattrs). The source stays as it is.

            Onedata makes the copy itself, so the content need not be read or written. Missing
            parent directories are created. QoS rules set on the source are not copied. Nothing is
            overwritten: an existing `dst_path` is refused, as are a directory and a file over the
            size limit.

            Returns `fileId`, `path` and `size_bytes` of the copy, and `copied`: what it has from
            the source. `not_copied` is there only when something is missing."""
            src_path = await _resolve_with_mcp_root(src_path, ctx)
            dst_path = await _resolve_with_mcp_root(dst_path, ctx)
            offered = await is_offered(mcp, "schedule_file_replication")
            if _same_path(src_path, dst_path):
                raise ValueError(f"{SAME_PATH} {FURTHER_COPY}" if offered else SAME_PATH)
            memory = session_memory(ctx)
            async with _a_copy_at_a_site_said(src_path, dst_path, offered):
                with aims_at(memory, dst_path) as remember:
                    copied = await copy_file(src_path, dst_path, memory=memory, published=True)
                    remember(copied["fileId"])
            return copied

    else:

        @mcp.tool(name="copy_file", description=COPY_DOC, annotations=REPLACES_OR_REMOVES)
        async def mcp_copy_file(
            src_path: str = Field(description="File to copy, /<space_name>/<path_to_file>"),
            dst_path: str = Field(
                description="Full path of the copy, its name included, in the same space"
            ),
            said_of_existing: str = SAID_OF_EXISTING,
            ctx: Optional[Context] = None,
        ) -> dict[str, Any]:
            src_path = await _resolve_with_mcp_root(src_path, ctx)
            dst_path = await _resolve_with_mcp_root(dst_path, ctx)
            offered = await is_offered(mcp, "schedule_file_replication")
            if _same_path(src_path, dst_path):
                # before the file could be moved aside to make way for itself
                raise ValueError(f"{SAME_PATH} {FURTHER_COPY}" if offered else SAME_PATH)
            memory = session_memory(ctx)
            replacing = trash.Replacing(dst_path, said_of_existing, memory, settings)
            async with _a_copy_at_a_site_said(src_path, dst_path, offered):
                try:
                    with aims_at(memory, dst_path) as remember:
                        copied = await copy_file(
                            src_path, dst_path, memory=memory, make_way=replacing
                        )
                        remember(copied["fileId"])
                except Exception as error:
                    if replacing.made is None:
                        raise
                    raise await replacing.put_back(error) from error
            return {**copied, "replaced": replacing.made.note} if replacing.made else copied

    @mcp.tool(name="create_file", annotations=ADDS_ONCE)
    async def mcp_create_file(
        path: str = Field(description="Path to the file in format /<space_name>/<path_to_file>"),
        content: str = Field(
            description="Content of the file as a string",
        ),
        create_parents: bool = Field(
            default=True,
            description=(
                "Create missing intermediate directories along the path. "
                "Defaults to True — set to False only if you explicitly want "
                "the call to fail when a parent directory is missing."
            ),
        ),
        ends_with_newline: EndsWithNewline = LEFT_OUT,
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """
        Create a new REGULAR FILE with the given content.

        Returns ``{fileId, size_bytes, ends_with_newline}``: the new file's id, and the size in
        bytes of the content written and whether it ends with a newline.

        ## Defaults
        ``create_parents`` defaults to True — missing intermediate
        directories along the path are auto-created. Set to False only
        if you explicitly want a fail-if-parent-missing semantic.

        ## Do NOT use this to create a directory
        Calling ``create_file(path="archive", content="")`` creates a
        regular EMPTY FILE at ``archive`` — every subsequent
        ``archive/<child>`` op then fails with ``enotdir``.
        """
        path = await _resolve_with_mcp_root(path, ctx)
        if _looks_like_directory_intent(path, content):
            instead = DIRECTORY_INSTEAD if await is_offered(mcp, "create_directory") else ""
            raise ValueError(f"{DIRECTORY_INTENT.format(shown=repr(path))}{instead}")
        added = _lacking_newline(content) if ends_with_newline else ""
        written = content + added
        # the bytes the API sent (UTF-8), counted as download_file counts what it reads (M-86)
        data = written.encode("utf-8")
        memory, held = session_memory(ctx), None
        try:
            with aims_at(memory, path):
                file_id = await create_file(path, written, create_parents=create_parents, look=True)
            remember_made(memory, path, file_id)
        except FileExistsError as refused:
            # With the gate CompleteOwnFile (design/49), a file this session has just made, holding
            # a beginning of this content: the rest is added (M-130). Else it is refused as ever.
            own = await complete_own_file(path, data, memory)
            if own is None:
                message = await file_exists_message(memory, path, data)
                raise FileExistsError(message) from refused
            file_id, held = own
        remember_written(memory, file_id, data)
        # First of all, that a copy lost its last newline (M-86): most models mend it then
        first, last = {}, {}
        if note := lost_newline_note(memory, data, again=held == len(data)):
            first["differs"] = note
        elif held == len(data) and data and not data.endswith(b"\n"):
            offered = await is_offered(mcp, "download_file")
            first["unchanged"] = unchanged_note(data, download_offered=offered)
        # where only the newline was missing that the server adds, the note below says it
        if held is not None and held < len(data) - len(added):
            last["completed"] = completed_note(held, data)
        if added:
            last["note"] = NEWLINE_ADDED
        elif ends_with_newline and not content:
            last["note"] = EMPTY_CONTENT
        if content.endswith("\\n"):
            last["note"] = " ".join(filter(None, [last.get("note"), ENDS_IN_BACKSLASH_N]))
        # what a copy lost stays first (M-86)
        return {**first, "file": path, "fileId": file_id, **_content_facts(data), **last}

    @mcp.tool(name="create_directory", annotations=ADDS_ONCE)
    async def mcp_create_directory(
        path: str = Field(
            description="Path of the new directory, /<space_name>/<path_to_directory>"
        ),
        create_parents: bool = Field(
            default=True,
            description="Create missing parent directories along the path. Defaults to true.",
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """Create a directory at the given path. Returns `{fileId, path}` of the new directory.

        By default, missing parent directories along the path are created too. Fails if
        something already exists at the path; when the provider can tell, the error says
        whether it is a directory or a regular file."""
        # A write tool fails safe: a relative value that may be, or contain, a file id is
        # refused, never created (the polish round's review). The directory form in both
        # "Paths must start with '/'" hints (it said "path_to_file" without roots).
        if not path.startswith("/") and _may_be_a_file_id(path):
            raise ValueError(MAY_BE_AN_ID.format(shown=_shown(path)))
        path = await _resolve_with_mcp_root(
            path, ctx, form=DIRECTORY_FORM, no_roots_form=DIRECTORY_FORM
        )
        return await api_create_directory(path, create_parents=create_parents, look=True)

    async def _delete(file_id_or_path: str, ctx: Context | None, forever: bool) -> dict[str, Any]:
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        return await trash.delete(
            file_id_or_path,
            settings=settings,
            forever=forever,
            copied_id=True,
            memory=session_memory(ctx),
        )

    which = DELETE_DOC_OFF if settings.level == trash.OFF else DELETE_DOC
    if settings.level == trash.TRASH_LEVEL:

        @mcp.tool(name="delete_file", description=which, annotations=REPLACES_OR_REMOVES)
        @writes_file_id("file_id_or_path")
        async def mcp_delete_file(
            file_id_or_path: str = Field(
                description="File id or path to the file in format /<space_name>/<path_to_file>"
            ),
            forever: Forever = LEFT_OUT,
            ctx: Optional[Context] = None,
        ) -> dict[str, Any]:
            # "is True": the default is a Field object, which is truthy where nothing validates it
            return await _delete(file_id_or_path, ctx, forever is True)

    else:

        @mcp.tool(name="delete_file", description=which, annotations=REPLACES_OR_REMOVES)
        @writes_file_id("file_id_or_path")
        async def mcp_delete_file(
            file_id_or_path: str = Field(
                description="File id or path to the file in format /<space_name>/<path_to_file>"
            ),
            ctx: Optional[Context] = None,
        ) -> dict[str, Any]:
            return await _delete(file_id_or_path, ctx, False)

    @mcp.tool(name="get_file_metadata", annotations=READS)
    @reads_file_id("file_id_or_path")
    async def mcp_get_file_metadata(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        metadata_types: list[str] = Field(
            description=(
                "List of metadata types to get, any of 'json', 'rdf' and 'xattrs'; all three if "
                "you leave it out"
            ),
            default=list(METADATA_TYPES),
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """
        Get metadata for a given file id or path by metadata types.

        For many metadata values from a single request, use
        get_file_attributes with metadata-related attributes.
        """
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        found = await get_file_metadata(file_id_or_path, metadata_types, copied_id=True)
        return about_file(file_id_or_path, found)

    @mcp.tool(name="set_file_metadata", annotations=REPLACES_OR_REMOVES)
    @writes_file_id("file_id_or_path")
    async def mcp_set_file_metadata(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        metadata_type: str = Field(
            description=(
                "Metadata type — accepts 'json' (custom JSON metadata, the "
                "common case), 'rdf' (RDF/XML), or 'xattrs' (POSIX xattrs). "
                "Common alias 'custom' is mapped to 'json'. Anything else is "
                "rejected at tool-call time with a clear list of valid values."
            ),
        ),
        metadata: MetadataText = Field(
            description="Metadata content to set",
        ),
        replace: Replace = LEFT_OUT,
        ctx: Optional[Context] = None,
    ) -> None:
        """Set metadata for a given file id or path by metadata type. JSON is
        merged into what the file has: keys that you do not give stay as they
        are, and a key given as null is removed. Xattrs that you do not give
        stay as they are. RDF is replaced as a whole.
        """
        # M-4: Onedata's REST answers another type with an opaque 404, which looks like a missing
        # file
        valid = ("json", "rdf", "xattrs")
        normalized = "json" if metadata_type == "custom" else metadata_type
        if normalized not in valid:
            raise ValueError(
                f"metadata_type must be one of {valid} (or alias 'custom' "
                f"→ 'json'). Got: {metadata_type!r}"
            )
        if not metadata.strip():  # M-179: Onedata takes it, and the file is left with none
            shown = json.dumps(file_id_or_path, ensure_ascii=False)
            offered = await is_offered(mcp, "get_file_metadata")
            read = READ_METADATA.format(shown=shown) if offered else ""
            raise ValueError(f"{EMPTY_METADATA}{read}")
        nothing = metadata.strip().lower() in json_text.NULLS
        if normalized == "rdf" and nothing:  # RDF is replaced as a whole (M-212)
            raise ValueError("Nothing was changed: RDF metadata is RDF/XML, and this is nothing.")
        if normalized == "rdf" and (why := rdf_text.problem(metadata)):
            at = await _resolve_with_mcp_root(file_id_or_path, ctx)
            has, known = None, False
            with contextlib.suppress(OnedataError):  # then it is not said what the file has
                has = (await get_file_metadata(at, ["rdf"], copied_id=True)).get("rdf")
                known = has is None or isinstance(has, str)
            shown = has if isinstance(has, str) else None
            raise ValueError(rdf_text.refusal(metadata, why, shown, known=known))
        if normalized == "xattrs" and replace:
            raise ValueError(XATTRS_STAY)
        read_as = None
        if normalized == "json":  # M-209: refused before any request, or read as what it can mean
            metadata, read_as = json_text.read(metadata)
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        if normalized == "json":
            written, kind = await set_json_metadata(
                file_id_or_path,
                metadata,
                replace=bool(replace),
                copied_id=True,
                look=True,
                memory=session_memory(ctx),
            )
            if read_as and isinstance(written, dict):
                written = {**written, "read_as": read_as}
        else:
            written, kind = await set_file_metadata_and_kind(
                file_id_or_path, normalized, metadata, copied_id=True, look=True
            )
        # M-92: on a directory, say whose metadata was set
        if isinstance(written, dict) and kind == "DIR":
            note = f"{DIRECTORY_METADATA_NOTE} {written.get('note', '')}".rstrip()
            if gate_on(NAME_DIRECTORY_FILES):
                what, how = await _about_a_directory(file_id_or_path)
                note = " ".join(part for part in (what, written.get("note", ""), how) if part)
            written = {**written, "note": note}
        return about_file(file_id_or_path, written)

    @mcp.tool(name="get_file_distribution", annotations=READS)
    @reads_file_id("file_id_or_path")
    async def mcp_get_file_distribution(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """Return per-provider, per-storage-backend block distribution.

        It shows where the data is now, not whether a placement rule keeps it
        there: the file's QoS summary shows that.

        For each provider supporting the file's space, reports which blocks
        are physically held (the steady state is partial replication).
        Symbolic links are not supported (server returns 400). For
        directories, returns aggregate distribution.

        ## Provider-name enrichment

        The Oneprovider REST returns the distribution keyed by
        providerId hex strings only. This wrapper adds a
        `providerName` field on each provider entry, so callers don't
        have to chain a secondary lookup.
        """
        import asyncio as _asyncio

        from onedata_mcp.api.spaces import get_space_providers, list_user_spaces

        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        result = await get_file_distribution(file_id_or_path, copied_id=True)

        # Build providerId → providerName lookup. The user's spaces
        # are bounded (typically a handful), and `get_space_providers`
        # for each is cheap. Run in parallel; ignore individual
        # failures since enrichment is best-effort.
        try:
            # one space whose details cannot be read no longer drops every name (M-101)
            spaces = await list_user_spaces(tolerant=True)
        except Exception:  # noqa: BLE001
            spaces = []

        async def _fetch(sid: str) -> dict | None:
            try:
                return await get_space_providers(sid)
            except Exception:  # noqa: BLE001
                return None

        space_ids = [s.get("spaceId") for s in spaces if isinstance(s.get("spaceId"), str)]
        details = await _asyncio.gather(*(_fetch(sid) for sid in space_ids))

        pid_to_name: dict[str, str] = {}
        for detail in details:
            if not isinstance(detail, dict):
                continue
            for entry in detail.get("providers") or []:
                if isinstance(entry, dict):
                    pid = entry.get("providerId")
                    name = entry.get("providerName")
                    if isinstance(pid, str) and isinstance(name, str):
                        pid_to_name.setdefault(pid, name)

        per_provider = result.get("distributionPerProvider")
        if isinstance(per_provider, dict):
            for pid, info in per_provider.items():
                if isinstance(info, dict) and pid in pid_to_name:
                    info["providerName"] = pid_to_name[pid]
        _add_holds_whole_file(result)
        # First in the answer, by name: what each provider holds, in words (M-139), and which
        # hold the whole file (M-98)
        whole = _whole_file_by_provider(result)
        if whole is not None and isinstance(result, dict):
            return {"held_now": _held_now(result, whole), "holds_whole_file": whole, **result}
        return result

    @mcp.tool(name="move_file", annotations=MOVES)
    async def mcp_move_file(
        src_path: str = Field(
            description="Source logical path /<space_name>/<path_to_file> (intra-space only)"
        ),
        dst_path: str = Field(
            description=(
                "Destination logical path /<space_name>/<path_to_file> "
                "(must be in same space as src)"
            )
        ),
        ctx: Optional[Context] = None,
    ) -> str:
        """Atomically move/rename a file or directory within a single space.

        Implementation uses CDMI (PUT /cdmi/{dst_space}/{dst_path} with
        body {"move": "<src_space>/<src_path>"}) — same protocol the
        Onedata Python client wraps. **Intra-space only:** a move to
        another space is refused.

        Returns the fileId of the moved entity at the destination.
        """
        src_path = await _resolve_with_mcp_root(src_path, ctx)
        dst_path = await _resolve_with_mcp_root(dst_path, ctx)
        memory = session_memory(ctx)
        with aims_at(memory, dst_path) as remember:
            moved = await move_file(src_path, dst_path, look=True, memory=memory)
            remember(moved)
        return moved
