"""A resume enters where the verifier said the work picks up.

A verifier that stops a run because retrying cannot finish it usually knows
which stage should pick the work up once the developer clears the blocker. It
can now say so in its verdict, and a resume given no stage enters there rather
than spending a whole verification rediscovering it. This module drives real
escalations and real resumes under the fake runner and reads back where each
resume entered, what its resumed line said and what the state recorded:

  * **the recorded stage is entered** by a resume given no `--stage`, whose
    resumed line names it and says the verifier chose it;
  * **`--stage` overrides it**, and the resumed line then says nothing about
    the verifier;
  * **one re-entry uses it**: the resume that re-entered clears it, so a later
    stop resumes where that stop recorded, while a refused resume — by the
    unchanged-since-escalation guard, or by the entry-stage pre-flight —
    leaves it in place for the resume that is admitted;
  * **every other stop resumes where it stopped**: a judgement naming no
    stage, an escalation at the retry ceiling, a stage that wrote nothing;
  * **an entry stage the workflow does not define is refused** before
    anything is archived, moved, reset or invoked, naming the stage and
    whether it was the `--stage` given, the stage the verifier named or the
    stage the run stopped at;
  * **what the developer is told**: `scripts/l5-run`'s usage text and the
    README say where an escalated run resumes, the stage the verifier named
    included, and the README's sentence on the verdict says it may name it.

Every absence here sits beside the reading that sees the thing it says is
absent:

  * "the resumed line says nothing about the verifier" beside a resume the
    verifier chose the stage of, whose line carries the note the coordinator
    composes for one;
  * "nothing is recorded" beside the run whose verdict named a stage, which
    records it;
  * "nothing was archived, moved, reset or invoked" beside the same resume
    with the stage defined, which changes the run directory the same snapshot
    reads and invokes the stages.

Every stage name is read off the workflow the sibling module builds, the
source words a refusal names off the coordinator's own constants, and the
note a verifier-chosen resume carries off the coordinator's own composer.
Nothing here reaches a model: every stage runs through the sibling module's
fake runner.
"""
from __future__ import annotations

from pathlib import Path

import pytest

import conftest
import story_coordinator
from agent_runner import AgentResult
from test_escalation_resume import (  # noqa: F401 - fixtures used by name
    harness_root,
    quiet_target,
    target,
)
from test_escalation_resume import (
    FAIL_AT_ONCE,
    FAIL_RETRY,
    PASS,
    RETRY_STAGE,
    STAGE_NAMES,
    STORY_ID,
    VERIFIER_STAGE,
    WRITING,
    Runner,
    build_target,
    change_the_code,
    edits_the_module,
    escalate,
    history,
    load_l5_run,
    ready_to_resume,
    run,
    run_dir_of,
    stages_from,
    state_of,
    write_state,
)

VERIFYING = VERIFIER_STAGE["name"]
FIELD = "unfinishable_by_retry"
STAGE_FIELD = story_coordinator.RESUME_STAGE_FIELD

#: The stage the verdicts below name: defined by the fixture's workflow, and
#: neither the stage the escalation stops at nor the one `--stage` is given
#: below, so a resume entering it is told apart from both.
NAMED = next(name for name in STAGE_NAMES if name not in (VERIFYING, RETRY_STAGE))

#: A stage name the fixture's workflow cannot define.
UNDEFINED = "not-a-stage-" + "-or-".join(STAGE_NAMES)

#: The verifier's judgement that retrying cannot finish the work, on the
#: sibling module's failing verdict, which recommends no retry.
UNFINISHABLE = {**FAIL_AT_ONCE,
                FIELD: "MARKER-UNFINISHABLE what remains needs a follow-on story"}

#: The edit the writing stage makes on every run below, so each escalation
#: leaves the same tree the sibling module's at-once shape leaves.
EDITS = {WRITING: [edits_the_module]}


def naming(stage: str) -> dict:
    """The judgement naming `stage` as where a resume should enter."""
    return {**UNFINISHABLE, STAGE_FIELD: stage}


def escalated(root: Path, harness: Path, verdict: dict) -> None:
    """An escalation at the verification on `verdict`, in the sibling module's
    at-once shape."""
    escalate(root, harness, ([verdict], EDITS))
    assert state_of(root)["current_stage"] == VERIFYING


def resumable(root: Path) -> None:
    """What a developer does before a resume the guard admits."""
    change_the_code(root)
    ready_to_resume(root)


def verifier_note(stage: str) -> str:
    """The note the coordinator's resumed line carries where the verifier
    chose the stage, composed by the coordinator itself."""
    return story_coordinator._entered_note(story_coordinator.EntryStage(
        stage, story_coordinator.ENTRY_FROM_VERIFIER))


def carries_a_verifier_note(message: str) -> bool:
    """Whether a resumed line carries the note for a verifier-chosen stage,
    for any stage the workflow defines. Read by the note itself, because the
    fixture's judging stage is named for what it does, and its name alone in
    a line says nothing about who chose where the resume entered."""
    return any(verifier_note(name) in message for name in STAGE_NAMES)


def resumed_entries(root: Path) -> list[dict]:
    return [entry for entry in history(root) if entry["event"] == "resumed"]


# ==========================================================================
# The recorded stage is entered, and --stage overrides it
# ==========================================================================


def test_the_note_names_the_stage_and_the_verifier():
    """The coordinator's note for a verifier-chosen stage names the stage and
    the verifier, and the one for a stage --stage gave is empty — so finding
    the first in a resumed line, and not finding it, read what they say."""
    note = verifier_note(NAMED)
    assert NAMED in note and "verifier" in note
    assert story_coordinator._entered_note(story_coordinator.EntryStage(
        NAMED, story_coordinator.ENTRY_FROM_FLAG)) == ""


def test_a_resume_given_no_stage_enters_the_stage_the_verifier_named(
    target, harness_root,
):
    """The judgement named a stage the workflow defines, so the state records
    it, and a resume given no stage enters it: the stages it runs are that
    stage's and the ones after it, its resumed line names it and carries the
    note saying the verifier chose it, and the record is gone once the resume
    has re-entered.

    The control is the same escalation on a judgement naming no stage, on a
    target of its own: nothing is recorded, the resume enters at the stage it
    stopped at, and its resumed line carries no such note."""
    escalated(target, harness_root, naming(NAMED))
    assert state_of(target)["recorded_resume_stage"] == NAMED
    resumable(target)

    code, resumed = run(target, harness_root, verdicts=[PASS])

    assert code == 0
    assert resumed.calls == stages_from(NAMED)
    (entry,) = resumed_entries(target)
    assert entry["stage"] == NAMED
    assert verifier_note(NAMED) in entry["message"]
    assert state_of(target)["recorded_resume_stage"] == ""
    assert state_of(target)["status"] == "completed"

    unnamed = build_target(target.parent / "unnamed")
    escalated(unnamed, harness_root, UNFINISHABLE)
    assert state_of(unnamed)["recorded_resume_stage"] == ""          # control
    resumable(unnamed)
    code, plain = run(unnamed, harness_root, verdicts=[PASS])
    assert code == 0
    assert plain.calls == stages_from(VERIFYING)
    (entry,) = resumed_entries(unnamed)
    assert entry["stage"] == VERIFYING
    assert not carries_a_verifier_note(entry["message"])


def test_a_stage_given_with_the_flag_overrides_the_stage_the_verifier_named(
    target, harness_root,
):
    """The same recorded stage, resumed with `--stage`: the resume enters the
    stage the flag gave, its resumed line says nothing about the verifier, and
    the record is cleared, because this resume re-entered.

    The control is the same escalation resumed without the flag, on a target
    of its own, which enters the recorded stage and whose line carries the
    note — so the absence of the note is the flag's doing."""
    escalated(target, harness_root, naming(NAMED))
    resumable(target)

    code, overridden = run(target, harness_root, verdicts=[PASS], edits=EDITS,
                           start_stage=RETRY_STAGE)

    assert code == 0
    assert overridden.calls == stages_from(RETRY_STAGE)
    (entry,) = resumed_entries(target)
    assert entry["stage"] == RETRY_STAGE
    assert not carries_a_verifier_note(entry["message"])
    assert state_of(target)["recorded_resume_stage"] == ""

    unflagged = build_target(target.parent / "unflagged")
    escalated(unflagged, harness_root, naming(NAMED))
    resumable(unflagged)
    code, entered = run(unflagged, harness_root, verdicts=[PASS])
    assert code == 0
    assert entered.calls[0] == NAMED                                 # control
    (entry,) = resumed_entries(unflagged)
    assert verifier_note(NAMED) in entry["message"]


# ==========================================================================
# One re-entry uses the record, and a refused resume leaves it
# ==========================================================================


def test_a_later_stop_resumes_where_that_stop_recorded(target, harness_root):
    """The resume that entered the recorded stage stops again, at the
    verification, on a verdict naming no stage: the record it used is gone,
    so the second resume enters at the stage that stop recorded rather than
    at the stage the first verdict named.

    The control is the first resume itself, which did enter the named stage
    — so the record was in force once and the second resume found it
    spent."""
    escalated(target, harness_root, naming(NAMED))
    resumable(target)

    code, first = run(target, harness_root, verdicts=[FAIL_AT_ONCE])
    assert code == 2
    assert first.calls == stages_from(NAMED)                         # control
    stopped = state_of(target)
    assert stopped["status"] == "escalated"
    assert stopped["current_stage"] == VERIFYING
    assert stopped["recorded_resume_stage"] == ""

    resumable(target)
    code, second = run(target, harness_root, verdicts=[PASS])
    assert code == 0
    assert second.calls == stages_from(VERIFYING)
    assert [entry["stage"] for entry in resumed_entries(target)] == \
        [NAMED, VERIFYING]


def test_a_refused_resume_leaves_the_record_for_the_resume_that_is_admitted(
    quiet_target, harness_root, capsys,
):
    """Two refusals and then an admitted resume, on one escalation whose
    judgement named a stage. Resumed with nothing changed, the guard refuses
    it; resumed with a `--stage` the workflow does not define, the pre-flight
    refuses it. Neither invokes a stage, and after each the state still
    records the stage the verifier named and the run is still escalated.

    The control is the resume admitted after the developer's change: it
    enters the recorded stage — so the record the refusals left in place is
    the one a resume then uses, and "left in place" is not a record nothing
    reads."""
    root = quiet_target
    escalated(root, harness_root, naming(NAMED))
    capsys.readouterr()

    guarded = Runner(root)
    assert story_coordinator.run_story(
        STORY_ID, harness_root, root, guarded) == 1
    assert guarded.calls == []
    assert state_of(root)["recorded_resume_stage"] == NAMED
    assert state_of(root)["status"] == "escalated"

    resumable(root)
    flagged = Runner(root)
    assert story_coordinator.run_story(
        STORY_ID, harness_root, root, flagged, start_stage=UNDEFINED) == 1
    assert UNDEFINED in capsys.readouterr().err
    assert flagged.calls == []
    assert state_of(root)["recorded_resume_stage"] == NAMED
    assert state_of(root)["status"] == "escalated"

    code, admitted = run(root, harness_root, verdicts=[PASS])
    assert code == 0
    assert admitted.calls == stages_from(NAMED)                      # control
    assert state_of(root)["recorded_resume_stage"] == ""


# ==========================================================================
# Every other stop resumes where it stopped
# ==========================================================================


class WritesNothingFirst(Runner):
    """The sibling module's runner, whose writing stage writes no artifact on
    its first invocation — a stop the coordinator decides, at that stage,
    with no verdict behind it — and behaves as the sibling's afterwards."""

    def __call__(self, prompt, *, stage, cwd=None, **keywords):
        if stage == WRITING and WRITING not in self.calls:
            self.calls.append(stage)
            return AgentResult(ok=True, result_text="wrote nothing")
        return super().__call__(prompt, stage=stage, cwd=cwd, **keywords)


def test_a_stop_the_verifier_named_no_stage_for_resumes_where_it_stopped(
    target, harness_root,
):
    """Three stops that record no stage, each resumed with no `--stage`: a
    judgement naming none, an escalation at the retry ceiling, and a writing
    stage that wrote nothing. Each records no stage, and each resume enters
    the stage its own stop recorded, with no note about the verifier.

    The control is the judgement naming a stage, on a target of its own,
    which records it and whose resume enters it with the note — so the empty
    record and the absent note below are readings that can see both."""
    judged = build_target(target.parent / "judged-without-a-stage")
    escalated(judged, harness_root, UNFINISHABLE)

    ceiling = build_target(target.parent / "at-the-ceiling")
    escalate(ceiling, harness_root, ([FAIL_RETRY], EDITS))
    assert state_of(ceiling)["retry_count"] > 0

    silent = build_target(target.parent / "wrote-nothing")
    assert story_coordinator.run_story(
        STORY_ID, harness_root, silent, WritesNothingFirst(silent, EDITS)) == 2
    assert state_of(silent)["current_stage"] == WRITING

    for root in (judged, ceiling, silent):
        stopped_at = state_of(root)["current_stage"]
        assert state_of(root)["recorded_resume_stage"] == "", root.name
        resumable(root)
        code, resumed = run(root, harness_root, EDITS, [PASS])
        assert code == 0, root.name
        assert resumed.calls == stages_from(stopped_at), root.name
        (entry,) = resumed_entries(root)
        assert entry["stage"] == stopped_at, root.name
        assert not carries_a_verifier_note(entry["message"]), root.name

    named = build_target(target.parent / "judged-with-a-stage")
    escalated(named, harness_root, naming(NAMED))
    assert state_of(named)["recorded_resume_stage"] == NAMED         # control
    resumable(named)
    code, entered = run(named, harness_root, verdicts=[PASS])
    assert code == 0
    assert entered.calls == stages_from(NAMED)
    (entry,) = resumed_entries(named)
    assert verifier_note(NAMED) in entry["message"]


# ==========================================================================
# An entry stage the workflow does not define is refused before any act
# ==========================================================================


def snapshot(root: Path) -> dict[str, bytes]:
    """Every file the run directory holds, by its path within it, with its
    bytes — what an archive, a move, a reset or an invocation would change."""
    directory = run_dir_of(root)
    return {str(path.relative_to(directory)): path.read_bytes()
            for path in sorted(directory.rglob("*")) if path.is_file()}


#: The three places a resume's entry stage can come from, each with what puts
#: an undefined stage there and what puts a defined one there instead.
SOURCES = {
    story_coordinator.ENTRY_FROM_FLAG: (
        UNFINISHABLE, {}, {"start_stage": UNDEFINED},
        {}, {"start_stage": RETRY_STAGE}),
    story_coordinator.ENTRY_FROM_VERIFIER: (
        naming(NAMED), {"recorded_resume_stage": UNDEFINED}, {},
        {"recorded_resume_stage": NAMED}, {}),
    story_coordinator.ENTRY_FROM_STOP: (
        UNFINISHABLE, {"current_stage": UNDEFINED}, {},
        {"current_stage": VERIFYING}, {}),
}


@pytest.mark.parametrize("source", sorted(SOURCES))
def test_an_entry_stage_the_workflow_does_not_define_is_refused_before_any_act(
    target, harness_root, capsys, source,
):
    """An escalated run whose resume would enter a stage the workflow does not
    define — given with `--stage`, recorded as the stage the verifier named,
    or recorded as the stage the run stopped at — is refused with exit 1 and
    a message naming the stage and which of the three it was. No stage is
    invoked, and every file in the run directory is byte for byte what it was:
    nothing archived, moved or reset.

    The control is the same resume with a stage the workflow defines in the
    same place: it is admitted, it invokes the stages, and the same snapshot
    of the run directory changes — so the unchanged snapshot is a reading
    that sees an act."""
    verdict, planted, arguments, defined, defined_arguments = SOURCES[source]
    escalated(target, harness_root, verdict)
    if planted:
        write_state(target, **planted)
    resumable(target)
    before = snapshot(target)
    capsys.readouterr()

    refused = Runner(target, EDITS, [PASS])
    code = story_coordinator.run_story(
        STORY_ID, harness_root, target, refused, **arguments)
    message = capsys.readouterr().err

    assert code == 1
    assert refused.calls == []
    assert UNDEFINED in message
    assert source in message
    for other in set(SOURCES) - {source}:
        assert other not in message, other
    assert snapshot(target) == before
    assert not story_coordinator.entry_dir(run_dir_of(target), 1).exists()

    if defined:
        write_state(target, **defined)
        ready_to_resume(target, "the stage put right")
    admitted = Runner(target, EDITS, [PASS])
    assert story_coordinator.run_story(
        STORY_ID, harness_root, target, admitted,
        **defined_arguments) == 0                                    # control
    assert admitted.calls != []
    assert snapshot(target) != before
    assert story_coordinator.entry_dir(run_dir_of(target), 1).is_dir()


# ==========================================================================
# What the developer is told
# ==========================================================================


def folded(text: str) -> str:
    return " ".join(text.split())


def readme_paragraph(opening: str) -> str:
    """The README paragraph opening with `opening`, folded."""
    readme = (conftest.HARNESS_ROOT / "README.md").read_text(encoding="utf-8")
    (paragraph,) = [folded(block) for block in readme.split("\n\n")
                    if block.startswith(opening)]
    return paragraph


def test_the_usage_text_and_the_readme_say_where_an_escalated_run_resumes():
    """`scripts/l5-run`'s usage text and the README's paragraph on pausing and
    resuming each say that an escalated run resumes at the stage the verifier
    named where it named one, and that `--stage` overrides it; the README's
    paragraph on verification says a verdict may name where the work should
    resume. Read as the texts they are, with their line breaks folded."""
    usage = folded(load_l5_run().__doc__)
    for phrase in ("escalated", "verifier", "named the stage", "--stage overrides"):
        assert phrase in usage, phrase

    resuming = readme_paragraph("**Pausing and resuming.**")
    for phrase in ("escalated run", "verifier", "named the stage",
                   "`--stage` overrides"):
        assert phrase in resuming, phrase

    verdict = readme_paragraph("**Verification and routing.**")
    assert "may name the stage" in verdict
    assert "resume" in verdict
