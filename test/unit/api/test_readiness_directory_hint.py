"""M-59's directory hint: a declared file that is a directory of the dataset is named as one,
never taken. And a path that names no file as declared is not found: it is not read in another
form (design/31).
"""

from __future__ import annotations

import pytest

from onedata_mcp.api import readiness
from test.unit.api import test_readiness as base
from test.unit.api.test_readiness import SPACE, Clock, Fed, check, file_not_found

# the fake federation and its clock, test_readiness.py's fixtures
_env = base._env
clock = base.clock
fed = base.fed


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["/logs/a.dat", f"{SPACE}/logs/a.dat"])
async def test_a_path_in_another_form_is_not_found(fed: Fed, clock: Clock, name: str) -> None:
    fed.add("logs/a.dat", 100, local="full", owner="full")

    result = await check(files=[name])

    assert result["resolved_files"] == 0 and "read_as" not in result
    assert result["unresolved"][0].startswith(file_not_found(name))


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
