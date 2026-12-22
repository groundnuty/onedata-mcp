import json
import re
from collections.abc import Callable
from typing import Annotated, Any, Optional
from urllib.parse import urlparse

from fastmcp import Context, FastMCP
from mcp.shared.exceptions import McpError
from mcp.types import ToolAnnotations
from pydantic import BeforeValidator, Field

from onedata_mcp.api.files import (
    _ID_HEADER_ZEROS,
    _ID_PAYLOAD_STARTS,
    _looks_like_directory_intent,
    _shown,
    _starts_as_file_id,
    create_file,
    delete_file,
    download_file_with_meta,
    get_file_attributes,
    get_file_distribution,
    get_file_id,
    get_file_metadata,
    grep_file_content,
    list_children,
    list_files_recursively,
    listing_parent_id,
    move_file,
    set_file_metadata_and_kind,
    set_file_xattrs,
)
from onedata_mcp.api.files import (
    create_directory as api_create_directory,
)
from onedata_mcp.api.readiness import parse_distribution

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
    """Each provider's `holds_whole_file`, lifted to the top of a regular file's distribution
    (M-98): `{<provider>: true | false | null}`, so that whether a provider holds the whole file
    is read without reading the nested entries. Bielik read an entry with `holds_whole_file`
    false as a copy (SR1o, 8 of 8) and left out one of two entries with it true among six
    answers (V1 and RCo, 13 of 16).

    A provider is named by its `providerName` when it has one that no other provider of the
    answer has, else by its id. The value is the entry's own `holds_whole_file` (null when that
    is not known: a size not reported, blocks not read in full), and null for a failed entry,
    which says nothing: never false. None (no field) for a directory, which has no blocks, and
    for an answer without provider entries."""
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


# M-115 (design/29): one name given as a bare string (`"posixPermissions"`), or names joined by
# commas (`"name,type"`): Gemma E4B's 64 refused calls, the store's only ones of the kind. Each
# part is a name's shape (no space, quote, bracket or brace inside); a string of another form
# keeps the refusal. The names are then checked against 25.0's as any list's are.
_NAME_LIST = re.compile(r"[^\s,\"'\[\]{}]+(?:\s*,\s*[^\s,\"'\[\]{}]+)*")


def _attribute_list(value: Any) -> Any:
    """Read a list sent as its JSON text (`'["size", "mtime"]'`, seen from Qwen3-Coder) as that
    list, and a bare name or names joined by commas (`"size"`, `"name,type"`, M-115) as a list
    of those names, read silently as C-57's JSON text and M-61's one-item extent are. Any other
    string is refused, with what to send instead: one longer than MAX_ATTRIBUTES_TEXT before it
    is decoded, and one nested too deeply to decode. Everything else goes on to pydantic's own
    list check, so the published schema stays a list of strings."""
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


# In list_files_recursively's answer (M-48): DeepSeek read a recursive listing that held only
# files as the whole directory and answered "no subdirectories". The description says it lists
# non-directory files; the answer now says so where the model reads it. It names no tool.
# M-70: Gemma, with that note in the page, still answered "no subdirectories" from one page of
# files; the note now says plainly that the listing cannot answer that question. A file under a
# subdirectory shows that subdirectory in its path, so what the listing cannot show is that
# there are none: an empty subdirectory leaves no trace, and no directory is an entry.
# After `smoke-last-1` (M-70's candidate) it also says where that answer is, naming no tool: a
# directory's subdirectories are among its own entries.
FILES_ONLY_NOTE = (
    "Files only: subdirectories are walked for the files in them, but are not listed "
    "themselves, so no directory appears in this listing. This listing cannot show that a "
    "directory has no subdirectories, because a directory, empty or not, never appears in it. "
    "A directory's subdirectories are among its own entries, which a listing of that "
    "directory's entries shows."
)
# On a page that carries a page token (M-70: Gemma answered from one page of ten files that had
# one): it is not known to be the whole listing. Onedata 25.0 ends the recursive listing with a
# null `nextPageToken` (measured live, `readiness._list_dataset`); whether a full last page may
# still carry one is not known here, so the note says "may" and gives the rules the listing ends
# by: a page marked isLast true (25.0 gives it a token too, which the listings leave out, M-53),
# or one with no token or a null one (the external review of design/22).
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
# in the case Bielik showed (`_repeats_the_directory`: the prefix is exactly the directory's own
# last parts, two or more, closed by a '/', with no leading '/' and nothing after them, and no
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
    listing `/s/x/d2/datasets` (M-12), or more of the path up to all of it. Nothing else is read
    another way: a leading '/' makes an absolute path, which names a place, not this one's tail;
    a part after the repeated ones may be a filter inside a subdirectory named like the tail; an
    unclosed last part may be the start of names; one part alone is too often a common name (the
    narrow review of design/25)."""
    if rooted or not closed or len(parts) < 2:
        return False
    dir_parts = [part for part in directory.split("/") if part]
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


def _with_files_only_note(result: Any) -> Any:
    """list_files_recursively's answer with `note` (FILES_ONLY_NOTE), on every page, an empty
    one included: an empty listing of a directory that holds only empty subdirectories must not
    read as an empty directory either. A page that carries a page token and is not marked the
    last also says that more files may follow (`more`, as list_children's answer says it)."""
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


GET_FILE_ATTRIBUTES_DOC = (
    "Get the attributes of a file or directory, given by path or file id.\n\n"
    "Returns an object that maps each requested attribute name to its value. Without "
    f"`attributes`, it returns {DEFAULT_ATTRIBUTES_DOC}."
)
LIST_CHILDREN_DOC = (
    "List the entries of a directory (its files and subdirectories), given by path or file "
    "id.\n\n"
    "Returns one page: `children`, the requested attributes of each entry; `isLast`, true "
    "when no entries follow; and `nextPageToken`. Without `attributes`, each entry has its "
    f"{DEFAULT_ATTRIBUTES_DOC}. When `isLast` is false, call again with `token` set to "
    "`nextPageToken` to get the next page."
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


# set_file_metadata on a directory (M-92, design/25): Bielik-11B set the directory's own metadata
# once where PPAM's A2 asked to tag every file under it (15 of 15 valid trials; A1's 16 the same),
# got Onedata's 204 and answered "done". The answer now says, after reading the target's type,
# that the directory itself was tagged: a fact the server checked, naming no tool and no step.
DIRECTORY_METADATA_NOTE = (
    "This is a directory: the metadata was set on the directory itself, not on the files in it."
)


# create_file's refusal of empty content under a name with no extension (M-11), which names no
# tool since batch 5 (design/25), as its description does since batch 4: A4 and A5 offer
# create_file without create_directory (M-81's class). It said "Use create_directory(...)
# instead"; the meaning is kept: nothing was created, why, and what a regular file there does.
DIRECTORY_INTENT = (
    "Nothing was created: {shown} with empty content and no file extension looks like a "
    "directory, but this creates a regular file, not a directory, and every later operation "
    "under that path would fail with enotdir."
)


def _content_facts(raw: bytes) -> dict[str, Any]:
    """What `download_file` states of the bytes it read and `create_file` of the bytes it wrote
    (M-86, design/24): their number, and whether the last one is a newline (`\\n`, which a CRLF
    line ends with too). Counted from the bytes, never from decoded text, so a model that writes
    back what it read can compare the two; for content that is not UTF-8, which `download_file`
    gives with replacement characters, the two can differ however the model copies."""
    return {"size_bytes": len(raw), "ends_with_newline": raw.endswith(b"\n")}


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
    ``set_file_xattrs``, ``get_file_id`` and ``grep_file_content``, gated behind
    ONEDATA_MCP_EXPERIMENTAL — see onedata_mcp/experimental.py and
    design/10-tool-maturity.md.
    """

    if experimental:

        @mcp.tool(name="set_file_xattrs")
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
            return await set_file_xattrs(file_id_or_path, xattrs)

        @mcp.tool(name="get_file_id", annotations=ToolAnnotations(readOnlyHint=True))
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
            return await get_file_id(path)

    @mcp.tool(
        name="get_file_attributes",
        description=GET_FILE_ATTRIBUTES_DOC,
        annotations=ToolAnnotations(readOnlyHint=True),
    )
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
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    async def mcp_list_children(
        parent_id_or_path: str = Field(
            description=("Path of the directory, /<space_name>/<path_to_directory>, or its file id")
        ),
        *,
        attributes: AttributeNames = Field(default=None, description=ATTRIBUTE_NAMES_DOC),
        limit: int = Field(
            default=10,
            ge=1,
            le=100,
            description="Maximum number of entries in this page (1 to 100)",
        ),
        offset: int = Field(
            default=0,
            ge=0,
            le=500,
            description=(
                "Number of entries to skip from the start of the directory (0 to 500). Not "
                "used with `token`."
            ),
        ),
        token: Optional[str] = Field(
            default=None,
            description="The `nextPageToken` of the previous page, to get the next page",
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        parent_id_or_path = await _resolve_with_mcp_root(
            parent_id_or_path, ctx, form=DIRECTORY_FORM
        )
        return await list_children(
            parent_id_or_path, attributes=attributes, limit=limit, offset=offset, token=token
        )

    @mcp.tool(name="list_files_recursively", annotations=ToolAnnotations(readOnlyHint=True))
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
            default=10,
            ge=1,
            le=100,
            description="Maximum number of files to return",
        ),
        token: Optional[str] = Field(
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
        See research/empirical-mcp-server-findings.md M-6.

        Only applied when `parent_id_or_path` was passed as a path
        (starts with '/'). When called with a fileId, the relative
        paths are passed through unchanged — the caller chose the id
        form and presumably knows what to compose with.
        """
        if prefix is not None:
            _checked_prefix(prefix)  # a '.' or '..' part: refused before anything else (M-12)
        original_arg = parent_id_or_path
        parent_id_or_path = await _resolve_with_mcp_root(parent_id_or_path, ctx)
        result, read_as = await _listed_by_prefix(
            parent_id_or_path,
            prefix,
            attributes=attributes,
            limit=limit,
            token=token,
            start_after=start_after,
        )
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
        if read_as is not None and isinstance(result, dict):
            result["read_as"] = read_as  # said only when the prefix was read the other way
        return result

    @mcp.tool(name="download_file", annotations=ToolAnnotations(readOnlyHint=True))
    async def mcp_download_file(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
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

        See research/empirical-mcp-server-findings.md M-10.
        """
        # M-10's size, and since M-86 (design/24) whether the bytes end with a newline: a copy
        # made by writing the content back through the model dropped it (18 bytes for 19)
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        raw, content_type = await download_file_with_meta(file_id_or_path, copied_id=True)
        content = raw.decode("utf-8", errors="replace")
        return {"content": content, **_content_facts(raw), "content_type": content_type}

    if experimental:

        @mcp.tool(name="grep_file_content", annotations=ToolAnnotations(readOnlyHint=True))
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

    @mcp.tool(name="create_file", annotations=ToolAnnotations(destructiveHint=True))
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

        See research/empirical-mcp-server-findings.md M-11.
        """
        path = await _resolve_with_mcp_root(path, ctx)
        if _looks_like_directory_intent(path, content):
            raise ValueError(DIRECTORY_INTENT.format(shown=repr(path)))
        file_id = await create_file(path, content, create_parents=create_parents)
        # the bytes the API sent (UTF-8), counted as download_file counts what it reads (M-86)
        return {"fileId": file_id, **_content_facts(content.encode("utf-8"))}

    @mcp.tool(name="create_directory", annotations=ToolAnnotations(destructiveHint=True))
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
        return await api_create_directory(path, create_parents=create_parents)

    @mcp.tool(name="delete_file", annotations=ToolAnnotations(destructiveHint=True))
    async def mcp_delete_file(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        ctx: Optional[Context] = None,
    ) -> None:
        """
        Delete a given file or directory (recursively) by id or path.
        """
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        return await delete_file(file_id_or_path, copied_id=True)

    @mcp.tool(name="get_file_metadata", annotations=ToolAnnotations(readOnlyHint=True))
    async def mcp_get_file_metadata(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        metadata_types: list[str] = Field(
            description="List of metadata types to get",
            default=["json", "rdf", "xattrs"],
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """
        Get metadata for a given file id or path by metadata types.

        For many metadata values from a single request, use
        get_file_attributes with metadata-related attributes.
        """
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        return await get_file_metadata(file_id_or_path, metadata_types, copied_id=True)

    @mcp.tool(name="set_file_metadata", annotations=ToolAnnotations(destructiveHint=True))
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
        metadata: str = Field(
            description="Metadata content to set",
        ),
        ctx: Optional[Context] = None,
    ) -> None:
        """
        Set metadata for a given file id or path by metadata type.

        ## Validation

        `metadata_type` accepts one of {'json', 'rdf', 'xattrs'} or the
        alias 'custom' (mapped to 'json'). Any other value raises
        ValueError immediately — Onedata's REST returns an opaque 404
        for invalid types, which makes the failure look like a missing
        file. See research/empirical-mcp-server-findings.md M-4.
        """
        valid = ("json", "rdf", "xattrs")
        normalized = "json" if metadata_type == "custom" else metadata_type
        if normalized not in valid:
            raise ValueError(
                f"metadata_type must be one of {valid} (or alias 'custom' "
                f"→ 'json'). Got: {metadata_type!r}"
            )
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        written, kind = await set_file_metadata_and_kind(
            file_id_or_path, normalized, metadata, copied_id=True
        )
        # M-92: on a directory, the answer says whose metadata was set (its type read after the
        # write, by the id written to; a type that cannot be read says nothing). A regular
        # file's answer is unchanged.
        if isinstance(written, dict) and kind == "DIR":
            return {**written, "note": DIRECTORY_METADATA_NOTE}
        return written

    @mcp.tool(name="get_file_distribution", annotations=ToolAnnotations(readOnlyHint=True))
    async def mcp_get_file_distribution(
        file_id_or_path: str = Field(
            description="File id or path to the file in format /<space_name>/<path_to_file>"
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """Return per-provider, per-storage-backend block distribution.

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
        # M-98: which providers hold the whole file, first in the answer, by name
        whole = _whole_file_by_provider(result)
        if whole is not None and isinstance(result, dict):
            return {"holds_whole_file": whole, **result}
        return result

    @mcp.tool(name="move_file", annotations=ToolAnnotations(destructiveHint=True))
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
        Onedata Python client wraps. **Intra-space only.** Cross-space
        moves return a clear ValueError directing the agent to compose
        download_file + create_file + delete_file (loses atomicity).

        Returns the fileId of the moved entity at the destination.
        """
        src_path = await _resolve_with_mcp_root(src_path, ctx)
        dst_path = await _resolve_with_mcp_root(dst_path, ctx)
        return await move_file(src_path, dst_path)
