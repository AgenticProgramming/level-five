"""story-225 validation: an empty answer at the approval question asks it again.

Pressing Enter at the approval question used to reject the plan, while the
very next question, the offer to run it, read Enter as yes. What is validated
here is that an empty or whitespace-only answer now asks the approval again at
both places it is asked — at the end of planning and when a story whose plan
was left unapproved is run — and that only a typed y or yes approves, any
other answer rejects, the end of input rejects without asking again, and a
stream that is not a terminal is never read.

The decision is driven directly against a stream this module scripts, because
it is a function over a stream and its question; the stream claims to be a
terminal, answers with a finite list of lines and fails the test on a read
past the last one. Both places are then driven end to end, through the real
`scripts/l5-plan` and `scripts/l5-run` on a pty against a throwaway target with
a bare remote, using the fixtures the run-time approval's own module builds.

Every reply sequence here ends in an answer that settles the question — an
approval, a rejection, or the end of input — so no case can wait on an answer
nobody will give.
"""
from __future__ import annotations

import re
import subprocess
import sys

import pytest

import plan_approval
import plan_mandate
import plan_run_offer

import conftest
from test_an_unapproved_plan_is_approved_when_its_story_is_run import (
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

#: The question a caller composes, which the reading prints whole before each
#: read. A fixture's own wording, because what is asserted is that the reading
#: prints what it was handed.
ASKED = "xyzzy: may this plan stand? "

#: Answers that carry nothing: Enter alone, and whitespace before it.
EMPTIES = ("\n", "   \n", "\t\n", " \t \n")

#: Each approving answer in the spellings a developer types it.
APPROVING = sorted({spelling
                    for approval in plan_mandate.APPROVALS
                    for spelling in (approval, approval.upper(),
                                     approval.capitalize(), f"  {approval}  ")})

#: Answers that are not empty and do not approve.
REJECTING = ["no\n", "n\n", "later\n", "yep\n", "y n\n", "nope\n"]

PLANNING_QUESTION = plan_approval.question(plan_mandate.RECORDED_BY)


def test_the_answers_this_module_uses_are_what_they_claim_to_be():
    """An empty answer that carried something, or a rejection spelled as an
    approval, would let every case below pass for the wrong reason."""
    assert all(empty.strip() == "" for empty in EMPTIES)
    assert all(spelling.strip().lower() in plan_mandate.APPROVALS
               for spelling in APPROVING)
    assert all(reply.strip() and reply.strip().lower() not in plan_mandate.APPROVALS
               for reply in REJECTING)


# --------------------------------------------------------------------------
# The reading
# --------------------------------------------------------------------------


@pytest.mark.parametrize("approval", APPROVING)
def test_empty_answers_ask_again_until_an_approval_approves(approval: str, capsys):
    stream = Replies(*EMPTIES, f"{approval}\n")

    assert plan_mandate.approval_given(stream, ASKED)
    assert stream.reads == len(EMPTIES) + 1
    assert capsys.readouterr().out == ASKED * stream.reads


@pytest.mark.parametrize("reply", REJECTING)
def test_empty_answers_ask_again_until_another_answer_rejects(reply: str, capsys):
    stream = Replies(*EMPTIES, reply)

    assert not plan_mandate.approval_given(stream, ASKED)
    assert stream.reads == len(EMPTIES) + 1
    assert capsys.readouterr().out == ASKED * stream.reads


def test_the_end_of_input_after_an_empty_answer_rejects_without_asking_again(capsys):
    """The stream fails on a third read, so a reading that asked again after
    the end of input would fail here rather than wait."""
    stream = Replies("\n", "")

    assert not plan_mandate.approval_given(stream, ASKED)
    assert stream.reads == 2
    assert capsys.readouterr().out == ASKED * 2


def test_the_end_of_input_alone_rejects_and_is_asked_once(capsys):
    stream = Replies("")

    assert not plan_mandate.approval_given(stream, ASKED)
    assert stream.reads == 1
    assert capsys.readouterr().out == ASKED


def test_a_stream_that_is_not_a_terminal_is_neither_asked_nor_read(capsys):
    """The control is the same stream claiming to be a terminal, which is read
    and approves."""
    piped = Replies(conftest.APPROVES, terminal=False)
    assert not plan_mandate.approval_given(piped, ASKED)
    assert piped.reads == 0
    assert capsys.readouterr().out == ""

    terminal = Replies(conftest.APPROVES)
    assert plan_mandate.approval_given(terminal, ASKED)
    assert terminal.reads == 1


def test_a_caller_of_the_read_once_function_fails_before_reading_anything():
    """The read-once function is gone under its old name, so a caller written
    for it stops at the name rather than waiting on a reply; the control is
    the same stream handed to the function that replaced it, which reads it."""
    stream = Replies(conftest.APPROVES)
    with pytest.raises(AttributeError):
        plan_mandate.approved(stream)
    assert stream.reads == 0

    assert plan_mandate.approval_given(stream, ASKED)
    assert stream.reads == 1


def test_the_run_offer_still_reads_enter_as_run_it_and_reads_once():
    """The same empty line runs the story at the offer and asks the approval
    again, so neither default can drift into the other unnoticed."""
    offer = Replies("\n")
    assert plan_run_offer.should_run(offer)
    assert offer.reads == 1

    approval = Replies("\n", REJECTS)
    assert not plan_mandate.approval_given(approval, ASKED)
    assert approval.reads == 2


@pytest.mark.parametrize("process", [plan_mandate.RECORDED_BY,
                                     plan_mandate.RUN_RECORDED_BY])
def test_the_question_names_each_way_it_can_be_answered(process: str):
    question = plan_approval.question(process)
    assert question.startswith(f"{process}:")
    for approval in plan_mandate.APPROVALS:
        assert re.search(rf"\b{re.escape(approval)}\b", question), question
    assert "empty" in question
    assert "end of input" in question


# --------------------------------------------------------------------------
# Both places, end to end
# --------------------------------------------------------------------------


#: What precedes the settling answer in every sequence below.
LEADING_EMPTIES = "\n" + "   \n"

#: The answers that settle the question, and whether each approves.
SETTLING = {
    "an approval": (conftest.APPROVES, True),
    "a rejection": (REJECTS, False),
    "the end of input": (END_OF_INPUT, False),
}


@pytest.mark.parametrize("settling", sorted(SETTLING))
def test_at_planning_empty_answers_ask_again_until_one_settles_it(
        tmp_path, settling: str):
    answer, approves = SETTLING[settling]
    planning = a_target(tmp_path)
    story_id = next_reserved_id(planning)
    relative = stories_relative(planning, story_id)
    branch = f"refs/heads/{planning.planned_branch(story_id)}"
    # An approved plan is offered a run next, which this declines.
    reply = LEADING_EMPTIES + answer + (conftest.DECLINES if approves else "")

    with conftest.a_terminal_for_stdin(reply=reply) as stdin:
        result = subprocess.run(
            [sys.executable, str(L5_PLAN), "--workflow", PLANNED_WORKFLOW,
             "a story request"],
            cwd=planning.root,
            env=planning.env(L5_STUB_WRITE=writes((relative, artifact(story_id)))),
            stdin=stdin, capture_output=True, text=True)

    assert result.stdout.count(PLANNING_QUESTION) == 3, result.stdout + result.stderr
    pushed = remote_refs(planning.remote).get(branch)
    if approves:
        assert result.returncode == 0, result.stdout + result.stderr
        assert pushed not in (None, planning.head())
        assert plan_mandate.carries_a_mandate(planning.planned_file(relative, story_id))
    else:
        assert result.returncode == 1
        assert pushed == planning.head()


@pytest.mark.parametrize("settling", sorted(SETTLING))
def test_at_run_time_empty_answers_ask_again_until_one_settles_it(
        tmp_path, settling: str):
    answer, approves = SETTLING[settling]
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
