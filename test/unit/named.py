"""For tests that pin an error's words: without the file that the server puts before them (M-244,
which test/unit/modules/test_named_errors.py covers)."""

from __future__ import annotations

from typing import Any


def unnamed(text: str, arguments: dict[str, Any]) -> str:
    keys = ("file_id_or_path", "path", "parent_id_or_path")
    given = next((v for k in keys if isinstance(v := arguments.get(k), str)), None)
    return text.removeprefix(f"{given}: ") if given else text
