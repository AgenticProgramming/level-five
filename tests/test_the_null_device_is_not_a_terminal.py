"""The null device is not a terminal on any system, and a console still is.

Windows' C runtime answers that any character device is a terminal, the null
device included, so `l5-plan` and `l5-run` with their input from the null
device showed a menu nobody could answer and then read the end of it.
`terminal_input.is_terminal` asks Windows what the handle is: a character
device with no console mode is not a terminal. A stream with no descriptor,
and one whose handle is a disk file — which the suite's stand-in terminal
reads its replies from — keep their own answer. On macOS and Linux the answer
is the stream's own `isatty`. `plan_run_offer.can_prompt`, which decides
whether the harness may ask anything, asks it.

The decision is tested on every system by naming the system to the module,
with a stand-in for the handle probe; a child whose input is the null device
answers for itself on whichever system runs the suite.
"""
from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

import operating_system
import plan_run_offer
import terminal_input
from operating_system import POSIX, WINDOWS

ORCHESTRATION = Path(__file__).resolve().parents[1] / "orchestration"

#: A descriptor the stand-in streams answer with. Nothing reads it.
DESCRIPTOR = 7


class Stream:
    """A stream answering `isatty` as told, with a descriptor or none."""

    def __init__(self, isatty: bool = True, descriptor: int | None = DESCRIPTOR):
        self._isatty, self._descriptor = isatty, descriptor

    def isatty(self) -> bool:
        return self._isatty

    def fileno(self) -> int:
        if self._descriptor is None:
            raise io.UnsupportedOperation("fileno")
        return self._descriptor


def probing(kind: str):
    """A stand-in for the handle probe answering `kind`, recording what it was asked."""
    asked: list[int] = []

    def probe(descriptor: int) -> str:
        asked.append(descriptor)
        return kind

    probe.asked = asked
    return probe


#: What Windows says each handle is, and whether a stream on it is a terminal.
ON_WINDOWS = {
    "a console": (terminal_input.CONSOLE, True),
    "the null device, a character device with no console": (
        terminal_input.CHARACTER_DEVICE, False),
    "a disk file, as the suite's stand-in terminal reads": (
        terminal_input.OTHER_HANDLE, True),
}


@pytest.mark.parametrize("handle", sorted(ON_WINDOWS))
def test_on_windows_a_stream_is_a_terminal_by_what_its_handle_is(handle):
    kind, answer = ON_WINDOWS[handle]
    probe = probing(kind)
    assert terminal_input.is_terminal(Stream(), system=WINDOWS, probe=probe) is answer
    assert probe.asked == [DESCRIPTOR]


def test_on_windows_a_stream_with_no_descriptor_keeps_its_own_answer():
    probe = probing(terminal_input.CHARACTER_DEVICE)
    assert terminal_input.is_terminal(Stream(descriptor=None), system=WINDOWS,
                                      probe=probe) is True
    assert probe.asked == []


def test_on_windows_a_stream_that_says_it_is_no_terminal_is_none():
    probe = probing(terminal_input.CONSOLE)
    assert terminal_input.is_terminal(Stream(isatty=False), system=WINDOWS,
                                      probe=probe) is False


@pytest.mark.parametrize("isatty", [True, False])
def test_on_posix_a_stream_is_a_terminal_where_it_says_it_is(isatty):
    probe = probing(terminal_input.CHARACTER_DEVICE)
    assert terminal_input.is_terminal(Stream(isatty), system=POSIX,
                                      probe=probe) is isatty
    assert probe.asked == []


class Closed:
    def isatty(self):
        raise ValueError("I/O operation on closed file")


@pytest.mark.parametrize("system", operating_system.SYSTEMS)
def test_a_closed_stream_and_one_that_cannot_say_are_no_terminal(system):
    assert terminal_input.is_terminal(Closed(), system=system) is False
    assert terminal_input.is_terminal(object(), system=system) is False


@pytest.mark.parametrize("kind, answer", [(terminal_input.CHARACTER_DEVICE, False),
                                          (terminal_input.CONSOLE, True)])
def test_the_harness_asks_nothing_of_the_null_device_on_windows(monkeypatch, kind, answer):
    # can_prompt asks is_terminal for the system it runs on, here Windows,
    # where no process is a background job.
    monkeypatch.setattr(operating_system, "running", lambda: WINDOWS)
    monkeypatch.setattr(terminal_input, "handle_kind", probing(kind))
    assert plan_run_offer.can_prompt(Stream()) is answer


def test_a_child_whose_input_is_the_null_device_says_it_is_no_terminal():
    # On Windows this is the real null device, which the C runtime calls a
    # terminal; on macOS and Linux it is /dev/null, which no system calls one.
    answered = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); import terminal_input; "
         "print(terminal_input.is_terminal(sys.stdin))", str(ORCHESTRATION)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding="utf-8", check=True)
    assert answered.stdout.strip() == str(False)


def test_the_null_device_is_no_terminal_to_this_process_either():
    with open(os.devnull, encoding="utf-8") as null:
        assert terminal_input.is_terminal(null) is False
        assert plan_run_offer.can_prompt(null) is False
