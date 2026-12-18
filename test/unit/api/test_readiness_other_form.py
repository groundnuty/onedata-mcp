"""M-59's other-form reading after the external review of design/22 (MAJOR, two findings).

1. A path with a leading slash whose first segment names a space (the dataset's own, the space
   as the item declared it, or another space the token sees) is an absolute path that is outside
   the dataset's directory: it is never read inside the dataset (it could name, and hold, a file
   in a subdirectory named like the space), and the hint says it is outside that directory.
2. A path without its leading slash is never read as absolute when the dataset's directory has a
   child directory named like its first segment: its own form names that directory.
3. `read_as` is capped like `unresolved`.

And the branches of the directory hint the review found untested.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from onedata_mcp.api import readiness
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import SPACE, SPACE_ID, Clock, Fed, check, file_not_found

# the fake federation and its clock, test_readiness.py's fixtures
_env = base._env
clock = base.clock
fed = base.fed


def outside(name: str, root: str) -> str:
    return (
        f" '{name}' starts with a space's name or id, so it is an absolute path, outside the "
        f"dataset's directory '{root}': give a path inside that directory, or declare as the "
        "dataset the directory that holds the file."
    )


@pytest.mark.asyncio
async def test_an_absolute_path_outside_a_subdirectory_dataset_is_never_read_inside_it(
    fed: Fed, clock: Clock
) -> None:
    """The review's case: the dataset is /space/sub, the file given as /space/a.dat (an absolute
    path, outside sub). A file /space/sub/space/a.dat exists; it must not be selected or held."""
    fed.add("a.dat", 100, local="full", owner="full")
    fed.add(f"sub/{SPACE}/a.dat", 100, local="full", owner="full")
    fed.add("sub/b.dat", 100, local="full", owner="full")
    dataset = f"/{SPACE}/sub"
    name = f"/{SPACE}/a.dat"

    result = await readiness.check_readiness([{"dataset": dataset, "files": [name]}])

    assert result["resolved_files"] == 0 and "read_as" not in result
    assert result["unresolved"] == [file_not_found(name, dataset) + outside(name, dataset)]


@pytest.mark.asyncio
async def test_a_path_that_names_the_space_by_its_id_is_not_read_inside_the_dataset(
    fed: Fed, clock: Clock
) -> None:
    fed.add(f"{SPACE_ID}/a.dat", 100, local="full", owner="full")  # a directory named like the id
    name = f"/{SPACE_ID}/a.dat"

    result = await readiness.check_readiness([{"dataset": SPACE_ID, "files": [name]}])

    assert result["resolved_files"] == 0 and "read_as" not in result
    assert result["unresolved"] == [file_not_found(name, SPACE_ID) + outside(name, f"/{SPACE}")]


@pytest.mark.asyncio
async def test_a_path_that_starts_with_another_visible_space_is_not_read_inside(
    fed: Fed, clock: Clock
) -> None:
    fed.spaces.append({"name": "other-space", "spaceId": "s2", "providers": []})
    fed.add("other-space/a.dat", 100, local="full", owner="full")
    name = "/other-space/a.dat"

    result = await check(files=[name])

    assert result["resolved_files"] == 0
    assert result["unresolved"] == [file_not_found(name) + outside(name, f"/{SPACE}")]


@pytest.mark.asyncio
async def test_the_reverse_is_not_read_when_the_dataset_has_a_child_named_like_its_first_part(
    fed: Fed, clock: Clock
) -> None:
    """The review's second case: a real subdirectory /space/space exists, and space/x.dat is not
    in it, while /space/x.dat is: the path's own form names that subdirectory, so it is never
    read as the absolute /space/x.dat (which would be selected, held and reported ready)."""
    fed.add("x.dat", 100, local="full", owner="full")
    fed.add(f"{SPACE}/y.dat", 100, local="full", owner="full")
    name = f"{SPACE}/x.dat"

    result = await check(files=[name])

    assert result["resolved_files"] == 0 and "read_as" not in result
    assert result["ready"] is False


def test_the_space_check_reads_the_visible_spaces_given() -> None:
    item = readiness._normalise_extent([{"dataset": SPACE, "files": ["/elsewhere/a.dat"]}])[0]
    paths = [f"/{SPACE}/elsewhere/a.dat"]
    taken, _ = readiness.select_paths(item, paths)
    assert taken == paths  # 'elsewhere' names no space: read inside the dataset
    kept, problems = readiness.select_paths(item, paths, spaces={"elsewhere"})
    assert kept == [] and "starts with a space's name or id" in problems[0]


@pytest.mark.asyncio
async def test_read_as_is_capped_like_unresolved(fed: Fed, clock: Clock) -> None:
    for i in range(15):
        fed.add(f"logs/f{i:02d}.dat", 100, local="full", owner="full")
    asked = [f"/logs/f{i:02d}.dat" for i in range(15)]

    result = await check(files=asked)

    assert result["resolved_files"] == 15
    assert len(result["read_as"]) == readiness.MAX_UNRESOLVED_SHOWN + 1
    assert result["read_as"][-1] == "... and 5 more"


# --- the directory hint's branches (the review: untested) --------------------------------------


def _index(paths: list[str], dirs: tuple[str, ...] = (), complete: bool = True):
    return readiness.ListingIndex.of(paths, dirs=dirs, dirs_complete=complete)


ITEM = readiness._normalise_extent([{"dataset": SPACE}])[0]
PATHS = [f"/{SPACE}/a/b/x.dat", f"/{SPACE}/c/y.dat"]


def test_the_directory_hint_for_a_relative_path_with_a_slash() -> None:
    hint = readiness._directory_hint(ITEM, "a/b", _index(PATHS))
    assert hint == (
        " 'a/b' is a directory of the dataset, not a file: to select the files in it, give it "
        f"as the dataset, '/{SPACE}/a/b', or name the files in it."
    )


def test_the_directory_hint_for_an_empty_directory_the_listing_named() -> None:
    index = _index(PATHS, dirs=(f"/{SPACE}/empty",))
    assert "'empty' is a directory of the dataset" in readiness._directory_hint(
        ITEM, "empty", index
    )


def test_no_bare_name_directory_hint_from_a_listing_that_kept_too_few_directories() -> None:
    index = _index(PATHS, complete=False)
    assert readiness._directory_hint(ITEM, "b", index) == ""
    # a path is still told, from the files' paths
    assert "is a directory" in readiness._directory_hint(ITEM, "a/b", index)


def test_no_directory_hint_past_the_deadline() -> None:
    many = [f"/{SPACE}/d{i}/x.dat" for i in range(3000)]
    assert readiness._directory_hint(ITEM, "d5", _index(many), lambda: True) == ""


def test_the_other_form_never_reads_a_name_with_no_slash() -> None:
    assert readiness._other_form(replace(ITEM), "x.dat", {f"/{SPACE}/x.dat"}, True) is None
