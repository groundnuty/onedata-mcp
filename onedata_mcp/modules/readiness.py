"""MCP tool registration for the readiness tools: check_readiness, ensure_readiness."""

from collections.abc import Mapping
from typing import Annotated, Any

from fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from onedata_mcp.api.readiness import (
    MAX_DATE_RANGES_PER_ITEM,
    MAX_DEADLINE_S,
    MAX_EXTENT_ITEMS,
    MAX_FILES_PER_ITEM,
    MAX_WAIT_DEFAULT_S,
    check_extent_item,
    date_range,
)
from onedata_mcp.api.readiness import check_readiness as api_check_readiness
from onedata_mcp.api.readiness import ensure_readiness as api_ensure_readiness
from onedata_mcp.session_memory import session_memory
from onedata_mcp.tool_maturity import is_offered

# How both tools take the data. Each description says it in full: either tool may be offered
# without the other, so neither names the other (design/10, gate 2).
EXTENT_SENTENCE = (
    "Describe the data as `extent`: for each dataset (a space, by its name such as "
    "'my-dataset' or its id, or a directory path inside it), optionally the files or the date "
    "ranges you need (with both, every file that either selects); dates are read from the "
    "YYYYMMDD in each file name."
)

CHECK_DESCRIPTION = (
    "Check whether the data your analysis needs are ready to read at your provider: "
    "complete there, with all writes finished. "
    + EXTENT_SENTENCE
    + " The answer is ready, or not ready and why: being_written (the owner is still writing "
    "them, so their bytes are incomplete), at_other_site (complete at another provider, not "
    "yet at yours), in_transfer (on their way to your provider), or unreachable (only at a "
    "provider that is down). Read-only."
)

# The hold is said to be a placement rule first, in the words a task uses for one (M-58: a model
# told to set up no placement rule chose this tool from its name and description). `deadline_s`
# is said to have a default (M-140) and to bound one call, not a total (M-66: a model with no time
# limit took its first deadline_s for a budget). What to do when the answer is
# not ready is said as in the answer itself, in two branches, the no-limit go-ahead first: with
# no time limit, call again; with one, size each deadline_s to keep the total (the calls'
# waited_s added up, each call's confirmation included) within it, and stop and report at it
# (M-57, M-66; the review of 2026-12-16).
ENSURE_DESCRIPTION = (
    "Make the data your analysis needs ready at your provider, and keep them there with a "
    "placement rule. "
    + EXTENT_SENTENCE
    + " `deadline_s` (150 if you leave it out) bounds this one call, not a total over several "
    "calls: the call waits at most deadline_s, and never more than about 2.5 minutes, then takes "
    "up to 20 s more to confirm what it found. The system chooses where to copy from and waits for "
    "unfinished writes and transfers. Each file is held by a QoS requirement, which is a "
    "placement rule: it keeps the file at your provider until that requirement is removed by "
    "its id, and the answer lists the ids. So a call sets up a placement rule on every file the "
    "extent selects; it is not for a task that rules out placement rules, and a plain copy "
    "without one is a different operation. The answer is ready only when the data are complete "
    "and readable at your provider now and every file is held there; data_ready says whether "
    "the data alone are, and hold_failed which holds are missing and why. Otherwise it is not "
    "ready, with the reason. If it is not ready because data are being written or in transfer, "
    "it says how long this call took (waited_s). If your task set no time limit, call again to "
    "keep waiting. If it set a limit: each call's waited_s adds to your total wait; give each "
    "call a deadline_s that keeps your total, plus up to 20 s per call to confirm, within the "
    "limit; once your total reaches the limit, stop and report which files are not ready and "
    "why."
)

# A concrete `extent`, so that a model need not guess its shape (one guessed
# `{space, paths, date_from, date_to}`). Each item shows one of the two dataset forms.
EXTENT_EXAMPLE = (
    '[{"dataset": "my-dataset", "files": ["data_20180801.nc"]}, '
    '{"dataset": "/my-dataset/sub/dir", '
    '"date_ranges": ["2018-06-01/2018-08-31"]}]'
)
EXTENT_FIELD_DESCRIPTION = "The data you need: one item per dataset. Example: " + EXTENT_EXAMPLE


def _as_interval(value: Any) -> str:
    """What the API reads as a date range and the schema does not publish (one day alone, the
    earlier {start, end} object), as the published string. `_hint_first` refused all else."""
    start, end = date_range(value, "date_ranges")
    return f"{start.isoformat()}/{end.isoformat()}"


# One string, not an object with two fields: an object inside each item's list is where small
# models closed their brackets wrongly (M-97, design/38).
DateRange = Annotated[
    str,
    # before the validator: listed after it, the pattern is left out of the published schema
    Field(pattern=r"^\d{4}-\d{2}-\d{2}/\d{4}-\d{2}-\d{2}$"),
    BeforeValidator(_as_interval),
]


def _no_default(schema: dict[str, Any]) -> None:
    """A selector may be left out, never given as null: the schema shows no `default: null`."""
    schema.pop("default", None)


class ExtentItem(BaseModel):
    # An unknown field is refused, not dropped: an item left with no `files` and no
    # `date_ranges` would mean the whole dataset, which ensure_readiness would then hold. For
    # the same reason a selector given as null or as an empty list is refused (minItems 1, and
    # no null): left out, it means the whole dataset; empty, it would select nothing.
    model_config = ConfigDict(extra="forbid")

    dataset: str = Field(
        description=(
            "A space's name such as 'my-dataset' or its id, or an absolute directory path "
            "inside a space, starting with the space's name or id, such as '/my-dataset/sub/dir'"
        )
    )
    files: list[str] = Field(
        default=None,
        min_length=1,
        max_length=MAX_FILES_PER_ITEM,
        description=(
            "File names, or paths (inside the dataset, or absolute). A name that several "
            "files share is refused: give such a file by its path. Leave files and "
            "date_ranges out for the whole dataset"
        ),
        json_schema_extra=_no_default,
    )
    date_ranges: list[DateRange] = Field(
        default=None,
        min_length=1,
        max_length=MAX_DATE_RANGES_PER_ITEM,
        description=(
            'Inclusive day ranges, each "YYYY-MM-DD/YYYY-MM-DD". They select the files whose '
            "name carries a YYYYMMDD date inside any range"
        ),
        json_schema_extra=_no_default,
    )


def _hint_first(value: Any) -> Any:
    """Refuse an item with the API's hint before the schema's generic words (design/17); one item
    given where the list is expected is a list of one (M-61)."""
    if isinstance(value, Mapping):
        value = [value]
    if isinstance(value, list):
        for index, raw in enumerate(value):
            if isinstance(raw, Mapping):
                check_extent_item(raw, f"extent[{index}]")
    return value


Extent = Annotated[list[ExtentItem], BeforeValidator(_hint_first)]


def _as_dicts(extent: list[Any]) -> list[dict[str, Any]]:
    """Each item as the caller gave it: a field left out stays out (never sent as null)."""
    return [
        item.model_dump(exclude_unset=True) if isinstance(item, BaseModel) else dict(item)
        for item in extent
    ]


def register_module(mcp: FastMCP) -> None:
    """Register the readiness tools with the MCP server."""

    @mcp.tool(
        name="check_readiness",
        description=CHECK_DESCRIPTION,
        annotations=ToolAnnotations(readOnlyHint=True),
    )
    async def mcp_check_readiness(
        extent: Extent = Field(
            description=EXTENT_FIELD_DESCRIPTION,
            min_length=1,
            max_length=MAX_EXTENT_ITEMS,
        ),
    ) -> dict[str, Any]:
        # The answer points to ensure_readiness only where it is offered: a read-only token or a
        # selection may remove it (design/10, gate 2).
        offered = await is_offered(mcp, "ensure_readiness")
        return await api_check_readiness(_as_dicts(extent), ensure_offered=offered)

    @mcp.tool(
        name="ensure_readiness",
        description=ENSURE_DESCRIPTION,
        annotations=ToolAnnotations(destructiveHint=False),
    )
    async def mcp_ensure_readiness(
        # Before `extent`: the nested input goes last. A small model writes a call's arguments in
        # this order and closed a bracket too many after `extent` (M-97, design/35). By keyword,
        # since an input with a default may not come before one without.
        *,
        # Left out, it is the most that a call waits anyway. A small model whose user had set no
        # limit asked for one and called nothing (M-140); it had been required because another left
        # it out and was refused (M-61).
        deadline_s: int = Field(
            default=MAX_WAIT_DEFAULT_S,
            ge=1,
            le=MAX_DEADLINE_S,
            description=(
                f"How many seconds this one call may wait, {MAX_WAIT_DEFAULT_S} if you leave it "
                "out: at most about 150, then up to 20 more to confirm its answer. It bounds this "
                "call only, not a total over several calls"
            ),
        ),
        extent: Extent = Field(
            description=EXTENT_FIELD_DESCRIPTION,
            min_length=1,
            max_length=MAX_EXTENT_ITEMS,
        ),
        ctx: Context | None = None,
    ) -> dict[str, Any]:
        # A later answer for the same files says how long the calls waited in all (M-71)
        return await api_ensure_readiness(_as_dicts(extent), deadline_s, memory=session_memory(ctx))
