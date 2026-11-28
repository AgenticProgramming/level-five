"""A tree a passing fresh-clone run already tested is not tested again.

Every new verification of a story run is preceded by a whole-suite run in a
fresh clone. story-286 spares the run where it would prove nothing new: a
verification whose tree has the fingerprint of a tree a passing fresh-clone
run in this story already tested, under the same configured command and
runner, is given that run's record without the suite being run. The record it
is given and a line in events.log both say the result was reused and name the
run it came from. A tree whose fingerprint differs from every such run's, or
whose fingerprint cannot be read, is tested; and a red run's result is never
reused, because a red result says the tree is broken and a later verification
of it has to be given a run that can say otherwise.

The fingerprint is `suite_pass.fingerprint`, the one way a tested tree is
named, so the canonical record the completion's suite-pass publication reads
describes the run, made or reused, that tested the tree the verification
judged — which is what lets a reused pass be published.

Every case is driven through `story_coordinator.run_story` with the fake
runner `tests/test_coordinator_runs_the_suite.py` shares, against its target,
whose suite appends to a log every time it runs: "the suite was not run" is a
count of that log, not an inference from the records. The earlier passing runs
a reuse compares against are also handed to the comparison directly, so each
way a run is excluded — another command, another runner, a red result, another
tree — is shown beside the same entry that is reused.

Every absence asserted here sits beside the case that produces it:

  * "the suite ran once for two verifications" beside the same run whose
    second turn of the authoring stage changes the tree, which runs it twice;
  * "the first record carries no reuse" beside the second, which does, and
    "no reuse line" in a changed or unreadable tree's run beside the unchanged
    tree's run, which writes one;
  * "a red tree is tested again" beside the passing entry the same comparison
    reuses;
  * "an unreadable fingerprint runs the suite" beside the identical run whose
    fingerprint can be read, which reuses.

Nothing here invokes a model.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import command_words
import conftest
import harness_config
import schema_validator
import story_coordinator
import suite_pass

from test_coordinator_runs_the_suite import (  # noqa: F401 - fixtures
    AUTHORING,
    BROKEN,
    FAILED,
    PASS,
    REPAIR,
    SENTINEL,
    STORY_ID,
    SUITE_ARTIFACT,
    TEST_COMMAND,
    VERIFYING,
    Runner,
    drive,
    harness_root,
    history_of,
    make_target,
    plan_touching_nothing_after,
    read_json,
    record_of,
    retained_of,
    run_dir_of,
    runs_before_each_verification,
    state_of,
    suite_runs_of,
    target_root,
)
from test_self_routing_retry import write

#: The record field saying where a reused record came from, read off the
#: schema's own properties so a rename there reddens the premise below rather
#: than this module asserting a field the record no longer has.
REUSED_FROM = "reused_from"
assert REUSED_FROM in schema_validator.load_schema(
    "clean-clone-result")["properties"], REUSED_FROM

#: The note's kind, as `run_story` appends it beside every other note.
NOTE = "note"

#: A tracked file the authoring stage edits on its second turn where the case
#: changes the tree: written by the target builder, outside the sentinel.
OTHER_FILE = "src/app.py"


def reuse_notes(run_dir: Path) -> list[dict]:
    """Every events.log line composed for a reused run, whatever it names."""
    opening = story_coordinator.reused_fresh_clone_note("")
    return [entry for entry in history_of(run_dir)
            if entry["event"] == NOTE and entry["message"].startswith(opening)]


class ChangingRunner(Runner):
    """The shared runner, whose authoring stage also edits another tracked
    file on the turns named in `changes`, naming it in its changed-files
    record, so the tree that turn leaves differs from every tree before it."""

    def __init__(self, *args, changes: tuple[int, ...] = (), **kwargs):
        super().__init__(*args, **kwargs)
        self.changes = changes

    def _write(self, artifact, stage, call, verdict, changed):
        if stage == AUTHORING and call in self.changes and \
                artifact == self._declaration(stage).get("changed_files"):
            write(self.tree / OTHER_FILE, f"print('turn {call}')\n")
            changed = [*changed, OTHER_FILE]
        super()._write(artifact, stage, call, verdict, changed)


#: The authoring stage puts the sentinel back to what it found, breaking the
#: suite again on a tree a red run already tested.
UNREPAIR = "unrepair"


class UnrepairingRunner(Runner):
    """The shared runner, with one more action: `UNREPAIR` writes the
    sentinel back to the content the target was built with, so the tree that
    turn leaves is the tree the first, red, run tested."""

    def __init__(self, *args, found: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.found = found

    def _write(self, artifact, stage, call, verdict, changed):
        plan = self.plan.get(stage, [])
        if stage == AUTHORING and call <= len(plan) and \
                plan[call - 1] == UNREPAIR and \
                artifact == self._declaration(stage).get("changed_files"):
            write(self.tree / SENTINEL, self.found)
            changed = [SENTINEL]
        super()._write(artifact, stage, call, verdict, changed)


def head_of(tree: Path) -> str:
    """The commit a tree stands on, asked of git."""
    return subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"],
                          capture_output=True, text=True,
                          check=True).stdout.strip()


def driven(target_root: Path, harness: Path, runner: Runner):
    code = story_coordinator.run_story(STORY_ID, harness, target_root, runner)
    return code, runner, run_dir_of(target_root)


#: The authoring stage repairs the suite on its first turn and finds nothing
#: left to change on its second; the verifier fails the first verification,
#: which routes back to the authoring stage, and passes the second.
TWICE_OVER_ONE_TREE = plan_touching_nothing_after([REPAIR, REPAIR])


@pytest.fixture
def reused_run(target_root, harness_root):
    """Two verifications of one tree: the second is the reuse."""
    return drive(target_root, harness_root, TWICE_OVER_ONE_TREE,
                 verdicts=[FAILED, PASS])


# --------------------------------------------------------------------------
# An unchanged tree is given the earlier run's record, and a changed one a run
# --------------------------------------------------------------------------


def test_an_unchanged_tree_is_given_the_earlier_passing_runs_record_unrun(
    reused_run, target_root,
):
    """Two verifications, one real run: the second verification's tree is the
    first's, which a passing run already tested, so the suite is not run for
    it and its record is that run's, saying so and naming it."""
    code, runner, run_dir = reused_run
    first, second = (read_json(run_dir / retained_of(attempt, attempt))
                     for attempt in (1, 2))
    canonical = record_of(run_dir)

    assert code == 0
    assert runner.calls == [AUTHORING, VERIFYING, AUTHORING, VERIFYING]
    assert len(suite_runs_of(target_root)) == 1
    assert runs_before_each_verification(history_of(run_dir)) == [1, 0]
    # The first run was made, so its record names no other; the reuse names it.
    assert REUSED_FROM not in first
    assert second[REUSED_FROM] == retained_of(1, 1)
    assert canonical == second
    # What the reuse is given is what the earlier run recorded, the tree and
    # fingerprint a publication reads among it.
    assert first["exit_code"] == 0 and first["fingerprint"]
    assert {field: value for field, value in second.items()
            if field != REUSED_FROM} == {
        field: first[field] for field in second if field != REUSED_FROM}
    assert state_of(run_dir)["verification_run"][REUSED_FROM] == retained_of(1, 1)


def test_a_changed_tree_is_tested_again(make_target, harness_root):
    """The control: the same run, whose authoring stage changes another file
    on its second turn, gives the second verification a run of its own."""
    target_root = make_target("changed-on-the-retry")
    code, _, run_dir = driven(target_root, harness_root, ChangingRunner(
        target_root, TWICE_OVER_ONE_TREE, [FAILED, PASS], changes=(2,)))
    passing = state_of(run_dir)["passing_runs"]

    assert code == 0
    assert len(suite_runs_of(target_root)) == 2
    assert runs_before_each_verification(history_of(run_dir)) == [1, 1]
    assert REUSED_FROM not in record_of(run_dir)
    assert reuse_notes(run_dir) == []
    assert len({run["fingerprint"] for run in passing}) == len(passing) == 2


def test_the_record_and_events_log_say_the_result_was_reused_and_name_its_run(
    reused_run,
):
    """The verification is given the reused record — its prompt carries the
    record naming the run it came from — and events.log says so, in the line
    the coordinator composes for it, between the pass of the first
    verification and the start of the second, followed by the pass line the
    reuse stands for. The first verification's prompt, given a run of its
    own, names no run it was reused from."""
    _, runner, run_dir = reused_run
    history = history_of(run_dir)
    first_prompt, second_prompt = runner.prompts[VERIFYING]
    line = story_coordinator.reused_fresh_clone_note(retained_of(1, 1))

    assert REUSED_FROM in second_prompt and retained_of(1, 1) in second_prompt
    assert REUSED_FROM not in first_prompt
    [note] = reuse_notes(run_dir)
    assert note["message"] == line
    assert note["stage"] == VERIFYING
    at = history.index(note)
    starts = [index for index, entry in enumerate(history)
              if entry["event"] == "stage-started" and entry["stage"] == VERIFYING]
    assert starts[0] < at < starts[1]
    assert [entry["event"] for entry in history[at + 1:starts[1]]] == [
        "clean-clone-passed"]
    assert "suite-rerun-started" not in [
        entry["event"] for entry in history[starts[0]:starts[1]]]


def test_a_reuse_after_a_resume_names_the_earlier_runs_output_where_it_now_is(
    target_root, harness_root,
):
    """A resume moves the stopped entry's retained records into the entry
    directory it opens, the earlier passing run's pair among them. A
    verification of the resumed run whose tree is the one that run tested
    reuses it, and every copy of the record it is given — the canonical
    record, its retained copy, and the state's record of the run its
    verification was given — names an output that is there, under the
    entry directory, holding that earlier run's output, while the record it
    was reused from is named where it now is too.

    The stopped run fails every verification over one unchanged tree until
    the retry ceiling stops it, so one run is made and every later
    verification reuses it; the ceiling is read off the harness the run
    executes under. The resume touches nothing, so its one verification is
    of the same tree."""
    ceiling = harness_config.load_rules(harness_root)["max_retries"]
    verifications = ceiling + 1
    code, _, run_dir = drive(
        target_root, harness_root,
        plan_touching_nothing_after([REPAIR] * verifications),
        verdicts=[FAILED] * verifications)
    assert code != 0
    assert state_of(run_dir)["status"] == "escalated"
    assert len(suite_runs_of(target_root)) == 1
    [earlier] = state_of(run_dir)["passing_runs"]
    earlier_output = Path(earlier["output_path"]).read_text(encoding="utf-8")

    resumed = Runner(target_root, plan_touching_nothing_after([]), [PASS])
    code = story_coordinator.run_story(STORY_ID, harness_root, target_root,
                                       resumed)
    opened = story_coordinator.entry_dir(run_dir, 1).resolve()
    state = state_of(run_dir)
    canonical = record_of(run_dir)

    assert code == 0
    assert resumed.calls == [VERIFYING]
    # The resumed verification was given the earlier run, not a run of its
    # own, and the earlier run's pair is where the resume moved it.
    assert len(suite_runs_of(target_root)) == 1
    assert len(reuse_notes(run_dir)) == verifications
    assert (run_dir / canonical[REUSED_FROM]).resolve().is_relative_to(opened)
    assert (run_dir / canonical[REUSED_FROM]).is_file()
    for given in (canonical, read_json(run_dir / retained_of(1, 1)),
                  state["verification_run"]):
        output = Path(given["output_path"])
        assert output.is_file(), given
        assert output.resolve().is_relative_to(opened), given
        assert output.read_text(encoding="utf-8") == earlier_output


# --------------------------------------------------------------------------
# A red result is never reused
# --------------------------------------------------------------------------


def test_a_red_tree_tested_again_is_given_a_run_of_its_own(make_target,
                                                          harness_root):
    """Red, then green, then the red tree again: the third verification's
    tree has the fingerprint the first, red, run recorded, and a passing run
    of another tree stands between them — so the only result that could be
    reused is red, and the suite is run for it."""
    target_root = make_target("red-tree-again")
    found = (target_root / SENTINEL).read_text(encoding="utf-8")
    code, _, run_dir = driven(target_root, harness_root, UnrepairingRunner(
        target_root, plan_touching_nothing_after([BROKEN, REPAIR, UNREPAIR]),
        [FAILED, FAILED, PASS], found=found))
    red, green, again = (read_json(run_dir / retained_of(attempt, attempt))
                         for attempt in (1, 2, 3))

    assert len(suite_runs_of(target_root)) == 3
    assert runs_before_each_verification(history_of(run_dir)) == [1, 1, 1]
    assert (red["exit_code"], green["exit_code"]) == (1, 0)
    assert again["fingerprint"] == red["fingerprint"] != green["fingerprint"]
    assert again["exit_code"] == 1
    assert REUSED_FROM not in again
    assert reuse_notes(run_dir) == []
    assert [run["result_path"] for run in state_of(run_dir)["passing_runs"]] == [
        retained_of(2, 2)]
    # A verification passed over the red run, so the run ends refused.
    assert code != 0


def test_a_red_run_on_an_unchanged_tree_is_followed_by_another_run(make_target,
                                                                  harness_root):
    """A red first run, and a retry that changes nothing: the second
    verification's tree is the one the red run tested, and it is given a run
    of its own rather than the red result."""
    target_root = make_target("red-then-unchanged")
    code, _, run_dir = drive(target_root, harness_root,
                             plan_touching_nothing_after([BROKEN, BROKEN]),
                             verdicts=[FAILED, PASS])

    assert len(suite_runs_of(target_root)) == 2
    assert runs_before_each_verification(history_of(run_dir)) == [1, 1]
    assert REUSED_FROM not in record_of(run_dir)
    assert record_of(run_dir)["exit_code"] == 1
    assert reuse_notes(run_dir) == []
    assert state_of(run_dir)["passing_runs"] == []
    assert code != 0


# --------------------------------------------------------------------------
# A fingerprint that cannot be read means the suite runs
# --------------------------------------------------------------------------


def _none(*_args, **_kwargs):
    return None


def _empty(*_args, **_kwargs):
    return ""


def _raises(*_args, **_kwargs):
    raise OSError("the tree could not be read")


UNREADABLE = {"none": _none, "empty": _empty, "raises": _raises}


@pytest.mark.parametrize("how", sorted(UNREADABLE))
def test_a_fingerprint_that_cannot_be_read_runs_the_suite(
    target_root, harness_root, monkeypatch, how,
):
    """The reuse run above, with the probe's reading of the second
    verification's tree failing — None, empty, or raising — and every other
    reading left as it is. The suite is run for that verification and its
    record carries no reuse; the control is that run unpatched, which reuses.
    """
    real = suite_pass.fingerprint
    calls: list[int] = []

    def unreadable_at_the_probe(*args, **kwargs):
        calls.append(len(calls) + 1)
        # The first reading is the first run's own; the second is the probe
        # made before the second verification.
        if len(calls) == 2:
            return UNREADABLE[how](*args, **kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(story_coordinator.suite_pass, "fingerprint",
                        unreadable_at_the_probe)
    code, _, run_dir = drive(target_root, harness_root, TWICE_OVER_ONE_TREE,
                             verdicts=[FAILED, PASS])

    assert code == 0
    # The probe was reached, and the second run's own reading followed it.
    assert len(calls) >= 3
    assert len(suite_runs_of(target_root)) == 2
    assert runs_before_each_verification(history_of(run_dir)) == [1, 1]
    assert REUSED_FROM not in record_of(run_dir)
    assert record_of(run_dir)["fingerprint"]
    assert reuse_notes(run_dir) == []


# --------------------------------------------------------------------------
# Only a passing run under the same command and runner is reused
# --------------------------------------------------------------------------


@pytest.fixture
def passed_once(make_target, harness_root):
    """A completed run whose one verification was given a passing run: the
    tree that run left, its configuration, and the passing run it recorded."""
    target_root = make_target("passed-once")
    code, _, run_dir = drive(target_root, harness_root)
    assert code == 0
    [entry] = state_of(run_dir)["passing_runs"]
    return (conftest.run_root_for(target_root),
            harness_config.load_config(target_root), entry)


def reused(tree: Path, config: dict, reusable: list[dict],
           test_command: str = TEST_COMMAND):
    return story_coordinator._reused_run(tree, config, test_command, reusable)


def with_record(entry: dict, **changes) -> dict:
    return {**entry, "record": {**entry["record"], **changes}}


def test_a_passing_run_of_this_tree_under_this_command_and_runner_is_reused(
    passed_once,
):
    """The control for the exclusions below: the entry the run recorded is
    reused for its own tree, newest first where two would do."""
    tree, config, entry = passed_once
    found = reused(tree, config, [entry])
    newer = {**entry, "result_path": "a-newer-record.json"}

    assert found is not None
    assert found.reused_from == entry["result_path"]
    assert found.exit_code == 0
    assert found.fingerprint == entry["fingerprint"]
    assert reused(tree, config, [entry, newer]).reused_from == newer["result_path"]


def test_a_run_under_another_command_or_runner_or_that_was_red_is_not_reused(
    passed_once,
):
    """The same entry, changed in one thing at a time, matches nothing: a
    different configured command, a different runner, a red result, or a
    different tree."""
    tree, config, entry = passed_once
    words = command_words.split(TEST_COMMAND)
    another_runner = f"{words[0]}-another"

    assert reused(tree, config, [entry], command_words.join(
        [*words, "--another-argument"])) is None
    assert reused(tree, {**config, "verification_runner": another_runner},
                  [entry]) is None
    assert reused(tree, config, [with_record(entry, runner=another_runner)]) is None
    assert reused(tree, config, [with_record(entry, exit_code=1)]) is None
    assert reused(tree, config, [{**entry, "fingerprint": "0" * 40}]) is None
    assert reused(tree, config, []) is None


# --------------------------------------------------------------------------
# A reused pass is what the publication decides on
# --------------------------------------------------------------------------


def test_the_reused_record_decides_the_publication_as_the_run_it_copies(
    reused_run, target_root,
):
    """The canonical record after a reuse is the one the completion's
    suite-pass publication reads. Decided against the commit the run ended
    on, it publishes the tree the earlier run tested exactly as that run's
    own record does."""
    _, _, run_dir = reused_run
    tree = conftest.run_root_for(target_root)
    config = harness_config.load_config(target_root)
    commit = head_of(tree)

    def decided(record: Path):
        return suite_pass.decide(record, tree, config, story_id=STORY_ID,
                                 remote="origin", commit=commit)

    from_reuse = decided(run_dir / SUITE_ARTIFACT)
    from_the_run = decided(run_dir / retained_of(1, 1))

    assert REUSED_FROM in record_of(run_dir)
    assert from_reuse.question is not None, from_reuse.reason
    assert from_reuse.question == from_the_run.question

