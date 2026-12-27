"""Unit tests for the recursive metadata query.

No harvester involvement — verifies the simple recursive composition over
list_files_recursively + get_file_metadata. See
design/02-query-by-metadata-no-harvester.md.
"""

import json

import pytest
from pytest_httpx import HTTPXMock

from onedata_mcp.api import metadata


def _set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://provider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


# ---------------------------------------------------------------------------
# Predicate parser
# ---------------------------------------------------------------------------


def test_parse_predicate_single_equals_value() -> None:
    assert metadata._parse_predicate("pipeline_stage=anonymised") == [
        ("pipeline_stage", "anonymised")
    ]


def test_parse_predicate_wildcard() -> None:
    assert metadata._parse_predicate("reviewed=*") == [("reviewed", None)]


def test_parse_predicate_multiple_clauses_anded() -> None:
    assert metadata._parse_predicate("pipeline_stage=raw & reviewed=*") == [
        ("pipeline_stage", "raw"),
        ("reviewed", None),
    ]


def test_parse_predicate_rejects_an_empty_key() -> None:
    with pytest.raises(ValueError, match="empty key"):
        metadata._parse_predicate("=foo")


def test_parse_predicate_rejects_clause_without_equals() -> None:
    with pytest.raises(ValueError, match="single '='"):
        metadata._parse_predicate("just_a_key")


def test_parse_predicate_rejects_empty_clause() -> None:
    with pytest.raises(ValueError, match="empty"):
        metadata._parse_predicate("a=1 &  & b=2")


def test_parse_predicate_rejects_empty_predicate() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        metadata._parse_predicate("")


# ---------------------------------------------------------------------------
# Match logic
# ---------------------------------------------------------------------------


def test_matches_all_clauses_satisfied() -> None:
    ok, keys = metadata._matches(
        {"pipeline_stage": "raw", "reviewed": True},
        [("pipeline_stage", "raw"), ("reviewed", None)],
    )
    assert ok is True
    assert set(keys) == {"pipeline_stage", "reviewed"}


def test_matches_value_mismatch() -> None:
    ok, _ = metadata._matches(
        {"pipeline_stage": "anonymised"},
        [("pipeline_stage", "raw")],
    )
    assert ok is False


# --- another sign than one "=" (M-227) -----------------------------------------------------------

RAW = [("stage", "raw")]


@pytest.mark.parametrize(
    ("predicate", "corrected", "read"),
    [
        ("stage==raw", "stage=raw", RAW),
        ("stage == raw", "stage=raw", RAW),
        ("stage= =raw", "stage=raw", RAW),
        ("stage===raw", "stage=raw", RAW),
        ("stage==*", "stage=*", [("stage", None)]),
        ("stage:raw", "stage=raw", RAW),
        ("stage: raw", "stage=raw", RAW),
        ("stage:=raw", "stage=raw", RAW),
        ("dc:creator: x", "dc:creator=x", [("dc:creator", "x")]),
        ("stage==raw & owner=x", "stage=raw & owner=x", [*RAW, ("owner", "x")]),
        ("stage==raw&owner:x", "stage=raw & owner=x", [*RAW, ("owner", "x")]),
        ("owner=* & stage==raw", "owner=* & stage=raw", [("owner", None), *RAW]),
        ("stage=='raw'", "stage=raw", RAW),  # the quotes of a program go with its sign
        ('stage: "raw"', "stage=raw", RAW),
        ('stage=="=raw"', r"stage=\"=raw\"", [("stage", "=raw")]),
        ("note='=\"' & stage==raw", r"note='=\"' & stage=raw", [("note", '="'), *RAW]),
    ],
)
def test_another_sign_for_equals_is_refused_with_the_corrected_call(
    predicate: str, corrected: str, read: list[tuple[str, str | None]]
) -> None:
    """`stage==raw` was read as the value `=raw`, found nothing and did not say why. The call is the
    last word and the only one shown, and the tool takes it."""
    with pytest.raises(ValueError) as refused:
        metadata._parse_predicate(predicate)
    said, _, call = str(refused.value).partition("the call is: predicate=")
    assert call == f'"{corrected}"' and said
    assert metadata._parse_predicate(json.loads(call)) == read


@pytest.mark.parametrize(
    ("predicate", "sign"),
    [
        ("stage!=raw", "!="),
        ("stage != raw", "!="),
        ("energy>=5", ">="),
        ("beam energy >= 5", ">="),
        ("energy<=5", "<="),
        ("stage~=raw", "~="),
        ("energy>5", ">"),
        ("energy < 5", "<"),
        ("energy<>5", "<>"),
        ("owner=x & energy>=5", ">="),
        ("stage==raw & energy>=5", ">="),
    ],
)
def test_a_comparison_is_refused_and_no_call_is_shown(predicate: str, sign: str) -> None:
    """`stage!=raw` was read as the key `stage!`. With `=` in its place the files would be found
    that were to be left out, so that is not shown."""
    with pytest.raises(ValueError, match=f"asks with '{sign}', and this tool cannot") as refused:
        metadata._parse_predicate(predicate)
    assert "call is" not in str(refused.value)


@pytest.mark.parametrize(
    ("predicate", "read"),
    [
        ('stage="=raw"', ("stage", "=raw")),
        ("stage='=raw'", ("stage", "=raw")),
        ('stage = "==raw"', ("stage", "==raw")),
        ("stage = raw", ("stage", "raw")),
        ("stage=", ("stage", "")),
        ("dc:creator=x", ("dc:creator", "x")),  # a colon in a key is no sign
        ("stage=~raw", ("stage", "~raw")),
        ("stage=>5", ("stage", ">5")),
        ("stage=a==b", ("stage", "a==b")),
        ("stage=a>=b", ("stage", "a>=b")),
        ("stage=a: b", ("stage", "a: b")),
        ('stage="raw"', ("stage", '"raw"')),  # as before: other quotes are the value's own
    ],
)
def test_what_really_has_such_a_sign_has_a_way(
    predicate: str, read: tuple[str, str | None]
) -> None:
    assert metadata._parse_predicate(predicate) == [read]


@pytest.mark.parametrize(
    "predicate",
    [
        "==raw",
        "!=raw",
        ">5",
        "stage==",
        "stage== ",
        ":raw",
        "http://x/y",
        "created:12:30",
        '{"stage": "raw"}',
        "stage==raw and owner==x",
        "stage=='raw' or stage=='final'",
        "names like <x>",
    ],
)
def test_what_is_not_certain_gets_the_form_and_no_call(predicate: str) -> None:
    with pytest.raises(ValueError, match="empty key|must be 'key=value'") as refused:
        metadata._parse_predicate(predicate)
    assert "call is" not in str(refused.value)


@pytest.mark.parametrize(
    ("value", "asked"),
    [
        (False, "false"),
        (True, "true"),
        (None, "null"),
        (False, "False"),  # as Python prints it: what matched before still does
        (True, "True"),
        (None, "None"),
        ("false", "false"),
        ("True", "True"),
        (12, "12"),
        ("12", "12"),
        (0.5, "0.5"),
    ],
)
def test_a_value_is_matched_as_json_writes_it(value: object, asked: str) -> None:
    """`reviewed=false` found no file with `"reviewed": false` (M-221)."""
    assert metadata._matches({"k": value}, [("k", asked)]) == (True, ["k"])


@pytest.mark.parametrize(
    ("value", "asked"),
    [
        (False, "true"),
        (True, "false"),
        (0, "false"),
        (1, "true"),
        ("", "null"),
        ("", "false"),
        ("False", "false"),
        ("raw", '"raw"'),
        ({"a": False}, "false"),
    ],
)
def test_a_value_that_only_looks_alike_is_no_match(value: object, asked: str) -> None:
    assert metadata._matches({"k": value}, [("k", asked)]) == (False, [])


@pytest.mark.parametrize(
    ("value", "asked"),
    [
        (["red", "blue"], "blue"),
        (["red"], "red"),
        ([3, 5], "5"),
        ([True, None], "true"),
        (["red", "blue"], "['red', 'blue']"),  # whole, as Python prints it: as before
    ],
)
def test_a_value_is_matched_in_a_list(value: list, asked: str) -> None:
    """`colours=blue` found no file whose `colours` is a list with it (M-220)."""
    assert metadata._matches({"k": value}, [("k", asked)]) == (True, ["k"])


@pytest.mark.parametrize(
    ("value", "asked"),
    [
        (["red", "blue"], "green"),
        (["light blue"], "blue"),  # a part of an item is no match
        ([], "red"),
        ([["red"]], "red"),  # nor is an item of a list in the list
        ({"red": 1}, "red"),
        ("red, blue", "red"),
    ],
)
def test_what_is_no_item_of_the_list_is_no_match(value: object, asked: str) -> None:
    assert metadata._matches({"k": value}, [("k", asked)]) == (False, [])


@pytest.mark.parametrize(
    ("stored", "asked", "shown"),
    [
        ({"k": ["red", "blue"]}, "blue", {"k": ["red", "blue"]}),
        ({"k": ["blue"]}, "blue", {"k": ["blue"]}),
        ({"k": ["blue", "x" * 41, "y" * 40]}, "blue", {"k": ["blue", "x" * 39 + "…", "y" * 40]}),
        (
            {"k": ["blue", *range(12)]},
            "blue",
            {"k": ["blue", *range(9), "… and 3 more"]},
        ),
        ({"k": "blue"}, "blue", None),
        ({"k": ["blue"]}, "*", None),
        ({"k": ["blue"]}, "['blue']", None),
    ],
)
@pytest.mark.asyncio
async def test_a_match_in_a_list_shows_the_whole_list(
    monkeypatch: pytest.MonkeyPatch,
    httpx_mock: HTTPXMock,
    stored: dict,
    asked: str,
    shown: dict | None,
) -> None:
    """So that "blue and nothing else" can be told from "blue among others"; a match by the value
    itself is as it was."""
    _set_env(monkeypatch)
    data = "https://provider.example/api/v3/oneprovider"
    httpx_mock.add_response(
        method="POST", url=f"{data}/lookup-file-id/%2Fmyspace", json={"fileId": "rootId"}
    )
    httpx_mock.add_response(
        method="GET",
        url=f"{data}/data/rootId/files",
        json={"files": [{"fileId": "f1", "path": "a.txt"}], "isLast": True, "nextPageToken": None},
    )
    httpx_mock.add_response(method="GET", url=f"{data}/data/f1/metadata/json", json=stored)
    result = await metadata.query_by_metadata("myspace", f"k={asked}")
    match = {"path": "/myspace/a.txt", "fileId": "f1", "matched_keys": ["k"]}
    assert result["matches"] == [match if shown is None else {**match, "values": shown}]
    assert "note" not in result


def test_matches_missing_key() -> None:
    ok, _ = metadata._matches({}, [("pipeline_stage", "raw")])
    assert ok is False


def test_matches_non_object_metadata() -> None:
    # JSON metadata can be set to a non-object (e.g. a string or list);
    # those don't have top-level keys, so they don't match.
    assert metadata._matches(None, [("k", "v")]) == (False, [])
    assert metadata._matches("a string", [("k", "v")]) == (False, [])
    assert metadata._matches([1, 2, 3], [("k", "v")]) == (False, [])


# ---------------------------------------------------------------------------
# query_by_metadata happy paths and bounds (mocked HTTP)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_by_metadata_returns_matches_with_matched_keys(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
) -> None:
    _set_env(monkeypatch)
    # Resolve /myspace -> file id (root dir)
    httpx_mock.add_response(
        method="POST",
        url="https://provider.example/api/v3/oneprovider/lookup-file-id/%2Fmyspace",
        json={"fileId": "rootId"},
    )
    # First (and only) page of files
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/rootId/files",
        json={
            "files": [
                {"fileId": "f1", "path": "/myspace/a.txt"},
                {"fileId": "f2", "path": "/myspace/b.txt"},
                {"fileId": "f3", "path": "/myspace/c.txt"},
            ],
            "isLast": True,
            "nextPageToken": None,
        },
    )
    # Per-file JSON metadata
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/f1/metadata/json",
        json={"pipeline_stage": "raw"},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/f2/metadata/json",
        json={"pipeline_stage": "anonymised"},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/f3/metadata/json",
        json={"pipeline_stage": "raw"},
    )

    result = await metadata.query_by_metadata("myspace", "pipeline_stage=raw")

    assert result["truncated"] is False
    assert result["files_visited"] == 3
    paths = {m["path"] for m in result["matches"]}
    assert paths == {"/myspace/a.txt", "/myspace/c.txt"}
    for match in result["matches"]:
        assert match["matched_keys"] == ["pipeline_stage"]


@pytest.mark.asyncio
async def test_query_by_metadata_truncates_at_max_results(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url="https://provider.example/api/v3/oneprovider/lookup-file-id/%2Fmyspace",
        json={"fileId": "rootId"},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/rootId/files",
        json={
            "files": [{"fileId": f"f{i}", "path": f"/myspace/{i}.txt"} for i in range(5)],
            "isLast": True,
            "nextPageToken": None,
        },
    )
    for i in range(5):
        httpx_mock.add_response(
            method="GET",
            url=f"https://provider.example/api/v3/oneprovider/data/f{i}/metadata/json",
            json={"reviewed": True},
            is_optional=True,  # not all 5 will be reached at max_results=2
        )

    result = await metadata.query_by_metadata("myspace", "reviewed=*", max_results=2)

    assert len(result["matches"]) == 2
    assert result["truncated"] is True


@pytest.mark.asyncio
async def test_query_by_metadata_skips_files_beyond_max_depth(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
) -> None:
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url="https://provider.example/api/v3/oneprovider/lookup-file-id/%2Fmyspace",
        json={"fileId": "rootId"},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/rootId/files",
        json={
            "files": [
                {"fileId": "shallow", "path": "/myspace/a.txt"},
                {"fileId": "deep", "path": "/myspace/d1/d2/d3/x.txt"},
            ],
            "isLast": True,
            "nextPageToken": None,
        },
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/shallow/metadata/json",
        json={"k": "v"},
    )
    # `deep` should NOT have its metadata fetched at max_depth=2
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/deep/metadata/json",
        json={"k": "v"},
        is_optional=True,
    )

    result = await metadata.query_by_metadata("myspace", "k=v", max_depth=2)

    assert {m["path"] for m in result["matches"]} == {"/myspace/a.txt"}


@pytest.mark.asyncio
async def test_query_by_metadata_handles_no_metadata_set(
    monkeypatch: pytest.MonkeyPatch, httpx_mock: HTTPXMock
) -> None:
    """A file without JSON metadata returns enodata; should not match
    and should not crash."""
    _set_env(monkeypatch)
    httpx_mock.add_response(
        method="POST",
        url="https://provider.example/api/v3/oneprovider/lookup-file-id/%2Fmyspace",
        json={"fileId": "rootId"},
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/rootId/files",
        json={
            "files": [{"fileId": "fno", "path": "/myspace/no_meta.txt"}],
            "isLast": True,
            "nextPageToken": None,
        },
    )
    httpx_mock.add_response(
        method="GET",
        url="https://provider.example/api/v3/oneprovider/data/fno/metadata/json",
        status_code=400,
        json={"error": {"id": "noData", "details": {"errno": "enodata"}}},
    )

    result = await metadata.query_by_metadata("myspace", "k=v")

    assert result["matches"] == []


@pytest.mark.asyncio
async def test_query_by_metadata_rejects_invalid_args(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_env(monkeypatch)
    with pytest.raises(ValueError, match=">= 1"):
        await metadata.query_by_metadata("s", "k=v", max_depth=0)
    with pytest.raises(ValueError, match=">= 1"):
        await metadata.query_by_metadata("s", "k=v", max_results=0)
    with pytest.raises(ValueError, match="non-empty"):
        await metadata.query_by_metadata("s", "")
