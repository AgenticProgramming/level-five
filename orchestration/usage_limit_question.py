"""Ask the developer at a terminal what a run refused for capacity should do.

When a stage's agent is refused because the account reached a usage limit, or
because the service had no room, the run pauses and commits exactly as before.
What it does next is the coordinator's decision, and this module is how that
decision is put to a person: the message saying in plain words what stopped
the run, in which stage and when the limit resets; the three choices — wait
for the reset, stop now, restart now because capacity was added; discarding
whatever was typed before the question appeared; and a read of one answer
that gives up after a stated number of seconds.

It decides nothing. The coordinator composes what the run will do if nobody
answers, which choices are offered and what each answer leads to; this module
words the message, reads a line and says which choice the line names, or that
it names none. The coordinator is handed a question only by `scripts/l5-run`,
in the way it is handed the agent runner, the sleep and the clock, so every
call the suite makes to `run_story` asks nothing unless the test hands it a
stand-in, and is deterministic.

Standard library only: `select` for the timed read and `termios` for the
discard, each guarded, so a stream that is not a terminal answers rather than
raises.
"""
from __future__ import annotations

import os
import select
import time
from typing import TextIO

import plan_run_offer

#: The three choices, by the word each is recorded under and the letter that
#: picks it. Wait is offered only where the limit has a reset time still to
#: come, since there is otherwise nothing to wait for.
WAIT = "wait"
STOP = "stop"
RESTART = "restart"
LETTERS = {WAIT: "w", STOP: "s", RESTART: "r"}


def choice_of(line: str | None, offered: tuple[str, ...]) -> str | None:
    """The offered choice `line` names, or None where it names none.

    A line names a choice by its letter or by its word, in either case and
    with surrounding space ignored; where a read brought several lines, the
    first that says anything is the answer. An empty line, a line naming
    nothing and a line naming a choice that was not offered all answer None,
    which changes nothing.
    """
    said = next((part.strip().lower() for part in (line or "").splitlines()
                 if part.strip()), "")
    if not said:
        return None
    for choice in offered:
        if said in (choice, LETTERS[choice]):
            return choice
    return None


def local_time(epoch: float) -> str:
    """An epoch second as a local date and time, to the minute."""
    return time.strftime("%Y-%m-%d %H:%M %Z", time.localtime(epoch)).strip()


def how_long(seconds: float) -> str:
    """A duration in days, hours and minutes, the largest parts first."""
    minutes = max(0, int(round(seconds / 60)))
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{value}{unit}" for value, unit in
             ((days, "d"), (hours, "h"), (minutes, "m")) if value]
    return " ".join(parts) or "less than a minute"


def message(
    *,
    story: str,
    stage: str,
    limit_record: bool,
    reset_at: float | None,
    now: float,
    said: str,
    unanswered: str,
    offered: tuple[str, ...],
    resume: str,
    again: bool = False,
) -> str:
    """The plain-words account of the refusal, and the choices where offered.

    `limit_record` says whether the refusal came with a record of the
    account's limit: with one it was a usage limit, without one the service
    refused it for capacity. `reset_at` is the reset still to come, or None
    where none is known. `unanswered` is what the run does if nobody answers,
    composed by the coordinator. `offered` is empty where nothing is asked, and
    the message then carries no choices. `resume` is the command that restarts
    the run later. `again` says the stage was refused again after a restart.
    """
    refused = "was refused again" if again else "was refused"
    if limit_record:
        lines = [f"A usage limit stopped {story}: its {stage} stage {refused} "
                 f"because the account has reached a usage limit."]
    else:
        lines = [f"The service refused {story} for capacity: its {stage} stage "
                 f"{refused} because the service had no room for it."]
    if reset_at is not None:
        lines.append(f"The limit resets at {local_time(reset_at)}, "
                     f"{how_long(reset_at - now)} from now.")
    else:
        lines.append("No reset time is known.")
    lines.append(f"The CLI said: {said}")
    lines.append(f"If nobody answers, {unanswered}.")
    if offered:
        described = {
            WAIT: "wait for the reset, however long it takes, and restart the "
                  "stage then",
            STOP: f"stop now; restart the run later with `{resume}`",
            RESTART: "restart the stage now, because capacity was added",
        }
        lines.append("Choose:")
        lines.extend(f"  {LETTERS[choice]}  {described[choice]}"
                     for choice in offered)
        lines.append("Type the letter and press Enter.")
    else:
        lines.append(f"Restart the run later with `{resume}`.")
    return "\n".join(lines)


def reminder(offered: tuple[str, ...]) -> str:
    """What is said after an answer that names no offered choice."""
    letters = ", ".join(f"{LETTERS[choice]} to {choice}" for choice in offered)
    return f"That names no choice; type {letters}, and press Enter."


class TerminalQuestion:
    """The question asked on the developer's terminal.

    `can_ask` is whether there is a terminal to ask on at all:
    `plan_run_offer.can_prompt` of both streams, which answers no for a stream
    that is not a terminal and for a terminal this process is a background job
    on. `show` writes the message and discards anything typed before it
    appeared, so a key pressed while the run was working is never taken for an
    answer. `read` waits up to the given seconds for one line, answering the
    line, None where none came, and raising `EOFError` at end of input.
    """

    def __init__(self, input_stream: TextIO, output_stream: TextIO):
        self.input = input_stream
        self.output = output_stream

    def can_ask(self) -> bool:
        return (plan_run_offer.can_prompt(self.input)
                and plan_run_offer.can_prompt(self.output))

    def show(self, text: str) -> None:
        self.output.write(text + "\n")
        self.output.flush()
        try:
            import termios
            termios.tcflush(self.input.fileno(), termios.TCIFLUSH)
        except (ImportError, AttributeError, OSError, ValueError):
            pass

    def read(self, seconds: float) -> str | None:
        descriptor = self.input.fileno()
        ready, _, _ = select.select([descriptor], [], [], max(0.0, seconds))
        if not ready:
            return None
        data = os.read(descriptor, 4096)
        if not data:
            raise EOFError
        return data.decode("utf-8", errors="replace")
