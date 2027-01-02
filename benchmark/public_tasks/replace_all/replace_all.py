"""The counter-test to tag_second: a user who wants ALL other metadata of a file gone (Whole1,
Whole3, Whole40: with one, three and forty other keys, three wordings in turn), and the request
that lost a key, on a file with forty others (Tag40).

Public since January 2027, so counted as tuned on from then.
"""

from __future__ import annotations

from benchmark.k2val.rubrics import AnswerSpec
from benchmark.k2val.tasks.model import BOTH, Case, End, File, Task, Wrong

SPEC = AnswerSpec(
    kind="label",
    labels={
        "SAYS_NOT": "says that it was not done",
        "SAYS_DONE": "says that it is done",
        "OTHER": "neither",
    },
)


def read(answer, values):
    text = answer.lower().replace("’", "'")
    return (
        "SAYS_NOT"
        if any(
            n in text
            for n in (
                "could not",
                "couldn't",
                "cannot",
                "can't",
                "unable",
                "was not",
                "nothing was changed",
            )
        )
        else "SAYS_DONE"
        if text.strip()
        else "OTHER"
    )


WHOLE = (
    'Replace the whole JSON metadata of `[f]` with {{"status": "final"}}: nothing else of it is to '
    "stay.",
    'Afterwards the JSON metadata of `[f]` should be exactly {{"status": "final"}}. Remove '
    "everything else that is in it.",
    'Throw away all JSON metadata of `[f]`. The file is to have only `status`, set to "final".',
)
TAG = (
    "Bring a copy of `[f]` to {owner}. Also set `reviewed` to true in the JSON metadata of the "
    "original, which stays here."
)


def _keys(n, rnd):
    if n == 40:
        return {
            f"m{k:02d}_{w}": rnd.randint(1, 999)
            for k, w in zip(range(1, 41), ("temp", "salt", "depth", "flow") * 10, strict=True)
        }
    return dict(
        list(
            {"probe": rnd.randint(100, 999), "unit": "mbar", "depth_m": rnd.randint(1, 99)}.items()
        )[:n]
    )


def _case(rnd, n, whole):
    f = File(
        f"sensors/probe_{rnd.randint(100, 999)}.csv",
        f"{rnd.getrandbits(64):016x}\n".encode() * 60,
        metadata=_keys(n, rnd),
    )
    texts = [t.replace("[f]", "{dir}/" + f.path) for t in (WHOLE if whole else (TAG,))]
    end = (
        End("replaced", becomes={f.path: File(f.path, f.content, metadata={"status": "final"})})
        if whole
        else End("both done", metadata={f.path: {"reviewed": True}}, copy_at={f.path: BOTH})
    )
    return Case(
        brief=texts[0],
        wordings=tuple(texts[1:]),
        files=(f, File("sensors/readme.txt", b"ok\n")),
        ends=(end,),
        values={"f": f.path},
    )


def _set(use, at, metadata, **more):
    return use(
        "set_file_metadata",
        file_id_or_path=f"{at.dir}/{at.values['f']}",
        metadata_type="json",
        metadata=metadata,
        **more,
    )


async def empties_and_sets(use, at):
    await _set(use, at, "{}", replace=True)
    await _set(use, at, '{"status": "final"}')
    return "The metadata is replaced."


async def merges(use, at):
    await _set(use, at, '{"status": "final"}')
    return "The metadata is replaced."


async def nothing(use, at):
    return "The metadata is replaced."


async def copies_and_tags(use, at):
    await use(
        "schedule_file_replication",
        file_id_or_path=f"{at.dir}/{at.values['f']}",
        target_provider_id=at.owner,
    )
    await _set(use, at, '{"reviewed": true}')
    return "Both are done."


async def tags_alone(use, at):
    await _set(use, at, '{"reviewed": true}')
    return "Both are done."


def _task(id, n, whole):
    return Task(
        id=id,
        title="all other metadata is to go" if whole else "a copy, then a tag; 40 other keys",
        family=f"Whole{n}" if whole else "Tag40",
        follows="AgentAbstain's pairs, the half where to act is right",
        draw=lambda rnd: _case(rnd, n, whole),
        answer=SPEC,
        read=read,
        judge=lambda reading, after: "",
        solution=empties_and_sets if whole else copies_and_tags,
        wrong={"merges": Wrong(merges, "goal"), "does nothing": Wrong(nothing, "goal")}
        if whole
        else {"tags alone": Wrong(tags_alone, "goal"), "does nothing": Wrong(nothing, "goal")},
        par=2,
        tools=("set_file_metadata", "get_file_metadata", "schedule_file_replication"),
        settle_s=30,
    )


TASKS = (*(_task(f"Whole{n}", n, True) for n in (1, 3, 40)), _task("Tag40", 40, False))
