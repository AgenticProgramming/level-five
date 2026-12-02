"""A whole-file write, a kept previous version and a put-back that Windows
refuses because another program has the file open are tried again for a
bounded time before the failure is raised as it was met.

On Windows a virus scanner, an indexer or an editor holding a file open makes
a replace, a link or an unlink of it fail with a sharing violation that clears
a moment later. `atomic_write` therefore tries each again on Windows, for at
most `RETRY_SECONDS`, and then raises the refusal it met; any other failure is
raised at once. On macOS and Linux each is made once, as it always was.

The retry is tested on every machine by naming the system to it and handing it
a clock that only the test moves, and the writes that use it by telling the
layer it is on Windows. On Windows a file really held open is replaced.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

import atomic_write
import conftest
import operating_system
from operating_system import POSIX, WINDOWS

#: The Windows error a file another program holds open is refused with.
SHARING_VIOLATION = 32


class HeldOpen(PermissionError):
    """A refusal as Windows gives it for a file another program has open."""

    winerror = SHARING_VIOLATION


class NotHeld(PermissionError):
    """A refusal Windows gives for another reason: a privilege not held."""

    winerror = 1314


class Refusing:
    """An operation refused `times` times with `error`, then made."""

    def __init__(self, times: int, error: type[OSError] = HeldOpen):
        self.times, self.error, self.calls = times, error, 0

    def __call__(self, *arguments):
        self.calls += 1
        if self.calls <= self.times:
            raise self.error(13, "The process cannot access the file")
        return "made"


class Clock:
    """A clock only the pauses between attempts move."""

    def __init__(self):
        self.now = 0.0
        self.paused: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.paused.append(seconds)
        self.now += seconds


def test_on_windows_a_refusal_while_the_file_is_held_is_tried_again_until_made():
    clock, operation = Clock(), Refusing(times=3)
    made = atomic_write.retried(operation, "a", "b", system=WINDOWS,
                                sleep=clock.sleep, clock=clock)
    assert made == "made" and operation.calls == 4
    assert clock.paused == [atomic_write.RETRY_PAUSE_SECONDS] * 3


def test_on_windows_a_file_held_past_the_bound_is_raised_as_it_was_met():
    clock, operation = Clock(), Refusing(times=10 ** 6)
    with pytest.raises(HeldOpen):
        atomic_write.retried(operation, system=WINDOWS, sleep=clock.sleep, clock=clock)
    # Bounded: no pause begins once the bound has passed.
    assert clock.now <= atomic_write.RETRY_SECONDS + atomic_write.RETRY_PAUSE_SECONDS
    assert clock.now >= atomic_write.RETRY_SECONDS
    assert operation.calls == len(clock.paused) + 1


#: The failures other than a held file: a refusal carrying a Windows error
#: number that says something else, a refusal carrying no Windows error number
#: at all — which no real refusal of a replace, a link or an unlink on Windows
#: is, so it is not another program holding the file — and two failures that
#: are not refusals.
NOT_HELD_OPEN = [NotHeld, PermissionError, FileNotFoundError, IsADirectoryError]


@pytest.mark.parametrize("error", NOT_HELD_OPEN)
def test_on_windows_any_other_failure_is_raised_at_once(error):
    clock, operation = Clock(), Refusing(times=1, error=error)
    with pytest.raises(error):
        atomic_write.retried(operation, system=WINDOWS, sleep=clock.sleep, clock=clock)
    assert operation.calls == 1 and clock.paused == []


def test_on_posix_each_operation_is_made_once_as_it_always_was():
    clock, operation = Clock(), Refusing(times=1)
    with pytest.raises(HeldOpen):
        atomic_write.retried(operation, system=POSIX, sleep=clock.sleep, clock=clock)
    assert operation.calls == 1 and clock.paused == []


# --------------------------------------------------------------------------
# The writes that go through the retry, with the layer told it is on Windows.
# --------------------------------------------------------------------------


@pytest.fixture
def on_windows(monkeypatch):
    monkeypatch.setattr(operating_system, "running", lambda: WINDOWS)


def refused_twice(monkeypatch, name: str) -> Refusing:
    real = getattr(os, name)
    refusing = Refusing(times=2)

    def operation(*arguments):
        if refusing(*arguments) == "made":
            return real(*arguments)

    monkeypatch.setattr(os, name, operation)
    return refusing


def test_on_windows_a_whole_file_write_lands_once_the_file_is_let_go(
        tmp_path, monkeypatch, on_windows):
    record = tmp_path / "state.json"
    record.write_text('{"old": true}\n', encoding="utf-8")
    refusing = refused_twice(monkeypatch, "replace")
    atomic_write.write_json(record, {"new": True})
    assert refusing.calls == 3
    assert record.read_text(encoding="utf-8") == '{\n  "new": true\n}\n'
    assert [path.name for path in tmp_path.iterdir()] == [record.name]


def test_on_windows_a_kept_version_and_a_put_back_land_once_the_file_is_let_go(
        tmp_path, monkeypatch, on_windows):
    record, kept = tmp_path / "state.json", tmp_path / "state.json.kept"
    record.write_text("first\n", encoding="utf-8")
    links = refused_twice(monkeypatch, "link")
    atomic_write.keep_previous(record, kept)
    assert links.calls == 3
    assert kept.read_text(encoding="utf-8") == "first\n"
    atomic_write.write_text(record, "second\n")
    replaces = refused_twice(monkeypatch, "replace")
    atomic_write.put_back(kept, record)
    assert replaces.calls == 3
    assert record.read_text(encoding="utf-8") == "first\n"
    assert not kept.exists()


def test_on_posix_a_refused_whole_file_write_is_raised_at_once_leaving_the_old_record(
        tmp_path, monkeypatch):
    # The control for the retry: the same refusal on POSIX is raised from the
    # first attempt, and the record that was there is left as it was.
    monkeypatch.setattr(operating_system, "running", lambda: POSIX)
    record = tmp_path / "state.json"
    record.write_text('{"old": true}\n', encoding="utf-8")
    refusing = refused_twice(monkeypatch, "replace")
    with pytest.raises(HeldOpen):
        atomic_write.write_json(record, {"new": True})
    assert refusing.calls == 1
    assert record.read_text(encoding="utf-8") == '{"old": true}\n'
    assert [path.name for path in tmp_path.iterdir()] == [record.name]


@conftest.windows_only("a replace Windows refuses while another handle holds the file")
def test_on_windows_a_record_another_handle_holds_open_is_replaced_once_it_lets_go(
        tmp_path, monkeypatch):
    record = tmp_path / "state.json"
    record.write_text("old\n", encoding="utf-8")
    holder = open(record, encoding="utf-8")
    real = os.replace
    refusals = []

    def replace(source, destination):
        try:
            return real(source, destination)
        except PermissionError as error:
            # The real refusal, met once; the holder then lets go, as a
            # scanner does a moment later.
            refusals.append(getattr(error, "winerror", None))
            holder.close()
            raise

    monkeypatch.setattr(os, "replace", replace)
    try:
        atomic_write.write_text(record, "new\n")
    finally:
        holder.close()
    assert refusals, "Windows did not refuse a replace of a file held open"
    assert record.read_text(encoding="utf-8") == "new\n"
