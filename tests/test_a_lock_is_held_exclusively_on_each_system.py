"""The planning lock and the run lock are held exclusively on every system.

Both locks are taken by `exclusive_lock.take`, without waiting: a second taker
is told at once that another process holds the lock, the lock is released
when the descriptor holding it is closed — which a process exiting however it
exits does — and any other failure is reported in words. On macOS and Linux
that is `fcntl.flock`; on Windows, which has no `fcntl`, it is
`msvcrt.locking` on the file's first byte.

The Windows half's decisions are tested on every machine by naming Windows to
the module and giving it a stand-in for `msvcrt` that answers as Windows
does. The lock itself is taken for real on whichever system runs the suite;
tests/test_a_story_is_not_run_twice_at_once.py takes it for real from other
processes, killed and returned, on every system too.
"""
from __future__ import annotations

import errno
import sys
import types
from pathlib import Path

import pytest

import exclusive_lock
from operating_system import WINDOWS

NAME = "the run lock"


class Msvcrt(types.ModuleType):
    """A stand-in for `msvcrt`'s locking, refusing as Windows refuses."""

    LK_NBLCK = 2
    LK_UNLCK = 0

    def __init__(self, refusal: int | None = None):
        super().__init__("msvcrt")
        self.refusal = refusal
        self.calls: list[tuple[int, int, int]] = []

    def locking(self, fileno: int, mode: int, count: int) -> None:
        self.calls.append((fileno, mode, count))
        if mode == self.LK_NBLCK and self.refusal is not None:
            raise OSError(self.refusal, "Permission denied")


@pytest.fixture
def windows_msvcrt(monkeypatch):
    def install(refusal: int | None = None) -> Msvcrt:
        stand_in = Msvcrt(refusal)
        monkeypatch.setitem(sys.modules, "msvcrt", stand_in)
        return stand_in
    return install


def test_on_windows_a_lock_nobody_holds_is_taken_on_its_first_byte(tmp_path, windows_msvcrt):
    msvcrt = windows_msvcrt()
    lock = exclusive_lock.take(tmp_path / "run.lock", NAME, system=WINDOWS)
    try:
        assert lock.handle is not None
        assert not lock.held_elsewhere and lock.problem == ""
        assert msvcrt.calls == [(lock.handle.fileno(), Msvcrt.LK_NBLCK, 1)]
        assert lock.handle.tell() == 0
    finally:
        descriptor = lock.handle.fileno()
        lock.release()
    # Released on the same byte, and the handle closed, which is what lets go.
    assert msvcrt.calls[-1] == (descriptor, Msvcrt.LK_UNLCK, 1)
    assert lock.handle is None


@pytest.mark.parametrize("refusal", [errno.EACCES,
                                     getattr(errno, "EDEADLOCK", errno.EDEADLK)])
def test_on_windows_a_lock_another_process_holds_is_reported_held_at_once(
        tmp_path, windows_msvcrt, refusal):
    windows_msvcrt(refusal)
    path = tmp_path / "run.lock"
    lock = exclusive_lock.take(path, NAME, system=WINDOWS)
    assert lock.held_elsewhere
    assert lock.handle is None
    assert NAME in lock.problem and str(path) in lock.problem


def test_on_windows_any_other_failure_is_reported_in_words_and_decides_nothing(
        tmp_path, windows_msvcrt):
    windows_msvcrt(errno.EBADF)
    path = tmp_path / "run.lock"
    lock = exclusive_lock.take(path, NAME, system=WINDOWS)
    assert not lock.held_elsewhere and lock.handle is None
    assert NAME in lock.problem and str(path) in lock.problem


def test_a_lock_whose_file_cannot_be_opened_is_reported_in_words_on_every_system(
        tmp_path, windows_msvcrt):
    windows_msvcrt()
    path = tmp_path / "no such directory" / "run.lock"
    for system in (WINDOWS, None):
        lock = exclusive_lock.take(path, NAME, system=system)
        assert not lock.held_elsewhere and lock.handle is None
        assert str(path) in lock.problem


def test_a_second_taker_is_refused_at_once_and_takes_it_once_it_is_let_go(tmp_path):
    # The real lock of the system running the suite: two handles on one file,
    # which both systems' locks set against each other.
    path = tmp_path / "planning.lock"
    first = exclusive_lock.take(path, NAME)
    assert first.handle is not None, first.problem
    try:
        second = exclusive_lock.take(path, NAME)
        assert second.held_elsewhere, second.problem
        assert second.handle is None
    finally:
        first.release()
    third = exclusive_lock.take(path, NAME)
    try:
        assert third.handle is not None and not third.held_elsewhere, third.problem
    finally:
        third.release()


def test_a_lock_on_another_file_is_not_held_against_this_one(tmp_path):
    # The control for "refused because held": the same two takes on two files.
    first = exclusive_lock.take(tmp_path / "one.lock", NAME)
    second = exclusive_lock.take(tmp_path / "two.lock", NAME)
    try:
        assert first.handle is not None and second.handle is not None
    finally:
        first.release()
        second.release()
