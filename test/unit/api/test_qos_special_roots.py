"""A space's trash or archives root given to get_file_qos_summary (M-82).

Inkling, exploring in V3n (#4, #5), passed the `trashDirId` and `archivesDirId` of the space's
details to `get_file_qos_summary` four times and got Onedata's raw `400 notSupported`. The ids
are recorded from 25.0's answers (`test_file_ids.py`): `guid#trash_<space id>#<space id>` and
`guid#archives_root_<space id>#<space id>`. Such a refusal is now answered plainly; nothing
Onedata would answer is refused here first.
"""

from __future__ import annotations

import pytest
from pytest_httpx import HTTPXMock

from onedata_mcp.api import qos
from onedata_mcp.utils import OnedataApiError
from test.unit.object_ids import file_id

PROVIDER = "https://oneprovider.example/api/v3/oneprovider"
SPACE = "fa74a61eb7be50e4cadecb8c5d27367dcheeef"
TRASH = file_id(f"trash_{SPACE}", SPACE)
ARCHIVES = file_id(f"archives_root_{SPACE}", SPACE)
FILE = file_id("0cb444f249735948f20eaf93a2dfe54bch3e33", SPACE)
NOT_SUPPORTED = {"error": {"id": "notSupported", "description": "Operation not supported."}}


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ONEDATA_ONEZONE_HOST", "https://onezone.example")
    monkeypatch.setenv("ONEDATA_ONEZONE_TOKEN", "token-z")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_HOST", "https://oneprovider.example")
    monkeypatch.setenv("ONEDATA_ONEPROVIDER_TOKEN", "token-p")
    monkeypatch.setenv("ONEDATA_ALLOW_INSECURE_TLS", "false")


def _summary_answers(httpx_mock: HTTPXMock, fid: str, status: int, body: dict) -> None:
    httpx_mock.add_response(
        method="GET", url=f"{PROVIDER}/data/{fid}/qos/summary", status_code=status, json=body
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fid", "what"),
    [
        (TRASH, "the space's trash directory (its trashDirId)"),
        (ARCHIVES, "the space's archives root (its archivesDirId)"),
    ],
)
async def test_a_trash_or_archives_root_is_answered_plainly(
    httpx_mock: HTTPXMock, fid: str, what: str
) -> None:
    _summary_answers(httpx_mock, fid, 400, NOT_SUPPORTED)

    with pytest.raises(OnedataApiError) as caught:
        await qos.get_file_qos_summary(fid, copied_id=True)

    text = str(caught.value)
    assert text.startswith(f"This id is {what}, which has no QoS summary.")
    assert "/<space_name>/<path>" in text
    assert "notSupported" in text  # Onedata's own answer follows


@pytest.mark.asyncio
async def test_a_files_not_supported_is_passed_on_as_it_was(httpx_mock: HTTPXMock) -> None:
    _summary_answers(httpx_mock, FILE, 400, NOT_SUPPORTED)

    with pytest.raises(OnedataApiError) as caught:
        await qos.get_file_qos_summary(FILE, copied_id=True)

    assert "which has no QoS summary" not in str(caught.value)


@pytest.mark.asyncio
async def test_a_root_that_onedata_answers_is_answered(httpx_mock: HTTPXMock) -> None:
    """Nothing is refused before the request: an answer for the root is returned."""
    _summary_answers(httpx_mock, TRASH, 200, {"requirements": {}, "status": "fulfilled"})

    assert (await qos.get_file_qos_summary(TRASH, copied_id=True))["requirements"] == {}


@pytest.mark.asyncio
async def test_another_failure_of_a_root_is_passed_on_as_it_was(httpx_mock: HTTPXMock) -> None:
    _summary_answers(httpx_mock, TRASH, 403, {"error": {"id": "forbidden"}})

    with pytest.raises(OnedataApiError) as caught:
        await qos.get_file_qos_summary(TRASH, copied_id=True)

    assert "which has no QoS summary" not in str(caught.value)
