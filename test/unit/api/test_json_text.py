"""Metadata that is not JSON, as models gave it (M-209, design/66).

LFM3 sent `key=value` 68 times in two trials, once for every file, and got Onedata's bare
`badValueJSON` each time. Bielik left out the closing brace in four trials.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from onedata_mcp.api.json_text import read


@pytest.mark.parametrize("text", ['{"a": 1}', "[1, 2]", "5", '"batch=B-7"', "null", ' {"a": {}} '])
def test_json_is_passed_on_as_it_is(text: str) -> None:
    assert read(text) == (text, None)


@pytest.mark.parametrize(
    ("text", "meant"),
    [
        ("batch=B-7", {"batch": "B-7"}),
        ("batch = B-7", {"batch": "B-7"}),
        ("batch: B-7", {"batch": "B-7"}),
        ("batch=B-7, site=north hall", {"batch": "B-7", "site": "north hall"}),
        ("batch: B-7\nsite: north", {"batch": "B-7", "site": "north"}),
        ("taken=2026-01-05", {"taken": "2026-01-05"}),
        ("version=1.2.3", {"version": "1.2.3"}),
        ("size=5 GB", {"size": "5 GB"}),
        ("page: http://x.example/a", {"page": "http://x.example/a"}),
    ],
)
def test_pairs_with_one_reading_are_read_and_it_is_said(text: str, meant: dict[str, Any]) -> None:
    given, said = read(text)
    assert json.loads(given) == meant
    assert said == f"metadata was not JSON: it was read as {given}."


NOT_ONE = "Nothing was changed: metadata must be a JSON object, and {} is not one."


@pytest.mark.parametrize(
    ("text", "ways"),
    [
        # a number, true or false may be meant as such or as a text
        ("checked=true", ['{"checked": true}', '{"checked": "true"}']),
        ("runs=12", ['{"runs": 12}', '{"runs": "12"}']),
        (
            "runs: 12, batch: B-7",
            ['{"runs": 12, "batch": "B-7"}', '{"runs": "12", "batch": "B-7"}'],
        ),
        ("run=007", ['{"run": 7}', '{"run": "007"}']),
        ("gain=.5", ['{"gain": 0.5}', '{"gain": ".5"}']),
        ("shift=+5", ['{"shift": 5}', '{"shift": "+5"}']),
        ("done=yes", ['{"done": true}', '{"done": "yes"}']),
        # a value with a sign that may have another meaning
        ("command=limit=5", ['{"command": "limit=5"}']),
        ("said=a, b", ['{"said": "a, b"}']),
        ('batch="B-7"', ['{"batch": "B-7"}']),
        ("load=NaN", ['{"load": "NaN"}']),
        ("see: a: b", ['{"see": "a: b"}']),
        # an object without its braces
        ('"batch": "B-7"', ['{"batch": "B-7"}']),
    ],
)
def test_where_it_is_not_certain_the_form_is_shown(text: str, ways: list[str]) -> None:
    with pytest.raises(ValueError) as refused:
        read(text)
    said = str(refused.value)
    assert said.startswith(NOT_ONE.format(json.dumps(text)) + f" Give '{ways[0]}'")
    assert all(f"'{way}'" in said and isinstance(json.loads(way), dict) for way in ways)


@pytest.mark.parametrize(
    "text", ["batch=B-7 site=north", "batch=B-7; site=north", "a=1,a=2", "batch="]
)
def test_no_reading_is_offered_where_a_second_pair_may_begin(text: str) -> None:
    with pytest.raises(ValueError, match="Its form is") as refused:
        read(text)
    assert "north" not in str(refused.value).split("is not one.")[1]


def test_an_object_without_its_closing_brace_is_shown_closed_not_completed() -> None:
    with pytest.raises(ValueError) as refused:
        read('{"batch": "B-7"')
    assert str(refused.value) == (
        "Nothing was changed: metadata ends before its closing brace. If nothing else is missing, "
        """give '{"batch": "B-7"}'."""
    )


@pytest.mark.parametrize("text", ["{'batch': 'B-7'}", "{batch: B-7}", "[BATCH]", '{"a": 1,}'])
def test_broken_json_is_told_where_it_breaks(text: str) -> None:
    with pytest.raises(ValueError, match=r"is not valid JSON: .*line 1 column \d+"):
        read(text)


@pytest.mark.parametrize("text", ["seen by Ewa", "http://x.example/a", "key:value", r"C:\data"])
def test_a_text_that_is_no_pair_becomes_the_example(text: str) -> None:
    with pytest.raises(ValueError) as refused:
        read(text)
    example = str(refused.value).split("for example, '")[1].removesuffix("'.")
    assert json.loads(example) == {"note": text}


def test_a_long_text_is_cut_where_it_is_shown() -> None:
    with pytest.raises(ValueError) as refused:
        read("word " * 200)
    assert len(str(refused.value)) < 450
