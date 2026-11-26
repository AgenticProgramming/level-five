"""Linking a directory into a tree.

A worktree and a fresh clone hold tracked files and nothing else, so the
build state a target's configured commands name — a virtual environment, say
— is linked into them from the tree it lives in. On macOS and Linux that link
is a symlink, as it always was. On Windows a symlink needs Developer Mode or
an elevated process, so where one cannot be made the directory is linked by a
junction instead, which any user may make.

`link` answers how the directory was linked, or why it could not be, and
raises nothing; the caller reports which. Removing a symlink or a junction
removes the link and never what it points at: `os.unlink` and `rmdir` on the
link remove the link itself, and `shutil.rmtree` does not follow a junction
in any interpreter the harness runs on.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from operating_system import WINDOWS, resolve

#: How a directory was linked.
SYMLINK = "symlink"
JUNCTION = "junction"

#: How long `mklink` is given to answer, where the junction falls back to it.
MKLINK_SECONDS = 30


@dataclass(frozen=True)
class Linked:
    """How `link` linked a directory — `SYMLINK` or `JUNCTION` — or why it could not."""

    how: str = ""
    problem: str = ""


def link(
    target: Path, at: Path, *, system: str | None = None, junction=None
) -> Linked:
    """Link the directory `target` at `at`.

    A symlink first, as on every system. On Windows, where the symlink cannot
    be made, a junction. `junction` is how a junction is made, defaulting to
    the real one; it is a parameter so the choice can be exercised anywhere.
    """
    system = resolve(system)
    try:
        at.symlink_to(target, target_is_directory=True)
        return Linked(SYMLINK)
    except OSError as error:
        if system != WINDOWS:
            return Linked(problem=str(error))
        refused = error
    make = _make_junction if junction is None else junction
    try:
        make(target, at)
    except OSError as error:
        return Linked(problem=(
            f"a symlink could not be made ({refused}) and neither could a "
            f"junction ({error})"))
    return Linked(JUNCTION)


def _make_junction(target: Path, at: Path) -> None:
    """Make a directory junction at `at` pointing at `target`, on Windows."""
    try:
        import _winapi

        _winapi.CreateJunction(str(target), str(at))
        return
    except (ImportError, AttributeError):
        pass
    shell = os.environ.get("COMSPEC") or "cmd.exe"
    try:
        completed = subprocess.run(
            [shell, "/c", "mklink", "/J", str(at), str(target)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=MKLINK_SECONDS,
        )
    except subprocess.SubprocessError as error:
        raise OSError(str(error)) from error
    if completed.returncode != 0:
        raise OSError(" ".join((completed.stderr or completed.stdout).split())
                      or f"mklink exited {completed.returncode}")
