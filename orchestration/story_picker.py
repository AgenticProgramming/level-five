"""The list `l5-run` shows when it is given no story at a terminal.

A developer who types `l5-run` alone is shown every story `l5-run` could act
on, named the way every line the harness prints names a story — its brief
first, its story number in parentheses — with the state it is in, and picks
one with the arrow keys. Enter starts the chosen story by its number, through
the same path a named story takes; Escape leaves with nothing run.

**What is offered is read, never kept.** The stories are `run_status`'s
enumeration of what is in flight, rebuilt on every invocation, narrowed to the
states `l5-run` acts on: waiting for approval, approved and not yet run, a run
that stopped or paused, with a run folder or without one, and a run whose
process has gone. The run statuses are the coordinator's own
`CONTINUED_RUN_STATUSES`, the statuses a developer runs again to continue, and
the other states are `run_status`'s own labels, so nothing here spells a state
a second time. The enumeration tells a run recorded as running whose process
has gone from one still going, so the first is offered, and choosing it
resumes it as naming it does. One whose lock has no file or cannot be read is
listed as running, and is not offered.

**No story whose run is going is offered, whatever state it is in.** A run
records more than one state while its process lives: paused, while it waits in
place for a usage limit to reset, and whatever the run before it stopped in, or
nothing at all, until it has recorded itself as running. `l5-run` refuses a
story whose run lock a process holds, so that lock is looked at for each story
in one of the states above, and the story is left out where it is held. A lock
that is free, has no file or cannot be read leaves the story offered.

**The terminal is put back as it was on every exit.** The list reads keys one
at a time in cbreak mode — interrupts still reach the process — and restores
the terminal's settings in a `finally`, so an Enter, an Escape, a Ctrl-C and
the end of input all leave it in the mode it was found in: canonical input and
echo exactly as they were. (A terminal driver may set a state bit of its own
on returning to canonical mode — macOS sets PENDIN — which is the driver's
bookkeeping rather than a mode anything chose.) An interrupt is answered as interrupted,
having started nothing, and `l5-run` exits with the interrupted status it
already uses.

How a key is read and how the terminal is put in and out of that mode differ
by system, so both are `terminal_input`'s, the platform layer's home for the
keyboard: on Windows the console reads single keys without a mode change, an
arrow arrives as the same sequence it reads as here, and Ctrl-C answers
interrupted exactly as it does on macOS and Linux.

Standard library only. Nothing here writes a file or starts a run: it answers
which story was chosen, and `l5-run` runs it.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import exclusive_lock
import run_status
import story_coordinator
import terminal_input
import worktrees

#: The states `l5-run` can act on where no run of the story is going, as the
#: enumeration labels them: a plan waiting for approval, one approved and not
#: yet run, a story that stopped or paused, and a run whose process has gone.
#: A row with a run folder is continued from the state its run recorded; a row
#: with no run folder found has no recorded state to continue, so choosing it
#: starts a new run on the branch it already has, from the first stage unless
#: `--stage` names another.
OFFERED_STATES = (
    run_status.WAITING_FOR_APPROVAL,
    run_status.APPROVED_NOT_RUN,
    run_status.STOPPED_NO_RUN_FOLDER,
    run_status.PAUSED_NO_RUN_FOLDER,
    run_status.PROCESS_GONE,
    *story_coordinator.CONTINUED_RUN_STATUSES,
)

#: The sequences a key reads as, on every system: `terminal_input`'s own.
UP = terminal_input.UP
DOWN = terminal_input.DOWN
ESCAPE = terminal_input.ESCAPE
ENTER = terminal_input.ENTER


@dataclass(frozen=True)
class Choice:
    """What the developer chose: a story number, nothing, or an interrupt."""

    story_id: str = ""
    interrupted: bool = False


def offered(target_root: Path, config: dict, now: float | None = None) -> list[run_status.Row]:
    """The stories `l5-run` could act on, in the enumeration's order.

    A story whose run lock a process holds is not one of them, whatever its
    row says. The locks are looked at once the rows have been read, so a run
    that started meanwhile is left out too.
    """
    listing = run_status.in_flight(
        target_root, config, time.time() if now is None else now)
    common, _ = worktrees.common_git_dir(target_root)
    return [
        row for row in listing.rows
        if row.state in OFFERED_STATES and not (
            common is not None
            and story_coordinator.look_at_run(common, row.story_id).answer
            == exclusive_lock.HELD)
    ]


#: What an empty list says. It exits successfully: nothing went wrong and
#: nothing was chosen.
NOTHING_TO_RUN = (
    "l5-run: no story here is waiting for approval, approved and not yet run, "
    "stopped or paused, unless its run is going now, so there is nothing to "
    "choose from."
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
    return terminal_input.read_key(fd)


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
    selected = 0
    try:
        # Single keys before anything is drawn, so a key pressed as the list
        # appears is neither echoed nor held for a line, and a key typed
        # before the list appeared is read rather than discarded.
        with terminal_input.keys(stdin) as fd:
            print(
                "l5-run: choose a story to run — up and down move, Enter runs "
                "it, Escape leaves:",
                file=stdout,
            )
            drawn = lines(rows, selected)
            print("\n".join(drawn), file=stdout, flush=True)
            while True:
                key = read_key(fd)
                if not key:
                    # The end of input: nothing more can be chosen, so nothing
                    # is.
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
