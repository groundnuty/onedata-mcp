"""What holds for every unit test."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import pytest

from onedata_mcp.api import graph_sync


@pytest.fixture(autouse=True)
def _graph_sync_stays_on_this_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    """No unit test dials out over Graph Sync (design/37). Its hosts are not httpx's, so
    `pytest_httpx` does not catch them: a rule that no storage matches would have the server try
    a real connection. Only a fake endpoint on 127.0.0.1 is reached; any other one is refused,
    which the server reads as "labels not known"."""
    real = graph_sync._Connect

    class LocalOnly(real):
        def __init__(self, uri: str, **kwargs: Any) -> None:
            if urlsplit(uri).hostname != "127.0.0.1":
                raise ConnectionRefusedError("a unit test does not dial out")
            super().__init__(uri, **kwargs)

    monkeypatch.setattr(graph_sync, "_Connect", LocalOnly)
