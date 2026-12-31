"""MCP tool registration for transfer operations."""

from typing import Any, Literal, Optional

from fastmcp import Context, FastMCP
from pydantic import Field

from onedata_mcp.answers import about_file
from onedata_mcp.api.files import _require_complete_id, get_file_attributes
from onedata_mcp.api.site_storage import free_storage_at_site
from onedata_mcp.api.spaces import SPACE_ID_DOC, resolve_space_argument, with_space_read_as
from onedata_mcp.api.transfers import (
    get_transfer,
    list_space_transfers,
    schedule_file_replication,
    transfers_of_file,
    with_completion_note,
    with_empty_listing_note,
)
from onedata_mcp.copied_ids import reads_file_id, writes_file_id
from onedata_mcp.inputs import PageToken
from onedata_mcp.page_tokens import Listing, with_token_read_as
from onedata_mcp.session_memory import session_memory
from onedata_mcp.tool_hints import ADDS_AGAIN, READS, REPLACES_OR_REMOVES

# list_space_transfers with neither a space nor a path to read it from (M-144)
SPACE_NEEDED = (
    "space_id is needed here: the space's name (the first part of a path /<space_name>/…), its id, "
    "or a path in it. It may be left out only when file is a path, /<space_name>/<path>."
)

# To the letter as it was probed (design/64): what it is not for keeps small models from answering
# "delete every copy" with it.
FREE_STORAGE_DOC = (
    "Free the space that a file, or all files in a directory, take up at one site. Only the copies "
    "at that site are removed: the files stay, with their copies at the other sites. It deletes no "
    "file, so it is not for files that are to be gone at every site. Nothing is removed unless "
    "another site holds all of each file.\n\nReturns how much was freed, and which sites hold the "
    "files in full."
)

# M-193: a file's own path given as space_id. Read as its space, the answer was "No transfer in
# this space is ongoing now", and the file's transfers, all ended, were reported missing.
FILE_READ_AS = (
    "space_id {given!r} names a file, so it was read as file: its transfers, in every state."
)


async def _file_named(space_id: str) -> str | None:
    """The path of the regular file that `space_id` names, when it is a path in a space and one is
    there; None for a space, a directory, or what cannot be told, which is read as its space."""
    parts = [part for part in space_id.split("/") if part]
    if len(parts) < 2:
        return None
    path = "/" + "/".join(parts)
    try:
        found = await get_file_attributes(path, attributes=["type"])
    except Exception:  # noqa: BLE001 - not there, or not read: the space's reading is left
        return None
    return path if isinstance(found, dict) and found.get("type") == "REG" else None


def register_module(mcp: FastMCP) -> None:
    """Register Onedata transfer tools with the MCP server."""

    @mcp.tool(name="list_space_transfers", annotations=READS)
    @reads_file_id("file")
    async def mcp_list_space_transfers(
        space_id: str | None = Field(
            default=None, description=f"{SPACE_ID_DOC}. Not needed when `file` is a path"
        ),
        state: Literal["waiting", "ongoing", "ended"] = Field(
            default="ongoing",
            description=(
                "Transfer state filter. Defaults to 'ongoing'. Not used with `file`, which "
                "reads every state"
            ),
        ),
        limit: int = Field(
            default=100,
            ge=1,
            le=1000,
            description="Maximum number of transfer ids to return (1..1000)",
        ),
        page_token: PageToken = Field(
            default=None,
            description="Pagination token from a previous response's nextPageToken",
        ),
        file: str | None = Field(
            default=None,
            description=(
                "A file, by path /<space_name>/<path> or by file id: list only the transfers "
                "of this file, newest first"
            ),
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """List transfer ids in a space.

        Without `file`, the response contains transfer ids only; for source /
        destination / bytes / state detail, follow up with get_transfer per id.

        With `file`, the tool reads the space's transfers itself and returns
        only that file's, in every state, newest first: `transfers` (their
        ids), `count`, and each one's `detail` (file path, type, status,
        destination provider, times). A transfer of a directory that holds the
        file is among them: such a transfer covers the file, and its type and
        status say what it did.

        Note: requires the `space_view_transfers` privilege on the calling token.
        """
        if file is not None and not file.startswith("/"):
            _require_complete_id(file)  # before the space's request (M-143)
        # A path is read as its first part, and the answer says so (M-76); the file's own path
        # gives the space when none is given, and then nothing was read another way (M-144).
        if not space_id and not (file and file.startswith("/")):
            raise ValueError(SPACE_NEEDED)
        resolved, read_as = await resolve_space_argument(space_id or file)
        read_as = read_as if space_id else None
        # not on a later page: its token is from a listing of the space
        if file is None and read_as and not page_token and (named := await _file_named(space_id)):
            file, read_as = named, FILE_READ_AS.format(given=space_id)
        if file is not None:
            # The server finds the file's transfers, so no model reads them one by one (M-77).
            found = await transfers_of_file(resolved, file, limit=limit, page_token=page_token)
            return with_space_read_as(found, read_as)
        # M-199: a miscopied page token is the one this session was given last
        memory = session_memory(ctx)
        listing = Listing("list_space_transfers", "page_token", resolved, state)
        page_token, token_read_as = listing.token(memory, page_token)
        listed = await list_space_transfers(
            resolved, state=state, limit=limit, page_token=page_token
        )
        listing.answered(memory, listed)
        # An empty default listing says that it listed ongoing transfers only (M-64).
        noted = with_empty_listing_note(listed, state=state, page_token=page_token)
        return with_token_read_as(with_space_read_as(noted, read_as), token_read_as)

    @mcp.tool(name="get_transfer", annotations=READS)
    async def mcp_get_transfer(
        transfer_id: str = Field(description="Transfer id"),
    ) -> dict[str, Any]:
        """Get detail for a single transfer by id.

        Includes type (replication / eviction / migration), the
        destination provider id (`replicatingProviderId`), file path, byte
        counts, and timing. The providers the data came from appear only
        as the keys of the per-provider byte histograms (`minHist`,
        `hrHist`, `dyHist`, `mthHist`).
        """
        # A completed replication says, in the answer, how to tell the data have arrived (#17),
        # and one still running that its copy is in progress and what shows it complete. The id
        # is a model's copy: one no transfer id can be is refused, and an unknown one may be
        # mis-copied (M-68).
        return with_completion_note(await get_transfer(transfer_id, copied_id=True))

    @mcp.tool(
        name="schedule_file_replication",
        annotations=ADDS_AGAIN,
    )
    @writes_file_id("file_id_or_path")
    async def mcp_schedule_file_replication(
        file_id_or_path: str = Field(
            description="File id or path in format /<space_name>/<path_to_file>"
        ),
        target_provider_id: str = Field(
            description=(
                "The provider (site) to copy the file TO: its name, such as the user gave it, or "
                "its provider id"
            )
        ),
        ctx: Optional[Context] = None,
    ) -> dict[str, Any]:
        """Schedule a replication transfer of a file to a target provider.

        Copies the file's data to `target_provider_id`. After scheduling, it
        reads the target provider's blocks of the file until they cover all of
        it, and returns as soon as they do, or after at most about 30 s, with
        what the target holds: `transferId`, `target_holds_whole_file`,
        `bytes_at_target`, `file_size`, `checked_after_s` and a `note`.
        `target_holds_whole_file` is true when the target's blocks cover the
        whole file, null when that could not be read, and false when they do
        not cover it yet: the copy may still be in progress, so re-check the
        target provider's blocks of the file until they cover all of it. A
        transfer's status can read completed before the copied blocks show at
        the target, so judge the copy by those blocks, not by the transfer's
        status.

        Replication only — does not evict or migrate. The copy is one-off:
        nothing keeps the data at the target afterwards.

        The target must be a provider that supports the file's space, given by
        its name or its provider id; otherwise the call fails and nothing is copied.
        """
        # The target's blocks are read by the tool itself (M-63, design/12): models stopped
        # after scheduling and relayed the instruction to re-check them to the user (M-49).
        scheduled = await schedule_file_replication(
            file_id_or_path,
            target_provider_id,
            check_providers=True,
            report=True,
            look=True,
            memory=session_memory(ctx),
        )
        return about_file(file_id_or_path, scheduled)

    @mcp.tool(
        name="free_storage_at_site",
        description=FREE_STORAGE_DOC,
        # it takes data from a site, and the same call again takes no more
        annotations=REPLACES_OR_REMOVES,
    )
    @writes_file_id("file_id_or_path")
    async def mcp_free_storage_at_site(
        file_id_or_path: str = Field(
            description="Path of the file or directory, /<space_name>/<path>, or its file id"
        ),
        site: str = Field(
            description="The site (provider) whose copy is to go: its name or its id"
        ),
        said_to_stay: str = Field(
            description=(
                "What the user says of the copies that have to stay, and at which site, copied "
                "from the request word for word. Give '' when the request says nothing of it."
            )
        ),
    ) -> dict[str, Any]:
        return await free_storage_at_site(file_id_or_path, site, said_to_stay=said_to_stay)
