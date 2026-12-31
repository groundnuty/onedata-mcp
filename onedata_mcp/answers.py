"""What several answers of one round have in common (M-239, M-243).

A model that asks about twenty files in one round has only the order of the answers to tell them
apart by. So an answer about one file begins with `file`: the path where it is known without another
request, else what the caller gave."""

from __future__ import annotations

from typing import Any


def about_file(file: str, answer: Any) -> Any:
    """`answer` with `file` first. What is no object is left as it is."""
    return {"file": file, **answer} if isinstance(answer, dict) else answer
