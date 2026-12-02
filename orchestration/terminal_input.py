"""Reading the developer's keyboard: keys, timed answers, and what to discard.

Two things in the harness read a terminal below the level of a line of input.
The story list `l5-run` shows when given no story reads single keys, arrow
keys included, without echo. The question a usage limit puts reads one line
within a stated number of seconds, after discarding whatever was typed before
it appeared. Everything that asks a person anything also asks first whether
this process is a background job on its terminal, where a read would have the
shell stop it.

On macOS and Linux all of that is `termios`, `tty`, `select` and
`os.tcgetpgrp`, and that half is the code `story_picker`, `usage_limit_question`
and `plan_run_offer` each carried, moved here unchanged. On Windows it is
`msvcrt`: a key is read with `getwch`, an arrow key arriving as a prefix
character followed by its scan code, which `decode_windows_key` turns into
the same sequences the POSIX half reads; a timed answer polls `kbhit`; typed-
ahead keys are drained with `kbhit` and `getwch`; and a Windows process is
never a background job in the POSIX sense, so the check answers no. A timed
answer ends at its bound whether or not a line has been begun, and a line
begun is kept for the next timed read, as a POSIX terminal keeps it in its
buffer, until discarding typed-ahead keys throws it away as `tcflush` does.
While the list reads keys the console is asked to interpret VT escape
sequences, so it redraws correctly in the classic console as well as in
Windows Terminal, and the console's output mode is put back as it was found
on every exit; where VT output cannot be had, output is plain.

Every function takes the system it acts for, defaulting to the running one,
so the decisions here — which half runs, how a Windows key decodes — can be
exercised on any system by naming Windows.
"""
from __future__ import annotations

import contextlib
import os
import time
from collections.abc import Iterator
from typing import TextIO

from operating_system import WINDOWS, resolve

#: The sequences a key reads as, on every system.
UP = "\x1b[A"
DOWN = "\x1b[B"
ESCAPE = "\x1b"
ENTER = ("\r", "\n")
INTERRUPT = "\x03"

#: How long, in seconds, a lone escape byte waits for the rest of an arrow
#: key's sequence before it is read as Escape. A bound on reading one key, not
#: on anything the machine does.
SEQUENCE_WAIT_SECONDS = 0.05

#: How often, in seconds, a timed read on Windows looks for a key.
WINDOWS_POLL_SECONDS = 0.05

#: The characters a Windows console key read opens with when the key is a
#: special one, such as an arrow, and the scan codes that follow them.
WINDOWS_PREFIXES = ("\x00", "\xe0")
WINDOWS_SCAN_CODES = {"H": UP, "P": DOWN}

#: The console mode flag that turns on VT escape-sequence processing.
ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
_STD_OUTPUT_HANDLE = -11


#: What `handle_kind` answers for a Windows descriptor: a console, a character
#: device that is not one (the null device, a serial port), or anything else —
#: a disk file, a pipe, or a handle whose kind could not be read.
CONSOLE = "console"
CHARACTER_DEVICE = "character device"
OTHER_HANDLE = "other"

_FILE_TYPE_CHAR = 0x0002


def handle_kind(descriptor: int) -> str:
    """Which of CONSOLE, CHARACTER_DEVICE or OTHER_HANDLE `descriptor`'s handle is.

    Windows only: it reads the handle's file type, and for a character device
    whether it has a console mode, which only a console has. Anything it cannot
    read answers OTHER_HANDLE. Never raises.
    """
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        handle = wintypes.HANDLE(msvcrt.get_osfhandle(descriptor))
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if kernel32.GetFileType(handle) != _FILE_TYPE_CHAR:
            return OTHER_HANDLE
        mode = wintypes.DWORD()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return CONSOLE
        return CHARACTER_DEVICE
    except (ImportError, AttributeError, OSError, ValueError):
        return OTHER_HANDLE


def is_terminal(stream: TextIO, *, system: str | None = None,
                probe=None) -> bool:
    """Whether `stream` is a terminal, answered the same way on every system.

    On macOS and Linux it is the stream's own `isatty`. On Windows the C
    runtime's `isatty` answers yes for any character device, the null device
    included, so a descriptor whose handle is a character device with no
    console mode is not a terminal there. A stream with no descriptor, and one
    whose handle is not a character device — a disk file, which is what the
    suite's stand-in terminal reads from — keeps its own answer. `probe` stands
    in for `handle_kind`. A stream that cannot answer, or a closed one, is not a
    terminal. Never raises.
    """
    isatty = getattr(stream, "isatty", None)
    if not callable(isatty):
        return False
    try:
        answer = bool(isatty())
    except ValueError:
        # A closed stream raises rather than answering. It is not a terminal.
        return False
    if not answer or resolve(system) != WINDOWS:
        return answer
    try:
        descriptor = stream.fileno()
    except (AttributeError, OSError, ValueError):
        return answer
    return (probe or handle_kind)(descriptor) != CHARACTER_DEVICE


def in_the_background(stream: TextIO, *, system: str | None = None) -> bool:
    """Whether `stream`'s terminal positively has another foreground group.

    Answers False wherever that cannot be determined, so a caller falls back on
    the terminal answer alone. A Windows process is never a background job in
    that sense, so on Windows it answers False.
    """
    if resolve(system) == WINDOWS:
        return False
    try:
        foreground = os.tcgetpgrp(stream.fileno())
        own = os.getpgrp()
    except (AttributeError, OSError, ValueError):
        return False
    return foreground != own


def discard_typed_ahead(stream: TextIO, *, system: str | None = None) -> None:
    """Throw away whatever was typed on `stream` before now. Never raises.

    On Windows that is the line a timed read had begun as well as the keys
    still waiting in the console, as `tcflush` discards both on POSIX.
    """
    if resolve(system) == WINDOWS:
        _begun_windows_line.clear()
        try:
            import msvcrt

            while msvcrt.kbhit():
                msvcrt.getwch()
        except (ImportError, OSError):
            pass
        return
    try:
        import termios

        termios.tcflush(stream.fileno(), termios.TCIFLUSH)
    except (ImportError, AttributeError, OSError, ValueError):
        pass


def timed_line(
    stream: TextIO, seconds: float, *, system: str | None = None
) -> str | None:
    """One line from `stream` within `seconds`, or None where none came.

    Raises `EOFError` at the end of input.
    """
    if resolve(system) == WINDOWS:
        return _timed_line_windows(seconds)
    import select

    descriptor = stream.fileno()
    ready, _, _ = select.select([descriptor], [], [], max(0.0, seconds))
    if not ready:
        return None
    data = os.read(descriptor, 4096)
    if not data:
        raise EOFError
    return data.decode("utf-8", errors="replace")


#: The line a timed read on Windows has begun and not yet seen ended, kept for
#: the next timed read as a POSIX terminal keeps a line being typed in its
#: buffer. `discard_typed_ahead` empties it, as `tcflush` empties that buffer.
_begun_windows_line: list[str] = []


def _timed_line_windows(seconds: float) -> str | None:
    """One line from the console within `seconds`, or None at the bound.

    Every key already waiting is read before the bound is looked at, so a key
    typed in time is never lost; but a line begun does not hold the read past
    its bound. What was typed of it is kept for the next timed read, which
    continues it, so an answer half typed when the bound passed is neither
    lost nor allowed to keep an unattended run waiting.
    """
    import msvcrt

    deadline = time.monotonic() + max(0.0, seconds)
    typed = _begun_windows_line
    while True:
        while msvcrt.kbhit():
            character = msvcrt.getwche()
            if character == INTERRUPT:
                typed.clear()
                raise KeyboardInterrupt
            if character == "\x1a":
                typed.clear()
                raise EOFError
            if character in ENTER:
                line = "".join(typed) + "\n"
                typed.clear()
                return line
            if character == "\b":
                if typed:
                    typed.pop()
                continue
            typed.append(character)
        if time.monotonic() >= deadline:
            return None
        time.sleep(WINDOWS_POLL_SECONDS)


def decode_windows_key(first: str, following: str = "") -> str:
    """The key a Windows console read reads as, in the POSIX sequences.

    `first` is what `getwch` answered; `following` is the second read, which a
    special key's prefix announces. An arrow decodes to `UP` or `DOWN`, and
    any other special key — left, right, Home, a function key — to the prefix
    and its scan code as read, a value no reader acts on, so a list ignores it
    as it ignores such a key's whole sequence on POSIX. It is never the empty
    string, which a reader takes for the end of input. Every other key decodes
    to itself.
    """
    if first in WINDOWS_PREFIXES:
        return WINDOWS_SCAN_CODES.get(following, first + following)
    return first


def read_key(fd: int, *, system: str | None = None) -> str:
    """One key: a whole arrow sequence, or a single character.

    Ctrl-C raises `KeyboardInterrupt` on Windows, where the console delivers it
    as a character to a reader of single keys; on POSIX it arrives as the
    signal it always did.
    """
    if resolve(system) == WINDOWS:
        import msvcrt

        first = msvcrt.getwch()
        if first == INTERRUPT:
            raise KeyboardInterrupt
        following = msvcrt.getwch() if first in WINDOWS_PREFIXES else ""
        return decode_windows_key(first, following)
    import select

    first = os.read(fd, 1).decode("utf-8", "replace")
    if first != ESCAPE:
        return first
    sequence = first
    while select.select([fd], [], [], SEQUENCE_WAIT_SECONDS)[0]:
        sequence += os.read(fd, 1).decode("utf-8", "replace")
        if len(sequence) >= 3:
            break
    return sequence


@contextlib.contextmanager
def keys(stream: TextIO, *, system: str | None = None) -> Iterator[int]:
    """Read single keys from `stream` while the block runs, and put the terminal back.

    Yields the descriptor `read_key` reads. On POSIX the terminal is put in
    cbreak mode with TCSADRAIN rather than cbreak's default TCSAFLUSH, so a key
    typed before the block began is read rather than discarded, and its saved
    settings are restored with TCSADRAIN on every exit. On Windows the console
    already reads single keys through `msvcrt`, so the one thing changed is the
    VT output `enable_vt_output` turns on; the output mode it found is
    recorded first and set back on every exit where the block changed it. A
    console's mode belongs to the console window rather than to this process,
    so a mode left changed would outlive the process in the developer's shell.
    Where the console already read VT sequences, or refused them, nothing was
    changed and nothing is set back.
    """
    if resolve(system) == WINDOWS:
        found = console_output_mode(system=WINDOWS)
        enabled = enable_vt_output(system=WINDOWS)
        changed = (enabled and found is not None
                   and not found & ENABLE_VIRTUAL_TERMINAL_PROCESSING)
        try:
            yield -1
        finally:
            if changed:
                set_console_output_mode(found, system=WINDOWS)
        return
    import termios
    import tty

    fd = stream.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSADRAIN)
        yield fd
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def _console_output():
    """kernel32 and the console's standard output handle, or None where there is none."""
    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        return kernel32, kernel32.GetStdHandle(_STD_OUTPUT_HANDLE)
    except (ImportError, AttributeError, OSError, ValueError):
        return None


def console_output_mode(*, system: str | None = None) -> int | None:
    """The console's output mode as it stands, or None where it cannot be read.

    On POSIX there is no console mode to read, and it answers None.
    """
    if resolve(system) != WINDOWS:
        return None
    console = _console_output()
    if console is None:
        return None
    kernel32, handle = console
    try:
        import ctypes
        from ctypes import wintypes

        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return None
        return mode.value
    except (ImportError, AttributeError, OSError, ValueError):
        return None


def set_console_output_mode(mode: int, *, system: str | None = None) -> bool:
    """Set the console's output mode to `mode`, answering whether it was. Never raises."""
    if resolve(system) != WINDOWS:
        return False
    console = _console_output()
    if console is None:
        return False
    kernel32, handle = console
    try:
        return bool(kernel32.SetConsoleMode(handle, mode))
    except (AttributeError, OSError, ValueError):
        return False


def enable_vt_output(*, system: str | None = None) -> bool:
    """Ask the console to interpret VT escape sequences, answering whether it does.

    On POSIX a terminal always does. On Windows the console's mode is read and
    the processing flag set; a console that refuses it, or a stream that is not
    a console, answers False and output stays plain.
    """
    if resolve(system) != WINDOWS:
        return True
    mode = console_output_mode(system=WINDOWS)
    if mode is None:
        return False
    if mode & ENABLE_VIRTUAL_TERMINAL_PROCESSING:
        return True
    return set_console_output_mode(
        mode | ENABLE_VIRTUAL_TERMINAL_PROCESSING, system=WINDOWS)
