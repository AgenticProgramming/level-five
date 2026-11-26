"""story-225 validation: an empty answer at the approval asks it again.

Pressing Enter at the approval question used to reject the plan, while the
very next question, the offer to run it, read Enter as yes. What is validated
here is that an empty or whitespace-only answer asks the approval again at
both places it is asked — at the end of planning and when a story whose plan
was left unapproved is run — and, since story-262 put a numbered menu in place
of the question and the offer, that only an approving number approves, an
answer naming no choice on offer asks again, the end of input chooses nothing
without asking again, and a stream that is not a terminal is never read.

The reader is driven directly against a stream this module scripts, because
it is a function over a stream, its prompt and the answers on offer; the
stream claims to be a terminal, answers with a finite list of lines and fails
the test on a read past the last one. Both places are then driven end to end,
through the real `scripts/l5-plan` and `scripts/l5-run` at a terminal — a pty
on macOS and Linux, `conftest.run_at_a_terminal`'s stand-in on Windows — against a
throwaway target with a bare remote, using the fixtures the run-time
approval's own module builds. Every answer is composed from the menu's
declaration.

Every reply sequence here ends in an answer that settles the menu — an
approval, a rejection, or the end of input — so no case can wait on an answer
nobody will give.
"""
from __future__ import annotations

import re
import sys

import pytest

import plan_approval
import plan_mandate

import conftest
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
    APPROVES,
    END_OF_INPUT,
    REJECTS,
    RUN_QUESTION,
    UNDEFINED_STAGE,
    Replies,
    a_target,
    leave_unapproved,
    next_reserved_id,
    run,
    state_of,
    stories_relative,
)
from test_plan_commit import L5_PLAN, PLANNED_WORKFLOW, artifact, remote_refs, writes

#: The prompt a caller composes, which the reading prints whole before each
#: read. A fixture's own wording, because what is asserted is that the reading
#: prints what it was handed.
ASKED = "xyzzy: which shall it be? "

#: Answers that carry nothing: Enter alone, and whitespace before it.
EMPTIES = ("\n", "   \n", "\t\n", " \t \n")

#: The menu at the end of planning, as the reader is handed it.
ANSWERS = {choice.number: choice for choice in plan_approval.PLANNING_MENU}

#: Each approving number in the spellings a developer types it.
APPROVING = sorted({(spelling, choice.number)
                    for choice in plan_approval.APPROVING
                    for spelling in (choice.number, "  " + choice.number + "  ")})

#: Answers that are not empty and name no choice on offer: words, the replies
#: that approved before the menu, and a number past the menu's end.
NAMING_NOTHING = ["no\n", "later\n", "y\n", "yes\n",
                  str(len(plan_approval.MENU) + 1) + "\n"]

PLANNING_QUESTION = plan_approval.question(plan_mandate.RECORDED_BY)


# --------------------------------------------------------------------------
# The reading
# --------------------------------------------------------------------------


@pytest.mark.parametrize("approval, number", APPROVING)
def test_empty_answers_ask_again_until_an_approving_number_approves(
        approval: str, number: str, capsys):
    stream = Replies(*EMPTIES, approval + "\n")

    assert plan_mandate.menu_choice(stream, ASKED, ANSWERS) == ANSWERS[number]
    assert stream.reads == len(EMPTIES) + 1
    assert capsys.readouterr().out == ASKED * stream.reads


@pytest.mark.parametrize("reply", NAMING_NOTHING)
def test_an_answer_naming_no_choice_asks_again_and_chooses_nothing(reply: str, capsys):
    """Asked again as an empty answer is, until reject settles it."""
    stream = Replies(*EMPTIES, reply, REJECTS)

    assert plan_mandate.menu_choice(stream, ASKED, ANSWERS) == plan_approval.REJECT
    assert stream.reads == len(EMPTIES) + 2
    assert capsys.readouterr().out == ASKED * stream.reads


def test_the_end_of_input_after_an_empty_answer_chooses_nothing_without_asking_again(capsys):
    """The stream fails on a third read, so a reading that asked again after
    the end of input would fail here rather than wait."""
    stream = Replies("\n", "")

    assert plan_mandate.menu_choice(stream, ASKED, ANSWERS) is None
    assert stream.reads == 2
    assert capsys.readouterr().out == ASKED * 2


def test_the_end_of_input_alone_chooses_nothing_and_is_asked_once(capsys):
    stream = Replies("")

    assert plan_mandate.menu_choice(stream, ASKED, ANSWERS) is None
    assert stream.reads == 1
    assert capsys.readouterr().out == ASKED


def test_a_stream_that_is_not_a_terminal_is_neither_asked_nor_read(capsys):
    """The control is the same stream claiming to be a terminal, which is read
    and approves."""
    piped = Replies(conftest.APPROVES, terminal=False)
    assert plan_mandate.menu_choice(piped, ASKED, ANSWERS) is None
    assert piped.reads == 0
    assert capsys.readouterr().out == ""

    terminal = Replies(conftest.APPROVES)
    assert plan_mandate.menu_choice(terminal, ASKED, ANSWERS) \
        == plan_approval.APPROVE_AND_EXIT
    assert terminal.reads == 1


def test_a_caller_of_the_read_once_function_fails_before_reading_anything():
    """The read-once function is gone under its old name, so a caller written
    for it stops at the name rather than waiting on a reply; the control is
    the same stream handed to the function that replaced it, which reads it."""
    stream = Replies(conftest.APPROVES)
    with pytest.raises(AttributeError):
        plan_mandate.approved(stream)
    assert stream.reads == 0

    assert plan_mandate.menu_choice(stream, ASKED, ANSWERS) \
        == plan_approval.APPROVE_AND_EXIT
    assert stream.reads == 1


@pytest.mark.parametrize("offered", [plan_approval.PLANNING_MENU,
                                     plan_approval.RUN_TIME_MENU],
                         ids=["at planning", "at run time"])
def test_an_empty_line_chooses_nothing_at_either_menu(offered):
    """The empty line that once ran a story at the offer runs nothing and
    approves nothing at either menu: it asks again, and reject settles it."""
    answers = {choice.number: choice for choice in offered}
    stream = Replies("\n", REJECTS)
    assert plan_mandate.menu_choice(stream, ASKED, answers) == plan_approval.REJECT
    assert stream.reads == 2


@pytest.mark.parametrize("process, offered", [
    (plan_mandate.RECORDED_BY, plan_approval.PLANNING_MENU),
    (plan_mandate.RECORDED_BY, plan_approval.PLANNING_MENU_FOR_SEVERAL),
    (plan_mandate.RUN_RECORDED_BY, plan_approval.RUN_TIME_MENU),
])
def test_the_prompt_names_each_number_on_offer_and_how_it_ends(process: str, offered):
    question = plan_approval.question(process, offered)
    assert question.startswith(process + ":")
    named = set(re.findall(r"\b\d+\b", question))
    assert named == {choice.number for choice in offered}, question
    assert "empty" in question
    assert "asks again" in question
    assert "end of input" in question
    assert "rejects" in question


# --------------------------------------------------------------------------
# Both places, end to end
# --------------------------------------------------------------------------


#: What precedes the settling answer in every sequence below.
LEADING_EMPTIES = "\n" + "   \n"

#: The answers that settle the menu, and whether each approves. The approving
#: answer at run time is approve and run, the only approving one offered there.
SETTLING = dict([
    ("an approval", (conftest.APPROVES, True)),
    ("a rejection", (REJECTS, False)),
    ("the end of input", (END_OF_INPUT, False)),
])
SETTLING_AT_RUN_TIME = dict(SETTLING)
SETTLING_AT_RUN_TIME["an approval"] = (APPROVES, True)


@pytest.mark.parametrize("settling", sorted(SETTLING))
def test_at_planning_empty_answers_ask_again_until_one_settles_it(
        tmp_path, settling: str):
    answer, approves = SETTLING[settling]
    planning = a_target(tmp_path)
    story_id = next_reserved_id(planning)
    relative = stories_relative(planning, story_id)
    branch = f"refs/heads/{planning.planned_branch(story_id)}"
    # An approval here is approve and exit, so no run is started.
    reply = LEADING_EMPTIES + answer

    result = conftest.run_at_a_terminal(
        [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
         "a story request"],
        reply=reply,
        cwd=planning.root,
        env=planning.env(L5_STUB_WRITE=writes((relative, artifact(story_id)))),
        capture_output=True, text=True, encoding="utf-8")

    assert result.stdout.count(PLANNING_QUESTION) == 3, result.stdout + result.stderr
    pushed = remote_refs(planning.remote).get(branch)
    if approves:
        assert result.returncode == 0, result.stdout + result.stderr
        assert pushed not in (None, planning.head())
        assert plan_mandate.carries_a_mandate(planning.planned_file(relative, story_id))
    else:
        assert result.returncode == 1
        assert pushed == planning.head()


@pytest.mark.parametrize("settling", sorted(SETTLING_AT_RUN_TIME))
def test_at_run_time_empty_answers_ask_again_until_one_settles_it(
        tmp_path, settling: str):
    answer, approves = SETTLING_AT_RUN_TIME[settling]
    unapproved = leave_unapproved(tmp_path)
    before = state_of(unapproved)

    result = run(unapproved, LEADING_EMPTIES + answer)

    assert result.stdout.count(RUN_QUESTION) == 3, result.stdout + result.stderr
    if approves:
        assert UNDEFINED_STAGE in result.stderr, result.stderr
        assert state_of(unapproved)["remote refs"] != before["remote refs"]
    else:
        assert result.returncode != 0
        assert UNDEFINED_STAGE not in result.stderr
        assert state_of(unapproved) == before
