"""Starting a command so it can be stopped whole, and stopping it.

The harness bounds the commands it runs for a target — a configured command,
a git command sent to a remote, the runner asked for its version — and a
command that runs past its bound is stopped together with everything it
started, so nothing it spawned outlives the bound. How a command is started
so that can be done, and how it is done, is the one thing here that differs
by system, and this module is the one home of both.

On POSIX the command leads a session of its own (`start_new_session`), and
the stop is a SIGKILL to that session's process group, falling back to the
process alone where the group is gone. That half is the kill the coordinator,
the command transport, the filed query and the item update each carried a
copy of, moved here unchanged and written once.

On Windows the command is started in a new process group and assigned to a
job object. The job is assigned just after the process starts, so a process
the command starts in that first instant is outside it; the stop of a
command still running therefore first ends its tree by parentage with
`taskkill /T /F`, which reaches such a process, and then terminates the job,
which ends every process in it, an orphan whose parent has already gone
included. Where neither could be done, the process alone is ended. The stop
never raises on either system. A command that ends on its own has its job's
handle closed once the harness lets go of it, with the job's kill-on-close
limit lifted first, so nothing the command left running is ended, as on
POSIX, where a session's survivors are left alone.

An agent — a Claude Code invocation — is started and stopped through here as
well, by `start_agent` and `stop_agent`. On POSIX nothing about how an agent
is started or stopped changed: it is started as it always was and stopped by
SIGTERM, a grace period and then SIGKILL. On Windows, where terminating the
process alone leaves the commands the agent started running, it is started in
a job of its own and stopped whole.

Every function takes the system it acts for, defaulting to the running one;
naming Windows on another system exercises the decisions here, and only the
calls into Windows itself are left to a Windows machine.
"""
from __future__ import annotations

import subprocess
import weakref

from operating_system import WINDOWS, resolve

#: `subprocess.CREATE_NEW_PROCESS_GROUP`, spelled as its value so the options
#: can be composed on a system whose `subprocess` does not define it.
CREATE_NEW_PROCESS_GROUP = 0x00000200

#: How long `taskkill` is given to answer. It bounds a wait for a command that
#: has been told to end a process tree, not how long anything may take.
TASKKILL_SECONDS = 30

# The job object constants, from the Windows SDK.
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_PROCESS_TERMINATE = 0x0001
_PROCESS_SET_QUOTA = 0x0100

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
    """
    system = resolve(system)
    popen = subprocess.Popen if popen is None else popen
    process = popen(argv, **options, **popen_options(system=system))
    if system == WINDOWS:
        _assign_job(process)
    return process


def stop(process: subprocess.Popen, *, system: str | None = None) -> None:
    """End `process` and every process it started. Never raises."""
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


def start_agent(
    argv, *, system: str | None = None, popen=None, **options
) -> subprocess.Popen:
    """Start an agent's process: as always on POSIX, in a job of its own on Windows.

    `popen` is as `start` takes it.
    """
    system = resolve(system)
    if system == WINDOWS:
        return start(argv, system=system, popen=popen, **options)
    popen = subprocess.Popen if popen is None else popen
    return popen(argv, **options)


def stop_agent(
    process: subprocess.Popen, grace: float, *, system: str | None = None
) -> None:
    """Stop an agent's process and wait for it.

    On POSIX it is told to stop, given `grace` seconds, and killed if it
    lingers, as it always was. On Windows it is stopped with every process it
    started, and waited for.
    """
    if process.poll() is not None:
        return
    if resolve(system) == WINDOWS:
        stop(process, system=WINDOWS)
        try:
            process.wait(timeout=grace)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except OSError:
                pass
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
    job assignment landed. The job is then terminated, ending everything in
    it, and its handle closed. Where neither ended anything, the process
    itself is ended.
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
        try:
            kernel32 = _kernel32()
            if kernel32.TerminateJobObject(job, 1):
                stopped = True
        except (OSError, AttributeError, ImportError, ValueError):
            pass
        if kernel32 is not None:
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


def _taskkill(process: subprocess.Popen) -> bool:
    """Whether `taskkill` ended `process`'s tree by parentage. Never raises."""
    try:
        completed = subprocess.run(
            taskkill_command(process.pid),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=TASKKILL_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0
