"""Starting a command so it can be stopped whole, stopping it, and running it under a bound.

The harness bounds the commands it runs for a target — a configured command,
a git command sent to a remote, the runner asked for its version — and a
command that runs past its bound is stopped together with everything it
started, so nothing it spawned outlives the bound. How a command is started
so that can be done, and how it is done, is the one thing here that differs
by system, and this module is the one home of both.

The commands the harness runs for a target, every git command it sends to a
remote, and the runner's version question go through `run_bounded`, the one
bounded run. Outside it the harness runs these under a time limit, each
Windows' own and neither a target's command nor one sent to a remote:
`mklink`, which `directory_link._make_junction` runs once to make a link where
the junction falls back to it, through `subprocess.run` under its own
`MKLINK_SECONDS`; and the stop's `taskkill`, which `_taskkill` starts as a
plain `subprocess.Popen` and waits on only through `wait_or_end` under
`TASKKILL_SECONDS`. `run_bounded` starts the command through `start`, keeps the command's stdout and stderr
in anonymous temporary files (`tempfile.TemporaryFile`), which need no
removal step — the file is gone once the last process holding it lets go,
on POSIX at once and on Windows when that process ends — waits on the
command as a process under the bound, and on expiry stops it through `stop`
and reaps it under the same bound. What is waited on is the command
answering, not every descendant letting go of its output, and nothing the
harness does after the command ends can fail because a process still holds
a file of it. No other module starts or stops a command through `start` and
`stop`; an agent is started and stopped through `start_agent` and
`stop_agent`.

On POSIX the command leads a session of its own (`start_new_session`), and
the stop is a SIGKILL to that session's process group, falling back to the
process alone where the group is gone. That half is the kill the coordinator,
the command transport, the filed query and the item update each carried a
copy of, moved here unchanged and written once. POSIX lets a file be removed
while it is held, so nothing there waits on the processes the stop ended.

On Windows the command is started in a new process group and assigned to a
job object. The job is assigned just after the process starts, so a process
the command starts in that first instant is outside it; the stop of a
command still running therefore first ends its tree by parentage with
`taskkill /T /F`, which reaches such a process and is waited on only under
`TASKKILL_SECONDS`, and then terminates the job,
which ends every process in it, an orphan whose parent has already gone
included. Terminating a job only begins its processes' end, and a program a
shell ran is reachable only through the job once the shell's fork exited, so
immediately before terminating it the stop takes the processes the job
holds, keeps a waitable handle to each one confirmed to be in this job, and
after terminating waits until each has ended or `STOP_WAIT_SECONDS` has
passed. It decides by each process having ended, never by the job's count
of active processes, which a diagnostic run on a Windows runner showed
reading zero while a process still held the command's output. Where the
job's members cannot be read it terminates the job and returns without
waiting. Where neither could be done, the process alone is ended. The stop
never raises on either system. A command that ends on its own has its job's
handle closed once the harness lets go of it, with the job's kill-on-close
limit lifted first, so nothing the command left running is ended, as on
POSIX, where a session's survivors are left alone.

An agent — a Claude Code invocation — is started and stopped through here as
well, by `start_agent` and `stop_agent`. On POSIX nothing about how an agent
is started or stopped changed: it is started as it always was and stopped by
SIGTERM, a grace period and then SIGKILL. On Windows, where terminating the
process alone leaves the commands the agent started running, it is started in
a job of its own and stopped whole, gaining the stop's wait through `stop`.

Every function takes the system it acts for, defaulting to the running one;
naming Windows on another system exercises the decisions here, and only the
calls into Windows itself are left to a Windows machine.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import time
import weakref
from contextlib import contextmanager
from dataclasses import dataclass

import launching
from operating_system import WINDOWS, resolve

#: `subprocess.CREATE_NEW_PROCESS_GROUP`, spelled as its value so the options
#: can be composed on a system whose `subprocess` does not define it.
CREATE_NEW_PROCESS_GROUP = 0x00000200

#: How long `taskkill` is given to answer. It bounds a wait for a command that
#: has been told to end a process tree, not how long anything may take. Every
#: wait the Windows stop makes on its `taskkill` carries it: a `taskkill` that
#: has not answered within it is killed and waited on once more under it, and
#: the stop then goes on as it does when `taskkill` fails, so the stop is held
#: by its `taskkill` for at most twice this.
TASKKILL_SECONDS = 30

#: How long the Windows stop waits, after terminating a job, for the processes
#: the job held to have ended. Terminating a job only begins their end, and a
#: process still ending holds the files it was given; this bounds that wait
#: and nothing else. A wait that reaches it returns and tells nobody, since
#: the caller is already reporting the command's timeout.
STOP_WAIT_SECONDS = 10

# The job object constants, from the Windows SDK.
_JOB_OBJECT_BASIC_PROCESS_ID_LIST = 3
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_PROCESS_TERMINATE = 0x0001
_PROCESS_SET_QUOTA = 0x0100
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SYNCHRONIZE = 0x00100000

#: How many times the job's member list is asked for with a larger buffer
#: before the stop gives up reading it, should processes keep joining.
_MEMBER_READS = 8

#: The attribute a started process carries its job handle under.
_JOB = "_l5_job"

#: The attribute a started process carries the holder of its job handle
#: under: the one-element list the finalizer releasing the job reads, emptied
#: by whichever of the stop and the release comes first, so the handle is
#: closed once.
_JOB_HOLDER = "_l5_job_holder"


def popen_options(*, system: str | None = None) -> dict:
    """The `subprocess.Popen` arguments that start a command so it can be stopped whole."""
    if resolve(system) == WINDOWS:
        return {"creationflags": CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def start(
    argv, *, system: str | None = None, popen=None, **options
) -> subprocess.Popen:
    """Start `argv` so that `stop` ends it and everything it starts.

    Every other keyword is handed to `subprocess.Popen` unchanged. `popen` is
    the class that starts the process, `subprocess.Popen` where it is None; a
    caller passes its own so a stand-in for it starts nothing real.

    The words are put through `launching.started_from` with the working
    directory the caller gives, so on Windows a program named by a relative
    path is found from that directory, as macOS and Linux find it; there the
    words are unchanged. Every command the harness runs through here — a
    target's configured command, a remote git command, the runner's version
    question — is started that way, and each caller records the command as
    it was configured. An agent is not started through here: `start_agent`
    starts its words as they are, because its program was looked up before
    the run began and what is started must be what was looked up.
    """
    system = resolve(system)
    argv = launching.started_from(argv, options.get("cwd"), system=system)
    return _started(argv, system=system, popen=popen, **options)


def _started(
    argv, *, system: str, popen=None, **options
) -> subprocess.Popen:
    """Start `argv` exactly as given, so that `stop` ends it whole.

    On Windows the process is put in a job of its own; on POSIX it leads a
    session of its own. `system` is already resolved.
    """
    popen = subprocess.Popen if popen is None else popen
    process = popen(argv, **options, **popen_options(system=system))
    if system == WINDOWS:
        _assign_job(process)
    return process


def stop(process: subprocess.Popen, *, system: str | None = None) -> None:
    """End `process` and every process it started. Never raises.

    On Windows it returns once every process the command's job held when the
    job was terminated has ended, or `STOP_WAIT_SECONDS` has passed; on POSIX,
    which lets a file be removed while it is held, it returns once the signal
    is sent.
    """
    if resolve(system) == WINDOWS:
        _stop_windows(process)
        return
    # `getpgid` and `killpg` exist on POSIX only, so they are imported here.
    from os import getpgid, killpg
    from signal import SIGKILL

    try:
        killpg(getpgid(process.pid), SIGKILL)
    except OSError:
        # The group is already gone, or this platform will not answer for it.
        # Either way the process itself must not be left behind.
        try:
            process.kill()
        except OSError:
            pass


@dataclass(frozen=True)
class BoundedRun:
    """What one command run under a bound did.

    `returncode` is the command's exit status, and None where it was killed
    at the bound, which `timed_out` says. `stdout` and `stderr` are what the
    command wrote, read whole or up to the limit the caller named: stdout's
    first bytes, and stderr's last, where its last words are.
    """

    returncode: int | None
    stdout: bytes = b""
    stderr: bytes = b""
    timed_out: bool = False


def run_bounded(
    argv, bound: float, *, input: bytes | None = None,
    stdout_limit: int | None = None, stderr_limit: int | None = None,
    system: str | None = None, popen=None, **options,
) -> BoundedRun:
    """Run `argv` under `bound` seconds: the one bounded run every caller shares.

    The command is started through `start`, every other keyword handed to it
    unchanged, so its environment, working directory and stdin are the
    caller's. Its stdout and stderr go to anonymous temporary files, which
    need no removal step: each is gone once the last process holding it lets
    go, so a descendant still holding the output can make nothing here fail
    on any system. Where `input` is given it is written to the command's
    stdin first — the stdin is a temporary file holding it, rewound — so a
    command that never reads it cannot hold the run up. The command is waited
    on as a process under the bound, and on expiry stopped through `stop` and
    reaped under the same bound — the wait, the end and the wait again are
    `wait_or_end`'s, the one home of that shape. On macOS and Linux the stop
    is a signal sent to the group, so the kill and its aftermath cannot
    between them outlast twice the bound. On Windows the stop between the two
    waits takes time of its own, counted against neither: its `taskkill` is
    waited on under `TASKKILL_SECONDS` and, where it does not answer, killed
    and waited on once more under it, and the wait on the job's processes runs
    under `STOP_WAIT_SECONDS`, so there a command killed at its bound can hold
    its caller for twice the bound, twice `TASKKILL_SECONDS` and
    `STOP_WAIT_SECONDS`.

    A command the platform will not start raises the OSError the start
    raised, as do temporary files that cannot be made, before anything is
    started; nothing else raises. `system` is the system this acts for, and
    `popen` is as `start` takes it.
    """
    system = resolve(system)
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, \
            _stdin_holding(input) as stdin:
        if stdin is not None:
            options["stdin"] = stdin
        process = start(argv, system=system, popen=popen, stdout=out,
                        stderr=err, **options)
        # Reaped under the same bound, so a reap that could wait forever
        # cannot give back what the kill just established.
        timed_out = not wait_or_end(
            process, bound, lambda: stop(process, system=system))
        stdout = _read_back(out, stdout_limit)
        # A command's last words on stderr say why it stopped, so a limited
        # read keeps them; stdout is a document read from its start.
        stderr = _read_back(err, stderr_limit, from_end=True)
    return BoundedRun(
        returncode=None if timed_out else process.returncode,
        stdout=stdout, stderr=stderr, timed_out=timed_out,
    )


def wait_or_end(process, bound: float, end) -> bool:
    """Wait on `process` under `bound`; where it outlives it, `end` it and wait again.

    The one home of the wait that bounds a process, ends it where the bound
    passes and waits once more under the same bound, so a process ended and
    never reaped leaves nothing behind and a reap that could wait forever
    cannot give back what the end established. `run_bounded`, `stop_agent`'s
    Windows half and the Windows stop's `taskkill` all wait through here, each
    handing the end it makes: the stop of a command, the kill of an agent, the
    kill of a `taskkill` that did not answer.

    Answers whether the first wait saw the process end. An `end` that raises
    an OSError — a process the system will no longer answer for — answers
    False with no second wait, and a second wait that reaches the bound, or
    that the system refuses, answers False quietly; only the first wait's own
    failure, other than reaching the bound, is raised.
    """
    try:
        process.wait(timeout=bound)
        return True
    except subprocess.TimeoutExpired:
        pass
    try:
        end()
    except OSError:
        return False
    try:
        process.wait(timeout=bound)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def decoded(data: bytes) -> str:
    """A bounded run's output as text, line endings as a text-mode read gives them.

    UTF-8 with undecodable bytes replaced, and every CRLF and lone CR read as
    LF: the reading a file opened as text, or a pipe read in text mode, gives.
    """
    text = data.decode("utf-8", "replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


@contextmanager
def _stdin_holding(data: bytes | None):
    """A rewound temporary file holding `data`, or None where there is none."""
    if data is None:
        yield None
        return
    with tempfile.TemporaryFile() as held:
        held.write(data)
        held.flush()
        held.seek(0)
        yield held


def _read_back(file, limit: int | None, *, from_end: bool = False) -> bytes:
    """What a bounded run's output file holds, up to `limit` bytes. Never raises.

    The first `limit` bytes, or with `from_end` the last; a limit of zero
    reads nothing either way, and no limit reads the whole.
    """
    try:
        if limit is not None and from_end:
            size = file.seek(0, os.SEEK_END)
            file.seek(max(0, size - max(0, limit)))
        else:
            file.seek(0)
        return file.read() if limit is None else file.read(max(0, limit))
    except (OSError, ValueError):
        return b""


def start_agent(
    argv, *, system: str | None = None, popen=None, **options
) -> subprocess.Popen:
    """Start an agent's process: as always on POSIX, in a job of its own on Windows.

    `popen` is as `start` takes it. On every system the words are started as
    they are given, which are `launching.claude_command()`'s: unlike `start`,
    the Windows half does not write a relative program beneath the working
    directory, because the program was looked up before the run began and
    what is started must be what was looked up.
    """
    system = resolve(system)
    if system == WINDOWS:
        return _started(argv, system=system, popen=popen, **options)
    popen = subprocess.Popen if popen is None else popen
    return popen(argv, **options)


def stop_agent(
    process: subprocess.Popen, grace: float, *, system: str | None = None
) -> None:
    """Stop an agent's process and wait for it.

    On POSIX it is told to stop, given `grace` seconds, and killed if it
    lingers, as it always was. On Windows it is stopped with every process it
    started, and waited for; where it outlives `grace` it is killed and waited
    for again, under the same bound, so the stop does not return while the
    agent may still be writing into the tree — the wait, the kill and the wait
    again are `wait_or_end`'s. A wait that reaches that bound, or a process
    Windows will no longer answer for, ends the stop quietly.
    """
    if process.poll() is not None:
        return
    if resolve(system) == WINDOWS:
        stop(process, system=WINDOWS)
        wait_or_end(process, grace, process.kill)
        return
    try:
        process.terminate()
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    except OSError:
        process.wait()


def taskkill_command(pid: int) -> list[str]:
    """The command that ends a process and its children by parentage on Windows."""
    return ["taskkill", "/T", "/F", "/PID", str(pid)]


def _kernel32():
    import ctypes

    return ctypes.WinDLL("kernel32", use_last_error=True)


def _extended_limits(flags: int):
    """A job's extended limit information carrying `flags`, as kernel32 takes it."""
    import ctypes

    dword = ctypes.c_uint32

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", dword),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", dword),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", dword),
            ("SchedulingClass", dword),
        ]

    class _IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in (
            "ReadOperationCount", "WriteOperationCount",
            "OtherOperationCount", "ReadTransferCount",
            "WriteTransferCount", "OtherTransferCount")]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = flags
    return limits


def _set_job_limits(kernel32, job, flags: int) -> bool:
    """Set `job`'s extended limits to `flags`, answering whether kernel32 did."""
    import ctypes

    limits = _extended_limits(flags)
    return bool(kernel32.SetInformationJobObject(
        job, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
        ctypes.byref(limits), ctypes.sizeof(limits)))


def _assign_job(process: subprocess.Popen) -> None:
    """Put `process` in a job object of its own, which `stop` terminates.

    A job that cannot be made or assigned leaves the process without one, and
    `stop` ends its tree by `taskkill` and then the process alone. Nothing
    raises. The job kills what is left in it when its handle is closed, so a
    harness that dies holding the handle leaves nothing of the command
    running; a command that ends on its own has that limit lifted before its
    handle is closed, by `release_job` once the harness lets go of the
    process. A process the command starts before the assignment lands is
    outside the job, which is why `stop` ends the tree by parentage first.
    """
    try:
        from ctypes import wintypes

        kernel32 = _kernel32()
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.OpenProcess.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return
        _set_job_limits(kernel32, job, _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
        handle = kernel32.OpenProcess(
            _PROCESS_TERMINATE | _PROCESS_SET_QUOTA, False, process.pid)
        if not handle:
            kernel32.CloseHandle(job)
            return
        assigned = kernel32.AssignProcessToJobObject(job, handle)
        kernel32.CloseHandle(handle)
        if not assigned:
            kernel32.CloseHandle(job)
            return
        holder = [job]
        setattr(process, _JOB, job)
        setattr(process, _JOB_HOLDER, holder)
        weakref.finalize(process, release_job, holder)
    except (OSError, AttributeError, ImportError, ValueError, TypeError):
        return


def release_job(holder: list) -> None:
    """Close the job in `holder` that no stop closed, leaving what it holds running.

    The job's kill-on-close limit is lifted first, so a process the command
    left running when it ended on its own is not ended by the close, as on
    POSIX. `holder` is emptied, so the handle is closed once whichever of this
    and `stop` comes first. Called when the harness lets go of the process the
    job was made for. Never raises.
    """
    job = holder[0] if holder else None
    if not job:
        return
    holder[0] = None
    try:
        kernel32 = _kernel32()
    except (OSError, AttributeError, ImportError, ValueError):
        return
    try:
        _set_job_limits(kernel32, job, 0)
    except (OSError, AttributeError, ImportError, ValueError, TypeError):
        pass
    try:
        kernel32.CloseHandle(job)
    except (OSError, AttributeError, ValueError):
        pass


def _stop_windows(process: subprocess.Popen) -> None:
    """End the command's tree by `taskkill`, then its job, else the process alone.

    `taskkill` is asked only while the command is still running, since a pid
    whose process has ended may already name another; it ends the command's
    tree by parentage, which reaches a process the command started before its
    job assignment landed. Immediately before the job is terminated, the
    processes it holds are taken, each kept as a handle that can be waited on
    where it is confirmed to be in this job, so a reused process id names
    nothing. The job is then terminated, ending everything in it, and the stop
    waits until each of those processes has ended or `STOP_WAIT_SECONDS` has
    passed — decided by each process, never by the job's count of active
    processes — before closing the handles and the job. Where the job's
    members cannot be read the job is terminated and nothing is waited on.
    Where neither ended anything, the process itself is ended.
    """
    stopped = False
    if process.poll() is None:
        stopped = _taskkill(process)
    job = getattr(process, _JOB, None)
    if job:
        setattr(process, _JOB, None)
        holder = getattr(process, _JOB_HOLDER, None)
        if holder:
            holder[0] = None
        kernel32 = None
        members: list = []
        try:
            kernel32 = _kernel32()
            members = _member_handles(kernel32, job)
            if kernel32.TerminateJobObject(job, 1):
                stopped = True
        except (OSError, AttributeError, ImportError, ValueError):
            pass
        if kernel32 is not None:
            _wait_for_members(kernel32, members, STOP_WAIT_SECONDS)
            try:
                kernel32.CloseHandle(job)
            except (OSError, AttributeError, ValueError):
                pass
    if stopped:
        return
    try:
        process.kill()
    except OSError:
        pass


def _member_handles(kernel32, job) -> list:
    """A waitable handle to each process `job` holds, confirmed in it. Never raises.

    Empty where the members cannot be read, which leaves the stop terminating
    the job without waiting, as it did before it waited.
    """
    try:
        pids = _job_process_ids(kernel32, job)
    except (OSError, AttributeError, ImportError, ValueError, TypeError):
        return []
    handles = []
    for pid in pids or ():
        try:
            handle = _open_member(kernel32, job, pid)
        except (OSError, AttributeError, ImportError, ValueError, TypeError):
            handle = None
        if handle:
            handles.append(handle)
    return handles


def _job_process_ids(kernel32, job) -> list[int] | None:
    """The ids of every process `job` holds, however many, or None where unread.

    `QueryInformationJobObject` with `JobObjectBasicProcessIdList`, asked
    again with a larger list where the job holds more processes than the
    list had room for.
    """
    import ctypes

    capacity = 64
    for _ in range(_MEMBER_READS):
        class _ProcessIdList(ctypes.Structure):
            _fields_ = [
                ("NumberOfAssignedProcesses", ctypes.c_uint32),
                ("NumberOfProcessIdsInList", ctypes.c_uint32),
                ("ProcessIdList", ctypes.c_size_t * capacity),
            ]

        listing = _ProcessIdList()
        read = kernel32.QueryInformationJobObject(
            job, _JOB_OBJECT_BASIC_PROCESS_ID_LIST, ctypes.byref(listing),
            ctypes.sizeof(listing), None)
        assigned = int(listing.NumberOfAssignedProcesses)
        listed = min(int(listing.NumberOfProcessIdsInList), capacity)
        if read and listed >= assigned:
            return [int(listing.ProcessIdList[index]) for index in range(listed)]
        if assigned <= capacity:
            return None
        capacity = assigned + 16
    return None


def _open_member(kernel32, job, pid: int):
    """A waitable handle to `pid` where it is confirmed to be in `job`, else None.

    The handle is opened before the job is asked about it, so the process it
    names cannot become another by the time it is confirmed: a pid reused by
    a process outside this job is closed and names nothing.
    """
    import ctypes

    try:
        from ctypes import wintypes

        kernel32.OpenProcess.restype = wintypes.HANDLE
    except (AttributeError, ImportError, ValueError):
        pass
    handle = kernel32.OpenProcess(
        _SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    inside = ctypes.c_int(0)
    try:
        confirmed = kernel32.IsProcessInJob(handle, job, ctypes.byref(inside))
    except (OSError, AttributeError, ValueError, TypeError):
        confirmed = 0
    if confirmed and inside.value:
        return handle
    try:
        kernel32.CloseHandle(handle)
    except (OSError, AttributeError, ValueError):
        pass
    return None


def _wait_for_members(kernel32, handles: list, seconds: float) -> None:
    """Wait until each process `handles` names has ended or `seconds` pass; close them.

    Each handle is waited on in turn under what is left of one deadline, so a
    process that has ended answers at once and the whole wait is bounded by
    `seconds`. Never raises.
    """
    deadline = time.monotonic() + seconds
    try:
        for handle in handles:
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            try:
                kernel32.WaitForSingleObject(handle, remaining)
            except (OSError, AttributeError, ValueError, TypeError):
                pass
    finally:
        for handle in handles:
            try:
                kernel32.CloseHandle(handle)
            except (OSError, AttributeError, ValueError):
                pass


def _taskkill(process: subprocess.Popen) -> bool:
    """Whether `taskkill` ended `process`'s tree by parentage. Never raises.

    `taskkill` is started as a plain process, not through `start`, so stopping
    it never reaches this stop again, and it is waited on only under
    `TASKKILL_SECONDS`, through `wait_or_end`: one that has not answered within
    it is killed and waited on once more under the same bound, and answers
    that it ended nothing, so the stop goes on to the job as it does when
    `taskkill` fails. A `taskkill` that cannot be started answers the same.
    """
    try:
        killer = subprocess.Popen(
            taskkill_command(process.pid),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    try:
        answered = wait_or_end(killer, TASKKILL_SECONDS, killer.kill)
    except (OSError, subprocess.SubprocessError):
        return False
    return answered and killer.returncode == 0
