"""Taking an exclusive lock on a file without waiting for its holder, and looking at one.

The one implementation of both acts in the harness. These locks use it: the
planning lock, which `l5-plan` holds in the planning worktree's own git
directory for as long as its session is open; the run lock, which a run
holds in the repository's common git directory for as long as its process
lives; and the inspection lock, which `l5-inspect` holds in the git directory
of the working tree it inspects for as long as its process lives. On macOS and
Linux each is an `fcntl.flock` lock; on Windows, where `fcntl` does not exist,
each is an `msvcrt.locking` lock on the file's first byte. Either way a second
taker is told that another process holds the lock rather than queuing behind
it, and the lock is released when the descriptor holding it is closed, which
happens when the process exits however it exits — a holder that was killed
releases its lock as surely as one that returned.

`look` answers whether a lock is held, and keeps nothing: it opens the lock's
file for reading, writes nothing and creates nothing, and has let go of
whatever it took before it answers. It has to take the lock to find out, so for
an instant a look is something holding the lock. What keeps that instant from
being read as a holder:

  * `take` tries again, `TAKE_TRIES` times in all with `PAUSE_SECONDS` between
    one try and the next, before it says another process holds the lock. A
    look has let go long before the last of them, and a holder has not;
  * two looks at once do not read each other as a holder. On macOS and Linux a
    look takes the lock shared, which any number of looks can do together and
    which only a holder refuses. Windows' lock has no shared form, so there a
    look tries again as well, `LOOK_TRIES` times in all.

A lock that cannot be taken because another process holds it is the one
failure that means something; any other failure — the file can be opened
neither for appending nor for reading, the filesystem refuses the lock — is
reported in words and decides nothing here. The caller decides what each
costs.
"""

from __future__ import annotations

import errno
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Callable

from operating_system import WINDOWS, resolve

#: The error numbers `msvcrt.locking` answers a lock another process holds
#: with: a locked region is refused as a permission or as a deadlock.
_HELD_ON_WINDOWS = (errno.EACCES, getattr(errno, "EDEADLOCK", errno.EDEADLK))

#: How many times taking a lock is tried before it is said to be held by
#: another process. With `PAUSE_SECONDS` it bounds how long a taker spends
#: finding out, which is the time something only looking has to let go.
TAKE_TRIES = 10

#: How many times a look at a lock is tried on Windows before it answers that
#: the lock is held. Fewer than taking one, because a lock that is held costs
#: every look at it all of them.
LOOK_TRIES = 4

#: How long is waited between one try and the next.
PAUSE_SECONDS = 0.02

#: What a look at a lock answers: a process holds it, none does, or the look
#: cannot say.
HELD = "held"
FREE = "free"
CANNOT_SAY = "cannot say"


@dataclass
class ExclusiveLock:
    """An attempt at an exclusive lock, and the handle that holds it.

    `held_elsewhere` is the one failure that means something: another process
    already holds the lock. Any other failure is in `problem`. The lock is
    released when the handle is closed, which `release` does and which the
    process exiting does too.
    """

    handle: IO | None
    held_elsewhere: bool = False
    problem: str = ""
    system: str | None = None

    def release(self) -> None:
        if self.handle is not None:
            _let_go(self.handle, resolve(self.system))
            self.handle = None


@dataclass(frozen=True)
class Look:
    """What a look at a lock found: `HELD`, `FREE` or `CANNOT_SAY`.

    `problem` says in words why a look cannot say. It is empty where the lock
    has no file, which is a lock nothing has taken yet rather than a lock
    that could not be read.
    """

    answer: str
    problem: str = ""


def take(path: Path, name: str, *, system: str | None = None) -> ExclusiveLock:
    """Take the lock at `path` without waiting for its holder, naming it `name`
    in any problem.

    The file is opened for appending, which makes it where there is none. One
    that is there and that this process may read and not write, as one another
    user left may be, is opened for reading and locked all the same, as a look
    locks it. Nothing is ever written through the handle, and a process that
    went on without the lock would be taken for one that has gone by every
    look that found it free. So only a file that can be opened neither way is
    reported as one that could not be opened, with what opening it for
    appending met.

    Tried `TAKE_TRIES` times, so a look that holds the lock for an instant is
    not mistaken for a holder.
    """
    system = resolve(system)
    try:
        handle = _opened(path)
    except OSError as error:
        return ExclusiveLock(
            None, problem=f"{name} at {path} could not be opened: {error}"
        )
    try:
        held = not _tried(lambda: _lock(handle, system), TAKE_TRIES)
    except (OSError, ImportError) as error:
        handle.close()
        return ExclusiveLock(
            None, problem=f"{name} at {path} could not be taken: {error}",
            system=system,
        )
    if held:
        handle.close()
        return ExclusiveLock(
            None, True, f"{name} at {path} is held by another process", system
        )
    return ExclusiveLock(handle, system=system)


def look(path: Path, name: str, *, system: str | None = None) -> Look:
    """Whether a process holds the lock at `path`, keeping nothing.

    The file is opened for reading and closed before this answers, and one
    that does not exist is not made. `name` is what the lock is called in any
    problem.
    """
    system = resolve(system)
    try:
        handle = open(path, "rb")
    except FileNotFoundError:
        return Look(CANNOT_SAY)
    except OSError as error:
        return Look(CANNOT_SAY, f"{name} at {path} could not be opened: {error}")
    try:
        # One try is enough where looks share the lock: only a holder refuses
        # one. Where they cannot, a refusal may be another look's.
        tries = LOOK_TRIES if system == WINDOWS else 1
        free = _tried(lambda: _lock(handle, system, shared=True), tries)
    except (OSError, ImportError) as error:
        handle.close()
        return Look(CANNOT_SAY, f"{name} at {path} could not be looked at: {error}")
    if not free:
        handle.close()
        return Look(HELD)
    _let_go(handle, system)
    return Look(FREE)


def _opened(path: Path) -> IO:
    """The file at `path`, opened to take its lock: for appending, or for
    reading where the system refuses that. Raises what appending met where it
    can be opened neither way."""
    try:
        return open(path, "a", encoding="utf-8", newline="\n")
    except OSError:
        try:
            return open(path, "rb")
        except OSError:
            pass
        raise


def _tried(lock_once: Callable[[], bool], tries: int) -> bool:
    """Whether `lock_once` took the lock within `tries` tries."""
    for remaining in range(tries - 1, -1, -1):
        if lock_once():
            return True
        if remaining:
            time.sleep(PAUSE_SECONDS)
    return False


def _lock(handle: IO, system: str, *, shared: bool = False) -> bool:
    """Lock `handle` without waiting: True where it was taken, False where
    another process holds it. Any other failure is raised.

    On Windows it is the file's first byte that is locked, as `fcntl.flock`
    would lock the file, and always exclusively, because that lock has no
    shared form.
    """
    if system == WINDOWS:
        import msvcrt

        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno in _HELD_ON_WINDOWS:
                return False
            raise
        return True
    import fcntl

    try:
        fcntl.flock(
            handle, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _let_go(handle: IO, system: str) -> None:
    """Release the lock `handle` holds and close it."""
    if system == WINDOWS:
        try:
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        except (ImportError, OSError, ValueError):
            pass
    handle.close()
