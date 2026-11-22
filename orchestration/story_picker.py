"""The list `l5-run` shows when it is given no story at a terminal.

A developer who types `l5-run` alone is shown every story `l5-run` could act
on, named the way every line the harness prints names a story — its brief
first, its story number in parentheses — with the state it is in, and picks
one with the arrow keys. Enter starts the chosen story by its number, through
the same path a named story takes; Escape leaves with nothing run.

**What is offered is read, never kept.** The stories are `run_status`'s
enumeration of what is in flight, rebuilt on every invocation, narrowed to the
states `l5-run` acts on: waiting for approval, approved and not yet run, and a
run that stopped or paused, with a run folder or without one. The run statuses
are the coordinator's own `CONTINUED_RUN_STATUSES`, the statuses a developer
runs again to continue, and the other states are `run_status`'s own labels, so
nothing here spells a state a second time. A run recorded as running is not
offered: the list reads no run lock, so it cannot tell a run still going from
one whose process died.

**The terminal is put back as it was on every exit.** The list reads keys one
at a time in cbreak mode — interrupts still reach the process — and restores
the terminal's settings in a `finally`, so an Enter, an Escape, a Ctrl-C and
the end of input all leave it in the mode it was found in: canonical input and
echo exactly as they were. (A terminal driver may set a state bit of its own
on returning to canonical mode — macOS sets PENDIN — which is the driver's
bookkeeping rather than a mode anything chose.) An interrupt is answered as interrupted,
having started nothing, and `l5-run` exits with the interrupted status it
already uses.

Standard library only. Nothing here writes a file or starts a run: it answers
which story was chosen, and `l5-run` runs it.
"""
from __future__ import annotations

import os
import select
import sys
import termios
import time
import tty
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import run_status
import story_coordinator

#: The states `l5-run` can act on, as the enumeration labels them: a plan
#: waiting for approval, one approved and not yet run, and a story that stopped
#: or paused. A row with a run folder is continued from the state its run
#: recorded; a row with no run folder found has no recorded state to continue,
#: so choosing it starts a new run on the branch it already has, from the
#: first stage unless `--stage` names another.
OFFERED_STATES = (
    run_status.WAITING_FOR_APPROVAL,
    run_status.APPROVED_NOT_RUN,
    run_status.STOPPED_NO_RUN_FOLDER,
    run_status.PAUSED_NO_RUN_FOLDER,
    *story_coordinator.CONTINUED_RUN_STATUSES,
)

UP = "\x1b[A"
DOWN = "\x1b[B"
ESCAPE = "\x1b"
ENTER = ("\r", "\n")

#: How long, in seconds, a lone escape byte waits for the rest of an arrow
#: key's sequence before it is read as Escape. A bound on reading one key, not
#: on anything the machine does.
SEQUENCE_WAIT_SECONDS = 0.05


@dataclass(frozen=True)
class Choice:
    """What the developer chose: a story number, nothing, or an interrupt."""

    story_id: str = ""
    interrupted: bool = False


def offered(target_root: Path, config: dict, now: float | None = None) -> list[run_status.Row]:
    """The stories `l5-run` could act on, in the enumeration's order."""
    listing = run_status.in_flight(
        target_root, config, time.time() if now is None else now)
    return [row for row in listing.rows if row.state in OFFERED_STATES]


#: What an empty list says. It exits successfully: nothing went wrong and
#: nothing was chosen.
NOTHING_TO_RUN = (
    "l5-run: no story here is waiting for approval, approved and not yet run, "
    "stopped or paused, so there is nothing to choose from."
)


def choose(target_root: Path, config: dict) -> Choice:
    """The list, rebuilt now, and the developer's choice from it.

    An empty list says so and chooses nothing. An interrupt while the list is
    still being read is answered as interrupted, as one at the list is.
    """
    try:
        rows = offered(target_root, config)
    except KeyboardInterrupt:
        return Choice(interrupted=True)
    if not rows:
        print(NOTHING_TO_RUN)
        return Choice()
    return pick(rows)


def step(selected: int, key: str, count: int) -> tuple[int, str]:
    """Where the selection goes for one key, and what the key asks for.

    Answers the new selection and "", "choose" or "leave". Up and down move
    within the list and stop at its ends; Enter chooses; Escape leaves; any
    other key does nothing.
    """
    if key == UP:
        return max(selected - 1, 0), ""
    if key == DOWN:
        return min(selected + 1, count - 1), ""
    if key in ENTER:
        return selected, "choose"
    if key == ESCAPE:
        return selected, "leave"
    return selected, ""


def read_key(fd: int) -> str:
    """One key from `fd`: a whole arrow sequence, or a single character."""
    first = os.read(fd, 1).decode("utf-8", "replace")
    if first != ESCAPE:
        return first
    sequence = first
    while select.select([fd], [], [], SEQUENCE_WAIT_SECONDS)[0]:
        sequence += os.read(fd, 1).decode("utf-8", "replace")
        if len(sequence) >= 3:
            break
    return sequence


def lines(rows: list[run_status.Row], selected: int) -> list[str]:
    """The list as it is drawn, the selected story marked."""
    width = max(len(row.name) for row in rows)
    return [
        f"{'>' if index == selected else ' '} {row.name.ljust(width)}  {row.state}"
        for index, row in enumerate(rows)
    ]


def pick(
    rows: list[run_status.Row],
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> Choice:
    """Show `rows` and answer which one the developer chose.

    The terminal's settings are read before anything is drawn and put back on
    every exit. Ctrl-C answers interrupted and chooses nothing.
    """
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    fd = stdin.fileno()
    saved = termios.tcgetattr(fd)
    selected = 0
    try:
        # Cbreak before anything is drawn, so a key pressed as the list
        # appears is neither echoed nor held for a line, and TCSADRAIN rather
        # than cbreak's default TCSAFLUSH, so a key typed before the list
        # appeared is read rather than discarded.
        tty.setcbreak(fd, termios.TCSADRAIN)
        print(
            "l5-run: choose a story to run — up and down move, Enter runs it, "
            "Escape leaves:",
            file=stdout,
        )
        drawn = lines(rows, selected)
        print("\n".join(drawn), file=stdout, flush=True)
        while True:
            key = read_key(fd)
            if not key:
                # The end of input: nothing more can be chosen, so nothing is.
                return Choice()
            selected, action = step(selected, key, len(rows))
            if action == "choose":
                return Choice(rows[selected].story_id)
            if action == "leave":
                return Choice()
            drawn = lines(rows, selected)
            stdout.write(f"\x1b[{len(drawn)}A\r" + "\n".join(
                f"\x1b[2K{line}" for line in drawn) + "\n")
            stdout.flush()
    except KeyboardInterrupt:
        return Choice(interrupted=True)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
