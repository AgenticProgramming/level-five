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

Terminating a job only begins the end of what it holds, and a process still
ending holds the files it was given, which Windows will not let be removed.
So the Windows stop takes the processes its job holds immediately before
terminating it, keeps a handle it can wait on to each one confirmed to be in
the job, and waits on each until it has ended or `STOP_WAIT_SECONDS` has
passed -- by that process, never by the job's count of active processes,
which a diagnostic on a Windows runner saw read zero while a process still
held the command's output.

The decisions are tested on every machine by naming the system to
`process_tree` with stand-ins for what it calls, the stop's wait among them:
a stand-in kernel whose count of the job's processes reads zero while each is
still ending, which the stop waits on one by one; a job holding more processes
than a first list has room for; a reused id naming a process outside the job;
processes that never end, waited on until the bound and no longer; a job
whose members cannot be read, terminated and not waited on; and each of the
wait's calls refusing, which never makes the stop raise. The `taskkill` the
stop starts is a stand-in too, started where the stop starts it: one answers,
and one never ends and survives its kill, so every wait the stop makes on it
is seen carrying `TASKKILL_SECONDS`, after the kill as before it. The one
bounded wait that the bounded run, the Windows agent stop and that `taskkill`
each wait through is tested on a stand-in process of its own. The stop itself is
tested for real on whichever system runs the suite: a command that starts a
child of its own is stopped, and the pipe both of them hold is read to its
end, which comes only once neither is left alive. On Windows the same reading
is made of a command whose child was started before the job assignment, the
case the `taskkill` that comes first exists for, beside the same command
stopped without that `taskkill`, whose child the job alone does not reach; and
a command whose program only its job reaches is stopped, and every process
its job held is found to have ended at the moment the stop returns.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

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


#: Told to a stand-in `taskkill`: every wait on it reaches the time it was
#: given, and its kill does not end it, so it never answers anything.
NEVER_ANSWERS = "never answers"


class Taskkill:
    """A stand-in for the `taskkill` the Windows stop starts, answering as told.

    `answer` is the exit status it ends with when first waited on, or
    `NEVER_ANSWERS`. Everything done to it is recorded in `done`, each wait
    with the time it was given. It enters and leaves a `with` block as
    `subprocess.Popen` does, waiting on itself with no time as it leaves, so a
    stop that waited on it through `subprocess.run` would be seen making that
    wait rather than slip past this stand-in.
    """

    def __init__(self, argv, answer, **options):
        self.argv, self.answer, self.options = list(argv), answer, options
        self.pid = 4343
        self.returncode = None
        self.done: list[str] = []

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.done.append(f"wait {timeout}")
        if self.answer == NEVER_ANSWERS:
            raise subprocess.TimeoutExpired(self.argv, timeout)
        self.returncode = self.answer
        return self.returncode

    def communicate(self, input=None, timeout=None):
        self.wait(timeout)
        return None, None

    def kill(self):
        self.done.append("kill")

    def terminate(self):
        self.done.append("terminate")

    def __enter__(self):
        return self

    def __exit__(self, *raised):
        self.wait()
        return False


def stop_on_windows(monkeypatch, *, job, kernel: Kernel | None = None,
                    taskkill=0, kill_raises=False,
                    killers: list | None = None) -> tuple[Started, list]:
    """Stop a stand-in on Windows, answering each step as told; what was done.

    Each process the stop starts is a `Taskkill` answering `taskkill`, or,
    where `taskkill` is an exception, a start that raises it. Answered with the
    process stopped and the words each start was asked with, whether or not
    it started; each `Taskkill` started is appended to `killers` where given.
    """
    process = Started()
    if job:
        setattr(process, process_tree._JOB, 99)
    if kernel is not None:
        monkeypatch.setattr(process_tree, "_kernel32", lambda: kernel)
    ran = []

    def popen(argv, **options):
        ran.append(list(argv))
        if isinstance(taskkill, BaseException):
            raise taskkill
        killer = Taskkill(argv, taskkill, **options)
        if killers is not None:
            killers.append(killer)
        return killer

    monkeypatch.setattr(process_tree.subprocess, "Popen", popen)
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
    def stopped(ended):
        kernel = Kernel(terminated=1)
        process = Started()
        process.ended = ended
        setattr(process, process_tree._JOB, 99)
        monkeypatch.setattr(process_tree, "_kernel32", lambda: kernel)
        ran = []

        def popen(argv, **options):
            ran.append(list(argv))
            return Taskkill(argv, 0, **options)

        monkeypatch.setattr(process_tree.subprocess, "Popen", popen)
        process_tree.stop(process, system=WINDOWS)
        return process, ran, kernel

    process, ran, kernel = stopped(0)
    assert ran == []
    assert kernel.calls == ["terminate job", "close"]
    # The control for that absence: the same stop of the same command, still
    # running, is seen naming it to taskkill, so the empty record above is
    # read where a taskkill the stop started would be.
    process, ran, kernel = stopped(None)
    assert ran == [process_tree.taskkill_command(process.pid)]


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
    monkeypatch.setattr(process_tree.subprocess, "Popen",
                        lambda argv, **options: Taskkill(argv, 0, **options))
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


# --------------------------------------------------------------------------
# The stop's wait on its taskkill, named to Windows: every wait carries
# TASKKILL_SECONDS, after a kill as before one, so a taskkill that never
# answers cannot hold the stop for longer than twice that.
# --------------------------------------------------------------------------

#: The bound the stop's taskkill is given in the tests below, in place of the
#: declared one, so a wait carrying it can only have been handed the constant.
TASKKILL_BOUND = 13


def test_on_windows_a_taskkill_that_answers_is_waited_on_once_under_its_bound(
        monkeypatch):
    monkeypatch.setattr(process_tree, "TASKKILL_SECONDS", TASKKILL_BOUND)
    killers: list[Taskkill] = []
    process, ran = stop_on_windows(monkeypatch, job=False, killers=killers)

    assert ran == [process_tree.taskkill_command(process.pid)]
    [taskkill] = killers
    assert taskkill.done == [f"wait {TASKKILL_BOUND}"]
    assert process.done == []


def test_on_windows_a_taskkill_that_never_answers_is_killed_and_waited_on_under_its_bound(
        monkeypatch):
    # A taskkill that never ends and survives its kill: it is waited on under
    # the bound, killed as a plain process -- not stopped through the stop,
    # which would start a second taskkill for it -- and waited on once more
    # under the same bound, and it answers that it ended nothing, so the stop
    # goes on to end the process alone as it does when taskkill fails.
    monkeypatch.setattr(process_tree, "TASKKILL_SECONDS", TASKKILL_BOUND)
    killers: list[Taskkill] = []
    process, ran = stop_on_windows(monkeypatch, job=False, taskkill=NEVER_ANSWERS,
                                   killers=killers)

    assert ran == [process_tree.taskkill_command(process.pid)]
    [taskkill] = killers
    assert taskkill.done == [f"wait {TASKKILL_BOUND}", "kill",
                             f"wait {TASKKILL_BOUND}"]
    assert process.done == ["kill"]


# --------------------------------------------------------------------------
# The one bounded wait, process_tree.wait_or_end: a wait under a bound, an end
# where the bound passes, and a wait once more under the same bound.
# --------------------------------------------------------------------------

#: The bound the shared wait is handed below. Nothing real waits on it.
WAIT_BOUND = 5


class Waited:
    """A stand-in process whose waits meet `answers` in turn: a status each
    returns, or an error each raises. Every wait is recorded in `done` with
    the time it was given, as is the end `end` makes of it."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.done: list[str] = []

    def wait(self, timeout=None):
        self.done.append(f"wait {timeout}")
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    def end(self):
        self.done.append("end")


def past_the_bound() -> subprocess.TimeoutExpired:
    return subprocess.TimeoutExpired("process", WAIT_BOUND)


def test_a_process_that_ends_inside_the_bound_is_waited_on_once_and_not_ended():
    process = Waited(0)
    assert process_tree.wait_or_end(process, WAIT_BOUND, process.end) is True
    assert process.done == [f"wait {WAIT_BOUND}"]


def test_a_process_past_the_bound_is_ended_and_waited_on_again_under_it():
    process = Waited(past_the_bound(), 0)
    assert process_tree.wait_or_end(process, WAIT_BOUND, process.end) is False
    assert process.done == [f"wait {WAIT_BOUND}", "end", f"wait {WAIT_BOUND}"]


@pytest.mark.parametrize("after_the_end", [past_the_bound(),
                                           OSError("the handle is invalid")])
def test_a_process_its_end_does_not_end_is_given_up_on_at_the_bound_quietly(
        after_the_end):
    process = Waited(past_the_bound(), after_the_end)
    assert process_tree.wait_or_end(process, WAIT_BOUND, process.end) is False
    assert process.done == [f"wait {WAIT_BOUND}", "end", f"wait {WAIT_BOUND}"]


def test_an_end_the_system_refuses_is_not_waited_after():
    process = Waited(past_the_bound())

    def refused():
        process.done.append("end")
        raise OSError("access denied")

    assert process_tree.wait_or_end(process, WAIT_BOUND, refused) is False
    assert process.done == [f"wait {WAIT_BOUND}", "end"]


def test_a_first_wait_the_system_refuses_is_raised_and_nothing_is_ended():
    refusal = OSError("the handle is invalid")
    process = Waited(refusal)
    with pytest.raises(OSError) as raised:
        process_tree.wait_or_end(process, WAIT_BOUND, process.end)
    assert raised.value is refusal
    assert process.done == [f"wait {WAIT_BOUND}"]


def test_the_bounded_run_the_agent_stop_and_the_stop_s_taskkill_wait_through_it(
        monkeypatch):
    # Each of the three waits through the one bounded wait, on the process it
    # waits for and under its own bound: the bounded run on its command, the
    # Windows agent stop on the agent, and the Windows stop on its taskkill.
    seen = []
    shared = process_tree.wait_or_end

    def recording(process, bound, end):
        seen.append((process, bound))
        return shared(process, bound, end)

    monkeypatch.setattr(process_tree, "wait_or_end", recording)

    started = []

    def popen(argv, **options):
        started.append(Answers(argv, **options))
        return started[-1]

    process_tree.run_bounded(["command"], BOUND, system=POSIX, popen=popen)
    assert seen == [(started[0], BOUND)]

    seen.clear()
    with monkeypatch.context() as stopping:
        stopping.setattr(process_tree, "stop", lambda process, system=None: None)
        agent = Started()
        process_tree.stop_agent(agent, 3, system=WINDOWS)
    assert seen == [(agent, 3)]

    seen.clear()
    monkeypatch.setattr(process_tree, "TASKKILL_SECONDS", TASKKILL_BOUND)
    killers: list[Taskkill] = []
    stop_on_windows(monkeypatch, job=False, killers=killers)
    assert seen == [(killers[0], TASKKILL_BOUND)]


# --------------------------------------------------------------------------
# The stop's wait, named to Windows: terminating a job only begins the end of
# what it holds, so the stop waits on each process the job held, by that
# process, until it has ended or the bound has passed.
# --------------------------------------------------------------------------

#: What `WaitForSingleObject` answers for a process that has ended, and for a
#: wait that reached the time it was given: the Windows SDK's values.
WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102

#: The ids of the processes a job the stand-in kernel holds. The first is the
#: command's own, as the stand-in process `Started` carries it.
HELD = (Started().pid, 5151, 6262)


class Clock:
    """A stand-in for the clock the stop's wait reads, moved only by waits."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def perf_counter(self):
        return self.now

    def time(self):
        return self.now


class HoldingKernel(Kernel):
    """The stand-in kernel, holding processes in the job it is asked about.

    It lists `members` when asked for the job's process ids, and answers any
    other question about the job with a structure left as it was made, so a
    count of active processes read from it reads zero while every process is
    still ending -- the reading a diagnostic on a Windows runner made. A pid in
    `outside` names a process outside the job, as a reused id does. A process
    has ended once the job is terminated and it is waited on, unless
    `never_ending` is set, when every wait runs the whole time it was given on
    `clock` and answers that the time passed. `unreadable` refuses the list,
    and `raises` names the one call that raises instead of answering.
    """

    def __init__(self, members=HELD, *, outside=(), unreadable=False,
                 never_ending=False, clock: Clock | None = None,
                 raises: str = ""):
        super().__init__(terminated=1)
        self.members = list(members)
        self.outside = set(outside)
        self.unreadable, self.never_ending = unreadable, never_ending
        self.clock, self.raising = clock, raises
        self.pids: dict[int, int] = {}
        self.unclosed: set[int] = set()
        self.waited: list[tuple[int, int]] = []

    def _answer(self, call: str) -> None:
        if self.raising == call:
            raise OSError(f"{call} refused")

    def QueryInformationJobObject(self, job, kind, info, size, returned):  # noqa: N802
        self.calls.append("list members")
        self._answer("QueryInformationJobObject")
        if self.unreadable:
            return 0
        if kind != process_tree._JOB_OBJECT_BASIC_PROCESS_ID_LIST:
            return 1
        listing = info._obj
        room = len(listing.ProcessIdList)
        listing.NumberOfAssignedProcesses = len(self.members)
        listing.NumberOfProcessIdsInList = min(room, len(self.members))
        for index, pid in enumerate(self.members[:room]):
            listing.ProcessIdList[index] = pid
        return 1 if room >= len(self.members) else 0

    def OpenProcess(self, access, inherit, pid):  # noqa: N802 - the Windows name
        self.calls.append(f"open {pid}")
        self._answer("OpenProcess")
        handle = 100000 + pid
        self.pids[handle] = pid
        self.unclosed.add(handle)
        return handle

    def IsProcessInJob(self, handle, job, inside):  # noqa: N802 - the Windows name
        self._answer("IsProcessInJob")
        inside._obj.value = 0 if self.pids[handle] in self.outside else 1
        return 1

    def WaitForSingleObject(self, handle, milliseconds):  # noqa: N802
        pid = self.pids[handle]
        self.calls.append(f"wait {pid}")
        self._answer("WaitForSingleObject")
        self.waited.append((pid, milliseconds))
        if self.never_ending:
            self.clock.now += milliseconds / 1000
            return WAIT_TIMEOUT
        assert "terminate job" in self.calls, "waited on a process nothing ended"
        return WAIT_OBJECT_0

    def CloseHandle(self, handle):  # noqa: N802 - the Windows name
        if handle not in self.pids:
            return super().CloseHandle(handle)
        self.calls.append(f"close {self.pids[handle]}")
        self._answer("CloseHandle")
        self.unclosed.discard(handle)
        return 1


def test_on_windows_the_stop_waits_on_each_process_its_job_held_once_it_is_terminated(
        monkeypatch):
    # The members are taken immediately before the job is terminated, each
    # kept as a handle, and each waited on once it has been terminated -- by
    # that process, although a count of the job's active processes would read
    # zero here; then each handle is closed, and the job's last.
    kernel = HoldingKernel()
    process, _ran = stop_on_windows(monkeypatch, job=True, kernel=kernel)

    terminated = kernel.calls.index("terminate job")
    assert kernel.calls.index("list members") < terminated
    assert [pid for pid, _ in kernel.waited] == list(HELD)
    for pid in HELD:
        assert kernel.calls.index(f"open {pid}") < terminated
        assert kernel.calls.index(f"wait {pid}") > terminated
        assert kernel.calls.index(f"close {pid}") > kernel.calls.index(f"wait {pid}")
    assert kernel.unclosed == set()
    assert kernel.calls[-1] == "close"
    assert process.done == []


def test_on_windows_the_stop_waits_on_every_process_however_many_the_job_holds(
        monkeypatch):
    # More processes than a list the stop first asks with is likely to have
    # room for: the stand-in refuses a list too short for them all, as
    # Windows does, and every one of them is waited on all the same.
    held = [10000 + number for number in range(1000)]
    kernel = HoldingKernel(held)
    stop_on_windows(monkeypatch, job=True, kernel=kernel)

    assert [pid for pid, _ in kernel.waited] == held
    assert kernel.unclosed == set()


def test_on_windows_a_reused_process_id_outside_the_job_is_not_waited_on(monkeypatch):
    reused = HELD[-1]
    kernel = HoldingKernel(outside={reused})
    stop_on_windows(monkeypatch, job=True, kernel=kernel)

    assert [pid for pid, _ in kernel.waited] == [pid for pid in HELD if pid != reused]
    # Its handle was opened to ask, and closed once the answer was no.
    assert f"open {reused}" in kernel.calls
    assert kernel.calls.index(f"close {reused}") < kernel.calls.index("terminate job")
    assert kernel.unclosed == set()


def test_on_windows_the_stop_stops_waiting_at_its_bound(monkeypatch):
    # Processes that never end: each wait runs the whole time it is given, on
    # a clock nothing else moves, so the waits between them can only be held
    # to the bound by the stop itself. They are waited on until the bound has
    # passed and no longer, every handle is closed, and the stop returns.
    clock = Clock()
    monkeypatch.setattr(process_tree, "time", clock)
    started_at = clock.now
    kernel = HoldingKernel(never_ending=True, clock=clock)
    stop_on_windows(monkeypatch, job=True, kernel=kernel)

    bound = process_tree.STOP_WAIT_SECONDS * 1000
    given = [milliseconds for _, milliseconds in kernel.waited]
    assert [pid for pid, _ in kernel.waited] == list(HELD)
    assert given[0] > 0, "the stop did not wait at all"
    assert sum(given) <= bound, given
    assert clock.now - started_at <= process_tree.STOP_WAIT_SECONDS
    assert kernel.unclosed == set()
    assert kernel.calls[-1] == "close"


@pytest.mark.parametrize("refusal", ["unreadable", "QueryInformationJobObject"])
def test_on_windows_a_job_whose_members_cannot_be_read_is_terminated_and_not_waited_on(
        monkeypatch, refusal):
    # The control is the first test of the stop's wait above: the same kernel
    # answering the list is waited on, process by process.
    kernel = (HoldingKernel(unreadable=True) if refusal == "unreadable"
              else HoldingKernel(raises=refusal))
    process, _ran = stop_on_windows(monkeypatch, job=True, kernel=kernel)

    assert kernel.waited == []
    assert not any(call.startswith(("open ", "wait ")) for call in kernel.calls)
    assert "terminate job" in kernel.calls
    assert kernel.calls[-1] == "close"
    assert process.done == []


@pytest.mark.parametrize("refusing", ["OpenProcess", "IsProcessInJob",
                                      "WaitForSingleObject", "CloseHandle"])
def test_on_windows_the_stop_s_wait_never_raises_whichever_call_refuses(
        monkeypatch, refusing):
    kernel = HoldingKernel(raises=refusing)
    process, _ran = stop_on_windows(monkeypatch, job=True, kernel=kernel)

    assert "terminate job" in kernel.calls
    assert kernel.calls[-1] == "close"
    assert process.done == []
    assert getattr(process, process_tree._JOB) is None


@conftest.posix_only(
    "process_tree", "the stop's POSIX half asks for the process group through "
    "os.getpgid and os.killpg, which exist on POSIX alone")
def test_on_posix_a_process_whose_group_is_gone_is_killed_alone_and_nothing_raises():
    # A pid no process has: the group call fails and the process itself is
    # killed. The group calls exist on POSIX alone, so this half runs there;
    # the Windows half's own fall-back to the process alone has tests of its
    # own above.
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


class OutlivesItsGrace(Started):
    """An agent still running when its grace runs out, every wait timed.

    `after_kill` is what a wait made once it has been killed meets: nothing,
    where it ends; or the error that wait raises.
    """

    def __init__(self, after_kill: BaseException | None = None):
        super().__init__()
        self.after_kill = after_kill

    def wait(self, timeout=None):
        self.done.append(f"wait {timeout}")
        if "kill" not in self.done:
            raise subprocess.TimeoutExpired("claude", timeout)
        if self.after_kill is not None:
            raise self.after_kill
        return 0


def test_on_windows_an_agent_killed_after_its_grace_is_waited_for_under_it(monkeypatch):
    # Windows will not let a tree be removed while a process still holds a
    # file in it, so the stop does not return on the kill alone: it waits for
    # the killed agent, under the same bound it gave its grace.
    monkeypatch.setattr(process_tree, "stop", lambda process, system=None: None)
    process = OutlivesItsGrace()
    process_tree.stop_agent(process, 3, system=WINDOWS)
    assert process.done == ["wait 3", "kill", "wait 3"]


@pytest.mark.parametrize("after_kill", [
    subprocess.TimeoutExpired("claude", 3), OSError("the handle is invalid")])
def test_on_windows_a_wait_after_the_kill_that_cannot_end_ends_the_stop_quietly(
        monkeypatch, after_kill):
    monkeypatch.setattr(process_tree, "stop", lambda process, system=None: None)
    process = OutlivesItsGrace(after_kill)
    process_tree.stop_agent(process, 3, system=WINDOWS)
    assert process.done == ["wait 3", "kill", "wait 3"]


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
# The one bounded run, process_tree.run_bounded.
# --------------------------------------------------------------------------

#: The bound a stand-in command is run under. Nothing real waits on it. A run
#: of a stand-in names its system, POSIX unless it is about the system, since
#: on Windows a job would be made for the stand-in's made-up pid.
BOUND = 7


class Answers(Started):
    """A stand-in command that answers at once with `RETURNCODE`, keeping the
    stdin it was handed as it stood when it was started."""

    RETURNCODE = 3

    def __init__(self, argv=None, **options):
        super().__init__(argv, **options)
        stdin = options.get("stdin")
        self.read_in = stdin.read() if hasattr(stdin, "read") else None
        self.returncode = self.RETURNCODE


class NeverAnswers(Answers):
    """A stand-in command whose first wait reaches its bound; the reap after
    the stop answers."""

    def wait(self, timeout=None):
        super().wait(timeout)
        if len(self.done) == 1:
            raise subprocess.TimeoutExpired("command", timeout)
        return self.returncode


def test_a_bounded_run_hands_back_the_status_of_a_command_that_answered():
    run = process_tree.run_bounded(["command"], BOUND, system=POSIX, popen=Answers)

    assert run.timed_out is False
    assert run.returncode == Answers.RETURNCODE


def test_a_bounded_run_writes_its_callers_input_to_the_command_s_stdin_first():
    # The command finds the whole of the input waiting on its stdin the moment
    # it starts, so a command that never reads it cannot hold the run up.
    handed = b"the caller's question\n"
    started = []

    def popen(argv, **options):
        started.append(Answers(argv, **options))
        return started[-1]

    process_tree.run_bounded(["command"], BOUND, input=handed, system=POSIX,
                              popen=popen)

    assert started[0].read_in == handed


@pytest.mark.parametrize("system", [POSIX, WINDOWS])
def test_a_command_past_its_bound_is_stopped_for_the_system_named_and_reaped_under_it(
        monkeypatch, system):
    stopped, started = [], []
    monkeypatch.setattr(process_tree, "stop",
                        lambda process, system=None: stopped.append((process, system)))
    monkeypatch.setattr(process_tree, "_assign_job", lambda process: None)

    def popen(argv, **options):
        started.append(NeverAnswers(argv, **options))
        return started[-1]

    run = process_tree.run_bounded(["command"], BOUND, system=system, popen=popen)

    assert run.timed_out is True
    assert run.returncode is None
    assert stopped == [(started[0], system)]
    # Waited on as a process under the bound, then reaped under the same bound.
    assert started[0].done == [f"wait {BOUND}", f"wait {BOUND}"]
    # Started as the system named starts a command so it can be stopped whole.
    for option, value in process_tree.popen_options(system=system).items():
        assert started[0].options[option] == value


def test_a_command_that_answers_is_not_stopped(monkeypatch):
    # The control for the stop above: the same run, the command answering.
    stopped = []
    monkeypatch.setattr(process_tree, "stop",
                        lambda process, system=None: stopped.append(process))

    run = process_tree.run_bounded(["command"], BOUND, system=POSIX, popen=Answers)

    assert run.timed_out is False
    assert stopped == []


def test_a_command_the_platform_will_not_start_raises_what_the_start_raised():
    refused = OSError("there is no such command to start")

    def popen(argv, **options):
        raise refused

    with pytest.raises(OSError) as raised:
        process_tree.run_bounded(["command"], BOUND, system=POSIX, popen=popen)
    assert raised.value is refused


#: A command that reads its stdin and writes what it read on its stdout and a
#: line of its own on its stderr, as bytes so no system's line endings are
#: added, and exits with the status named on its command line.
ECHOES_AND_EXITS = (
    "import sys\n"
    "said = sys.stdin.buffer.read()\n"
    "sys.stdout.buffer.write(said)\n"
    "sys.stderr.buffer.write(b'zzz-on-the-error-output')\n"
    "sys.exit(int(sys.argv[1]))\n")


def test_a_bounded_run_reads_what_the_command_wrote_whole_or_up_to_a_limit():
    handed = b"zzz-the-question-the-command-echoes"
    argv = [sys.executable, "-c", ECHOES_AND_EXITS, "5"]

    whole = process_tree.run_bounded(argv, NEVER_STOPPED_LIMIT, input=handed)
    assert (whole.returncode, whole.stdout, whole.stderr, whole.timed_out) == (
        5, handed, b"zzz-on-the-error-output", False)

    limited = process_tree.run_bounded(argv, NEVER_STOPPED_LIMIT, input=handed,
                                       stdout_limit=3, stderr_limit=0)
    assert (limited.stdout, limited.stderr) == (handed[:3], b"")


def test_a_bounded_run_leaves_no_file_of_its_command_s_output(monkeypatch, tmp_path):
    # Its output is kept in anonymous temporary files, which need no removal
    # step and are gone once nothing holds them: after the run, the directory
    # temporary files are made in holds nothing of it. The control is the same
    # directory holding a temporary file made there by name, so the listing
    # looks where the run's files would have been.
    scratch = tmp_path / "temporary-files"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))

    run = process_tree.run_bounded(
        [sys.executable, "-c", ECHOES_AND_EXITS, "0"], NEVER_STOPPED_LIMIT,
        input=b"zzz-written-out")
    assert run.stdout == b"zzz-written-out"
    assert list(scratch.iterdir()) == []

    with tempfile.NamedTemporaryFile(delete=False) as named:
        named.write(b"kept")
    assert [path.name for path in scratch.iterdir()] == [Path(named.name).name]


def test_bounded_output_is_read_as_a_text_read_gives_it():
    # Every caller that read its command's output as text read CRLF and a lone
    # CR as LF, and undecodable bytes as replaced; the bounded run's output,
    # read as text, is read the same way.
    assert process_tree.decoded(b"one\r\ntwo\rthree\n\xff") == "one\ntwo\nthree\n�"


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


#: A command whose program only its job reaches, as Git for Windows' sh
#: running sleep is. Told to go on its stdin -- once `process_tree.start` has
#: returned, so once its job is assigned -- it runs a middle process that
#: starts the program and exits at once, so the program's parent is gone and
#: nothing by parentage leads to it from the command. It says the program's
#: pid and then waits on its stdin, which nothing writes to again.
COMMAND_WHOSE_PROGRAM_ONLY_ITS_JOB_REACHES = """\
import subprocess, sys
sys.stdin.readline()
middle = subprocess.run(
    [sys.executable, "-c",
     "import subprocess, sys; "
     "program = subprocess.Popen("
     "[sys.executable, '-c', 'import time; time.sleep(600)'], "
     "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, "
     "stderr=subprocess.DEVNULL); "
     "print(program.pid, flush=True)"],
    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
print("started", middle.stdout.split()[0], flush=True)
sys.stdin.readline()
"""


@conftest.windows_only("a job object terminated by the stop, and its processes "
                       "waited on through Windows itself")
def test_on_windows_every_process_the_job_held_has_ended_when_the_stop_returns():
    import ctypes
    from ctypes import wintypes

    mine = ctypes.WinDLL("kernel32", use_last_error=True)
    mine.OpenProcess.restype = wintypes.HANDLE
    mine.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    mine.WaitForSingleObject.restype = wintypes.DWORD
    mine.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    mine.CloseHandle.argtypes = [wintypes.HANDLE]

    process = process_tree.start(
        [sys.executable, "-c", COMMAND_WHOSE_PROGRAM_ONLY_ITS_JOB_REACHES],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    program = None
    held: dict[int, int] = {}
    try:
        process.stdin.write("go\n")
        process.stdin.flush()
        started = process.stdout.readline().split()
        assert started[:1] == ["started"], started
        program = int(started[1])

        job = getattr(process, process_tree._JOB, None)
        assert job, "the command was given no job"
        members = process_tree._job_process_ids(process_tree._kernel32(), job)
        assert members, "the job's processes could not be read"
        # The test holds what it sets out to hold only where the job held a
        # process besides the command: the program, reached by nothing else.
        assert program in members, (program, members)
        assert set(members) - {process.pid}, members
        for pid in members:
            handle = mine.OpenProcess(process_tree._SYNCHRONIZE, False, pid)
            assert handle, f"process {pid} of the job could not be opened"
            held[pid] = handle

        process_tree.stop(process)

        # Asked at once, with no time given: a process still ending answers
        # that the time passed rather than that it has ended.
        still_running = [pid for pid, handle in held.items()
                         if mine.WaitForSingleObject(handle, 0) != WAIT_OBJECT_0]
        assert still_running == [], (
            f"processes the job held were still running when the stop "
            f"returned: {still_running}")
    finally:
        for handle in held.values():
            mine.CloseHandle(handle)
        if program is not None:
            try:
                os.kill(program, signal.SIGTERM)
            except OSError:
                pass
        process.kill()
        process.stdin.close()
        process.stdout.close()
        process.wait()


@conftest.windows_only("the job object a started command is put in")
def test_on_windows_a_started_command_is_in_a_job_object():
    process = process_tree.start([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE)
    try:
        assert getattr(process, process_tree._JOB, None)
    finally:
        process_tree.stop(process)
        process.wait()
