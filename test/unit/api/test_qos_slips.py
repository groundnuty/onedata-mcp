"""A provider's id copied with a few characters more or less (M-214), its name under a key of the
model's own (M-223), and the number of copies under another name, with its gate on and off (M-215);
design/67.

Of a slipped id the refusal listed the right ones, and LFM3 sent the same rule six times beside it.
Bielik made the call again until its tokens were used up in 3 of 4 simulated trials, and the call
shown here in 4 of 4."""

from __future__ import annotations

import pytest

from onedata_mcp.api import qos
from onedata_mcp.small_model_gates import GATES, GATES_ENV, written
from test.unit.api import test_qos_corrected_call as rules
from test.unit.api.test_qos_corrected_call import EITHER, NO, TODAY, A, B, Space, _answer

space, _env = rules.space, rules._env  # the fixtures of the corrected calls

SLIP = A[:21] + "cdc" + A[21:]  # as LFM3 copied one: three characters twice
NAMES = {"providerId=vistula-dc", "providerId=nordic-marine-dc"}
LABELS = {"country": ["DK", "PL"], "geo": ["EU"]}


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
        (f"providerId={SLIP} & country=EU", 2),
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


@pytest.mark.parametrize("copies", [1, 2])
@pytest.mark.parametrize("slips", [(SLIP, B), (B, SLIP), (SLIP, B[:-1])])
@pytest.mark.asyncio
async def test_both_providers_at_once_get_a_copy_at_each(
    space: Space, slips: tuple[str, str], copies: int
) -> None:
    """No storage belongs to two providers. With the right ids such a rule had its call already
    (M-127); with a slip LFM3 got the list of the ids alone, and sent it again."""
    first, second = slips
    answer = await _answer(f"providerId={first} & providerId={second}", replicas_num=copies)
    assert "was not copied exactly. A provider's name stands for its id. No storage bel" in answer
    text, _, end = answer.split('For a copy at each of the two, the call is: expression="')[
        1
    ].partition('"')
    assert (set(text.split(" | ")), end) == (NAMES, ", replicas_num=2.") and space.sent == []
    assert "were read as their ids" in await _answer(text, replicas_num=2)


@pytest.mark.asyncio
async def test_a_rule_with_another_mistake_gets_no_call_only_how_the_provider_is_written(
    space: Space,
) -> None:
    """LFM3's: no storage carries `country=EU`, and it is not left out for the caller."""
    answer = await _answer(f"providerId={SLIP} & country=EU", replicas_num=1)
    assert answer.endswith(
        " The id of vistula-dc was not copied exactly. A provider's name stands for its id: "
        "providerId=vistula-dc."
    )
    assert "call is" not in answer and space.sent == []


@pytest.mark.parametrize("joined", ["&", "|"])
@pytest.mark.asyncio
async def test_two_providers_of_one_name_are_called_by_their_ids(
    space: Space, monkeypatch: pytest.MonkeyPatch, joined: str
) -> None:
    async def same(*_: object) -> list[tuple[str | None, str]]:
        return [("dc", A), ("dc", B)]

    monkeypatch.setattr(qos, "_providers_of_space", same)
    answer = await _answer(f"providerId={SLIP} {joined} providerId={B}", replicas_num=2)
    assert "The id of dc was not copied exactly. " in answer
    assert answer.endswith(f'he call is: expression="{EITHER}", replicas_num=2.')


# --- a provider's name under a key of the model's own (M-223) -------------------------------------

NOT_THAT_KEY = "A provider is given as providerId, not providerName. A provider's name stands"


@pytest.mark.parametrize("copies", [1, 2])
@pytest.mark.asyncio
async def test_two_providers_named_under_another_key_get_a_copy_at_each(
    space: Space, copies: int
) -> None:
    """LFM3 sent this five times beside a refusal that listed the labels."""
    rule = "providerName=vistula-dc & providerName=nordic-marine-dc"
    answer = await _answer(rule, replicas_num=copies)
    assert answer.startswith(f"{NO[:-2]}: its expression matches 0 storages")
    assert f"{NOT_THAT_KEY} for its id. No storage belongs to two providers" in answer
    text, _, end = answer.split('the call is: expression="')[1].partition('"')
    assert (set(text.split(" | ")), end) == (NAMES, ", replicas_num=2.") and space.sent == []
    assert "The labels" not in answer


@pytest.mark.parametrize(
    ("rule", "copies", "shown"),
    [
        ("providerName=vistula-dc", 1, "providerId=vistula-dc"),
        ("provider_name = vistula-dc & geo=EU", 1, "providerId=vistula-dc & geo=EU"),
        (
            "providerName=vistula-dc | providerName=nordic-marine-dc",
            2,
            "providerId=vistula-dc | providerId=nordic-marine-dc",
        ),
    ],
)
@pytest.mark.asyncio
async def test_a_provider_named_under_another_key_gets_the_call(
    space: Space, rule: str, copies: int, shown: str
) -> None:
    answer = await _answer(rule, replicas_num=copies)
    assert answer.endswith(
        f'stands for its id, so the call is: expression="{shown}", replicas_num={copies}.'
    )
    assert space.sent == []


@pytest.mark.parametrize(
    ("rule", "copies"),
    [
        ("providerName=somewhere", 1),  # no provider of the space
        ("providerName=vistula-dc & providerName=somewhere", 2),
        ("providerName=vistula-dc", 2),  # one storage there
        ("providerName=vistula-dc & country=EU", 1),  # another mistake beside it
        ("myproviderName=vistula-dc", 1),
    ],
)
@pytest.mark.asyncio
async def test_no_such_call_where_it_is_not_certain(space: Space, rule: str, copies: int) -> None:
    answer = await _answer(rule, replicas_num=copies)
    assert "providerId" not in answer and "call is" not in answer and space.sent == []


@pytest.mark.parametrize(("value", "made"), [("vistula-dc", False), ("east", True)])
@pytest.mark.asyncio
async def test_a_label_of_that_name_stays_a_label(
    space: Space, monkeypatch: pytest.MonkeyPatch, value: str, made: bool
) -> None:
    async def carried(*_: object) -> dict[str, list[str]]:
        return {"providerName": ["east"]}

    monkeypatch.setattr(qos, "_space_labels", carried)
    space.storages = ((A, {"providerName=east"}), (B, set()))
    answer = await _answer(f"providerName={value}", replicas_num=1)
    assert "not providerName" not in answer
    assert space.sent == ([("providerName=east", 1)] if made else [])


# --- the number of copies, under another name (M-215), with the gate CorrectCopyCount -------------

COUNTED = "CorrectCopyCount"


@pytest.fixture(params=[(COUNTED,), tuple(GATES)], ids=["its gate", "every gate"])
def gate(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """On, alone and with all the others: they do not change its answer."""
    monkeypatch.setenv(GATES_ENV, written(request.param))


@pytest.fixture
def labels(space: Space, monkeypatch: pytest.MonkeyPatch) -> Space:
    async def carried(*_: object) -> dict[str, list[str]]:
        return LABELS

    monkeypatch.setattr(qos, "_space_labels", carried)
    return space


@pytest.mark.parametrize("on", [(), tuple(set(GATES) - {COUNTED})], ids=["none", "the others"])
@pytest.mark.parametrize("expression", ["providerCount>=2 & geo='EU'", "storage='ssd' & copies>=2"])
@pytest.mark.asyncio
async def test_with_the_gate_off_the_operators_are_named(
    labels: Space, monkeypatch: pytest.MonkeyPatch, on: tuple[str, ...], expression: str
) -> None:
    """Ministral, shown the corrected call twice, repeated its own rule."""
    monkeypatch.setenv(GATES_ENV, written(on))
    assert await _answer(expression, replicas_num=2) == TODAY


@pytest.mark.usefixtures("gate")
@pytest.mark.parametrize(
    "count", ["providerCount>=2", "replicates_num >= 2", "num_copies>=2", "copies >= 2"]
)
@pytest.mark.asyncio
async def test_the_number_of_copies_under_another_name_is_taken_out(
    labels: Space, count: str
) -> None:
    for expression in (f"{count} & geo='EU'", f"geo=EU & {count}"):
        answer = await _answer(expression, replicas_num=2)
        assert answer.startswith(f"{NO}The number of copies is replicas_num, an input of this tool")
        assert answer.endswith('the call is: expression="geo=EU", replicas_num=2.')


@pytest.mark.usefixtures("gate")
@pytest.mark.asyncio
async def test_what_is_left_of_it_is_no_label_so_the_labels_are_named(labels: Space) -> None:
    answer = await _answer("storage='ssd' & copies>=2", replicas_num=2)
    assert "country=DK, country=PL, geo=EU" in answer and "the call is" not in answer


@pytest.mark.usefixtures("gate")
@pytest.mark.asyncio
async def test_a_rule_that_onedata_reads_is_not_taken_for_a_count(labels: Space) -> None:
    """`copies` may be a label's key."""
    labels.storages = ((A, {"copies=2"}), (B, {"copies=2"}))
    assert "replicas_num" not in await _answer("copies=2", replicas_num=2)
    assert labels.sent == [("copies=2", 2)]


@pytest.mark.usefixtures("gate")
@pytest.mark.asyncio
async def test_without_a_count_the_operators_are_named_as_before(space: Space) -> None:
    assert await _answer("geo~EU", replicas_num=2) == TODAY
