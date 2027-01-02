"""Named sets of tools, chosen when the server starts, and what is said of what is left out.

`ONEDATA_MCP_TOOLS` takes names of tools and of these sets, mixed. Every tool stands in exactly one
of `files`, `placement` and `readiness`; `reading` is every tool that changes nothing; `all` is
every tool (design/72). Tools that are mistaken for one another are kept in one set where they can
be: see design/72 for the two pairs that a set divides.
"""

from __future__ import annotations

from collections.abc import Set

# files and their metadata; the last eight are registered only with the preview flag
FILES = frozenset(
    {
        "copy_file",
        "create_directory",
        "create_file",
        "delete_file",
        "download_file",
        "get_file_attributes",
        "get_file_metadata",
        "list_children",
        "list_files_recursively",
        "list_user_spaces",
        "move_file",
        "query_by_metadata",
        "set_file_metadata",
        "get_file_id",
        "get_harvester_index_schema",
        "grep_file_content",
        "list_marketplace_spaces",
        "list_space_datasets",
        "list_user_harvesters",
        "query_harvester_index",
        "set_file_xattrs",
    }
)

# where data are stored, and what moves, keeps or removes them there
PLACEMENT = frozenset(
    {
        "add_file_qos_requirement",
        "free_storage_at_site",
        "get_file_distribution",
        "get_file_qos_summary",
        "get_qos_requirement",
        "get_transfer",
        "list_space_providers",
        "list_space_transfers",
        "remove_qos_requirement",
        "schedule_file_replication",
    }
)

READINESS = frozenset({"check_readiness", "ensure_readiness"})

# every tool that is annotated as read-only (a unit test holds the two alike)
READING = frozenset(
    {
        "check_readiness",
        "download_file",
        "get_file_attributes",
        "get_file_distribution",
        "get_file_metadata",
        "get_file_qos_summary",
        "get_qos_requirement",
        "get_transfer",
        "list_children",
        "list_files_recursively",
        "list_space_providers",
        "list_space_transfers",
        "list_user_spaces",
        "query_by_metadata",
        "get_file_id",
        "get_harvester_index_schema",
        "grep_file_content",
        "list_marketplace_spaces",
        "list_space_datasets",
        "list_user_harvesters",
        "query_harvester_index",
    }
)

SETS: dict[str, frozenset[str]] = {
    "all": FILES | PLACEMENT | READINESS,
    "files": FILES,
    "placement": PLACEMENT,
    "readiness": READINESS,
    "reading": READING,
}

# What a user would ask for, and the tools that give it: an ability is off when none of them is
# offered. Bringing data to a site of one's choosing is done by a transfer or by a placement rule;
# ensure_readiness brings them only to the server's own provider, so it counts for neither. Data
# are made ready by it, or by hand with either of those two.
KINDS: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "finding and reading files and their metadata",
        FILES
        - {
            "copy_file",
            "create_directory",
            "create_file",
            "delete_file",
            "move_file",
            "set_file_metadata",
            "set_file_xattrs",
        },
    ),
    (
        "creating or changing files and their metadata",
        frozenset(
            {
                "copy_file",
                "create_directory",
                "create_file",
                "move_file",
                "set_file_metadata",
                "set_file_xattrs",
            }
        ),
    ),
    ("deleting files", frozenset({"delete_file"})),
    (
        "seeing where data are stored and how they are transferred",
        PLACEMENT
        - {
            "add_file_qos_requirement",
            "free_storage_at_site",
            "remove_qos_requirement",
            "schedule_file_replication",
        },
    ),
    (
        "copying data to a chosen site",
        frozenset({"add_file_qos_requirement", "schedule_file_replication"}),
    ),
    ("freeing storage at a site", frozenset({"free_storage_at_site"})),
    (
        "choosing or removing placement rules",
        frozenset({"add_file_qos_requirement", "remove_qos_requirement"}),
    ),
    ("checking that data are ready for an analysis", READINESS),
    (
        "making data ready for an analysis",
        frozenset({"ensure_readiness", "add_file_qos_requirement", "schedule_file_replication"}),
    ),
)


NOTICE_OPENS = "This server is set up without these abilities: "


def notice(offered: Set[str], registered: Set[str]) -> str:
    """Two sentences on the abilities that the server has and does not offer here, by kind and with
    no name of a tool: a model that sees no word of them tends to promise them, or to use a tool
    that looks alike. "" when no kind is wholly left out."""
    off = [said for said, tools in KINDS if tools & registered and not tools & offered]
    if not off:
        return ""
    return (
        f"{NOTICE_OPENS}{'; '.join(off)}. If a task needs one of them, tell the user that this "
        "server does not offer it, and do nothing else in its place."
    )
