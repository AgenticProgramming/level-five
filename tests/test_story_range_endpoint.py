"""Independent validation for story-056: a story's range ends where the story
ended, not where it escalated.

`conftest.story_commit_range` finds where a story *begins* by the oldest commit
that added the file identifying it. For a story whose validation file was
already in the tree when it escalated, that oldest add is the escalation
commit — so the range used to end there and exclude everything the story did
after it resumed, silently, because comparing less is never an error.

The resolution advances past an escalation only on recognising the commit as
one, and it recognises it by subject through `story_coordinator`'s own reader.
This file holds that reader to the coordinator's writing of the subject: what
the coordinator composes is what the reader recognises, for several stories and
stages and in the message an escalation commit carries; a subject that is not
an escalation is not read as one; and a mutant coordinator whose template says
something else moves the writer and the reader together.

Nothing here invokes a model or builds a repository.
"""
from pathlib import Path

from conftest import (
    CONSTRUCTED_STORY_ID,
    CONSTRUCTED_STORY_TITLE,
    load_mutant,
)

import story_coordinator

REPO_ROOT = Path(__file__).resolve().parents[1]
COORDINATOR_REL = "orchestration/story_coordinator.py"

# --------------------------------------------------------------------------
# One spelling of the escalation subject
# --------------------------------------------------------------------------


def test_the_escalation_subject_is_written_and_read_through_one_template():
    """The reader is derived from the composition, not written beside it.

    A round trip through both halves for several stories and stages, and the
    message the coordinator writes leading with exactly the subject the
    composition returns — so what `escalated_story` reads is what an escalation
    commit carries rather than a pattern that happens to agree with it today.
    """
    for story_id, stage in (("story-038", "verifier"),
                            ("story-056", "implementer"),
                            (CONSTRUCTED_STORY_ID, "documenter")):
        subject = story_coordinator.escalation_commit_subject(story_id, stage)
        assert story_coordinator.escalated_story(subject) == story_id

        state = story_coordinator.RunState(story_id=story_id,
                                           branch=f"story/{story_id}",
                                           current_stage=stage)
        message = story_coordinator.escalation_commit_message(state, "why")
        assert message.splitlines()[0] == subject


def test_a_subject_that_is_not_an_escalation_is_not_read_as_one():
    """The reader's negative side, which is what the resolution branches on.

    A completion subject, a planning commit's subject and ordinary prose are
    each not an escalation. Without this the advance would fire on commits it
    was never about, and every endpoint would move.
    """
    completion = story_coordinator.completion_commit_subject(
        CONSTRUCTED_STORY_ID, CONSTRUCTED_STORY_TITLE)
    for subject in (completion,
                    f"Plan {CONSTRUCTED_STORY_ID}: something",
                    "restore the module",
                    ""):
        assert story_coordinator.escalated_story(subject) is None


def test_changing_the_subjects_shape_moves_the_writer_and_the_reader_together(
        tmp_path):
    """The pairing, demonstrated rather than asserted of the source.

    A mutant coordinator whose subject template says something else still
    round-trips: the reader recognises what that coordinator writes, and stops
    recognising what today's writes. Two spellings of the shape could not do
    both.

    The anchor is the template's own text after its marker, spelled as its
    f-string source spells it, so rewording the template leaves the anchor on
    the line the mutation changes.
    """
    template = story_coordinator.ESCALATION_SUBJECT_TEMPLATE
    marker = story_coordinator.ESCALATION_COMMIT_MARKER
    assert template.startswith(marker), (
        "ESCALATION_SUBJECT_TEMPLATE no longer opens with ESCALATION_COMMIT_MARKER")
    anchor = template.removeprefix(marker).replace("{", "{{").replace("}", "}}")
    mutant = load_mutant(
        REPO_ROOT / COORDINATOR_REL,
        [(anchor, anchor.replace("{{story_id}}", "{{story_id}} halted,", 1))],
        name="restyled_escalation_subject", tmp_path=tmp_path)

    restyled = mutant.escalation_commit_subject(CONSTRUCTED_STORY_ID, "verifier")
    assert restyled != story_coordinator.escalation_commit_subject(
        CONSTRUCTED_STORY_ID, "verifier")
    assert mutant.escalated_story(restyled) == CONSTRUCTED_STORY_ID
    assert mutant.escalated_story(
        story_coordinator.escalation_commit_subject(
            CONSTRUCTED_STORY_ID, "verifier")) is None
