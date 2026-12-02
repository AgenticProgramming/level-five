"""A configured interpreter path that is rooted names no directory inside the
tree, on every system.

The clone a suite runs in is given the target's gitignored interpreter
directories — `.venv` for `.venv/bin/python` — by the first part of each
relative interpreter path. On Windows a path such as `\\Python310\\python.exe`
is rooted but has no drive, so it is not absolute there, and the backslash it
opens with was taken for a directory inside the tree. A rooted path names a
place outside the tree whether or not it carries a drive, so no part of it is
taken. The rooted path below is written with the running system's separator,
which is the Windows case on Windows.
"""
from __future__ import annotations

import os

import worktrees

#: An interpreter's path beneath a top-level directory.
INTERPRETER = os.path.join("Python310", "python.exe")


def test_a_rooted_interpreter_path_names_no_directory_inside_the_tree():
    assert worktrees.interpreter_roots([os.sep + INTERPRETER]) == []
    # The control for that absence: the same path written relative to the
    # tree does name the directory it opens with.
    assert worktrees.interpreter_roots([INTERPRETER]) == ["Python310"]
