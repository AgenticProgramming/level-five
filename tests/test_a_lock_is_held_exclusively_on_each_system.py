"""The harness's locks are held exclusively on every system, and looked at
without being held.

Every lock is taken by `exclusive_lock.take`, without waiting for its holder: a
second taker is told that another process holds the lock, the lock is released
when the descriptor holding it is closed — which a process exiting however it
exits does — and any other failure is reported in words. A lock whose file this
process may read and not write is taken like any other. On macOS and Linux the
lock is `fcntl.flock`; on Windows, which has no `fcntl`, it is
`msvcrt.locking` on the file's first byte.

`exclusive_lock.look` answers whether a lock is held, free, or cannot be said
to be either, and keeps nothing. For an instant a look is something holding the
lock, so this module catches one in that instant (`caught_looking`) and holds
each side to not reading it as a holder: taking a lock tries again for a
bounded number of times before it says something else holds it, and two looks
at once do not read each other as one. Beside each is a holder that does not
let go, which is said to hold the lock.

The Windows half's decisions are tested on every machine by naming Windows to
the module and giving it a stand-in for `msvcrt` that answers as Windows
does. The lock itself is taken and looked at for real on whichever system runs
the suite; tests/test_a_story_is_not_run_twice_at_once.py takes it for real
from other processes, killed and returned, on every system too.

Nothing here waits: what the module waits between one try and the next is
recorded in its place (`pauses`), and a test says there what has happened by
then.
"""
from __future__ import annotations

import errno
import sys
import types
from pathlib import Path

import pytest

import exclusive_lock
import inspection
import plan_approval
import story_coordinator
from exclusive_lock import CANNOT_SAY, FREE, HELD
from operating_system import WINDOWS

NAME = "the run lock"

#: The errors Windows answers a lock another process holds with.
HELD_ON_WINDOWS = [errno.EACCES, getattr(errno, "EDEADLOCK", errno.EDEADLK)]


class Msvcrt(types.ModuleType):
    """A stand-in for `msvcrt`'s locking, refusing as Windows refuses.

    `refusal` is the error every try at the lock meets, or, where `times` is
    given, the first that many tries, after which the lock is free."""

    LK_NBLCK = 2
    LK_UNLCK = 0

    def __init__(self, refusal: int | None = None, times: int | None = None):
        super().__init__("msvcrt")
        self.refusal = refusal
        self.times = times
        self.calls: list[tuple[int, int, int]] = []

    @property
    def tries(self) -> int:
        return len([mode for _, mode, _ in self.calls if mode == self.LK_NBLCK])

    def locking(self, fileno: int, mode: int, count: int) -> None:
        self.calls.append((fileno, mode, count))
        if mode == self.LK_NBLCK and self.refusal is not None and (
                self.times is None or self.tries <= self.times):
            raise OSError(self.refusal, "Permission denied")


@pytest.fixture
def windows_msvcrt(monkeypatch):
    def install(refusal: int | None = None, times: int | None = None) -> Msvcrt:
        stand_in = Msvcrt(refusal, times)
        monkeypatch.setitem(sys.modules, "msvcrt", stand_in)
        return stand_in
    return install


class Pauses(list):
    """What the module waited between one try and the next, in place of the
    waiting. `then` is called at each, as what happened meanwhile."""

    def __init__(self):
        super().__init__()
        self.then = lambda: None

    def __call__(self, seconds: float) -> None:
        self.append(seconds)
        self.then()


@pytest.fixture
def pauses(monkeypatch) -> Pauses:
    waited = Pauses()
    monkeypatch.setattr(exclusive_lock.time, "sleep", waited)
    return waited


def caught_looking(monkeypatch, path: Path):
    """A look at the lock at `path` caught in the act: made for real, up to
    where it would let go of what it took. What is answered lets it go."""
    held = []
    with monkeypatch.context() as stopped:
        stopped.setattr(exclusive_lock, "_let_go",
                        lambda handle, system: held.append((handle, system)))
        exclusive_lock.look(path, NAME)
    assert held, f"the look at {path} took nothing, so nothing was caught"

    def let_go() -> None:
        while held:
            exclusive_lock._let_go(*held.pop())
    return let_go


def made(path: Path) -> Path:
    """A lock's file, as whatever took the lock last left it."""
    exclusive_lock.take(path, NAME).release()
    assert path.is_file()
    return path


# --------------------------------------------------------------------------
# Taking a lock
# --------------------------------------------------------------------------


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


@pytest.mark.parametrize("refusal", HELD_ON_WINDOWS)
def test_on_windows_a_lock_another_process_holds_is_reported_held_once_every_try_is_refused(
        tmp_path, windows_msvcrt, pauses, refusal):
    msvcrt = windows_msvcrt(refusal)
    path = tmp_path / "run.lock"
    lock = exclusive_lock.take(path, NAME, system=WINDOWS)
    assert lock.held_elsewhere
    assert lock.handle is None
    assert NAME in lock.problem and str(path) in lock.problem
    # Bounded, with a wait between one try and the next and none after the last.
    assert msvcrt.tries == exclusive_lock.TAKE_TRIES
    assert len(pauses) == msvcrt.tries - 1


@pytest.mark.parametrize("refusal", HELD_ON_WINDOWS)
def test_on_windows_a_lock_let_go_before_the_last_try_is_taken(
        tmp_path, windows_msvcrt, pauses, refusal):
    """What a look that had the lock for an instant costs a taker: the tries
    it met, and not the lock."""
    msvcrt = windows_msvcrt(refusal, times=exclusive_lock.TAKE_TRIES - 1)
    lock = exclusive_lock.take(tmp_path / "run.lock", NAME, system=WINDOWS)
    try:
        assert lock.handle is not None, lock.problem
        assert not lock.held_elsewhere and lock.problem == ""
        assert msvcrt.tries == exclusive_lock.TAKE_TRIES > 1
    finally:
        lock.release()


def test_on_windows_any_other_failure_is_reported_in_words_and_decides_nothing(
        tmp_path, windows_msvcrt, pauses):
    msvcrt = windows_msvcrt(errno.EBADF)
    path = tmp_path / "run.lock"
    lock = exclusive_lock.take(path, NAME, system=WINDOWS)
    assert not lock.held_elsewhere and lock.handle is None
    assert NAME in lock.problem and str(path) in lock.problem
    # It says nothing about a holder, so it is not tried again.
    assert msvcrt.tries == 1


def test_a_lock_whose_file_cannot_be_opened_is_reported_in_words_on_every_system(
        tmp_path, windows_msvcrt):
    windows_msvcrt()
    path = tmp_path / "no such directory" / "run.lock"
    for system in (WINDOWS, None):
        lock = exclusive_lock.take(path, NAME, system=system)
        assert not lock.held_elsewhere and lock.handle is None
        assert str(path) in lock.problem


def test_a_second_taker_is_refused_and_takes_it_once_it_is_let_go(tmp_path, pauses):
    # The real lock of the system running the suite: two handles on one file,
    # which both systems' locks set against each other.
    path = tmp_path / "planning.lock"
    first = exclusive_lock.take(path, NAME)
    assert first.handle is not None, first.problem
    try:
        second = exclusive_lock.take(path, NAME)
        assert second.held_elsewhere, second.problem
        assert second.handle is None
        assert len(pauses) == exclusive_lock.TAKE_TRIES - 1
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


# --------------------------------------------------------------------------
# Looking at one
# --------------------------------------------------------------------------


def test_a_look_answers_held_while_it_is_held_and_free_before_and_after(
        tmp_path, pauses):
    """The real lock of the system running the suite, asked before it is
    taken, while it is held and once it is let go."""
    path = made(tmp_path / "run.lock")
    assert exclusive_lock.look(path, NAME) == exclusive_lock.Look(FREE)

    holder = exclusive_lock.take(path, NAME)
    try:
        assert holder.handle is not None, holder.problem
        assert exclusive_lock.look(path, NAME) == exclusive_lock.Look(HELD)
    finally:
        holder.release()

    assert exclusive_lock.look(path, NAME) == exclusive_lock.Look(FREE)


def test_a_look_keeps_nothing_and_changes_nothing(tmp_path, pauses):
    """Once a look at a free lock has answered, the lock is taken at the first
    try, so the look is not holding it, and its file is what it was. The case
    below is the control: a look that has not let go costs a taker tries on
    this same reading."""
    path = made(tmp_path / "run.lock")
    path.write_text("what the lock's file held", encoding="utf-8")
    before = (path.read_bytes(), path.stat().st_mtime_ns, path.stat().st_size)

    assert exclusive_lock.look(path, NAME).answer == FREE

    assert (path.read_bytes(), path.stat().st_mtime_ns,
            path.stat().st_size) == before
    taken = exclusive_lock.take(path, NAME)
    try:
        assert taken.handle is not None, taken.problem
        assert pauses == []
    finally:
        taken.release()


def test_a_look_at_a_lock_with_no_file_cannot_say_and_makes_none(tmp_path):
    path = tmp_path / "run.lock"

    look = exclusive_lock.look(path, NAME)

    # A lock nothing has taken yet is not one that could not be read.
    assert look == exclusive_lock.Look(CANNOT_SAY)
    assert not path.exists()
    # The control: taking the lock makes the file that look did not.
    assert made(path).exists()


def test_a_look_at_a_lock_that_cannot_be_opened_cannot_say_and_says_why(tmp_path):
    path = tmp_path / "run.lock"
    path.mkdir()

    look = exclusive_lock.look(path, NAME)

    assert look.answer == CANNOT_SAY
    assert NAME in look.problem and str(path) in look.problem


#: Each lock the harness holds for as long as a process lives, taken as the
#: command holding it takes it.
TAKERS = {
    "a run's": lambda tree: story_coordinator.take_run_lock(tree, "story-001"),
    "a planning session's": plan_approval.take_planning_lock,
    "an inspection's": inspection.take_inspection_lock,
}


def lock_file(taker, tree: Path) -> Path:
    """Where the lock `taker` takes lives, which taking it leaves the file of."""
    lock = taker(tree)
    assert lock.handle is not None, lock.problem
    path = Path(lock.handle.name)
    lock.release()
    return path


@pytest.mark.parametrize("whose", sorted(TAKERS))
def test_nobody_is_refused_a_lock_because_something_is_looking_at_it(
        target_root, monkeypatch, pauses, whose):
    """A look caught in the act, on the system running the suite, lets go by
    the first time the taker waits, and the lock is taken. The control is a
    look that never lets go: the same taker says something holds the lock, so
    what is caught does stand in the taker's way."""
    taker = TAKERS[whose]
    path = lock_file(taker, target_root)

    never_lets_go = caught_looking(monkeypatch, path)
    try:
        assert taker(target_root).held_elsewhere
        assert pauses
    finally:
        never_lets_go()

    pauses.clear()
    pauses.then = caught_looking(monkeypatch, path)
    lock = taker(target_root)
    try:
        assert lock.handle is not None, lock.problem
        assert not lock.held_elsewhere
        assert pauses
    finally:
        lock.release()


@pytest.mark.parametrize("whose", sorted(TAKERS))
def test_a_lock_whose_file_can_be_read_and_not_written_is_held_like_any_other(
        target_root, pauses, whose):
    """The file another user of a shared checkout left is one this process may
    read and not write. A look can open it, so a taker that went on without
    the lock would be taken for one whose process has gone: it is held, seen
    to be held by a look and by a second taker, and free once it is let go."""
    taker = TAKERS[whose]
    path = lock_file(taker, target_root)
    path.chmod(0o444)
    try:
        with pytest.raises(PermissionError):
            open(path, "a", encoding="utf-8").close()

        lock = taker(target_root)
        try:
            assert lock.handle is not None, lock.problem
            assert not lock.held_elsewhere and lock.problem == ""
            assert exclusive_lock.look(path, NAME) == exclusive_lock.Look(HELD)
            second = taker(target_root)
            assert second.held_elsewhere and second.handle is None, second.problem
        finally:
            lock.release()
        assert exclusive_lock.look(path, NAME) == exclusive_lock.Look(FREE)
    finally:
        # Windows removes no read-only file, so the folder could not be.
        path.chmod(0o644)


def test_two_looks_at_once_do_not_read_each_other_as_a_holder(
        tmp_path, monkeypatch, pauses):
    """One look caught in the act and a second made meanwhile, on the system
    running the suite. Where its lock can be shared the second answers at
    once; on Windows, where it cannot, it answers once the first has let go,
    which here is the first time it waits. The control is a holder in the
    place of the first look, which the same second look reports."""
    path = made(tmp_path / "run.lock")
    first = caught_looking(monkeypatch, path)
    pauses.then = first
    try:
        assert exclusive_lock.look(path, NAME).answer == FREE
    finally:
        first()

    pauses.then = lambda: None
    holder = exclusive_lock.take(path, NAME)
    try:
        assert exclusive_lock.look(path, NAME).answer == HELD
    finally:
        holder.release()


@pytest.mark.parametrize("refusal", HELD_ON_WINDOWS)
def test_on_windows_a_look_tries_again_before_it_says_a_lock_is_held(
        tmp_path, windows_msvcrt, pauses, refusal):
    """Windows' lock has no shared form, so a refusal may be another look's:
    one that has let go by the last try leaves the lock free, and one that
    has not is a holder."""
    path = tmp_path / "run.lock"
    path.touch()

    msvcrt = windows_msvcrt(refusal, times=exclusive_lock.LOOK_TRIES - 1)
    assert exclusive_lock.look(path, NAME, system=WINDOWS).answer == FREE
    assert msvcrt.tries == exclusive_lock.LOOK_TRIES > 1
    # Let go of on the byte it was taken on, so the next taker is not refused.
    assert [call[1:] for call in msvcrt.calls[-2:]] == [
        (Msvcrt.LK_NBLCK, 1), (Msvcrt.LK_UNLCK, 1)]

    held = windows_msvcrt(refusal)
    assert exclusive_lock.look(path, NAME, system=WINDOWS).answer == HELD
    assert held.tries == exclusive_lock.LOOK_TRIES


def test_on_windows_a_look_met_by_any_other_failure_cannot_say_and_says_why(
        tmp_path, windows_msvcrt, pauses):
    windows_msvcrt(errno.EBADF)
    path = tmp_path / "run.lock"
    path.touch()

    look = exclusive_lock.look(path, NAME, system=WINDOWS)

    assert look.answer == CANNOT_SAY
    assert NAME in look.problem and str(path) in look.problem
