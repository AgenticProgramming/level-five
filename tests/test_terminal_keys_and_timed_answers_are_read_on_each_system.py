"""The story list reads its keys, and the usage-limit question its answer, on
every system.

On macOS and Linux both read the terminal through `termios`, `tty` and
`select`, as they always did. On Windows they read the console through
`msvcrt`: a key arrives from `getwch`, an arrow as a prefix character and a
scan code, which the terminal module decodes into the same sequences the POSIX
half reads; a timed answer polls `kbhit`; keys typed before a question are
drained; Ctrl-C arrives as a character and stops the list as an interrupt;
the console is asked to interpret the escape sequences the list redraws with,
and output stays plain where it will not; and a Windows process is never a
background job, so the check answers no.

Every case but one runs on every machine: Windows is named to the module, or
the layer is told it is on Windows, and `msvcrt` is a stand-in that delivers
the keys a console would. The one that does not calls Windows' own console,
through the real `msvcrt` and `kernel32`, and runs on Windows only.
"""
from __future__ import annotations

import ctypes
import io
import sys
import types

import pytest

import conftest
import operating_system
import run_status
import story_picker
import terminal_input
import usage_limit_question
from operating_system import POSIX, WINDOWS

#: The scan codes a Windows console reads the arrow keys as, after a prefix.
UP_CODE, DOWN_CODE, LEFT_CODE, RIGHT_CODE = "H", "P", "K", "M"


try:
    import msvcrt as _WINDOWS_MSVCRT
except ImportError:
    _WINDOWS_MSVCRT = None


class Console(types.ModuleType):
    """A stand-in for `msvcrt`, delivering keys a console would.

    `ahead` is what was typed before a question appeared, `typed` what is
    typed after. `kbhit` answers no once between the two, which is the moment
    the question appears and drains what came before.
    """

    def __init__(self, typed: str = "", ahead: str = ""):
        super().__init__("msvcrt")
        self.ahead, self.typed = list(ahead), list(typed)
        self.between = bool(ahead)
        self.echoed: list[str] = []

    def kbhit(self) -> bool:
        if self.ahead:
            return True
        if self.between:
            self.between = False
            return False
        return bool(self.typed)

    def _next(self) -> str:
        return (self.ahead or self.typed).pop(0)

    def getwch(self) -> str:
        return self._next()

    def getwche(self) -> str:
        character = self._next()
        self.echoed.append(character)
        return character

    def __getattr__(self, name: str):
        """What a console does not deliver is the real module's, where there
        is one: on Windows a run's lock is taken through `msvcrt.locking`
        while the console stands in for the developer's keyboard."""
        if _WINDOWS_MSVCRT is None:
            raise AttributeError(name)
        return getattr(_WINDOWS_MSVCRT, name)


@pytest.fixture
def console(monkeypatch):
    # Each test starts with no line begun by an earlier one's unfinished read.
    monkeypatch.setattr(terminal_input, "_begun_windows_line", [])

    def install(typed: str = "", ahead: str = "") -> Console:
        stand_in = Console(typed, ahead)
        monkeypatch.setitem(sys.modules, "msvcrt", stand_in)
        return stand_in
    return install


@pytest.fixture
def on_windows(monkeypatch):
    """The layer told it is on Windows, so callers naming no system act for it."""
    monkeypatch.setattr(operating_system, "running", lambda: WINDOWS)
    # The console mode call is Windows' own; its outcome here is tested below.
    monkeypatch.setattr(terminal_input, "enable_vt_output", lambda **_: False)


# --------------------------------------------------------------------------
# Keys.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("prefix", terminal_input.WINDOWS_PREFIXES)
def test_a_windows_arrow_decodes_to_the_sequence_the_posix_half_reads(prefix):
    assert terminal_input.decode_windows_key(prefix, UP_CODE) == terminal_input.UP
    assert terminal_input.decode_windows_key(prefix, DOWN_CODE) == terminal_input.DOWN


@pytest.mark.parametrize("key", ["a", "\r", "\x1b", " "])
def test_an_ordinary_windows_key_reads_as_itself(key):
    assert terminal_input.decode_windows_key(key) == key


@pytest.mark.parametrize("typed,read", [
    ("\xe0" + UP_CODE, terminal_input.UP),
    ("\x00" + DOWN_CODE, terminal_input.DOWN),
    ("\r", "\r"),
    ("\x1b", terminal_input.ESCAPE),
])
def test_one_windows_key_is_read_whole(console, typed, read):
    stand_in = console(typed)
    assert terminal_input.read_key(-1, system=WINDOWS) == read
    assert stand_in.typed == []


def test_ctrl_c_on_windows_is_an_interrupt(console):
    console(terminal_input.INTERRUPT)
    with pytest.raises(KeyboardInterrupt):
        terminal_input.read_key(-1, system=WINDOWS)


ROWS = [run_status.Row(f"story-90{index}", "waiting") for index in range(3)]


def picked() -> story_picker.Choice:
    """The story chosen from `ROWS` by whatever keys the console stand-in holds."""
    return story_picker.pick(ROWS, stdin=io.StringIO(), stdout=io.StringIO())


def test_the_story_list_on_windows_moves_with_the_arrows_and_runs_on_enter(
        console, on_windows):
    down, up = "\xe0" + DOWN_CODE, "\xe0" + UP_CODE
    console(down + down + up + "\r")
    assert picked() == story_picker.Choice(ROWS[1].story_id)


def test_the_story_list_on_windows_leaves_on_escape_and_stops_on_ctrl_c(
        console, on_windows):
    console("\x1b")
    assert picked() == story_picker.Choice()
    console(terminal_input.INTERRUPT)
    assert picked() == story_picker.Choice(interrupted=True)


def test_an_arrow_the_list_does_not_use_leaves_the_list_open_on_windows(
        console, on_windows):
    # Left and right move nothing in a list, as on POSIX, where they arrive as
    # whole sequences the list ignores; the list stays open for the next key.
    down = "\xe0" + DOWN_CODE
    console("\xe0" + LEFT_CODE + down + "\xe0" + RIGHT_CODE + "\r")
    assert picked() == story_picker.Choice(ROWS[1].story_id)


def test_the_list_redraws_with_the_sequences_the_console_is_asked_to_read(
        console, monkeypatch):
    monkeypatch.setattr(operating_system, "running", lambda: WINDOWS)
    asked = []
    monkeypatch.setattr(terminal_input, "enable_vt_output",
                        lambda **options: asked.append(options) or True)
    console("\xe0" + DOWN_CODE + "\r")
    drawn = io.StringIO()
    story_picker.pick(ROWS, stdin=io.StringIO(), stdout=drawn)
    assert asked == [{"system": WINDOWS}]
    assert "\x1b[" in drawn.getvalue()


def test_on_windows_the_terminal_is_left_as_it_was_found(kernel32):
    # The console's output mode is the one thing the list changes on Windows:
    # VT output is turned on while keys are read, and the mode found is set
    # back on every exit, a raised one included.
    for raised in (False, True):
        kernel = kernel32(Kernel32(mode=0x3))
        try:
            with terminal_input.keys(io.StringIO(), system=WINDOWS) as descriptor:
                assert descriptor == -1
                assert kernel.set_to == 0x3 | VT
                if raised:
                    raise KeyboardInterrupt
        except KeyboardInterrupt:
            assert raised
        assert kernel.set_to == 0x3


def test_on_windows_a_console_mode_the_list_did_not_change_is_not_set_again(kernel32):
    # Already reading VT sequences, or refusing them: nothing was changed, so
    # nothing is set back.
    already = kernel32(Kernel32(mode=0x3 | VT))
    with terminal_input.keys(io.StringIO(), system=WINDOWS):
        pass
    assert already.set_to is None
    refusing = kernel32(Kernel32(mode=0x3, accepts=False))
    with terminal_input.keys(io.StringIO(), system=WINDOWS):
        pass
    assert refusing.set_to == 0x3 | VT


# --------------------------------------------------------------------------
# The console's output mode.
# --------------------------------------------------------------------------

class Kernel32:
    """A stand-in for kernel32's console-mode calls."""

    def __init__(self, mode: int | None, accepts: bool = True):
        self.mode, self.accepts, self.set_to = mode, accepts, None

    def GetStdHandle(self, which):  # noqa: N802 - the Windows name
        return 7

    def GetConsoleMode(self, handle, reference):  # noqa: N802 - the Windows name
        if self.mode is None:
            return 0
        reference._obj.value = self.mode
        return 1

    def SetConsoleMode(self, handle, mode):  # noqa: N802 - the Windows name
        self.set_to = mode
        return 1 if self.accepts else 0


@pytest.fixture
def kernel32(monkeypatch):
    def install(kernel: Kernel32 | None, refused: Exception | None = None):
        def windll(name, use_last_error=False):
            if refused is not None:
                raise refused
            return kernel
        monkeypatch.setattr(ctypes, "WinDLL", windll, raising=False)
        wintypes = types.SimpleNamespace(DWORD=ctypes.c_uint32)
        monkeypatch.setitem(sys.modules, "ctypes.wintypes", wintypes)
        monkeypatch.setattr(ctypes, "wintypes", wintypes, raising=False)
        return kernel
    return install


VT = terminal_input.ENABLE_VIRTUAL_TERMINAL_PROCESSING


def test_the_console_is_asked_to_read_escape_sequences_and_says_it_does(kernel32):
    kernel = kernel32(Kernel32(mode=0x3))
    assert terminal_input.enable_vt_output(system=WINDOWS) is True
    assert kernel.set_to == 0x3 | VT


def test_a_console_already_reading_them_is_left_as_it_is(kernel32):
    kernel = kernel32(Kernel32(mode=0x3 | VT))
    assert terminal_input.enable_vt_output(system=WINDOWS) is True
    assert kernel.set_to is None


@pytest.mark.parametrize("kernel,refused", [
    (Kernel32(mode=None), None),
    (Kernel32(mode=0x3, accepts=False), None),
    (None, OSError("kernel32 could not be loaded")),
    (None, AttributeError("WinDLL")),
])
def test_a_console_that_will_not_read_them_leaves_output_plain(kernel32, kernel, refused):
    kernel32(kernel, refused)
    assert terminal_input.enable_vt_output(system=WINDOWS) is False


def test_a_posix_terminal_always_reads_them():
    assert terminal_input.enable_vt_output(system=POSIX) is True


@conftest.windows_only("the console's own key buffer and output mode, read and set "
                       "through msvcrt and kernel32")
def test_on_windows_the_real_console_is_read_and_left_as_it_was_found():
    # Nothing types at the console a test runs in. What waits there is
    # discarded without raising, a timed answer given no time is no answer,
    # and reading the list's keys leaves the console's output mode as found,
    # whether or not the process has a console whose mode can be read.
    terminal_input.discard_typed_ahead(sys.stdin, system=WINDOWS)
    assert terminal_input.timed_line(sys.stdin, 0, system=WINDOWS) is None
    found = terminal_input.console_output_mode(system=WINDOWS)
    with terminal_input.keys(sys.stdin, system=WINDOWS) as descriptor:
        assert descriptor == -1
        during = terminal_input.console_output_mode(system=WINDOWS)
    if during != found:
        # Where the console took VT output while the keys were read, that is
        # all that changed, so the comparison below is between the mode the
        # list changed and the one it put back.
        assert found is not None and during == found | VT
    assert terminal_input.console_output_mode(system=WINDOWS) == found


# --------------------------------------------------------------------------
# The usage-limit question's timed answer.
# --------------------------------------------------------------------------


def test_a_windows_answer_is_one_line_typed_and_echoed(console):
    stand_in = console("wait\r")
    assert terminal_input.timed_line(io.StringIO(), 5, system=WINDOWS) == "wait\n"
    assert "".join(stand_in.echoed) == "wait\r"


def test_a_windows_answer_can_be_corrected_before_it_is_given(console):
    console("stpo\b\bop\r")
    assert terminal_input.timed_line(io.StringIO(), 5, system=WINDOWS) == "stop\n"


def test_no_windows_answer_within_the_bound_is_none(console):
    console("")
    assert terminal_input.timed_line(io.StringIO(), 0, system=WINDOWS) is None


def test_a_windows_line_begun_and_not_finished_ends_at_the_bound_and_is_kept(console):
    # Typed but never finished, the answer still ends at its bound, as a POSIX
    # terminal's does, and what was typed begins the next read's line, as a
    # POSIX terminal's line buffer keeps it.
    console("sto")
    assert terminal_input.timed_line(io.StringIO(), 0, system=WINDOWS) is None
    console("p\r")
    assert terminal_input.timed_line(io.StringIO(), 5, system=WINDOWS) == "stop\n"


def test_a_windows_line_begun_and_then_discarded_is_no_part_of_the_next_answer(
        console):
    # The control for the test above: the same unfinished line, discarded as
    # typed-ahead keys are before a question, is not read into its answer.
    console("restart")
    assert terminal_input.timed_line(io.StringIO(), 0, system=WINDOWS) is None
    terminal_input.discard_typed_ahead(io.StringIO(), system=WINDOWS)
    console("stop\r")
    assert terminal_input.timed_line(io.StringIO(), 5, system=WINDOWS) == "stop\n"


def test_the_end_of_windows_input_and_ctrl_c_are_said_as_on_posix(console):
    console("\x1a")
    with pytest.raises(EOFError):
        terminal_input.timed_line(io.StringIO(), 5, system=WINDOWS)
    console(terminal_input.INTERRUPT)
    with pytest.raises(KeyboardInterrupt):
        terminal_input.timed_line(io.StringIO(), 5, system=WINDOWS)


def test_on_windows_keys_typed_before_the_question_are_never_its_answer(
        console, on_windows):
    stand_in = console(typed="stop\r", ahead="restart\r")
    question = usage_limit_question.TerminalQuestion(io.StringIO(), io.StringIO())
    question.show("The run hit its usage limit.")
    assert stand_in.ahead == []
    assert question.read(5) == "stop\n"


def test_the_typed_ahead_stand_in_would_be_read_as_the_answer_without_the_discard(
        console):
    # The control for the test above: with nothing drained first, the keys
    # typed before the question are what a read takes.
    console(typed="stop\r", ahead="restart\r")
    assert terminal_input.timed_line(io.StringIO(), 5, system=WINDOWS) == "restart\n"


def test_discarding_on_windows_drains_the_console_and_never_raises(console, monkeypatch):
    stand_in = console(ahead="abc")
    terminal_input.discard_typed_ahead(io.StringIO(), system=WINDOWS)
    assert stand_in.ahead == []
    # A console module that cannot be imported at all is swallowed too.
    monkeypatch.setitem(sys.modules, "msvcrt", None)
    terminal_input.discard_typed_ahead(io.StringIO(), system=WINDOWS)


# --------------------------------------------------------------------------
# The background-job check.
# --------------------------------------------------------------------------


def test_a_windows_process_is_never_a_background_job():
    class Terminal(io.StringIO):
        def isatty(self):
            return True

        def fileno(self):
            raise AssertionError("Windows has no foreground process group to ask")

    assert terminal_input.in_the_background(Terminal(), system=WINDOWS) is False


def test_a_stream_the_posix_check_cannot_ask_is_not_a_background_job():
    assert terminal_input.in_the_background(io.StringIO(), system=POSIX) is False
