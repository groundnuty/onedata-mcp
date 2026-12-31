import asyncio
from collections.abc import Awaitable, Callable, Sequence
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
    """The user's spaces from the local Oneprovider's own list, one request, to find the space
    `value` names; a failure names no space (M-78)."""
    again = " Make the same call once more. If it fails again, tell the user so."
    try:
        response = await request(get_oneprovider_config(), "GET", "/spaces")
        _space_ids_of_provider_listing(response["body"])
    except OnedataApiError as error:
        failed = (error.response or {}).get("status_code", 0) >= 500  # a time-out is told after it
        raise OnedataApiError(
            f"Could not read your provider's list of spaces to find the space {value!r}."
            f"{again if failed else ''} {error}",
            error.response,
        ) from error
    except ValueError as error:
        raise OnedataError(
            f"Could not read your provider's list of spaces to find the space {value!r} "
            f"({error}).{again}"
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


# M-76: which part of a path is the space. It names no tool.
SPACE_IS_FIRST_PART = (
    "A space is given by its name or its id. In a path /<space_name>/<path>, the space is the "
    "first part; a directory inside it is not a space."
)


def _not_found(
    value: str, entries: list[dict[str, Any]], *, first_part: str | None = None
) -> ValueError:
    """The refusal of a value that names no space of the user's (M-76)."""
    names = sorted(e["name"] for e in entries if isinstance(e.get("name"), str) and e["name"])
    lead = f"Space {value!r} not found"
    if first_part is not None:
        lead += f", nor a space named {first_part!r}, its first part"
    return ValueError(f"{lead}. {SPACE_IS_FIRST_PART} Available names: {names}")


# How the tools that call `resolve_space_argument` describe their input (M-144): what it takes, a
# path included, which the earlier "Space id OR human-readable name" did not say.
SPACE_ID_DOC = (
    "The space: its name (the first part of a path /<space_name>/…), its id, or a path in it"
)


async def resolve_space_argument(value: str) -> tuple[str, str | None]:
    """The space a tool's `space_id` names. A path whose first part names a space is read as
    that space, said in the second element; a bare directory name is not searched for (M-76)."""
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
    """A tool's answer with `read_as` when its `space_id` was read as a path's first part."""
    if read_as and isinstance(result, dict):
        return {**result, "read_as": read_as}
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


# M-101: on a space whose details Onezone did not give; its other fields are left out, since
# a null `providers` would read as none.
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


# `qos.listed_storage_labels`, handed in by the tool: `qos` imports this module.
StorageLabels = Callable[[Sequence[str]], Awaitable[dict[str, list[str]]]]


async def list_user_spaces(
    *, tolerant: bool = False, storage_labels: StorageLabels | None = None
) -> list[dict[str, Any]]:
    """Return the user's own spaces, each with its details from Onezone.

    The ids come from Oneprovider's `GET /spaces`, which answers any user
    with the spaces of its own token. Onezone's `GET /spaces` is the admin
    listing of every space in the zone: it needs the `oz_spaces_list`
    admin privilege, so a regular user's token got 403 `forbidden` there,
    and every space name failed to resolve. Each space's details still
    come from Onezone's `GET /spaces/{id}`, which a member may read, so
    the returned fields are the same as before.

    `tolerant` (the MCP tool's): a space whose details cannot be read is given by id and name,
    with UNREAD_SPACE_NOTE, instead of failing the call (M-101).

    `storage_labels` (the MCP tool's, used with `tolerant`): read beside the details, and given
    as `storageQosLabels` to each space it answers for whose details were read (design/37). An
    unread space stays as M-101 words it, its name and id only.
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
    read, labels = await asyncio.gather(
        asyncio.gather(*(_space_details_or_none(space_id) for space_id in space_ids)),
        storage_labels(space_ids) if storage_labels else asyncio.sleep(0, result={}),
    )
    listed = []
    for number, (space_id, space) in enumerate(zip(space_ids, read, strict=True), 1):
        if space is None:
            entry = {"name": names.get(space_id), "spaceId": space_id, "note": UNREAD_SPACE_NOTE}
        else:
            entry = _space_entry(space)
            if space_id in labels:
                entry["storageQosLabels"] = labels[space_id]
        # which of how many, behind the name: Gemma E4B left the last space out of a table of
        # them all since the name comes first (M-153)
        place = f"{number} of {len(space_ids)}"
        listed.append({"name": entry.pop("name"), "entry": place, **entry})
    return listed


def _space_entry(space: dict[str, Any]) -> dict[str, Any]:
    """The fields list_user_spaces gives of a space whose details Onezone gave."""
    # The name first, then what is asked of it: behind the ids, small models left names of a long
    # listing out or mixed them with the ids (M-129, design/41). `providers` gives each provider's
    # id with the bytes it supports the space with, a bare number that was read as how many there
    # are: their number is said beside it (M-149).
    providers = space.get("providers")
    number = {"number_of_providers": len(providers)} if isinstance(providers, dict) else {}
    return {
        "name": space.get("name"),
        "spaceId": space.get("spaceId"),
        **number,
        "providers": providers,
        "tags": space.get("tags"),
        "description": space.get("description"),
        "organizationName": space.get("organizationName"),
        "creationTime": space.get("creationTime"),
    }


async def site_names() -> set[str]:
    """The names of the providers that support the user's spaces, less those that a space has too,
    from Oneprovider's own listing; none when it cannot be read."""
    try:
        response = await request(get_oneprovider_config(), "GET", "/spaces")
    except Exception:  # noqa: BLE001 - best-effort: a caller only adds what a name says
        return set()
    body = response["body"]
    sites: set[str] = set()
    spaces: set[str] = set()
    for space in body if isinstance(body, list) else ():
        if not isinstance(space, dict):
            continue
        spaces.add(str(space.get("name")))
        providers = space.get("providers")
        for entry in providers if isinstance(providers, list) else ():
            if isinstance(entry, dict) and isinstance(name := entry.get("providerName"), str):
                sites.add(name)
    return sites - spaces


async def provider_name(provider_id: str) -> str | None:
    """The name of a provider that supports one of the user's spaces, from Oneprovider's own
    listing (`GET /spaces` gives each space's providers by id and name). None when it cannot be
    read, or has no such provider or no name for it: a caller only adds the name."""
    try:
        response = await request(get_oneprovider_config(), "GET", "/spaces")
    except Exception:  # noqa: BLE001 - best-effort: the answer is complete without the name
        return None
    body = response["body"]
    for space in body if isinstance(body, list) else ():
        providers = space.get("providers") if isinstance(space, dict) else None
        for entry in providers if isinstance(providers, list) else ():
            if isinstance(entry, dict) and entry.get("providerId") == provider_id:
                name = entry.get("providerName")
                return name if isinstance(name, str) and name else None
    return None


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
    attributes per provider; Onezone's /providers/{id} has its coordinates.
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
