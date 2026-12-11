"""Independent validation for story-256: a story is not run twice at once.

Nothing stopped a second `l5-run` of a story from taking over a run still
going in another terminal: the second found the state saying "running" and
resumed it, so two runs worked in one tree. A run now holds a lock for its
story for as long as its process lives, kept where every working tree of the
repository finds the same one, and a second run of the story is refused while
another process holds it. The lock is the harness's one exclusive lock, taken
without waiting for its holder, the one the planning lock is taken through
too. A lock held elsewhere is reported once a bounded number of tries has met
it held, since something only looking at it may hold it for an instant; the
tries, and the look itself, are the subject of
`tests/test_a_lock_is_held_exclusively_on_each_system.py`.

This module holds that criterion:

  * **refused while held** — while another process holds a story's run lock,
    a run of that story, fresh or resumed, invoked from the developer's
    checkout or from another working tree of the repository, is refused
    before any act, saying a run of it is still going, whatever the
    environment says;
  * **free once its holder has exited** — once that process has exited, by
    returning or by being killed, the same invocation proceeds;
  * **a run still going** — a run of the story that is in a stage's turn in
    another process holds the lock against a second run, and once that
    process is killed the second resumes it;
  * **released however the run returns** — a run that raised has let its
    lock go;
  * **the planning lock** — refuses while another process holds it, naming
    its file, and is taken once that process has exited, as it always was;
    and whether a planning session is open is a look at it, which leaves no
    file where there was none;
  * **one implementation** — one module of the orchestration, the one for
    exclusive locks, takes a lock on a file itself, to hold it or to look at
    it, and no other does.

The holders are child processes started from this module, each taking its
lock through the harness's own call and saying so before it waits on its
input, so each is known to hold the lock before anything is asked of it. A
holder is let go by closing its input, or killed. Waiting for one to exit is
put under a limit that only stops a holder that never ends from holding up
the suite: a holder told to end, or killed, ends at once on a machine of any
speed, and reaching the limit fails naming it.

The runs execute the workflow
`tests/test_a_run_that_cannot_write_stops_with_the_reason.py` builds, on the
target `tests/conftest.py`'s `target_root` copies; a run recorded as running
is `tests/test_foreign_work_refusal.py`'s `crashed_run`.

Every absence asserted here sits beside a demonstration that the same reading
reports what it is there to catch:

  * "the refused run invoked no agent and left the tree as it was" beside the
    same invocation once the holder has exited, which invokes one and writes;
  * "the run that raised holds no lock" beside a holder that does, which the
    same second run is refused for;
  * "no other module takes a lock itself" beside the same scan over a copy of
    the planning approval that does.

Nothing here invokes a model, reads a clock or sleeps, but for the short waits
a taker makes between its own tries at a lock that is held.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import exclusive_lock
import plan_approval
import story_coordinator

import test_a_run_that_cannot_write_stops_with_the_reason as stops
import test_foreign_work_refusal as foreign
from test_a_run_that_cannot_write_stops_with_the_reason import (  # noqa: F401 - fixtures used by name
    configured_workflow,
    harness,
)

STORY_ID = stops.STORY_ID
WRITING = stops.WRITING
ORCHESTRATION = Path(story_coordinator.__file__).resolve().parent

#: What the refusal says, in the criterion's words. A check of what a text
#: states.
STILL_GOING = "still going"

#: The limit on waiting for a holder that was told to end, or killed. It only
#: stops a holder that never ends from holding up the suite; one that reaches
#: it is a defect or a hang, and fails naming the limit.
NEVER_ENDS = 120

#: A holder of one of the harness's locks. It takes the lock through the
#: harness's own call, says whether it holds it, and then waits on its input
#: until that is closed or it is killed. Arguments: the orchestration
#: directory, which lock, the tree it is taken from and the story, which only
#: a run's lock is named by.
HOLDER = """\
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import inspection
import plan_approval
import story_coordinator
which, tree, story = sys.argv[2], Path(sys.argv[3]), sys.argv[4]
lock = {
    "run": lambda: story_coordinator.take_run_lock(tree, story),
    "planning": lambda: plan_approval.take_planning_lock(tree),
    "inspection": lambda: inspection.take_inspection_lock(tree),
}[which]()
print("held" if lock.handle is not None else "not held: " + lock.problem,
      flush=True)
sys.stdin.read()
"""

#: A run of the story in another process, in its first stage's turn: the
#: turn says so and then waits on its input until that is closed or the
#: process is killed. Arguments: the orchestration directory, the harness
#: root, the tree it is invoked from and the story.
RUN_IN_ITS_TURN = """\
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import story_coordinator
from agent_runner import AgentResult
def runner(prompt, *, stage, **keywords):
    print("in its turn", flush=True)
    sys.stdin.read()
    return AgentResult(ok=False, result_text="ended")
sys.exit(story_coordinator.run_story(
    sys.argv[4], Path(sys.argv[2]), Path(sys.argv[3]), runner))
"""


class Holder:
    """A child process that has said the line it waits on is `ready`."""

    def __init__(self, script: str, *arguments, ready: str):
        self.process = subprocess.Popen(
            [sys.executable, "-c", script, str(ORCHESTRATION),
             *map(str, arguments)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        said = []
        for line in self.process.stdout:
            said.append(line)
            if line.strip() == ready:
                return
        self.ended()
        raise AssertionError(
            f"the holder ended without saying {ready!r}: "
            f"{''.join(said)}{self.process.stderr.read()}")

    def ended(self) -> int:
        try:
            return self.process.wait(timeout=NEVER_ENDS)
        except subprocess.TimeoutExpired:
            self.process.kill()
            raise AssertionError(
                f"a holder told to end had not ended after {NEVER_ENDS}s")

    def let_go(self) -> int:
        """End the holder by closing its input, as a process returns."""
        self.process.stdin.close()
        return self.ended()

    def killed(self) -> int:
        self.process.kill()
        return self.ended()


@pytest.fixture
def holders():
    """Every holder a test starts, killed at its end whatever happened."""
    started: list[Holder] = []
    yield started
    for holder in started:
        if holder.process.poll() is None:
            holder.process.kill()
            holder.process.wait()
        for stream in (holder.process.stdin, holder.process.stdout,
                       holder.process.stderr):
            if not stream.closed:
                stream.close()


def holding(holders, which: str, tree: Path, story: str = STORY_ID) -> Holder:
    holder = Holder(HOLDER, which, tree, story, ready="held")
    holders.append(holder)
    return holder


def another_working_tree(target: Path) -> Path:
    """A second working tree of the target's repository, on a branch of its
    own: an invocation from it resolves the repository's common directory
    exactly as one from the developer's checkout does."""
    elsewhere = target.parent / "another-working-tree"
    subprocess.run(["git", "-C", str(target), "worktree", "add", "-q", "-b",
                    "elsewhere", str(elsewhere)], check=True)
    return elsewhere


def everything_under(directory: Path) -> dict[str, bytes]:
    if not directory.is_dir():
        return {}
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in sorted(directory.rglob("*")) if path.is_file()}


def snapshot(target: Path) -> dict:
    """What a refusal before any act leaves exactly as it found it."""
    git = lambda *args: subprocess.run(  # noqa: E731
        ["git", "-C", str(target), *args], capture_output=True, text=True,
        check=True).stdout
    return {
        "run directory": everything_under(stops.run_dir_of(target)),
        "branches": git("branch", "--list", "--all"),
        "worktrees": git("worktree", "list", "--porcelain"),
        "tree exists": conftest.run_root_for(target, STORY_ID).exists(),
    }


ENTRIES = {"a fresh run": False, "a resumed run": True}
INVOKED_FROM = ["the developer's checkout", "another working tree"]


def prepared(target: Path, entry: str) -> None:
    """A fresh run has nothing yet; a resumed one is a run recorded as
    running at the writing stage, its tree clean."""
    if ENTRIES[entry]:
        foreign.crashed_run(target, stage=WRITING)


@pytest.mark.parametrize("invoked_from", INVOKED_FROM)
@pytest.mark.parametrize("entry", list(ENTRIES))
def test_a_run_of_a_story_whose_lock_another_process_holds_is_refused(
        target_root, harness, capsys, monkeypatch, holders, entry, invoked_from):
    """Another process holds the story's run lock, taken from the developer's
    checkout. A run of the story, fresh or resumed, invoked from that
    checkout or from another working tree of the repository, is refused
    before any act — no agent invoked, no run directory, branch or worktree
    made or changed — saying a run of it is still going. Every environment
    variable a developer would reach for first to skip a check is set, and
    changes none of that.

    The control is the next case: the same invocation once the holder has
    exited, which invokes an agent and writes."""
    prepared(target_root, entry)
    invoked = (target_root if invoked_from == "the developer's checkout"
               else another_working_tree(target_root))
    holding(holders, "run", target_root)
    for name in foreign.ENV_ATTEMPTS:
        monkeypatch.setenv(name, "1")
    before = snapshot(target_root)

    runner = stops.Runner(target_root)
    capsys.readouterr()
    code = story_coordinator.run_story(STORY_ID, harness, invoked, runner)
    err = capsys.readouterr().err

    assert code == 1
    assert runner.calls == []
    assert snapshot(target_root) == before
    assert STILL_GOING in err
    assert STORY_ID in err


@pytest.mark.parametrize("how", ["returned", "killed"])
@pytest.mark.parametrize("entry", list(ENTRIES))
def test_once_the_holder_has_exited_the_same_invocation_proceeds(
        target_root, harness, capsys, holders, entry, how):
    """The same holder ends — by returning, or killed — and the same
    invocation that was refused while it held the lock proceeds: a fresh run
    runs, and a resumed one goes on at its recorded stage."""
    prepared(target_root, entry)
    holder = holding(holders, "run", target_root)
    refused = stops.run(target_root, harness, stops.Runner(target_root), capsys)
    assert refused.code == 1

    holder.let_go() if how == "returned" else holder.killed()

    proceeded = stops.run(target_root, harness, stops.Runner(target_root),
                          capsys)
    assert proceeded.code == 0, proceeded.err
    assert proceeded.runner.calls[0] == WRITING
    assert stops.state_of(target_root)["status"] == "completed"


def test_a_run_still_going_in_another_process_holds_its_lock_against_a_second(
        target_root, harness, capsys, holders):
    """A run of the story in another process, in its first stage's turn. A
    second run of the story is refused, saying a run of it is still going,
    and invokes nothing. Once the first is killed — its state still saying it
    is running, nothing committed — the second resumes it at the stage it was
    in, its tree holding nothing uncommitted outside the record directories."""
    first = Holder(RUN_IN_ITS_TURN, harness, target_root, STORY_ID,
                   ready="in its turn")
    holders.append(first)
    assert stops.state_of(target_root)["status"] == "running"

    second = stops.run(target_root, harness, stops.Runner(target_root), capsys)
    assert second.code == 1
    assert second.runner.calls == []
    assert STILL_GOING in second.err

    first.killed()
    assert stops.state_of(target_root)["status"] == "running"
    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)
    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == WRITING


def test_a_run_that_raised_has_let_its_lock_go(target_root, harness, capsys,
                                               holders):
    """A run whose stage raised an error of a kind that still raises has let
    its lock go when `run_story` raises: a second run of the story in the
    same process is not refused for it, and resumes.

    The control is a holder in another process, for which the same second
    run is refused: so "not refused" is the lock released, not a run that
    reads no lock."""
    with pytest.raises(LookupError):
        stops.run(target_root, harness,
                  stops.Runner(target_root, raises=LookupError("a defect")),
                  capsys)

    resumed = stops.run(target_root, harness, stops.Runner(target_root), capsys)
    assert resumed.code == 0, resumed.err
    assert resumed.runner.calls[0] == WRITING

    holding(holders, "run", target_root)
    with_a_holder = stops.run(target_root, harness, stops.Runner(target_root),
                              capsys)
    assert with_a_holder.code == 1
    assert STILL_GOING in with_a_holder.err


#: The calls that take a lock on a file, as the standard library names them:
#: `fcntl.flock` on macOS and Linux, and `msvcrt.locking` on Windows, which
#: has no `fcntl`.
LOCKING = ("flock", "locking")

#: The module each of those calls is made through, for the planted controls.
LOCKING_MODULES = {"flock": "fcntl", "locking": "msvcrt"}


def modules_taking_a_lock(paths) -> list[str]:
    """The files among `paths` whose code takes a lock on a file itself."""
    found = []
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        if any(isinstance(node, ast.Call) and (
                (isinstance(node.func, ast.Attribute) and node.func.attr in LOCKING)
                or (isinstance(node.func, ast.Name) and node.func.id in LOCKING))
               for node in ast.walk(tree)):
            found.append(Path(path).name)
    return sorted(found)


def test_both_locks_are_taken_by_one_implementation():
    """Every lock is taken, and looked at, by one implementation: the module
    of exclusive locks is the only one of the harness's orchestration that
    takes a lock on a file itself, which a look has to do too, so no module
    that holds one of the locks, or looks at one, does it on its own.

    The control is the next case, where the same scan finds a lock taken in a
    copy of the planning approval."""
    found = modules_taking_a_lock(sorted(ORCHESTRATION.glob("*.py")))
    assert found == [Path(exclusive_lock.__file__).name]


@pytest.mark.parametrize("call", LOCKING)
def test_the_same_scan_finds_a_second_lock_planted_in_the_planning_approval(
        tmp_path, call):
    """The control for the scan above: a copy of the planning approval taking
    its lock itself again, as it did before story-256 with `fcntl.flock`, or
    as a Windows lock would with `msvcrt.locking`, is found."""
    module = LOCKING_MODULES[call]
    planted = tmp_path / Path(plan_approval.__file__).name
    planted.write_text(
        Path(plan_approval.__file__).read_text(encoding="utf-8")
        + f"\n\ndef planted(handle):\n    import {module}\n"
          f"    {module}.{call}(handle, 1, 1)\n",
        encoding="utf-8")
    assert modules_taking_a_lock([planted]) == [planted.name]


def planning_lock_file(worktree: Path) -> Path:
    """Where the planning lock lives: the worktree's own git directory, as
    git answers for the name the planning lock declares."""
    answered = subprocess.run(
        ["git", "-C", str(worktree), "rev-parse", "--git-path",
         plan_approval.PLANNING_LOCK],
        capture_output=True, text=True, check=True).stdout.strip()
    return (worktree / answered).resolve()


@pytest.mark.parametrize("how", ["returned", "killed"])
def test_the_planning_lock_refuses_while_held_and_is_taken_once_let_go(
        target_root, holders, how):
    """The planning lock, taken through the same shared lock as the run lock,
    behaves as it always did: while another process holds it, taking it
    answers that another process holds it, with no handle and a problem
    naming its file; once that process has ended, by returning or killed, it
    is taken, with a handle and no problem."""
    holder = holding(holders, "planning", target_root)

    refused = plan_approval.take_planning_lock(target_root)
    assert refused.held_elsewhere
    assert refused.handle is None
    assert str(planning_lock_file(target_root)) in refused.problem

    holder.let_go() if how == "returned" else holder.killed()

    taken = plan_approval.take_planning_lock(target_root)
    try:
        assert taken.handle is not None
        assert not taken.held_elsewhere
        assert taken.problem == ""
    finally:
        taken.release()


def test_a_planning_session_is_open_while_its_lock_is_held_and_asking_leaves_no_lock(
        target_root, holders):
    """Whether a planning session is open is a look at its lock: open while
    another process holds it and not before or after. Asking of a tree whose
    lock nothing has taken makes no file for it, beside the holder, which
    does."""
    lock = planning_lock_file(target_root)
    assert not plan_approval.session_open(target_root)
    assert not lock.exists()

    holder = holding(holders, "planning", target_root)
    assert lock.exists()
    assert plan_approval.session_open(target_root)

    holder.killed()
    assert not plan_approval.session_open(target_root)
