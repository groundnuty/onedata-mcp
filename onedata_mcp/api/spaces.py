import asyncio
from typing import Any, Literal, TypedDict

from onedata_mcp.config import get_oneprovider_config, get_onezone_config
from onedata_mcp.utils import OnedataApiError, OnedataError, id_segment, request

DatasetState = Literal["attached", "detached"]


class SpacesListResponse(TypedDict):
    spaces: list[str]


class MarketplaceListItem(TypedDict):
    spaceId: str
    index: str


class MarketplaceListResponse(TypedDict):
    spaces: list[MarketplaceListItem]
    isLast: bool
    nextPageToken: str | None


def _looks_like_space_id(value: str) -> bool:
    """A hex spaceId of Onedata 25.0: about 38 characters with a `ch` separator near the tail
    (e.g. '9742830720c0ef94496dad1d96595736ch776e')."""
    return (
        len(value) >= 30
        and "ch" in value
        and all(c in "0123456789abcdef" for c in value.replace("ch", ""))
    )


async def _provider_space_list(value: str) -> list[dict[str, Any]]:
    """The user's spaces as the local Oneprovider lists them (`GET /spaces`), each with its
    `name` and `spaceId`, for finding the space `value` names (M-78).

    One request, and no Onezone request per space, as the readiness tools resolve names
    (`readiness._Run._space_list`). A name used to be resolved through every space's details
    from Onezone, so one other space's failed fetch failed the lookup, with an error that named
    that space's id, which a model then took for its own space's (Qwen4 ST7 #0). A failure here
    names no space: it says that the list could not be read and to call again, followed by
    Onedata's message, which names only the listing."""
    try:
        response = await request(get_oneprovider_config(), "GET", "/spaces")
        _space_ids_of_provider_listing(response["body"])
    except OnedataApiError as error:
        raise OnedataApiError(
            f"Could not read your provider's list of spaces to find the space {value!r}; "
            f"call again. {error}",
            error.response,
        ) from error
    except ValueError as error:
        raise OnedataError(
            f"Could not read your provider's list of spaces to find the space {value!r} "
            f"({error}); call again."
        ) from error
    return response["body"]


def _spaces_named(value: str, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The spaces whose id or name is exactly `value`."""
    return [e for e in entries if value in (e.get("spaceId"), e.get("name"))]


def _one_space(value: str, matches: list[dict[str, Any]]) -> str:
    """The id of the one space `matches` holds. Two spaces of one name are refused, with their
    ids (each names one of them): the call never acts on one of them by chance."""
    if len(matches) > 1:
        ids = sorted(e["spaceId"] for e in matches)
        raise ValueError(
            f"{value!r} names more than one of your spaces; give the id of the one meant: {ids}"
        )
    return matches[0]["spaceId"]


# Where a space is in what a model holds (M-76): Nanbeige and Inkling passed a directory's name
# or a path where a space is asked, and the refusal listed every space's name without saying
# which part of a path is the space. It names no tool.
SPACE_IS_FIRST_PART = (
    "A space is given by its name or its id. In a path /<space_name>/<path>, the space is the "
    "first part; a directory inside it is not a space."
)


def _not_found(
    value: str, entries: list[dict[str, Any]], *, first_part: str | None = None
) -> ValueError:
    """The refusal of a value that names none of the user's spaces: the first part of a path,
    when one was tried (`first_part`), where a space is in a path (M-76), and the names of the
    user's spaces."""
    names = sorted(e["name"] for e in entries if isinstance(e.get("name"), str) and e["name"])
    lead = f"Space {value!r} not found"
    if first_part is not None:
        lead += f", nor a space named {first_part!r}, its first part"
    return ValueError(f"{lead}. {SPACE_IS_FIRST_PART} Available names: {names}")


async def resolve_space_argument(value: str) -> tuple[str, str | None]:
    """The space a tool's `space_id` names, and how it was read when not as given (M-76).

    A hex spaceId is used as it is, with no request. Anything else is looked up by exact name
    or id in the provider's own list of the user's spaces (`_provider_space_list`, M-78). A
    value that names no space but is a path (it has a `/`: '/omcp-x/logs', 'omcp-x/logs',
    '/omcp-x/') whose first part names one is read as that space, and the second element says
    so, for the answer to carry: no call acts on a space other than the one its value shows
    without saying so. Anything else is refused with where a space is in a path and the names
    of the user's spaces (`_not_found`). A bare directory name is not searched for: it may be in
    several spaces."""
    if not isinstance(value, str) or not value:
        raise ValueError("space identifier must be a non-empty string")
    if _looks_like_space_id(value):
        return value, None
    entries = await _provider_space_list(value)
    matches = _spaces_named(value, entries)
    if matches:
        return _one_space(value, matches), None
    parts = [part for part in value.split("/") if part]
    if "/" not in value or not parts:
        raise _not_found(value, entries)
    if any(part in (".", "..") for part in parts):
        # '/a/../b' leaves a: read as a, the call would act on a space the path does not end in
        raise ValueError(
            f"Space {value!r} not found: a path given as space_id may have no '.' or '..' "
            f"parts. {SPACE_IS_FIRST_PART}"
        )
    if matches := _spaces_named(parts[0], entries):
        read_as = f"space_id {value!r} was read as the space {parts[0]!r}, its path's first part."
        return _one_space(parts[0], matches), read_as
    raise _not_found(value, entries, first_part=parts[0])


def with_space_read_as(result: Any, read_as: str | None) -> Any:
    """A tool's answer with `read_as` when its `space_id` was read as a path's first part. An
    answer that already says how another of its values was read (list_space_transfers' `file`,
    M-103) keeps that too, before it: the space's sentence stays the reading's end, which is how
    the harness reads it (`stable_oracles._read_as`)."""
    if read_as and isinstance(result, dict):
        other = result.get("read_as")
        joined = f"{other} {read_as}" if isinstance(other, str) and other else read_as
        return {**result, "read_as": joined}
    return result


async def resolve_space_id_or_name(value: str) -> str:
    """Polymorphic resolver: return a hex spaceId for either a hex
    spaceId or a human-readable space name.

    Per research/empirical-mcp-server-findings.md M-3, MCP tools that
    take `space_id` previously rejected names with a 403 from the
    Onedata REST. Accepting either preserves the simpler-surface
    principle without forcing the agent to chain a name→id lookup.

    Resolution rules:
    1. If `value` looks like a hex spaceId (≥30 hex chars + a `ch`
       suffix marker, the Onedata 25.0 ID shape), return as-is.
    2. Otherwise, read the provider's own list of the user's spaces
       (`_provider_space_list`, M-78) and match by `name` or `spaceId`
       equality; two spaces of that name are refused.
    3. Raise ValueError listing the available names if no match.

    Unlike `resolve_space_argument`, a path is not read as its first part: the callers of this
    one cannot say so in their answers.
    """
    if not isinstance(value, str) or not value:
        raise ValueError("space identifier must be a non-empty string")
    if _looks_like_space_id(value):
        return value
    entries = await _provider_space_list(value)
    matches = _spaces_named(value, entries)
    if matches:
        return _one_space(value, matches)
    raise _not_found(value, entries)


async def list_space_datasets(
    space_id_or_name: str,
    *,
    state: DatasetState = "attached",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    """Top-level datasets in a space.

    Endpoint: GET /api/v3/oneprovider/spaces/{sid}/datasets (oneprovider).
    `state`: 'attached' follows the current file layout; 'detached' is the
    hierarchy frozen at detachment time. Adapted from upstream 63c21b5.
    """
    if state not in ("attached", "detached"):
        raise ValueError("state must be 'attached' or 'detached'")
    if limit < 1 or limit > 1000:
        raise ValueError("limit must be between 1 and 1000")

    space_id = await resolve_space_id_or_name(space_id_or_name)
    space_segment = id_segment(space_id, "space id")
    config = get_oneprovider_config()
    response = await request(
        config,
        "GET",
        f"/spaces/{space_segment}/datasets",
        params={"state": state, "limit": limit, "offset": offset},
    )
    body = response["body"]
    return body if isinstance(body, dict) else {"datasets": []}


def _space_ids_of_provider_listing(body: Any) -> list[str]:
    """Return the space ids of Oneprovider's `GET /spaces` answer.

    The answer is a list of the user's spaces, each a `{"name", "spaceId",
    "providers", ...}` object. Any other shape raises ValueError.
    """
    if not isinstance(body, list):
        raise ValueError(
            f"Oneprovider GET /spaces answered a {type(body).__name__}, not a list of spaces"
        )
    space_ids = [entry.get("spaceId") if isinstance(entry, dict) else None for entry in body]
    if not all(isinstance(space_id, str) and space_id for space_id in space_ids):
        raise ValueError("Oneprovider GET /spaces answered an entry without a spaceId")
    return space_ids


# On an entry of list_user_spaces whose details Onezone did not give (M-101). Its other fields
# are left out, not set to null: a `providers` of null would read as a space with no provider.
# It names no tool, no other space and no digit (PPAM's D1 reads counts beside space names).
UNREAD_SPACE_NOTE = (
    "This space's details could not be read, so only its name and id are given; its other "
    "fields are left out, not empty."
)


async def _space_details_or_none(space_id: str) -> dict[str, Any] | None:
    """A space's details from Onezone, or None when the read fails (an error, a timeout, an
    answer that is not an object)."""
    try:
        details = await get_space_details(space_id)
    except OnedataError:
        return None
    return details if isinstance(details, dict) else None


async def list_user_spaces(*, tolerant: bool = False) -> list[dict[str, Any]]:
    """Return the user's own spaces, each with its details from Onezone.

    The ids come from Oneprovider's `GET /spaces`, which answers any user
    with the spaces of its own token. Onezone's `GET /spaces` is the admin
    listing of every space in the zone: it needs the `oz_spaces_list`
    admin privilege, so a regular user's token got 403 `forbidden` there,
    and every space name failed to resolve. Each space's details still
    come from Onezone's `GET /spaces/{id}`, which a member may read, so
    the returned fields are the same as before.

    `tolerant` (the MCP tool's, M-101): a space whose details cannot be read no longer fails
    the call. Its entry gives the id and the name from the provider's own list, which the call
    has already read (as the space resolver does since M-78), with `note` (UNREAD_SPACE_NOTE)
    in place of the other fields. Every space read is answered as before, field for field. One
    space's Onezone read that timed out had failed the whole listing in phase B's round 1. The
    fixtures and the harness call it strict: any failed read raises.
    """
    config = get_oneprovider_config()
    response = await request(config, "GET", "/spaces")
    space_ids = _space_ids_of_provider_listing(response["body"])

    if not tolerant:
        details = await asyncio.gather(*(get_space_details(space_id) for space_id in space_ids))
        return [_space_entry(space) for space in details]
    names = {
        entry["spaceId"]: entry.get("name") for entry in response["body"] if isinstance(entry, dict)
    }
    read = await asyncio.gather(*(_space_details_or_none(space_id) for space_id in space_ids))
    return [
        _space_entry(space)
        if space is not None
        else {"spaceId": space_id, "name": names.get(space_id), "note": UNREAD_SPACE_NOTE}
        for space_id, space in zip(space_ids, read, strict=True)
    ]


def _space_entry(space: dict[str, Any]) -> dict[str, Any]:
    """The fields list_user_spaces gives of a space whose details Onezone gave."""
    return {
        "tags": space.get("tags"),
        "description": space.get("description"),
        "spaceId": space.get("spaceId"),
        "providers": space.get("providers"),
        "organizationName": space.get("organizationName"),
        "name": space.get("name"),
        "creationTime": space.get("creationTime"),
    }


async def get_space_details(space_id: str) -> dict[str, Any]:
    config = get_onezone_config()
    response = await request(config, "GET", f"/spaces/{id_segment(space_id, 'space id')}")
    return response["body"]


async def get_space_providers(space_id: str) -> dict[str, Any]:
    """Return the providers supporting a space, from the Oneprovider side.

    Endpoint: GET /api/v3/oneprovider/spaces/{sid}  (operation: get_space)
    Source of truth for which providers actually serve this space.

    Response shape (per oneprovider Space definition, Onedata 25.0):
        {
          "name": "<space name>",
          "spaceId": "<id>",
          "providers": [
            {"providerId": "<id>", "providerName": "<name>"},
            ...
          ],
          "fileId": "<root dir id>",
          "dirId": "<root dir id>",
          "trashDirId": "<id>",
          "archivesDirId": "<id>"
        }

    Note: this endpoint does NOT include geographic / storage-class
    attributes per provider; Onezone's provider record (/providers/{id}) has the provider's
    coordinates (design/24, section 3). The `list_space_providers` tool returns this response
    as it is, with `read_as` added when its `space_id` was read as a path's first part (M-76);
    it makes no request per provider.
    """
    config = get_oneprovider_config()
    response = await request(config, "GET", f"/spaces/{id_segment(space_id, 'space id')}")
    return response["body"]


async def get_marketplace_space_details(space_id: str) -> dict[str, Any]:
    """Get details for a space advertised in the marketplace."""
    config = get_onezone_config()
    response = await request(
        config, "GET", f"/spaces/marketplace/{id_segment(space_id, 'space id')}"
    )
    return response["body"]


async def list_marketplace_spaces(
    *,
    tags: list[str] | None = None,
    limit: int = 20,
    token: str | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    """
    List spaces advertised in the Marketplace with detailed information.

    Returns pagination metadata (`isLast`, `nextPageToken`) and a `spaces` list
    enriched with details fetched from the marketplace details endpoint.
    """
    if limit < 1 or limit > 50:
        raise ValueError("Parameter 'limit' must be between 1 and 50")

    request_body: dict[str, Any] = {"limit": limit, "offset": offset}
    if tags:
        request_body["tags"] = tags
    if token:
        request_body["token"] = token

    config = get_onezone_config()
    response = await request(config, "POST", "/spaces/marketplace/list", json_body=request_body)
    listing = MarketplaceListResponse(**response["body"])

    details = await asyncio.gather(
        *(get_marketplace_space_details(space["spaceId"]) for space in listing["spaces"])
    )

    detailed_spaces = [
        {
            **space_details,
            "spaceId": listed_space["spaceId"],
            "index": space_details.get("index", listed_space["index"]),
        }
        for listed_space, space_details in zip(listing["spaces"], details, strict=True)
    ]

    page: dict[str, Any] = {
        "spaces": detailed_spaces,
        "isLast": listing["isLast"],
        "nextPageToken": listing["nextPageToken"],
    }
    if page["isLast"] is True and page["nextPageToken"]:
        del page["nextPageToken"]  # a last page without its token (M-53), as the file listings'
    return page
