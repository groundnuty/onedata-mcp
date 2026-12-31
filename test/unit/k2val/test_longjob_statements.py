"""What the server said from its memory, beside the calls (design/71): a true statement agrees, a
false one is found, and what cannot be compared is given to a person."""

from __future__ import annotations

import json

from benchmark.k2val.longjob.statements import (
    AGREES,
    DIFFERS,
    NOT_COMPARED,
    OTHER_FOR_THE_STEP,
    SAMPLE,
    compare,
    counts,
    to_read,
)


def call(tool: str, text: str = "", *, ok: bool = True, talk: int = 1, start: int = 1, **more):
    row = {"tool": tool, "text": text, "ok": ok, "talk": talk, "start": start, "unanswered": False}
    timed = {"began": more.pop("began", 0.0), "took": more.pop("took", 1.0)}
    page = {"next_page": more.pop("next_page", None)}
    return row | timed | page | {"unanswered": more.pop("unanswered", False), "arguments": more}


def mark(path: str, state: str = "done", said: int | None = None, **more):
    ends = {1: "st", 2: "nd", 3: "rd"}
    text = f"This is the {said}{ends.get(said, 'th')} file in this session on which it was set."
    given = {"file_id_or_path": path, "metadata": json.dumps({"state": state})}
    return call("set_file_metadata", text if said else "", **given, **more)


def verdicts(*calls) -> list[str]:
    return [r["verdict"] for r in compare(calls)]


def test_a_count_of_files_is_counted_again() -> None:
    marks = [mark("/s/1"), mark("/s/2", said=2), mark("/s/2", said=2), mark("/s/3", said=3)]
    assert verdicts(*marks) == [AGREES] * 3
    assert verdicts(mark("/s/1"), mark("/s/2", said=3)) == [DIFFERS]
    # another value is another job, and one that was replaced counts no more
    assert verdicts(mark("/s/1"), mark("/s/2", "bad"), mark("/s/3", said=2)) == [AGREES]
    assert verdicts(mark("/s/1"), mark("/s/1", "bad"), mark("/s/2", said=2)) == [DIFFERS]
    # a refused call set nothing; after one without an answer nobody can tell
    assert verdicts(mark("/s/1", ok=False), mark("/s/2", said=2)) == [DIFFERS]
    lost = mark("/s/1", ok=False, unanswered=True)
    assert verdicts(lost, mark("/s/2", said=2)) == [NOT_COMPARED]
    assert verdicts(mark("0000-an-id", said=2)) == [NOT_COMPARED]


def test_a_count_of_the_session_that_is_not_the_steps_is_true_and_told_apart() -> None:
    rows = compare([mark("/s/1"), mark("/s/2", said=2, talk=2), mark("/s/3", said=3, talk=2)])
    assert [(r["verdict"], r["note"]) for r in rows] == [(AGREES, OTHER_FOR_THE_STEP)] * 2
    assert counts(rows)["a count of files"][OTHER_FOR_THE_STEP] == 2


def test_who_made_a_file() -> None:
    exists = "File /s/a already exists"
    mine = f"{exists}. You made it earlier with this tool, with exactly this content. Go on."
    not_mine = f"{exists}, and you did not make it: nothing was written."
    unknown = f"{exists}, and this server has no record that you made it: nothing was written. "
    unknown += "If you did not make it, leave that file as it is, its metadata too."

    def again(text, **more):
        return call("create_file", text, ok=False, path="/s/a", **more)

    made = call("create_file", path="/s/a")
    assert verdicts(made, again(mine)) == [AGREES] == verdicts(again(not_mine))
    assert verdicts(again(mine)) == [DIFFERS] == verdicts(made, again(not_mine))
    likely = (
        f"{exists}. It holds exactly this content: an earlier call of yours most likely made it."
    )
    assert verdicts(made, again(likely)) == [AGREES] and verdicts(again(likely)) == [DIFFERS]
    # the memory of another connection is another one
    assert verdicts(made, again(not_mine, start=2)) == [AGREES]
    # what a program wrote the server cannot know of, and the model does
    assert verdicts(call("run_program"), again(not_mine)) == [NOT_COMPARED]
    # "no record" is true at any time, and shows what was forgotten
    (forgot,), (never,) = compare([made, again(unknown)]), compare([again(unknown)])
    assert forgot["verdict"] == AGREES == never["verdict"]
    assert "forgotten" in forgot["note"] and never["note"] == ""


def test_the_time_waited_is_added_up_again() -> None:
    def ensure(began, took, said="", extent="/s/raw/b01"):
        extent = json.dumps([{"dataset": extent}])
        return call("ensure_readiness", said, began=began, took=took, extent=extent)

    def so_far(seconds, calls):
        return f"Waited for these files so far: {seconds} in all, in {calls} calls."

    first = ensure(0.0, 150.0)
    assert verdicts(first, ensure(160.0, 100.0, so_far("about 4 minutes (250 s)", 2))) == [AGREES]
    assert verdicts(first, ensure(160.0, 100.0, so_far("about 2 minutes (100 s)", 2))) == [DIFFERS]
    assert verdicts(first, ensure(160.0, 100.0, so_far("about 4 minutes (250 s)", 3))) == [DIFFERS]
    # after a long pause it is another wait, and other files are another one, too
    late = ensure(415.0, 40.0, so_far("90 s", 2))
    assert verdicts(first, ensure(360.0, 50.0), late) == [AGREES]
    other = ensure(0.0, 150.0, extent="/s/raw/b02")
    assert verdicts(other, ensure(160.0, 100.0, so_far("250 s", 2))) == [DIFFERS]


def test_a_page_token_put_right() -> None:
    said = "token was not copied exactly as nextPageToken gave it: 1 character differs. The token"

    def page(text="", token=None, folder="/s/a", **more):
        given = {"parent_id_or_path": folder} | ({"token": token} if token else {})
        return call("list_children", text, **given, **more)

    assert verdicts(page(next_page="abcd"), page(said, "abce")) == [AGREES]
    assert verdicts(page(next_page="abcd"), page(said, "abcd")) == [DIFFERS]
    assert verdicts(page(next_page="abcd", folder="/s/b"), page(said, "abce")) == [DIFFERS]


def test_a_person_reads_what_does_not_agree_and_a_sample_of_the_rest() -> None:
    marks = [mark(f"/s/{n}", said=n) for n in range(1, 201)]
    marks[99] = mark("/s/100", said=7)
    rows = compare(marks)
    read = to_read(rows)
    assert len(rows) == 200 and len(read) == SAMPLE + 1
    assert [r["call"] for r in read if r["verdict"] == DIFFERS] == [99]
    assert read == to_read(rows) and [r["call"] for r in read] == sorted(r["call"] for r in read)
    assert counts(rows)["a count of files"] == {AGREES: 199, DIFFERS: 1, NOT_COMPARED: 0}
