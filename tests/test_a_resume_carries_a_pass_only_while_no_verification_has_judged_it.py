"""A resume carries a pass only while no verification has judged it.

A passing verdict that records small findings it wants fixed routes a pass —
a correction pass for the words alone, a repair pass for a one-line fix — and
the pass's record grants the stage it enters the files its findings name and
is rendered into every stage's prompt while it is live. Before story-255 a
resume zeroed the attempt counter, so a pass a verification had already
judged could come back to life on the resumed entry's first attempt and hand a
stage permission nobody asked for; and a pass the run stopped before its stage
had no rule saying it should carry on.

This module drives whole runs under the fake runner, stopped and resumed, and
reads what the resumed entry granted, rendered and recorded:

  * **a judged pass ends** — a pass a verification judged before the run
    stopped grants nothing, renders nothing and is live for no reader of the
    resumed entry, whether the resume enters where the run stopped, where the
    verifier named or where --stage names;
  * **an unjudged pass carries** — a pass the run stopped before any
    verification judged it is granted and rendered from its stage on, as it
    was in the entry that routed it, where the resume enters at that stage or
    after it; entered at an earlier stage, the resume ends it;
  * **the resume says so** — events.log carries one line per pass saying
    whether it carries or ends and why, the line the coordinator's own
    composer writes for the decision state.json records; a record the state
    names and cannot read refuses the resume before anything is archived,
    moved, reset or invoked; a record written before story-255 ends;
  * **a second resume decides the same way** — a carried pass whose entry
    stops again before any verification judged it carries again, and one a
    verification judged in that entry ends.

Every absence asserted here sits beside a run that differs from it in the one
thing the case is about and where the same reading finds what the absence
says is missing: the carried runs for the grant event, the edit kept and the
record rendered; the readable record for the refusal; the carried record for
the readers asked directly.

The runs execute the repair-pass module's workflow, extended by the grants
module's documenter confinement and a run ceiling this module chooses, so a
pass can be stopped before its stage. Every stage name, artifact name and
category is read off that fixture.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import conftest
import story_coordinator
from test_inspection_findings_reach_the_story import (  # noqa: F401 - fixture used by name
    no_model,
)
from test_pass_grants_expire_with_the_pass import (
    ENTRY,
    NOTES_CORRECTABLE,
    NOTES_REPAIRABLE,
    REVERTED_EVENT,
    ROUTED_BY,
    confine_the_documenter,
    correction_record_path,
    drive,
    probe_harness_named,
    rendered_none,
    resumed,
    stopped_after,
    write_correction_record,
    write_repair_record,
)
from test_repair_pass import (  # noqa: F401 - the fixtures the runs configure
    BEHAVIOUR_CATEGORY,
    BEHAVIOUR_FINDING,
    CORRECTION_ARTIFACT,
    CORRECTION_ENTRY,
    CORRECTION_FIELD,
    CORRECTION_GRANT_EVENT,
    DOCUMENTING,
    GRANT_EVENT,
    HISTORY_SCHEMA,
    NOTES,
    NOTES_AT_HEAD,
    NOTES_REPAIRED,
    NOTES_REWORDED_AGAIN,
    PASS,
    REPAIR_FIELD,
    ARTIFACT,
    STAGE_NAMES,
    VERIFIER_STAGE,
    VERIFYING,
    WORKFLOW,
    WRITING,
    configured_workflow,
    content,
    correcting,
    failing_into,
    governed_target,
    history_of,
    paths_named_in,
    read_state,
    record_path,
    repairing,
    the_named_file,
    the_named_file_again,
)
from test_unfinishable_retry_verdict import FIELD as UNFINISHABLE

#: The event a resume writes, as the execution-history schema enumerates it.
RESUMED = "resumed"
assert RESUMED in HISTORY_SCHEMA["items"]["properties"]["event"]["enum"]

#: What one invocation of a stage that reports spending spends, and the run
#: ceiling these runs execute under: one such invocation per entry. A first
#: verdict reported at the whole of it stops the pass's stage; one reported at
#: half of it lets the pass run and stops the stage after the next verdict.
SPENT = 1.0
STOPS_THE_PASS = {VERIFYING: SPENT}
LETS_THE_PASS_RUN = {VERIFYING: SPENT / 2}

#: The routed slug a decided repair names, for the readers asked directly.
SLUG = "zzz-a-routed-finding"


@pytest.fixture
def ceiling_harness(tmp_path, governed_target):
    """The grants module's definition with the documenter confined, under a
    run ceiling of `SPENT`."""
    return probe_harness_named(tmp_path, governed_target,
                               "a-resume-carries-a-pass",
                               confine_the_documenter,
                               max_run_cost_usd=SPENT)


def unfinishable(*, resume_stage: str | None = None) -> dict:
    """A failing verdict judging that no retry can finish the work, naming
    the stage a resume should enter where `resume_stage` is given."""
    verdict = {**failing_into(BEHAVIOUR_CATEGORY), "retry_recommended": False,
               UNFINISHABLE: "MARKER-UNFINISHABLE the rest needs a story of "
                             "its own"}
    verdict.pop("retry_target")
    if resume_stage:
        verdict[story_coordinator.RESUME_STAGE_FIELD] = resume_stage
    return verdict


def a_developer_commits(target_root: Path) -> None:
    """What lets an escalation the verifier decided be resumed: a commit on
    the story branch, so the nothing-has-changed guard sees the branch move."""
    conftest.commit_setup(conftest.run_root_for(target_root, "story-001"),
                          "the developer cleared it")


def since_the_resume(run_dir: Path, kind: str, stage: str) -> list[str]:
    """The messages of every `kind` event `stage` appended after the latest
    resume — what the entry that resume opened did at that stage."""
    history = history_of(run_dir)
    last = max(index for index, entry in enumerate(history)
               if entry["event"] == RESUMED)
    return [entry["message"] for entry in history[last + 1:]
            if entry["event"] == kind and entry.get("stage") == stage]


def events_text(run_dir: Path) -> str:
    return (run_dir / "events.log").read_text(encoding="utf-8")


def record_text(run_dir: Path, path_of=record_path) -> str:
    return path_of(run_dir).read_text(encoding="utf-8")


def carried_now(run_dir: Path, record: dict) -> bool:
    """Whether the coordinator's one liveness predicate reads `record` as
    live on the first attempt of the entry the run's state.json is in."""
    return story_coordinator.pass_record_is_live(
        record, story_coordinator.load_state(run_dir), 1)


def stopped_before_its_stage(target, harness, verdict) -> Path:
    """A first entry whose verdict routes a pass the run ceiling then stops
    before the stage the pass enters: no verification judged the pass."""
    code, runner, run_dir = drive(target, harness, [verdict],
                                  costs=STOPS_THE_PASS)
    assert code == 2, runner.calls
    state = read_state(run_dir)
    assert state["stopped_on_cost"] is True
    assert runner.calls == STAGE_NAMES
    assert state["verification_iterations"] == 1
    return run_dir


# ==========================================================================
# A pass the run stopped before its stage carries; a judged one ends
# ==========================================================================


@pytest.mark.parametrize("start_stage", [None, WRITING],
                         ids=["where it stopped", "--stage at the pass's stage"])
def test_a_pass_no_verification_judged_is_granted_and_rendered_in_the_resumed_entry(
    governed_target, ceiling_harness, start_stage,
):
    """The repair pass is routed to the writing stage and the ceiling stops
    the run before that stage runs. Resumed there — where it stopped, or with
    --stage naming that stage — the pass carries: the writing stage is granted
    the file the finding names, its edit to it is kept, and its prompt carries
    the pass record as the coordinator wrote it. The decision is recorded on
    the state and its line is in events.log. This is the control for every
    absence below."""
    run_dir = stopped_before_its_stage(governed_target, ceiling_harness,
                                       repairing(BEHAVIOUR_FINDING))
    assert read_state(run_dir)["current_stage"] == WRITING
    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS],
                                  edits=[the_named_file],
                                  start_stage=start_stage)
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES
    grants = since_the_resume(run_dir, GRANT_EVENT, WRITING)
    assert [paths_named_in(one, (NOTES,)) for one in grants] == [{NOTES}]
    assert since_the_resume(run_dir, REVERTED_EVENT, WRITING) == []
    assert content(run_dir, NOTES) == NOTES_REPAIRED
    assert record_text(run_dir) in runner.prompts[WRITING][0]
    assert not rendered_none(REPAIR_FIELD, runner.prompts[WRITING][0])

    record = json.loads(record_text(run_dir))
    assert carried_now(run_dir, record)
    (decision,) = read_state(run_dir)["pass_carry"]
    line = story_coordinator.pass_carry_line(decision)
    assert story_coordinator.repair_pass_result_file(ARTIFACT, 1) in line
    assert events_text(run_dir).count(line) == 1


def stopped_where_it_stopped(target, harness) -> tuple[Path, str | None]:
    """The pass runs, the verification it returns to fails and routes a
    retry, and the ceiling stops the retry's stage: the run stops at the
    writing stage, on the attempt after the pass's."""
    code, runner, run_dir = drive(
        target, harness,
        [repairing(BEHAVIOUR_FINDING), failing_into(BEHAVIOUR_CATEGORY)],
        costs=LETS_THE_PASS_RUN)
    assert code == 2, runner.calls
    assert runner.calls == [*STAGE_NAMES, *STAGE_NAMES]
    state = read_state(run_dir)
    assert state["stopped_on_cost"] is True
    assert state["current_stage"] == WRITING
    assert state["retry_count"] == 1
    return run_dir, None


def stopped_where_the_verifier_named(target, harness) -> tuple[Path, str | None]:
    """The pass runs and the verification it returns to judges the work
    unfinishable by retry, naming the writing stage as where a resume
    picks up."""
    code, runner, run_dir = drive(
        target, harness,
        [repairing(BEHAVIOUR_FINDING), unfinishable(resume_stage=WRITING)])
    assert code == 2, runner.calls
    assert runner.calls == [*STAGE_NAMES, *STAGE_NAMES]
    state = story_coordinator.load_state(run_dir)
    assert state.current_stage == VERIFYING
    assert state.recorded_resume_stage == WRITING
    a_developer_commits(target)
    return run_dir, None


def stopped_for_a_stage_argument(target, harness) -> tuple[Path, str | None]:
    """The same judgement naming no stage, so the resume is sent to the
    writing stage by --stage."""
    code, runner, run_dir = drive(
        target, harness, [repairing(BEHAVIOUR_FINDING), unfinishable()])
    assert code == 2, runner.calls
    state = story_coordinator.load_state(run_dir)
    assert state.current_stage == VERIFYING
    assert state.recorded_resume_stage == ""
    a_developer_commits(target)
    return run_dir, WRITING


JUDGED_THEN_STOPPED = {
    "where it stopped": stopped_where_it_stopped,
    "where the verifier named": stopped_where_the_verifier_named,
    "where --stage names": stopped_for_a_stage_argument,
}


@pytest.mark.parametrize("entered", sorted(JUDGED_THEN_STOPPED))
def test_a_pass_a_verification_judged_is_live_in_no_stage_of_the_resumed_entry(
    governed_target, ceiling_harness, entered,
):
    """The repair pass ran and the verification it returned to judged it
    before the run stopped. However the resume comes to enter the pass's own
    stage, the pass ends there: no grant event, the same edit the carried run
    kept is undone, and no stage of the resumed entry is rendered the record.
    The decision is recorded and its line is in events.log. The carried runs
    above, which differ in no verification having judged the pass, are the
    control: there the same readings find the grant, the kept edit and the
    record."""
    run_dir, start_stage = JUDGED_THEN_STOPPED[entered](governed_target,
                                                       ceiling_harness)
    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS],
                                  edits=[the_named_file],
                                  start_stage=start_stage)
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES
    assert since_the_resume(run_dir, GRANT_EVENT, WRITING) == []
    (reverted,) = since_the_resume(run_dir, REVERTED_EVENT, WRITING)
    assert NOTES in paths_named_in(reverted, (NOTES,))
    assert content(run_dir, NOTES) != NOTES_REPAIRED
    record = record_text(run_dir)
    for stage in STAGE_NAMES:
        prompt = runner.prompts[stage][0]
        assert rendered_none(REPAIR_FIELD, prompt), stage
        assert record not in prompt, stage

    assert not carried_now(run_dir, json.loads(record))
    (decision,) = read_state(run_dir)["pass_carry"]
    assert events_text(run_dir).count(
        story_coordinator.pass_carry_line(decision)) == 1


# ==========================================================================
# Both kinds at a later stage: carried from its stage, ended before it
# ==========================================================================

#: Each kind of pass entering the documenting stage: the verdict routing it,
#: the grant event it applies, the prompt field it is rendered under and
#: where its record is.
KINDS = {
    "repair": (repairing(NOTES_REPAIRABLE), GRANT_EVENT, REPAIR_FIELD,
               record_path),
    "correction": (correcting(NOTES_CORRECTABLE), CORRECTION_GRANT_EVENT,
                   CORRECTION_FIELD, correction_record_path),
}
assert CORRECTION_ENTRY == DOCUMENTING
assert NOTES_CORRECTABLE["path"] == NOTES_REPAIRABLE["path"] == NOTES


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_resume_entering_where_the_pass_stopped_grants_and_renders_it(
    governed_target, ceiling_harness, kind,
):
    """Each kind of pass routed to the documenting stage and stopped there
    by the ceiling. Resumed where it stopped, the documenter is granted the
    notes, keeps its edit to them and is rendered the record. The control
    for the earlier entry below."""
    verdict, grant_event, field, path_of = KINDS[kind]
    run_dir = stopped_before_its_stage(governed_target, ceiling_harness, verdict)
    assert read_state(run_dir)["current_stage"] == DOCUMENTING
    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS],
                                  documenter_edits=[the_named_file])
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES[STAGE_NAMES.index(DOCUMENTING):]
    grants = since_the_resume(run_dir, grant_event, DOCUMENTING)
    assert [paths_named_in(one, (NOTES,)) for one in grants] == [{NOTES}]
    assert since_the_resume(run_dir, REVERTED_EVENT, DOCUMENTING) == []
    assert content(run_dir, NOTES) == NOTES_REPAIRED
    (prompt,) = runner.prompts[DOCUMENTING]
    assert record_text(run_dir, path_of) in prompt
    assert not rendered_none(field, prompt)
    assert carried_now(run_dir, json.loads(record_text(run_dir, path_of)))


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_resume_entering_before_the_passs_stage_ends_it(
    governed_target, ceiling_harness, kind,
):
    """The same stop, resumed by --stage at the workflow's first stage, which
    is before the pass's: the pass ends, so no stage before it is told it runs
    for one — each renders None for the field — and the documenter, reached in
    order, is granted nothing and has the same edit undone. The run above,
    differing in the entry stage alone, is the control."""
    verdict, grant_event, field, path_of = KINDS[kind]
    run_dir = stopped_before_its_stage(governed_target, ceiling_harness, verdict)
    first = STAGE_NAMES[0]
    assert STAGE_NAMES.index(first) < STAGE_NAMES.index(DOCUMENTING)
    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS],
                                  documenter_edits=[the_named_file],
                                  start_stage=first)
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES
    record = record_text(run_dir, path_of)
    for stage in STAGE_NAMES:
        (prompt,) = runner.prompts[stage]
        assert rendered_none(field, prompt), stage
        assert record not in prompt, stage
    assert since_the_resume(run_dir, grant_event, DOCUMENTING) == []
    (reverted,) = since_the_resume(run_dir, REVERTED_EVENT, DOCUMENTING)
    assert NOTES in paths_named_in(reverted, (NOTES,))
    assert content(run_dir, NOTES) == NOTES_AT_HEAD
    assert not carried_now(run_dir, json.loads(record))
    (decision,) = read_state(run_dir)["pass_carry"]
    assert events_text(run_dir).count(
        story_coordinator.pass_carry_line(decision)) == 1


# ==========================================================================
# A record the resume cannot read refuses it; an older record ends
# ==========================================================================


def unparseable(path: Path) -> None:
    path.write_text("{ not json", encoding="utf-8")


def removed(path: Path) -> None:
    path.unlink()


def left_readable(path: Path) -> None:
    """The control's spoiling: none."""


def committed(target_root: Path, spoil, path: Path) -> None:
    """`spoil` applied to the record and committed on the story branch, as a
    developer's change would be — the run directory is tracked in this
    target, so an uncommitted change would be refused by the clean-tree
    pre-flight before the record was ever read."""
    spoil(path)
    conftest.commit_setup(conftest.run_root_for(target_root, "story-001"),
                          "the record as the developer left it")


def run_dir_listing(run_dir: Path) -> dict[str, bytes]:
    return {str(path.relative_to(run_dir)): path.read_bytes()
            for path in sorted(run_dir.rglob("*")) if path.is_file()}


@pytest.mark.parametrize("spoil", [unparseable, removed],
                         ids=["unparseable", "removed"])
def test_a_pass_record_the_state_names_and_cannot_read_refuses_the_resume(
    governed_target, ceiling_harness, spoil, capsys,
):
    """The carried run's stop with its pass record spoiled and committed. The
    resume is refused naming the record, before anything is archived, moved,
    reset or invoked: no agent is run, no entry is opened, and the run
    directory — state.json among it — holds byte for byte what it held. The
    run below, differing in the record being left readable, is the control:
    it opens the entry."""
    run_dir = stopped_before_its_stage(governed_target, ceiling_harness,
                                       repairing(BEHAVIOUR_FINDING))
    committed(governed_target, spoil, record_path(run_dir))
    before = run_dir_listing(run_dir)
    capsys.readouterr()
    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS])
    assert code == 1
    assert runner.calls == []
    said = capsys.readouterr().err
    assert story_coordinator.repair_pass_result_file(ARTIFACT, 1) in said
    assert not story_coordinator.entry_dir(run_dir, 1).exists()
    assert run_dir_listing(run_dir) == before


def test_the_same_stop_with_its_record_readable_opens_the_entry(
    governed_target, ceiling_harness,
):
    """Control for the refusal above: the same commit with the record left
    readable, and the same resume proceeds and opens the entry the refused
    one did not."""
    run_dir = stopped_before_its_stage(governed_target, ceiling_harness,
                                       repairing(BEHAVIOUR_FINDING))
    committed(governed_target, left_readable, record_path(run_dir))
    assert not story_coordinator.entry_dir(run_dir, 1).exists()
    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS],
                                  edits=[the_named_file])
    assert code == 0, runner.calls
    assert story_coordinator.entry_dir(run_dir, 1).is_dir()


def test_a_pass_record_written_before_entries_were_recorded_ends_at_the_resume(
    governed_target, ceiling_harness,
):
    """The carried run's stop with the record stripped of the entry that
    wrote it and the verification that routed it, as a coordinator before
    story-255 wrote it. Read as judged, it ends: no grant, the edit undone,
    the record rendered nowhere, and the decision said. The carried run is
    the control."""
    run_dir = stopped_before_its_stage(governed_target, ceiling_harness,
                                       repairing(BEHAVIOUR_FINDING))
    older = {key: value for key, value in
             json.loads(record_text(run_dir)).items()
             if key not in (ENTRY, ROUTED_BY)}
    committed(governed_target, lambda path: path.write_text(
        json.dumps(older, indent=2) + "\n", encoding="utf-8"),
        record_path(run_dir))
    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS],
                                  edits=[the_named_file])
    assert code == 0, runner.calls
    assert since_the_resume(run_dir, GRANT_EVENT, WRITING) == []
    (reverted,) = since_the_resume(run_dir, REVERTED_EVENT, WRITING)
    assert NOTES in paths_named_in(reverted, (NOTES,))
    assert rendered_none(REPAIR_FIELD, runner.prompts[WRITING][0])
    assert not carried_now(run_dir, older)
    (decision,) = read_state(run_dir)["pass_carry"]
    assert events_text(run_dir).count(
        story_coordinator.pass_carry_line(decision)) == 1


# ==========================================================================
# A second resume decides the same way
# ==========================================================================


def carried_once(target, harness, verdicts, *, costs=None) -> Path:
    """The carried run's stop, resumed once into an entry whose writing stage
    is granted the notes and edits them, and which then stops again."""
    stopped_before_its_stage(target, harness, repairing(BEHAVIOUR_FINDING))
    code, runner, run_dir = drive(target, harness, verdicts,
                                  edits=[the_named_file], costs=costs)
    assert code == 2, runner.calls
    grants = since_the_resume(run_dir, GRANT_EVENT, WRITING)
    assert [paths_named_in(one, (NOTES,)) for one in grants] == [{NOTES}]
    assert read_state(run_dir)["resume_count"] == 1
    return run_dir


def test_a_carried_pass_whose_entry_stops_again_unjudged_carries_again(
    governed_target, ceiling_harness,
):
    """The second entry spends the ceiling at the writing stage, so the stage
    after it is refused before any verification of that entry. Resumed a
    second time there, the pass carries into the third entry: that stage is
    rendered the record, the record is live there, and both resumes' lines
    are in events.log. The run below, whose second entry judged the pass, is
    the control."""
    run_dir = carried_once(governed_target, ceiling_harness, [],
                           costs={WRITING: SPENT})
    state = read_state(run_dir)
    after = STAGE_NAMES[STAGE_NAMES.index(WRITING) + 1]
    assert state["current_stage"] == after
    assert state["verification_iterations"] == 0
    (first,) = state["pass_carry"]

    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS])
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES[STAGE_NAMES.index(after):]
    assert record_text(run_dir) in runner.prompts[after][0]
    assert not rendered_none(REPAIR_FIELD, runner.prompts[after][0])
    assert read_state(run_dir)["resume_count"] == 2
    assert carried_now(run_dir, json.loads(record_text(run_dir)))
    (second,) = read_state(run_dir)["pass_carry"]
    text = events_text(run_dir)
    for decision in (first, second):
        assert text.count(story_coordinator.pass_carry_line(decision)) == 1
    assert content(run_dir, NOTES) == NOTES_REPAIRED


def test_a_carried_pass_a_verification_judged_in_the_entry_it_was_carried_into_ends(
    governed_target, ceiling_harness,
):
    """The second entry runs the carried pass through to a verification,
    which judges the work unfinishable by retry and names the writing stage.
    Resumed a second time there, the pass ends: no grant, the edit undone,
    no stage rendered the record. The run above is the control."""
    run_dir = carried_once(governed_target, ceiling_harness,
                           [unfinishable(resume_stage=WRITING)])
    assert read_state(run_dir)["verification_iterations"] == 1
    a_developer_commits(governed_target)

    code, runner, run_dir = drive(governed_target, ceiling_harness, [PASS],
                                  edits=[the_named_file_again])
    assert code == 0, runner.calls
    assert runner.calls == STAGE_NAMES
    assert since_the_resume(run_dir, GRANT_EVENT, WRITING) == []
    (reverted,) = since_the_resume(run_dir, REVERTED_EVENT, WRITING)
    assert NOTES in paths_named_in(reverted, (NOTES,))
    assert content(run_dir, NOTES) != NOTES_REWORDED_AGAIN
    record = record_text(run_dir)
    for stage in STAGE_NAMES:
        assert record not in runner.prompts[stage][0], stage
    assert not carried_now(run_dir, json.loads(record))


# ==========================================================================
# Every reader of a live record reads a carried one, and none an ended one
# ==========================================================================

#: A decision a repair carries and the verdict that rejects it, both this
#: module's own input.
DECISION = {"question": "MARKER-QUESTION default or raise",
            "answer": "MARKER-ANSWER return the default",
            "source": "MARKER-SOURCE the helper beside it"}
DECIDED = {**BEHAVIOUR_FINDING, "location": f"{NOTES} ({SLUG})",
           story_coordinator.DECISION: DECISION}
REJECTING = {**PASS, story_coordinator.REJECTED_DECISIONS: [
    {"slug": SLUG, "reason": "MARKER-REJECTION the source says otherwise"}]}
DEFERRED = {**BEHAVIOUR_FINDING, "location": f"{NOTES} ({SLUG})"}


def repair_readers(run_dir: Path, state) -> list:
    """What each reader of a live repair record reads, called as the
    coordinator calls it for the stage the pass entered."""
    stages = WORKFLOW["stages"]
    return [
        story_coordinator._live_pass_record(run_dir, ARTIFACT, 1, state, 1),
        story_coordinator.repair_pass_grants(run_dir, stages, state, WRITING, 1),
        story_coordinator._repair_pass_findings(run_dir, stages, state,
                                                WRITING, 1),
        story_coordinator.judge_rejections(run_dir, VERIFYING, stages, state,
                                           1, REJECTING, (SLUG,),
                                           recording=False),
    ]


def correction_readers(run_dir: Path, state) -> list:
    """The same for a live correction record."""
    stages = WORKFLOW["stages"]
    return [
        story_coordinator._live_pass_record(run_dir, CORRECTION_ARTIFACT, 1,
                                            state, 1),
        story_coordinator.correction_pass_grants(run_dir, stages, state,
                                                 CORRECTION_ENTRY, 1),
        story_coordinator.postponed_repairs(run_dir, VERIFIER_STAGE, state, 1,
                                            PASS, (SLUG,)).findings,
    ]


READERS = {
    "repair": (lambda run_dir: write_repair_record(
        run_dir, findings=[{**DECIDED, "stage": WRITING}]), repair_readers),
    "correction": (lambda run_dir: write_correction_record(
        run_dir, **{story_coordinator.DEFERRED_REPAIRABLE_FINDINGS: [DEFERRED]}),
        correction_readers),
}


@pytest.mark.parametrize("judged", [False, True],
                         ids=["no verification judged it",
                              "a verification judged it"])
@pytest.mark.parametrize("kind", sorted(READERS))
def test_every_reader_of_a_live_record_reads_a_carried_one_and_none_an_ended_one(
    tmp_path, kind, judged,
):
    """The record of each kind, asked of every reader on the first attempt of
    the entry a resume opened: carried, because no verification judged the
    work after the one that routed it, every reader finds it — the record, the
    grant, the findings, the rejection matched or the postponed repair; ended,
    because one more verification judged it, none does. The carried case is
    the control for the ended one."""
    write, readers = READERS[kind]
    record = write(tmp_path)
    verifications = record[ROUTED_BY] + (1 if judged else 0)
    state = resumed(tmp_path, stopped_after(record, verifications=verifications))
    read = readers(tmp_path, state)
    if judged:
        assert not any(read), read
    else:
        assert all(read), read
