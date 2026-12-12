"""story-318 (#697) validation: a step that runs long says now and then that
it is still running.

Once a step has run longer than the interval `run_display` declares, the
terminal says the step is still running and for how long. On a terminal that
is one line redrawn in place: nothing else written to the terminal — a
milestone, a problem, a traceback — ever lands on it while it is drawn, and it
is gone once the step ends. Written to a file or a pipe it is never a line
redrawn in place, but a new line at the longer interval declared beside it.
The watch stops however a step or a run ends, so nothing is said after the
summary.

Time here is the account's own clock, which a test hands it — `run_display`
reads it through a module attribute for that reason — and its watch is told
never to look on its own, so each look is one a test makes, through `tick`,
at a moment it names. Nothing here sleeps or reads a real clock. A terminal is read
as a person would see it: `seen` below replays what was written, carriage
returns and all, into the lines a terminal shows.

The intervals are read off `run_display`, never typed. Every absence asserted
here sits beside the same reading finding what it is there to catch: "no line
before the interval" beside the same step at the interval; "no carriage
return" in a pipe beside a terminal, whose output carries them; "the line is
gone once the step ends" beside the moment before, when the same reading
finds it drawn; "nothing after the summary" beside the same look while the
step was open.
"""
from __future__ import annotations

import io
import re
import sys
import traceback

import pytest

import conftest
import run_display
import story_coordinator

from test_l5_run_prints_a_short_account_of_a_run import (  # noqa: F401 - fixtures used by name
    STORY_ID,
    WRITING,
    Runner,
    a_run_record,
    configured_workflow,
    harness,
)

#: When the step below starts, on the account's clock.
STARTED_AT = 1000.0

#: Words a problem written while the line is drawn says.
PROBLEM = "xyzzy a problem said while the step was running"


@pytest.fixture
def clock(monkeypatch):
    """The account's clock, at a moment the test sets, and its watch never
    looking on its own."""
    now = [STARTED_AT]
    monkeypatch.setattr(run_display, "clock", lambda: now[0])
    monkeypatch.setattr(run_display, "TICK_SECONDS", 10 ** 6)
    return now


#: An escape sequence choosing a colour, which a terminal shows nothing for.
COLOUR = re.compile(r"\033\[[0-9;]*m")


def seen(text: str) -> list[str]:
    """What a terminal shows after `text` is written to it: a colour shows no
    character, a carriage return puts the cursor back at the line's start,
    and what follows writes over what is there."""
    lines, line, column = [], [], 0
    for character in COLOUR.sub("", text):
        if character == "\n":
            lines.append("".join(line).rstrip())
            line, column = [], 0
        elif character == "\r":
            column = 0
        else:
            if column < len(line):
                line[column] = character
            else:
                line.append(character)
            column += 1
    if line:
        lines.append("".join(line).rstrip())
    return lines


def a_step_running(monkeypatch, tmp_path, stream) -> None:
    """A run whose header is printed and whose writing stage has started, its
    standard streams both `stream`."""
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "stderr", stream)
    a_run_record(tmp_path)
    run_display.show({"event": "workflow-started", "message": "started"})
    run_display.show({"event": "stage-started", "message": "s", "stage": WRITING})


def still_lines(lines: list[str]) -> list[str]:
    still = run_display.symbol(run_display.STILL)
    return [line for line in lines if line.startswith(still + " ")]


# ==========================================================================
# 1. On a terminal
# ==========================================================================


def test_on_a_terminal_a_long_step_says_so_on_one_line_redrawn_in_place(
        monkeypatch, tmp_path, clock):
    """Nothing before the interval; at it, one line naming the step and how
    long it has run, drawn in place; later, the same one line, redrawn."""
    terminal = conftest.ATerminalStream()
    a_step_running(monkeypatch, tmp_path, terminal)
    interval = run_display.STILL_RUNNING_AFTER_SECONDS

    before = terminal.getvalue()
    run_display.tick(STARTED_AT + interval - 1)
    assert terminal.getvalue() == before
    run_display.tick(STARTED_AT + interval)
    run_display.tick(STARTED_AT + 3 * interval)

    drawn = still_lines(seen(terminal.getvalue()))
    assert len(drawn) == 1 and WRITING in drawn[0], seen(terminal.getvalue())
    assert "\r" in terminal.getvalue()[len(before):]
    assert terminal.getvalue().count("\n") == before.count("\n")


@pytest.mark.parametrize("written", ["a milestone", "a problem", "a traceback"])
def test_nothing_written_to_the_terminal_lands_on_the_line_while_it_is_drawn(
        monkeypatch, tmp_path, clock, written):
    """Whatever is written while the line is drawn — the account's own next
    line, a problem on standard error, a traceback anything prints — is seen
    whole on a line of its own, and no line the terminal shows mixes it with
    the line saying the step is still running."""
    terminal = conftest.ATerminalStream()
    a_step_running(monkeypatch, tmp_path, terminal)
    run_display.tick(STARTED_AT + run_display.STILL_RUNNING_AFTER_SECONDS)
    assert still_lines(seen(terminal.getvalue()))

    detail = "  " + run_display.symbol(run_display.DETAIL) + " "
    if written == "a milestone":
        run_display.show({"event": "revert-check-permitted", "message": "m",
                          "stage": WRITING})
        opening = detail
    elif written == "a problem":
        run_display.problem(PROBLEM)
        opening = PROBLEM
    else:
        try:
            raise RuntimeError(PROBLEM)
        except RuntimeError:
            traceback.print_exc()
        opening = "Traceback"

    shown = seen(terminal.getvalue())
    still = run_display.symbol(run_display.STILL)
    whole = [line for line in shown if line.startswith(opening)]
    assert whole, shown
    assert not any(still in line for line in whole), shown
    assert not any(still in line and (PROBLEM in line or detail.strip() in line)
                   for line in shown), shown


def test_the_line_is_gone_once_the_step_ends_and_the_streams_are_given_back(
        monkeypatch, tmp_path, clock):
    """Drawn while the step runs; once its result is shown, the terminal shows
    no such line, standard output and standard error are the streams they
    were, and a later look draws nothing."""
    terminal = conftest.ATerminalStream()
    a_step_running(monkeypatch, tmp_path, terminal)
    run_display.tick(STARTED_AT + run_display.STILL_RUNNING_AFTER_SECONDS)
    assert still_lines(seen(terminal.getvalue()))

    run_display.show({"event": "stage-completed", "message": "c", "stage": WRITING,
                      "duration_seconds": run_display.STILL_RUNNING_AFTER_SECONDS})
    after = terminal.getvalue()
    run_display.tick(STARTED_AT + 10 * run_display.STILL_RUNNING_AFTER_SECONDS)

    assert still_lines(seen(after)) == []
    assert sys.stdout is terminal and sys.stderr is terminal
    assert terminal.getvalue() == after


# ==========================================================================
# 2. Into a file or a pipe
# ==========================================================================


def test_into_a_pipe_a_long_step_gets_a_new_line_at_the_longer_interval(
        monkeypatch, tmp_path, clock):
    """Nothing at the terminal's interval; at the longer one, a new line, and
    another at twice it — each ending in a newline, and no carriage return
    written at all. The control for "no carriage return" is the terminal
    above, whose output carries them."""
    pipe = io.StringIO()
    a_step_running(monkeypatch, tmp_path, pipe)
    longer = run_display.STILL_RUNNING_PIPE_INTERVAL_SECONDS
    assert longer > run_display.STILL_RUNNING_AFTER_SECONDS

    before = pipe.getvalue()
    run_display.tick(STARTED_AT + run_display.STILL_RUNNING_AFTER_SECONDS)
    run_display.tick(STARTED_AT + longer - 1)
    assert pipe.getvalue() == before
    run_display.tick(STARTED_AT + longer)
    run_display.tick(STARTED_AT + longer + 1)
    once = pipe.getvalue()
    run_display.tick(STARTED_AT + 2 * longer)

    assert len(still_lines(once[len(before):].splitlines())) == 1
    added = pipe.getvalue()[len(before):]
    assert len(still_lines(added.splitlines())) == 2
    assert added.endswith("\n") and "\r" not in pipe.getvalue()


# ==========================================================================
# 3. The watch stops however a run ends
# ==========================================================================


def test_nothing_is_said_after_the_summary(monkeypatch, tmp_path, clock):
    """A look while the step is open says it is still running; once the
    summary is printed, a later look says nothing."""
    pipe = io.StringIO()
    a_step_running(monkeypatch, tmp_path, pipe)
    late = STARTED_AT + run_display.STILL_RUNNING_PIPE_INTERVAL_SECONDS
    run_display.tick(late)
    assert still_lines(pipe.getvalue().splitlines())

    run_display.finish(None, interrupted=True)
    summarised = pipe.getvalue()
    run_display.tick(late * 2)

    assert pipe.getvalue() == summarised
    assert conftest.printed_account(summarised).ends_with_summary


def test_a_long_stage_in_a_whole_run_says_it_is_still_running(
        monkeypatch, target_root, harness, clock, capsys):
    """Inside a real run's writing stage the account's clock passes the longer
    interval and the watch looks: the run's output, which is not a terminal,
    carries a line saying that stage is still running, between its start line
    and its result line."""
    def during(stage):
        if stage == WRITING:
            clock[0] = run_display.clock() + \
                run_display.STILL_RUNNING_PIPE_INTERVAL_SECONDS
            run_display.tick()

    code = story_coordinator.run_story(
        STORY_ID, harness, target_root, Runner(target_root, during=during))

    assert code == 0
    body = conftest.printed_account(capsys.readouterr().out).body
    [still] = still_lines(body)
    assert WRITING in still
    started = run_display.symbol(run_display.STARTED) + " " + WRITING
    passed = run_display.symbol(run_display.PASSED) + " " + WRITING
    first = next(index for index, line in enumerate(body) if line.startswith(started))
    last = next(index for index, line in enumerate(body) if line.startswith(passed))
    assert first < body.index(still) < last
