"""A key put before a whole label, `storageId=geo=EU` (M-170, design/60). Gemma E4B was told of the
operators, which were not the mistake, and answered "done"."""

from __future__ import annotations

import pytest

from onedata_mcp.api import qos
from test.unit.api import test_qos_corrected_call as corrected
from test.unit.api.test_qos_corrected_call import NO, OPERATORS, A, Space, _answer, _call

_env = corrected._env
space = corrected.space
labelled = corrected.labelled

UNREADABLE = f"{NO}Onedata cannot read this QoS expression: "


def _itself(keys: str) -> str:
    return f"a label is written by itself, without {keys} before it."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "keys", "rule", "copies"),
    [
        ("storageId=geo=EU", "storageId=", "geo=EU", 2),
        ("providerId=geo=EU", "providerId=", "geo=EU", 2),
        ("label=geo=EU", "label=", "geo=EU", 2),
        ("qos = geo = EU", "qos=", "geo=EU", 2),
        ('storageId="geo=EU"', "storageId=", "geo=EU", 2),
        ("label='geo=EU'", "label=", "geo=EU", 2),
        ("storageId=country=PL", "storageId=", "country=PL", 1),  # nothing is guessed
        ("(storageId=geo=EU)", "storageId=", "(geo=EU)", 2),
        ("label=country=PL | label=country=DK", "label=", "country=PL | country=DK", 2),
        (
            "storageId=country=PL | label=country=DK",
            "storageId= or label=",
            "country=PL | country=DK",
            2,
        ),
        ("geo=EU \\ storageId=country=PL", "storageId=", "geo=EU \\ country=PL", 1),
    ],
)
async def test_a_label_is_written_by_itself(
    labelled: Space, expression: str, keys: str, rule: str, copies: int
) -> None:
    answer = await _answer(expression, replicas_num=copies)
    assert answer == f"{UNREADABLE}{_itself(keys)}{_call(rule, copies)}"
    assert labelled.sent == []


@pytest.mark.asyncio
async def test_the_key_is_named_with_the_other_mistakes(labelled: Space) -> None:
    answer = await _answer(f"storageId=geo=EU AND providerId={A}", replicas_num=1)
    rule = f"geo=EU & providerId={A}"
    assert answer == f"{UNREADABLE}{OPERATORS}, and {_itself('storageId=')}{_call(rule, 1)}"

    answer = await _answer("replicas_num=2 & storageId=geo=EU")
    assert answer == (
        f"{UNREADABLE}{qos._REPLICAS_IS_AN_INPUT}, and {_itself('storageId=')}{_call('geo=EU')}"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("expression", "copies"),
    [
        ("country=geo=EU", 2),  # the key in front may be a label itself
        ("storageId=geo=US", 2),  # the rest is no label of the space
        ("storageId=country=PL", 2),  # it is, and one storage has it
        ("storageId=geo==EU", 2),
        ("storageId=geo=EU=2", 2),
        ("storageId=geo=EU country=PL", 1),
    ],
)
async def test_what_is_not_certain_is_refused_as_before(
    labelled: Space, expression: str, copies: int
) -> None:
    assert await _answer(expression, replicas_num=copies) == qos.INVALID_EXPRESSION


@pytest.mark.asyncio
async def test_without_labels_the_refusals_are_as_before(space: Space) -> None:
    assert await _answer("storageId=geo=EU", replicas_num=2) == qos.INVALID_EXPRESSION
    answer = await _answer("providerId=geo=EU", replicas_num=2)
    assert answer.startswith(f"{NO}'geo' is neither the id nor the name of a provider")


@pytest.mark.asyncio
async def test_the_apis_other_callers_get_onedatas_own_answer(labelled: Space) -> None:
    with pytest.raises(qos.OnedataApiError, match="status=400"):
        await qos.add_qos_requirement(corrected.FILE_ID, "storageId=geo=EU", 2)
    assert labelled.asked == ["POST /qos_requirements"]


@pytest.mark.asyncio
async def test_a_condition_that_no_label_meets_is_not_offered_to_be_dropped(
    labelled: Space,
) -> None:
    """M-171, rejected: told that `geo=EU` can be met without `type=ssd`, Bielik made that rule for
    a user who had asked for SSD, and said nothing of it."""
    answer = await _answer("type=ssd & geo=EU", replicas_num=2)
    assert answer == (
        f"{NO[:-2]}: its expression matches 0 storages of the space, and it asks for 2 copies. No "
        "storage of the space carries type=ssd. The labels its storages carry, as their "
        "administrators set them: country=DK, country=PL, geo=EU, tier=1."
    )
