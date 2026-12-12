"""story-318 (#697) validation: colour and symbols appear only where the
output can show them, and printing never stops a run.

The run's short account draws a symbol for how each step ended and colours a
problem on a terminal. This module holds the rule that decides where:

  * **colour** reaches output only where it is a terminal, as
    `plan_run_offer.can_prompt` answers that, and NO_COLOR is unset or empty;
    on Windows only where the console was made to interpret it, its mode put
    back afterwards — decided by naming Windows to the platform layer, with
    `kernel32` a stand-in, on every system; and l5-status's highlight is
    decided by the same function. Output to a file or a pipe carries no
    escape sequence, and on a terminal a problem is drawn in the problem
    colour;
  * **symbols** each mean one thing, as do their stand-ins, and no meaning is
    carried by colour alone: the account drawn with colour says what it says
    without;
  * **encodings** — a symbol the output cannot encode is printed as its plain
    stand-in, and nothing raises;
  * **failures** — a write to the terminal that fails never stops, changes or
    fails the run.

Runs are driven through the workflow, target and stand-in runner
`tests/test_l5_run_prints_a_short_account_of_a_run.py` builds; the console
stand-in is `tests/test_terminal_keys_and_timed_answers_are_read_on_each_system.py`'s.

Every absence asserted here sits beside the same reading finding what it is
there to catch: "no escape sequence" in output that is not a terminal beside
the same run at a terminal, which carries them; "no symbol" in output that
cannot encode one beside the same run on output that can; "no colour" where
NO_COLOR is set or the console refuses beside a console that accepts and an
empty NO_COLOR.

No model is invoked.
"""
from __future__ import annotations

import io
import json
import re
import sys

import pytest

import conftest
import run_display
import run_status
import story_coordinator
import terminal_input
from operating_system import POSIX, WINDOWS

from test_l5_run_prints_a_short_account_of_a_run import (  # noqa: F401 - fixtures used by name
    STORY_ID,
    WRITING,
    Runner,
    a_run_record,
    a_still_clock,
    configured_workflow,
    every_field,
    failed,
    harness,
    history_of,
    run_dir_of,
)
from test_terminal_keys_and_timed_answers_are_read_on_each_system import (  # noqa: F401
    Kernel32,
    kernel32,
)

#: What opens an escape sequence a terminal reads as colour.
ESCAPE = "\033["

#: An escape sequence, whole, so one can be taken out of a line.
SEQUENCE = re.compile(r"\033\[[0-9;]*m")

VT = terminal_input.ENABLE_VIRTUAL_TERMINAL_PROCESSING


# ==========================================================================
# 1. The rule, on each system
# ==========================================================================


@pytest.mark.parametrize("environ, allowed", [
    ({}, True),
    ({run_display.NO_COLOR: ""}, True),
    ({run_display.NO_COLOR: "1"}, False),
])
def test_a_terminal_gets_colour_only_where_no_color_is_unset_or_empty(
        environ, allowed):
    assert run_display.colour_allowed(conftest.ATerminalStream(), environ=environ,
                                      system=POSIX) is allowed


def test_output_that_is_not_a_terminal_gets_no_colour():
    """The control is the terminal above, unset NO_COLOR and all, which
    gets colour."""
    assert run_display.colour_allowed(io.StringIO(), environ={},
                                      system=POSIX) is False


def test_on_windows_colour_is_drawn_where_the_console_interprets_it_and_its_mode_put_back(
        kernel32):
    """Named Windows: a console asked to interpret escape sequences that
    accepts has colour while the block runs, and its mode is set back as it
    was found once the block ends."""
    console = kernel32(Kernel32(mode=0x3))

    with run_display.coloured(conftest.ATerminalStream(), environ={},
                              system=WINDOWS) as allowed:
        during = console.set_to

    assert allowed is True
    assert during == 0x3 | VT
    assert console.set_to == 0x3


@pytest.mark.parametrize("console", [
    Kernel32(mode=0x3, accepts=False),
    Kernel32(mode=None),
], ids=["a console that refuses", "no console at all"])
def test_on_windows_a_console_that_will_not_interpret_it_gets_no_colour(
        kernel32, console):
    """The control is the accepting console above."""
    kernel32(console)
    with run_display.coloured(conftest.ATerminalStream(), environ={},
                              system=WINDOWS) as allowed:
        pass
    assert allowed is False


@pytest.mark.parametrize("answer", [True, False])
def test_l5_status_highlights_where_the_shared_rule_says_and_nowhere_else(
        target_root, monkeypatch, answer):
    """l5-status asks the account's own rule about its standard output and
    highlights exactly as that rule answers — so a terminal the rule refuses
    is not highlighted, and output the rule allows is."""
    asked, handed = [], []

    def rule(stream, **keywords):
        asked.append(stream)
        return answer

    def listing(root, **keywords):
        handed.append(keywords.get("highlight"))
        return "a listing"

    monkeypatch.setattr(run_display, "colour_allowed", rule)
    monkeypatch.setattr(run_status, "format_listing", listing)
    stream = conftest.ATerminalStream() if not answer else io.StringIO()
    monkeypatch.setattr(sys, "stdout", stream)

    assert run_status.main(target_root) == 0
    assert asked == [stream]
    assert handed == [answer]


# ==========================================================================
# 2. A run's output
# ==========================================================================


def run_into(monkeypatch, target, harness, out, err, runner) -> int:
    """One run, its standard streams `out` and `err`."""
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    return story_coordinator.run_story(STORY_ID, harness, target, runner)


def at_a_terminal_that_interprets_colour(monkeypatch) -> None:
    """NO_COLOR unset, and the console — on any system — interpreting colour."""
    monkeypatch.delenv(run_display.NO_COLOR, raising=False)
    monkeypatch.setattr(terminal_input, "enable_vt_output", lambda **keywords: True)


def test_a_run_written_to_a_file_or_a_pipe_carries_no_escape_sequence(
        monkeypatch, target_root, harness):
    """The control is the next test: the same run at a terminal carries
    them."""
    at_a_terminal_that_interprets_colour(monkeypatch)
    out, err = io.StringIO(), io.StringIO()

    code = run_into(monkeypatch, target_root, harness, out, err,
                    Runner(target_root, verdicts=[failed(retry=False)]))

    assert code != 0
    assert out.getvalue() and ESCAPE not in out.getvalue()
    assert ESCAPE not in err.getvalue()


def test_at_a_terminal_a_problem_is_drawn_in_the_problem_colour(
        monkeypatch, target_root, harness):
    """The stop's reason, said whole, is drawn in the problem colour, which
    ends before the line does; the symbols are coloured too."""
    at_a_terminal_that_interprets_colour(monkeypatch)
    out, err = conftest.ATerminalStream(), conftest.ATerminalStream()

    code = run_into(monkeypatch, target_root, harness, out, err,
                    Runner(target_root, verdicts=[failed(retry=False)]))

    assert code != 0
    [stop] = [entry for entry in history_of(target_root)
              if entry["event"] == "escalated"]
    painted = f"{run_display.PROBLEM_COLOUR}{stop['message']}{run_display.COLOUR_END}"
    assert painted in out.getvalue().splitlines()


def test_no_meaning_is_carried_by_colour_alone(monkeypatch, tmp_path,
                                               a_still_clock):
    """The same entries shown at a terminal that takes colour and into output
    that does not: with the colour taken out, the two say the same."""
    at_a_terminal_that_interprets_colour(monkeypatch)
    entries = [
        {"event": "workflow-started", "message": "started"},
        {**every_field("stage-started", "s"), "pass_kind": None},
        every_field("stage-completed", "s"),
        every_field("verification-failed", "s"),
        every_field("self-routed", "s"),
        every_field("escalated", "the reason the run stopped"),
    ]

    def shown(stream) -> str:
        run_display.forget()
        monkeypatch.setattr(sys, "stdout", stream)
        monkeypatch.setattr(sys, "stderr", stream)
        a_run_record(tmp_path)
        for entry in entries:
            run_display.show(entry)
        run_display.finish(2)
        return re.sub(r"\b\d\d:\d\d\b", "HH:MM", stream.getvalue())

    coloured = shown(conftest.ATerminalStream())
    plain = shown(io.StringIO())

    assert ESCAPE in coloured and ESCAPE not in plain
    assert SEQUENCE.sub("", coloured) == plain


# ==========================================================================
# 3. Symbols and their stand-ins
# ==========================================================================


def test_each_symbol_means_one_thing_and_so_does_each_stand_in():
    symbols = [shown for shown, _ in run_display.SYMBOLS.values()]
    stand_ins = [stand_in for _, stand_in in run_display.SYMBOLS.values()]

    assert len(set(symbols)) == len(symbols)
    assert len(set(stand_ins)) == len(stand_ins)
    assert not set(symbols) & set(stand_ins)


def an_encoded_stream(encoding: str) -> io.TextIOWrapper:
    """Output that is not a terminal and takes only what `encoding` encodes,
    refusing anything else as a real stream of that encoding refuses it."""
    return io.TextIOWrapper(io.BytesIO(), encoding=encoding, errors="strict",
                            write_through=True)


def written(stream: io.TextIOWrapper) -> str:
    return stream.buffer.getvalue().decode(stream.encoding)


@pytest.mark.parametrize("encoding", ["ascii", "cp1252"])
def test_a_symbol_the_output_cannot_encode_is_printed_as_its_stand_in(
        monkeypatch, target_root, harness, encoding):
    """A whole run sent back once, into output whose encoding cannot encode
    the account's symbols: it ends as it would have, nothing raised, and every
    line that would have opened with a symbol opens with its stand-in. The
    control is the next test, the same run into output that can encode them."""
    out = an_encoded_stream(encoding)
    unencodable = [shown for shown, _ in run_display.SYMBOLS.values()
                   if not _encodes(shown, encoding)]
    assert unencodable

    code = run_into(monkeypatch, target_root, harness, out, io.StringIO(),
                    Runner(target_root, verdicts=[failed(retry=True), {
                        "status": "passed", "blocking_issues": [],
                        "unverified": [], "retry_recommended": False}]))

    assert code == 0
    text = written(out)
    assert not any(symbol in text for symbol in unencodable)
    started = run_display.SYMBOLS[run_display.STARTED]
    expected = started[0] if _encodes(started[0], encoding) else started[1]
    assert any(line.startswith(expected + " " + WRITING)
               for line in text.splitlines()), text


def test_the_same_run_into_output_that_can_encode_them_carries_the_symbols(
        monkeypatch, target_root, harness):
    out = an_encoded_stream("utf-8")

    code = run_into(monkeypatch, target_root, harness, out, io.StringIO(),
                    Runner(target_root))

    assert code == 0
    text = written(out)
    assert run_display.SYMBOLS[run_display.STARTED][0] + " " + WRITING in text


def _encodes(text: str, encoding: str) -> bool:
    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        return False
    return True


# ==========================================================================
# 4. A write that fails
# ==========================================================================


class ABrokenTerminal(conftest.ATerminalStream):
    """A terminal every write to which fails as a closed pipe's does."""

    def __init__(self):
        super().__init__()
        self.attempts = 0

    def write(self, text):
        self.attempts += 1
        raise BrokenPipeError(32, "the terminal went away")

    def flush(self):
        raise BrokenPipeError(32, "the terminal went away")


def test_a_failed_write_to_the_terminal_never_stops_changes_or_fails_the_run(
        monkeypatch, target_root, harness):
    """Both standard streams refusing every write, from the first: the run
    completes as it completes with a terminal that takes them, every event
    still in events.log. The control is that the run did try to write."""
    out, err = ABrokenTerminal(), ABrokenTerminal()

    code = run_into(monkeypatch, target_root, harness, out, err,
                    Runner(target_root))

    monkeypatch.undo()
    assert code == 0
    history = history_of(target_root)
    assert history[-1]["event"] == "story-completed"
    logged = (run_dir_of(target_root) / "events.log").read_text(
        encoding="utf-8").splitlines()
    assert len(logged) == len(history)
    state = json.loads((run_dir_of(target_root) / "state.json").read_text(
        encoding="utf-8"))
    assert state["status"] == "completed"
    assert out.attempts > 0
