"""Taking an exclusive lock on a file without waiting for it.

The one implementation of that act in the harness. Two locks use it: the
planning lock, which `l5-plan` holds in the planning worktree's own git
directory for as long as its session is open, and the run lock, which a run
holds in the repository's common git directory for as long as its process
lives. Both are `fcntl.flock` locks, taken without waiting, so a second taker
is told at once that another process holds it rather than queuing behind it.
A flock is released when the descriptor holding it is closed, which happens
when the process exits however it exits — a holder that was killed releases
its lock as surely as one that returned.

A lock that cannot be taken because another process holds it is the one
failure that means something; any other failure — the file cannot be opened,
the filesystem refuses the lock — is reported in words and decides nothing
here. The caller decides what each costs.
"""

from __future__ import annotations

import fcntl
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO


@dataclass
class ExclusiveLock:
    """An attempt at an exclusive lock, and the handle that holds it.

    `held_elsewhere` is the one failure that means something: another process
    already holds the lock. Any other failure is in `problem`. The lock is
    released when the handle is closed, which `release` does and which the
    process exiting does too.
    """

    handle: TextIO | None
    held_elsewhere: bool = False
    problem: str = ""

    def release(self) -> None:
        if self.handle is not None:
            self.handle.close()
            self.handle = None


def take(path: Path, name: str) -> ExclusiveLock:
    """Take the lock at `path` without waiting, naming it `name` in any problem."""
    try:
        handle = open(path, "a", encoding="utf-8")
    except OSError as error:
        return ExclusiveLock(
            None, problem=f"{name} at {path} could not be opened: {error}"
        )
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return ExclusiveLock(
            None, True, f"{name} at {path} is held by another process"
        )
    except OSError as error:
        handle.close()
        return ExclusiveLock(
            None, problem=f"{name} at {path} could not be taken: {error}"
        )
    return ExclusiveLock(handle)
