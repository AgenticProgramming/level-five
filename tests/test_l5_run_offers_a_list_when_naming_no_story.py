"""Independent validation for story-248: `l5-run` naming no story, at a
terminal, offers a list of the stories it could act on to choose from.

Written from the story's acceptance criteria rather than from the
implementation:

  * **exactly the stories l5-run can act on.** One repository holds a story in
    every state a story can be listed under: waiting for approval, approved and
    not yet run, stopped and paused with no run folder, a run folder in each
    status the coordinator continues, a run whose process has gone — and, left
    out, a story being planned, a finished one, a completed run, a run in a
    status nothing continues, a run recorded as running whose lock says
    nothing either way and a branch carrying no plan. The list offers the
    first group and none of the second, each named the way a person is shown a
    story, with its state. A run whose process is alive is left out too,
    beside the same run once that process has been killed, which is offered.
    What each way a run lock can stand is shown as is the subject of
    `tests/test_a_run_whose_process_has_gone_is_told_from_one_still_going.py`.

  * **choosing.** The keys are typed into a real pty before the list reads
    them, as `tests/conftest.py`'s `a_terminal_for_stdin` types its replies,
    and the terminal's echo of them is read back so that the list's mode
    changes are not held waiting on output nobody reads (see
    `keys_typed_at_a_terminal`). What reached the run-time
    approval and the run is read off the spies the lookup module's `l5_run`
    puts in their place, so "the chosen story started, through the path a
    named story takes" is which story number reached those two calls, and the
    control is the same story named on the command line reaching them alike.

  * **leaving.** Escape, and a list with nothing in it, exit successfully
    having reached neither call; the Enter cases are their controls.

  * **no terminal.** With no terminal on stdin, or none on stdout, the usage
    is printed and the exit is non-zero, nothing reached.

  * **the terminal put back.** The terminal's settings are read before and
    after each exit — Enter, Escape and an interrupt — and must match; and the
    settings the list read its keys under are recorded too and must differ,
    which is what shows the comparison can see a change at all.

  * **an interrupt.** In process, at the moment the list waits for a key; and
    once for real, a SIGINT delivered to an `l5-run` on a pty of its own,
    started through `tests/test_plan_commit.py`'s `start_on_a_pty` and drained
    by its `drain`, so the interrupted status is the script's own exit. On
    Windows Ctrl-C reaches the list as a key the console delivers, and that is
    driven on every system.

On Windows, which has no pty, the terminal is a stand-in console holding the
same keys, read through the terminal module's Windows half; what the list
offers, chooses and leaves is asserted alike. The terminal's mode is a POSIX
setting, and the case reading it runs on macOS and Linux.

  * **found again.** Every story the list offers is reached by naming it the
    way it would be named on the command line: by its recorded key, or by
    --story where it records none.

The state labels are read off `run_status`, the run statuses the coordinator
continues and the status a running run records off `story_coordinator`, the
keys the list reads off `story_picker`, and the interrupted status off
`plan_approval`; the story ids, keys and labels
are this module's own inputs.
"""
from __future__ import annotations

import ast
import contextlib
import functools
import io
import os
import signal
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import conftest

# Modules that exist on macOS and Linux only, bound where they exist so this
# module loads on Windows too; a test using one there fails naming it.
pty = conftest.module_where_it_exists("pty")
termios = conftest.module_where_it_exists("termios")

import plan_approval
import run_status
import story_coordinator
import story_ids
import story_picker
import terminal_input
from operating_system import WINDOWS

from test_a_story_is_found_by_its_brief import (  # noqa: F401 - shared builders
    L5_RUN,
    STORY_OPTION,
    Started,
    a_story_with_a_run,
    being_planned_in_a_planning_worktree,
    l5_run,
    on_a_local_story_branch,
    waiting_in_a_planning_worktree,
)
from test_a_story_is_not_run_twice_at_once import holders, holding  # noqa: F401 - a fixture used by name
from test_plan_commit import drain, start_on_a_pty, wait_for_the_pty_to_say
from test_terminal_keys_and_timed_answers_are_read_on_each_system import Console
from test_the_status_lists_every_story_in_flight_wherever_its_work_lives import (  # noqa: F401
    NOW,
    RECORDED_STATUS,
    a_story_branch,
    base_of,
    branch_of,
    config_of,
    git,
    message_for,
    repository,
)

STORY_PICKER = Path(story_picker.__file__)

#: The keys, as the list reads them.
DOWN = story_picker.DOWN
UP = story_picker.UP
ENTER = story_picker.ENTER[0]
ESCAPE = story_picker.ESCAPE


# --------------------------------------------------------------------------
# A repository holding a story in every state
# --------------------------------------------------------------------------


@dataclass
class Kinds:
    """What `every_kind` built: each story l5-run can act on and each it
    cannot, by the state it is listed under, and the key and label each
    recorded."""

    offered: dict[str, str] = field(default_factory=dict)
    left_out: dict[str, str] = field(default_factory=dict)
    briefs: dict[str, tuple[str | None, str]] = field(default_factory=dict)

    def name(self, story_id: str) -> str:
        """The story as a person is shown it, worked out here: its label, else
        its key, then its number in parentheses, or its number alone."""
        key, label = self.briefs.get(story_id, (None, ""))
        shown = label or key
        return f"{shown} ({story_id})" if shown else story_id


def a_commit_on(root: Path, story_id: str, message: str) -> None:
    """One more commit on the story's branch, carrying `message`; the primary
    checkout is left standing on the base."""
    git(root, "checkout", "-q", branch_of(root, story_id))
    work = root / f"{story_id}-more-work.txt"
    work.write_text(f"more work on {story_id}\n", encoding="utf-8")
    git(root, "add", "--", work.name)
    git(root, "commit", "-q", "-m", message)
    git(root, "checkout", "-q", base_of(root))


def a_branch_carrying_no_plan(root: Path, story_id: str) -> None:
    branch = branch_of(root, story_id)
    git(root, "checkout", "-q", "-b", branch, base_of(root))
    work = root / f"{story_id}-work.txt"
    work.write_text(f"work on {story_id} and no plan\n", encoding="utf-8")
    git(root, "add", "--", work.name)
    git(root, "commit", "-q", "-m", f"some work on {story_id}")
    git(root, "checkout", "-q", base_of(root))


def pause_message(root: Path, story_id: str) -> str:
    """A pause commit's message, composed by the coordinator."""
    state = story_coordinator.RunState(story_id=story_id,
                                       branch=branch_of(root, story_id),
                                       current_stage="a stage this fixture named")
    return story_coordinator.pause_commit_message(state, "capacity ran out")


def every_kind(root: Path, tmp_path: Path) -> Kinds:
    kinds = Kinds()

    def offered(story_id: str, state: str, key: str | None, label: str = ""):
        kinds.offered[story_id] = state
        kinds.briefs[story_id] = (key, label)

    def left_out(story_id: str, state: str, key: str | None = None):
        kinds.left_out[story_id] = state
        kinds.briefs[story_id] = (key, "")

    waiting = "story-002"
    waiting_in_a_planning_worktree(root, tmp_path, waiting, "key-of-a-waiting-plan",
                                   "#waiting")
    offered(waiting, run_status.WAITING_FOR_APPROVAL, "key-of-a-waiting-plan",
            "#waiting")

    approved = "story-003"
    on_a_local_story_branch(root, tmp_path, approved, "key-of-an-approved-plan")
    offered(approved, run_status.APPROVED_NOT_RUN, "key-of-an-approved-plan")

    stopped = "story-004"
    on_a_local_story_branch(root, tmp_path, stopped, "key-of-a-stopped-run",
                            "#stopped")
    a_commit_on(root, stopped, message_for(root, stopped, finished=False))
    offered(stopped, run_status.STOPPED_NO_RUN_FOLDER, "key-of-a-stopped-run",
            "#stopped")

    paused = "story-005"
    on_a_local_story_branch(root, tmp_path, paused, "key-of-a-paused-branch")
    a_commit_on(root, paused, pause_message(root, paused))
    offered(paused, run_status.PAUSED_NO_RUN_FOLDER, "key-of-a-paused-branch")

    # A run folder in each status the coordinator continues, the first of them
    # recording no key, so one offered story is reached by --story alone.
    for index, status in enumerate(story_coordinator.CONTINUED_RUN_STATUSES):
        story_id = story_ids.format_story_id(6 + index)
        key = None if index == 0 else f"key-of-a-run-{index}"
        a_story_with_a_run(root, story_id, key, status=status)
        offered(story_id, status, key)

    planning = "story-020"
    being_planned_in_a_planning_worktree(root, tmp_path, planning,
                                         "key-of-a-plan-being-written")
    left_out(planning, run_status.BEING_PLANNED, "key-of-a-plan-being-written")

    finished = "story-021"
    a_story_branch(root, finished, finished=True)
    left_out(finished, run_status.FINISHED_NOT_MERGED)

    completed = "story-022"
    a_story_with_a_run(root, completed, "key-of-a-completed-run",
                       status=story_coordinator.COMPLETED_EXECUTION_STATUS)
    left_out(completed, story_coordinator.COMPLETED_EXECUTION_STATUS,
             "key-of-a-completed-run")

    recorded = "story-023"
    a_story_with_a_run(root, recorded, "key-of-a-run-nothing-continues",
                       status=RECORDED_STATUS)
    left_out(recorded, RECORDED_STATUS, "key-of-a-run-nothing-continues")

    planless = "story-024"
    a_branch_carrying_no_plan(root, planless)
    left_out(planless, run_status.NO_PLAN_ON_BRANCH)

    # Two runs recorded as running, neither one's lock held: one left the file
    # a run's lock leaves, so its process has gone, and the other has no such
    # file, so nothing says whether it has.
    running = story_coordinator.RUNNING_STATUS
    gone = "story-025"
    a_story_with_a_run(root, gone, "key-of-a-run-whose-process-has-gone",
                       "#gone", status=running)
    lock = story_coordinator.take_run_lock(root, gone)
    assert lock.handle is not None, lock.problem
    lock.release()
    offered(gone, run_status.PROCESS_GONE, "key-of-a-run-whose-process-has-gone",
            "#gone")

    unsaid = "story-026"
    a_story_with_a_run(root, unsaid, "key-of-a-run-with-no-lock", status=running)
    left_out(unsaid, running, "key-of-a-run-with-no-lock")
    return kinds


def test_the_fixture_lists_every_story_under_the_state_it_was_built_for(
        repository, tmp_path):
    """What the fixture's own bookkeeping rests on, checked against the
    listing rather than assumed: every story it built is listed, under the
    state it was built to be in."""
    kinds = every_kind(repository, tmp_path)

    listed = {row.story_id: row.state for row in run_status.in_flight(
        repository, config_of(repository), NOW).rows}

    assert listed == {**kinds.offered, **kinds.left_out}
    assert set(kinds.offered).isdisjoint(kinds.left_out)
    assert kinds.left_out and kinds.offered


# --------------------------------------------------------------------------
# Driving the list at a terminal
# --------------------------------------------------------------------------


class ADrawnTerminal(io.StringIO):
    """Where the list is drawn: a stream that is a terminal, keeping what was
    written to it so it can be read afterwards. The keys are read from a real
    pty; the drawing goes here so that nothing has to drain a pty while the
    list is still drawing into it."""

    def isatty(self) -> bool:
        return True


@contextlib.contextmanager
def keys_typed_at_a_terminal(keys: str):
    """A pty standing for the developer's terminal, `keys` already typed in it.

    Typed before the list starts, as `conftest.a_terminal_for_stdin` types its
    replies and for its reason: keys already in the terminal are there
    whenever the list looks. Unlike there, the terminal's echo of them is read
    back off the master at once. The list changes the terminal's mode with
    TCSADRAIN, which waits until the terminal's output has been read, and a
    pty whose echo nobody reads never drains — so leaving the echo there would
    hold the list at its first mode change, for a reason no developer's
    terminal has. The slave is yielded; the master is closed last.
    """
    master, slave = pty.openpty()
    try:
        if keys:
            os.write(master, keys.encode())
            os.set_blocking(master, False)
            try:
                while os.read(master, 4096):
                    pass
            except (BlockingIOError, OSError):
                pass
            os.set_blocking(master, True)
        yield slave
    finally:
        os.close(slave)
        os.close(master)


def mode_of(fd: int) -> list:
    """The terminal's settings, as a comparison of modes reads them.

    The PENDIN bit is dropped from the local flags: a terminal driver sets it
    of its own accord on returning to canonical input (macOS does), as
    bookkeeping that the next read reprocesses pending input, rather than as a
    mode anything chose. Every other field and flag is compared as it is.
    """
    attributes = termios.tcgetattr(fd)
    attributes[3] &= ~getattr(termios, "PENDIN", 0)
    return attributes


@dataclass
class AtATerminal:
    """One `l5-run` invocation at a terminal, and what it left."""

    status: int
    started: Started
    drawn: str
    #: The terminal's settings before and after, where the terminal is a pty;
    #: None at a Windows console, which has no settings the list changes.
    before: list | None
    after: list | None
    #: The local flags the terminal had each time the list read a key, at a
    #: pty; at a Windows console, the descriptor each read was handed.
    while_listing: list[int]


def as_a_windows_console_types(keys: str) -> str:
    """`keys` as a Windows console delivers them: each arrow as a prefix and
    its scan code, read off the terminal module's own declaration, and every
    other key as itself."""
    prefix = terminal_input.WINDOWS_PREFIXES[-1]
    for code, key in terminal_input.WINDOWS_SCAN_CODES.items():
        keys = keys.replace(key, prefix + code)
    return keys


@contextlib.contextmanager
def keys_typed_at_a_windows_console(patch, keys: str):
    """A Windows console standing for the developer's terminal, `keys` already
    typed in it.

    Windows has no pseudo-terminal, and its list reads keys from the console
    through `msvcrt` rather than from stdin, so the console is a stand-in
    delivering `keys` as a console would, and the list's reads take the
    Windows half of the terminal module, which is what they take on Windows
    and what they are told to take on any other system. Stdin is a stream
    that is a terminal and is never read. Yields that stream.
    """
    patch.setitem(sys.modules, "msvcrt", Console(as_a_windows_console_types(keys)))
    for name in ("keys", "read_key"):
        patch.setattr(terminal_input, name,
                      functools.partial(getattr(terminal_input, name),
                                        system=WINDOWS))
    yield ADrawnTerminal()


def at_a_terminal(monkeypatch, root: Path, keys: str, *argv: str,
                  interrupted: bool = False,
                  drawn_on_a_terminal: bool = True,
                  windows_console: bool = conftest.ON_WINDOWS) -> AtATerminal:
    """`l5-run` with `argv`, its stdin a terminal holding `keys` already typed.

    The terminal is a pty, or, with `windows_console` — the default on
    Windows, which has no pty — a Windows console holding the same keys.
    `interrupted` delivers the interrupt the moment the list waits for its
    first key — which is where a Ctrl-C a developer types lands — as the
    `KeyboardInterrupt` Python raises for it.
    """
    drawn = ADrawnTerminal() if drawn_on_a_terminal else io.StringIO()
    seen: list[int] = []
    original = story_picker.read_key

    def read_key(fd: int) -> str:
        seen.append(fd if windows_console else termios.tcgetattr(fd)[3])
        if interrupted:
            raise KeyboardInterrupt
        return original(fd)

    with monkeypatch.context() as patch:
        if windows_console:
            with keys_typed_at_a_windows_console(patch, keys) as stdin:
                patch.setattr(story_picker, "read_key", read_key)
                patch.setattr(sys, "stdin", stdin)
                patch.setattr(sys, "stdout", drawn)
                status, started = l5_run(patch, root, *argv)
            return AtATerminal(status, started, drawn.getvalue(), None, None, seen)
        with keys_typed_at_a_terminal(keys) as slave, \
                os.fdopen(os.dup(slave), "r") as stdin:
            patch.setattr(story_picker, "read_key", read_key)
            patch.setattr(sys, "stdin", stdin)
            patch.setattr(sys, "stdout", drawn)
            before = mode_of(slave)
            status, started = l5_run(patch, root, *argv)
            after = mode_of(slave)
    return AtATerminal(status, started, drawn.getvalue(), before, after, seen)


def test_the_list_offers_exactly_the_stories_l5_run_can_act_on_each_with_its_state(
        repository, tmp_path, monkeypatch):
    kinds = every_kind(repository, tmp_path)

    shown = at_a_terminal(monkeypatch, repository, ESCAPE)

    assert shown.status == 0
    lines = shown.drawn.splitlines()
    for story_id, state in kinds.offered.items():
        assert any(kinds.name(story_id) in line and state in line
                   for line in lines), (story_id, shown.drawn)
    for story_id in kinds.left_out:
        assert story_id not in shown.drawn, (story_id, shown.drawn)
    offered = story_picker.offered(repository, config_of(repository), NOW)
    assert [row.story_id for row in offered] == sorted(kinds.offered)


def test_every_status_the_coordinator_continues_is_offered_and_spelled_nowhere_else(
        repository, tmp_path):
    for index, status in enumerate(story_coordinator.CONTINUED_RUN_STATUSES):
        a_story_with_a_run(repository, story_ids.format_story_id(30 + index),
                           None, status=status)

    offered = story_picker.offered(repository, config_of(repository), NOW)

    assert sorted(row.state for row in offered) == sorted(
        story_coordinator.CONTINUED_RUN_STATUSES)
    assert statuses_spelled_in(STORY_PICKER.read_text(encoding="utf-8")) == []


def test_a_run_still_recorded_as_running_is_not_offered(repository, holders):
    """A run whose process is alive is not offered, beside a stopped run the
    list does offer: a second `l5-run` of it would be refused as still going.

    What controls the absence: the listing names the running story, under the
    status it records, so the list had it to leave out; and once the process
    holding its lock is killed, nothing else having changed, the same list
    offers it."""
    running = story_coordinator.RUNNING_STATUS
    still_running = story_ids.format_story_id(40)
    stopped = story_ids.format_story_id(41)
    a_story_with_a_run(repository, still_running, "key-of-a-run-still-going",
                       status=running)
    a_story_with_a_run(repository, stopped, "key-of-a-stopped-run",
                       status=story_coordinator.CONTINUED_RUN_STATUSES[0])
    config = config_of(repository)
    run = holding(holders, "run", repository, still_running)

    offered = story_picker.offered(repository, config, NOW)

    assert [row.story_id for row in offered] == [stopped]
    listed = {row.story_id: row.state for row in run_status.in_flight(
        repository, config, NOW).rows}
    assert listed[still_running] == running

    run.killed()
    afterwards = story_picker.offered(repository, config, NOW)
    assert [row.story_id for row in afterwards] == [still_running, stopped]


def test_choosing_a_run_whose_process_has_gone_resumes_it_as_naming_it_does(
        repository, monkeypatch, holders):
    """The list of a repository whose one story is a run that was killed:
    Enter reaches the approval and the run as naming the story does, at no
    stage of its own, so the run goes on from the stage it recorded."""
    key, label = "key-of-a-run-that-was-killed", "#killed"
    gone = story_ids.format_story_id(40)
    a_story_with_a_run(repository, gone, key, label,
                       status=story_coordinator.RUNNING_STATUS)
    holding(holders, "run", repository, gone).killed()

    chosen = at_a_terminal(monkeypatch, repository, ENTER)

    assert chosen.status == 0, chosen.drawn
    assert f"{label} ({gone})" in chosen.drawn
    assert run_status.PROCESS_GONE in chosen.drawn
    assert chosen.started.runs == [
        {"story_id": gone, "start_stage": None, "base": None}]
    named_status, named = l5_run(monkeypatch, repository, key)
    assert named_status == 0
    assert named.approvals == chosen.started.approvals
    assert named.runs == chosen.started.runs


def statuses_spelled_in(source: str) -> list[str]:
    """Every string constant in `source` that is one of the run statuses the
    coordinator continues: a second spelling of the declaration."""
    return [node.value for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Constant)
            and node.value in story_coordinator.CONTINUED_RUN_STATUSES]


def test_the_spelling_scan_reports_a_status_written_out_a_second_time():
    """The control for the absence above: a rendering of the list's source
    with one status written out as a literal is reported."""
    status = story_coordinator.CONTINUED_RUN_STATUSES[0]
    planted = STORY_PICKER.read_text(encoding="utf-8") + (
        f"\n\nSTATUSES_AGAIN = ({status!r},)\n")
    assert statuses_spelled_in(planted) == [status]


def test_choosing_a_story_starts_it_through_the_path_a_named_story_takes(
        repository, tmp_path, monkeypatch):
    kinds = every_kind(repository, tmp_path)
    second = sorted(kinds.offered)[1]

    chosen = at_a_terminal(monkeypatch, repository, DOWN + ENTER)

    assert chosen.status == 0, chosen.drawn
    assert chosen.started.approvals == [second]
    assert chosen.started.stories == [second]

    named_status, named = l5_run(monkeypatch, repository, STORY_OPTION, second)
    assert named_status == 0
    assert named.approvals == chosen.started.approvals
    assert named.runs == chosen.started.runs


def test_up_and_down_stop_at_the_ends_of_the_list(repository, tmp_path, monkeypatch):
    kinds = every_kind(repository, tmp_path)
    ordered = sorted(kinds.offered)

    past_the_end = at_a_terminal(monkeypatch, repository,
                                 DOWN * (len(ordered) + 3) + ENTER)
    past_the_top = at_a_terminal(monkeypatch, repository,
                                 DOWN + UP * 3 + ENTER)

    assert past_the_end.started.stories == [ordered[-1]]
    assert past_the_top.started.stories == [ordered[0]]


def test_stage_and_base_apply_to_the_story_chosen_from_the_list(
        repository, tmp_path, monkeypatch):
    kinds = every_kind(repository, tmp_path)

    chosen = at_a_terminal(monkeypatch, repository, ENTER,
                           "--stage", "a-stage-named-here",
                           "--base", "a-base-named-here")

    assert chosen.started.runs == [{"story_id": sorted(kinds.offered)[0],
                                    "start_stage": "a-stage-named-here",
                                    "base": "a-base-named-here"}]


def test_escape_exits_successfully_having_started_nothing(
        repository, tmp_path, monkeypatch):
    """Its control is the choosing case above: the same list, Enter in place
    of Escape, reaches both calls."""
    every_kind(repository, tmp_path)

    left = at_a_terminal(monkeypatch, repository, ESCAPE)

    assert left.status == 0
    assert left.started.approvals == [] and left.started.runs == []


def test_an_empty_list_says_so_and_exits_successfully_having_started_nothing(
        repository, tmp_path, monkeypatch):
    a_story_branch(repository, "story-021", finished=True)
    a_story_with_a_run(repository, "story-023", "key-of-a-run-nothing-continues",
                       status=RECORDED_STATUS)

    empty = at_a_terminal(monkeypatch, repository, ENTER)

    assert empty.status == 0
    assert story_picker.NOTHING_TO_RUN in empty.drawn
    assert empty.started.approvals == [] and empty.started.runs == []


def every_ref_and_tree(root: Path) -> tuple[str, str]:
    return (git(root, "for-each-ref", "--format=%(refname) %(objectname)"),
            git(root, "worktree", "list", "--porcelain"))


def test_without_a_terminal_it_prints_its_usage_and_exits_non_zero(
        repository, tmp_path):
    on_a_local_story_branch(repository, tmp_path, "story-003",
                            "key-of-an-approved-plan")
    before = every_ref_and_tree(repository)
    usage = conftest.load_script("l5-run", name="l5_run_usage").__doc__.strip()

    result = subprocess.run([sys.executable, str(L5_RUN)], cwd=repository,
                            stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, encoding="utf-8")

    assert result.returncode != 0
    assert result.stderr.strip() == usage
    assert every_ref_and_tree(repository) == before


def test_with_a_terminal_on_stdin_alone_it_prints_its_usage_and_exits_non_zero(
        repository, tmp_path, monkeypatch, capsys):
    """Its control is every case above that draws the list: the same stdin,
    with a terminal on stdout too."""
    every_kind(repository, tmp_path)
    capsys.readouterr()

    shown = at_a_terminal(monkeypatch, repository, ENTER,
                          drawn_on_a_terminal=False)

    assert shown.status != 0
    assert shown.started.approvals == [] and shown.started.runs == []
    assert shown.while_listing == []


# --------------------------------------------------------------------------
# The terminal put back, and an interrupt
# --------------------------------------------------------------------------


def listing_flags() -> int:
    """Canonical input and echo, which the list turns off while it reads keys.

    Read when a test asks rather than where the module loads, because the
    flags are `termios`'s, which exists on macOS and Linux only.
    """
    return termios.ICANON | termios.ECHO


EXITS = {
    "Enter": {"keys": ENTER},
    "Escape": {"keys": ESCAPE},
    "an interrupt": {"keys": "", "interrupted": True},
}


@conftest.posix_only(
    "terminal_input", "the terminal's termios settings, saved and put back around "
    "the list's cbreak reads; the Windows half records the console's output "
    "mode and sets it back, which "
    "tests/test_terminal_keys_and_timed_answers_are_read_on_each_system.py checks")
def test_the_terminal_is_left_in_the_mode_it_was_found_in_on_every_exit(
        repository, tmp_path, monkeypatch):
    every_kind(repository, tmp_path)
    for name, how in EXITS.items():
        left = at_a_terminal(monkeypatch, repository, how["keys"],
                             interrupted=how.get("interrupted", False))

        assert left.after == left.before, name
        # The control: the list read its keys with canonical input and echo
        # off, so the comparison above is between two settings the list moved
        # away from and back to, rather than two it never touched.
        assert left.before[3] & listing_flags() == listing_flags(), name
        assert left.while_listing, name
        assert all(flags & listing_flags() == 0 for flags in left.while_listing), name


def test_an_interrupt_at_the_list_exits_with_the_interrupted_status_having_started_nothing(
        repository, tmp_path, monkeypatch):
    every_kind(repository, tmp_path)

    interrupted = at_a_terminal(monkeypatch, repository, "", interrupted=True)

    assert interrupted.status == plan_approval.INTERRUPTED_EXIT_CODE
    assert interrupted.started.approvals == [] and interrupted.started.runs == []


def test_ctrl_c_typed_at_the_list_on_windows_exits_with_the_interrupted_status(
        repository, tmp_path, monkeypatch):
    """On Windows a developer's Ctrl-C reaches the list as a key the console
    delivers rather than as a signal, and it ends `l5-run` as the signal does
    on macOS and Linux: with the interrupted status, having started nothing.
    Driven at a Windows console holding the key, on every system; the
    descriptor the list read from is recorded, so the list did read."""
    every_kind(repository, tmp_path)

    interrupted = at_a_terminal(monkeypatch, repository, terminal_input.INTERRUPT,
                                windows_console=True)

    assert interrupted.while_listing
    assert interrupted.status == plan_approval.INTERRUPTED_EXIT_CODE
    assert interrupted.started.approvals == [] and interrupted.started.runs == []


@conftest.skipped_on_windows(
    "tests/test_l5_run_offers_a_list_when_naming_no_story.py"
    "::test_ctrl_c_typed_at_the_list_on_windows_exits_with_the_interrupted_status")
def test_a_real_interrupt_reaches_the_list_and_exits_with_the_interrupted_status(
        repository, tmp_path):
    """The script itself on a pty of its own, interrupted once the list has
    been drawn, as a developer's Ctrl-C reaches it. The list being drawn is the
    script saying it is waiting for a key. A signal to a pty's process group is
    how Ctrl-C reaches it on macOS and Linux; on Windows it arrives as a key,
    and the test the skip names checks that."""
    key, label = "key-of-an-approved-plan", "#approved"
    on_a_local_story_branch(repository, tmp_path, "story-003", key, label)
    before = every_ref_and_tree(repository)

    process, master = start_on_a_pty([sys.executable, str(L5_RUN)],
                                     cwd=repository, env=dict(os.environ))
    wait_for_the_pty_to_say(master, f"{label} (story-003)")
    os.killpg(process.pid, signal.SIGINT)
    status, output = drain(process, master)

    assert status == plan_approval.INTERRUPTED_EXIT_CODE, output
    assert every_ref_and_tree(repository) == before
    assert not conftest.run_dir_for(repository, "story-003").exists()


# --------------------------------------------------------------------------
# Every story offered is found again by naming it
# --------------------------------------------------------------------------


def test_every_story_the_list_offers_is_found_by_its_key_or_by_story(
        repository, tmp_path, monkeypatch):
    kinds = every_kind(repository, tmp_path)
    assert any(key is None for key, _ in
               (kinds.briefs[story_id] for story_id in kinds.offered))

    for story_id in kinds.offered:
        key, _ = kinds.briefs[story_id]
        argv = [key] if key is not None else [STORY_OPTION, story_id]

        status, started = l5_run(monkeypatch, repository, *argv)

        assert status == 0, (story_id, argv)
        assert started.stories == [story_id], (story_id, argv)
