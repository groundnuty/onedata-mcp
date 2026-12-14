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
    _looks_like_directory_intent,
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
    move_file,
    set_file_metadata,
    set_file_xattrs,
)
from onedata_mcp.api.files import (
    create_directory as api_create_directory,
)
from onedata_mcp.api.readiness import parse_distribution

ONEDATA_FILE_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{20,}$")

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


def _attribute_list(value: Any) -> Any:
    """Read a list sent as its JSON text (`'["size", "mtime"]'`, seen from Qwen3-Coder) as that
    list. Any other string is refused, with what to send instead: one longer than
    MAX_ATTRIBUTES_TEXT before it is decoded, and one nested too deeply to decode. Everything
    else goes on to pydantic's own list check, so the published schema stays a list of
    strings."""
    if not isinstance(value, str):
        return value
    parsed = None
    if len(value) <= MAX_ATTRIBUTES_TEXT:
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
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


def _is_probable_file_id(value: str) -> bool:
    return bool(ONEDATA_FILE_ID_PATTERN.fullmatch(value))


# How a file id starts, in hex (ctool `file_id:build_objectid/2`): the header's first five bytes,
# which the encoder writes as zeros, and, after the header, the start of the payload (`guid#`,
# `shareGuid#`, or the older id's Erlang term).
_ID_HEADER_ZEROS = "0" * 10
_ID_PAYLOAD_STARTS = tuple(
    start.hex() for start in (b"guid#", b"shareGuid#", b"\x83h\x03d\x00\x04guid")
)
_ID_HEAD_CHARS = 48  # the header and the payload's start, with room for a few digits lost or added


def _starts_as_file_id(value: str) -> bool:
    """Whether `value`, which has no `/`, starts as a file id does, by its own start rather than
    its length: so a copied id is sent on as an id, to be checked as one, and anything else
    is a name to resolve under an MCP root.

    Its first characters, punctuation and spaces left out, must be the header's ten zeros and
    sixteen hex digits in all, or hold the hex of a payload's start (`guid#`, ...): a copy with
    a digit lost from the header, quotes around it, a space or a full stop in it, or without its
    header is still an id. A name (`quarterlyreportsarchive`, `log_20200101.dat`, a hash) is
    not, whatever its length."""
    if "/" in value:
        return False
    head = re.sub(r"[^0-9A-Za-z]", "", value[:_ID_HEAD_CHARS]).lower()
    if head.startswith(_ID_HEADER_ZEROS) and re.fullmatch(r"[0-9a-f]{16}", head[:16]):
        return True
    return any(start in head for start in _ID_PAYLOAD_STARTS)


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


async def _resolve_with_mcp_root(
    path_or_id: str, ctx: Optional[Context], *, is_id: Callable[[str], bool] = _is_probable_file_id
) -> str:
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
        # The client offers no MCP roots, so a relative path cannot be resolved.
        # Say how to fix the call instead of surfacing the client's
        # "List roots not supported" (seen in agent traces, where it ended
        # the agent's use of the tools).
        raise ValueError(
            f"Paths must start with '/': use /<space_name>/<path_to_file> (got {path_or_id!r})."
        ) from None
    if not roots:
        return path_or_id

    root_path = _root_uri_to_path(str(roots[0].uri))
    if not root_path:
        return path_or_id

    return f"{root_path.rstrip('/')}/{path_or_id.lstrip('/')}"


async def _resolve_or_hint(
    path_or_id: str, ctx: Optional[Context], form: str, *, copied_ids: bool = False
) -> str:
    """`_resolve_with_mcp_root` for get_file_attributes, list_children and create_directory
    (design/13-15), with the same hint when there is no MCP session to ask for roots. An
    in-process call, as the validation panel's API legs make, has none: `ctx.list_roots()` then
    raises a RuntimeError ("session is not available"), which said nothing about the path.

    `copied_ids` (get_file_attributes, list_children, whose ids are checked as copies): a value
    is an id when it starts as one (`_starts_as_file_id`), not when it is 20 or more letters
    and digits, so a long plain name is resolved under the root, and a copied id with
    punctuation in it is checked as an id, not looked up as a path. create_directory, which
    takes no id, and the stable tools keep `_resolve_with_mcp_root` as it is."""
    is_id = _starts_as_file_id if copied_ids else _is_probable_file_id
    try:
        return await _resolve_with_mcp_root(path_or_id, ctx, is_id=is_id)
    except RuntimeError:
        raise ValueError(f"Paths must start with '/': use {form} (got {path_or_id!r}).") from None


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
        file_id_or_path = await _resolve_or_hint(
            file_id_or_path, ctx, "/<space_name>/<path_to_file>", copied_ids=True
        )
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
        parent_id_or_path = await _resolve_or_hint(
            parent_id_or_path, ctx, "/<space_name>/<path_to_directory>", copied_ids=True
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
        attributes: Optional[list[str]] = Field(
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
                "'alpha.txt'. Absolute paths are NOT supported and "
                "silently return zero matches. "
                "See research/empirical-mcp-server-findings.md M-12."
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
        original_arg = parent_id_or_path
        parent_id_or_path = await _resolve_with_mcp_root(parent_id_or_path, ctx)
        result = await list_files_recursively(
            parent_id_or_path,
            attributes=attributes,
            limit=limit,
            token=token,
            start_after=start_after,
            prefix=prefix,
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

        Returns ``{content, size_bytes, content_type}``. ``size_bytes`` is the
        authoritative byte length of the file — prefer it over
        ``len(content)`` because the latter measures characters (after UTF-8
        decoding) not bytes, and for multi-byte text the two differ.

        ``content`` is the file content decoded as UTF-8 (with replacement
        on invalid sequences). ``content_type`` is the upstream
        ``Content-Type`` if known by the server, otherwise ``None``.

        See research/empirical-mcp-server-findings.md M-10.
        """
        file_id_or_path = await _resolve_with_mcp_root(file_id_or_path, ctx)
        raw, content_type = await download_file_with_meta(file_id_or_path)
        size_bytes = len(raw)
        content = raw.decode("utf-8", errors="replace")
        return {
            "content": content,
            "size_bytes": size_bytes,
            "content_type": content_type,
        }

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
            return await grep_file_content(file_id_or_path, pattern)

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
    ) -> str:
        """
        Create a new REGULAR FILE with the given content.

        Returns the file id of the created file.

        ## Defaults
        ``create_parents`` defaults to True — missing intermediate
        directories along the path are auto-created. Set to False only
        if you explicitly want a fail-if-parent-missing semantic.

        ## Do NOT use this to create a directory
        Calling ``create_file(path="archive", content="")`` creates a
        regular EMPTY FILE at ``archive`` — every subsequent
        ``archive/<child>`` op then fails with ``enotdir``. Use
        ``create_directory`` instead.

        See research/empirical-mcp-server-findings.md M-11.
        """
        path = await _resolve_with_mcp_root(path, ctx)
        if _looks_like_directory_intent(path, content):
            raise ValueError(
                f"create_file(path={path!r}, content='') with no file "
                f"extension on the basename looks like a mkdir intent. "
                f"Use create_directory({path!r}) instead — calling "
                f"create_file with empty content creates a regular file, "
                f"not a directory, and every subsequent op under that "
                f"path will fail with enotdir."
            )
        return await create_file(path, content, create_parents=create_parents)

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
        path = await _resolve_or_hint(path, ctx, "/<space_name>/<path_to_directory>")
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
        return await delete_file(file_id_or_path)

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
        return await get_file_metadata(file_id_or_path, metadata_types)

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
        return await set_file_metadata(file_id_or_path, normalized, metadata)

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
        result = await get_file_distribution(file_id_or_path)

        # Build providerId → providerName lookup. The user's spaces
        # are bounded (typically a handful), and `get_space_providers`
        # for each is cheap. Run in parallel; ignore individual
        # failures since enrichment is best-effort.
        try:
            spaces = await list_user_spaces()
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
