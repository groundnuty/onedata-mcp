"""For tests that pin an error's words: without the file that the server puts before them (M-244,
which test/unit/modules/test_named_errors.py covers)."""

from __future__ import annotations

from typing import Any

from onedata_mcp.answers import _ONE_FILE


def unnamed(text: str, arguments: dict[str, Any]) -> str:
    given = next((v for k in _ONE_FILE if isinstance(v := arguments.get(k), str)), None)
    return text.removeprefix(f"{given}: ") if given else text
