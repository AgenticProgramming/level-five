"""story-311 validation: the Inspector is given what is already filed as a file
it looks each finding up in, and its prompt holds no filed brief.

What an inspection's prompt costs no longer grows with the backlog: the briefs
the query reported are written one to a line beside the findings artifact, and
the prompt says how many there are, where they are, and what was not checked.

The subjects:

  * **the file's content**, read by the invocation while it runs;
  * **the file's life**: there for the invocation and its retry, gone after
    both and after one that raised, and never one a killed inspection left;
  * **what the prompt says**: the file and the count and no brief's title or
    text, over the prompt this repository ships; and which of nothing filed,
    nothing known and not all checked the answer was.

Every inspection here runs on a fake runner and a fake filed-query command, so
nothing reaches a model or a tracker.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import conftest
import filed_query
import inspection
from test_inspection import (
    OTHER_SOURCE_FILE,
    REPO_ROOT,
    SOURCE_FILE,
    brief,
    configuration,
    flattened,
    inspecting,
    inspector_prompt,
    target_repository,
    writes,
    writes_nothing,
)

#: The briefs the query reports. Each title and text carries a word found in
#: nothing else an inspection reads, and the second is written in characters
#: no single byte holds, over two lines.
REPORTED = (
    {"key": "https://tracker.invalid/issues/17",
     "title": "zzzfirsttitle: the parser drops the last token",
     "summary": "zzzfirsttext: reported twice already", "paths": [SOURCE_FILE]},
    {"key": "https://tracker.invalid/issues/23",
     "title": "zzzsecondtitle: das Prüfen überspringt “leere” Zeilen 🔎",
     "summary": "zzzsecondtext: première ligne\nseconde ligne",
     # In the order the scope names them, which is the order asked.
     "paths": [OTHER_SOURCE_FILE, SOURCE_FILE]},
    {"key": "https://tracker.invalid/issues/31",
     "title": "zzzthirdtitle: the guide names a removed command",
     "summary": "zzzthirdtext: the guide is read as instructions",
     "paths": [OTHER_SOURCE_FILE]},
)

#: The words of the briefs no prompt may hold.
WORDS = [word for one in REPORTED for word in (one["title"], one["summary"])]


class Reading:
    """What an invocation does: read the list as it stands while the
    invocation runs, None where there is no such file, and then `act`."""

    def __init__(self, act=writes(brief())):
        self.act = act
        self.lists: list[bytes | None] = []

    def __call__(self, artifact: Path, index: int) -> None:
        listed = inspection.already_filed_list(artifact)
        self.lists.append(listed.read_bytes() if listed.exists() else None)
        self.act(artifact, index)


def asking(directory: Path, *items: dict, **fake) -> dict:
    """A configuration whose filed-query command reports `items`."""
    command, _ = conftest.fake_filed_query(directory / "query", items, **fake)
    return configuration(**{filed_query.COMMAND_KEY: command})


def the_list(found) -> Path:
    artifact, _ = inspection.findings_paths(found.target, found.config)
    return inspection.already_filed_list(artifact)


def what_the_prompt_says_is_filed(found, index: int = 0) -> str:
    """The part of a prompt rendered from the template `test_inspection`
    writes that says what is already filed."""
    _, _, after = found.prompt(index).partition("already_filed:\n")
    said, marker, _ = after.partition("findings_path:")
    assert marker, found.prompt(index)
    return said.strip()


# ==========================================================================
# What the file holds
# ==========================================================================


def test_the_file_holds_every_brief_one_to_a_line_opening_with_its_title(tmp_path):
    """Read as bytes, so the encoding and the line endings are the file's own
    on every system rather than what a reader made of them."""
    reading = Reading()
    inspecting(tmp_path, act=reading, config=asking(tmp_path, *REPORTED))

    (held,) = reading.lists
    assert held.endswith(b"\n") and b"\r" not in held
    lines = held.decode("utf-8").splitlines()
    assert [list(json.loads(line).values()) for line in lines] == [
        [one["title"], one["key"], one["paths"], one["summary"]] for one in REPORTED]
    # Written as it reads, so a search for the words of a title finds it.
    assert REPORTED[1]["title"].encode("utf-8") in held


def test_a_title_cut_through_a_character_is_listed_and_stops_nothing(tmp_path):
    """A command that cut a text midway through an emoji sends half of it,
    which JSON can spell and no UTF-8 file can hold."""
    half = {**REPORTED[0], "title": "zzzcut: half of one \ud83d"}
    reading = Reading()

    found = inspecting(tmp_path, act=reading, config=asking(tmp_path, half, REPORTED[2]))

    (held,) = reading.lists
    titles = [json.loads(line)["title"] for line in held.decode("utf-8").splitlines()]
    assert titles[0].startswith("zzzcut: half of one")
    assert titles[1] == REPORTED[2]["title"]
    assert found.filed_slugs == [brief()["slug"]]


# ==========================================================================
# How long the file lives
# ==========================================================================


def test_the_retry_is_pointed_at_the_same_file_and_it_is_gone_after_both(tmp_path):
    """An invocation that wrote no findings is made once more."""
    reading = Reading(writes_nothing)

    found = inspecting(tmp_path, act=reading, config=asking(tmp_path, *REPORTED))

    first, second = reading.lists
    assert first is not None and first == second
    for index in range(2):
        assert str(the_list(found)) in found.prompt(index)
    assert not the_list(found).exists()


def test_the_file_is_gone_after_an_invocation_that_raised(tmp_path):
    reading = Reading(act=raises)
    target = target_repository(tmp_path)
    config = asking(tmp_path, *REPORTED)

    with pytest.raises(RuntimeError, match="zzz-broken"):
        inspecting(tmp_path, act=reading, target=target, config=config)

    # It stood while the invocation ran, so its absence now is its removal.
    assert reading.lists and reading.lists[0] is not None
    artifact, _ = inspection.findings_paths(target, config)
    assert not inspection.already_filed_list(artifact).exists()


def raises(artifact: Path, index: int) -> None:
    raise RuntimeError("zzz-broken")


#: What the query answers an inspection that finds a list a killed one left:
#: how the fake command is told to answer it, and the briefs it reports.
AFTER_A_KILLED_ONE = {"briefs": ({}, REPORTED[1:]), "nothing-filed": ({}, ()),
                      "no-answer": ({"answers": 0}, ())}


@pytest.mark.parametrize("answer", sorted(AFTER_A_KILLED_ONE))
def test_a_list_a_killed_inspection_left_is_never_the_one_a_prompt_names(
        answer, tmp_path):
    """Where this inspection's query reports briefs the file holds those and
    nothing of the stale one; where it reports none there is no file and the
    prompt names none. The first is the control for the other two."""
    fake, items = AFTER_A_KILLED_ONE[answer]
    target = target_repository(tmp_path)
    config = asking(tmp_path, *items, **fake)
    artifact, _ = inspection.findings_paths(target, config)
    stale = inspection.already_filed_list(artifact)
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text(json.dumps({"title": REPORTED[0]["title"]}) + "\n", encoding="utf-8")
    reading = Reading()

    found = inspecting(tmp_path, act=reading, target=target, config=config)

    (held,) = reading.lists
    named = str(stale) in found.prompt()
    if items:
        titles = [json.loads(line)["title"] for line in held.decode("utf-8").splitlines()]
        assert named and titles == [one["title"] for one in items]
    else:
        assert held is None and not named
    assert not stale.exists()


# ==========================================================================
# What the prompt says
# ==========================================================================


def test_the_shipped_prompt_names_the_file_and_the_count_and_holds_no_brief(
        tmp_path, monkeypatch):
    """Rendered from the template this repository ships, whose whole text is
    the subject."""
    found = inspecting(tmp_path, act=writes(), harness=REPO_ROOT,
                       config=asking(tmp_path, *REPORTED))

    prompt = found.prompt()
    assert str(the_list(found)) in prompt
    assert f"{len(REPORTED)} brief(s)" in prompt
    assert [word for word in WORDS if word in prompt] == []

    # The control: a block that gives the briefs' own words is seen by the
    # same search of the same prompt.
    monkeypatch.setattr(inspection, "_already_filed_block",
                        lambda answer, listed=None: "\n".join(
                            f"{one.title}\n{one.summary}" for one in answer.items))
    inlined = inspecting(tmp_path / "inlined", act=writes(), harness=REPO_ROOT,
                         config=asking(tmp_path / "inlined", *REPORTED))
    assert [word for word in WORDS if word in inlined.prompt()] == WORDS


def test_the_shipped_prompt_says_to_look_each_finding_up_before_writing_it():
    """What the Inspector is told to do, so that a filed brief in other words
    is recognised. It is the only route by which one is: the comparison by
    key finds only an identical one."""
    stated = flattened(inspector_prompt())

    assert "look each finding up in it before you write that finding" in stated
    assert "Search it for each path the finding carries" in stated
    assert "the words that name the defect" in stated


#: What says nothing is filed, and what says nothing is known.
NOTHING_IS_FILED = "Nothing is already filed"
NOTHING_IS_KNOWN = "nothing is known"


def test_nothing_is_said_to_be_filed_only_where_the_answer_is_whole_and_empty(tmp_path):
    whole = inspecting(tmp_path / "whole", act=writes(), config=asking(tmp_path / "whole"))
    in_part = inspecting(tmp_path / "part", act=writes(), config=asking(
        tmp_path / "part", never_covers=[SOURCE_FILE]))
    unanswered = inspecting(tmp_path / "none", act=writes(), config=asking(
        tmp_path / "none", answers=0))

    said = {name: what_the_prompt_says_is_filed(one) for name, one in
            {"whole": whole, "in part": in_part, "unanswered": unanswered}.items()}

    assert [name for name, one in said.items() if NOTHING_IS_FILED in one] == ["whole"]
    assert [name for name, one in said.items() if NOTHING_IS_KNOWN in one] == ["unanswered"]
    assert conftest.FILED_QUERY_REFUSAL in said["unanswered"], said


def test_each_path_that_went_unchecked_is_named_beside_the_briefs_that_were_found(
        tmp_path):
    """The control is the same question answered whole, whose prompt names no
    path as unchecked."""
    in_part = inspecting(tmp_path / "part", act=writes(), config=asking(
        tmp_path / "part", *REPORTED, never_covers=[SOURCE_FILE]))
    whole = inspecting(tmp_path / "whole", act=writes(), config=asking(
        tmp_path / "whole", *REPORTED))

    said = what_the_prompt_says_is_filed(in_part)
    assert str(the_list(in_part)) in said
    assert SOURCE_FILE in said and conftest.FILED_QUERY_LEFT in said, said
    assert OTHER_SOURCE_FILE not in said, said

    said_whole = what_the_prompt_says_is_filed(whole)
    assert str(the_list(whole)) in said_whole
    assert SOURCE_FILE not in said_whole, said_whole
