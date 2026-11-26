"""Independent validation for story-276: a resumed stage is judged on what its
stopped turn left, even when the turn's record is missing or other stages ran
in between.

When a run stops partway through one of a stage's turns and is resumed, the
harness judges that stage on everything the stopped turn changed. It does so
against a record, written as the turn began, of what the files held then, and
it puts an unneeded edit back from a copy of the stage's restricted files taken
at the same moment. A run stopped under a harness that wrote no such record,
or whose record was deleted by hand, used to be read as a stage that never
started: the resume took a fresh record from files that already held the
stopped edits, so those edits were never judged. Now the resume rebuilds the
missing record from the copy the stopped turn left, or, for a stage that keeps
no copy, from the snapshot of the tree it took before that attempt. And where a
resume enters at an earlier stage, so that other stages take turns before the
stopped one is reached, the stopped turn keeps what it began with except for
the files those stages recorded, which it takes as they then stand: their work
survives a revert, and the stopped edits to every other file are still judged.

What is driven here, each as a whole run through the coordinator with a fake
agent runner, unless it says it calls one function:

  * a run whose process died inside the writing stage, its turn reference
    then removed, resumed: a file the stopped invocation created where the
    stage may not create one stops the run, and an unneeded restricted edit it
    made is refused and put back to what the copy holds — with the rebuild
    said in events.log and recorded in the rebuilt reference;
  * the same rebuild for a paused run continued;
  * a stage with a create restriction and no revert check, rebuilt from the
    tree signature of the attempt it stopped in;
  * a stage the run stopped in before reaching it in that attempt, and a stage
    whose earlier turn ended with no reference left, each beginning a turn of
    its own rather than being judged against a copy an earlier turn left;
  * a documenter's stopped turn reached again after a resume entered at the
    writing stage: the file the stages between recorded is taken as it stands,
    so a refused and a routed revert leave their work in it, while the
    documenter's stopped edit to a file none of them recorded is still judged;
    the re-base is said once in events.log, and once only across a self-route;
  * the stops made for a turn reference missing during its turn, or
    unreadable, saying how to go on;
  * the rebuild, the marking and the re-base as functions, beside the inputs
    that make each do nothing.

The re-run of a check the stopped turn could not finish, its reference gone,
is driven in `tests/test_a_turn_is_judged_on_its_own_edits.py` beside the
re-run whose reference is unreadable; the suite census carried across the
upgrade is driven in `tests/test_suite_census.py` on its shared-directory
workflow.

The runs reuse the fixtures the turn-reference validation already runs on:
`tests/test_stage_baseline.py`'s target with a real pytest suite, its runner
and its edits, for the rebuild; and the pass-driven target and runner of
`tests/test_repair_pass.py` and `tests/test_pass_grants_expire_with_the_pass.py`,
with the documenter confined as the latter confines it, for the re-base. Every
stage name, artifact name and baseline directory is read off those fixtures'
definitions.

Every absence asserted here carries a control:

  * each "the resumed run judged the stopped edit" sits beside the identical
    resume through a coordinator that rebuilds nothing, where the creation is
    accepted, the unneeded edit stands with no verdict reached, and no rebuild
    is said in events.log;
  * "a stage not reached in the stopped attempt is not rebuilt" sits beside a
    coordinator that rebuilds from a signature of any attempt, and "a stage
    whose earlier turn ended is not rebuilt" beside one that rebuilds every
    stage — both of which judge the resumed turn against the earlier copy and
    permit what the real resume refuses;
  * "the stages between keep their work" sits beside a coordinator that never
    re-bases, which puts the file back to what the stopped turn began with;
    "the documenter's stopped edit to an unrecorded file is judged" beside one
    that ends every open turn when another begins, which leaves that edit
    standing; "the mark is cleared" and "re-based once" beside one that keeps
    the mark, which re-bases again across the self-route and lets the
    documenter's own edit through;
  * each function-level "nothing is rebuilt", "nothing is marked" and "nothing
    is re-based" sits beside the same call with the one obstacle removed,
    which does act.

Nothing here invokes a model, and nothing here resolves anything out of this
repository's commit graph.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import agent_runner
import conftest
import story_coordinator
from agent_runner import AgentResult, CapacityStop
from conftest import load_mutant

import test_a_turn_is_judged_on_its_own_edits as turns
import test_pass_grants_expire_with_the_pass as grants
import test_repair_pass as passes
import test_stage_baseline as baseline
from test_pass_grants_expire_with_the_pass import (  # noqa: F401 - fixtures used by name
    documenting_harness,
)
from test_repair_pass import (  # noqa: F401 - the fixtures the pass runs configure
    configured_workflow,
    governed_target,
)
from test_stage_baseline import (  # noqa: F401 - the real-suite target and harness
    harness_root as suite_harness,
    target as suite_target,
)

COORDINATOR_PATH = Path(story_coordinator.__file__).resolve()

# --------------------------------------------------------------------------
# Coordinators each lacking one behaviour this story added
# --------------------------------------------------------------------------

#: The rebuild's test of whether the stage was reached in the attempt and
#: entry the run stopped in. Removed, a tree signature from any attempt
#: serves, so a stage the stopped attempt never reached is rebuilt from the
#: copy an earlier turn of it left.
REACHED_IN_THE_STOPPED_ATTEMPT = (
    '    if (held.get("attempt"), held.get("entry")) != (attempt, entry):\n'
    "        return None\n")

#: The stage loop's re-base of an open turn it continues. Answered with
#: nothing, a marked turn is continued against what it began with whatever
#: other stages recorded since.
REBASES = ("                rebased = rebase_open_turn(run_dir, target_root, "
           "stage, stages)\n")

#: The stage loop's marking of every other open turn when a stage begins one,
#: replaced below by ending each of them: the alternative to marking, under
#: which the stopped turn is begun afresh when it is reached again.
MARKS_OPEN_TURNS = "                mark_open_turns(run_dir, stages, name)\n"
ENDS_OPEN_TURNS = (
    "                for _open_elsewhere in stages:\n"
    "                    if _open_elsewhere[\"name\"] != name:\n"
    "                        end_turn(run_dir, _open_elsewhere[\"name\"])\n")

#: The re-base's clearing of the mark it acted on. Kept, every later
#: continuation of the turn re-bases again.
CLEARS_THE_MARK = ("    rebased = {key: value for key, value in held.items() "
                   "if key != TURN_TURNS_BETWEEN}\n")


#: A resume rebuilding no missing reference, as before this story — shared
#: with the re-run case in the turn-reference module, which defines it.
without_the_rebuild = turns.without_the_rebuild


def rebuilding_from_any_attempt(tmp_path: Path):
    return load_mutant(COORDINATOR_PATH, [(REACHED_IN_THE_STOPPED_ATTEMPT, "")],
                       name="coordinator_rebuilding_from_any_attempt",
                       tmp_path=tmp_path)


def rebuilding_every_stage(tmp_path: Path):
    return load_mutant(
        COORDINATOR_PATH,
        [(turns.REBUILDS_THE_STOPPED_STAGE,
          "        for stopped_declaration in stages:\n")],
        name="coordinator_rebuilding_every_stage", tmp_path=tmp_path)


def never_rebasing(tmp_path: Path):
    return load_mutant(COORDINATOR_PATH,
                       [(REBASES, "                rebased = None\n")],
                       name="coordinator_never_rebasing", tmp_path=tmp_path)


def ending_open_turns(tmp_path: Path):
    return load_mutant(COORDINATOR_PATH, [(MARKS_OPEN_TURNS, ENDS_OPEN_TURNS)],
                       name="coordinator_ending_open_turns", tmp_path=tmp_path)


def keeping_the_mark(tmp_path: Path):
    return load_mutant(COORDINATOR_PATH,
                       [(CLEARS_THE_MARK, "    rebased = dict(held)\n")],
                       name="coordinator_keeping_the_mark", tmp_path=tmp_path)


# --------------------------------------------------------------------------
# The real-suite runs: the writing stage forbidden to create under the tests
# directory, with a revert check
# --------------------------------------------------------------------------

WRITING = baseline.WRITING
WRITING_STAGE = baseline.IMPLEMENTER_STAGE
STAGES = baseline.WORKFLOW["stages"]
BASELINE = baseline.BASELINE
PREFIX = baseline.PREFIX
PATHSPECS = story_coordinator.stage_baseline_requests(WRITING_STAGE)[BASELINE]

#: A test file beneath the prefix the writing stage may not create under,
#: which passes against every tree here, so nothing but the ownership check
#: has a reason to stop a run over it.
CREATED = f"{PREFIX}test_created_by_the_stopped_turn.py"
CREATED_TEXT = "def test_created_by_the_stopped_turn():\n    assert True\n"

# The premise every creation case rests on: the file lies where the stage may
# not create one, so a creation the turn made is the ownership check's.
assert any(r.governs(CREATED) for r in story_coordinator.restrictions_on(
    WRITING_STAGE)), CREATED


def creates_a_test(root: Path, run_dir: Path) -> dict:
    """A creation beneath the forbidden prefix, recorded as created. Written
    the same way each time, so a resumed invocation repeating it leaves the
    tree as the stopped one did."""
    baseline.write(root / CREATED, CREATED_TEXT)
    return {"modified": [], "created": [CREATED], "deleted": []}


def reference_path(run_dir: Path, stage: str = WRITING) -> Path:
    return run_dir / story_coordinator.turn_reference_file(stage)


def read_reference(run_dir: Path, stage: str = WRITING) -> dict:
    return json.loads(reference_path(run_dir, stage).read_text(encoding="utf-8"))


def copy_named(run_dir: Path) -> str:
    """The writing stage's copy as a rebuilt reference names it: its path
    relative to the run directory, read off the coordinator's own shaping."""
    return story_coordinator.stage_baseline_dir(
        run_dir, BASELINE, WRITING).relative_to(run_dir).as_posix()


def rebuild_said(run_dir: Path, stage: str, rebuilt_from: str) -> str:
    """The events.log line a rebuild of `stage` from `rebuilt_from` writes,
    composed by the coordinator's own note from those two values, so finding
    it in events.log says the rebuild named both. That the note does name
    them is asserted where it is used."""
    note = story_coordinator.rebuild_note(
        story_coordinator.RebuiltReference(stage, rebuilt_from))
    assert passes.paths_named_in(note, (stage, rebuilt_from)) \
        == {stage, rebuilt_from}, note
    return note


def events_text(run_dir: Path) -> str:
    return (run_dir / "events.log").read_text(encoding="utf-8")


def escalation_of(run_dir: Path) -> str:
    """The reason the run's last stop gave."""
    stops = [entry for entry in passes.history_of(run_dir)
             if entry["event"] == "escalated"]
    assert stops, "the run recorded no stop"
    return stops[-1]["message"]


def stopped_in_the_writing_stage(target_root: Path, harness: Path, edit) -> Path:
    """A run whose process died inside the writing stage's first invocation,
    after its edit and before the coordinator's checks on that turn, with the
    stage's turn reference then removed — as a harness older than story-270
    leaves a stopped turn, or a developer deleting it by hand does — and what
    the run left committed, as a resume of a run that recorded no stop
    requires. Returns the run directory."""
    with pytest.raises(KeyboardInterrupt):
        baseline.run(target_root, harness, {WRITING: [edit]},
                     interrupt=(WRITING, 1))
    run_dir = baseline.run_dir_of(target_root)
    assert baseline.state_of(target_root)["status"] == "running"
    # This harness took one as the turn began; the resume finds none.
    assert reference_path(run_dir).is_file()
    reference_path(run_dir).unlink()
    conftest.commit_setup(baseline.worked_in(target_root),
                          "what the resumed run starts from")
    return run_dir


def resumed(target_root: Path, harness: Path, edit, coordinator=story_coordinator,
            start_stage: str | None = None):
    runner = baseline.Runner(target_root, {WRITING: [edit]})
    code = coordinator.run_story("story-001", harness, target_root, runner,
                                 start_stage)
    return code, runner


# --------------------------------------------------------------------------
# A resumed re-entry rebuilds the missing reference from the copy
# --------------------------------------------------------------------------


def test_a_creation_the_stopped_invocation_made_stops_the_resumed_run(
    suite_target, suite_harness,
):
    """The stopped invocation created a test file where the stage may not
    create one; the resumed invocation's record names it as created. The
    resume rebuilds the reference from the copy the stopped turn left, which
    does not hold the file, so the turn created it and the run stops naming
    it — not for the missing reference. The rebuilt reference records the copy
    it was rebuilt from, and events.log says so."""
    run_dir = stopped_in_the_writing_stage(suite_target, suite_harness,
                                           creates_a_test)
    code, runner = resumed(suite_target, suite_harness, creates_a_test)

    assert code == 2, runner.calls
    assert runner.calls == [WRITING]
    assert baseline.state_of(suite_target)["status"] == "escalated"
    assert passes.paths_named_in(escalation_of(run_dir), (CREATED,)) \
        == {CREATED}

    reference = read_reference(run_dir)
    assert reference[story_coordinator.TURN_REBUILT_FROM] == copy_named(run_dir)
    assert CREATED not in reference["paths"]
    assert rebuild_said(run_dir, WRITING, copy_named(run_dir)) \
        in events_text(run_dir)


def test_without_the_rebuild_that_creation_was_accepted(
    suite_target, suite_harness, tmp_path,
):
    """The control: the same resume through a coordinator that rebuilds
    nothing begins a fresh turn over the tree the stopped invocation left, so
    the creation is held as the turn begins, nothing stops the run, it
    completes, and no rebuild is said."""
    run_dir = stopped_in_the_writing_stage(suite_target, suite_harness,
                                           creates_a_test)
    code, runner = resumed(suite_target, suite_harness, creates_a_test,
                           coordinator=without_the_rebuild(tmp_path))

    assert code == 0, runner.calls
    assert baseline.state_of(suite_target)["status"] == "completed"
    reference = read_reference(run_dir)
    assert story_coordinator.TURN_REBUILT_FROM not in reference
    assert CREATED in reference["paths"]
    assert rebuild_said(run_dir, WRITING, copy_named(run_dir)) \
        not in events_text(run_dir)


def test_an_unneeded_edit_the_stopped_invocation_made_is_refused_and_put_back(
    suite_target, suite_harness,
):
    """The stopped invocation appended a fixture nothing uses to a restricted
    file; the resumed invocation's record names it. Judged against the rebuilt
    reference, the edit is this turn's, the suite passes with it reverted, so
    it is refused and the file is put back to what the copy holds — and the
    run completes rather than stopping for the missing reference."""
    run_dir = stopped_in_the_writing_stage(suite_target, suite_harness,
                                           baseline.appends_an_unused_fixture)
    code, runner = resumed(suite_target, suite_harness,
                           baseline.appends_an_unused_fixture)

    assert code == 0, runner.calls
    assert baseline.state_of(suite_target)["status"] == "completed"
    record = baseline.record_of(suite_target)
    assert record["ran"] is True
    assert record["permitted"] is False
    assert record["paths"] == ["tests/conftest.py"]
    assert record["reverted"]["restored"] == ["tests/conftest.py"]
    assert (baseline.worked_in(suite_target) / "tests" / "conftest.py") \
        .read_text(encoding="utf-8") == baseline.TESTS_CONFTEST_AT_HEAD
    assert (baseline.baseline_at(suite_target) / "tests" / "conftest.py") \
        .read_text(encoding="utf-8") == baseline.TESTS_CONFTEST_AT_HEAD
    assert rebuild_said(run_dir, WRITING, copy_named(run_dir)) \
        in events_text(run_dir)


def test_without_the_rebuild_that_edit_was_never_judged(
    suite_target, suite_harness, tmp_path,
):
    """The control: through a coordinator that rebuilds nothing the same
    resume begins a fresh turn over the edit, so no revert check is decided,
    and the unused fixture stands in the tree."""
    stopped_in_the_writing_stage(suite_target, suite_harness,
                                 baseline.appends_an_unused_fixture)
    code, runner = resumed(suite_target, suite_harness,
                           baseline.appends_an_unused_fixture,
                           coordinator=without_the_rebuild(tmp_path))

    assert code == 0, runner.calls
    assert not (baseline.run_dir_of(suite_target) / baseline.ARTIFACT).exists()
    assert (baseline.worked_in(suite_target) / "tests" / "conftest.py") \
        .read_text(encoding="utf-8") == baseline.TESTS_CONFTEST_WITH_FIXTURE


# --------------------------------------------------------------------------
# A paused run continued rebuilds it too
# --------------------------------------------------------------------------


class PausingRunner(baseline.Runner):
    """The real-suite runner, whose first invocation of the writing stage
    makes its edit and writes its record, then reports that capacity ran out
    with no time at which it resets — so the run pauses there, and commits
    what it left."""

    def __call__(self, prompt, *, stage, **keywords):
        result = super().__call__(prompt, stage=stage, **keywords)
        if stage == WRITING and self.calls.count(WRITING) == 1:
            return AgentResult(
                ok=False, result_text=f"{stage} stopped",
                capacity=CapacityStop(signal=agent_runner.CAPACITY_FLAGS[0]))
        return result


def paused_in_the_writing_stage(target_root: Path, harness: Path) -> Path:
    """A run paused inside the writing stage's turn after that invocation
    created the forbidden file, with the turn reference then removed and the
    removal committed. Returns the run directory."""
    runner = PausingRunner(target_root, {WRITING: [creates_a_test]})
    slept: list = []
    code = story_coordinator.run_story("story-001", harness, target_root,
                                       runner, sleep=slept.append)
    assert code == story_coordinator.PAUSE_EXIT_CODE, runner.calls
    assert baseline.state_of(target_root)["status"] == "paused"
    run_dir = baseline.run_dir_of(target_root)
    reference_path(run_dir).unlink()
    conftest.commit_setup(baseline.worked_in(target_root),
                          "the reference removed while the run was paused")
    return run_dir


def test_a_paused_run_continued_rebuilds_the_reference_and_stops_on_the_creation(
    suite_target, suite_harness,
):
    run_dir = paused_in_the_writing_stage(suite_target, suite_harness)
    code, runner = resumed(suite_target, suite_harness, creates_a_test)

    assert code == 2, runner.calls
    assert runner.calls == [WRITING]
    assert passes.paths_named_in(escalation_of(run_dir), (CREATED,)) \
        == {CREATED}
    assert read_reference(run_dir)[story_coordinator.TURN_REBUILT_FROM] \
        == copy_named(run_dir)
    assert rebuild_said(run_dir, WRITING, copy_named(run_dir)) \
        in events_text(run_dir)


def test_without_the_rebuild_the_paused_runs_creation_was_accepted(
    suite_target, suite_harness, tmp_path,
):
    """The control: the same paused run continued through a coordinator that
    rebuilds nothing completes with the creation in place."""
    paused_in_the_writing_stage(suite_target, suite_harness)
    code, runner = resumed(suite_target, suite_harness, creates_a_test,
                           coordinator=without_the_rebuild(tmp_path))

    assert code == 0, runner.calls
    assert (baseline.worked_in(suite_target) / CREATED).read_text(
        encoding="utf-8") == CREATED_TEXT


# --------------------------------------------------------------------------
# A stage with restrictions and no revert check is rebuilt from its signature
# --------------------------------------------------------------------------

#: The real-suite workflow with the writing stage's revert check taken off:
#: it keeps its changed-files record and its create restriction, and no copy
#: of what its restricted files held.
NO_COPY_WORKFLOW = json.loads(json.dumps(baseline.WORKFLOW))
for _stage in NO_COPY_WORKFLOW["stages"]:
    if _stage["name"] == WRITING:
        del _stage["revert_check"]
NO_COPY_WORKFLOW["name"] = "resumed-turn-without-a-copy"
NO_COPY_STAGE = next(s for s in NO_COPY_WORKFLOW["stages"]
                     if s["name"] == WRITING)

# The premises: the stage still records its changes and may not create under
# the prefix, and declares no revert check.
assert NO_COPY_STAGE.get("changed_files") and NO_COPY_STAGE["may_not_create"]
assert "revert_check" not in NO_COPY_STAGE


@pytest.fixture
def no_copy_harness(tmp_path: Path, suite_target: Path) -> Path:
    harness = conftest.materialize_workflow(NO_COPY_WORKFLOW,
                                            tmp_path / "no-copy-harness")
    passes.configure(suite_target, workflow=NO_COPY_WORKFLOW["name"])
    return harness


def test_a_stage_keeping_no_copy_is_rebuilt_from_its_signature_and_stops_on_the_creation(
    suite_target, no_copy_harness,
):
    run_dir = stopped_in_the_writing_stage(suite_target, no_copy_harness,
                                           creates_a_test)
    code, runner = resumed(suite_target, no_copy_harness, creates_a_test)

    assert code == 2, runner.calls
    assert passes.paths_named_in(escalation_of(run_dir), (CREATED,)) \
        == {CREATED}
    signature = story_coordinator.stage_signature_file(WRITING)
    reference = read_reference(run_dir)
    assert reference[story_coordinator.TURN_REBUILT_FROM] == signature
    assert CREATED not in reference["paths"]
    assert rebuild_said(run_dir, WRITING, signature) in events_text(run_dir)


def test_without_the_rebuild_that_stages_creation_was_accepted(
    suite_target, no_copy_harness, tmp_path,
):
    """The control: the same resume through a coordinator that rebuilds
    nothing begins a fresh turn holding the creation, and completes."""
    run_dir = stopped_in_the_writing_stage(suite_target, no_copy_harness,
                                           creates_a_test)
    code, runner = resumed(suite_target, no_copy_harness, creates_a_test,
                           coordinator=without_the_rebuild(tmp_path))

    assert code == 0, runner.calls
    assert baseline.state_of(suite_target)["status"] == "completed"
    assert CREATED in read_reference(run_dir)["paths"]


# --------------------------------------------------------------------------
# A stage with no stopped turn to judge begins a turn of its own
# --------------------------------------------------------------------------


def stopped_before_the_retry_reached_the_writing_stage(
    target_root: Path, harness: Path, monkeypatch,
) -> Path:
    """Attempt 1 makes the forced repair and its turn ends; the verdict sends
    the work back to the writing stage, and the process dies as attempt 2
    reaches that stage, before anything of the stage's is taken for it — so
    the run stopped in the stage without reaching it in that attempt. The
    stage's reference, ended, is then removed, as a harness that took none
    leaves it, and what the run left is committed. Returns the run
    directory."""
    capture = story_coordinator.capture_tree_signature

    def dies_as_the_retry_reaches_the_stage(run_dir, tree, stage_name, attempt,
                                           entry, **keywords):
        if stage_name == WRITING and attempt == 2:
            raise KeyboardInterrupt("the process died before the retry ran")
        return capture(run_dir, tree, stage_name, attempt, entry, **keywords)

    monkeypatch.setattr(story_coordinator, "capture_tree_signature",
                        dies_as_the_retry_reaches_the_stage)
    with pytest.raises(KeyboardInterrupt):
        baseline.run(target_root, harness, {WRITING: [baseline.forced_repair]},
                     [baseline.FAIL, baseline.PASS])
    monkeypatch.setattr(story_coordinator, "capture_tree_signature", capture)

    run_dir = baseline.run_dir_of(target_root)
    state = baseline.state_of(target_root)
    assert (state["current_stage"], state["retry_count"]) == (WRITING, 1)
    assert json.loads((run_dir / story_coordinator.stage_signature_file(
        WRITING)).read_text(encoding="utf-8"))["attempt"] == 1
    # The copy the earlier turn left holds what that turn began with.
    assert (baseline.baseline_at(target_root) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_AT_HEAD
    reference_path(run_dir).unlink()
    conftest.commit_setup(baseline.worked_in(target_root),
                          "what the resumed run starts from")
    return run_dir


def test_a_stage_not_reached_in_the_stopped_attempt_begins_a_turn_of_its_own(
    suite_target, suite_harness, monkeypatch,
):
    """Resumed, the writing stage — the stage the run stopped in, with no
    reference, and a signature naming attempt 1 rather than the attempt the
    run stopped in — begins a turn of its own over attempt 1's repair. Its
    unforced addition is judged against that, refused and undone, and the
    repair stays. Nothing is rebuilt."""
    run_dir = stopped_before_the_retry_reached_the_writing_stage(
        suite_target, suite_harness, monkeypatch)
    code, runner = resumed(suite_target, suite_harness,
                           baseline.appends_free_coverage)

    assert code == 0, runner.calls
    record = baseline.record_of(suite_target)
    assert record["permitted"] is False
    assert record["reverted"]["restored"] == ["tests/test_app.py"]
    assert (baseline.worked_in(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_REPAIRED
    assert story_coordinator.TURN_REBUILT_FROM not in read_reference(run_dir)
    assert rebuild_said(run_dir, WRITING, copy_named(run_dir)) \
        not in events_text(run_dir)


def test_rebuilding_from_a_signature_of_any_attempt_would_have_judged_it_against_the_earlier_copy(
    suite_target, suite_harness, monkeypatch, tmp_path,
):
    """The control: through a coordinator whose rebuild takes a signature of
    any attempt, the same resume rebuilds the reference from the copy attempt
    1's turn left, so the addition is judged against the file from before the
    repair, the revert takes the repair with it, the suite fails, and the
    addition is permitted to stand."""
    run_dir = stopped_before_the_retry_reached_the_writing_stage(
        suite_target, suite_harness, monkeypatch)
    code, runner = resumed(suite_target, suite_harness,
                           baseline.appends_free_coverage,
                           coordinator=rebuilding_from_any_attempt(tmp_path))

    assert code == 0, runner.calls
    assert baseline.record_of(suite_target)["permitted"] is True
    assert (baseline.worked_in(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_WITH_FREE_COVERAGE
    assert rebuild_said(run_dir, WRITING, copy_named(run_dir)) \
        in events_text(run_dir)


def ended_with_no_reference_left(target_root: Path, harness: Path) -> Path:
    """The writing stage's turn makes the forced repair and ends; the run is
    interrupted in the stage after it; the writing stage's reference is then
    removed, as a harness that took none leaves a turn that ended, and what
    the run left is committed."""
    turns.stopped_after_the_writing_stages_turn(target_root, harness)
    run_dir = baseline.run_dir_of(target_root)
    assert read_reference(run_dir)[story_coordinator.TURN_ENDED] is True
    reference_path(run_dir).unlink()
    conftest.commit_setup(baseline.worked_in(target_root),
                          "the ended turn's reference removed")
    return run_dir


def test_a_stage_whose_turn_ended_with_no_reference_left_begins_a_turn_of_its_own(
    suite_target, suite_harness,
):
    """Resumed at the writing stage, which is not the stage the run stopped
    in, the stage begins a turn of its own over its earlier repair: its
    unforced addition is refused and undone, and the repair stays."""
    ended_with_no_reference_left(suite_target, suite_harness)
    code, runner = resumed(suite_target, suite_harness,
                           baseline.appends_free_coverage, start_stage=WRITING)

    assert code == 0, runner.calls
    assert runner.calls[0] == WRITING
    record = baseline.record_of(suite_target)
    assert record["permitted"] is False
    assert (baseline.worked_in(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_REPAIRED


def test_rebuilding_every_stage_would_have_judged_that_turn_against_the_earlier_copy(
    suite_target, suite_harness, tmp_path,
):
    """The control: through a coordinator that rebuilds every stage's missing
    reference rather than only the stopped stage's, the writing stage is
    rebuilt from the copy its ended turn left, so the addition is judged
    against the file from before the repair and is permitted to stand."""
    ended_with_no_reference_left(suite_target, suite_harness)
    code, runner = resumed(suite_target, suite_harness,
                           baseline.appends_free_coverage,
                           coordinator=rebuilding_every_stage(tmp_path),
                           start_stage=WRITING)

    assert code == 0, runner.calls
    assert baseline.record_of(suite_target)["permitted"] is True
    assert (baseline.worked_in(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_WITH_FREE_COVERAGE


# --------------------------------------------------------------------------
# A stop on the reference says how to go on
# --------------------------------------------------------------------------


def way_on(damage: str) -> str:
    """What the stop made for a damaged reference must say about going on,
    read off the coordinator's declarations."""
    return (story_coordinator.MISSING_REFERENCE_WAY_ON
            if damage == turns.DELETED
            else story_coordinator.UNREADABLE_REFERENCE_WAY_ON)


@pytest.mark.parametrize("damage", sorted(turns.DAMAGES))
def test_the_revert_checks_stop_on_the_reference_says_how_to_go_on(
    damage, suite_target, suite_harness,
):
    turns.stopped_on_a_damaged_reference(suite_target, suite_harness,
                                         turns.DAMAGES[damage])
    assert way_on(damage) in baseline.record_of(suite_target)["reason"]
    _, summary = baseline.evidence(suite_target)
    assert way_on(damage) in summary


@pytest.mark.parametrize("damage", sorted(turns.DAMAGES))
def test_the_ownership_checks_stop_on_the_reference_says_how_to_go_on(
    damage, governed_target, documenting_harness,
):
    code, runner, run_dir = turns.drive(
        story_coordinator, governed_target, documenting_harness,
        turns.REPAIR_THEN_CORRECTION,
        documenter_edits=[None, turns.creates_the_granted_file,
                          turns.damages_its_reference_and_still_names_the_creation(
                              governed_target, turns.DAMAGES[damage])])
    assert code == 2, runner.calls
    assert way_on(damage) in escalation_of(run_dir)


# --------------------------------------------------------------------------
# Other stages' turns between a stopped turn and its continuation
#
# The documenter is confined, with a revert check over everything outside its
# directory, and the writing stage is freed of its restrictions so the notes
# are its to change. The documenter's first invocation rewords the notes and
# a second file and the process dies before its checks; the run is resumed at
# the writing stage, which repairs the notes, and runs forward through the
# validating stage to the documenter, whose turn is still open.
# --------------------------------------------------------------------------

PASS_WRITING = passes.WRITING
VALIDATING = passes.VALIDATING
DOCUMENTING = passes.DOCUMENTING
NOTES = passes.NOTES
OTHER_NOTES = passes.OTHER_NOTES
BETWEEN = (PASS_WRITING, VALIDATING)


def documenter_confined_and_writer_free(stage: dict) -> None:
    grants.confine_the_documenter(stage)
    if stage["name"] == PASS_WRITING:
        stage.pop("may_only_change", None)
        stage.pop("revert_check", None)


def with_a_self_route_too(stage: dict) -> None:
    documenter_confined_and_writer_free(stage)
    if stage["name"] == DOCUMENTING:
        stage["max_self_routes"] = 1


@pytest.fixture
def rebase_harness(tmp_path, governed_target) -> Path:
    return grants.probe_harness_named(tmp_path, governed_target,
                                      "resumed-turn-rebase",
                                      documenter_confined_and_writer_free)


@pytest.fixture
def self_routing_rebase_harness(tmp_path, governed_target) -> Path:
    return grants.probe_harness_named(tmp_path, governed_target,
                                      "resumed-turn-rebase-self-routing",
                                      with_a_self_route_too)


# The premises: both files lie outside the documenter's confinement, so its
# edits to them are put to its revert check; and the writing stage, freed,
# has no check of its own to put its repair of the notes back.
for _governed in (NOTES, OTHER_NOTES):
    assert not _governed.startswith(turns.CONFINED_TO), _governed


def rewords_both(tree: Path) -> dict:
    passes.write(tree / NOTES, passes.NOTES_REWORDED_AGAIN)
    passes.write(tree / OTHER_NOTES, passes.OTHER_NOTES_REWORDED)
    return {"modified": [NOTES, OTHER_NOTES], "created": [], "deleted": []}


def rewords_the_notes_and_records_only_the_other(tree: Path) -> dict:
    """A resumed invocation whose record leaves out the notes it rewords, so
    it is sent back to name them."""
    passes.write(tree / NOTES, passes.NOTES_REWORDED_AGAIN)
    return {"modified": [OTHER_NOTES], "created": [], "deleted": []}


def records_both(tree: Path) -> dict:
    return {"modified": [NOTES, OTHER_NOTES], "created": [], "deleted": []}


class StoppingRunner(grants.DocumentingRunner):
    """The documenting runner, raising after the documenter's first
    invocation has edited and written its record — a process that died
    there, before the coordinator's checks on that turn."""

    def __call__(self, prompt, *, stage, cwd, **keywords):
        result = super().__call__(prompt, stage=stage, cwd=cwd, **keywords)
        if stage == DOCUMENTING and self.calls.count(DOCUMENTING) == 1:
            raise KeyboardInterrupt(f"{stage} interrupted")
        return result


def documenter_stopped(target_root: Path, harness: Path) -> Path:
    """The documenter's turn stopped after it reworded both files, and what
    the run left committed. Returns the run directory."""
    runner = StoppingRunner(target_root, [passes.PASS], [None], [rewords_both])
    with pytest.raises(KeyboardInterrupt):
        story_coordinator.run_story("story-001", harness, target_root, runner)
    run_dir = passes.run_dir_of(target_root)
    held = read_reference(run_dir, DOCUMENTING)
    assert held[story_coordinator.TURN_ENDED] is False
    conftest.commit_setup(conftest.run_root_for(target_root),
                          "what the resumed run starts from")
    return run_dir


def resumed_at_the_writing_stage(module, target_root: Path, harness: Path,
                                 documenter_edits: list):
    runner = grants.DocumentingRunner(target_root, [passes.PASS],
                                      [passes.the_named_file], documenter_edits)
    code = module.run_story("story-001", harness, target_root, runner,
                            PASS_WRITING)
    return code, runner, passes.run_dir_of(target_root)


def rebase_said(run_dir: Path) -> str:
    """The events.log line a re-base of the documenter's turn writes, composed
    by the coordinator's own note from the stages between and the files their
    records name, read off those records. That the note names each of them is
    asserted here."""
    by_stage = {stage["name"]: stage for stage in passes.WORKFLOW["stages"]}
    taken = tuple(sorted(story_coordinator.recorded_by_all_stages(
        run_dir, [by_stage[name] for name in BETWEEN])))
    assert NOTES in taken and OTHER_NOTES not in taken, taken
    note = story_coordinator.rebase_note(
        story_coordinator.Rebase(DOCUMENTING, BETWEEN, taken))
    named = (DOCUMENTING, *BETWEEN, *taken)
    assert passes.paths_named_in(note, named) == set(named), note
    assert passes.paths_named_in(note, (OTHER_NOTES,)) == set(), note
    return note


def rebased_run(module, target_root, harness, monkeypatch, tmp_path, *,
                needed: bool = False):
    documenter_stopped(target_root, harness)
    log = turns.watch_revert_clones(monkeypatch, module, tmp_path, needed=needed)
    code, runner, run_dir = resumed_at_the_writing_stage(
        module, target_root, harness, [rewords_both])
    return code, runner, run_dir, log


def test_the_stages_between_keep_their_work_through_a_refused_revert(
    governed_target, rebase_harness, monkeypatch, tmp_path,
):
    """The documenter's resumed turn rewords both files again, unneeded, and
    is refused. The notes, which the writing stage recorded, are put back to
    the writing stage's repair — in the clone the verdict was taken in and in
    the tree — while the second file, which no stage between recorded, is
    judged against what the stopped turn began with and put back to it. The
    re-base is said once in events.log and its mark is cleared."""
    code, runner, run_dir, log = rebased_run(
        story_coordinator, governed_target, rebase_harness, monkeypatch,
        tmp_path)

    assert code == 0, runner.calls
    assert runner.calls == [PASS_WRITING, VALIDATING, DOCUMENTING,
                            passes.VERIFYING]
    record = turns.documenter_record(run_dir)
    assert record["permitted"] is False
    assert sorted(record["paths"]) == sorted([NOTES, OTHER_NOTES])
    assert sorted(record["reverted"]["restored"]) == sorted([NOTES, OTHER_NOTES])
    assert turns.clone_contents(log) == [passes.NOTES_REPAIRED]
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED
    assert passes.content(run_dir, OTHER_NOTES) == passes.OTHER_NOTES_AT_HEAD
    assert turns.discarded(run_dir) == passes.NOTES_REWORDED_AGAIN

    assert events_text(run_dir).count(rebase_said(run_dir)) == 1
    assert story_coordinator.TURN_TURNS_BETWEEN \
        not in read_reference(run_dir, DOCUMENTING)


def test_the_stages_between_keep_their_work_through_a_routed_revert(
    governed_target, rebase_harness, monkeypatch, tmp_path,
):
    """The same run with the suite failing once the documenter's edits are
    reverted, so they were needed — and undone anyway, because the
    documenter's confinement routes its necessary outside edits to the stage
    that owns them. The routed revert puts the notes back to the writing
    stage's repair, as the refused one does."""
    code, runner, run_dir, log = rebased_run(
        story_coordinator, governed_target, rebase_harness, monkeypatch,
        tmp_path, needed=True)

    assert code == 0, runner.calls
    record = turns.documenter_record(run_dir)
    assert record["permitted"] is True
    assert record["routed"]
    assert NOTES in record["reverted"]["restored"]
    assert turns.clone_contents(log) == [passes.NOTES_REPAIRED]
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED


def test_without_the_rebase_the_revert_lost_the_writing_stages_work(
    governed_target, rebase_harness, monkeypatch, tmp_path,
):
    """The control: through a coordinator that never re-bases, the same run
    judges the notes against what the documenter's stopped turn began with,
    so the revert puts them back to the text from before the writing stage's
    repair, in the clone and in the tree. Both stages between marked the
    turn, and the marks were never acted on, nor the re-base said."""
    code, runner, run_dir, log = rebased_run(
        never_rebasing(tmp_path), governed_target, rebase_harness, monkeypatch,
        tmp_path)

    assert code == 0, runner.calls
    assert turns.clone_contents(log) == [passes.NOTES_AT_HEAD]
    assert passes.content(run_dir, NOTES) == passes.NOTES_AT_HEAD
    assert read_reference(run_dir, DOCUMENTING)[
        story_coordinator.TURN_TURNS_BETWEEN] == list(BETWEEN)
    assert rebase_said(run_dir) not in events_text(run_dir)


def test_ending_the_stopped_turn_instead_would_have_left_its_edit_to_the_other_file_unjudged(
    governed_target, rebase_harness, monkeypatch, tmp_path,
):
    """The control for the second file: through a coordinator that ends every
    open turn when another stage begins one, the documenter begins a fresh
    turn over its own stopped edit, so only the notes are judged and the
    second file keeps the rewording the stopped invocation made."""
    code, runner, run_dir, _ = rebased_run(
        ending_open_turns(tmp_path), governed_target, rebase_harness,
        monkeypatch, tmp_path)

    assert code == 0, runner.calls
    assert turns.documenter_record(run_dir)["paths"] == [NOTES]
    assert passes.content(run_dir, OTHER_NOTES) == passes.OTHER_NOTES_REWORDED


def self_routed_after_the_rebase(module, target_root, harness, monkeypatch,
                                 tmp_path):
    documenter_stopped(target_root, harness)
    turns.watch_revert_clones(monkeypatch, module, tmp_path)
    return resumed_at_the_writing_stage(
        module, target_root, harness,
        [rewords_the_notes_and_records_only_the_other, records_both])


def test_the_turn_is_re_based_once_across_a_self_route(
    governed_target, self_routing_rebase_harness, monkeypatch, tmp_path,
):
    """The documenter's resumed invocation rewords the notes and leaves them
    out of its record, so it is sent back once to name them. The re-base is
    made at the first continuation and said once; the second invocation is
    judged against it, so the documenter's rewording of the notes is refused
    and the writing stage's repair stays."""
    code, runner, run_dir = self_routed_after_the_rebase(
        story_coordinator, governed_target, self_routing_rebase_harness,
        monkeypatch, tmp_path)

    assert code == 0, runner.calls
    assert runner.calls.count(DOCUMENTING) == 2
    assert events_text(run_dir).count(rebase_said(run_dir)) == 1
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED
    assert passes.content(run_dir, OTHER_NOTES) == passes.OTHER_NOTES_AT_HEAD


def test_keeping_the_mark_would_have_re_based_again_and_let_the_documenters_edit_through(
    governed_target, self_routing_rebase_harness, monkeypatch, tmp_path,
):
    """The control: through a coordinator whose re-base keeps its mark, the
    self-routed invocation re-bases again, taking the notes as the
    documenter's own first resumed invocation left them — so that rewording
    is never judged and stands, and the re-base is said twice."""
    code, runner, run_dir = self_routed_after_the_rebase(
        keeping_the_mark(tmp_path), governed_target,
        self_routing_rebase_harness, monkeypatch, tmp_path)

    assert code == 0, runner.calls
    assert runner.calls.count(DOCUMENTING) == 2
    assert events_text(run_dir).count(rebase_said(run_dir)) == 2
    assert passes.content(run_dir, NOTES) == passes.NOTES_REWORDED_AGAIN


# --------------------------------------------------------------------------
# The rebuild, the marking and the re-base, each as one function
# --------------------------------------------------------------------------


def rebuild(run_dir: Path, target_root: Path, stage: dict = WRITING_STAGE,
            attempt: int = 1, entry: int = 0):
    return story_coordinator.rebuild_turn_reference(
        run_dir, target_root, stage, STAGES, attempt, entry)


@pytest.fixture
def stopped_turn(suite_target: Path, tmp_path: Path):
    """What a writing stage's stopped turn leaves a resume to rebuild from:
    the signature and the copy taken as attempt 1's turn began in entry 0,
    the turn's edits made in the tree after them, and no turn reference.
    Returns the run directory, the signature and the copy."""
    run_dir = tmp_path / "stopped-run"
    began_with = story_coordinator.capture_tree_signature(
        run_dir, suite_target, WRITING, 1, 0, accounted_for=set())
    copy = story_coordinator.capture_stage_baseline(
        run_dir, suite_target, BASELINE, WRITING, PATHSPECS, accounted_for=set())
    baseline.forced_repair(suite_target, run_dir)
    creates_a_test(suite_target, run_dir)
    return run_dir, began_with, copy


def test_a_missing_reference_is_rebuilt_from_the_copy_the_stopped_turn_left(
    suite_target, stopped_turn,
):
    """A restricted file the copy holds is held at the copy's content, a
    restricted file it does not hold did not exist as the turn began, and an
    unrestricted file is held as the tree now holds it — so what the turn
    changed among its restricted files reads as changed. The copy is left as
    the turn left it, and the reference is written open, naming the copy."""
    run_dir, began_with, copy = stopped_turn
    held_before = baseline.contents_of(copy)
    rebuilt = rebuild(run_dir, suite_target)

    assert rebuilt.stage == WRITING
    assert rebuilt.rebuilt_from == copy.relative_to(run_dir).as_posix()
    reference = read_reference(run_dir)
    assert reference[story_coordinator.TURN_ENDED] is False
    assert reference[story_coordinator.TURN_REBUILT_FROM] == rebuilt.rebuilt_from
    now = story_coordinator.tree_signature(suite_target)
    paths = reference["paths"]
    assert paths["tests/test_app.py"] == began_with["tests/test_app.py"]
    assert paths["tests/test_app.py"] != now["tests/test_app.py"]
    assert CREATED not in paths
    assert CREATED in now
    assert paths["src/app.py"] == now["src/app.py"]
    assert paths["src/app.py"] != began_with["src/app.py"]
    assert baseline.contents_of(copy) == held_before

    changes = story_coordinator.turn_changes(
        run_dir, suite_target, WRITING, []).changes
    assert "tests/test_app.py" in changes.modified
    assert CREATED in changes.created
    assert "src/app.py" not in changes.modified


def test_a_stage_keeping_no_copy_is_rebuilt_from_the_signature_of_the_stopped_attempt(
    suite_target, stopped_turn,
):
    run_dir, began_with, _ = stopped_turn
    rebuilt = rebuild(run_dir, suite_target, NO_COPY_STAGE)

    signature = story_coordinator.stage_signature_file(WRITING)
    assert rebuilt.rebuilt_from == signature
    reference = read_reference(run_dir)
    assert reference[story_coordinator.TURN_REBUILT_FROM] == signature
    assert reference["paths"] == began_with


def _signature_aside(run_dir: Path, copy: Path):
    path = run_dir / story_coordinator.stage_signature_file(WRITING)
    aside = path.with_name(path.name + ".aside")
    path.rename(aside)
    return {}, lambda: aside.rename(path)


def _copy_aside(run_dir: Path, copy: Path):
    aside = copy.with_name(copy.name + ".aside")
    copy.rename(aside)
    return {}, lambda: aside.rename(copy)


#: Each input under which a resume has no stopped turn to rebuild, as what to
#: hand the rebuild and how to take the obstacle away again.
NOTHING_TO_REBUILD = {
    "a signature naming another attempt":
        lambda run_dir, copy: ({"attempt": 2}, lambda: None),
    "a signature naming another entry":
        lambda run_dir, copy: ({"entry": 1}, lambda: None),
    "no signature": _signature_aside,
    "no copy, where the stage declares a revert check": _copy_aside,
    "a stage declaring neither a record nor a revert check":
        lambda run_dir, copy: ({"stage": {"name": WRITING}}, lambda: None),
}


@pytest.mark.parametrize("obstacle", sorted(NOTHING_TO_REBUILD))
def test_nothing_is_rebuilt_where_there_is_no_stopped_turn_to_judge(
    obstacle, suite_target, stopped_turn,
):
    """Each obstacle leaves the rebuild answering nothing and writing no
    reference, so the stage begins a turn of its own. The control, in the
    same test, is the same call with that one obstacle taken away, which
    rebuilds."""
    run_dir, _, copy = stopped_turn
    given, take_away = NOTHING_TO_REBUILD[obstacle](run_dir, copy)
    assert rebuild(run_dir, suite_target, **given) is None
    assert not reference_path(run_dir).exists()

    take_away()
    assert rebuild(run_dir, suite_target) is not None              # control
    assert reference_path(run_dir).is_file()


#: A reference the resume finds already present, in each form it can take.
PRESENT_REFERENCES = {
    "open": json.dumps({story_coordinator.TURN_ENDED: False, "paths": {}}),
    "ended": json.dumps({story_coordinator.TURN_ENDED: True, "paths": {}}),
    "unreadable": "{ not json",
}


@pytest.mark.parametrize("form", sorted(PRESENT_REFERENCES))
def test_a_reference_already_present_is_kept_as_it_is(
    form, suite_target, stopped_turn,
):
    """A present reference — open, ended or unreadable — is never rebuilt:
    the rebuild answers nothing and the file is as it was. The control is
    the same call once the file is removed, which rebuilds."""
    run_dir, _, _ = stopped_turn
    text = PRESENT_REFERENCES[form]
    reference_path(run_dir).write_text(text, encoding="utf-8")
    assert rebuild(run_dir, suite_target) is None
    assert reference_path(run_dir).read_text(encoding="utf-8") == text

    reference_path(run_dir).unlink()
    assert rebuild(run_dir, suite_target) is not None              # control


def test_a_signature_that_cannot_be_read_is_raised_naming_it(
    suite_target, stopped_turn,
):
    """Not read as absent, which would decide the rebuild on nothing. The
    control is the same call with the signature as it was written."""
    run_dir, _, _ = stopped_turn
    path = run_dir / story_coordinator.stage_signature_file(WRITING)
    held = path.read_text(encoding="utf-8")
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(RuntimeError, match=re.escape(str(path))):
        rebuild(run_dir, suite_target)
    assert not reference_path(run_dir).exists()

    path.write_text(held, encoding="utf-8")
    assert rebuild(run_dir, suite_target) is not None              # control


def cut_short_capture(run_dir: Path, target_root: Path, monkeypatch) -> Path:
    """The copy's capture cut short after its first file, as a full disk cuts
    it, leaving the marker that says what capture it was."""
    copy_into_run = story_coordinator._copy_into_run
    copied: list = []

    def fails_after_the_first(source, destination):
        if copied:
            raise OSError("no space left on the device")
        copied.append(source)
        copy_into_run(source, destination)

    monkeypatch.setattr(story_coordinator, "_copy_into_run",
                        fails_after_the_first)
    with pytest.raises(OSError):
        story_coordinator.capture_stage_baseline(
            run_dir, target_root, BASELINE, WRITING, PATHSPECS,
            accounted_for=set())
    monkeypatch.setattr(story_coordinator, "_copy_into_run", copy_into_run)
    marker = story_coordinator.capture_marker(run_dir, BASELINE, WRITING)
    assert marker.is_file()
    return marker


def test_a_capture_cut_short_is_completed_on_its_markers_terms_before_the_rebuild_reads_it(
    suite_target, tmp_path, monkeypatch,
):
    """The stage's turn stopped while its copy was being taken, before the
    reference was written. The rebuild completes the capture first — the
    marker gone, every restricted file in the copy — and every restricted
    file is then held in the reference. The control is the same cut-short
    copy with its marker removed, read as it stands: the file the capture
    never reached is missing from the copy and from the reference."""
    run_dir = tmp_path / "completed"
    story_coordinator.capture_tree_signature(run_dir, suite_target, WRITING,
                                             1, 0, accounted_for=set())
    marker = cut_short_capture(run_dir, suite_target, monkeypatch)
    listed = sorted(story_coordinator.governed_listing(suite_target, PATHSPECS))
    assert len(baseline.contents_of(story_coordinator.stage_baseline_dir(
        run_dir, BASELINE, WRITING))) < len(listed)

    assert rebuild(run_dir, suite_target) is not None
    assert not marker.exists()
    copy = story_coordinator.stage_baseline_dir(run_dir, BASELINE, WRITING)
    assert sorted(baseline.contents_of(copy)) == listed
    assert set(listed) <= set(read_reference(run_dir)["paths"])

    as_it_stands = tmp_path / "read-as-it-stands"
    story_coordinator.capture_tree_signature(as_it_stands, suite_target,
                                             WRITING, 1, 0, accounted_for=set())
    cut_short_capture(as_it_stands, suite_target, monkeypatch).unlink()
    assert rebuild(as_it_stands, suite_target) is not None
    partial = baseline.contents_of(story_coordinator.stage_baseline_dir(
        as_it_stands, BASELINE, WRITING))
    missing = set(listed) - set(partial)
    assert missing                                                 # control
    assert not missing & set(read_reference(as_it_stands)["paths"])


VALIDATING_IN_SUITE = baseline.VALIDATING
DOCUMENTING_IN_SUITE = baseline.DOCUMENTING


def test_a_stage_beginning_a_turn_marks_every_other_open_turn_and_no_other(
    suite_target, tmp_path,
):
    """The writing stage's turn is open and the documenting stage's has
    ended; the validating stage begins one. Only the open turn is marked,
    with the stage that began, and marking it again adds nothing. An
    unreadable reference is not marked either, and is left as it was. The
    control for every absence is the open turn, marked in the same call."""
    run_dir = tmp_path / "marked"
    story_coordinator.begin_turn(run_dir, suite_target, WRITING, BASELINE,
                                 PATHSPECS)
    story_coordinator.begin_turn(run_dir, suite_target, DOCUMENTING_IN_SUITE,
                                 None, [])
    story_coordinator.end_turn(run_dir, DOCUMENTING_IN_SUITE)
    story_coordinator.begin_turn(run_dir, suite_target, VALIDATING_IN_SUITE,
                                 None, [])
    ended = reference_path(run_dir, DOCUMENTING_IN_SUITE).read_text(
        encoding="utf-8")
    between = story_coordinator.TURN_TURNS_BETWEEN

    marked = story_coordinator.mark_open_turns(run_dir, STAGES,
                                               VALIDATING_IN_SUITE)
    assert marked == [WRITING]
    assert read_reference(run_dir)[between] == [VALIDATING_IN_SUITE]
    assert between not in read_reference(run_dir, VALIDATING_IN_SUITE)
    assert reference_path(run_dir, DOCUMENTING_IN_SUITE).read_text(
        encoding="utf-8") == ended

    story_coordinator.mark_open_turns(run_dir, STAGES, VALIDATING_IN_SUITE)
    assert read_reference(run_dir)[between] == [VALIDATING_IN_SUITE]

    reference_path(run_dir).write_text("{ not json", encoding="utf-8")
    assert story_coordinator.mark_open_turns(
        run_dir, STAGES, VALIDATING_IN_SUITE) == []
    assert reference_path(run_dir).read_text(encoding="utf-8") == "{ not json"


#: A restricted file present as the writing stage's turn began, which the
#: validating stage then removes and records as removed.
DOOMED = f"{PREFIX}test_doomed.py"


def test_a_marked_turn_is_re_based_on_what_the_marking_stages_recorded_and_nothing_else(
    suite_target, tmp_path,
):
    """The writing stage's turn begins; its stopped attempt rewords one
    restricted file; the validating stage then begins a turn, repairs a
    second, creates a third and removes a fourth, and records all three.
    Re-based, the turn takes each recorded file as it stands — in the digests
    and in the copy, a removed one dropped from both — keeps what it began
    with for the file nobody recorded, so that edit is still this turn's,
    and clears the mark, so a second continuation re-bases nothing."""
    run_dir = tmp_path / "rebased"
    baseline.write(suite_target / DOOMED, "def test_doomed():\n    pass\n")
    story_coordinator.begin_turn(run_dir, suite_target, WRITING, BASELINE,
                                 PATHSPECS)
    began = read_reference(run_dir)["paths"]
    copy = story_coordinator.stage_baseline_dir(run_dir, BASELINE, WRITING)
    assert DOOMED in baseline.contents_of(copy)

    baseline.appends_an_unused_fixture(suite_target, run_dir)
    story_coordinator.mark_open_turns(run_dir, STAGES, VALIDATING_IN_SUITE)
    baseline.write(suite_target / "tests" / "test_app.py",
                   baseline.TEST_APP_REPAIRED)
    creates_a_test(suite_target, run_dir)
    (suite_target / DOOMED).unlink()
    baseline.write_json(run_dir / conftest.TESTER_CHANGED_FILES, {
        "modified": ["tests/test_app.py"], "created": [CREATED],
        "deleted": [DOOMED]})

    rebased = story_coordinator.rebase_open_turn(run_dir, suite_target,
                                                 WRITING_STAGE, STAGES)
    assert rebased.stage == WRITING
    assert rebased.turns_between == (VALIDATING_IN_SUITE,)
    assert rebased.taken == tuple(sorted(["tests/test_app.py", CREATED, DOOMED]))

    reference = read_reference(run_dir)
    assert story_coordinator.TURN_TURNS_BETWEEN not in reference
    now = story_coordinator.tree_signature(suite_target)
    assert reference["paths"]["tests/test_app.py"] == now["tests/test_app.py"]
    assert reference["paths"][CREATED] == now[CREATED]
    assert DOOMED not in reference["paths"]
    assert DOOMED in began                                         # control
    assert reference["paths"]["tests/conftest.py"] \
        == began["tests/conftest.py"] != now["tests/conftest.py"]
    held = baseline.contents_of(copy)
    assert held["tests/test_app.py"] == baseline.TEST_APP_REPAIRED
    assert held[CREATED] == CREATED_TEXT
    assert DOOMED not in held
    assert held["tests/conftest.py"] == baseline.TESTS_CONFTEST_AT_HEAD

    changes = story_coordinator.turn_changes(
        run_dir, suite_target, WRITING, []).changes
    assert "tests/conftest.py" in changes.modified
    assert "tests/test_app.py" not in changes.modified

    assert story_coordinator.rebase_open_turn(
        run_dir, suite_target, WRITING_STAGE, STAGES) is None


@pytest.mark.parametrize("form", ["unmarked", "ended", "unreadable"])
def test_a_turn_with_no_mark_to_act_on_is_not_re_based(
    form, suite_target, tmp_path,
):
    """An open turn nobody marked, a marked turn that has ended, and a
    reference that cannot be read are each left as they are: nothing is
    re-based. The control is the same open turn marked, which is."""
    run_dir = tmp_path / form
    story_coordinator.begin_turn(run_dir, suite_target, WRITING, BASELINE,
                                 PATHSPECS)
    if form != "unmarked":
        story_coordinator.mark_open_turns(run_dir, STAGES, VALIDATING_IN_SUITE)
    if form == "ended":
        story_coordinator.end_turn(run_dir, WRITING)
    if form == "unreadable":
        reference_path(run_dir).write_text("{ not json", encoding="utf-8")
    text = reference_path(run_dir).read_text(encoding="utf-8")
    assert story_coordinator.rebase_open_turn(
        run_dir, suite_target, WRITING_STAGE, STAGES) is None
    assert reference_path(run_dir).read_text(encoding="utf-8") == text

    control = tmp_path / f"{form}-marked"
    story_coordinator.begin_turn(control, suite_target, WRITING, BASELINE,
                                 PATHSPECS)
    story_coordinator.mark_open_turns(control, STAGES, VALIDATING_IN_SUITE)
    assert story_coordinator.rebase_open_turn(
        control, suite_target, WRITING_STAGE, STAGES) is not None
