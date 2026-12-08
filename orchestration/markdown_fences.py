"""Which lines of a markdown text lie inside fenced code blocks.

The harness writes hidden marker lines into the issues it files and reads
them back, and a marker someone has quoted inside a code block is shown by
GitHub and GitLab as code rather than taken as the comment it looks like. So
every reader of those markers asks this module which lines are fenced and
reads only the others, and every writer asks it what closes a fence the text
before its markers leaves open.

A fence is the one CommonMark defines, which is how GitHub and GitLab display
it:

- it opens on a line indented by at most three spaces with a run of three or
  more backticks or three or more tildes; a backtick fence's remainder, its
  info string, holds no backtick, or the line is not a fence;
- it closes on a line indented by at most three spaces with a run of the same
  character at least as long as the one that opened it, with only spaces
  after the run;
- where nothing closes it, it runs to the end of the text.

The opening and closing lines belong to the block. Lines are the text split
at each line feed, a carriage return before one dropped, so a text read on
any system is read the same way. Nothing here reads block quotes or list
items, which can hold a fence of their own: a marker the harness writes
stands at the start of its line, outside either.
"""
from __future__ import annotations

import re

#: A line that can open a fence: up to three spaces, then a run of three or
#: more backticks or of three or more tildes, then the rest of the line.
_OPENING = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _lines(text: str) -> list[str]:
    """`text` split at each line feed, a carriage return before one dropped."""
    return [line[:-1] if line.endswith("\r") else line
            for line in (text or "").split("\n")]


def _opening(line: str) -> str | None:
    """The run of fence characters `line` opens a fence with, or None."""
    found = _OPENING.match(line)
    if not found:
        return None
    run, rest = found.group(1), found.group(2)
    if run[0] == "`" and "`" in rest:
        return None
    return run


def _closes(line: str, run: str) -> bool:
    """Whether `line` closes the fence `run` opened."""
    stripped = line.rstrip(" ")
    body = stripped.lstrip(" ")
    if len(stripped) - len(body) > 3:
        return False
    return (len(body) >= len(run) and set(body) == {run[0]})


def _walk(text: str) -> tuple[list[bool], str]:
    """For each line, whether it is fenced; and the run of the fence the text
    leaves open, or ""."""
    fenced: list[bool] = []
    run = ""
    for line in _lines(text):
        if run:
            fenced.append(True)
            if _closes(line, run):
                run = ""
            continue
        opened = _opening(line)
        if opened is not None:
            run = opened
            fenced.append(True)
            continue
        fenced.append(False)
    return fenced, run


def fenced_lines(text: str) -> list[bool]:
    """For each line of `text`, whether it lies inside a fenced code block.

    One answer per line, in order, the lines being `text` split at each line
    feed; a fence's opening and closing lines are inside it.
    """
    return _walk(text)[0]


def unfenced_lines(text: str) -> list[str]:
    """The lines of `text` outside every fenced code block, in order, each
    without the carriage return a line feed followed."""
    return [line for line, inside in zip(_lines(text), fenced_lines(text))
            if not inside]


def closing_fence(text: str) -> str:
    """The line that closes the fence `text` leaves open, or "" where it
    leaves none: the character that opened it, as many times as it was
    written there."""
    return _walk(text)[1]
