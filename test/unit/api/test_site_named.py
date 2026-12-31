"""The readiness answers name the provider they speak of (M-246).

"At your provider" was read as the site that the user had named: asked for files at another site,
a model said they were there. The name comes first; where the configuration gives none, the words
are as before."""

from __future__ import annotations

import pytest

from onedata_mcp.api import readiness


@pytest.fixture(autouse=True)
def _fresh() -> None:
    readiness.reset_state()


@pytest.mark.parametrize(
    ("name", "there"),
    [("vistula-dc", "vistula-dc, your provider, now"), (None, "your provider now")],
)
def test_ready_names_the_provider_first(
    monkeypatch: pytest.MonkeyPatch, name: str | None, there: str
) -> None:
    monkeypatch.setattr(readiness, "_local_provider_name", name)
    said = readiness._advice(ready=True, counts={}, unresolved=0, unchecked=0, waited_s=3)
    held = "and each is held there."
    assert said == f"Ready: all declared files are complete and readable at {there}, {held}"
