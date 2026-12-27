"""A provider's id copied with a few characters more or less (M-214, design/67).

The refusal listed the right ids, and LFM3 sent the same rule six times beside it. Bielik made the
call again until its tokens were used up in 3 of 4 simulated trials, and the call shown here in 4 of
4."""

from __future__ import annotations

import pytest

from onedata_mcp.api import qos
from test.unit.api import test_qos_corrected_call as rules
from test.unit.api.test_qos_corrected_call import EITHER, NO, A, B, Space, _answer

space, _env = rules.space, rules._env  # the fixtures of the corrected calls

SLIP = A[:21] + "cdc" + A[21:]  # as LFM3 copied one: three characters twice
NAMES = {"providerId=vistula-dc", "providerId=nordic-marine-dc"}


def _says(who: str) -> str:
    return (
        f" The id of {who} was not copied exactly. A provider's name stands for its id, so the "
        "call is: "
    )


@pytest.mark.parametrize(
    ("expression", "who"),
    [
        (f"providerId={SLIP} | providerId={B}", "vistula-dc"),
        (f"providerId={B} | providerId={A[:32]}", "vistula-dc"),  # without its ending
        (f"providerId={B} | providerId={A[:16]}", "vistula-dc"),
        (f"providerId={SLIP} | providerId={B[:-1]}", "vistula-dc and nordic-marine-dc"),
        (f"providerId={SLIP} OR providerId={B}", "vistula-dc"),  # both mistakes at once
    ],
)
@pytest.mark.asyncio
async def test_an_id_with_a_slip_gets_the_call_by_the_providers_names(
    space: Space, expression: str, who: str
) -> None:
    answer = await _answer(expression, replicas_num=2)
    assert answer.startswith(NO) and _says(who) in answer
    text, _, copies = answer.split('the call is: expression="')[1].partition('"')
    assert (set(text.split(" | ")), copies) == (NAMES, ", replicas_num=2.")
    assert space.sent == []  # shown, not made; and what is shown is taken
    assert "were read as their ids" in await _answer(text, replicas_num=2)
    assert set(space.sent[0][0].split(" | ")) == set(EITHER.split(" | "))


@pytest.mark.asyncio
async def test_one_copy_at_the_provider_whose_id_has_the_slip(space: Space) -> None:
    answer = await _answer(f"providerId={SLIP}", replicas_num=1)
    assert answer.endswith(
        _says("vistula-dc") + 'expression="providerId=vistula-dc", replicas_num=1.'
    )


@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        (f"providerId={A[:21]}xxxxx{A[21:]}", 1),  # five off
        (f"providerId={A[:15]}", 1),  # too little of it
        ("providerId=2f91d089af9fe8ba5205b45cdeb0910fch31bf", 1),  # another space's provider
        (f"providerId={SLIP}", 2),  # one storage there: it could not be met
        (f"anyStorage \\ providerId={SLIP}", 1),  # it keeps a site out
        (f"providerId={SLIP} | providerId=somewhere", 2),  # the other is not known
    ],
)
@pytest.mark.asyncio
async def test_no_call_where_the_id_or_the_rule_is_not_certain(
    space: Space, expression: str, copies: int
) -> None:
    answer = await _answer(expression, replicas_num=copies)
    assert "not copied exactly" not in answer and space.sent == []
    assert "The providers that support the file's space are" in answer


@pytest.mark.asyncio
async def test_two_providers_of_one_name_are_called_by_their_ids(
    space: Space, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def same(*_: object) -> list[tuple[str | None, str]]:
        return [("dc", A), ("dc", B)]

    monkeypatch.setattr(qos, "_providers_of_space", same)
    answer = await _answer(f"providerId={SLIP} | providerId={B}", replicas_num=2)
    assert answer.endswith(
        f'The id of dc was not copied exactly. The call is: expression="{EITHER}", replicas_num=2.'
    )
