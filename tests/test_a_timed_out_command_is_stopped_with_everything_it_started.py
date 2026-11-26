"""A command the harness stops is stopped together with everything it started,
on every system, and the stop never raises.

A configured command, a git command sent to a remote and the runner asked for
its version are each bounded, and one that runs past its bound must not leave
a process it started running. On macOS and Linux the command leads a session
of its own and the stop kills its process group, which is the kill the
coordinator and three other modules each carried a copy of. On Windows the
command is started in a new process group and put in a job object just after
it starts; the stop of a command still running ends its tree by parentage
with `taskkill /T /F`, which reaches a process it started before that
assignment landed, and then terminates the job, ending the process alone only
where neither ended anything. A job whose command ended on its own is released
with its kill-on-close limit lifted, so what the command left running is left
alone, as on POSIX. An agent the run stops is stopped the same way on Windows,
where ending Claude Code alone leaves the commands it started running.

The decisions are tested on every machine by naming the system to
`process_tree` with stand-ins for what it calls. The stop itself is tested for
real on whichever system runs the suite: a command that starts a child of its
own is stopped, and the pipe both of them hold is read to its end, which comes
only once neither is left alive. On Windows the same reading is made of a
command whose child was started before the job assignment, the case the
`taskkill` that comes first exists for, beside the same command stopped
without that `taskkill`, whose child the job alone does not reach.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys

import pytest

import conftest
import process_tree
from operating_system import POSIX, WINDOWS

#: How long the read to the end of a stopped command's output may take before
#: the test fails naming it. It only stops a command that was never stopped
#: from holding up the suite: a stopped command's pipe closes at once.
NEVER_STOPPED_LIMIT = 60

#: A command that starts a child sharing its output and then waits on it. Both
#: would outlive any test by far if nothing stopped them.
COMMAND_STARTING_A_CHILD = """\
import subprocess, sys
child = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep(600)"], stdout=sys.stdout)
print("started", child.pid, flush=True)
child.wait()
"""


def test_a_command_is_started_so_it_can_be_stopped_whole_on_each_system():
    assert process_tree.popen_options(system=POSIX) == {"start_new_session": True}
    assert process_tree.popen_options(system=WINDOWS) == {
        "creationflags": process_tree.CREATE_NEW_PROCESS_GROUP}


@conftest.windows_only("subprocess defines the creation flag only on Windows")
def test_the_creation_flag_is_the_one_windows_defines():
    assert process_tree.CREATE_NEW_PROCESS_GROUP == subprocess.CREATE_NEW_PROCESS_GROUP


class Started:
    """A stand-in for a started process, recording what is done to it."""

    def __init__(self, argv=None, **options):
        self.argv, self.options = argv, options
        self.pid = 4242
        self.done: list[str] = []
        self.ended: int | None = None

    def poll(self):
        return self.ended

    def kill(self):
        self.done.append("kill")

    def terminate(self):
        self.done.append("terminate")

    def wait(self, timeout=None):
        self.done.append(f"wait {timeout}")
        return 0


def test_on_windows_a_started_command_is_put_in_a_job_of_its_own(monkeypatch):
    assigned = []
    monkeypatch.setattr(process_tree, "_assign_job", assigned.append)
    process = process_tree.start(["run"], system=WINDOWS, popen=Started, cwd="here")
    assert process.options == {"cwd": "here", **process_tree.popen_options(system=WINDOWS)}
    assert assigned == [process]


def test_on_posix_a_started_command_leads_its_own_session_and_has_no_job(monkeypatch):
    assigned = []
    monkeypatch.setattr(process_tree, "_assign_job", assigned.append)
    process = process_tree.start(["run"], system=POSIX, popen=Started, cwd="here")
    assert process.options == {"cwd": "here", **process_tree.popen_options(system=POSIX)}
    assert assigned == []


class Kernel:
    """A stand-in for kernel32's job calls, answering as it is told to."""

    def __init__(self, terminated: int = 1, raises: bool = False):
        self.terminated, self.raises = terminated, raises
        self.calls: list[str] = []

    def TerminateJobObject(self, job, code):  # noqa: N802 - the Windows name
        self.calls.append("terminate job")
        if self.raises:
            raise OSError("no such handle")
        return self.terminated

    def CloseHandle(self, handle):  # noqa: N802 - the Windows name
        self.calls.append("close")
        return 1


def stop_on_windows(monkeypatch, *, job, kernel: Kernel | None = None,
                    taskkill=0, kill_raises=False) -> tuple[Started, list]:
    """Stop a stand-in on Windows, answering each step as told; what was done."""
    process = Started()
    if job:
        setattr(process, process_tree._JOB, 99)
    if kernel is not None:
        monkeypatch.setattr(process_tree, "_kernel32", lambda: kernel)
    ran = []

    def run(argv, **options):
        ran.append(list(argv))
        if isinstance(taskkill, Exception):
            raise taskkill
        return subprocess.CompletedProcess(argv, taskkill)

    monkeypatch.setattr(process_tree.subprocess, "run", run)
    if kill_raises:
        def refuse():
            raise OSError("access denied")
        process.kill = refuse
    process_tree.stop(process, system=WINDOWS)
    return process, ran


def test_on_windows_a_running_command_is_ended_by_taskkill_and_then_its_job(monkeypatch):
    # taskkill first, for a process started before the job assignment landed;
    # then the job, for everything in it; and the process alone is not needed.
    kernel = Kernel(terminated=1)
    process, ran = stop_on_windows(monkeypatch, job=True, kernel=kernel)
    assert ran == [process_tree.taskkill_command(process.pid)]
    assert kernel.calls == ["terminate job", "close"]
    assert process.done == []
    assert getattr(process, process_tree._JOB) is None


def test_on_windows_a_command_that_has_ended_is_not_named_to_taskkill(monkeypatch):
    # Its pid may already name another process; the job is still terminated.
    kernel = Kernel(terminated=1)
    process = Started()
    process.ended = 0
    setattr(process, process_tree._JOB, 99)
    monkeypatch.setattr(process_tree, "_kernel32", lambda: kernel)
    ran = []
    monkeypatch.setattr(process_tree.subprocess, "run",
                        lambda argv, **options: ran.append(list(argv)))
    process_tree.stop(process, system=WINDOWS)
    assert ran == []
    assert kernel.calls == ["terminate job", "close"]


class Releasing:
    """A stand-in for kernel32's calls a job's release makes."""

    def __init__(self):
        self.calls: list = []

    def SetInformationJobObject(self, job, kind, limits, size):  # noqa: N802
        self.calls.append(("limits", job, limits._obj.BasicLimitInformation.LimitFlags))
        return 1

    def CloseHandle(self, handle):  # noqa: N802 - the Windows name
        self.calls.append(("close", handle))
        return 1


def test_a_job_whose_command_ended_on_its_own_is_released_once_its_limit_lifted(
        monkeypatch):
    kernel = Releasing()
    monkeypatch.setattr(process_tree, "_kernel32", lambda: kernel)
    holder = [99]
    process_tree.release_job(holder)
    process_tree.release_job(holder)
    assert kernel.calls == [("limits", 99, 0), ("close", 99)]
    assert holder == [None]


def test_a_stopped_command_s_job_is_not_released_a_second_time(monkeypatch):
    kernel = Kernel(terminated=1)
    process = Started()
    holder = [99]
    setattr(process, process_tree._JOB, 99)
    setattr(process, process_tree._JOB_HOLDER, holder)
    monkeypatch.setattr(process_tree, "_kernel32", lambda: kernel)
    monkeypatch.setattr(process_tree.subprocess, "run",
                        lambda argv, **options: subprocess.CompletedProcess(argv, 0))
    process_tree.stop(process, system=WINDOWS)
    process_tree.release_job(holder)
    assert kernel.calls == ["terminate job", "close"]


def test_on_windows_a_job_that_will_not_end_falls_back_to_taskkill(monkeypatch):
    for kernel in (Kernel(terminated=0), Kernel(raises=True)):
        process, ran = stop_on_windows(monkeypatch, job=True, kernel=kernel)
        assert ran == [process_tree.taskkill_command(process.pid)]
        assert process.done == []


def test_on_windows_a_process_with_no_job_is_ended_by_taskkill(monkeypatch):
    process, ran = stop_on_windows(monkeypatch, job=False)
    assert ran == [process_tree.taskkill_command(process.pid)]
    assert process.done == []


@pytest.mark.parametrize("taskkill", [1, OSError("taskkill is not on PATH"),
                                      subprocess.TimeoutExpired("taskkill", 1)])
def test_on_windows_a_taskkill_that_fails_falls_back_to_the_process_alone(
        monkeypatch, taskkill):
    process, ran = stop_on_windows(monkeypatch, job=False, taskkill=taskkill)
    assert ran and process.done == ["kill"]


def test_on_windows_the_stop_never_raises_however_every_step_fails(monkeypatch):
    stop_on_windows(monkeypatch, job=True, kernel=Kernel(raises=True),
                    taskkill=OSError("no taskkill"), kill_raises=True)


@conftest.skipped_on_windows(
    "tests/test_a_timed_out_command_is_stopped_with_everything_it_started.py"
    "::test_on_windows_a_taskkill_that_fails_falls_back_to_the_process_alone")
def test_on_posix_a_process_whose_group_is_gone_is_killed_alone_and_nothing_raises():
    # A pid no process has: the group call fails and the process itself is
    # killed. The group calls exist on POSIX alone, so this half runs there,
    # and the same fall-back to the process alone is checked on Windows by
    # the test the marker names.
    process = Started()
    process.pid = 2 ** 22 + 12345
    process_tree.stop(process, system=POSIX)
    assert process.done == ["kill"]


def test_on_posix_an_agent_is_told_to_stop_given_its_grace_and_waited_for():
    process = Started()
    process_tree.stop_agent(process, 3, system=POSIX)
    assert process.done == ["terminate", "wait 3"]


def test_on_posix_an_agent_that_lingers_past_its_grace_is_killed():
    class Lingers(Started):
        def wait(self, timeout=None):
            self.done.append(f"wait {timeout}")
            if timeout is not None:
                raise subprocess.TimeoutExpired("claude", timeout)
            return 0

    process = Lingers()
    process_tree.stop_agent(process, 3, system=POSIX)
    assert process.done == ["terminate", "wait 3", "kill", "wait None"]


def test_on_windows_an_agent_is_stopped_with_every_process_it_started(monkeypatch):
    stopped = []
    monkeypatch.setattr(process_tree, "stop",
                        lambda process, system=None: stopped.append(system))
    process = Started()
    process_tree.stop_agent(process, 3, system=WINDOWS)
    assert stopped == [WINDOWS]
    assert process.done == ["wait 3"]
    assert "terminate" not in process.done


def test_an_agent_that_has_already_ended_is_left_alone_on_every_system():
    for system in (POSIX, WINDOWS):
        process = Started()
        process.ended = 0
        process_tree.stop_agent(process, 3, system=system)
        assert process.done == []


def test_on_windows_an_agent_is_started_in_a_job_and_on_posix_as_it_always_was(
        monkeypatch):
    assigned = []
    monkeypatch.setattr(process_tree, "_assign_job", assigned.append)
    on_posix = process_tree.start_agent(["claude"], system=POSIX, popen=Started, text=True)
    assert on_posix.options == {"text": True}
    on_windows = process_tree.start_agent(["claude"], system=WINDOWS, popen=Started,
                                          text=True)
    assert on_windows.options == {"text": True,
                                  **process_tree.popen_options(system=WINDOWS)}
    assert assigned == [on_windows]


# --------------------------------------------------------------------------
# The stop, for real, on the system the suite runs on.
# --------------------------------------------------------------------------


def test_a_stopped_command_leaves_nothing_it_started_running():
    process = process_tree.start(
        [sys.executable, "-c", COMMAND_STARTING_A_CHILD],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
    started = process.stdout.readline().split()
    assert started[:1] == ["started"], started
    child = int(started[1])
    process_tree.stop(process)
    try:
        # The pipe ends only once the command and its child have both let go
        # of it, which a stopped tree does at once.
        rest, _ = process.communicate(timeout=NEVER_STOPPED_LIMIT)
    except subprocess.TimeoutExpired:
        os.kill(child, signal.SIGTERM)
        process.kill()
        pytest.fail(f"the command's child still held its output "
                    f"{NEVER_STOPPED_LIMIT} seconds after the stop")
    assert rest == ""
    assert process.returncode is not None


def test_the_read_to_the_end_waits_on_a_child_that_was_left_running():
    # The control for the test above: stopping the command alone, as killing
    # its process does, leaves the child holding the pipe open, so the read
    # that proves the tree was stopped would not end.
    process = subprocess.Popen(
        [sys.executable, "-c", COMMAND_STARTING_A_CHILD],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
    started = process.stdout.readline().split()
    child = int(started[1])
    process.kill()
    process.wait()
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            process.communicate(timeout=1)
    finally:
        os.kill(child, signal.SIGTERM)
        process.communicate()


def test_stopping_a_command_that_has_already_ended_raises_nothing():
    process = process_tree.start([sys.executable, "-c", "pass"],
                                 stdin=subprocess.DEVNULL)
    process.wait()
    process_tree.stop(process)


@conftest.windows_only("taskkill, run against a real process tree")
def test_on_windows_the_fallback_command_ends_the_whole_tree_of_the_process_it_names():
    # Started outside any job, so nothing but the fallback the stop declares
    # can reach the child. What the command is spelled with is the module's
    # declaration; what is held here is what running it does to a real tree.
    process = subprocess.Popen(
        [sys.executable, "-c", COMMAND_STARTING_A_CHILD],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
        **process_tree.popen_options())
    started = process.stdout.readline().split()
    assert started[:1] == ["started"], started
    child = int(started[1])
    command = process_tree.taskkill_command(process.pid)
    assert str(process.pid) in command
    subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                   timeout=NEVER_STOPPED_LIMIT)
    try:
        # As in the stop's own test above: the pipe ends only once the process
        # and its child have both let go of it.
        rest, _ = process.communicate(timeout=NEVER_STOPPED_LIMIT)
    except subprocess.TimeoutExpired:
        os.kill(child, signal.SIGTERM)
        process.kill()
        pytest.fail(f"the child of the process the fallback named still held "
                    f"its output {NEVER_STOPPED_LIMIT} seconds after it ran")
    assert rest == ""
    assert process.returncode is not None


class StartedWithItsChildFirst(subprocess.Popen):
    """`subprocess.Popen`, returning only once the command has started its child.

    Handed to `process_tree.start` as the class that starts the process, so the
    child of `COMMAND_STARTING_A_CHILD` exists before `start` assigns the
    command its job: the order a command that starts a child in its first
    instant leaves the stop to deal with, made certain rather than left to
    Windows' scheduling. What the command said when it had started its child
    is kept as `started`.
    """

    def __init__(self, argv, **options):
        super().__init__(argv, **options)
        self.started = self.stdout.readline().split()


def started_with_its_child_outside_the_job() -> tuple[subprocess.Popen, int]:
    """`COMMAND_STARTING_A_CHILD` started through `process_tree.start`, its
    child already running when the job was assigned; the command and the
    child's pid."""
    process = process_tree.start(
        [sys.executable, "-c", COMMAND_STARTING_A_CHILD],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True,
        popen=StartedWithItsChildFirst)
    assert process.started[:1] == ["started"], process.started
    # The assignment landed, after the child was started.
    assert getattr(process, process_tree._JOB, None)
    return process, int(process.started[1])


@conftest.windows_only("a job object assigned after its command started a child, "
                       "and taskkill run by the stop")
def test_on_windows_a_child_started_before_the_job_assignment_is_stopped_too():
    process, child = started_with_its_child_outside_the_job()
    process_tree.stop(process)
    try:
        # As in the stop's own test above: the pipe ends only once the command
        # and its child have both let go of it.
        rest, _ = process.communicate(timeout=NEVER_STOPPED_LIMIT)
    except subprocess.TimeoutExpired:
        os.kill(child, signal.SIGTERM)
        process.kill()
        pytest.fail(f"a child started before its command's job assignment still "
                    f"held its output {NEVER_STOPPED_LIMIT} seconds after the stop")
    assert rest == ""
    assert process.returncode is not None


@conftest.windows_only("a job object assigned after its command started a child")
def test_on_windows_the_job_alone_does_not_reach_a_child_started_before_it(
        monkeypatch):
    # The control for the test above: the same command, stopped with the
    # taskkill that comes first answering that it ended nothing, so only the
    # job is terminated. The child, outside the job, keeps the pipe open, so
    # the read that proves the tree was stopped would not end — which is what
    # shows the test above builds a child the job does not hold, and that the
    # taskkill is what stops it.
    monkeypatch.setattr(process_tree, "_taskkill", lambda process: False)
    process, child = started_with_its_child_outside_the_job()
    process_tree.stop(process)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            process.communicate(timeout=1)
    finally:
        os.kill(child, signal.SIGTERM)
        process.communicate()


@conftest.windows_only("the job object a started command is put in")
def test_on_windows_a_started_command_is_in_a_job_object():
    process = process_tree.start([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE)
    try:
        assert getattr(process, process_tree._JOB, None)
    finally:
        process_tree.stop(process)
        process.wait()
