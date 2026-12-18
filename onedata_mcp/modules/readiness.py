"""MCP tool registration for the readiness tools: check_readiness, ensure_readiness."""

from collections.abc import Mapping
from typing import Annotated, Any, Optional

from fastmcp import FastMCP
from fastmcp.tools import Tool
from mcp.types import ToolAnnotations
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from onedata_mcp.api.readiness import (
    MAX_DATE_RANGES_PER_ITEM,
    MAX_DEADLINE_S,
    MAX_EXTENT_ITEMS,
    MAX_FILES_PER_ITEM,
    check_extent_item,
)
from onedata_mcp.api.readiness import check_readiness as api_check_readiness
from onedata_mcp.api.readiness import ensure_readiness as api_ensure_readiness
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
# is said to be required and to bound one call, not a total (M-66: a model with no time limit
# took its first deadline_s for a budget; M-61: one left it out). What to do when the answer is
# not ready (design/22): call again until it is ready; a time limit the task sets is passed as
# `time_limit_s`, and the tool keeps the count and stops at it, so the agent does no arithmetic.
# Three wordings that asked the agent to add up its calls each moved the failures between REn,
# where agents called past the brief's limit, and V7, where agents with no limit stopped short
# (M-57, M-66, M-71, M-72).
ENSURE_DESCRIPTION = (
    "Make the data your analysis needs ready at your provider, and keep them there with a "
    "placement rule. "
    + EXTENT_SENTENCE
    + " `deadline_s` is required and bounds this one call, not a total over several calls: the "
    "call waits at most deadline_s, and never more than about 2.5 minutes, then takes up to "
    "20 s more to confirm what it found. The system chooses where to copy from and waits for "
    "unfinished writes and transfers. Each file is held by a QoS requirement, which is a "
    "placement rule: it keeps the file at your provider until that requirement is removed by "
    "its id, and the answer lists the ids. So a call sets up a placement rule on every file the "
    "extent selects; it is not for a task that rules out placement rules, and a plain copy "
    "without one is a different operation. The answer is ready only when the data are complete "
    "and readable at your provider now and every file is held there; data_ready says whether "
    "the data alone are, and hold_failed which holds are missing and why. Otherwise it is not "
    "ready, with the reason. If it is not ready because data are being written or in transfer, "
    "call again to keep waiting, until it is ready. If your task sets a time limit on the wait, "
    "pass it as time_limit_s, the same on every call: the limit is counted from your first call "
    "that gives it for these files, the time between calls included; the tool lets no call wait "
    "past it, and says when it is spent; then stop and report which files are not ready and why."
)

# The field text of `time_limit_s`: only a limit the task states (M-66: a model with no limit
# took its own first deadline_s for one), in seconds, with the example a brief's minutes need.
TIME_LIMIT_FIELD_DESCRIPTION = (
    "Only if your task sets a time limit on the whole wait: that limit in seconds (five minutes "
    "is 300), the same on every call. It is counted from your first call that gives it for these "
    "files, the time between calls included; the tool lets no call wait past it, and says when "
    "it is spent. Leave it out when the task sets no limit"
)


def _optional_integer(schema: dict[str, Any]) -> None:
    """An optional integer published as an integer, not as `anyOf` an integer or null (a literal
    reader may take the null branch for a value to send), and with no `default: null`, which no
    integer is, so a strict validator refuses the schema (the external review of design/22).
    The framework writes the default after the field's own schema, so this runs on the
    registered tool's parameters (`register_module`). null is still accepted, as left out."""
    schema.pop("default", None)
    branches = schema.pop("anyOf", None)
    if isinstance(branches, list):
        for branch in branches:
            if isinstance(branch, dict) and branch.get("type") == "integer":
                schema.update(branch)


# A concrete `extent`, so that a model need not guess its shape (one guessed
# `{space, paths, date_from, date_to}`). Each item shows one of the two dataset forms.
EXTENT_EXAMPLE = (
    '[{"dataset": "my-dataset", "files": ["data_20180801.nc"]}, '
    '{"dataset": "/my-dataset/sub/dir", '
    '"date_ranges": [{"start": "2018-06-01", "end": "2018-08-31"}]}]'
)
EXTENT_FIELD_DESCRIPTION = "The data you need: one item per dataset. Example: " + EXTENT_EXAMPLE


class DateRange(BaseModel):
    # An unknown field is refused, not dropped.
    model_config = ConfigDict(extra="forbid")

    start: str = Field(
        description="First day, inclusive, as YYYY-MM-DD",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    end: str = Field(
        description="Last day, inclusive, as YYYY-MM-DD",
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )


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
            "Inclusive day ranges. They select the files whose name carries a YYYYMMDD "
            "date inside any range"
        ),
        json_schema_extra=_no_default,
    )


def _hint_first(value: Any) -> Any:
    """Before the schema refuses an item with its own generic words ("Extra inputs are not
    permitted", "Input should be a valid list"), refuse it with the API's hint: the fields an
    item has, and that an explicitly empty selector selects nothing (design/17, gate 1).

    One item given where the list is expected is taken as a list of one (M-61: Nanbeige sent
    one object three times, and got "Input should be a valid list"); its fields are checked as
    any item's. The published schema stays a list."""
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

    async def mcp_ensure_readiness(
        extent: Extent = Field(
            description=EXTENT_FIELD_DESCRIPTION,
            min_length=1,
            max_length=MAX_EXTENT_ITEMS,
        ),
        deadline_s: int = Field(
            ge=1,
            le=MAX_DEADLINE_S,
            description=(
                "Required. How many seconds this one call may wait: at most about 150, then up "
                "to 20 more to confirm its answer. It bounds this call only, not a total over "
                "several calls; for a total, give time_limit_s"
            ),
        ),
        time_limit_s: Optional[int] = Field(
            default=None,
            ge=1,
            le=MAX_DEADLINE_S,
            description=TIME_LIMIT_FIELD_DESCRIPTION,
        ),
    ) -> dict[str, Any]:
        return await api_ensure_readiness(_as_dicts(extent), deadline_s, time_limit_s)

    # registered as the decorator does, with `time_limit_s` published as `_optional_integer` says
    ensure_tool = Tool.from_function(
        mcp_ensure_readiness,
        name="ensure_readiness",
        description=ENSURE_DESCRIPTION,
        annotations=ToolAnnotations(destructiveHint=False),
    )
    _optional_integer(ensure_tool.parameters["properties"]["time_limit_s"])
    mcp.add_tool(ensure_tool)
