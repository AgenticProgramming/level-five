"""Keeping the machine from idle sleep while a long command runs.

A run or an inspection left alone on a laptop can take longer than the
machine's idle timer, and a machine that idle-sleeps partway through stops the
agent mid-turn. `held_awake` holds the machine from idle sleep for the life of
the process that asks: on macOS through `caffeinate -i -w <pid>`, and on Linux
through `systemd-inhibit` holding an idle inhibitor for as long as a watcher of
the same process id lives, and on Windows through `SetThreadExecutionState`,
which Windows holds for the calling thread and releases when the thread or
the process ends. All three are tied to the harness process rather
than to a child the harness must remember to stop, so the hold lets go when
that process exits however it exits — returned, raised or killed — and the
context manager also stops it on the way out.

Only idle sleep is held off. A closed lid or a nearly flat battery still
sleeps the machine, and the display is not kept on. Where no mechanism is
available, or starting one fails, the command proceeds and says so once on
stderr: a machine that may sleep is not a reason to refuse a run. An inhibitor
that started and had already ended with a failing status by the time the
command finishes is said the same way, once, naming the inhibitor and its
status.

Like every module of the platform layer it takes the system it acts for,
defaulting to the running one, and decides Windows through
`operating_system`; `sys.platform` is read only to tell macOS from Linux,
the one place those two differ here. So the Windows half is exercised on any
machine by naming Windows, and the macOS and Linux halves by naming POSIX.

It is called by `scripts/l5-run` around the run and by `scripts/l5-inspect`
around the inspection, and never from inside either: the suite and the
inspection a run makes before its verifier start no inhibitor.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator

from operating_system import WINDOWS, resolve

#: How long a hold that is being stopped is given before it is killed. It
#: bounds a wait for a process that has been told to exit.
STOP_GRACE_SECONDS = 5

#: `SetThreadExecutionState`'s flags: hold the state until it is changed, and
#: keep the system from idle sleep.
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001

def _windows_execution_state(flags: int) -> int:
    """Ask Windows to hold the execution state `flags` names, answering its result."""
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.SetThreadExecutionState.restype = ctypes.c_uint32
    return kernel32.SetThreadExecutionState(ctypes.c_uint32(flags))


def inhibitor_command(
    pid: int, platform: str, which: Callable[[str], str | None]
) -> list[str] | None:
    """The command that holds idle sleep off for as long as `pid` lives.

    None where this platform has no mechanism the harness knows, or the one it
    knows is not installed.
    """
    if platform == "darwin":
        if which("caffeinate") is None:
            return None
        return ["caffeinate", "-i", "-w", str(pid)]
    if platform.startswith("linux"):
        if which("systemd-inhibit") is None:
            return None
        # The inhibitor is held for as long as the command it runs lives, and
        # that command waits for the harness process to exit, polling for it
        # because a process cannot wait on one that is not its child.
        watcher = f"while kill -0 {pid} 2>/dev/null; do sleep 5; done"
        return [
            "systemd-inhibit",
            "--what=idle",
            "--who=l5",
            "--why=an l5 command is running",
            "--mode=block",
            "sh",
            "-c",
            watcher,
        ]
    return None


@contextlib.contextmanager
def held_awake(
    what: str,
    *,
    pid: int | None = None,
    platform: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
    spawn: Callable[..., subprocess.Popen] = subprocess.Popen,
    execution_state: Callable[[int], int] | None = None,
    system: str | None = None,
) -> Iterator[subprocess.Popen | None]:
    """Hold the machine from idle sleep while the block runs.

    `what` names the command for the one line said where nothing can be held.
    Yields the inhibitor's process, or None where none was started.
    `system` is the system this acts for, defaulting to the running one; on
    Windows the hold is asked of `execution_state`, which defaults to the real
    call and is a parameter so the Windows half runs anywhere. Elsewhere
    `platform`, defaulting to `sys.platform`, tells macOS from Linux.
    """
    pid = os.getpid() if pid is None else pid
    platform = sys.platform if platform is None else platform
    if resolve(system) == WINDOWS:
        with _held_on_windows(what, execution_state) as held:
            yield held
        return
    command = inhibitor_command(pid, platform, which)
    hold: subprocess.Popen | None = None
    if command is None:
        print(
            f"{what}: nothing here holds the machine from idle sleep, so it may "
            f"sleep while this runs.",
            file=sys.stderr,
        )
    else:
        try:
            hold = spawn(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            print(
                f"{what}: {command[0]} could not be started ({error}), so the "
                f"machine may sleep while this runs.",
                file=sys.stderr,
            )
    try:
        yield hold
    finally:
        if hold is not None:
            # An inhibitor that started and then failed — systemd-inhibit that
            # could not reach the system bus, say — held nothing, and its own
            # words went nowhere, so its ending is said here, once, rather than
            # leaving the developer to believe the machine was held.
            ended = hold.poll()
            if ended is not None and ended != 0:
                print(
                    f"{what}: {command[0]} ended with status {ended} before "
                    f"this finished, so the machine may have slept while this "
                    f"ran.",
                    file=sys.stderr,
                )
            else:
                _stop(hold)


@contextlib.contextmanager
def _held_on_windows(
    what: str, execution_state: Callable[[int], int] | None
) -> Iterator[None]:
    """Hold idle sleep off on Windows while the block runs, saying once where it cannot."""
    ask = _windows_execution_state if execution_state is None else execution_state
    try:
        held = bool(ask(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))
    except (OSError, AttributeError, ImportError, ValueError):
        held = False
    if not held:
        print(
            f"{what}: Windows would not hold the machine from idle sleep, so it "
            f"may sleep while this runs.",
            file=sys.stderr,
        )
    try:
        yield None
    finally:
        if held:
            try:
                ask(ES_CONTINUOUS)
            except (OSError, AttributeError, ImportError, ValueError):
                pass


def _stop(hold: subprocess.Popen) -> None:
    """Stop the hold and wait for it, killing it if it lingers."""
    if hold.poll() is not None:
        return
    try:
        hold.terminate()
        hold.wait(timeout=STOP_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        hold.kill()
        hold.wait()
    except OSError:
        pass
