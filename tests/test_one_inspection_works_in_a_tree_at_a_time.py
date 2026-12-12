"""Independent validation for story-313 (brief #522): `l5-inspect` marks itself
as running, and one inspection or run works in a working tree at a time.

Every inspection made in a working tree writes its findings to one file there
and appends to one log, and so does the inspection a story's run makes of its
own change. Two at once could each lose or take the other's findings. So
`l5-inspect` holds a lock for the tree it inspects for as long as its process
lives, and says in the tree's log when it began and when it ended. Written from
the story's acceptance criteria rather than from the implementation:

  * **known to be going** — for exactly as long as its process lives, however
    it ends: returning, a dry run among them, raising, or killed. One that
    died leaves its beginning in the log and no ending;
  * **what it says in the log** — when it began and over what, and when it
    ended and what it found and filed;
  * **refused beside another** — in a tree another `l5-inspect` is going in, or
    a story's run is working in, before anything is inspected, filed or
    written; and not in any other tree of the repository;
  * **a run refused beside it** — where the run would work in a tree an
    `l5-inspect` is going in, before it creates or changes anything, the run a
    waiting plan's approval would start included;
  * **two started together** — each holds its own lock by the time it looks
    for the other, so no two can both find the tree free;
  * **a lock or a line that cannot be made** — is said once and costs the
    inspection nothing;
  * **a run's own inspection** — takes no such lock and writes no such line.

The inspections and runs that are going are child processes: `l5-inspect`
itself, with the inspection it makes standing still until it is told to end,
and the holders `tests/test_a_story_is_not_run_twice_at_once.py` starts. Each
says it has got there before anything is asked. The refusals are then asked for
in this process, through each command's own entry.

Each refusal sits beside the same invocation once what refused it has gone,
which goes on; and "nothing was written" is a comparison of every file, whose
control is that same invocation writing.

Nothing here invokes a model, sleeps or reads a clock.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import conftest
import exclusive_lock
import harness_config
import inspection
import story_coordinator
import worktrees

import test_a_run_that_cannot_write_stops_with_the_reason as stops
import test_a_story_is_not_run_twice_at_once as twice
import test_an_unapproved_plan_is_approved_when_its_story_is_run as approving
import test_foreign_work_refusal as foreign
import test_inspection as inspections
from test_a_long_command_keeps_the_machine_awake import drive_l5_inspect
from test_a_run_that_cannot_write_stops_with_the_reason import (  # noqa: F401 - fixtures used by name
    configured_workflow,
    harness,
)
from test_a_story_is_found_by_its_brief import CANONICAL, LABEL, a_story_with_a_run
from test_a_story_is_not_run_twice_at_once import holders, holding  # noqa: F401 - a fixture used by name
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401
    config_of,
    repository,
    snapshot,
    the_tree_of,
)

L5_INSPECT = conftest.HARNESS_ROOT / "scripts" / "l5-inspect"
STORY = stops.STORY_ID

#: `l5-inspect` itself, its inspection standing still: it says it is
#: inspecting and then waits on its input until that is closed or the process
#: is killed, and returns or raises as it is told. Arguments: the
#: orchestration directory, the script, the tree it is started in, how its
#: inspection ends, and `l5-inspect`'s own arguments.
GOING = """\
import os, runpy, sys
sys.path.insert(0, sys.argv[1])
import inspection
script, tree, how = sys.argv[2:5]
def inspect(target_root, config, harness_root, *, arguments, dry_run):
    print("inspecting", flush=True)
    sys.stdin.read()
    if how == "raises":
        raise RuntimeError("the inspection raised, as this test arranges")
    return inspection.Report(dry_run=dry_run)
inspection.inspect = inspect
os.chdir(tree)
sys.argv = [script, *sys.argv[5:]]
runpy.run_path(script, run_name="__main__")
"""


def an_l5_inspect_going(holders, tree: Path, *arguments: str,
                        how: str = "returns") -> twice.Holder:
    """`l5-inspect` in a process of its own, part-way through its inspection
    of `tree`."""
    going = twice.Holder(GOING, L5_INSPECT, tree, how, *arguments,
                         ready="inspecting")
    holders.append(going)
    return going


def log_of(tree: Path) -> Path:
    return inspection.findings_paths(tree, config_of(tree))[1]


def marks_in(tree: Path) -> list[inspection.Mark]:
    """The lines inspections marked the tree's log with, oldest first."""
    log = log_of(tree)
    if not log.is_file():
        return []
    read = map(inspection.read_mark, log.read_text(encoding="utf-8").split("\n"))
    return [mark for mark in read if mark is not None]


class Inspected:
    """One `l5-inspect` started in this process, through its own entry, and
    what it did: its exit status, whether it got as far as inspecting, and
    what it said on stderr."""

    def __init__(self, monkeypatch, capsys, tree: Path):
        made: list[bool] = []
        capsys.readouterr()
        with monkeypatch.context() as patched:
            self.code = drive_l5_inspect(patched, tree, lambda: made.append(True))
        self.went_on = bool(made)
        self.err = capsys.readouterr().err


# --------------------------------------------------------------------------
# Known to be going, and what it says in the log
# --------------------------------------------------------------------------


@pytest.mark.parametrize("how, arguments, marked", [
    ("returns", (), [inspection.BEGAN, inspection.ENDED]),
    ("returns", ("--dry-run",), [inspection.BEGAN, inspection.ENDED]),
    ("raises", (), [inspection.BEGAN]),
    ("killed", (), [inspection.BEGAN]),
], ids=["returns", "returns from a dry run", "raises", "killed"])
def test_an_inspection_is_known_to_be_going_for_exactly_as_long_as_its_process_lives(
        repository, holders, how, arguments, marked):
    """Asked before it starts, while it inspects and once its process has
    ended. Its beginning is in the log by the time it inspects, and its ending
    only where it finished, which is what tells one that finished from one
    that died."""
    assert not inspection.inspection_going(repository)

    going = an_l5_inspect_going(holders, repository, *arguments, how=how)
    assert inspection.inspection_going(repository)
    assert [mark.act for mark in marks_in(repository)] == [inspection.BEGAN]

    status = going.killed() if how == "killed" else going.let_go()

    assert (status == 0) == (how == "returns")
    assert not inspection.inspection_going(repository)
    assert [mark.act for mark in marks_in(repository)] == marked


def test_an_inspection_says_in_the_log_what_it_is_over_and_what_it_found_and_filed(
        tmp_path):
    """Over real inspections of one tree, each marked as `l5-inspect` marks
    it: the scopes it was given, how many findings it had and filed, what a
    dry run would have filed instead, and that a scope delivered no findings
    where one did not, so a count of none is not read as having looked."""
    target = inspections.target_repository(tmp_path)
    config = inspections.configuration()
    scopes = (inspections.SOURCE_DIR, inspections.TESTS_DIR)
    found = [inspections.brief(slug=f"a-finding-of-this-test-{one}")
             for one in ("first", "second", "third")]

    def ending(act, **options) -> inspection.Mark:
        report = inspections.inspecting(tmp_path, act=act, target=target,
                                       config=config, **options).report
        assert inspection.mark_beginning(target, config, scopes) == ""
        assert inspection.mark_ending(target, config, report) == ""
        _, log = inspection.findings_paths(target, config)
        marks = [mark for mark in map(
            inspection.read_mark, log.read_text(encoding="utf-8").split("\n"))
            if mark]
        began, ended = marks[-2:]
        assert began.act == inspection.BEGAN
        assert all(scope in began.said for scope in scopes)
        assert ended.act == inspection.ENDED
        return ended

    would = ending(inspections.writes(*found), dry_run=True)
    assert "found 3" in would.said and "would file 3" in would.said
    filed = ending(inspections.writes(*found))
    assert "found 3" in filed.said and "filed 3" in filed.said
    assert "would" not in filed.said
    nothing = ending(inspections.writes())
    assert "found 0" in nothing.said and "no findings file" not in nothing.said
    undelivered = ending(inspections.writes_nothing)
    assert "no findings file" in undelivered.said


def test_an_inspection_a_run_makes_is_not_one_l5_inspect_is_making(tmp_path):
    """A run's inspection belongs to the run, and is made by the call
    `l5-inspect` makes inside its lock. Asked while its agent works, as the
    case above asks it of an `l5-inspect`: no inspection is going in the
    tree, and its log carries no line saying that one began."""
    target = inspections.target_repository(tmp_path)
    config = inspections.configuration()
    _, log = inspection.findings_paths(target, config)
    going: list[bool] = []

    def asked_while_its_agent_works(artifact: Path, index: int) -> None:
        going.append(inspection.inspection_going(target))
        inspections.writes()(artifact, index)

    inspections.inspecting(tmp_path, act=asked_while_its_agent_works,
                          target=target, config=config)

    assert going == [False]
    written = log.read_text(encoding="utf-8") if log.exists() else ""
    assert not [line for line in written.split("\n") if inspection.read_mark(line)]


# --------------------------------------------------------------------------
# l5-inspect refused
# --------------------------------------------------------------------------


def test_a_second_l5_inspect_in_the_same_tree_is_refused_before_it_does_anything(
        repository, holders, monkeypatch, capsys):
    going = an_l5_inspect_going(holders, repository)
    before = snapshot(repository)

    refused = Inspected(monkeypatch, capsys, repository)

    assert refused.code == 1
    assert not refused.went_on
    assert snapshot(repository) == before
    # What it met, and what to do about it.
    assert "another l5-inspect" in refused.err, refused.err
    assert "another working tree" in refused.err, refused.err

    going.let_go()
    after = Inspected(monkeypatch, capsys, repository)
    assert after.code == 0 and after.went_on, after.err
    assert snapshot(repository) != before


def test_inspections_in_different_trees_of_one_repository_go_side_by_side(
        repository, holders, monkeypatch, capsys):
    """Its control is the refusal above, in the tree the first is going in."""
    elsewhere = twice.another_working_tree(repository)
    an_l5_inspect_going(holders, repository)

    beside = Inspected(monkeypatch, capsys, elsewhere)

    assert beside.code == 0 and beside.went_on, beside.err


def test_l5_inspect_is_refused_in_the_tree_a_storys_run_is_working_in_and_in_no_other(
        repository, holders, monkeypatch, capsys):
    """The run's lock is held by a process and its tree stands on the story's
    branch. The refusal names the story as every command does. The same
    inspection of the primary checkout, which the run is not working in, goes
    on beside it, and so does one of the run's tree once the run has ended,
    its state still saying it is running."""
    a_story_with_a_run(repository, STORY, CANONICAL, LABEL,
                       status=story_coordinator.RUNNING_STATUS)
    tree = the_tree_of(repository, STORY)
    run = holding(holders, "run", repository, STORY)
    before = snapshot(tree)

    refused = Inspected(monkeypatch, capsys, tree)

    assert refused.code == 1
    assert not refused.went_on
    assert snapshot(tree) == before
    assert f"{LABEL} ({STORY})" in refused.err, refused.err
    assert "another working tree" in refused.err, refused.err

    beside = Inspected(monkeypatch, capsys, repository)
    assert beside.code == 0 and beside.went_on, beside.err

    run.killed()
    after = Inspected(monkeypatch, capsys, tree)
    assert after.code == 0 and after.went_on, after.err


# --------------------------------------------------------------------------
# l5-run refused
# --------------------------------------------------------------------------


def a_resumed_run_in_its_own_tree(target: Path) -> Path:
    foreign.crashed_run(target, stage=stops.WRITING)
    return conftest.run_root_for(target, STORY)


def a_fresh_run_in_a_checkout_standing_on_its_branch(target: Path) -> Path:
    branch = story_coordinator.story_branch(harness_config.load_config(target), STORY)
    subprocess.run(["git", "-C", str(target), "checkout", "-q", "-b", branch],
                   check=True)
    return target


WHERE_A_RUN_WORKS = {
    "a resumed run, in its own tree": a_resumed_run_in_its_own_tree,
    "a fresh run, in a checkout standing on its branch":
        a_fresh_run_in_a_checkout_standing_on_its_branch,
}


@pytest.mark.parametrize("entry", list(WHERE_A_RUN_WORKS))
def test_a_run_is_refused_where_it_would_work_in_a_tree_an_l5_inspect_is_going_in(
        target_root, harness, capsys, holders, entry):
    """Refused before it creates or changes anything, saying an `l5-inspect`
    is going there and where; the same run goes on once that has ended."""
    tree = WHERE_A_RUN_WORKS[entry](target_root)
    going = holding(holders, "inspection", tree)
    before = twice.snapshot(target_root)

    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert refused.code == 1
    assert refused.runner.calls == []
    assert twice.snapshot(target_root) == before
    assert "l5-inspect" in refused.err, refused.err
    assert str(tree) in refused.err or str(tree.resolve()) in refused.err, refused.err

    going.let_go()
    proceeded = stops.run(target_root, harness, stops.Runner(target_root), capsys)
    assert proceeded.code == 0, proceeded.err
    assert proceeded.runner.calls


def test_a_run_in_a_tree_of_its_own_goes_on_beside_an_l5_inspect_elsewhere(
        target_root, harness, capsys, holders):
    """Its control is the refusal above, in the tree being inspected."""
    holding(holders, "inspection", target_root)

    beside = stops.run(target_root, harness, stops.Runner(target_root), capsys)

    assert beside.code == 0, beside.err
    assert conftest.run_root_for(target_root, STORY) != target_root


def test_a_waiting_plan_is_not_offered_while_an_l5_inspect_is_going_in_its_tree(
        tmp_path):
    """The run an approval starts works in the planning worktree, so the run
    is refused before it asks, with nothing changed anywhere; once the
    inspection has let go, the same run asks."""
    unapproved = approving.leave_unapproved(tmp_path)
    lock = inspection.take_inspection_lock(unapproved.worktree)
    assert lock.handle is not None, lock.problem
    before = approving.state_of(unapproved)
    try:
        refused = approving.run(unapproved, approving.APPROVES)
    finally:
        lock.release()

    assert refused.returncode == 1, refused.stdout + refused.stderr
    assert approving.RUN_QUESTION not in refused.stdout, refused.stdout
    assert "l5-inspect" in refused.stderr, refused.stderr
    assert str(unapproved.worktree.resolve()) in refused.stderr, refused.stderr
    assert approving.state_of(unapproved) == before

    released = approving.run(unapproved, approving.REJECTS)
    assert approving.RUN_QUESTION in released.stdout, released.stdout + released.stderr


# --------------------------------------------------------------------------
# Two started together
# --------------------------------------------------------------------------


def test_each_holds_its_own_lock_by_the_time_it_looks_for_the_other(
        target_root, harness, monkeypatch, capsys):
    """What keeps a run and an `l5-inspect` started together from both going
    on in one tree: whichever looks second finds the first, because neither
    looks before it holds its own lock. Each one's look for the other is
    stopped to ask whether its own lock is held, and after the command has
    ended the same two questions answer that neither is."""
    foreign.crashed_run(target_root, stage=stops.WRITING)
    tree = conftest.run_root_for(target_root, STORY)
    common, _ = worktrees.common_git_dir(tree)

    def run_lock() -> str:
        return story_coordinator.look_at_run(common, STORY).answer

    held: dict[str, object] = {}
    look_for_a_run = story_coordinator.run_working_in
    look_for_an_inspection = inspection.inspection_going

    def as_l5_inspect_looks(at: Path, config: dict) -> str:
        held["l5-inspect"] = look_for_an_inspection(tree)
        return look_for_a_run(at, config)

    def as_the_run_looks(at: Path) -> bool:
        held["l5-run"] = run_lock()
        return look_for_an_inspection(at)

    monkeypatch.setattr(inspection, "inspection_going", as_the_run_looks)
    assert stops.run(target_root, harness, stops.Runner(target_root), capsys).code == 0
    monkeypatch.setattr(story_coordinator, "run_working_in", as_l5_inspect_looks)
    assert Inspected(monkeypatch, capsys, tree).code == 0

    assert held == {"l5-inspect": True, "l5-run": exclusive_lock.HELD}
    assert not look_for_an_inspection(tree)
    assert run_lock() == exclusive_lock.FREE


# --------------------------------------------------------------------------
# What cannot be made is said once, and the inspection goes on
# --------------------------------------------------------------------------


def a_lock_that_cannot_be_made(tree: Path) -> Path:
    lock, problem = inspection.inspection_lock_path(tree)
    assert lock is not None, problem
    lock.mkdir()
    return lock


def a_log_that_cannot_be_written(tree: Path) -> Path:
    log_of(tree).mkdir(parents=True)
    return log_of(tree)


@pytest.mark.parametrize("cannot", [a_lock_that_cannot_be_made,
                                    a_log_that_cannot_be_written])
def test_a_mark_that_cannot_be_made_is_said_once_and_the_inspection_goes_on(
        repository, monkeypatch, capsys, cannot):
    """A directory stands where the file would, which no system writes as one.
    Beside it, the same inspection with nothing in the way says nothing."""
    unhindered = Inspected(monkeypatch, capsys, repository)
    assert unhindered.code == 0 and unhindered.went_on
    assert unhindered.err == ""

    lock, _ = inspection.inspection_lock_path(repository)
    lock.unlink()
    log_of(repository).unlink()
    path = cannot(repository)

    hindered = Inspected(monkeypatch, capsys, repository)

    assert hindered.code == 0 and hindered.went_on
    said = [line for line in hindered.err.split("\n") if path.name in line]
    assert len(said) == 1, hindered.err
    assert "goes on" in said[0], hindered.err
