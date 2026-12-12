"""The harness's local date and time: the one form it writes a moment in, stated
once.

Every line of events.log opens with a moment in this form, and an
execution-history.json entry, a cross-run log's record, the line opening each
run of the suite in its copy, an `l5-inspect` mark, an entry in the queue of
what the harness files, and a mandate block each carry one written the same
way; `l5-watch` opens the lines
it prints with one. Every one of them is written through `written`, and every
reading of one back as a moment goes through `read`, so the form is declared
here and nowhere else, and changing it changes all of them at once.

A moment is written in the machine's local time, to the second, with no zone,
using nothing beyond the standard library's own local time, so the same moment
in the same zone is the same text on macOS, Linux and Windows.

This module imports nothing from orchestration/. The queue of what the harness
files imports it, and the other modules that use it import that queue,
directly or through what they import, so an import here of any of them would
close a loop.
"""
from __future__ import annotations

import time

#: The form: the date, then the time to the second, in local time.
FORMAT = "%Y-%m-%d %H:%M:%S"


def written(moment: float | None = None) -> str:
    """`moment`, in seconds since the epoch, written in the form in local
    time; the moment of the call where none is given."""
    return time.strftime(FORMAT, time.localtime(moment))


def read(text: object) -> float | None:
    """The moment a text written in the form names, read in local time, in
    seconds since the epoch; None where `text` is not a text in the form, or
    names a moment the system cannot give in seconds."""
    if not isinstance(text, str):
        return None
    try:
        return time.mktime(time.strptime(text, FORMAT))
    except (ValueError, OverflowError):
        return None
