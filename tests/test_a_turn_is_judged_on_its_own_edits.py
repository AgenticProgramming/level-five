"""Independent validation for story-270: each turn of a stage is judged on the
edits that turn made, and a revert puts a file back to what that turn found.

When a passing verification still asks for small fixes, the harness sends the
stage that owns them back in for another turn, and lets it change the files
those fixes name for that turn alone. The harness used to judge that later
turn against the files as they stood before the stage's first turn, so the
stage's earlier work — a correction an earlier pass allowed among it — looked
like this turn's: it was put to the whole suite again, without the permission
it was made under, and put back to how it read before the correction. Now each
turn is judged against what the files held as that turn began, so a turn that
leaves an earlier turn's file alone is not judged on it, and a turn that does
change it again has it put back to how that turn found it. The rule that a
stage may not keep an unneeded edit to a file it does not own is untouched.

What is driven here, each as a whole run through the coordinator with a fake
agent runner:

  * #520's shape — a correction pass grants the documenter a file outside its
    confinement, it edits it, and a repair pass re-enters it, which leaves the
    file alone: no revert check is decided on that file, no suite is run for
    it, and the tree keeps the granted text;
  * the same run with the repair-pass documenter editing the file again: the
    edit is refused, and both the clone the verdict was taken in and the
    working tree hold the granted text;
  * another stage's work in the file between two turns of a stage survives
    that stage's later turn being refused, and being routed;
  * a file a pass granted the stage to create does not stop the run on a
    later turn that leaves it alone, while a file the later turn creates
    itself still does;
  * a turn reference that cannot be read, or that is gone, stops the run
    naming it — the revert check reaching no verdict, and the ownership
    check stopping on a creation it can no longer tell from an earlier
    turn's — and a resume re-runs the revert check, which stops again while
    the reference is still unreadable rather than being narrowed to
    nothing, and, where the reference is gone, decides against the one the
    resume rebuilt from the copy the turn left (story-276);
  * a resume re-running a revert check the turn could not finish decides it
    against the reference that turn began with, not one taken at the resume;
  * a later entry of the run reaching a stage whose turn completed judges it
    against a reference of its own;
  * what a pass and an omission tell a stage about its changed-files record.

The two pass-driven halves reuse the drivers `tests/test_repair_pass.py` and
`tests/test_pass_grants_expire_with_the_pass.py` already run correction and
repair passes through, with the documenter confined as the latter confines
it; the halves that need a suite whose verdict depends on the file reuse
`tests/test_stage_baseline.py`'s target with a real pytest suite, its runner
and its edits. Every stage name, artifact name and baseline directory is read
off those fixtures' definitions.

Every absence asserted here carries a control:

  * "no revert check on the file and no suite run for it" sits beside the
    same run whose later turn does edit the file, which writes the record,
    runs the suite once in a clone and appends the revert event — the clone
    log and the record are read the same way in both;
  * each new behaviour sits beside the identical run through the coordinator
    as it stood before this story, rebuilt from today's source by removing
    the one mark that ends a turn, so every later invocation of a stage keeps
    the reference its first turn began with — which judges the left-alone
    file, puts back the pre-grant text, loses the other stage's work, refuses
    the granted creation and permits the later entry's unforced addition;
  * "the reference kept for the resumed check", "the resume stops again on
    the unreadable reference" and "the resume decides against the rebuilt
    reference" each sit beside the same resume through a coordinator in
    which every invocation begins a turn, a resume's re-run included, which
    takes the reference at the resume and has nothing left to decide; and
    the last sits beside the same resume through a coordinator that rebuilds
    nothing, which stops again on the missing reference;
  * each stop naming the unreadable reference, the revert check's and the
    ownership check's, sits beside the same run with the reference left
    alone, which decides and completes;
  * "the narrowed checks give a left-alone record nothing" sits beside the
    same record read without a turn, and with a turn that changed each path;
  * "the re-run after an omission is not judged on the notes" sits beside the
    run whose later turn edits them, which is;
  * "state.json never names the turn reference" sits beside the run
    directory, which holds one for every recording stage.

Nothing here invokes a model, and nothing here resolves anything out of this
repository's commit graph.
"""
from __future__ import annotations

import itertools
import json
import shlex
import sys
from pathlib import Path

import pytest

import conftest
import story_coordinator
from conftest import load_mutant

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
# The coordinator as it stood before this story, and one that never keeps a
# reference across invocations
# --------------------------------------------------------------------------

#: The stage loop's one marking of a stage's turn as ended. Removed, no turn
#: ever ends, so every later invocation of a stage keeps the reference its
#: first turn began with — the stage-keyed, first-found baseline this story
#: replaced, judged and restored the way the checks judged and restored it.
TURN_ENDS = "        end_turn(run_dir, name)\n"

#: The stage loop's question whether an invocation begins a new turn. Answered
#: yes unconditionally, every invocation that asks it takes a reference of its
#: own.
BEGINS_A_TURN = "if turn_has_ended(run_dir, name):"

#: The condition under which the stage loop asks that question, which no
#: resume's re-run of a check meets: a re-run always continues the turn its
#: stop was made in. Dropped, a re-run asks too — and, its reference missing,
#: is answered that a turn begins.
NO_RERUN_ASKS = ("reference_kept_in) and rerun is None:", "reference_kept_in):")


def before_this_story(tmp_path: Path):
    """Today's coordinator with no turn ever ending."""
    return load_mutant(COORDINATOR_PATH, [(TURN_ENDS, "")],
                       name="coordinator_whose_turns_never_end",
                       tmp_path=tmp_path)


def beginning_a_turn_every_time(tmp_path: Path):
    """Today's coordinator with every invocation beginning a turn, a resume's
    re-run of a check included."""
    return load_mutant(COORDINATOR_PATH,
                       [NO_RERUN_ASKS, (BEGINS_A_TURN, "if True:")],
                       name="coordinator_beginning_a_turn_on_every_invocation",
                       tmp_path=tmp_path)


#: The one place a resume rebuilds the turn reference of the stage it stopped
#: in: its guard that the workflow declares that stage. Answered never, the
#: resume rebuilds nothing, as before story-276; widened to every stage, it
#: rebuilds every stage's missing reference rather than only that one's.
REBUILDS_THE_STOPPED_STAGE = "        if stopped_declaration is not None:\n"


def without_the_rebuild(tmp_path: Path):
    """Today's coordinator with a resume rebuilding no missing reference."""
    return load_mutant(COORDINATOR_PATH,
                       [(REBUILDS_THE_STOPPED_STAGE, "        if False:\n")],
                       name="coordinator_rebuilding_no_reference",
                       tmp_path=tmp_path)


# --------------------------------------------------------------------------
# The pass-driven runs: the documenter confined, with a revert check
# --------------------------------------------------------------------------

WRITING = passes.WRITING
DOCUMENTING = passes.DOCUMENTING
STAGE_NAMES = passes.STAGE_NAMES
NOTES = passes.NOTES


def documenter_declaration() -> dict:
    """The documenting stage as `documenting_harness` declares it, read off a
    copy of the fixture's definition with the same mutation applied."""
    stage = next(dict(s) for s in json.loads(json.dumps(passes.WORKFLOW["stages"]))
                 if s["name"] == DOCUMENTING)
    grants.confine_the_documenter(stage)
    return stage


DOCUMENTER = documenter_declaration()
DOCUMENTER_CHECK = DOCUMENTER["revert_check"]
CONFINED_TO = DOCUMENTER["may_only_change"][0]

# The premise every pass-driven case rests on: the file the findings name lies
# outside the documenter's confinement, so an edit the documenter makes to it
# without a grant is governed and put to the check.
assert not NOTES.startswith(CONFINED_TO), (NOTES, CONFINED_TO)

#: A probe the revert check's clone runs in place of the configured command:
#: it records what the clone holds at the watched path, and answers that the
#: edits were needed or not as the test asks. Written into the test's own
#: temporary directory, outside every repository the run reads.
CLONE_PROBE = '''\
import json
import pathlib
import sys

log, watched, answer = sys.argv[1], sys.argv[2], sys.argv[3]
path = pathlib.Path(watched)
held = path.read_text(encoding="utf-8") if path.is_file() else None
with open(log, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"held": held}) + "\\n")
sys.exit(1 if answer == "needed" else 0)
'''


def watch_revert_clones(monkeypatch, module, tmp_path: Path, *,
                        needed: bool = False) -> Path:
    """Have every revert-check clone `module` builds run the probe over NOTES.

    The revert check is the one caller of the clone runner that asks for
    paths to be reverted, so the probe runs there and nowhere else: the clone
    log holds exactly one line per revert check that ran a suite, with what
    that clone held at NOTES. `needed` is the suite's answer — failing with
    the edits reverted, so they were needed — and otherwise it passes, as the
    target's configured command does.
    """
    log = tmp_path / "revert-clones.jsonl"
    probe = tmp_path / "revert-clone-probe.py"
    probe.write_text(CLONE_PROBE, encoding="utf-8")
    answer = "needed" if needed else "not-needed"
    original = module.run_clean_clone

    def probing(target_root, command, runner, destination, revert=(),
                baseline=None, output_path=None, *, scope=()):
        if revert:
            command = shlex.join([sys.executable, str(probe), str(log), NOTES,
                                  answer])
        return original(target_root, command, runner, destination, revert,
                        baseline, output_path, scope=scope)

    monkeypatch.setattr(module, "run_clean_clone", probing)
    return log


def clone_contents(log: Path) -> list:
    """What each revert-check clone held at NOTES, in the order they ran."""
    if not log.is_file():
        return []
    return [json.loads(line)["held"]
            for line in log.read_text(encoding="utf-8").splitlines()]


def drive(module, target_root: Path, harness: Path, verdicts: list[dict],
          edits: list | None = None, documenter_edits: list | None = None):
    """The pass-grants module's driver, through a named coordinator."""
    runner = grants.DocumentingRunner(target_root, verdicts, edits,
                                      documenter_edits)
    code = module.run_story("story-001", harness, target_root, runner)
    return code, runner, passes.run_dir_of(target_root)


def still_names_the_file(tree: Path) -> dict:
    """A later turn that leaves NOTES as an earlier turn left it, and whose
    record still names it — a record is held to everything the stage changed
    in the attempt, and a pass makes no new attempt."""
    return {"modified": [NOTES], "created": [], "deleted": []}


def documenter_record(run_dir: Path) -> dict | None:
    path = run_dir / DOCUMENTER_CHECK["result"]
    return passes.read_json(path) if path.is_file() else None


def documenter_reverts(run_dir: Path) -> list[int]:
    """How many revert events each documenter invocation appended."""
    return [len(one) for one in grants.per_invocation(
        run_dir, DOCUMENTING, grants.REVERTED_EVENT)]


def discarded(run_dir: Path) -> str:
    return (run_dir / DOCUMENTER_CHECK["discarded"] / NOTES).read_text(
        encoding="utf-8")


#: #520's verdicts: a correction pass granting the documenter the notes, then
#: a repair pass in the same attempt entering at the writing stage and running
#: forward through the documenter again.
CORRECTION_THEN_REPAIR = [passes.correcting(grants.NOTES_CORRECTABLE),
                          passes.repairing(passes.BEHAVIOUR_FINDING),
                          passes.PASS]
CORRECTION_THEN_REPAIR_CALLS = [
    *STAGE_NAMES,
    *STAGE_NAMES[STAGE_NAMES.index(passes.CORRECTION_ENTRY):],
    *STAGE_NAMES[STAGE_NAMES.index(WRITING):],
]

#: The words a pass's statement uses to tell the entered stage its record
#: keeps naming what it changed earlier in the attempt. A phrase JSON does not
#: escape, so it is found in a record's own text as well as in the statement.
EARLIER_IN_THE_ATTEMPT = "changed earlier in this attempt"


# --------------------------------------------------------------------------
# #520's shape: a later turn that leaves the granted file alone
# --------------------------------------------------------------------------


@pytest.fixture
def left_alone(governed_target, documenting_harness, monkeypatch, tmp_path):
    """#520's shape: the documenter edits the notes under the correction
    pass's grant, and the repair pass's documenter leaves them alone."""
    log = watch_revert_clones(monkeypatch, story_coordinator, tmp_path)
    run = drive(story_coordinator, governed_target, documenting_harness,
                CORRECTION_THEN_REPAIR,
                documenter_edits=[None, passes.the_named_file,
                                  still_names_the_file])
    return (*run, log)


def test_a_later_turn_that_leaves_a_granted_file_alone_is_not_judged_on_it(
    left_alone,
):
    """No revert check is decided on the notes in the repair pass, no suite
    is run for them, nothing says the edit was reverted, and the tree ends
    holding the granted text — though the documenter's last record still
    names the file and that turn had no grant for it."""
    code, runner, run_dir, log = left_alone
    assert code == 0, runner.calls
    assert runner.calls == CORRECTION_THEN_REPAIR_CALLS
    assert passes.read_state(run_dir)["status"] == "completed"
    # The grant was the correction pass's alone: the repair pass's documenter
    # ran with no grant for the notes, so the file would have been governed.
    assert passes.grants_per_invocation(
        run_dir, DOCUMENTING, passes.CORRECTION_GRANT_EVENT) == [[], [NOTES], []]
    assert passes.read_json(
        run_dir / conftest.DOCUMENTER_CHANGED_FILES)["modified"] == [NOTES]

    assert documenter_reverts(run_dir) == [0, 0, 0]
    assert documenter_record(run_dir) is None
    assert clone_contents(log) == []
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED


def test_the_same_later_turn_editing_the_file_again_is_judged_and_put_back_to_the_granted_text(
    governed_target, documenting_harness, monkeypatch, tmp_path,
):
    """The control for the absences above, and the second criterion: the
    repair pass's documenter rewords the notes again, without a grant. That
    turn's edit is decided — one revert event, one record, one clone run —
    refused, and put back to how the turn found the file, which is the text
    the correction pass's grant let stand: both in the clone the verdict was
    taken in and in the working tree."""
    log = watch_revert_clones(monkeypatch, story_coordinator, tmp_path)
    code, runner, run_dir = drive(
        story_coordinator, governed_target, documenting_harness,
        CORRECTION_THEN_REPAIR,
        documenter_edits=[None, passes.the_named_file,
                          passes.the_named_file_again])

    assert code == 0, runner.calls
    assert documenter_reverts(run_dir) == [0, 0, 1]
    record = documenter_record(run_dir)
    assert record["paths"] == [NOTES]
    assert record["permitted"] is False
    assert record["reverted"]["restored"] == [NOTES]
    assert clone_contents(log) == [passes.NOTES_REPAIRED]
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED
    assert discarded(run_dir) == passes.NOTES_REWORDED_AGAIN


def test_before_this_story_the_left_alone_file_was_judged_and_the_pre_grant_text_put_back(
    governed_target, documenting_harness, monkeypatch, tmp_path,
):
    """#520's shape through the coordinator as it stood before this story: the
    repair pass's documenter, which never touched the notes, has them judged
    against what it first found, runs a suite for them, and has the granted
    correction put back to the text from before the grant."""
    module = before_this_story(tmp_path)
    log = watch_revert_clones(monkeypatch, module, tmp_path)
    code, runner, run_dir = drive(
        module, governed_target, documenting_harness, CORRECTION_THEN_REPAIR,
        documenter_edits=[None, passes.the_named_file, still_names_the_file])

    assert code == 0, runner.calls
    assert documenter_reverts(run_dir) == [0, 0, 1]
    assert documenter_record(run_dir)["paths"] == [NOTES]
    assert clone_contents(log) == [passes.NOTES_AT_HEAD]
    assert passes.content(run_dir, NOTES) == passes.NOTES_AT_HEAD


def test_both_pass_records_tell_the_entered_stage_its_record_keeps_earlier_edits(
    left_alone,
):
    """What the run's two pass records say, and what reached the documenter:
    each statement tells the stage its changed-files record keeps naming the
    files it changed earlier in the attempt, and the documenter's repair-pass
    prompt carries the repair record that says so."""
    _, runner, run_dir, _ = left_alone
    correction = passes.read_json(
        grants.correction_record_path(run_dir))["statement"]
    repair = passes.record_of(run_dir)["statement"]
    for statement in (correction, repair):
        assert EARLIER_IN_THE_ATTEMPT in statement
        assert "changed-files record" in statement
    assert EARLIER_IN_THE_ATTEMPT in runner.prompts[DOCUMENTING][2]
    assert passes.record_path(run_dir).read_text(encoding="utf-8") \
        in runner.prompts[DOCUMENTING][2]


# --------------------------------------------------------------------------
# Another stage's work in the file survives a later turn's revert
# --------------------------------------------------------------------------

#: A repair pass granting the writing stage the notes. It enters there and
#: runs forward through the documenter, which rewords the notes without a
#: grant of its own: between the documenter's two turns, another stage has
#: changed the file.
REPAIR_INTO_THE_WRITER = [passes.repairing(passes.BEHAVIOUR_FINDING),
                          passes.PASS]


def another_stage_between(module, governed_target, documenting_harness,
                          monkeypatch, tmp_path, *, needed: bool = False):
    log = watch_revert_clones(monkeypatch, module, tmp_path, needed=needed)
    run = drive(module, governed_target, documenting_harness,
                REPAIR_INTO_THE_WRITER,
                edits=[None, passes.the_named_file],
                documenter_edits=[None, passes.the_named_file_again])
    return (*run, log)


def test_another_stages_work_survives_a_later_turns_refused_revert(
    governed_target, documenting_harness, monkeypatch, tmp_path,
):
    """The writing stage repairs the notes under its grant; the documenter's
    later turn rewords them, unneeded, and is refused. The file is put back
    to how the documenter's turn found it — the writing stage's repair — in
    the clone and in the working tree, and the documenter's words are kept
    under the discarded directory."""
    code, runner, run_dir, log = another_stage_between(
        story_coordinator, governed_target, documenting_harness,
        monkeypatch, tmp_path)

    assert code == 0, runner.calls
    assert passes.grants_per_invocation(
        run_dir, WRITING, passes.GRANT_EVENT) == [[], [NOTES]]
    assert documenter_reverts(run_dir) == [0, 1]
    record = documenter_record(run_dir)
    assert record["permitted"] is False
    assert record["reverted"]["restored"] == [NOTES]
    assert clone_contents(log) == [passes.NOTES_REPAIRED]
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED
    assert discarded(run_dir) == passes.NOTES_REWORDED_AGAIN


def test_another_stages_work_survives_a_later_turns_routed_revert(
    governed_target, documenting_harness, monkeypatch, tmp_path,
):
    """The same run with the suite failing once the documenter's words are
    reverted, so they were needed — and undone anyway, because the
    documenter's confinement routes its necessary outside edits to the stage
    that owns them. The routed revert puts the file back to the writing
    stage's repair, as the refused one does."""
    code, runner, run_dir, log = another_stage_between(
        story_coordinator, governed_target, documenting_harness,
        monkeypatch, tmp_path, needed=True)

    assert code == 0, runner.calls
    record = documenter_record(run_dir)
    assert record["permitted"] is True
    assert record["routed"]
    assert record["reverted"]["restored"] == [NOTES]
    assert clone_contents(log) == [passes.NOTES_REPAIRED]
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED
    assert discarded(run_dir) == passes.NOTES_REWORDED_AGAIN


def test_before_this_story_the_revert_lost_the_other_stages_work(
    governed_target, documenting_harness, monkeypatch, tmp_path,
):
    """The control: the identical run through the coordinator as it stood
    before this story puts the notes back to what the documenter first found,
    from before the writing stage's repair — in the clone and in the tree."""
    code, runner, run_dir, log = another_stage_between(
        before_this_story(tmp_path), governed_target, documenting_harness,
        monkeypatch, tmp_path)

    assert code == 0, runner.calls
    assert documenter_reverts(run_dir) == [0, 1]
    assert clone_contents(log) == [passes.NOTES_AT_HEAD]
    assert passes.content(run_dir, NOTES) == passes.NOTES_AT_HEAD


# --------------------------------------------------------------------------
# The ownership check judges a creation by the turn too
# --------------------------------------------------------------------------

#: A file outside the documenter's confinement, which a repair pass grants it
#: to create, and a second one nothing grants.
GRANTED_CREATION = "NEW-NOTES.md"
UNGRANTED_CREATION = "OTHER-NEW.md"
CREATED_TEXT = "# New notes\n\nCreated on a repair pass.\n"

for created in (GRANTED_CREATION, UNGRANTED_CREATION):
    assert not created.startswith(CONFINED_TO), created

#: A repairable finding naming the file to create, under the category the
#: table routes to the documenting stage.
CREATION_FINDING = {**passes.BEHAVIOUR_FINDING,
                    "category": passes.RECORD_CATEGORY,
                    "path": GRANTED_CREATION,
                    "location": f"{GRANTED_CREATION} - the whole file"}

#: A repair pass granting the documenter the creation, then a correction pass
#: in the same attempt re-entering the documenter, whose grant names another
#: file entirely.
REPAIR_THEN_CORRECTION = [passes.repairing(CREATION_FINDING),
                          passes.correcting(passes.CORRECTABLE_FINDING),
                          passes.PASS]


def creates_the_granted_file(tree: Path) -> dict:
    passes.write(tree / GRANTED_CREATION, CREATED_TEXT)
    return {"modified": [], "created": [GRANTED_CREATION], "deleted": []}


def still_names_the_creation(tree: Path) -> dict:
    """A later turn that leaves the created file alone, its record still
    naming the creation an earlier turn of the attempt made."""
    return {"modified": [], "created": [GRANTED_CREATION], "deleted": []}


def creates_another_file_too(tree: Path) -> dict:
    """A later turn that creates a governed file of its own."""
    passes.write(tree / UNGRANTED_CREATION, CREATED_TEXT)
    return {"modified": [], "created": [GRANTED_CREATION, UNGRANTED_CREATION],
            "deleted": []}


def escalation_of(run_dir: Path) -> str:
    last = passes.history_of(run_dir)[-1]
    assert last["event"] == "escalated"
    return last["message"]


def test_a_granted_creation_does_not_stop_a_later_turn_that_leaves_it_alone(
    governed_target, documenting_harness,
):
    code, runner, run_dir = drive(
        story_coordinator, governed_target, documenting_harness,
        REPAIR_THEN_CORRECTION,
        documenter_edits=[None, creates_the_granted_file,
                          still_names_the_creation])

    assert code == 0, runner.calls
    assert runner.calls.count(DOCUMENTING) == 3
    assert passes.read_state(run_dir)["status"] == "completed"
    assert passes.read_json(
        run_dir / conftest.DOCUMENTER_CHANGED_FILES)["created"] \
        == [GRANTED_CREATION]
    assert passes.content(run_dir, GRANTED_CREATION) == CREATED_TEXT


def test_a_creation_the_later_turn_makes_itself_still_stops_the_run(
    governed_target, documenting_harness,
):
    """The control: the same later turn creating a second governed file stops
    the run naming that file, and not the granted one beside it."""
    code, runner, run_dir = drive(
        story_coordinator, governed_target, documenting_harness,
        REPAIR_THEN_CORRECTION,
        documenter_edits=[None, creates_the_granted_file,
                          creates_another_file_too])

    assert code == 2, runner.calls
    assert passes.read_state(run_dir)["status"] == "escalated"
    named = passes.paths_named_in(escalation_of(run_dir),
                                  (GRANTED_CREATION, UNGRANTED_CREATION))
    assert named == {UNGRANTED_CREATION}


def test_before_this_story_the_granted_creation_stopped_the_later_turn(
    governed_target, documenting_harness, tmp_path,
):
    """The left-alone run through the coordinator as it stood before this
    story: the creation the repair pass granted, still named by the record,
    stops the run on the correction pass's turn."""
    code, runner, run_dir = drive(
        before_this_story(tmp_path), governed_target, documenting_harness,
        REPAIR_THEN_CORRECTION,
        documenter_edits=[None, creates_the_granted_file,
                          still_names_the_creation])

    assert code == 2, runner.calls
    assert passes.paths_named_in(escalation_of(run_dir),
                                 (GRANTED_CREATION, UNGRANTED_CREATION)) \
        == {GRANTED_CREATION}


# --------------------------------------------------------------------------
# Both checks narrow to what the turn changed, and only given a turn
# --------------------------------------------------------------------------

GONE = "GONE.md"
MADE = "MADE.md"


def write_documenter_record(run_dir: Path) -> None:
    passes.write_json(run_dir / conftest.DOCUMENTER_CHANGED_FILES,
                      {"modified": [NOTES], "created": [MADE], "deleted": [GONE]})


def turn(*, held=(NOTES, GONE, MADE), modified=(), created=(), deleted=()):
    return story_coordinator.TurnChanges(
        held=frozenset(held), modified=frozenset(modified),
        created=frozenset(created), deleted=frozenset(deleted))


RESTRICTIONS = story_coordinator.restrictions_on(DOCUMENTER)


def test_a_record_naming_paths_the_turn_left_alone_gives_the_checks_nothing(
    tmp_path,
):
    """A record naming a modification, a creation and a deletion the turn
    made none of: the revert check is handed no path and the ownership check
    finds nothing. The controls are the same record read without a turn,
    which judges it whole, and with a turn that did change each path, which
    judges that path."""
    write_documenter_record(tmp_path)
    record = conftest.DOCUMENTER_CHANGED_FILES

    def edits(**given) -> tuple[str, ...]:
        return story_coordinator.governed_edits(
            tmp_path, record, RESTRICTIONS, [], **given).paths

    def violation(**given):
        return story_coordinator._ownership_violation(
            tmp_path, record, RESTRICTIONS, [], **given)

    assert edits(turn=turn()) == ()
    assert violation(turn=turn()) is None

    assert edits() == tuple(sorted((GONE, NOTES)))                    # control
    assert violation().path == MADE                                    # control
    assert edits(turn=turn(modified=(NOTES,))) == (NOTES,)             # control
    assert edits(turn=turn(deleted=(GONE,))) == (GONE,)                # control
    assert violation(turn=turn(held=(NOTES, GONE), created=(MADE,))).path \
        == MADE                                                        # control


# --------------------------------------------------------------------------
# What a stage is told about its record
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "checked, decided, story_code",
    list(itertools.product((True, False), repeat=3)))
def test_every_repair_pass_statement_says_the_record_keeps_earlier_edits(
    checked, decided, story_code,
):
    statement = story_coordinator.repair_pass_statement(
        WRITING, clean_clone_checked=checked, decided=decided,
        story_code=story_code)
    assert EARLIER_IN_THE_ATTEMPT in statement
    assert "changed-files record" in statement


def test_the_correction_pass_statement_says_the_record_keeps_earlier_edits():
    statement = story_coordinator.correction_pass_statement(DOCUMENTING)
    assert EARLIER_IN_THE_ATTEMPT in statement
    assert "changed-files record" in statement


#: What the omission statement says of when its comparison was taken.
FIRST_TURN_OF_THE_ATTEMPT = "before your stage's first turn of this attempt"


def test_the_omission_statement_says_when_the_comparison_was_taken():
    """The signature an omission is measured against is taken before the
    stage's first turn of the attempt and compared after this one, which on
    a turn a pass entered is not the same moment as before this turn — and
    the statement says the first, and that an earlier turn's files are owed."""
    statement = story_coordinator.self_route_statement(
        story_coordinator.INCOMPLETE_CHANGED_FILES,
        [conftest.DOCUMENTER_CHANGED_FILES], [NOTES])
    assert FIRST_TURN_OF_THE_ATTEMPT in statement
    assert "after this turn" in statement
    assert "an earlier turn" in statement
    assert NOTES in statement


def confined_with_a_self_route(stage: dict) -> None:
    """The documenter confined as `documenting_harness` confines it, with a
    re-run in place to spend when its record leaves a file out."""
    grants.confine_the_documenter(stage)
    if stage["name"] == DOCUMENTING:
        stage["max_self_routes"] = 1


def forgets_the_earlier_file(tree: Path) -> dict:
    """A later turn that changes nothing and writes a record naming only what
    this turn changed — leaving out the file an earlier turn of the attempt
    changed."""
    return {"modified": [], "created": [], "deleted": []}


def test_a_stage_a_pass_entered_is_told_truthfully_when_its_omission_was_measured(
    governed_target, tmp_path,
):
    """#520's shape with the repair pass's documenter rewriting its record to
    this turn's edits alone. It is sent back to name the notes, which only an
    earlier turn of the attempt changed, and the statement it is sent back
    with says the comparison was taken before its first turn of the attempt.
    The re-run names them, and the turn — which changed nothing in them — is
    not judged on them."""
    harness = grants.probe_harness_named(
        tmp_path, governed_target, "turn-omission-statement",
        confined_with_a_self_route)
    code, runner, run_dir = drive(
        story_coordinator, governed_target, harness, CORRECTION_THEN_REPAIR,
        documenter_edits=[None, passes.the_named_file,
                          forgets_the_earlier_file, still_names_the_file])

    assert code == 0, runner.calls
    assert runner.calls.count(DOCUMENTING) == 4
    (written,) = sorted(run_dir.glob(story_coordinator.self_route_result_file(
        DOCUMENTING, 1, "*")))
    self_route = passes.read_json(written)
    assert self_route["failure"] == story_coordinator.INCOMPLETE_CHANGED_FILES
    assert FIRST_TURN_OF_THE_ATTEMPT in self_route["statement"]
    assert NOTES in self_route["statement"]
    assert passes.events_of_kind(run_dir, grants.REVERTED_EVENT,
                                 stage=DOCUMENTING) == []
    assert documenter_record(run_dir) is None
    assert passes.content(run_dir, NOTES) == passes.NOTES_REPAIRED


def test_the_turn_reference_is_evidence_and_never_state(left_alone):
    """The reference each turn is judged against is written in the run
    directory and never into state.json. The control is the run directory of
    the same run, which holds a reference for every stage declaring a
    changed-files record."""
    _, _, run_dir, _ = left_alone
    shape = story_coordinator.turn_reference_file("").partition(".")[0]
    state_text = (run_dir / "state.json").read_text(encoding="utf-8")
    assert shape not in state_text
    recording =[stage["name"] for stage in passes.WORKFLOW["stages"]
                 if stage.get("changed_files")]
    assert recording
    for name in recording:
        assert (run_dir / story_coordinator.turn_reference_file(name)).is_file()


# --------------------------------------------------------------------------
# A turn reference that cannot be read, and the resume that re-runs the check
# --------------------------------------------------------------------------

SUITE_WRITING = baseline.WRITING
REFERENCE = story_coordinator.turn_reference_file(SUITE_WRITING)


def reference_of(target_root: Path) -> Path:
    return baseline.run_dir_of(target_root) / REFERENCE


class Damaged:
    """What the stage's invocation did to its own turn reference, and the
    text the reference held before it did."""

    def __init__(self, damage):
        self.damage = damage
        self.held: str | None = None

    def edit(self, root: Path, run_dir: Path) -> dict:
        """The forced repair, with the turn reference damaged behind it."""
        record = baseline.forced_repair(root, run_dir)
        path = run_dir / REFERENCE
        self.held = path.read_text(encoding="utf-8")
        self.damage(path)
        return record


DAMAGES = {
    "unparseable": lambda path: path.write_text("{ not json", encoding="utf-8"),
    "missing": lambda path: path.unlink(),
    "without its digests": lambda path: path.write_text(
        json.dumps({story_coordinator.TURN_ENDED: False}), encoding="utf-8"),
}

#: The damage that leaves no reference at all, which a resume rebuilds from
#: the copy the turn left, and the damages that leave one there that cannot
#: be read, which a resume keeps and stops on again.
DELETED = "missing"
UNREADABLE = sorted(damage for damage in DAMAGES if damage != DELETED)


def stopped_on_a_damaged_reference(target_root: Path, harness: Path,
                                   damage) -> Damaged:
    damaged = Damaged(damage)
    code, runner = baseline.run(target_root, harness,
                                {SUITE_WRITING: [damaged.edit]})
    assert code == 2, runner.calls
    return damaged


@pytest.mark.parametrize("damage", sorted(DAMAGES))
def test_a_reference_that_cannot_be_read_stops_the_run_naming_it(
    damage, suite_target, suite_harness,
):
    """The governed repair the turn made is not taken to be nothing: the
    check reaches no verdict, the run stops naming the reference, the stop is
    recorded as the revert check's so a resume re-runs it, and the stage's
    edit is left where it was."""
    stopped_on_a_damaged_reference(suite_target, suite_harness, DAMAGES[damage])

    state = baseline.state_of(suite_target)
    assert state["status"] == "escalated"
    assert state["unrun_check"][story_coordinator.UNRUN_CHECK] \
        == story_coordinator.UNRUN_REVERT_CHECK
    assert state["unrun_check"][story_coordinator.UNRUN_STAGE] == SUITE_WRITING
    record = baseline.record_of(suite_target)
    assert record["ran"] is False
    assert "permitted" not in record
    assert REFERENCE in record["reason"]
    events, summary = baseline.evidence(suite_target)
    assert REFERENCE in summary
    assert REFERENCE in events
    assert (baseline.worked_in(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_REPAIRED


def test_the_same_run_with_its_reference_left_alone_decides(
    suite_target, suite_harness,
):
    """The control for the stops above: the identical forced repair with the
    reference untouched is decided and permitted, and the run completes."""
    code, _ = baseline.run(suite_target, suite_harness,
                           {SUITE_WRITING: [baseline.forced_repair]})
    assert code == 0
    record = baseline.record_of(suite_target)
    assert record["ran"] is True
    assert record["permitted"] is True


def damages_its_reference_and_still_names_the_creation(target_root: Path,
                                                       damage):
    """A later documenter turn that leaves the granted creation alone, its
    record still naming it, and damages its own turn reference."""
    def edit(tree: Path) -> dict:
        damage(passes.run_dir_of(target_root)
               / story_coordinator.turn_reference_file(DOCUMENTING))
        return still_names_the_creation(tree)
    return edit


@pytest.mark.parametrize("damage", sorted(DAMAGES))
def test_an_ownership_stop_made_while_the_reference_cannot_be_read_names_it(
    damage, governed_target, documenting_harness,
):
    """The granted-creation run, with the correction pass's documenter
    damaging its own turn reference. Whether the creation the record still
    names was there as the turn began cannot be said, so the ownership check
    judges the record whole and stops on it — and the stop names the turn
    reference it could not read, rather than reading only as a creation this
    turn made. The control is
    test_a_granted_creation_does_not_stop_a_later_turn_that_leaves_it_alone,
    the same run with the reference intact, which completes."""
    code, runner, run_dir = drive(
        story_coordinator, governed_target, documenting_harness,
        REPAIR_THEN_CORRECTION,
        documenter_edits=[None, creates_the_granted_file,
                          damages_its_reference_and_still_names_the_creation(
                              governed_target, DAMAGES[damage])])

    assert code == 2, runner.calls
    assert runner.calls.count(DOCUMENTING) == 3
    assert passes.read_state(run_dir)["status"] == "escalated"
    message = escalation_of(run_dir)
    assert story_coordinator.turn_reference_file(DOCUMENTING) in message
    assert passes.paths_named_in(message,
                                 (GRANTED_CREATION, UNGRANTED_CREATION)) \
        == {GRANTED_CREATION}


def resume(target_root: Path, harness: Path, module=story_coordinator):
    """Resume the run as it stopped, with nothing in the tree changed."""
    runner = baseline.Runner(target_root, {SUITE_WRITING: [baseline.forced_repair]})
    code = module.run_story("story-001", harness, target_root, runner)
    return code, runner


def escalations_naming_the_reference(target_root: Path) -> list[str]:
    """Every escalation the run recorded whose reason names the turn
    reference, in the order the stops were made."""
    return [entry["message"]
            for entry in passes.history_of(baseline.run_dir_of(target_root))
            if entry["event"] == "escalated" and REFERENCE in entry["message"]]


def baseline_test_file(target_root: Path) -> str:
    """What the writing stage's revert-check baseline holds of the file its
    turn repaired."""
    return (baseline.baseline_at(target_root) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8")


@pytest.mark.parametrize("damage", UNREADABLE)
def test_a_resume_with_the_reference_still_unreadable_runs_the_check_and_stops_again(
    damage, suite_target, suite_harness,
):
    """Resumed with the reference as the stop left it — there and unreadable
    — the run re-runs the revert check without invoking the stage's agent,
    reaches no verdict again, and stops again at that check naming the
    reference, with the baseline still holding what the governed file held
    before the turn. The resume takes no reference of its own, which would
    already hold the turn's edit and judge nothing, and rebuilds none over a
    reference that is there. The test beneath is the control; the reference
    the stage deleted is the case after it."""
    stopped_on_a_damaged_reference(suite_target, suite_harness, DAMAGES[damage])
    code, resumed = resume(suite_target, suite_harness)

    assert code == 2, resumed.calls
    assert SUITE_WRITING not in resumed.calls
    state = baseline.state_of(suite_target)
    assert state["status"] == "escalated"
    assert state["unrun_check"][story_coordinator.UNRUN_CHECK] \
        == story_coordinator.UNRUN_REVERT_CHECK
    assert state["unrun_check"][story_coordinator.UNRUN_STAGE] == SUITE_WRITING
    assert "permitted" not in baseline.record_of(suite_target)
    _, summary = baseline.evidence(suite_target)
    assert REFERENCE in summary
    # One stop before the resume and one made by the check it re-ran.
    assert len(escalations_naming_the_reference(suite_target)) == 2
    assert baseline_test_file(suite_target) == baseline.TEST_APP_AT_HEAD


@pytest.mark.parametrize("damage", sorted(DAMAGES))
def test_a_reference_taken_at_that_resume_would_have_judged_nothing(
    damage, suite_target, suite_harness, tmp_path,
):
    """The control: the same stop resumed through a coordinator in which every
    invocation begins a turn, a re-run included, takes a reference and a
    baseline at the resume, finds the turn changed nothing against them, and
    completes with no verdict ever reached on the stage's governed edit — the
    narrowing to nothing the real resume refuses, whether it stops again on
    an unreadable reference or decides against a rebuilt one. For the deleted
    reference the resume has already rebuilt it before the stage loop, and
    the mutated loop begins a turn over it all the same."""
    stopped_on_a_damaged_reference(suite_target, suite_harness, DAMAGES[damage])
    code, _ = resume(suite_target, suite_harness,
                     module=beginning_a_turn_every_time(tmp_path))

    assert code == 0
    assert baseline.state_of(suite_target)["status"] == "completed"
    assert "permitted" not in baseline.record_of(suite_target)
    assert len(escalations_naming_the_reference(suite_target)) == 1
    assert baseline_test_file(suite_target) == baseline.TEST_APP_REPAIRED


def test_a_resume_with_the_reference_deleted_rebuilds_it_from_the_copy_and_decides(
    suite_target, suite_harness,
):
    """Resumed after the stage deleted its own turn reference during its
    turn, the run rebuilds the reference from the copy that turn left beside
    it and re-runs the revert check against it, without invoking the stage's
    agent: the forced repair is decided and permitted and the run completes.
    The copy still holds what the governed file held before the turn, the
    rebuilt reference holds that content's digest and says it was rebuilt
    from the copy, and events.log says so. The controls are the test above,
    and the test beneath: the same resume through a coordinator that
    rebuilds nothing stops again."""
    damaged = stopped_on_a_damaged_reference(suite_target, suite_harness,
                                             DAMAGES[DELETED])
    code, resumed = resume(suite_target, suite_harness)

    assert code == 0, resumed.calls
    assert SUITE_WRITING not in resumed.calls
    assert baseline.state_of(suite_target)["status"] == "completed"
    record = baseline.record_of(suite_target)
    assert record["ran"] is True
    assert record["permitted"] is True
    assert record["paths"] == ["tests/test_app.py"]
    # The one stop before the resume, and none made by the check it re-ran.
    assert len(escalations_naming_the_reference(suite_target)) == 1
    assert baseline_test_file(suite_target) == baseline.TEST_APP_AT_HEAD

    run_dir = baseline.run_dir_of(suite_target)
    copy = baseline.baseline_at(suite_target).relative_to(run_dir).as_posix()
    rebuilt = json.loads(reference_of(suite_target).read_text(encoding="utf-8"))
    assert rebuilt[story_coordinator.TURN_REBUILT_FROM] == copy
    assert rebuilt["paths"]["tests/test_app.py"] \
        == json.loads(damaged.held)["paths"]["tests/test_app.py"]
    note = story_coordinator.rebuild_note(
        story_coordinator.RebuiltReference(SUITE_WRITING, copy))
    assert copy in note and SUITE_WRITING in note
    assert note in (run_dir / "events.log").read_text(encoding="utf-8")


def test_without_the_rebuild_that_resume_would_have_stopped_again(
    suite_target, suite_harness, tmp_path,
):
    """The control: the same resume through a coordinator that rebuilds
    nothing re-runs the check against a reference that is still gone,
    reaches no verdict, and stops again at that check naming it — the stop
    the rebuild replaces."""
    stopped_on_a_damaged_reference(suite_target, suite_harness,
                                   DAMAGES[DELETED])
    code, resumed = resume(suite_target, suite_harness,
                           module=without_the_rebuild(tmp_path))

    assert code == 2, resumed.calls
    assert SUITE_WRITING not in resumed.calls
    state = baseline.state_of(suite_target)
    assert state["unrun_check"][story_coordinator.UNRUN_CHECK] \
        == story_coordinator.UNRUN_REVERT_CHECK
    assert "permitted" not in baseline.record_of(suite_target)
    assert len(escalations_naming_the_reference(suite_target)) == 2
    assert not reference_of(suite_target).exists()


def stopped_on_a_clone_that_cannot_be_built(target_root: Path, harness: Path,
                                            monkeypatch) -> dict:
    """The forced repair, with the revert check's clone unbuildable on this
    machine until the test puts the builder back — a stop the developer
    clears without touching the tree or the run directory. Returns the
    reference's digests as the stop left them."""
    builder = story_coordinator._build_clone

    def unbuildable(*args, **kwargs):
        raise RuntimeError("the clone could not be built")

    monkeypatch.setattr(story_coordinator, "_build_clone", unbuildable)
    code, runner = baseline.run(target_root, harness,
                                {SUITE_WRITING: [baseline.forced_repair]})
    monkeypatch.setattr(story_coordinator, "_build_clone", builder)
    assert code == 2, runner.calls
    assert baseline.state_of(target_root)["unrun_check"][
        story_coordinator.UNRUN_CHECK] == story_coordinator.UNRUN_REVERT_CHECK
    return json.loads(reference_of(target_root).read_text(
        encoding="utf-8"))["paths"]


def test_a_resumed_check_decides_against_the_reference_the_turn_began_with(
    suite_target, suite_harness, monkeypatch,
):
    """The resume re-runs the revert check the stopped turn could not finish,
    without invoking the stage's agent, and decides it against the reference
    that turn began with: its digests are the ones the stop left, the content
    it restores from holds what the governed file held before the turn, and
    the forced repair is permitted."""
    began_with = stopped_on_a_clone_that_cannot_be_built(
        suite_target, suite_harness, monkeypatch)
    code, resumed = resume(suite_target, suite_harness)

    assert code == 0, resumed.calls
    assert SUITE_WRITING not in resumed.calls
    record = baseline.record_of(suite_target)
    assert record["ran"] is True
    assert record["permitted"] is True
    assert record["paths"] == ["tests/test_app.py"]
    assert json.loads(reference_of(suite_target).read_text(
        encoding="utf-8"))["paths"] == began_with
    assert (baseline.baseline_at(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_AT_HEAD


def test_a_reference_taken_at_the_resume_would_have_had_nothing_to_decide(
    suite_target, suite_harness, monkeypatch, tmp_path,
):
    """The control: the same stop resumed through a coordinator in which every
    invocation begins a turn. The re-run takes a reference at the resume,
    which already holds the repair, so the check decides nothing — the record
    is still the stopped one's, with no verdict — and the reference's digests
    are no longer the ones the turn began with."""
    began_with = stopped_on_a_clone_that_cannot_be_built(
        suite_target, suite_harness, monkeypatch)
    code, _ = resume(suite_target, suite_harness,
                     module=beginning_a_turn_every_time(tmp_path))

    assert code == 0
    record = baseline.record_of(suite_target)
    assert record["ran"] is False
    assert "permitted" not in record
    assert json.loads(reference_of(suite_target).read_text(
        encoding="utf-8"))["paths"] != began_with


# --------------------------------------------------------------------------
# A later entry reaching a stage whose turn completed begins a turn
# --------------------------------------------------------------------------


def stopped_after_the_writing_stages_turn(target_root: Path, harness: Path,
                                          module=story_coordinator):
    """The writing stage's turn makes the forced repair and completes; the
    run is interrupted in the stage after it, and what it left is committed,
    as a resume of a run that recorded no stop requires."""
    interrupted = baseline.Runner(
        target_root, {SUITE_WRITING: [baseline.forced_repair]},
        interrupt=(baseline.VALIDATING, 1))
    with pytest.raises(KeyboardInterrupt):
        module.run_story("story-001", harness, target_root, interrupted)
    assert baseline.record_of(target_root)["permitted"] is True
    conftest.commit_setup(baseline.worked_in(target_root),
                          "what the resumed run starts from")


def resumed_at_the_writing_stage(target_root: Path, harness: Path, module):
    runner = baseline.Runner(
        target_root, {SUITE_WRITING: [baseline.appends_free_coverage]})
    code = module.run_story("story-001", harness, target_root, runner,
                            SUITE_WRITING)
    return code, runner


def test_a_later_entry_judges_the_stage_against_what_its_own_turn_found(
    suite_target, suite_harness,
):
    """Resumed at the writing stage, the new entry's turn appends coverage
    nothing forced to the file the earlier entry's turn repaired. It is
    judged against what this turn found — the repair — so reverting it
    leaves the suite passing, it is refused and undone, and the repair
    stays."""
    stopped_after_the_writing_stages_turn(suite_target, suite_harness)
    code, resumed = resumed_at_the_writing_stage(
        suite_target, suite_harness, story_coordinator)

    assert code == 0, resumed.calls
    assert resumed.calls[0] == SUITE_WRITING
    record = baseline.record_of(suite_target)
    assert record["permitted"] is False
    assert record["reverted"]["restored"] == ["tests/test_app.py"]
    assert (baseline.worked_in(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_REPAIRED


def test_before_this_story_the_later_entrys_addition_was_permitted(
    suite_target, suite_harness, tmp_path,
):
    """The control: through the coordinator as it stood before this story the
    new entry's turn is judged against what the stage first found, so the
    revert takes the repair with the coverage, the suite fails, and the
    unforced addition stands."""
    module = before_this_story(tmp_path)
    stopped_after_the_writing_stages_turn(suite_target, suite_harness, module)
    code, resumed = resumed_at_the_writing_stage(
        suite_target, suite_harness, module)

    assert code == 0, resumed.calls
    assert baseline.record_of(suite_target)["permitted"] is True
    assert (baseline.worked_in(suite_target) / "tests" / "test_app.py") \
        .read_text(encoding="utf-8") == baseline.TEST_APP_WITH_FREE_COVERAGE
